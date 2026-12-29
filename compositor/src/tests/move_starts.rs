use asciiwm::config::{BTN_LEFT, BTN_RIGHT};
use smithay::backend::input::{ButtonState, InputTime};
use smithay::desktop::Window;
use smithay::input::pointer::{ButtonEvent, MotionEvent};
use smithay::utils::{Logical, Point, SERIAL_COUNTER, Size};

use crate::decorations::DecorationHit;
use crate::input::PinnedChrome;
use crate::state::{ClusterMember, FocusTarget, StageWindow};

use super::client::ClientId;
use super::input_backend::{
    FakeDevice, key_press, key_release, pointer_relative_motion, pointer_to, press, release,
    touch_down, touch_motion, touch_up, trackpad_swipe, wheel_notch_down,
};
use super::{
    Fixture, adopt_last_configure, config, give_ssd, map_window, park_view, server_surface,
    tick_until_settled, window_by_app_id,
};

type Surface = wayland_client::protocol::wl_surface::WlSurface;

const CONFIG: &str = r#"
[navigation]
auto_navigate_on_click = true

[gestures.on-window]
"3-finger-swipe" = "move-window"

[touch.on-window]
"3-finger-swipe" = "move-window"
"#;

const KEY_LEFTALT: u32 = 56;
const A_AT: (i32, i32) = (100, 200);
const B_AT: (i32, i32) = (900, 200);
const STAND_IN_AT: (i32, i32) = (100, 650);
const PICK_ZOOM: f64 = 0.3;

fn pt(x: f64, y: f64) -> Point<f64, Logical> {
    Point::from((x, y))
}

fn mouse() -> FakeDevice {
    FakeDevice::mouse()
}

struct Scene {
    f: Fixture,
    id: ClientId,
    a: Window,
    a_surface: Surface,
    b: Window,
}

fn scene(zoom: f64) -> Scene {
    let mut f = Fixture::with_config(config(CONFIG));
    f.add_output(1, (1920, 1080));
    let id = f.add_client();
    let a_surface = map_window(&mut f, id, "a", (400, 300));
    let a = window_by_app_id(&mut f, "a").unwrap();
    f.state().map_window(a.clone(), A_AT, false);
    give_ssd(&mut f, &a);
    map_window(&mut f, id, "b", (400, 300));
    let b = window_by_app_id(&mut f, "b").unwrap();
    f.state().map_window(b.clone(), B_AT, false);
    tick_until_settled(&mut f);
    park_view(&mut f, pt(0.0, 0.0), zoom);
    let mut s = Scene {
        f,
        id,
        a,
        a_surface,
        b,
    };
    s.give_b_the_keyboard();
    s
}

impl Scene {
    fn give_b_the_keyboard(&mut self) {
        let b = self.b.clone();
        self.f
            .state()
            .raise_and_focus(&b, SERIAL_COUNTER.next_serial());
    }

    fn pin_a(&mut self) {
        let a = self.a.clone();
        self.f.state().pin_window(&a).unwrap();
        self.give_b_the_keyboard();
    }

    fn stand_in(&mut self) -> StageWindow {
        let sid = self.f.state().insert_suspended_for_test(
            1,
            STAND_IN_AT,
            Size::from((400, 300)),
            "s",
            "S",
        );
        self.give_b_the_keyboard();
        StageWindow::Suspended(self.f.state().find_suspended(sid).unwrap())
    }

    fn dismiss(&mut self, element: &StageWindow) {
        if let StageWindow::Suspended(standing) = element {
            self.f.state().dismiss_suspended(standing.id);
        }
    }

    fn a(&self) -> StageWindow {
        StageWindow::Client(self.a.clone())
    }
}

fn top_left(f: &mut Fixture, element: &StageWindow) -> Point<f64, Logical> {
    let state = f.state();
    match state.stage.pin_of(element) {
        Some(site) => site.screen_pos.to_f64(),
        None => state.stage.position_of(element).unwrap().to_f64(),
    }
}

fn body(f: &mut Fixture, element: &StageWindow) -> Point<f64, Logical> {
    top_left(f, element) + pt(100.0, 100.0)
}

