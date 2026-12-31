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

### Optional art direction

A theme may add optional fields. A theme without them renders exactly as its style
family does today; missing or invalid values fall back to the family tokens.

- `motif`: a token set in `lib/widgets/design.py` `MOTIFS` (`caribbean`) that layers
  texture, shape, typography and an icon pack over the style family.
- `icon_pack`: name of an SVG icon directory in `lib/assets/themes/<pack>/icons/`
  (`ink-pirate`). A missing file or loader falls back to the family icon.
- `accent2`: optional second accent (`#rrggbb`) used by ornaments, shadows and
  highlights; falls back to `accent`.
- `fonts`: optional `display`, `brand`, `title`, `ui` and `mono` family names layered
  over the family fonts. Only plain family names are accepted; others are ignored.
- `title_bar_motif`: optional window title-bar renderer written to
  `[decorations] title_bar_motif` (`caribbean`); `none` keeps `title_bar_style`.

`awmlib.theme_motif()`, `theme_icon_pack()`, `theme_fonts()` and
`theme_title_bar_motif()` read these fields with validation. `apply_theme()` writes
`title_bar_motif` to `config.toml` and clears it when the next theme has none.

### Ink Caribbean pilot

Ink is the first theme using the motif layer: `motif: "caribbean"`,
`icon_pack: "ink-pirate"`, `title_bar_motif: "caribbean"` and fonts Pirata One /
IM Fell English.

- **Fonts:** `assets/fonts/PirataOne-Regular.ttf`, `IMFeENrm28P.ttf` and
  `IMFeENit28P.ttf` ship with their OFL licences. `design.load_fonts()` registers
  every bundled `.ttf`/`.otf`; the compositor loads `<root>/assets/fonts` into its
  cosmic-text database at startup.
- **Icons:** `lib/assets/themes/ink-pirate/icons/*.svg` are original 24x24 glyphs
  with rounded 1.8 px strokes. `dotmatrix.draw_icon()` uses the pack when a symbol
  maps to one of its files, rasterises/recolours once per `(symbol, size, colour)`,
  and falls back to the family vector or dot icon when the file or SVG loader is
  missing.
- **Title bar:** `TitleBarMotif::Caribbean` draws oak planks with grain, brass corner
  brackets and nails, a torn parchment ribbon with IM FELL English ink text, a wax-seal
  close button and brass minimise/maximise studs. The standard close, maximise,
  minimise and pin rectangles stay the hit boxes.
- **Surfaces:** `design.motif_bar_css()` and `design.motif_card_css()` layer oak
  islands, the wax/lantern focused-app highlight and charcoal-paper cards over the
  `paper` family.
- **Install and checks:** `install.sh` copies `assets/fonts/*` and
  `lib/assets/themes/*`. Visual check list: calm, focused and unfocused windows;
  long titles and narrow bars; bar and dock islands; cards and menus; hover and
  active states; 1x and 2x UI scale.

### Shell motifs

`hud`, `neon-noir`, `broadsheet`, `art-deco`, `observatory`, `cathedral`, `abyss`,
`wasteland`, `wabi-sabi`, `devaloka`, `siege`, `sekiro`, `grimoire`, `still`,
`astral` and `cave-abode` follow `dhrruvsharma/shell` closely: each one sets its
own `accent2`, its own `fonts` (display, brand, title, UI, mono), a dedicated title-bar
motif in `compositor/src/decorations.rs` (font, weight and uppercase per motif) and
a matching surface and ornament set in `design._motif_look()`. See
`docs/THEMES_SHELL.md` section 6 for the mapping table.

`caelestia` and `caelestia-light` follow `caelestia-dots/shell`: the Material You
rose and plum palettes, Google Sans Flex (bundled with its OFL licence), pill keys,
24–28 px panel radii and soft elevation instead of borders. Both use the shared
`caelestia` motif and the `pill` title bar. See `docs/THEMES_CAELESTIA.md`.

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

### Terminal shell (8 themes)

Graphical terminal family added from the TUI shell prototype: the shared
`phosphor` drawing tokens (monospace type, square frames, scanlines, line icons)
with one fixed palette each. They switch from Settings > Themes, from
`awm theme NAME`, or from the command palette (`awmw palette`, `mod+k`), which lists
the current theme first, then every other theme, "Follow wallpaper" and next/previous.

