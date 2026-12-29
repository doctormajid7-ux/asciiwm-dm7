//! Visual test harness: maps mock windows, renders each scenario to a PNG
//! and checks that the mock colors show up.
//!
//! Set `AWM_VISUAL_OUT` to choose where the PNG files go (default: a
//! `asciiwm-visual` folder in the temp directory).

use std::path::{Path, PathBuf};

use image::RgbaImage;
use smithay::utils::Point;

use asciiwm::canvas::CanvasLoc;

use super::far_pixels::wait_for_fonts;
use super::render_pixels::solid_bgra;
use super::{Fixture, config, gl, map_window_shm, park_view, tick_until_settled, window_by_app_id};
use crate::ipc::dispatch;
use crate::ipc::protocol::{Request, Response, ScreenshotTarget};

const OUTPUT: (u16, u16) = (800, 600);

const TOML: &str = "[background]\n\
    type = \"none\"\n\
    \n\
    [decorations]\n\
    default_mode = \"client\"\n\
    border_width = 2\n\
    border_color = \"#557799\"\n\
    border_color_focused = \"#ee8833\"\n\
    bg_color = \"#2a3f5f\"\n\
    corner_radius = 6\n\
    shadow = true\n\
    ";

struct MockWindow {
    app_id: &'static str,
    size: (u16, u16),
    /// BGRA bytes, as `solid_bgra` takes them.
    color: [u8; 4],
    /// Top left of the content on the canvas, in the view of the scenario.
    at: (f64, f64),
}

struct Scenario {
    name: &'static str,
    windows: &'static [MockWindow],
}

const SCENARIOS: &[Scenario] = &[
    Scenario {
        name: "single-window",
        windows: &[MockWindow {
            app_id: "mock-blue",
            size: (320, 200),
            color: [0xC0, 0x60, 0x30, 0xFF],
            at: (240.0, 200.0),
        }],
    },
    Scenario {
        name: "two-windows",
        windows: &[
            MockWindow {
                app_id: "mock-blue",
                size: (320, 220),
                color: [0xC0, 0x60, 0x30, 0xFF],
                at: (80.0, 120.0),
            },
            MockWindow {
                app_id: "mock-green",
                size: (300, 200),
                color: [0x40, 0xB0, 0x40, 0xFF],
                at: (360.0, 260.0),
            },
        ],
    },
    Scenario {
        name: "three-windows",
        windows: &[
            MockWindow {
                app_id: "mock-blue",
                size: (220, 160),
                color: [0xC0, 0x60, 0x30, 0xFF],
                at: (40.0, 40.0),
            },
            MockWindow {
                app_id: "mock-green",
                size: (220, 160),
                color: [0x40, 0xB0, 0x40, 0xFF],
                at: (300.0, 60.0),
            },
            MockWindow {
                app_id: "mock-red",
                size: (220, 160),
                color: [0x30, 0x30, 0xE0, 0xFF],
                at: (160.0, 320.0),
            },
        ],
    },
];

fn render_scenario(scenario: &Scenario, out_dir: &Path) -> Option<RgbaImage> {
    let renderer = gl::surfaceless_renderer(scenario.name)?;
    let mut f = Fixture::with_config(config(TOML));
    f.skip_baseline_check();
    f.add_output(1, OUTPUT);
    gl::install(&mut f, renderer);
    park_view(&mut f, Point::from((0.0, 0.0)), 1.0);
    f.state().update_output_from_camera();
    wait_for_fonts();

    for window in scenario.windows {
        let client = f.add_client();
        let texels = (i32::from(window.size.0), i32::from(window.size.1));
        let pixels = solid_bgra(texels.0, texels.1, window.color, false);
        map_window_shm(&mut f, client, window.app_id, window.size, texels, &pixels);
        let mapped = window_by_app_id(&mut f, window.app_id).expect("mock window is mapped");
        f.state().map_window(
            mapped,
            CanvasLoc::rounded(Point::from((window.at.0, window.at.1))),
            false,
        );
        f.roundtrip(client);
    }
    tick_until_settled(&mut f);

    let path = out_dir.join(format!("{}.png", scenario.name));
    let reply = dispatch(
        Request::Screenshot {
            target: ScreenshotTarget::Viewport,
            scale: 1.0,
            path: path.to_string_lossy().into_owned(),
        },
        f.state(),
    );
    let Ok(Response::Screenshot { width, height, .. }) = reply else {
        panic!("expected a Screenshot reply for {}, got {reply:?}", scenario.name);
    };
    let image = image::open(&path).expect("open the scenario PNG").to_rgba8();
    assert_eq!(
        (image.width(), image.height()),
        (width, height),
        "{}: the reply dimensions describe the PNG",
        scenario.name
    );
    gl::uninstall(&mut f);
    Some(image)
}

#[test]
fn visual_scenarios_are_well_formed() {
    let mut names = Vec::new();
    for scenario in SCENARIOS {
        assert!(!names.contains(&scenario.name), "duplicate scenario {}", scenario.name);
        names.push(scenario.name);
        assert!(!scenario.windows.is_empty(), "{} has no mock window", scenario.name);
        let _ = config(TOML);
    }
}

#[test]
#[ignore = "needs Mesa surfaceless EGL; run with --include-ignored"]
fn visual_scenarios_render_mock_windows_to_png() {
    let _gl = gl::lock();
    let out = std::env::var_os("AWM_VISUAL_OUT")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("asciiwm-visual"));
    std::fs::create_dir_all(&out).expect("create the visual output folder");
    for scenario in SCENARIOS {
        let Some(image) = render_scenario(scenario, &out) else {
            return;
        };
        assert_eq!(
            image.dimensions(),
            (u32::from(OUTPUT.0), u32::from(OUTPUT.1)),
            "{}: viewport size",
            scenario.name
        );
        for window in scenario.windows {
            let rgb = [window.color[2], window.color[1], window.color[0]];
            let count = image
                .pixels()
                .filter(|p| [p[0], p[1], p[2]] == rgb)
                .count();
            assert!(
                count >= 100,
                "{}: mock color #{:02x}{:02x}{:02x} is missing ({count} px)",
                scenario.name,
                rgb[0],
                rgb[1],
                rgb[2]
            );
        }
        eprintln!(
            "visual {}: {}",
            scenario.name,
            out.join(format!("{}.png", scenario.name)).display()
        );
    }
}