fn bar(f: &mut Fixture, element: &StageWindow) -> Point<f64, Logical> {
    let at = top_left(f, element) + pt(100.0, -6.0);
    let on_bar = if f.state().stage.is_pinned(element) {
        matches!(
            f.state().pinned_decoration_under(at),
            PinnedChrome::Hit(_, DecorationHit::TitleBar)
        )
    } else {
        matches!(
            f.state().decoration_under(at),
            Some((_, DecorationHit::TitleBar))
        )
    };
    assert!(on_bar, "precondition: the point is on the title bar");
    at
}

#[derive(Debug, PartialEq)]
struct After {
    focused: bool,
    on_top: bool,
    moving: bool,
    navigates: bool,
}

const RAISED: After = After {
    focused: true,
    on_top: true,
    moving: true,
    navigates: false,
};

const LEFT_ALONE: After = After {
    focused: false,
    on_top: false,
    moving: true,
    navigates: false,
};

fn after(f: &mut Fixture, element: &StageWindow) -> After {
    let state = f.state();
    After {
        focused: state.focused_anchor_element().as_ref() == Some(element),
        on_top: state.stage.windows().last() == Some(element),
        moving: state
            .interactive_move
            .contains(&ClusterMember::from_element(element)),
        navigates: state.pending_click_navigate.is_some(),
    }
}

fn alt_press(f: &mut Fixture, at: Point<f64, Logical>) {
    pointer_to(f, &mouse(), at);
    key_press(f, KEY_LEFTALT);
    press(f, &mouse(), BTN_LEFT);
}

fn client_press(f: &mut Fixture, window: &Window, at: Point<f64, Logical>) {
    let pointer = f.state().seat.get_pointer().unwrap();
    let focus = Some((FocusTarget(server_surface(window)), pt(0.0, 0.0)));
    let motion = MotionEvent {
        location: at,
        serial: SERIAL_COUNTER.next_serial(),
        time: InputTime::from_millis(0),
    };
    pointer.motion(f.state(), focus, &motion);
    let press = ButtonEvent {
        button: BTN_LEFT,
        state: ButtonState::Pressed,
        serial: SERIAL_COUNTER.next_serial(),
        time: InputTime::from_millis(0),
    };
    pointer.button(f.state(), &press);
}

fn nothing_started(f: &mut Fixture) -> (bool, bool, bool) {
    let state = f.state();
    (
        state.seat.get_pointer().unwrap().is_grabbed(),
        state.cursor.grab_cursor,
        state.interactive_move.is_empty(),
    )
}

#[test]
fn a_title_bar_press_raises_focuses_and_arms_a_click_navigate() {
    let mut s = scene(1.0);
    let a = s.a();
    let at = bar(&mut s.f, &a);

    pointer_to(&mut s.f, &mouse(), at);
    press(&mut s.f, &mouse(), BTN_LEFT);

    assert_eq!(
        after(&mut s.f, &a),
        After {
            navigates: true,
            ..RAISED
        }
    );
}

#[test]
fn a_move_binding_press_raises_and_focuses() {
    let mut s = scene(1.0);
    let a = s.a();
    let at = body(&mut s.f, &a);

    alt_press(&mut s.f, at);

    assert_eq!(after(&mut s.f, &a), RAISED);
    key_release(&mut s.f, KEY_LEFTALT);
}

#[test]
fn a_pins_title_bar_and_move_binding_raise_and_focus_it() {
    for binding in [false, true] {
        let mut s = scene(1.0);
        s.pin_a();
        let a = s.a();

        if binding {
            let at = body(&mut s.f, &a);
            alt_press(&mut s.f, at);
        } else {
            let at = bar(&mut s.f, &a);
            pointer_to(&mut s.f, &mouse(), at);
            press(&mut s.f, &mouse(), BTN_LEFT);
        }

        assert_eq!(after(&mut s.f, &a), RAISED, "binding: {binding}");
    }
}