| Theme | Mode | Bar bg | Accent |
| --- | --- | --- | --- |
| Terminal Phosphore | dark | `#050806` | `#8ce99a` pale green |
| Cyber Noir | dark | `#0b0d11` | `#38bdf8` sky blue |
| Cyberdeck | dark | `#16181a` | `#ff6a1a` orange |
| Avionique HUD | dark | `#040807` | `#34d399` emerald |
| PDA Tactique | dark | `#121511` | `#eab308` amber-yellow |
| Mainframe 3270 | dark | `#000000` | `#f8f8f8` white |
| Blueprint | dark | `#081c36` | `#7dd3fc` pale blue |
| E-Ink Papier | light | `#ebe7df` | `#c2410c` burnt orange |

### brutal (2 themes)

Thick 3 px borders, hard offset shadows, 0 px corners, heavy sans titles, saturated
flat accents, bold 1.3x line icons, high contrast, no blur, no gradients.

| Theme | Mode | Bar bg | Accent | Windows |
| --- | --- | --- | --- | --- |
| Brutal | light | `#f2efe6` | `#d92d00` | 0 px, 3 px black, plain, no shadow |
| Brutal Ink | dark | `#0d0d0d` | `#ffd400` | 0 px, 3 px bone, plain, no shadow |

### shell-inspired motifs (16 themes)

These themes take their directions from the looks of `dhrruvsharma/shell`
(documented in `docs/THEMES_SHELL.md`). Each one adds a `motif` (bar, dock, card
and menu rules in `lib/widgets/design.py`) and a `title_bar_motif` (procedural
title bar in `compositor/src/decorations.rs`). Colours are fixed palettes and
follow the same contrast floors as every other theme.

| Theme | Family | Mode | Motif / title bar | Accent |
| --- | --- | --- | --- | --- |
| HUD | slate | dark | `hud` / `hud` | `#ffb000` amber |
| Neon Noir | slate | dark | `neon` / `neon` | `#ff2fb3` magenta |
| Broadsheet | paper | light | `print` / `print` | `#b3261e` spot red |
| Art Deco | slate | dark | `deco` / `deco` | `#c9a227` gilt |
| Observatory | paper | dark | `observatory` / `observatory` | `#b98a3e` brass |
| Cathedral | paper | dark | `cathedral` / `cusp` | `#b0304a` jewel red |
| Abyss | slate | dark | `abyss` / `lume` | `#86e0d1` lume teal |
| Wasteland | brutal | dark | `wasteland` / `plate` | `#ffb000` hazard amber |
| Wabi-sabi | paper | light | `wabi-sabi` / `pebble` | `#8a6f4d` earth |
| Devaloka | paper | dark | `devaloka` / `zari` | `#f2a33a` marigold |
| Siege | brutal | dark | `siege` / `crenel` | `#d0363f` heraldic red |
| Sekiro | paper | dark | `sekiro` / `posture` | `#e0463a` deathblow red |
| Grimoire | paper | dark | `grimoire` / `thorn` | `#8fd14f` witchfire |
| Still | paper | dark | `still` / `soft` | `#9aa0a6` soft grey |
| Astral | slate | dark | `astral` / `pill` | `#7aa2ff` nebula blue |
| Cave Abode | paper | light | `cave-abode` / `seal` | `#3f6b4f` jade |

`title_bar_motif` accepts `none`, `caribbean`, and the motif names above. A theme
without its motif falls back to the plain family titles; no asset is required.

## Bar layouts

The status bar has four switchable arrangements. Pick one in Settings > Bar > Layout,
from the command palette, or with `awm bar NAME`. The default is `islands`, the
original floating look.

| Layout | Command | Look |
| --- | --- | --- |
| Boxed | `awm bar boxed` | One outer frame around every part, no shadows between parts |
| Tmux | `awm bar tmux` | One strip with segment separators, a tinted first segment and an accent edge |
| Floating islands | `awm bar islands` | Separate rounded islands with shadows |
| Minimal HUD | `awm bar hud` | Transparent backgrounds with one thin rule and faint separators |

`awm bar next` and `awm bar prev` cycle through the four layouts. The bar restarts
its style without a restart; ASCII bar mode keeps the characters visible in every
layout. Bar profiles also save the chosen layout.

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
A concrete redesign plan for all shipped themes, including the Caribbean pirate direction for Ink, lives in `docs/THEMES_REDESIGN.md`.
A plan for new themes inspired by `dhrruvsharma/shell` (HUD, Neon Noir, Broadsheet, Art Deco, Cathedral…) lives in `docs/THEMES_SHELL.md`.
