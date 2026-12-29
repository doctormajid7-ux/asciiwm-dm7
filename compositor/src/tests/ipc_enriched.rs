use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::UnixStream;
use std::time::{Duration, Instant};

use smithay::reexports::wayland_server::Resource;
use smithay::utils::{Point, SERIAL_COUNTER};
use smithay::wayland::seat::WaylandFocus;

use asciiwm::canvas::CanvasLoc;
use asciiwm::config::BTN_LEFT;
use asciiwm::config::BTN_RIGHT;

use super::real::TempDir;
use super::{Fixture, config, map_top_panel, map_window_shm, window_by_app_id};
use crate::ipc::dispatch;
use crate::ipc::protocol::{Event, Request, Response};
use crate::state::{FocusTarget, PickKind, PickOutcome};

#[test]
fn layers_lists_layer_shell_surfaces() {
    let mut f = Fixture::new();
    f.add_output(1, (1920, 1080));
    let client = f.add_client();
    map_top_panel(&mut f, client, 32);
    let reply = dispatch(Request::Layers, f.state());
    let Ok(Response::Layers(layers)) = reply else {
        panic!("expected a Layers reply, got {reply:?}");
    };
    assert_eq!(layers.len(), 1);
    assert_eq!(layers[0].namespace, "panel");
    assert_eq!(layers[0].layer, "top");
    assert_eq!(layers[0].keyboard, "none");
    assert_eq!(layers[0].position, [0, 0]);
    assert_eq!(layers[0].size, [1920, 32]);
}

#[test]
fn keyboard_layouts_lists_the_configured_layouts() {
    let mut f = Fixture::with_config(config("[input.keyboard]\nlayout = \"us\"\n"));
    let reply = dispatch(Request::KeyboardLayouts, f.state());
    let Ok(Response::KeyboardLayouts(info)) = reply else {
        panic!("expected a KeyboardLayouts reply, got {reply:?}");
    };
    assert_eq!(info.active, 0);
    assert_eq!(info.layouts.len(), 1);
    assert_eq!(info.layouts[0].index, 0);
    assert_eq!(info.layouts[0].code, "us");
    assert!(!info.layouts[0].name.is_empty());
}

#[test]
fn validate_reads_a_config_file_and_reports_errors() {
    let dir = TempDir::new();
    let mut f = Fixture::new();
    let good = dir.path().join("good.toml");
    std::fs::write(&good, "[decorations]\nborder_width = 2\n").unwrap();
    let reply = dispatch(
        Request::Validate {
            path: Some(good.to_string_lossy().into_owned()),
        },
        f.state(),
    );
    let Ok(Response::Validation(info)) = reply else {
        panic!("expected a Validation reply, got {reply:?}");
    };
    assert!(info.warnings.is_empty(), "{:?}", info.warnings);
    assert_eq!(info.path, good.to_string_lossy());

    let bad = dir.path().join("bad.toml");
    std::fs::write(&bad, "this is [not toml").unwrap();
    let reply = dispatch(
        Request::Validate {
            path: Some(bad.to_string_lossy().into_owned()),
        },
        f.state(),
    );
    assert!(reply.is_err(), "a broken config file fails validation");
}

fn map_mock(f: &mut Fixture, app_id: &str) -> (crate::state::StageWindow, (u16, u16)) {
    let client = f.add_client();
    let size = (200u16, 150u16);
    let texels = (200, 150);
    let pixels = vec![0xffu8; (texels.0 * texels.1 * 4) as usize];
    map_window_shm(f, client, app_id, size, texels, &pixels);
    let window = window_by_app_id(f, app_id).expect("window mapped");
    (crate::state::StageWindow::Client(window), size)
}

#[test]
fn pick_window_answers_with_the_window_under_the_pointer() {
    let mut f = Fixture::new();
    f.add_output(1, (1920, 1080));
    let (window, _) = map_mock(&mut f, "term");
    let loc = f.state().stage.position_of(&window).unwrap();
    f.state()
        .seat
        .get_pointer()
        .unwrap()
        .set_location(Point::from((loc.x() + 20.0, loc.y() + 20.0)));

    let answer = std::rc::Rc::new(std::cell::RefCell::new(None));
    let slot = answer.clone();
    assert!(crate::ipc::begin_pick(
        f.state(),
        PickKind::Window,
        Box::new(move |outcome| *slot.borrow_mut() = Some(outcome)),
    ));
    assert!(!crate::ipc::begin_pick(
        f.state(),
        PickKind::Window,
        Box::new(|_| {}),
    ));
    assert!(crate::ipc::handle_pick_press(f.state(), BTN_LEFT));
    let outcome = answer.borrow_mut().take().expect("pick answered");
    let PickOutcome::Window(Ok(info)) = outcome else {
        panic!("expected a picked window");
    };
    assert_eq!(info.app_id.as_deref(), Some("term"));
    assert_eq!(
        info.id,
        f.state().stage.id_of(&window).unwrap().0,
        "picked id matches the stage id"
    );
}