#[test]
fn a_stand_ins_title_bar_and_move_binding_raise_and_focus_it() {
    for binding in [false, true] {
        let mut s = scene(1.0);
        let stand_in = s.stand_in();

        if binding {
            let at = body(&mut s.f, &stand_in);
            alt_press(&mut s.f, at);
        } else {
            let at = bar(&mut s.f, &stand_in);
            pointer_to(&mut s.f, &mouse(), at);
            press(&mut s.f, &mouse(), BTN_LEFT);
        }

        assert_eq!(after(&mut s.f, &stand_in), RAISED, "binding: {binding}");
        s.dismiss(&stand_in);
    }
}

#[test]
fn a_pick_drag_moves_without_raising_and_takes_the_cursor() {
    for stand_in in [false, true] {
        let mut s = scene(PICK_ZOOM);
        let target = if stand_in { s.stand_in() } else { s.a() };
        let at = body(&mut s.f, &target);
        pointer_to(&mut s.f, &mouse(), at);
        press(&mut s.f, &mouse(), BTN_LEFT);
        s.give_b_the_keyboard();

        pointer_relative_motion(&mut s.f, &mouse(), pt(20.0, 0.0));

        let after = after(&mut s.f, &target);
        assert_eq!(
            (after.focused, after.moving, s.f.state().cursor.grab_cursor),
            (false, true, true),
            "stand-in: {stand_in}"
        );
        s.dismiss(&target);
    }
}

#[test]
fn a_pick_drag_whose_target_went_away_starts_nothing() {
    for stand_in in [false, true] {
        let mut s = scene(PICK_ZOOM);
        let target = if stand_in { s.stand_in() } else { s.a() };
        let at = body(&mut s.f, &target);
        pointer_to(&mut s.f, &mouse(), at);
        press(&mut s.f, &mouse(), BTN_LEFT);
        match &target {
            StageWindow::Suspended(standing) => s.f.state().dismiss_suspended(standing.id),
            StageWindow::Client(_) => {
                s.f.client(s.id).window(&s.a_surface).destroy();
                s.f.roundtrip(s.id);
            }
        }

        pointer_relative_motion(&mut s.f, &mouse(), pt(20.0, 0.0));

        assert_eq!(
            nothing_started(&mut s.f),
            (false, false, true),
            "stand-in: {stand_in}"
        );
    }
}

#[test]
fn a_swipe_move_raises_and_focuses_what_it_moves() {
    for target in ["canvas", "pin", "stand-in"] {
        let mut s = scene(1.0);
        let element = match target {
            "pin" => {
                s.pin_a();
                s.a()
            }
            "stand-in" => s.stand_in(),
            _ => s.a(),
        };
        let before = top_left(&mut s.f, &element);
        let at = body(&mut s.f, &element);
        pointer_to(&mut s.f, &mouse(), at);

        trackpad_swipe(&mut s.f, 3, pt(120.0, 60.0), 4);

        assert_ne!(top_left(&mut s.f, &element), before, "{target}: it moved");
        assert_eq!(
            after(&mut s.f, &element),
            After {
                moving: false,
                ..RAISED
            },
            "{target}"
        );
        s.dismiss(&element);
    }
}

#[test]
fn a_clients_own_move_request_neither_raises_nor_focuses() {
    for pinned in [false, true] {
        let mut s = scene(1.0);
        if pinned {
            s.pin_a();
        }
        let a = s.a();
        let at = body(&mut s.f, &a);
        client_press(&mut s.f, &s.a, at);

        s.f.client(s.id).window(&s.a_surface).move_(1);
        s.f.double_roundtrip(s.id);

        assert_eq!(after(&mut s.f, &a), LEFT_ALONE, "pinned: {pinned}");
    }
}

#[test]
fn a_clients_own_touch_move_request_neither_raises_nor_focuses() {
    for pinned in [false, true] {
        let mut s = scene(1.0);
        if pinned {
            s.pin_a();
        }
        let a = s.a();
        let at = body(&mut s.f, &a);
        touch_down(&mut s.f, at, 0);
        s.give_b_the_keyboard();

        s.f.client(s.id).window(&s.a_surface).move_(1);
        s.f.double_roundtrip(s.id);

        assert_eq!(after(&mut s.f, &a), LEFT_ALONE, "pinned: {pinned}");
        touch_up(&mut s.f, 0);
    }
}

