# Themes

AWM v2 is one terminal style: JetBrains Mono everywhere, thin 1 px frame rules,
2 px window/card corners, 4 px floating islands, square controls and flat depth.
Themes only change the palette and accents. They are described in `themes.json`
(shipped as `compositor/themes.json`, installed as `$AWM_ROOT/themes.json`).

The old 41 themes, their style families, motifs, custom fonts and icon packs were
removed. Any unknown or missing `style`, `motif`, `fonts` or `title_bar_motif`
field is ignored: every theme draws with the terminal (`phosphor`) tokens.

## Shipped themes

Exactly seven themes ship with AWM v2. **Cyber Noir** is the default when no
theme is chosen (and for the `Cyber Noir default` entry in Settings and the palette).

| Key | Name | Mode | Bar bg | Canvas | Accent | Accent 2 | Accent 3 | Danger |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cyber` | Cyber Noir | dark | `#10131a` | `#0b0d11` | `#38bdf8` | `#34d399` | `#f59e0b` | `#f43f5e` |
| `cyberdeck` | Cyberdeck Industriel | dark | `#1e2024` | `#16181a` | `#ff5500` | `#4ade80` | `#fbbf24` | `#ef4444` |
| `avionique` | Avionique HUD | dark | `#07100e` | `#040807` | `#10b981` | `#34d399` | `#f59e0b` | `#f43f5e` |
| `tactique` | PDA Tactique | dark | `#191d17` | `#121511` | `#eab308` | `#84cc16` | `#f97316` | `#ef4444` |
| `mainframe` | Mainframe 3270 | dark | `#080808` | `#000000` | `#ffffff` | `#3b82f6` | `#ef4444` | `#ef4444` |
| `blueprint` | Blueprint Technique | dark | `#0b2545` | `#081c36` | `#7dd3fc` | `#6ee7b7` | `#fde047` | `#fb7185` |
| `eink` | E-Ink Papier | light | `#f5f2eb` | `#ebe7df` | `#c2410c` | `#0f766e` | `#b45309` | `#b91c1c` |

Every theme also has `raised`, `hover`, `text`, `dim` and `line` bar colours.
Windows use the theme bar background/text, `corner_radius: 2`,
`title_bar_style: "plain"`, `shadow: true`, a 1 px border (3 px for Mainframe 3270)
and the theme accent as the focused border. E-Ink keeps ink `#181a1c` for its
focused window border.

## Theme contract

The tests in `tests/test_tools.py` enforce these rules.

- **Identity**: `name`, `about`, `mode` (`light` or `dark`), `style` (`phosphor` only).
- **Bar**: `bg`, `raised`, `text`, `dim`, `line`, `hover`, `canvas`, all `#rrggbb`.
- **Accents**: `accent`, `accent2`, `accent3` and `danger`, all `#rrggbb`.
  The theme accent colours LEDs, active states, sliders, meters, focus rings and
  focused window borders; the wallpaper never overrides it.
- **Windows**: `bg_color`, `fg_color`, `corner_radius` (2), `title_bar_style` (`plain`),
  `border_width` (1, or 3 for Mainframe), `border_color`, `border_color_focused`,
  `shadow` (true).
- **Readability**: on the bar background, `text` contrast is at least 10:1, `dim`
  at least 4:1 and `accent` at least 2.4:1 (WCAG relative luminance).

## Terminal look (all widgets)

`lib/widgets/design.py` holds the single token set used by the bar, dock, launcher,
Settings, dashboard, HUD, jump overlay, cards, buttons, fields, switches, sliders,
scrollbars and progress bars:

- fonts: `'JetBrains Mono','DejaVu Sans Mono',monospace` for UI, titles, brands and numbers;
- corners: 2 px panels/cards/items/fields/pills, 4 px floating islands, square sliders/switches;
- borders: 1 px cards, islands and buttons; no CRT scanlines by default; no glow; line icons;
- palette tokens: `SURFACE`, `RAISED`, `RAISED_HOVER`, `INK` (canvas), `BORDER`,
  `TEXT`, `MUTED`, `LED`, `ACCENT2`, `WARN` (accent3), `DANGER`.

`design.apply_palette()` forces the terminal style and accepts any old `style`,
`motif` or `fonts` arguments without applying them. `apply_theme()` writes the window
fields and clears `title_bar_motif`; `apply_theme('')` restores Cyber Noir.

## Bar layouts

The bar has four layouts, switched from Settings > Look, `awm bar NAME`, or the command
palette (`mod+k`). **Boxed** is the default.

| Layout | Look |
| --- | --- |
| `boxed` | Full-width bar panel with a 1 px rule; modules on panel-alt blocks with 1 px borders. |
| `tmux` | Flat bar with a bottom rule; the active window is a solid accent segment with canvas text. |
| `hud` | Translucent panel at 86 % with a 1 px border and accent underline on active items. |
| `islands` | Floating 4 px islands with 1 px borders and soft shadow; compact terminal buttons. |

`awmlib.bar_layout()` falls back to `boxed` for unknown values.

## Switching themes

- **Settings > Look**: theme cards show the seven palettes plus the Cyber Noir default and Custom.
- **CLI**: `awm theme cyber`, `awm theme default`, `awm theme next`, `awm theme prev`, `awm theme NAME`.
- **Command palette**: `awmw palette` (`mod+k`) lists the current theme first, then the
  other themes, `Cyber Noir default`, next and previous; labels show the mode and `terminal`.
