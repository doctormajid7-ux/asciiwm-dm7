use smithay::backend::allocator::Fourcc;
use smithay::backend::renderer::element::memory::MemoryRenderBuffer;
use smithay::reexports::wayland_protocols::xdg::shell::server::xdg_toplevel;
use smithay::utils::{Logical, Point, Rectangle, Size, Transform};

use asciiwm::config::{DecorationConfig, FontWeight, TitleAlign, TitleBarMotif, TitleBarStyle};

use crate::title_glow::TitleGlow;

pub struct WindowDecoration {
    pub title_bar: MemoryRenderBuffer,
    pub width: i32,
    pub focused: bool,
    pub close_hovered: bool,
    pub minimize_hovered: bool,
    pub pin_hovered: bool,
    pub scale: i32,
    pub scale_percent: Option<u32>,
    pub title: String,
    pub pinned: bool,
    pub pin_button: bool,
    pub corner_radius: i32,
    motif: Option<TitleBarMotif>,
    glow: Option<TitleGlow>,
    fonts_ready: bool,
}

#[derive(Debug, Clone, Copy)]
pub enum DecorationHit {
    TitleBar,
    MinimizeButton,
    MaximizeButton,
    PinButton,
    CloseButton,
    ResizeBorder(xdg_toplevel::ResizeEdge),
    Border(Option<xdg_toplevel::ResizeEdge>),
    Body,
    Label,
}

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum DecorationKey {
    Surface(smithay::reexports::wayland_server::backend::ObjectId),
    Suspended(crate::state::SuspendedId),
}

impl From<smithay::reexports::wayland_server::backend::ObjectId> for DecorationKey {
    fn from(id: smithay::reexports::wayland_server::backend::ObjectId) -> Self {
        DecorationKey::Surface(id)
    }
}

impl From<crate::state::SuspendedId> for DecorationKey {
    fn from(id: crate::state::SuspendedId) -> Self {
        DecorationKey::Suspended(id)
    }
}