#[test]
fn a_title_bar_touch_raises_and_focuses_what_it_moves() {
    for target in ["canvas", "pin", "stand-in"] {
        let mut s = scene(1.0);
        let element = match target {
            "pin" => {
                s.pin_a();
                s.a()
            }
            "stand-in" => s.stand_in(),
            _ => s.a(),
        };
        let at = bar(&mut s.f, &element);

        touch_down(&mut s.f, at, 0);

        assert_eq!(after(&mut s.f, &element), RAISED, "{target}");
        touch_up(&mut s.f, 0);
        s.dismiss(&element);
    }
}

#[test]
fn a_touch_gesture_move_raises_and_focuses_what_it_moves() {
    for pinned in [false, true] {
        let mut s = scene(1.0);
        if pinned {
            s.pin_a();
        }
        let a = s.a();
        let at = body(&mut s.f, &a);
        let fingers = [0, 1, 2].map(|slot| (slot, at + pt(f64::from(slot) * 30.0, 0.0)));
        for (slot, finger) in fingers {
            touch_down(&mut s.f, finger, slot);
        }
        s.give_b_the_keyboard();

        for step in 1..=5 {
            for (slot, finger) in fingers {
                touch_motion(&mut s.f, finger + pt(0.0, 20.0 * f64::from(step)), slot);
            }
        }

        assert_eq!(after(&mut s.f, &a), RAISED, "pinned: {pinned}");
        for (slot, _) in fingers {
            touch_up(&mut s.f, slot);
        }
    }
}

#[test]
fn pin_button_toggles_pin_and_wheel_scales_it() {
    let mut s = scene(1.0);
    let a = s.a.clone();
    let bar = s.f.state().config.decorations.title_bar_height;
    let m = mouse();
    let loc = s.f.state().stage.position_of(&a).unwrap().to_f64();
    let rect = crate::decorations::pin_button_rect(loc, a.geometry().size.w, bar);
    let at = pt(
        rect.loc.x + rect.size.w / 2.0,
        rect.loc.y + rect.size.h / 2.0,
    );
    pointer_to(&mut s.f, &m, at);
    use smithay::reexports::wayland_server::Resource;
    let key = crate::decorations::DecorationKey::Surface(server_surface(&a).id());
    let deco = s.f.state().decorations.get(&key).unwrap();
    assert!(deco.pin_hovered, "hovering the pin button marks it hovered");
    assert_eq!(s.f.state().window_scale_percent(&a), 100);
    press(&mut s.f, &m, BTN_LEFT);
    release(&mut s.f, &m, BTN_LEFT);
    assert!(s.f.state().is_pinned(&a), "left click on the pin button pins");

    pointer_to(&mut s.f, &m, at);
    press(&mut s.f, &m, BTN_RIGHT);
    release(&mut s.f, &m, BTN_RIGHT);
    s.f.double_roundtrip(s.id);
    adopt_last_configure(&mut s.f, s.id, &s.a_surface);
    assert_eq!(a.geometry().size, Size::from((300, 225)), "right click cycles to 75%");
    assert_eq!(s.f.state().window_scale_percent(&a), 75);
    let site = s.f.state().stage.pin_of(&a).unwrap().clone();
    assert_eq!(
        site.screen_pos,
        Point::from((loc.x as i32 + 100, loc.y as i32)),
        "scaling from the pin button keeps the top-right corner fixed"
    );
    let rect = crate::decorations::pin_button_rect(
        site.screen_pos.to_f64(),
        a.geometry().size.w,
        bar,
    );
    let cursor = pt(
        rect.loc.x + rect.size.w / 2.0,
        rect.loc.y + rect.size.h / 2.0,
    );
    assert_eq!(cursor, at, "the pin button stays under the pointer");

    wheel_notch_down(&mut s.f, &m);
    s.f.double_roundtrip(s.id);
    adopt_last_configure(&mut s.f, s.id, &s.a_surface);
    assert_eq!(a.geometry().size, Size::from((280, 210)), "wheel steps by 10%");
    assert_eq!(s.f.state().window_scale_percent(&a), 70);
    let site = s.f.state().stage.pin_of(&a).unwrap().clone();
    assert_eq!(
        crate::decorations::pin_button_rect(site.screen_pos.to_f64(), a.geometry().size.w, bar),
        rect,
        "repeated scaling keeps the pin button under the pointer"
    );

    press(&mut s.f, &m, BTN_LEFT);
    release(&mut s.f, &m, BTN_LEFT);
    assert!(!s.f.state().is_pinned(&a), "left click on the pin button unpins");
}