#[test]
fn a_right_click_cancels_a_pick() {
    let mut f = Fixture::new();
    let answer = std::rc::Rc::new(std::cell::RefCell::new(None));
    let slot = answer.clone();
    assert!(crate::ipc::begin_pick(
        f.state(),
        PickKind::Window,
        Box::new(move |outcome| *slot.borrow_mut() = Some(outcome)),
    ));
    assert!(crate::ipc::handle_pick_press(f.state(), BTN_RIGHT));
    let outcome = answer.borrow_mut().take().expect("pick answered");
    let PickOutcome::Window(Err(message)) = outcome else {
        panic!("expected a cancelled pick");
    };
    assert!(message.contains("cancel"), "{message}");
    assert!(
        !crate::ipc::handle_pick_press(f.state(), BTN_LEFT),
        "a press with no pick waiting is left to the compositor"
    );
}

#[test]
fn state_marks_off_screen_windows_minimized_and_urgent_windows() {
    let mut f = Fixture::new();
    f.add_output(1, (800, 600));
    let (window, _) = map_mock(&mut f, "term");
    let surface = window.client().unwrap().wl_surface().unwrap().into_owned();

    let info = crate::ipc::state_info(f.state());
    let entry = info
        .windows
        .iter()
        .find(|w| w.app_id == "term")
        .expect("window listed");
    assert!(!entry.is_minimized, "a window in view is not minimized");
    assert!(!entry.is_urgent);

    f.state().urgent_windows.insert(surface.id());
    let info = crate::ipc::state_info(f.state());
    assert!(
        info.windows.iter().find(|w| w.app_id == "term").unwrap().is_urgent,
        "an activation request marks the window urgent"
    );
    f.state()
        .set_window_focus(Some(FocusTarget(surface)), SERIAL_COUNTER.next_serial());
    let info = crate::ipc::state_info(f.state());
    assert!(
        !info.windows.iter().find(|w| w.app_id == "term").unwrap().is_urgent,
        "focusing the window clears the urgent mark"
    );

    f.state().map_window(
        window.client().unwrap().clone(),
        CanvasLoc::rounded(Point::from((100_000.0, 100_000.0))),
        false,
    );
    let info = crate::ipc::state_info(f.state());
    assert!(
        info.windows.iter().find(|w| w.app_id == "term").unwrap().is_minimized,
        "a window off every output counts as minimized"
    );
}

fn read_event(f: &mut Fixture, reader: &mut BufReader<UnixStream>) -> Event {
    let mut line = String::new();
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        f.pump(1);
        match reader.read_line(&mut line) {
            Ok(0) => panic!("subscriber connection closed"),
            Ok(_) => {
                return serde_json::from_str(line.trim_end()).expect("parse event");
            }
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut
                ) =>
            {
                assert!(Instant::now() < deadline, "no event before the deadline");
            }
            Err(e) => panic!("subscriber read error: {e}"),
        }
    }
}

fn next_typed<T>(
    f: &mut Fixture,
    reader: &mut BufReader<UnixStream>,
    mut pick: impl FnMut(Event) -> Result<T, Event>,
) -> T {
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        let event = read_event(f, reader);
        match pick(event) {
            Ok(value) => return value,
            Err(_) if Instant::now() < deadline => {}
            Err(event) => panic!("wanted event missing; last was {event:?}"),
        }
    }
}

#[test]
fn subscribers_receive_config_overview_and_cast_events() {
    let dir = TempDir::new();
    let mut f = Fixture::new();
    f.add_output(1, (800, 600));
    f.skip_baseline_check();
    let ipc = f.start_ipc(dir.path());
    let stream = UnixStream::connect(&ipc).expect("connect ipc");
    stream
        .set_read_timeout(Some(Duration::from_millis(20)))
        .unwrap();
    let mut writer = stream.try_clone().unwrap();
    writer.write_all(b"\"Subscribe\"\n").unwrap();
    let mut reader = BufReader::new(stream);

    // Ok reply and the initial State event.
    let mut line = String::new();
    let reply: crate::ipc::protocol::Reply = serde_json::from_str({
        let deadline = Instant::now() + Duration::from_secs(3);
        loop {
            f.pump(1);
            match reader.read_line(&mut line) {
                Ok(n) if n > 0 => break line.trim_end(),
                _ if Instant::now() < deadline => {}
                _ => panic!("no subscribe reply"),
            }
        }
    })
    .unwrap();
    assert!(matches!(reply, Ok(Response::Ok)));
    let first = read_event(&mut f, &mut reader);
    assert!(matches!(first, Event::State(_)));

    f.state().reload_config_from_contents("");
    let loaded = next_typed(&mut f, &mut reader, |event| match event {
        Event::ConfigLoaded { ok, error } => Ok((ok, error)),
        other => Err(other),
    });
    assert_eq!(loaded, (true, None), "a good reload reports success");

    f.state()
        .set_overview_return(Some((Point::from((0.0, 0.0)), 1.0)));
    let active = next_typed(&mut f, &mut reader, |event| match event {
        Event::OverviewState { active } => Ok(active),
        other => Err(other),
    });
    assert!(active, "entering overview reports active");
    f.state().set_overview_return(None);
    let active = next_typed(&mut f, &mut reader, |event| match event {
        Event::OverviewState { active } => Ok(active),
        other => Err(other),
    });
    assert!(!active, "leaving overview reports inactive");

    f.state().last_casts = (7, 7);
    crate::ipc::broadcast_casts_if_changed(f.state());
    let casts = next_typed(&mut f, &mut reader, |event| match event {
        Event::Casts(info) => Ok(info),
        other => Err(other),
    });
    assert_eq!(casts.screencopy_frames, 0);
    assert_eq!(casts.image_copy_sessions, 0);
}
