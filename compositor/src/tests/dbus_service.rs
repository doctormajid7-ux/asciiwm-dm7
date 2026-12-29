//! End-to-end checks of the D-Bus services against a private `dbus-daemon`.
//! Skipped when `dbus-daemon` or `dbus-send` is not installed.

use std::io::{BufRead, BufReader};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use super::Fixture;
use crate::dbus::DbRequest;
use crate::state::AsciiWm;

struct PrivateBus {
    child: Child,
    address: String,
}

impl PrivateBus {
    fn start() -> Option<Self> {
        let mut child = Command::new("dbus-daemon")
            .args(["--session", "--nofork", "--print-address=1"])
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .ok()?;
        let stdout = child.stdout.take()?;
        let mut reader = BufReader::new(stdout);
        let mut address = String::new();
        reader.read_line(&mut address).ok()?;
        let address = address.trim().to_string();
        if address.is_empty() {
            let _ = child.kill();
            return None;
        }
        Some(Self { child, address })
    }
}

impl Drop for PrivateBus {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn dbus_tools() -> bool {
    ["dbus-daemon", "dbus-send"].iter().all(|tool| {
        Command::new("sh")
            .args(["-c", &format!("command -v {tool} >/dev/null 2>&1")])
            .status()
            .is_ok_and(|s| s.success())
    })
}

fn service(bus: &PrivateBus) -> Fixture {
    let mut f = Fixture::new();
    f.add_output(1, (800, 600));
    let (tx, channel) =
        smithay::reexports::calloop::channel::channel::<DbRequest>();
    f.state()
        .loop_handle
        .insert_source(channel, |event, _, data: &mut AsciiWm| {
            if let smithay::reexports::calloop::channel::Event::Msg(request) = event {
                data.handle_dbus_request(request);
            }
        })
        .expect("insert dbus channel");
    let conn = crate::dbus::start_with_address(&bus.address, tx).expect("dbus connects");
    f.state().dbus = Some(conn);
    std::thread::sleep(Duration::from_millis(150));
    f.pump(5);
    f
}

fn send(f: &mut Fixture, bus: &PrivateBus, args: &[&str]) -> (bool, String) {
    let mut child = Command::new("dbus-send")
        .args(["--session", "--print-reply"])
        .args(args)
        .env("DBUS_SESSION_BUS_ADDRESS", &bus.address)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("spawn dbus-send");
    let deadline = Instant::now() + Duration::from_secs(10);
    let status = loop {
        f.pump(1);
        if let Some(status) = child.try_wait().expect("wait dbus-send") {
            break status;
        }
        if Instant::now() >= deadline {
            let _ = child.kill();
            panic!("dbus-send timed out: {args:?}");
        }
        std::thread::sleep(Duration::from_millis(5));
    };
    let output = child.wait_with_output().expect("collect dbus-send output");
    (
        status.success(),
        String::from_utf8_lossy(&output.stdout).into_owned(),
    )
}

#[test]
fn dbus_services_answer_basic_queries() {
    if !dbus_tools() {
        eprintln!("skipping dbus test: dbus-daemon or dbus-send is missing");
        return;
    }
    let Some(bus) = PrivateBus::start() else {
        eprintln!("skipping dbus test: no private session bus");
        return;
    };
    let mut f = service(&bus);

    let (ok, out) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.freedesktop.ScreenSaver",
            "/org/freedesktop/ScreenSaver",
            "org.freedesktop.ScreenSaver.GetActive",
        ],
    );
    assert!(ok, "ScreenSaver.GetActive failed");
    assert!(out.contains("boolean false"), "{out}");

    let (ok, out) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.a11y.Bus",
            "/org/a11y/bus",
            "org.freedesktop.DBus.Properties.Get",
            "string:org.a11y.Status",
            "string:ScreenReaderEnabled",
        ],
    );
    assert!(ok, "a11y property read failed");
    assert!(out.contains("boolean false"), "{out}");

    let (ok, _) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.a11y.Bus",
            "/org/a11y/bus",
            "org.freedesktop.DBus.Properties.Set",
            "string:org.a11y.Status",
            "string:ScreenReaderEnabled",
            "variant:boolean:true",
        ],
    );
    assert!(ok, "a11y property write failed");
    assert!(f.state().a11y_screen_reader);
    let (ok, out) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.a11y.Bus",
            "/org/a11y/bus",
            "org.freedesktop.DBus.Properties.Get",
            "string:org.a11y.Status",
            "string:ScreenReaderEnabled",
        ],
    );
    assert!(ok);
    assert!(out.contains("boolean true"), "{out}");

    let (ok, out) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.freedesktop.locale1",
            "/org/freedesktop/locale1",
            "org.freedesktop.DBus.Properties.Get",
            "string:org.freedesktop.locale1",
            "string:X11Layout",
        ],
    );
    assert!(ok, "locale1 property read failed");
    assert!(out.contains("string"), "{out}");

    let (ok, out) = send(
        &mut f,
        &bus,
        &[
            "--dest=org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig.GetCurrentState",
        ],
    );
    assert!(ok, "DisplayConfig.GetCurrentState failed: {out}");
    assert!(out.contains("asciiwm"), "{out}");
}