#[test]
fn minimize_button_spawns_awm_minimize_for_normal_and_pinned_windows() {
    use smithay::reexports::wayland_server::Resource;
    let mut s = scene(1.0);
    let a = s.a.clone();
    let bar = s.f.state().config.decorations.title_bar_height;
    let m = mouse();
    let _spawns = crate::state::capture_spawns();
    let key = crate::decorations::DecorationKey::Surface(server_surface(&a).id());

    let loc = s.f.state().stage.position_of(&a).unwrap().to_f64();
    let rect = crate::decorations::minimize_button_rect(loc, a.geometry().size.w, bar);
    let at = pt(
        rect.loc.x + rect.size.w / 2.0,
        rect.loc.y + rect.size.h / 2.0,
    );
    pointer_to(&mut s.f, &m, at);
    assert!(
        s.f.state().decorations.get(&key).unwrap().minimize_hovered,
        "hovering the minimize button marks it hovered"
    );
    press(&mut s.f, &m, BTN_LEFT);
    release(&mut s.f, &m, BTN_LEFT);
    let spawned = crate::state::take_captured_spawns();
    assert_eq!(spawned.len(), 1, "minimize click spawns one command");
    assert!(spawned[0].contains("minimize --id "), "ran {:?}", spawned[0]);

    let rect = crate::decorations::pin_button_rect(loc, a.geometry().size.w, bar);
    let at = pt(
        rect.loc.x + rect.size.w / 2.0,
        rect.loc.y + rect.size.h / 2.0,
    );
    pointer_to(&mut s.f, &m, at);
    press(&mut s.f, &m, BTN_LEFT);
    release(&mut s.f, &m, BTN_LEFT);
    assert!(s.f.state().is_pinned(&a));
    let site = s.f.state().stage.pin_of(&a).unwrap().clone();
    let rect = crate::decorations::minimize_button_rect(
        site.screen_pos.to_f64(),
        a.geometry().size.w,
        bar,
    );
    let at = pt(
        rect.loc.x + rect.size.w / 2.0,
        rect.loc.y + rect.size.h / 2.0,
    );
    pointer_to(&mut s.f, &m, at);
    press(&mut s.f, &m, BTN_LEFT);
    release(&mut s.f, &m, BTN_LEFT);
    assert!(!s.f.state().is_pinned(&a), "minimizing a pinned window unpins it");
    let spawned = crate::state::take_captured_spawns();
    assert_eq!(spawned.len(), 1, "pinned minimize click spawns one command");
    assert!(spawned[0].contains("minimize --id "), "ran {:?}", spawned[0]);
}

#[test]
fn a_client_minimize_button_spawns_awm_minimize_for_its_window() {
    let mut s = scene(1.0);
    let id = s.f.state().stage.id_of(&s.a).unwrap().0;
    let _spawns = crate::state::capture_spawns();
    s.f.client(s.id).window(&s.a_surface).set_minimized();
    s.f.roundtrip(s.id);
    let spawned = crate::state::take_captured_spawns();
    assert_eq!(
        spawned.len(),
        1,
        "a client-side minimize button spawns one command: {spawned:?}"
    );
    assert!(
        spawned[0].ends_with(&format!(" minimize --id {id}")),
        "the command targets that window: {:?}",
        spawned[0]
    );
}
