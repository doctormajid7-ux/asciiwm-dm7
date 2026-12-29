use smithay::input::keyboard::xkb;

/// Compile a keymap for `layout` (such as "us" or "us,de") the way the seat does.
pub(super) fn compile_keymap(layout: &str) -> xkb::Keymap {
    let context = xkb::Context::new(xkb::CONTEXT_NO_FLAGS);
    xkb::Keymap::new_from_names(
        &context,
        "",
        "",
        layout,
        "",
        None,
        xkb::KEYMAP_COMPILE_NO_FLAGS,
    )
    .expect("compile a keymap")
}
