# Themes

AsciiWm looks are described in `themes.json` (shipped as `compositor/themes.json` and
installed as `$AWM_ROOT/themes.json`). Each entry carries a `name`, an `about` line, a
`mode` (`light` or `dark`), a `style` family, the `bar` palette, an `accent` and the
`windows` colours and frame shape.

Settings > Look groups the list by mode: Wallpaper and Custom first, then **Light
themes** and **Dark themes**. A theme without a `mode` field is classified by the
brightness of its panel colour (`awmlib.theme_mode`), so older files keep working. A
theme without a `style` field is drawn in `dotmatrix`, so older files keep working too.

## The theme contract

A theme is complete when every part is filled in. The tests in `tests/test_tools.py`
check each rule below.

- **Identity**: `name`, `about` (one plain sentence), `mode` (`light` or `dark`),
  `style` (one of `awmlib.THEME_STYLES`).
- **Bar**: five colours, `bg`, `raised`, `text`, `dim`, `line`, all `#rrggbb`.
- **Accent**: one `#rrggbb` colour. It colours the LED/text states, sliders, meters,
  focus rings and focused window borders. Never a second accent.
- **Windows**: `bg_color`, `fg_color`, `corner_radius` (int), `title_bar_style`
  (`plain` or `ascii`), `border_width` (int), `border_color`, `border_color_focused`,
  `shadow` (bool). `plain` means a text title bar with a border; `ascii` means the
  dot-matrix character title bar of the dotmatrix family.
- **Readability**: on the bar background, `text` contrast is at least 10:1, `dim` at
  least 4:1 and `accent` at least 2.4:1 (WCAG relative luminance).

One style family is one coherent set of drawing tokens. A style is implemented once in
`lib/widgets/design.py` and reaches every surface: the bar and dock (`bar_skin.py`),
cards and sheets (`design.card_css`), the launcher (`menu.py`), Settings
(`settings.py`), icons and meters (`dotmatrix.py`), and the window frames through the
`windows` fields of each theme.

### Style tokens

| Token | Role |
| --- | --- |
| `font_display`, `font_ui`, `font_brand`, `font_mono` | title/clock/numbers, body, brand line, monospace |
| `display_weight`, `title_weight` | weight of display numbers and titles |
| `radius_panel/card/item/field/pill/island/slider/switch` | corner radii in px |
| `card_border`, `island_border`, `button_border` | rule and frame thickness in px |
| `shadow_card`, `shadow_panel`, `shadow_island` | CSS shadows (`{edge}` is the border colour) |
| `glow` | soft halo around icons |
| `icon_style` | `dot` (dot-matrix erasterised icons) or `line` (plain stroke icons) |
| `icon_stroke` | stroke width factor for line icons |
| `scanline` | CRT scanlines over panels |
| `dotted_text` | whether the dot-matrix brightness setting dims text |

## Shipped families

### dotmatrix (original, 6 themes)

The Ferron x dot-matrix look: bitmap/LED icons, dotted sliders and meters, character
titles in window bars, soft glow, Doto display numbers, Geist body text, 18-22 px
corners.

| Theme | Mode | Accent |
| --- | --- | --- |
| Lickintosh | light | `#0a84ff` blue |
| Sakura | light | `#ff5f96` petal pink |
| Midnight | dark | `#86e0d1` teal |
| Lickintosh Dark | dark | `#0a84ff` blue |
| Forest | dark | `#62d99a` leaf green |
| Amber | dark | `#ffb454` sunset amber |

### paper (2 themes)

Flat matte panels, no glow, no glass, humanist serif titles, 4 px corners, 1 px rules,
plain stroke icons, square sliders and switches, plain text window bars. A quiet look
for reading and office work.

| Theme | Mode | Bar bg | Accent | Windows |
| --- | --- | --- | --- | --- |
| Paper | light | `#f4efe4` | `#a8431f` red ink | 4 px, 1 px rule, plain, shadow |
| Ink | dark | `#1f1b16` | `#d99a4e` ochre | 4 px, 1 px rule, plain, shadow |

### slate (2 themes)

Neutral flat everyday UI: 8 px rounded corners, one soft shadow layer, outline stroke
icons, compact title bars, no character patterns.

| Theme | Mode | Bar bg | Accent | Windows |
| --- | --- | --- | --- | --- |
| Slate | light | `#eceef2` | `#2f6fde` blue | 8 px, 1 px rule, plain, shadow |
| Graphite | dark | `#17191d` | `#6ea8ff` light blue | 8 px, 1 px rule, plain, shadow |

### phosphor (3 themes)

Terminal screens: monospace everywhere, scanlines over panels, 0 px corners, bright
phosphor accent, glowing line icons, no shadows, 1 px frame.

| Theme | Mode | Bar bg | Accent |
| --- | --- | --- | --- |
| Phosphor Green | dark | `#06120a` | `#4dff88` |
| Amber CRT | dark | `#150d03` | `#ffb000` |
| Paper CRT | light | `#eef2e6` | `#1f8a4c` |

### brutal (2 themes)

Thick 3 px borders, hard offset shadows, 0 px corners, heavy sans titles, saturated
flat accents, bold 1.3x line icons, high contrast, no blur, no gradients.

| Theme | Mode | Bar bg | Accent | Windows |
| --- | --- | --- | --- | --- |
| Brutal | light | `#f2efe6` | `#d92d00` | 0 px, 3 px black, plain, no shadow |
| Brutal Ink | dark | `#0d0d0d` | `#ffd400` | 0 px, 3 px bone, plain, no shadow |

## Quality checks

`tests/test_tools.py` enforces:

1. every entry has all window fields with the right types, all bar colours and the
   accent as `#rrggbb`, and a known `style`;
2. every shipped theme keeps its `name`, `about`, `mode` and `style`;
3. the contrast floors above hold for every shipped theme;
4. each style family changes the real drawing tokens in `design.py`, and each theme's
   `style` selects its family through `awmlib.theme_style()`.

## Adding a theme or a family

1. Pick an existing family and add one entry to `compositor/themes.json` with the
   complete contract; check the contrast floors.
2. For a new family, add its token set to `STYLES` in `lib/widgets/design.py`, add the
   name to `awmlib.THEME_STYLES`, then add the entries and a section here.
3. Update `example` tests and run `python3 -m unittest discover tests`.

Window animation styles (pop, fade, fold, burn, genie, drop, shatter) stay independent
of the theme family.