impl WindowDecoration {
    pub fn new(width: i32, focused: bool, config: &DecorationConfig) -> Self {
        let scale = 1;
        let corner_radius = config.corner_radius;
        let (title_bar, glow) = draw_title_bar(
            width,
            focused,
            scale,
            "",
            false,
            true,
            corner_radius,
            config,
            None,
        );
        Self {
            title_bar,
            glow,
            width,
            focused,
            close_hovered: false,
            minimize_hovered: false,
            pin_hovered: false,
            scale,
            scale_percent: Some(100),
            title: String::new(),
            pinned: false,
            pin_button: true,
            corner_radius,
            motif: config.title_bar_motif,
            fonts_ready: asciiwm::text::fonts_ready(),
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub fn update(
        &mut self,
        width: i32,
        focused: bool,
        pinned: bool,
        scale: i32,
        floor: i32,
        texture_limit: i32,
        title: &str,
        corner_radius: i32,
        pin_percent: Option<u32>,
        config: &DecorationConfig,
    ) -> bool {
        let scale = bounded_scale(width, scale, floor, texture_limit);
        let fonts_ready = asciiwm::text::fonts_ready();
        if width == self.width
            && focused == self.focused
            && pinned == self.pinned
            && scale == self.scale
            && title == self.title
            && corner_radius == self.corner_radius
            && pin_percent == self.scale_percent
            && config.title_bar_motif == self.motif
            && fonts_ready == self.fonts_ready
        {
            return false;
        }
        self.width = width;
        self.focused = focused;
        self.pinned = pinned;
        self.scale = scale;
        self.corner_radius = corner_radius;
        self.scale_percent = pin_percent;
        self.motif = config.title_bar_motif;
        self.fonts_ready = fonts_ready;
        self.title.clear();
        self.title.push_str(title);
        self.redraw(config);
        true
    }

    pub fn redraw(&mut self, config: &DecorationConfig) {
        let title = self.shown_title();
        (self.title_bar, self.glow) = draw_title_bar(
            self.width,
            self.focused,
            self.scale,
            &title,
            self.pinned,
            self.pin_button,
            self.corner_radius,
            config,
            self.glow.as_ref(),
        );
    }

    pub fn shown_title(&self) -> String {
        if self.pin_hovered
            && let Some(percent) = self.scale_percent
        {
            return format!("{percent}%");
        }
        self.title.clone()
    }

    pub fn set_button_hovered(
        &mut self,
        close: bool,
        pin: bool,
        minimize: bool,
        config: &DecorationConfig,
    ) {
        if self.close_hovered != close
            || self.pin_hovered != pin
            || self.minimize_hovered != minimize
        {
            self.close_hovered = close;
            self.pin_hovered = pin;
            self.minimize_hovered = minimize;
            self.redraw(config);
        }
    }

    pub fn follow(&mut self, at: Point<f64, Logical>, zoom: f64, stir: f32, dt: f32) -> bool {
        let Some(glow) = self.glow.as_mut() else {
            return false;
        };
        let Some(columns) = glow.follow(at, zoom, stir, dt) else {
            return false;
        };
        let glow = &*glow;
        let _ = (self.title_bar.render())
            .draw(|pixels| Ok::<_, std::convert::Infallible>(vec![glow.paint(pixels, columns)]));
        true
    }

    pub fn cool(&mut self, dt: f32) -> bool {
        match self.glow.as_mut() {
            Some(glow) if !glow.is_dark() => glow.leave(),
            _ => return false,
        }
        self.follow(TitleGlow::AWAY.into(), 1.0, 0.0, dt)
    }

    pub fn glows_on(&self) -> bool {
        self.glow.as_ref().is_some_and(TitleGlow::is_alive)
    }
}

const CLOSE_BTN_RIGHT_PAD: i32 = 8;
const TITLE_TEXT_GAP: i32 = 6;
const PT_TO_PX: f32 = 4.0 / 3.0;
const CLOSE_BTN_STROKE: f64 = 0.05;
pub const MAX_BUFFER_EXTENT: i32 = 16384;

fn buffer_extent(logical: i32, s: i32) -> i32 {
    logical.max(1).saturating_mul(s).min(MAX_BUFFER_EXTENT)
}

pub fn bounded_scale(extent: i32, scale: i32, floor: i32, limit: i32) -> i32 {
    scale.min(limit / extent.max(1)).max(floor)
}

fn rgba_len(w: i32, h: i32) -> usize {
    usize::try_from(w)
        .ok()
        .zip(usize::try_from(h).ok())
        .and_then(|(w, h)| w.checked_mul(h)?.checked_mul(4))
        .expect("buffer sides are clamped")
}

pub fn close_button_rect(
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> Rectangle<f64, Logical> {
    let btn_size = f64::from(bar_height);
    Rectangle::new(
        Point::from((
            window_loc.x + f64::from(width) - btn_size - f64::from(CLOSE_BTN_RIGHT_PAD),
            window_loc.y - f64::from(bar_height),
        )),
        Size::from((btn_size, btn_size)),
    )
}

pub fn title_bar_contains(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> bool {
    let x = pos.x;
    let y = pos.y;
    let bar_top = window_loc.y - bar_height as f64;
    let bar_bottom = window_loc.y;
    let bar_left = window_loc.x;
    let bar_right = bar_left + width as f64;
    x >= bar_left
        && x < bar_right
        && y >= bar_top
        && y < bar_bottom
        && !close_button_contains(pos, window_loc, width, bar_height)
        && !maximize_button_contains(pos, window_loc, width, bar_height)
        && !pin_button_contains(pos, window_loc, width, bar_height)
        && !minimize_button_contains(pos, window_loc, width, bar_height)
}

pub fn pin_button_rect(
    window_loc: Point<f64, Logical>,
    _width: i32,
    bar_height: i32,
) -> Rectangle<f64, Logical> {
    let btn_size = f64::from(bar_height);
    Rectangle::new(
        Point::from((
            window_loc.x + f64::from(CLOSE_BTN_RIGHT_PAD),
            window_loc.y - btn_size,
        )),
        Size::from((btn_size, btn_size)),
    )
}

pub fn pin_button_contains(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> bool {
    let rect = pin_button_rect(window_loc, width, bar_height);
    pos.x >= rect.loc.x
        && pos.x < rect.loc.x + rect.size.w
        && pos.y >= rect.loc.y
        && pos.y < rect.loc.y + rect.size.h
}

pub fn maximize_button_rect(
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> Rectangle<f64, Logical> {
    let btn_size = f64::from(bar_height);
    let close = close_button_rect(window_loc, width, bar_height);
    Rectangle::new(
        Point::from((close.loc.x - btn_size, close.loc.y)),
        Size::from((btn_size, btn_size)),
    )
}

pub fn maximize_button_contains(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> bool {
    let rect = maximize_button_rect(window_loc, width, bar_height);
    pos.x >= rect.loc.x
        && pos.x < rect.loc.x + rect.size.w
        && pos.y >= rect.loc.y
        && pos.y < rect.loc.y + rect.size.h
}

pub fn minimize_button_rect(
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> Rectangle<f64, Logical> {
    let btn_size = f64::from(bar_height);
    let maximize = maximize_button_rect(window_loc, width, bar_height);
    Rectangle::new(
        Point::from((maximize.loc.x - btn_size, maximize.loc.y)),
        Size::from((btn_size, btn_size)),
    )
}

pub fn minimize_button_contains(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> bool {
    let rect = minimize_button_rect(window_loc, width, bar_height);
    pos.x >= rect.loc.x
        && pos.x < rect.loc.x + rect.size.w
        && pos.y >= rect.loc.y
        && pos.y < rect.loc.y + rect.size.h
}

pub fn close_button_contains(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    width: i32,
    bar_height: i32,
) -> bool {
    let rect = close_button_rect(window_loc, width, bar_height);
    pos.x >= rect.loc.x
        && pos.x < rect.loc.x + rect.size.w
        && pos.y >= rect.loc.y
        && pos.y < rect.loc.y + rect.size.h
}

pub fn resize_edge_at(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    window_size: Size<i32, Logical>,
    bar_height: i32,
    border_width: f64,
) -> Option<xdg_toplevel::ResizeEdge> {
    let left = window_loc.x - border_width;
    let right = window_loc.x + f64::from(window_size.w) + border_width;
    let top = window_loc.y - f64::from(bar_height) - border_width;
    let bottom = window_loc.y + f64::from(window_size.h) + border_width;

    if pos.x < left || pos.x >= right || pos.y < top || pos.y >= bottom {
        return None;
    }

    let inner_left = window_loc.x;
    let inner_right = window_loc.x + f64::from(window_size.w);
    let inner_top = window_loc.y - f64::from(bar_height);
    let inner_bottom = window_loc.y + f64::from(window_size.h);

    if pos.x >= inner_left && pos.x < inner_right && pos.y >= inner_top && pos.y < inner_bottom {
        return None;
    }

    let in_left = pos.x < inner_left;
    let in_right = pos.x >= inner_right;
    let in_top = pos.y < inner_top;
    let in_bottom = pos.y >= inner_bottom;
    edge_from_sides(in_left, in_right, in_top, in_bottom)
}

pub fn inner_resize_edge_at(
    pos: Point<f64, Logical>,
    window_loc: Point<f64, Logical>,
    window_size: Size<i32, Logical>,
    bar_height: i32,
    border_width: f64,
) -> Option<xdg_toplevel::ResizeEdge> {
    let frame = frame_rect(window_loc, window_size, bar_height);
    if !frame.contains(pos) {
        return None;
    }
    let bw_x = border_width.min(frame.size.w / 5.0);
    let bw_y = border_width.min(frame.size.h / 5.0);
    edge_from_sides(
        pos.x < frame.loc.x + bw_x,
        pos.x >= frame.loc.x + frame.size.w - bw_x,
        pos.y < frame.loc.y + bw_y,
        pos.y >= frame.loc.y + frame.size.h - bw_y,
    )
}

pub fn frame_rect(
    window_loc: Point<f64, Logical>,
    window_size: Size<i32, Logical>,
    bar_height: i32,
) -> Rectangle<f64, Logical> {
    Rectangle::new(
        Point::from((window_loc.x, window_loc.y - f64::from(bar_height))),
        Size::from((
            f64::from(window_size.w),
            f64::from(window_size.h + bar_height),
        )),
    )
}

pub fn frame_distance(frame: Rectangle<f64, Logical>, pos: Point<f64, Logical>) -> f64 {
    let dx = (frame.loc.x - pos.x).max(pos.x - (frame.loc.x + frame.size.w));
    let dy = (frame.loc.y - pos.y).max(pos.y - (frame.loc.y + frame.size.h));
    dx.max(dy).max(0.0)
}

fn edge_from_sides(
    in_left: bool,
    in_right: bool,
    in_top: bool,
    in_bottom: bool,
) -> Option<xdg_toplevel::ResizeEdge> {
    Some(match (in_left, in_right, in_top, in_bottom) {
        (true, _, true, _) => xdg_toplevel::ResizeEdge::TopLeft,
        (_, true, true, _) => xdg_toplevel::ResizeEdge::TopRight,
        (true, _, _, true) => xdg_toplevel::ResizeEdge::BottomLeft,
        (_, true, _, true) => xdg_toplevel::ResizeEdge::BottomRight,
        (true, _, _, _) => xdg_toplevel::ResizeEdge::Left,
        (_, true, _, _) => xdg_toplevel::ResizeEdge::Right,
        (_, _, true, _) => xdg_toplevel::ResizeEdge::Top,
        (_, _, _, true) => xdg_toplevel::ResizeEdge::Bottom,
        _ => return None,
    })
}

#[allow(clippy::too_many_arguments)]
fn draw_title_bar(
    width: i32,
    focused: bool,
    scale: i32,
    title: &str,
    pinned: bool,
    show_pin: bool,
    corner_radius: i32,
    config: &DecorationConfig,
    before: Option<&TitleGlow>,
) -> (MemoryRenderBuffer, Option<TitleGlow>) {
    let s = scale.max(1);
    let h = buffer_extent(config.title_bar_height, s);
    let w = buffer_extent(width, s);
    let bg = config.bg_color;
    let fg = config.fg_color;

    let mut pixels = vec![0u8; rgba_len(w, h)];

    if config.title_bar_motif == Some(TitleBarMotif::Caribbean) {
        let bar = draw_caribbean_title_bar(
            &mut pixels,
            w,
            h,
            s,
            focused,
            title,
            pinned,
            show_pin,
            corner_radius,
            config,
        );
        return (bar, None);
    }
    if let Some(motif) = config.title_bar_motif {
        let bar = draw_style_title_bar(
            &mut pixels,
            w,
            h,
            s,
            focused,
            title,
            pinned,
            show_pin,
            corner_radius,
            config,
            motif,
        );
        return (bar, None);
    }

    for y in 0..h {
        for x in 0..w {
            let idx = ((y * w + x) * 4) as usize;
            pixels[idx..][..4].copy_from_slice(&bar_fill(x, y, w, corner_radius * s, h, bg));
        }
    }

    if config.title_bar_style == TitleBarStyle::Ascii && asciiwm::text::fonts_ready() {
        let parts = ascii_line(w, h, s, focused, title, pinned, show_pin, config);
        let mut glow = TitleGlow::new((w, h), s, corner_radius, &parts, config);
        if let Some(glow) = &mut glow {
            if let Some(before) = before {
                glow.take_over(before);
            }
            glow.paint_all(&mut pixels);
        } else {
            for part in &parts {
                asciiwm::text::rasterize_into(
                    &mut pixels,
                    w,
                    h,
                    &part.text,
                    &config.font,
                    title_font_px(config, s),
                    config.font_weight,
                    part.color,
                    part.x,
                );
            }
        }
        let bar = MemoryRenderBuffer::from_slice(
            &pixels,
            Fourcc::Abgr8888,
            (w, h),
            s,
            Transform::Normal,
            None,
        );
        return (bar, glow);
    }

    let btn_size = h;
    let btn_x = w - btn_size - CLOSE_BTN_RIGHT_PAD * s;
    let margin = (btn_size as f64 * 0.37).round() as i32;
    let x0 = btn_x + margin;
    let y0 = margin;
    let x1 = btn_x + btn_size - margin;
    let y1 = h - margin;

    let line_w = btn_size as f64 * CLOSE_BTN_STROKE;
    draw_line(&mut pixels, w, x0, y0, x1, y1, fg, line_w);
    draw_line(&mut pixels, w, x0, y1, x1, y0, fg, line_w);

    if show_pin {
        let pm = (btn_size as f64 * 0.28).round().max(1.0) as i32;
        let lw = line_w * 0.65;
        let max_x = btn_x - btn_size;
        let qx0 = max_x + pm;
        let qy0 = pm;
        let qx1 = max_x + btn_size - pm;
        let qy1 = h - pm;
        draw_line(&mut pixels, w, qx0, qy0, qx1, qy0, fg, lw);
        draw_line(&mut pixels, w, qx0, qy1, qx1, qy1, fg, lw);
        draw_line(&mut pixels, w, qx0, qy0, qx0, qy1, fg, lw);
        draw_line(&mut pixels, w, qx1, qy0, qx1, qy1, fg, lw);

        let min_x = max_x - btn_size;
        let mx0 = min_x + pm;
        let mx1 = min_x + btn_size - pm;
        draw_line(&mut pixels, w, mx0, h / 2, mx1, h / 2, fg, lw);

        let pin_cx = (CLOSE_BTN_RIGHT_PAD * s) as f64 + btn_size as f64 / 2.0;
        let ring_cy = h as f64 * 0.38;
        let ring_r = (h as f64 * 0.16).round().max(1.5);
        let stem_top = (ring_cy + ring_r) as i32;
        let stem_bottom = (h as f64 - f64::from(pm)).max(f64::from(stem_top));
        draw_line(
            &mut pixels,
            w,
            pin_cx as i32,
            stem_top,
            pin_cx as i32,
            stem_bottom.ceil() as i32,
            fg,
            lw,
        );
        if pinned {
            draw_filled_circle(&mut pixels, w, pin_cx, ring_cy, ring_r, fg);
        } else {
            draw_ring(&mut pixels, w, pin_cx, ring_cy, ring_r, lw, fg);
        }
    }

    let left_pad = if show_pin {
        CLOSE_BTN_RIGHT_PAD * s + h + TITLE_TEXT_GAP * s
    } else {
        CLOSE_BTN_RIGHT_PAD * s + margin
    };
    let right_limit = if show_pin {
        btn_x - 2 * btn_size - TITLE_TEXT_GAP * s
    } else {
        btn_x - TITLE_TEXT_GAP * s
    };
    let available = right_limit - left_pad;
    if available > 0 && !title.is_empty() {
        let font_px = (config.font_size as f32 * PT_TO_PX * s as f32).max(1.0);
        let (text, text_w) =
            asciiwm::text::fit_text(title, &config.font, font_px, config.font_weight, available);
        let origin_x = match config.title_align {
            TitleAlign::Left => left_pad,
            TitleAlign::Center => ((w - text_w) / 2).min(right_limit - text_w).max(left_pad),
        };
        asciiwm::text::rasterize_into(
            &mut pixels,
            w,
            h,
            &text,
            &config.font,
            font_px,
            config.font_weight,
            fg,
            origin_x,
        );
    }

    let bar = MemoryRenderBuffer::from_slice(
        &pixels,
        Fourcc::Abgr8888,
        (w, h),
        s,
        Transform::Normal,
        None,
    );
    (bar, None)
}

const CARIBBEAN_OAK: [u8; 4] = [31, 27, 22, 255];
const CARIBBEAN_OAK_DIM: [u8; 4] = [24, 21, 17, 255];
const CARIBBEAN_GRAIN: [u8; 4] = [43, 35, 26, 140];
const CARIBBEAN_SEAM: [u8; 4] = [15, 12, 9, 160];
const CARIBBEAN_BRASS: [u8; 4] = [217, 154, 78, 255];
const CARIBBEAN_BRASS_DIM: [u8; 4] = [126, 106, 80, 255];
const CARIBBEAN_BRASS_LIGHT: [u8; 4] = [242, 194, 122, 220];
const CARIBBEAN_PARCHMENT: [u8; 4] = [232, 216, 180, 255];
const CARIBBEAN_INK: [u8; 4] = [42, 29, 20, 255];
const CARIBBEAN_WAX: [u8; 4] = [158, 59, 43, 255];
const CARIBBEAN_CREAM: [u8; 4] = [244, 233, 208, 255];
const CARIBBEAN_IRON: [u8; 4] = [107, 97, 82, 255];

fn caribbean_hash(a: u32, b: u32) -> u32 {
    let mut x = a
        .wrapping_mul(374_761_393)
        .wrapping_add(b.wrapping_mul(668_265_263));
    x = (x ^ (x >> 13)).wrapping_mul(1_274_126_177);
    x ^ (x >> 16)
}

fn caribbean_set(pixels: &mut [u8], w: i32, h: i32, x: i32, y: i32, color: [u8; 4]) {
    if x < 0 || y < 0 || x >= w || y >= h {
        return;
    }
    let idx = ((y * w + x) * 4) as usize;
    if idx + 3 < pixels.len() {
        pixels[idx..idx + 4].copy_from_slice(&color);
    }
}

#[allow(clippy::too_many_arguments)]
fn caribbean_fill_rect(
    pixels: &mut [u8],
    w: i32,
    h: i32,
    x0: i32,
    y0: i32,
    x1: i32,
    y1: i32,
    color: [u8; 4],
) {
    let x0 = x0.max(0);
    let y0 = y0.max(0);
    let x1 = x1.min(w);
    let y1 = y1.min(h);
    for y in y0..y1 {
        for x in x0..x1 {
            let idx = ((y * w + x) * 4) as usize;
            if idx + 3 < pixels.len() {
                blend(&mut pixels[idx..idx + 4], color, 255);
            }
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn caribbean_stud(
    pixels: &mut [u8],
    w: i32,
    h: i32,
    cx: f64,
    cy: f64,
    r: f64,
    s: i32,
    maximize: bool,
) {
    let stud = if maximize {
        [196, 142, 78, 255]
    } else {
        [176, 128, 72, 255]
    };
    draw_filled_circle(pixels, w, cx, cy, r, stud);
    draw_ring(
        pixels,
        w,
        cx,
        cy,
        r,
        (1.2 * s as f64).max(1.0),
        CARIBBEAN_INK,
    );
    let arm = r * 0.42;
    let lw = (1.6 * s as f64).max(1.2);
    if maximize {
        let x0 = (cx - arm).round() as i32;
        let x1 = (cx + arm).round() as i32;
        let y0 = (cy - arm).round() as i32;
        let y1 = (cy + arm).round() as i32;
        draw_line(pixels, w, x0, y0, x1, y0, CARIBBEAN_INK, lw);
        draw_line(pixels, w, x1, y0, x1, y1, CARIBBEAN_INK, lw);
        draw_line(pixels, w, x1, y1, x0, y1, CARIBBEAN_INK, lw);
        draw_line(pixels, w, x0, y1, x0, y0, CARIBBEAN_INK, lw);
    } else {
        draw_line(
            pixels,
            w,
            (cx - arm).round() as i32,
            cy.round() as i32,
            (cx + arm).round() as i32,
            cy.round() as i32,
            CARIBBEAN_INK,
            lw,
        );
    }
    let _ = h;
}

#[allow(clippy::too_many_arguments)]
fn draw_caribbean_title_bar(
    pixels: &mut [u8],
    w: i32,
    h: i32,
    s: i32,
    focused: bool,
    title: &str,
    pinned: bool,
    show_pin: bool,
    corner_radius: i32,
    config: &DecorationConfig,
) -> MemoryRenderBuffer {
    let oak = if focused { CARIBBEAN_OAK } else { CARIBBEAN_OAK_DIM };
    for y in 0..h {
        for x in 0..w {
            caribbean_set(pixels, w, h, x, y, oak);
        }
    }

    let sw = s.max(1) as f64;
    let brass = if focused {
        CARIBBEAN_BRASS
    } else {
        CARIBBEAN_BRASS_DIM
    };
    let grain = if focused {
        CARIBBEAN_GRAIN
    } else {
        [43, 35, 26, 90]
    };
    draw_line(pixels, w, 0, h / 3, w - 1, h / 3, grain, sw);
    draw_line(pixels, w, 0, 2 * h / 3, w - 1, 2 * h / 3, grain, sw);
    draw_line(pixels, w, 0, h / 2, w - 1, h / 2, CARIBBEAN_SEAM, sw);

    let top_rule = if focused {
        CARIBBEAN_BRASS_LIGHT
    } else {
        [126, 106, 80, 150]
    };
    draw_line(pixels, w, 0, 0, w - 1, 0, top_rule, 2.0 * sw);
    draw_line(pixels, w, 0, h - 1, w - 1, h - 1, brass, sw.max(1.0));

    let inset = 2 * s;
    let bracket = 5 * s;
    let bw = (1.4 * sw).max(1.4);
    for (cx, cy, dx, dy) in [
        (inset, inset, 1, 1),
        (w - 1 - inset, inset, -1, 1),
        (inset, h - 1 - inset, 1, -1),
        (w - 1 - inset, h - 1 - inset, -1, -1),
    ] {
        draw_line(pixels, w, cx, cy, cx + dx * bracket, cy, brass, bw);
        draw_line(pixels, w, cx, cy, cx, cy + dy * bracket, brass, bw);
    }

    let nail_r = (1.35 * sw).max(1.0);
    for nx in [inset + bracket + 5 * s, w - inset - bracket - 5 * s] {
        if nx > inset + bracket && nx < w - inset - bracket {
            draw_filled_circle(pixels, w, f64::from(nx), f64::from(h) / 2.0, nail_r, CARIBBEAN_IRON);
            draw_filled_circle(
                pixels,
                w,
                f64::from(nx) - nail_r * 0.3,
                f64::from(h) / 2.0 - nail_r * 0.3,
                nail_r * 0.35,
                [170, 156, 136, 180],
            );
        }
    }

    let btn_size = h;
    let btn_x = w - btn_size - CLOSE_BTN_RIGHT_PAD * s;
    let close_cx = btn_x as f64 + btn_size as f64 / 2.0;
    let cy = h as f64 / 2.0;
    let seal_r = (btn_size as f64 * 0.27).max(2.0);
    draw_filled_circle(pixels, w, close_cx, cy, seal_r, CARIBBEAN_WAX);
    draw_ring(
        pixels,
        w,
        close_cx,
        cy,
        seal_r - 0.8 * sw,
        1.2 * sw,
        [112, 38, 27, 255],
    );
    let arm = seal_r * 0.42;
    let cross = (1.8 * sw).max(1.4);
    draw_line(
        pixels,
        w,
        (close_cx - arm).round() as i32,
        cy.round() as i32,
        (close_cx + arm).round() as i32,
        cy.round() as i32,
        CARIBBEAN_CREAM,
        cross,
    );
    draw_line(
        pixels,
        w,
        close_cx.round() as i32,
        (cy - arm).round() as i32,
        close_cx.round() as i32,
        (cy + arm).round() as i32,
        CARIBBEAN_CREAM,
        cross,
    );

    let max_x0 = btn_x - btn_size;
    let min_x0 = max_x0 - btn_size;
    if show_pin {
        let stud_r = (btn_size as f64 * 0.21).max(2.0);
        caribbean_stud(
            pixels,
            w,
            h,
            max_x0 as f64 + btn_size as f64 / 2.0,
            cy,
            stud_r,
            s,
            true,
        );
        caribbean_stud(
            pixels,
            w,
            h,
            min_x0 as f64 + btn_size as f64 / 2.0,
            cy,
            stud_r,
            s,
            false,
        );
        let pin_cx = f64::from(CLOSE_BTN_RIGHT_PAD * s) + btn_size as f64 / 2.0;
        let ring_cy = h as f64 * 0.40;
        let ring_r = (h as f64 * 0.14).max(1.5);
        let stem_top = (ring_cy + ring_r).round() as i32;
        let stem_bottom = ((h as f64 * 0.68).round() as i32).max(stem_top);
        draw_line(
            pixels,
            w,
            pin_cx.round() as i32,
            stem_top,
            pin_cx.round() as i32,
            stem_bottom,
            brass,
            (1.6 * sw).max(1.2),
        );
        if pinned {
            draw_filled_circle(pixels, w, pin_cx, ring_cy, ring_r, CARIBBEAN_WAX);
            draw_ring(
                pixels,
                w,
                pin_cx,
                ring_cy,
                ring_r,
                1.2 * sw,
                brass,
            );
        } else {
            draw_ring(
                pixels,
                w,
                pin_cx,
                ring_cy,
                ring_r,
                (1.6 * sw).max(1.2),
                brass,
            );
        }
    }

    let margin = 2 * s;
    let left_pad = if show_pin {
        CLOSE_BTN_RIGHT_PAD * s + h + TITLE_TEXT_GAP * s
    } else {
        CLOSE_BTN_RIGHT_PAD * s + margin
    };
    let right_limit = if show_pin {
        btn_x - 2 * btn_size - TITLE_TEXT_GAP * s
    } else {
        btn_x - TITLE_TEXT_GAP * s
    };
    let available = right_limit - left_pad;
    if available > 0 && !title.is_empty() {
        let font_name = "IM FELL English";
        let font_px = (config.font_size as f32 * PT_TO_PX * s as f32).max(1.0);
        let inner_max = (available - 12 * s).max(1);
        let (text, text_w) = asciiwm::text::fit_text(
            title,
            font_name,
            font_px,
            config.font_weight,
            inner_max,
        );
        if !text.is_empty() {
            let ribbon_w = (text_w + 12 * s).clamp(8 * s, available.max(8 * s));
            let ribbon_h = ((h as f64) * 0.66).round().max(1.0) as i32;
            let center_x = match config.title_align {
                TitleAlign::Left => left_pad + ribbon_w / 2,
                TitleAlign::Center => (w / 2)
                    .min(right_limit - ribbon_w / 2)
                    .max(left_pad + ribbon_w / 2),
            };
            let rx = center_x - ribbon_w / 2;
            let ry = (h - ribbon_h) / 2;
            caribbean_fill_rect(
                pixels,
                w,
                h,
                rx + s,
                ry + s,
                rx + ribbon_w + s,
                ry + ribbon_h + s,
                [0, 0, 0, 80],
            );
            caribbean_fill_rect(
                pixels,
                w,
                h,
                rx,
                ry,
                rx + ribbon_w,
                ry + ribbon_h,
                CARIBBEAN_PARCHMENT,
            );
            let torn = (2 * s).max(1) as u32;
            for yy in ry..(ry + ribbon_h) {
                let lcut = (caribbean_hash(yy.max(0) as u32, 31) % (torn + 1)) as i32;
                let rcut = (caribbean_hash(yy.max(0) as u32, 97) % (torn + 1)) as i32;
                for dx in 0..lcut {
                    caribbean_set(pixels, w, h, rx + dx, yy, oak);
                }
                for dx in 0..rcut {
                    caribbean_set(pixels, w, h, rx + ribbon_w - 1 - dx, yy, oak);
                }
            }
            for xx in rx..(rx + ribbon_w) {
                let tcut = (caribbean_hash(xx.max(0) as u32, 53) % (torn / 2 + 1)) as i32;
                let bcut = (caribbean_hash(xx.max(0) as u32, 149) % (torn / 2 + 1)) as i32;
                for dy in 0..tcut {
                    caribbean_set(pixels, w, h, xx, ry + dy, oak);
                }
                for dy in 0..bcut {
                    caribbean_set(pixels, w, h, xx, ry + ribbon_h - 1 - dy, oak);
                }
            }
            draw_line(
                pixels,
                w,
                rx,
                ry,
                rx + ribbon_w - 1,
                ry,
                [58, 36, 20, 170],
                sw.max(1.0),
            );
            draw_line(
                pixels,
                w,
                rx,
                ry + ribbon_h - 1,
                rx + ribbon_w - 1,
                ry + ribbon_h - 1,
                [58, 36, 20, 170],
                sw.max(1.0),
            );
            let origin_x = center_x - text_w / 2;
            asciiwm::text::rasterize_into(
                pixels,
                w,
                h,
                &text,
                font_name,
                font_px,
                config.font_weight,
                CARIBBEAN_INK,
                origin_x,
            );
            let ux0 = origin_x.max(rx + 2 * s);
            let ux1 = (origin_x + text_w).min(rx + ribbon_w - 2 * s);
            if ux1 > ux0 {
                draw_line(
                    pixels,
                    w,
                    ux0,
                    (ry + ribbon_h - 2 * s).max(ry),
                    ux1,
                    (ry + ribbon_h - 2 * s).max(ry),
                    [58, 36, 20, 160],
                    sw.max(1.0),
                );
            }
        }
    }

    let radius = f64::from(corner_radius.max(0) * s);
    if radius > 0.0 {
        for y in 0..h {
            for x in 0..w {
                let a = corner_alpha_at(x, y, w, radius);
                if a < 1.0 {
                    let idx = ((y * w + x) * 4) as usize;
                    if idx + 3 < pixels.len() {
                        for c in 0..3 {
                            pixels[idx + c] = (f64::from(pixels[idx + c]) * a) as u8;
                        }
                        pixels[idx + 3] = (255.0 * a) as u8;
                    }
                }
            }
        }
    }

    MemoryRenderBuffer::from_slice(
        pixels,
        Fourcc::Abgr8888,
        (w, h),
        s,
        Transform::Normal,
        None,
    )
}

fn motif_rule(
    pixels: &mut [u8],
    w: i32,
    y: i32,
    x0: i32,
    x1: i32,
    color: [u8; 4],
    width: f64,
) {
    if x1 >= x0 {
        draw_line(pixels, w, x0, y, x1, y, color, width);
    }
}

fn motif_clear(pixels: &mut [u8], w: i32, h: i32, x: i32, y: i32) {
    if x >= 0 && y >= 0 && x < w && y < h {
        let idx = ((y * w + x) * 4) as usize;
        if idx + 3 < pixels.len() {
            pixels[idx..idx + 4].copy_from_slice(&[0, 0, 0, 0]);
        }
    }
}


/// Title font, weight and uppercase setting for one shell motif.
fn motif_type<'a>(motif: TitleBarMotif, config: &'a DecorationConfig) -> (&'a str, FontWeight, bool) {
    match motif {
        TitleBarMotif::Hud => ("JetBrains Mono", FontWeight::SemiBold, false),
        TitleBarMotif::Neon => ("Rubik", FontWeight::Medium, false),
        TitleBarMotif::Print => ("Old Standard TT", FontWeight::Bold, true),
        TitleBarMotif::Deco => ("Josefin Sans", FontWeight::SemiBold, true),
        TitleBarMotif::Observatory => ("IM FELL English SC", FontWeight::Normal, false),
        TitleBarMotif::Cusp => ("Grenze Gotisch", FontWeight::Medium, false),
        TitleBarMotif::Lume => ("B612", FontWeight::Bold, true),
        TitleBarMotif::Plate => ("Big Shoulders Stencil", FontWeight::Bold, true),
        TitleBarMotif::Pebble => ("Noto Serif CJK JP", FontWeight::Normal, false),
        TitleBarMotif::Zari => ("Eczar", FontWeight::SemiBold, false),
        TitleBarMotif::Crenel => ("Germania One", FontWeight::Normal, false),
        TitleBarMotif::Posture => ("Zen Old Mincho", FontWeight::Bold, false),
        TitleBarMotif::Thorn => ("Metamorphous", FontWeight::Normal, false),
        TitleBarMotif::Soft => ("Adwaita Sans", FontWeight::Light, false),
        TitleBarMotif::Pill => ("Adwaita Sans", FontWeight::Medium, false),
        TitleBarMotif::Seal => ("Noto Serif", FontWeight::Medium, false),
        TitleBarMotif::Caribbean => (config.font.as_str(), config.font_weight, false),
    }
}

#[allow(clippy::too_many_arguments)]
fn draw_style_title_bar(
    pixels: &mut [u8],
    w: i32,
    h: i32,
    s: i32,
    focused: bool,
    title: &str,
    pinned: bool,
    show_pin: bool,
    corner_radius: i32,
    config: &DecorationConfig,
    motif: TitleBarMotif,
) -> MemoryRenderBuffer {
    let sw = s.max(1) as f64;
    let bg = config.bg_color;
    let fg = config.fg_color;
    let bc = if focused {
        config.border_color_focused
    } else {
        config.border_color
    };
    let accent = [bc[0], bc[1], bc[2], 255];
    let rule = [bc[0], bc[1], bc[2], 200];
    let radius = corner_radius.max(0) * s;
    for y in 0..h {
        for x in 0..w {
            let idx = ((y * w + x) * 4) as usize;
            pixels[idx..][..4].copy_from_slice(&bar_fill(x, y, w, radius, h, bg));
        }
    }

    match motif {
        TitleBarMotif::Hud => {
            let cut = (5 * s).max(1);
            for y in 0..h {
                for x in 0..w {
                    let corner = (x + y < cut) || ((w - 1 - x) + (h - 1 - y) < cut);
                    if corner {
                        motif_clear(pixels, w, h, x, y);
                    }
                }
            }
            motif_rule(pixels, w, s, 0, w - 1, accent, 2.0 * sw);
            motif_rule(pixels, w, h - 2 * s, 0, w - 1, rule, sw);
            let step = (16 * s).max(4);
            let mut x = 6 * s;
            while x < w - 6 * s {
                draw_line(pixels, w, x, h - 1, x, h - 1 - 3 * s, rule, sw);
                x += step;
            }
        }
        TitleBarMotif::Neon => {
            let cut = (8 * s).max(1);
            for y in 0..h {
                for x in 0..w {
                    if (w - 1 - x) + y < cut || (w - 1 - x) + (h - 1 - y) < cut {
                        motif_clear(pixels, w, h, x, y);
                    }
                }
            }
            let cyan = [34, 230, 255, 255];
            motif_rule(pixels, w, 2 * s, 2 * s, w - 3 * s, accent, 1.4 * sw);
            motif_rule(pixels, w, h - 1 - 2 * s, 2 * s, w - 3 * s, accent, 1.4 * sw);
            motif_rule(pixels, w, s, 2 * s, w - 3 * s, cyan, sw);
            draw_line(pixels, w, 2 * s, 2 * s, 2 * s, h - 1 - 2 * s, cyan, sw);
            draw_line(
                pixels,
                w,
                w - 1 - 2 * s,
                2 * s,
                w - 1 - 2 * s,
                h - 1 - 2 * s,
                cyan,
                sw,
            );
        }
        TitleBarMotif::Print => {
            motif_rule(pixels, w, 2 * s, 0, w - 1, fg, 2.0 * sw);
            motif_rule(pixels, w, 4 * s, 4 * s, w - 5 * s, accent, sw);
            motif_rule(pixels, w, h - 1, 0, w - 1, fg, 1.5 * sw);
            let mark = 5 * s;
            draw_line(pixels, w, mark, 6 * s, mark, h - 4 * s, accent, 1.2 * sw);
            draw_line(
                pixels,
                w,
                w - 1 - mark,
                6 * s,
                w - 1 - mark,
                h - 4 * s,
                accent,
                1.2 * sw,
            );
        }
        TitleBarMotif::Deco => {
            motif_rule(pixels, w, 2 * s, 4 * s, w - 5 * s, accent, 1.4 * sw);
            motif_rule(pixels, w, h - 1 - 2 * s, 4 * s, w - 5 * s, accent, 1.4 * sw);
            for (cx, cy, dx, dy) in [
                (3 * s, 3 * s, 1, 1),
                (w - 1 - 3 * s, 3 * s, -1, 1),
                (3 * s, h - 1 - 3 * s, 1, -1),
                (w - 1 - 3 * s, h - 1 - 3 * s, -1, -1),
            ] {
                for (len, off) in [(8 * s, 0), (5 * s, 2 * s), (2 * s, 4 * s)] {
                    draw_line(
                        pixels,
                        w,
                        cx + dx * off,
                        cy + dy * off,
                        cx + dx * (off + len),
                        cy + dy * off,
                        accent,
                        1.2 * sw,
                    );
                    draw_line(
                        pixels,
                        w,
                        cx + dx * off,
                        cy + dy * off,
                        cx + dx * off,
                        cy + dy * (off + len),
                        accent,
                        1.2 * sw,
                    );
                }
            }
            let dot = (1.6 * sw).max(1.0);
            draw_filled_circle(pixels, w, (12 * s) as f64, h as f64 / 2.0, dot, accent);
            draw_filled_circle(
                pixels,
                w,
                (w - 1 - 12 * s) as f64,
                h as f64 / 2.0,
                dot,
                accent,
            );
        }
        TitleBarMotif::Observatory => {
            motif_rule(pixels, w, s, 0, w - 1, accent, 1.2 * sw);
            motif_rule(pixels, w, h - 1, 0, w - 1, accent, 1.2 * sw);
            let step = (6 * s).max(3);
            let mut x = 8 * s;
            let mut n = 0;
            while x < w - 8 * s {
                let tall = if n % 5 == 0 { 5 * s } else { 3 * s };
                draw_line(pixels, w, x, h - 1, x, h - 1 - tall, rule, sw);
                x += step;
                n += 1;
            }
            draw_ring(
                pixels,
                w,
                (10 * s) as f64,
                h as f64 / 2.0,
                (h as f64 * 0.18).max(2.0),
                (1.3 * sw).max(1.0),
                accent,
            );
        }
        TitleBarMotif::Cusp => {
            let cut = (3 * s).max(1);
            for y in 0..cut.min(h) {
                for x in 0..w {
                    if x < cut - y || w - 1 - x < cut - y {
                        motif_clear(pixels, w, h, x, y);
                    }
                }
            }
            let blue = [75, 123, 214, 255];
            motif_rule(pixels, w, s, 0, w - 1, accent, 1.5 * sw);
            motif_rule(pixels, w, 3 * s, 3 * s, w - 4 * s, blue, sw);
            motif_rule(pixels, w, h - 1, 0, w - 1, accent, 1.5 * sw);
            draw_line(pixels, w, 4 * s, 2 * s, 4 * s, h - 3 * s, accent, sw);
            draw_line(
                pixels,
                w,
                w - 1 - 4 * s,
                2 * s,
                w - 1 - 4 * s,
                h - 3 * s,
                accent,
                sw,
            );
        }
        TitleBarMotif::Lume => {
            motif_rule(pixels, w, s, 0, w - 1, accent, 2.0 * sw);
            motif_rule(pixels, w, h - 1, 0, w - 1, rule, sw);
            draw_ring(
                pixels,
                w,
                (10 * s) as f64,
                h as f64 / 2.0,
                (h as f64 * 0.18).max(2.0),
                (1.4 * sw).max(1.0),
                accent,
            );
        }
        TitleBarMotif::Plate => {
            let rust = [181, 83, 42, 255];
            motif_rule(pixels, w, s, 0, w - 1, rust, 1.5 * sw);
            let bolt = (1.6 * sw).max(1.0);
            for cy in [5 * s, h - 1 - 5 * s] {
                for cx in [5 * s, w - 1 - 5 * s] {
                    draw_filled_circle(pixels, w, cx as f64, cy as f64, bolt, accent);
                }
            }
            let band = (3 * s).max(1);
            let block = (4 * s).max(1);
            let mut x = 0;
            let mut on = false;
            while x < w {
                let color = if on { accent } else { rust };
                for yy in (h - band)..h {
                    for xx in x..(x + block).min(w) {
                        caribbean_set(pixels, w, h, xx, yy, color);
                    }
                }
                x += block;
                on = !on;
            }
        }
        TitleBarMotif::Pebble => {
            let edge = (10 * s).min(w / 4);
            motif_rule(pixels, w, s, edge, w - 1 - edge, accent, sw);
            draw_ring(
                pixels,
                w,
                (12 * s) as f64,
                h as f64 / 2.0,
                (h as f64 * 0.18).max(2.0),
                (1.5 * sw).max(1.0),
                accent,
            );
        }
        TitleBarMotif::Zari => {
            motif_rule(pixels, w, 2 * s, 0, w - 1, accent, 2.0 * sw);
            motif_rule(pixels, w, h - 1 - 2 * s, 0, w - 1, accent, 2.0 * sw);
            let red = [182, 58, 46, 255];
            motif_rule(pixels, w, 5 * s, 3 * s, w - 4 * s, red, sw);
            motif_rule(pixels, w, h - 1 - 5 * s, 3 * s, w - 4 * s, red, sw);
            let dot = (1.2 * sw).max(1.0);
            let mut x = 8 * s;
            while x < w - 4 * s {
                draw_filled_circle(pixels, w, x as f64, (h - 1 - 7 * s) as f64, dot, accent);
                x += 10 * s;
            }
        }
        TitleBarMotif::Crenel => {
            let block = (4 * s).max(2);
            let notch = (4 * s).max(1);
            let mut x = 0;
            let mut on = true;
            while x < w {
                if on {
                    for yy in 0..notch.min(h) {
                        for xx in x..(x + block).min(w) {
                            motif_clear(pixels, w, h, xx, yy);
                        }
                    }
                }
                x += block;
                on = !on;
            }
            motif_rule(pixels, w, h - 2 * s, 0, w - 1, accent, 2.0 * sw);
            let cx = 12 * s;
            let cy = h / 2;
            let r = (h / 6).max(2);
            draw_line(pixels, w, cx, cy - r, cx + r, cy, accent, 1.6 * sw);
            draw_line(pixels, w, cx + r, cy, cx, cy + r, accent, 1.6 * sw);
            draw_line(pixels, w, cx, cy + r, cx - r, cy, accent, 1.6 * sw);
            draw_line(pixels, w, cx - r, cy, cx, cy - r, accent, 1.6 * sw);
        }
        TitleBarMotif::Posture => {
            motif_rule(pixels, w, s, 0, w - 1, rule, sw);
            let bar_y = h - 3 * s;
            motif_rule(pixels, w, bar_y, 4 * s, w - 4 * s, rule, 2.0 * sw);
            let filled = (4 * s + (w - 8 * s) / 3).max(4 * s);
            motif_rule(pixels, w, bar_y, 4 * s, filled, accent, 2.0 * sw);
            let red = [224, 70, 58, 255];
            let cx = (12 * s) as f64;
            let cy = h as f64 / 2.0;
            let r = (h as f64 * 0.17).max(2.0);
            draw_filled_circle(pixels, w, cx, cy, r, red);
            draw_filled_circle(pixels, w, cx, cy, r * 0.4, [240, 232, 220, 255]);
        }
        TitleBarMotif::Thorn => {
            motif_rule(pixels, w, h - 1, 0, w - 1, accent, 1.5 * sw);
            let dot = sw.max(1.0);
            let mut x = 8 * s;
            while x < w - 8 * s {
                draw_filled_circle(pixels, w, x as f64, (2 * s) as f64, dot, accent);
                x += 12 * s;
            }
            let cx = 12 * s;
            let cy = h / 2;
            let arm = (4 * s).max(2);
            draw_line(pixels, w, cx - arm, cy, cx + arm, cy, accent, 1.4 * sw);
            draw_line(pixels, w, cx, cy - arm, cx, cy + arm, accent, 1.4 * sw);
        }
        TitleBarMotif::Soft => {
            let faint = [
                ((u16::from(bg[0]) + u16::from(fg[0])) / 2) as u8,
                ((u16::from(bg[1]) + u16::from(fg[1])) / 2) as u8,
                ((u16::from(bg[2]) + u16::from(fg[2])) / 2) as u8,
                255,
            ];
            motif_rule(pixels, w, h - 1, 10 * s, w - 1 - 10 * s, faint, sw);
        }
        TitleBarMotif::Pill => {
            motif_rule(pixels, w, s, 6 * s, w - 7 * s, accent, sw);
            motif_rule(pixels, w, h - 1, 6 * s, w - 7 * s, accent, sw);
            let cy = h as f64 / 2.0;
            draw_ring(
                pixels,
                w,
                (11 * s) as f64,
                cy,
                (h as f64 * 0.18).max(2.0),
                (1.3 * sw).max(1.0),
                accent,
            );
            let dot = (1.2 * sw).max(1.0);
            draw_filled_circle(pixels, w, (22 * s) as f64, cy, dot, accent);
            draw_filled_circle(pixels, w, (27 * s) as f64, h as f64 * 0.35, dot * 0.7, accent);
            draw_filled_circle(pixels, w, (27 * s) as f64, h as f64 * 0.65, dot * 0.7, accent);
        }
        TitleBarMotif::Seal => {
            motif_rule(pixels, w, 2 * s, 2 * s, w - 3 * s, accent, 1.2 * sw);
            motif_rule(pixels, w, h - 1 - 2 * s, 2 * s, w - 3 * s, accent, 1.2 * sw);
            draw_line(pixels, w, 2 * s, 2 * s, 2 * s, h - 1 - 2 * s, accent, 1.2 * sw);
            draw_line(
                pixels,
                w,
                w - 1 - 2 * s,
                2 * s,
                w - 1 - 2 * s,
                h - 1 - 2 * s,
                accent,
                1.2 * sw,
            );
            let m = (6 * s).max(2);
            let size = (5 * s).max(2);
            let x0 = m;
            let y0 = (h - size) / 2;
            caribbean_fill_rect(pixels, w, h, x0, y0, x0 + size, y0 + size, accent);
            caribbean_fill_rect(
                pixels,
                w,
                h,
                x0 + size / 4,
                y0 + size / 4,
                x0 + size - size / 4,
                y0 + size - size / 4,
                bg,
            );
        }
        TitleBarMotif::Caribbean => {}
    }

    let btn_size = h;
    let btn_x = w - btn_size - CLOSE_BTN_RIGHT_PAD * s;
    let margin = (btn_size as f64 * 0.37).round() as i32;
    let x0 = btn_x + margin;
    let y0 = margin;
    let x1 = btn_x + btn_size - margin;
    let y1 = h - margin;
    let line_w = btn_size as f64 * CLOSE_BTN_STROKE;
    draw_line(pixels, w, x0, y0, x1, y1, fg, line_w);
    draw_line(pixels, w, x0, y1, x1, y0, fg, line_w);

    if show_pin {
        let pm = (btn_size as f64 * 0.28).round().max(1.0) as i32;
        let lw = line_w * 0.65;
        let max_x = btn_x - btn_size;
        let qx0 = max_x + pm;
        let qy0 = pm;
        let qx1 = max_x + btn_size - pm;
        let qy1 = h - pm;
        draw_line(pixels, w, qx0, qy0, qx1, qy0, fg, lw);
        draw_line(pixels, w, qx0, qy1, qx1, qy1, fg, lw);
        draw_line(pixels, w, qx0, qy0, qx0, qy1, fg, lw);
        draw_line(pixels, w, qx1, qy0, qx1, qy1, fg, lw);
        let min_x = max_x - btn_size;
        let mx0 = min_x + pm;
        let mx1 = min_x + btn_size - pm;
        draw_line(pixels, w, mx0, h / 2, mx1, h / 2, fg, lw);
        let pin_cx = (CLOSE_BTN_RIGHT_PAD * s) as f64 + btn_size as f64 / 2.0;
        let ring_cy = h as f64 * 0.38;
        let ring_r = (h as f64 * 0.16).round().max(1.5);
        let stem_top = (ring_cy + ring_r) as i32;
        let stem_bottom = (h as f64 - f64::from(pm)).max(f64::from(stem_top));
        draw_line(
            pixels,
            w,
            pin_cx as i32,
            stem_top,
            pin_cx as i32,
            stem_bottom.ceil() as i32,
            fg,
            lw,
        );
        if pinned {
            draw_filled_circle(pixels, w, pin_cx, ring_cy, ring_r, fg);
        } else {
            draw_ring(pixels, w, pin_cx, ring_cy, ring_r, lw, fg);
        }
    }

    let left_pad = if show_pin {
        CLOSE_BTN_RIGHT_PAD * s + h + TITLE_TEXT_GAP * s
    } else {
        CLOSE_BTN_RIGHT_PAD * s + margin
    };
    let right_limit = if show_pin {
        btn_x - 2 * btn_size - TITLE_TEXT_GAP * s
    } else {
        btn_x - TITLE_TEXT_GAP * s
    };
    let available = right_limit - left_pad;
    if available > 0 && !title.is_empty() {
        let (font_name, weight, caps) = motif_type(motif, config);
        let text: std::borrow::Cow<'_, str> = if caps {
            std::borrow::Cow::Owned(title.to_uppercase())
        } else {
            std::borrow::Cow::Borrowed(title)
        };
        let font_px = (config.font_size as f32 * PT_TO_PX * s as f32).max(1.0);
        let (fitted, text_w) = asciiwm::text::fit_text(
            text.as_ref(),
            font_name,
            font_px,
            weight,
            available,
        );
        let origin_x = match config.title_align {
            TitleAlign::Left => left_pad,
            TitleAlign::Center => ((w - text_w) / 2).min(right_limit - text_w).max(left_pad),
        };
        asciiwm::text::rasterize_into(
            pixels,
            w,
            h,
            &fitted,
            font_name,
            font_px,
            weight,
            fg,
            origin_x,
        );
    }

    MemoryRenderBuffer::from_slice(
        pixels,
        Fourcc::Abgr8888,
        (w, h),
        s,
        Transform::Normal,
        None,
    )
}

pub(crate) fn bar_fill(x: i32, y: i32, w: i32, radius: i32, h: i32, bg: [u8; 4]) -> [u8; 4] {
    let radius = f64::from(radius).min(f64::from(w) / 2.0).min(f64::from(h));
    let alpha = corner_alpha_at(x, y, w, radius);
    bg.map(|v| (f64::from(v) * alpha) as u8)
}

pub(crate) fn blend(pixel: &mut [u8], color: [u8; 4], ink: u8) {
    if ink == 0 {
        return;
    }
    let a = f32::from(ink) * f32::from(color[3]) / (255.0 * 255.0);
    for (v, c) in pixel.iter_mut().zip([color[0], color[1], color[2], 255]) {
        *v = (f32::from(c) * a + f32::from(*v) * (1.0 - a)) as u8;
    }
}

pub(crate) fn title_font_px(config: &DecorationConfig, s: i32) -> f32 {
    (config.font_size as f32 * PT_TO_PX * s as f32).max(1.0)
}

pub(crate) struct TitlePart {
    pub text: String,
    pub x: i32,
    pub color: [u8; 4],
    pub rule: bool,
}

fn ascii_line(
    w: i32,
    h: i32,
    s: i32,
    focused: bool,
    title: &str,
    pinned: bool,
    show_pin: bool,
    config: &DecorationConfig,
) -> Vec<TitlePart> {
    let font_px = title_font_px(config, s);
    let measure =
        |text: &str| asciiwm::text::measure(text, &config.font, font_px, config.font_weight);
    let mut parts = Vec::new();
    let mut put = |text: &str, x: i32, color: [u8; 4], rule: bool| {
        parts.push(TitlePart {
            text: text.to_owned(),
            x,
            color,
            rule,
        });
    };
    let fg = config.fg_color;
    let share = if focused { 0.75 } else { 0.4 };
    let faint = [fg[0], fg[1], fg[2], (f64::from(fg[3]) * share) as u8];

    let btn_x = w - h - CLOSE_BTN_RIGHT_PAD * s;
    put("[x]", btn_x + (h - measure("[x]")) / 2, fg, false);
    let max_x = btn_x - h;
    let min_x = max_x - h;
    if show_pin {
        put("[+]", max_x + (h - measure("[+]")) / 2, fg, false);
        put("[_]", min_x + (h - measure("[_]")) / 2, fg, false);
        let pin_text = if pinned { "[*]" } else { "[p]" };
        put(
            pin_text,
            CLOSE_BTN_RIGHT_PAD * s + (h - measure(pin_text)) / 2,
            fg,
            false,
        );
    }

    let dash = if focused { "=" } else { "-" };
    let step = (f64::from(measure(&dash.repeat(32))) / 32.0).max(1.0);
    let rule = |from: i32, to: i32| dash.repeat((f64::from(to - from) / step).max(0.0) as usize);
    let left = if show_pin {
        CLOSE_BTN_RIGHT_PAD * s + h + TITLE_TEXT_GAP * s
    } else {
        2 * CLOSE_BTN_RIGHT_PAD * s
    };
    let right = if show_pin { min_x } else { btn_x };
    if right <= left {
        return parts;
    }
    let lead = format!("+{}", dash.repeat(2));
    let start = left + measure(&lead);
    let (text, text_w) = asciiwm::text::fit_text(
        title,
        &config.font,
        font_px,
        config.font_weight,
        right - start - measure("[  ]") - measure(dash),
    );
    if text.is_empty() {
        put(&(lead + &rule(start, right)), left, faint, true);
        return parts;
    }
    let label_w = text_w + measure("[  ]");
    let at = match config.title_align {
        TitleAlign::Left => start,
        TitleAlign::Center => ((w - label_w) / 2).min(right - label_w).max(start),
    };
    put(&(lead + &rule(start, at)), left, faint, true);
    put(&format!("[ {text} ]"), at, fg, false);
    put(&rule(at + label_w, right), at + label_w, faint, true);
    parts
}

fn corner_alpha_at(x: i32, y: i32, w: i32, r: f64) -> f64 {
    if r <= 0.0 {
        return 1.0;
    }
    let px = x as f64 + 0.5;
    let py = y as f64 + 0.5;

    if px < r && py < r {
        let dx = r - px;
        let dy = r - py;
        let dist = (dx * dx + dy * dy).sqrt();
        let t = (dist - r + 0.5).clamp(0.0, 1.0);
        return 1.0 - t * t * (3.0 - 2.0 * t);
    }
    let right_edge = w as f64;
    if px > right_edge - r && py < r {
        let dx = px - (right_edge - r);
        let dy = r - py;
        let dist = (dx * dx + dy * dy).sqrt();
        let t = (dist - r + 0.5).clamp(0.0, 1.0);
        return 1.0 - t * t * (3.0 - 2.0 * t);
    }
    1.0
}

fn draw_filled_circle(pixels: &mut [u8], stride: i32, cx: f64, cy: f64, r: f64, color: [u8; 4]) {
    let height = pixels.len() as i32 / (stride * 4);
    let x_min = (cx - r - 1.0).floor().max(0.0) as i32;
    let x_max = (cx + r + 1.0).ceil().min(stride as f64) as i32;
    let y_min = (cy - r - 1.0).floor().max(0.0) as i32;
    let y_max = (cy + r + 1.0).ceil().min(height as f64) as i32;
    for py in y_min..y_max {
        for px in x_min..x_max {
            let dx = px as f64 + 0.5 - cx;
            let dy = py as f64 + 0.5 - cy;
            let dist = (dx * dx + dy * dy).sqrt();
            let cov = (r + 0.5 - dist).clamp(0.0, 1.0);
            if cov <= 0.0 {
                continue;
            }
            let idx = ((py * stride + px) * 4) as usize;
            if idx + 3 >= pixels.len() {
                continue;
            }
            let a = (color[3] as f64 / 255.0 * cov).min(1.0);
            let inv_a = 1.0 - a;
            pixels[idx] = (color[0] as f64 * a + pixels[idx] as f64 * inv_a) as u8;
            pixels[idx + 1] = (color[1] as f64 * a + pixels[idx + 1] as f64 * inv_a) as u8;
            pixels[idx + 2] = (color[2] as f64 * a + pixels[idx + 2] as f64 * inv_a) as u8;
            pixels[idx + 3] =
                (pixels[idx + 3] as f64 + a * 255.0 * (1.0 - pixels[idx + 3] as f64 / 255.0)) as u8;
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn draw_ring(
    pixels: &mut [u8],
    stride: i32,
    cx: f64,
    cy: f64,
    r: f64,
    thickness: f64,
    color: [u8; 4],
) {
    let height = pixels.len() as i32 / (stride * 4);
    let x_min = (cx - r - 1.0).floor().max(0.0) as i32;
    let x_max = (cx + r + 1.0).ceil().min(stride as f64) as i32;
    let y_min = (cy - r - 1.0).floor().max(0.0) as i32;
    let y_max = (cy + r + 1.0).ceil().min(height as f64) as i32;
    let half = thickness * 0.5 + 0.5;
    for py in y_min..y_max {
        for px in x_min..x_max {
            let dx = px as f64 + 0.5 - cx;
            let dy = py as f64 + 0.5 - cy;
            let dist = (dx * dx + dy * dy).sqrt();
            let cov = (half - (dist - r).abs()).clamp(0.0, 1.0);
            if cov <= 0.0 {
                continue;
            }
            let idx = ((py * stride + px) * 4) as usize;
            if idx + 3 >= pixels.len() {
                continue;
            }
            let a = (color[3] as f64 / 255.0 * cov).min(1.0);
            let inv_a = 1.0 - a;
            pixels[idx] = (color[0] as f64 * a + pixels[idx] as f64 * inv_a) as u8;
            pixels[idx + 1] = (color[1] as f64 * a + pixels[idx + 1] as f64 * inv_a) as u8;
            pixels[idx + 2] = (color[2] as f64 * a + pixels[idx + 2] as f64 * inv_a) as u8;
            pixels[idx + 3] =
                (pixels[idx + 3] as f64 + a * 255.0 * (1.0 - pixels[idx + 3] as f64 / 255.0)) as u8;
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn draw_line(
    pixels: &mut [u8],
    stride: i32,
    x0: i32,
    y0: i32,
    x1: i32,
    y1: i32,
    color: [u8; 4],
    line_width: f64,
) {
    let pad = (line_width * 0.5 + 1.0).ceil() as i32;
    let min_x = x0.min(x1) - pad;
    let max_x = x0.max(x1) + pad;
    let min_y = y0.min(y1) - pad;
    let max_y = y0.max(y1) + pad;

    let dx = (x1 - x0) as f64;
    let dy = (y1 - y0) as f64;
    let len = (dx * dx + dy * dy).sqrt();
    if len < 0.001 {
        return;
    }

    for py in min_y..=max_y {
        for px in min_x..=max_x {
            let t = ((px as f64 - x0 as f64) * dx + (py as f64 - y0 as f64) * dy) / (len * len);
            let t = t.clamp(0.0, 1.0);
            let proj_x = x0 as f64 + t * dx;
            let proj_y = y0 as f64 + t * dy;
            let dist = ((px as f64 - proj_x).powi(2) + (py as f64 - proj_y).powi(2)).sqrt();
            let aa = (1.0 - (dist - line_width * 0.5).max(0.0) / 0.8).clamp(0.0, 1.0);
            if aa > 0.0 {
                let idx = ((py * stride + px) * 4) as usize;
                if idx + 3 < pixels.len() {
                    let a = (color[3] as f64 / 255.0 * aa).min(1.0);
                    let inv_a = 1.0 - a;
                    pixels[idx] = (color[0] as f64 * a + pixels[idx] as f64 * inv_a) as u8;
                    pixels[idx + 1] = (color[1] as f64 * a + pixels[idx + 1] as f64 * inv_a) as u8;
                    pixels[idx + 2] = (color[2] as f64 * a + pixels[idx + 2] as f64 * inv_a) as u8;
                    pixels[idx + 3] = (pixels[idx + 3] as f64
                        + a * 255.0 * (1.0 - pixels[idx + 3] as f64 / 255.0))
                        as u8;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use xdg_toplevel::ResizeEdge;

    fn loc(x: i32, y: i32) -> Point<f64, Logical> {
        Point::from((f64::from(x), f64::from(y)))
    }
    fn pt(x: f64, y: f64) -> Point<f64, Logical> {
        Point::from((x, y))
    }
    fn sz(w: i32, h: i32) -> Size<i32, Logical> {
        Size::from((w, h))
    }

    const PAD: i32 = CLOSE_BTN_RIGHT_PAD;

    fn pixel_at(buf: &mut MemoryRenderBuffer, x: i32, y: i32, stride_px: i32) -> [u8; 4] {
        let mut out = [0u8; 4];
        buf.render()
            .draw(|pixels| {
                let idx = ((y * stride_px + x) * 4) as usize;
                out.copy_from_slice(&pixels[idx..idx + 4]);
                Ok::<_, std::convert::Infallible>(Vec::new())
            })
            .unwrap();
        out
    }

    fn byte_len(buf: &mut MemoryRenderBuffer) -> usize {
        let mut len = 0;
        buf.render()
            .draw(|pixels| {
                len = pixels.len();
                Ok::<_, std::convert::Infallible>(Vec::new())
            })
            .unwrap();
        len
    }

    #[test]
    fn title_bar_for_a_window_past_the_buffer_cap_stays_within_it() {
        let config = DecorationConfig::default();
        let s = 2;
        let mut bar = draw_title_bar(30_000_000, true, s, "title", false, true, 8, &config, None).0;
        let h = (config.title_bar_height * s) as usize;
        assert_eq!(byte_len(&mut bar), MAX_BUFFER_EXTENT as usize * h * 4);
    }

    #[test]
    fn title_bar_with_zero_corner_radius_has_opaque_top_left_pixel() {
        let config = DecorationConfig::default();
        let mut bar = draw_title_bar(200, true, 1, "", false, true, 0, &config, None).0;
        assert_eq!(pixel_at(&mut bar, 0, 0, 200)[3], config.bg_color[3]);
    }

    #[test]
    fn title_bar_with_rounded_corners_has_transparent_top_left_pixel() {
        let config = DecorationConfig::default();
        let mut bar = draw_title_bar(200, true, 1, "", false, true, 16, &config, None).0;
        assert_eq!(pixel_at(&mut bar, 0, 0, 200)[3], 0);
    }

    #[test]
    fn minimize_button_sits_left_of_maximize_and_takes_its_own_hit_area() {
        let loc = loc(0, 100);
        let minimize = minimize_button_rect(loc, 400, 25);
        let maximize = maximize_button_rect(loc, 400, 25);
        let close = close_button_rect(loc, 400, 25);
        assert_eq!(minimize.loc.x + minimize.size.w, maximize.loc.x);
        assert_eq!(maximize.loc.x + maximize.size.w, close.loc.x);
        let inside = pt(
            minimize.loc.x + minimize.size.w / 2.0,
            minimize.loc.y + minimize.size.h / 2.0,
        );
        assert!(minimize_button_contains(inside, loc, 400, 25));
        assert!(!maximize_button_contains(inside, loc, 400, 25));
        assert!(!close_button_contains(inside, loc, 400, 25));
        assert!(!title_bar_contains(inside, loc, 400, 25));
        let on_max = pt(
            maximize.loc.x + maximize.size.w / 2.0,
            maximize.loc.y + maximize.size.h / 2.0,
        );
        assert!(maximize_button_contains(on_max, loc, 400, 25));
        assert!(!title_bar_contains(on_max, loc, 400, 25));
    }

    #[test]
    fn hovering_the_pin_button_shows_the_scale_percentage() {
        let config = DecorationConfig::default();
        let mut deco = WindowDecoration::new(300, true, &config);
        deco.update(
            300,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "Notes",
            8,
            Some(100),
            &config,
        );
        deco.set_button_hovered(false, true, false, &config);
        assert_eq!(deco.shown_title(), "100%");
        assert!(deco.update(
            270,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "Notes",
            8,
            Some(90),
            &config,
        ));
        assert_eq!(deco.shown_title(), "90%");
        assert!(!deco.update(
            270,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "Notes",
            8,
            Some(90),
            &config,
        ));
        deco.set_button_hovered(false, false, false, &config);
        assert_eq!(deco.shown_title(), "Notes");
    }

    #[test]
    fn decoration_update_rebuilds_when_only_corner_radius_changes() {
        let config = DecorationConfig::default();
        let mut deco = WindowDecoration::new(200, true, &config);
        deco.update(
            200,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "",
            config.corner_radius,
            None,
            &config,
        );
        assert!(!deco.update(
            200,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "",
            config.corner_radius,
            None,
            &config
        ));
        assert!(deco.update(
            200,
            true,
            false,
            1,
            1,
            MAX_BUFFER_EXTENT,
            "",
            0,
            None,
            &config
        ));
        assert_eq!(deco.corner_radius, 0);
    }

    #[test]
    fn caribbean_title_bar_renders_cached_and_rebuilds_on_title_or_motif_change() {
        let (loaded, scanned) = std::sync::mpsc::channel();
        asciiwm::text::warm_fonts(move || {
            let _ = loaded.send(());
        });
        scanned
            .recv_timeout(std::time::Duration::from_secs(60))
            .expect("the font scan finishes");
        let mut config = DecorationConfig::default();
        config.title_bar_height = 28;
        config.corner_radius = 4;
        config.title_bar_motif = Some(TitleBarMotif::Caribbean);
        let mut deco = WindowDecoration::new(320, true, &config);
        let update = |deco: &mut WindowDecoration, title: &str, config: &DecorationConfig| {
            deco.update(
                320,
                true,
                false,
                1,
                1,
                MAX_BUFFER_EXTENT,
                title,
                config.corner_radius,
                None,
                config,
            )
        };
        assert!(update(&mut deco, "Black Pearl", &config));
        assert_eq!(pixel_at(&mut deco.title_bar, 0, 0, 320)[3], 0);
        assert_eq!(pixel_at(&mut deco.title_bar, 40, 14, 320)[3], 255);
        assert!(!update(&mut deco, "Black Pearl", &config));
        let checksum = |buf: &mut MemoryRenderBuffer| {
            let mut sum = 0u64;
            buf.render()
                .draw(|pixels| {
                    for (i, byte) in pixels.iter().enumerate() {
                        sum = sum.wrapping_add(u64::from(*byte).wrapping_mul(i as u64 + 1));
                    }
                    Ok::<_, std::convert::Infallible>(Vec::new())
                })
                .unwrap();
            sum
        };
        let before = checksum(&mut deco.title_bar);
        assert!(update(&mut deco, "Queen Anne's Revenge", &config));
        let after = checksum(&mut deco.title_bar);
        assert_ne!(before, after);
        let plain = DecorationConfig {
            title_bar_motif: None,
            ..config.clone()
        };
        assert!(update(&mut deco, "Queen Anne's Revenge", &plain));
        let plain_sum = checksum(&mut deco.title_bar);
        assert_ne!(after, plain_sum);
        assert!(update(&mut deco, "Queen Anne's Revenge", &config));
    }

    #[test]
    fn caribbean_title_bar_survives_a_narrow_bar() {
        let mut config = DecorationConfig::default();
        config.title_bar_height = 28;
        config.corner_radius = 4;
        config.title_bar_motif = Some(TitleBarMotif::Caribbean);
        let mut bar = draw_title_bar(24, true, 1, "Too long for this bar", true, true, 4, &config, None).0;
        assert_eq!(byte_len(&mut bar), (24 * 28 * 4) as usize);
    }

    #[test]
    fn style_title_bars_render_for_every_motif() {
        let motifs = [
            TitleBarMotif::Hud,
            TitleBarMotif::Neon,
            TitleBarMotif::Print,
            TitleBarMotif::Deco,
            TitleBarMotif::Observatory,
            TitleBarMotif::Cusp,
            TitleBarMotif::Lume,
            TitleBarMotif::Plate,
            TitleBarMotif::Pebble,
            TitleBarMotif::Zari,
            TitleBarMotif::Crenel,
            TitleBarMotif::Posture,
            TitleBarMotif::Thorn,
            TitleBarMotif::Soft,
            TitleBarMotif::Pill,
            TitleBarMotif::Seal,
        ];
        for motif in motifs {
            let mut config = DecorationConfig::default();
            config.title_bar_height = 28;
            config.corner_radius = 4;
            config.border_color = [0x33, 0x41, 0x5a, 255];
            config.border_color_focused = [0xff, 0xb0, 0x00, 255];
            config.title_bar_motif = Some(motif);
            let (mut bar, _) = draw_title_bar(
                320,
                true,
                1,
                "Theme window",
                true,
                true,
                4,
                &config,
                None,
            );
            assert_eq!(byte_len(&mut bar), (320 * 28 * 4) as usize, "{motif:?}");
            let mut filled = false;
            bar.render()
                .draw(|pixels| {
                    filled = pixels.chunks_exact(4).any(|p| p[3] == 255);
                    Ok::<_, std::convert::Infallible>(Vec::new())
                })
                .unwrap();
            assert!(filled, "{motif:?} draws pixels");
            let mut narrow = draw_title_bar(
                24,
                false,
                1,
                "Too long for this bar",
                false,
                true,
                0,
                &config,
                None,
            )
            .0;
            assert_eq!(byte_len(&mut narrow), (24 * 28 * 4) as usize, "{motif:?}");
        }
    }

    #[test]
    fn a_title_bar_too_wide_for_its_scale_is_drawn_at_the_largest_that_fits() {
        let (loaded, scanned) = std::sync::mpsc::channel();
        asciiwm::text::warm_fonts(move || {
            let _ = loaded.send(());
        });
        scanned
            .recv_timeout(std::time::Duration::from_secs(60))
            .expect("the font scan finishes");
        let config = DecorationConfig::default();
        let mut deco = WindowDecoration::new(5000, true, &config);
        deco.update(
            5000,
            true,
            false,
            4,
            1,
            MAX_BUFFER_EXTENT,
            "",
            8,
            None,
            &config,
        );
        let redrawn = deco.update(
            5000,
            true,
            false,
            4,
            1,
            MAX_BUFFER_EXTENT,
            "",
            8,
            None,
            &config,
        );

        let h = (config.title_bar_height * 3) as usize;
        assert_eq!(
            (deco.scale, byte_len(&mut deco.title_bar), redrawn),
            (3, 5000 * 3 * h * 4, false)
        );
    }

    #[test]
    fn a_bar_is_bounded_to_the_largest_scale_that_fits_the_limit_and_never_below_the_floor() {
        let at = |width, floor, limit| bounded_scale(width, 4, floor, limit);
        assert_eq!(
            [
                at(2000, 1, 8192),
                at(3000, 1, 8192),
                at(5000, 1, 8192),
                at(5000, 2, 8192),
                at(2000, 1, 16384),
            ],
            [4, 2, 1, 2, 4]
        );
    }

    #[test]
    fn a_title_bar_too_wide_at_its_floor_is_drawn_clamped_at_the_floor() {
        let config = DecorationConfig::default();
        let mut deco = WindowDecoration::new(20_000, true, &config);
        deco.update(
            20_000,
            true,
            false,
            4,
            2,
            MAX_BUFFER_EXTENT,
            "",
            8,
            None,
            &config,
        );

        let h = (config.title_bar_height * 2) as usize;
        assert_eq!(
            (deco.scale, byte_len(&mut deco.title_bar)),
            (2, MAX_BUFFER_EXTENT as usize * h * 4)
        );
    }

    #[test]
    fn close_button_rect_dimensions_are_bar_height_by_bar_height() {
        let r = close_button_rect(loc(0, 100), 400, 25);
        assert_eq!(r.size.w, 25.0);
        assert_eq!(r.size.h, 25.0);
    }

    #[test]
    fn close_button_rect_top_is_bar_height_above_window_loc() {
        let r = close_button_rect(loc(0, 100), 400, 25);
        assert_eq!(r.loc.y, f64::from(100 - 25));
    }

    #[test]
    fn close_button_rect_right_edge_is_width_minus_pad_from_window_left() {
        let r = close_button_rect(loc(50, 200), 400, 25);
        assert_eq!(r.loc.x + r.size.w, f64::from(50 + 400 - PAD));
    }

    #[test]
    fn close_button_rect_works_with_negative_canvas_coords() {
        let r = close_button_rect(loc(-300, -100), 200, 25);
        assert_eq!(r.size.w, 25.0);
        assert_eq!(r.size.h, 25.0);
        assert_eq!(r.loc.y, f64::from(-100 - 25));
        assert_eq!(r.loc.x + r.size.w, f64::from(-300 + 200 - PAD));
    }

    #[test]
    fn title_bar_contains_point_in_bar_body_returns_true() {
        assert!(title_bar_contains(pt(100.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_in_close_button_area_returns_false() {
        assert!(!title_bar_contains(pt(370.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_above_bar_returns_false() {
        assert!(!title_bar_contains(pt(100.0, 74.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_at_bar_top_boundary_returns_true() {
        assert!(title_bar_contains(pt(100.0, 75.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_at_bar_bottom_boundary_returns_false() {
        assert!(!title_bar_contains(pt(100.0, 100.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_left_of_window_returns_false() {
        assert!(!title_bar_contains(pt(-1.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_at_left_boundary_returns_true() {
        assert!(title_bar_contains(pt(0.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_at_bar_right_edge_returns_false() {
        assert!(!title_bar_contains(pt(400.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn title_bar_contains_point_in_right_pad_strip_returns_true() {
        let strip = 400.0 - PAD as f64 / 2.0;
        assert!(title_bar_contains(pt(strip, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn pin_button_sits_at_the_left_end_and_takes_its_own_hit_area() {
        let loc = loc(0, 100);
        let pin = pin_button_rect(loc, 400, 25);
        let minimize = minimize_button_rect(loc, 400, 25);
        assert_eq!(pin.size.w, 25.0);
        assert_eq!(pin.size.h, 25.0);
        assert_eq!(pin.loc.x, loc.x + f64::from(PAD));
        assert_eq!(pin.loc.y, f64::from(100 - 25));
        assert!(pin.loc.x + pin.size.w < minimize.loc.x);
        let inside = pt(pin.loc.x + 1.0, pin.loc.y + 1.0);
        assert!(pin_button_contains(inside, loc, 400, 25));
        assert!(!title_bar_contains(inside, loc, 400, 25));
        assert!(!maximize_button_contains(inside, loc, 400, 25));
        assert!(!close_button_contains(inside, loc, 400, 25));
    }

    #[test]
    fn close_button_contains_point_inside_returns_true() {
        assert!(close_button_contains(pt(370.0, 80.0), loc(0, 100), 400, 25));
    }

    #[test]
    fn close_button_contains_point_in_bar_body_returns_false() {
        assert!(!close_button_contains(
            pt(100.0, 80.0),
            loc(0, 100),
            400,
            25
        ));
    }

    #[test]
    fn close_button_contains_point_above_bar_returns_false() {
        assert!(!close_button_contains(
            pt(370.0, 74.0),
            loc(0, 100),
            400,
            25
        ));
    }

    #[test]
    fn close_button_contains_point_below_bar_returns_false() {
        assert!(!close_button_contains(
            pt(370.0, 100.0),
            loc(0, 100),
            400,
            25
        ));
    }

    #[test]
    fn title_bar_and_close_button_cover_disjoint_regions() {
        let in_close = pt(370.0, 80.0);
        assert!(close_button_contains(in_close, loc(0, 100), 400, 25));
        assert!(!title_bar_contains(in_close, loc(0, 100), 400, 25));

        let in_body = pt(100.0, 80.0);
        assert!(title_bar_contains(in_body, loc(0, 100), 400, 25));
        assert!(!close_button_contains(in_body, loc(0, 100), 400, 25));
    }

    fn edge_at(px: f64, py: f64) -> Option<ResizeEdge> {
        resize_edge_at(pt(px, py), loc(100, 200), sz(300, 400), 25, 8.0)
    }

    #[test]
    fn resize_edge_inside_window_body_returns_none() {
        assert_eq!(edge_at(200.0, 300.0), None);
    }

    #[test]
    fn resize_edge_inside_title_bar_returns_none() {
        assert_eq!(edge_at(200.0, 185.0), None);
    }

    #[test]
    fn resize_edge_outside_outer_bbox_returns_none() {
        assert_eq!(edge_at(200.0, 100.0), None);
        assert_eq!(edge_at(500.0, 300.0), None);
    }

    #[test]
    fn resize_edge_top_border_above_title_bar_returns_top() {
        assert_eq!(edge_at(200.0, 170.0), Some(ResizeEdge::Top));
    }

    #[test]
    fn resize_edge_bottom_border_returns_bottom() {
        assert_eq!(edge_at(200.0, 603.0), Some(ResizeEdge::Bottom));
    }

    #[test]
    fn resize_edge_left_border_returns_left() {
        assert_eq!(edge_at(95.0, 300.0), Some(ResizeEdge::Left));
    }

    #[test]
    fn resize_edge_right_border_returns_right() {
        assert_eq!(edge_at(403.0, 300.0), Some(ResizeEdge::Right));
    }

    #[test]
    fn resize_edge_top_left_corner_returns_top_left() {
        assert_eq!(edge_at(95.0, 170.0), Some(ResizeEdge::TopLeft));
    }

    #[test]
    fn resize_edge_top_right_corner_returns_top_right() {
        assert_eq!(edge_at(403.0, 170.0), Some(ResizeEdge::TopRight));
    }

    #[test]
    fn resize_edge_bottom_left_corner_returns_bottom_left() {
        assert_eq!(edge_at(95.0, 603.0), Some(ResizeEdge::BottomLeft));
    }

    #[test]
    fn resize_edge_bottom_right_corner_returns_bottom_right() {
        assert_eq!(edge_at(403.0, 603.0), Some(ResizeEdge::BottomRight));
    }
}
