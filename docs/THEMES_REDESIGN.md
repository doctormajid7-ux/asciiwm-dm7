# Theme redesign plan

This is a design and implementation plan for the 15 shipped themes. It does not change
the current themes. The goal is to give each family a real visual identity while keeping
the theme contract in `docs/THEMES.md`: stable names, modes and style families, the
WCAG contrast floors, and one accent colour per theme.

## 1. Shared architecture: a motif layer over the five families

Today `style` selects one of five token sets (`dotmatrix`, `paper`, `slate`, `phosphor`,
`brutal`) in `lib/widgets/design.py`. `compositor/themes.json` carries colours and window
fields; `awmlib.apply_theme()` writes those fields to `config.toml`; `bar_skin.py`,
`widgets/bar.py`, `widgets/dock.py` and `dotmatrix.py` draw the shell; the Rust compositor
draws window frames and title bars in `decorations.rs`.

To add art direction without duplicating five families, add an optional `motif` block to
a theme entry and keep the base family tokens as the fallback:

```json
"motif": "caribbean",
"icon_pack": "ink-pirate",
"title_bar_motif": "caribbean",
"fonts": {"display": "Pirata One", "brand": "Pirata One", "title": "IM Fell English"}
```

Rules:

- A theme without these fields renders exactly as it does today.
- `motif` selects extra design tokens (`design.MOTIFS`) for surfaces: texture, border
  ornaments, bar/dock shape, card edge, active marker, title-bar renderer and icon pack.
- `icon_pack` selects an SVG icon directory (`lib/assets/themes/<pack>/icons/`). If an
  icon or the SVG loader is missing, the current dot/line icon from `dotmatrix.py` is used.
- `title_bar_motif` is a new optional `[decorations]` value alongside `title_bar_style`
  (`plain`/`ascii`). The compositor draws it once per size/focus state into the existing
  title-bar `MemoryRenderBuffer`; hit boxes and the close button geometry do not change.
- The 3 required contrast ratios stay on `bar.*` and `accent`. Decorative tones (wood,
  parchment, brass, ink) are derived in `design.py` from the theme palette and checked
  against the surface they sit on.
- Tests in `tests/test_tools.py` gain schema checks for the optional fields, per-theme
  fallback checks, SVG file presence and the same contrast floors. The existing
  "shipped themes keep name/about/mode/style" test stays unchanged.

## 2. Pilot: Ink becomes a Caribbean pirate theme

Ink stays `style: "paper"`, `mode: "dark"`, name **Ink**, and keeps its warm palette
(`#1f1b16` bar, `#eee6d6` text, `#d99a4e` ochre accent). The motif is a captain's chart
table after dark: weathered oak, ragged parchment, brass instruments and lantern light,
not a computer-hacker green terminal.

### Materials and palette

| Role | Colour | Use |
| --- | --- | --- |
| Oak dark / oak grain | `#1f1b16`, `#2b231a`, `#3a2d20` | bar planks, title-bar boards, dock plaques |
| Burnt parchment | `#e8d8b4`, shadow `#b89a6a`, char `#3a2414` | title labels, cards, notes, menus |
| Ink brown | `#2a1d14` | text and icon line on parchment |
| Brass / lantern ochre | `#d99a4e`, highlight `#f2c27a` | accent, spyglass fittings, active app, focus ring |
| Wax seal red | `#9e3b2b` | close button inlay, pinned marker, warning states |
| Sea rope | `#8a6f4d` | seams, dock border, dividers |

All text on the dark bar still uses the existing palette (`#eee6d6` on `#1f1b16`), so the
10:1 text floor, 4:1 dim floor and 2.4:1 accent floor remain. On parchment panels the ink
brown is checked against `#e8d8b4` at 10:1 or more.

### Window title bars

Implement `Caribbean` in `decorations.rs` as a procedural, cached title bar:

- **Frame:** dark oak planks with two horizontal grain strokes, thin brass corner
  brackets and two iron nails near the ends. Focused window: warm lantern edge along the
  top and ochre border; unfocused: dimmer wood and grey brass.
- **Title strip:** a burnt parchment ribbon centred in the bar. Torn, darkened edges are
  generated from a small hash (no image needed); the title is written in the title serif
  font in ink brown, with a thin charred underline. If the title does not fit, keep the
  existing `fit_text` clamping.
- **Controls:** the close area keeps the same hit box; draw a red wax-seal disc with a
  cream cross or a rope-cut notch. Hovering brightens the seal. Minimise/maximise, if
  shown, use small brass studs.
- **Geometry:** 2-4 px corner radius, 28 px bar height, 1 px brass rule, shadow kept.
  The ASCII title style stays available for other themes and is not used by Ink.
- **Configuration:** add `title_bar_motif: Option<String>` in `config/toml.rs` and
  `TitleBarMotif` in `config/types.rs`, validate it in `--check-config`, and include it in
  `[decorations]` writes from `awmlib.apply_theme()`. `decorations.rs` caches the result
  in `MemoryRenderBuffer` keyed by width, focus, scale and motif, so there is no per-frame
  cost.

### Bar, dock, cards and menus

- **Bar:** two oak planks with a rope seam and brass rivets; islands become low brass-edged
  plaques. Clock and date use a pirate display face (see typography), weather/power stay
  in the readable body font. Focused app island gets a wax-seal or lantern highlight.
- **Dock:** a worn timber strip with rope end caps; tools are brass plaques with SVG icons
  (below); running windows get a tiny rope knot under the icon; minimized windows show a
  rolled-scroll mark.
- **Cards, sheets, Settings and menus:** aged parchment panels with deckled edges and a
  thin double ink rule, ink-brown body text, ochre controls, red wax seals for destructive
  actions. Menus read like a ship's manifest: small caps section headers, brass dividers,
  paper rows. Keep `design.card_css()` token-driven so the rest of the app inherits it.
- **Motion:** only short CSS/Cairo accents: lantern glow behind the active island, compass
  needle easing on focus change, ember pulse on a new notification. Respect the existing
  animation-speed setting; no extra animation when animations are off.

### SVG icon pack (`ink-pirate`)

Add `lib/assets/themes/ink-pirate/icons/` with original 24x24 SVGs. Style: 1.8 px rounded
strokes, 2 px optical padding, one main ink/brass colour plus one accent fill; the loader
recolours the single-colour strokes to `design.TEXT` or `design.MUTED` and keeps accent
parts in `accent`/parchment. Cache rasterised icons by `(name, size, colour)`; never
re-rasterise per frame. Load with GdkPixbuf's SVG loader if present, else Gtk `Image`
via the same SVG files, else fall back to the current vector icon.

| Token | Pirate icon | Notes |
| --- | --- | --- |
| `screenshot_region` | brass spyglass with corner brackets and a glint | used by dock SNIP and bar SNIP |
| `notes` | curled parchment scroll with a quill | notes widget |
| `content_paste` | stack of parchment sheets with an inkwell and quill | clipboard |
| `apps` / launcher | eight-point compass rose | dock LAUNCH and bar APPS |
| `widgets` | small treasure chest with brass bands | widget picker |
| `edit_note` | captain's logbook with ribbon bookmark | notes card / journal |
| `record` / `videocam` | ship's hourglass or log reel | screen recording |
| `document_scanner` / OCR | spyglass over a letter with text lines | text from screen |
| `colorize` | parrot feather and paint swatch | colour picker |
| `calculate` | brass astrolabe or abacus | calculator |
| `filter_center_focus` / zen | ship's wheel | focus mode |
| `wifi`, `network`, `bluetooth` | signal flags, rigging knot, ship's bell | bar only |
| `volume`, `media` | brass speaking trumpet, ship bell | bar only |
| `battery`, `power` | lantern charge, powder keg | bar only |
| `tray`, `updates`, `notices` | message bottle, sealed dispatch, crow's nest flag | bar only |

Pirate lettering is part of the icon/typography language, not noisy body text: short
labels in the dock/bar may use a small-caps display face, and the clock/brand can use the
display face; titles stay in the serif for legibility. Add a "PIRATE" wordmark/ribbon SVG
for the launcher header and section stamps for Settings ("LOG", "LOOK", "SHIP").

### Typography

Bundle two OFL fonts (verify licences and add to `lib/assets/fonts/`, loaded by
`design.load_fonts()` and installed by `install.sh`):

- **Pirata One** (OFL): brand/clock/dock short labels and icon-adjacent stamps. Never body
  copy or long menus.
- **IM Fell English** (OFL): window titles, card headings and menu section titles for Ink;
  body stays Geist (or the serif pair's text cut if we bundle it) for readability.
- Fallback chain: chosen display/title face -> existing serif -> Geist; missing fonts must
  not move layout because existing width checks use the loaded fallback.

## 3. Plans for the other themes

Each theme keeps its family tokens and gets an optional motif. The family's shared
behaviour stays intact (dot-matrix erasterised icons for dotmatrix, square scanlines for
phosphor, hard offset shadows for brutal).

### dotmatrix (6 themes)

| Theme | Motif direction | Title bar / icons |
| --- | --- | --- |
| **Lickintosh** | 1984 beige computer: warm platinum glass, fine rainbow pinstripe inside the top bar, soft blue LED, rounded CRT corners | ivory title strip with rainbow pinline; pixel-happy Mac-style folder, floppy and paint palette icons |
| **Sakura** | Spring washi paper: pale blush leaf texture, rosewood rules, drifting petal accent | thin rosewood title bar with a petal notch; icons: torii, fan, blossom branch, tea cup |
| **Midnight** | Observatory at sea: navy glass, star-chart dots and a subtle teal sonar ring | dark navy bar with compass tick marks; constellation, telescope, moon-phase icons |
| **Lickintosh Dark** | Smoked graphite glass with bright chrome bezel, same blue LED | black glass title bar with a chrome bottom edge; neon outline versions of Lickintosh icons |
| **Forest** | Mossy bark and fern shade: deep green wood grain, firefly yellow-green dots, leaf-vein rules | bark strip with a thin moss edge; fern, acorn, feather, firefly icons |
| **Amber** | 1970s sunset radio: burnt orange-to-amber gradient, tuning-dial ticks, warm resin corners | walnut-and-amber title bar with tuning marks; sun, cassette/radio dial, desert flower icons |

### paper (2 themes)

| Theme | Motif direction | Title bar / icons |
| --- | --- | --- |
| **Paper** | Letterpress atelier: cotton ivory paper, deckled edge, double letterpress rules, red sealing-wax accent, fountain pen letters | ivory paper strip with red wax dot; quill, ink bottle, envelope, wax seal, book icons (distinct from Ink's spyglass/chest pirate set) |
| **Ink** | Caribbean captain's chart table: oak, burnt parchment, brass, wax seal, spyglass/scroll/inkwell/compass icons (detailed above) | oak planks + burnt parchment ribbon; `ink-pirate` SVG pack + Pirata One/IM Fell |

### slate (2 themes)

| Theme | Motif direction | Title bar / icons |
| --- | --- | --- |
| **Slate** | Architectural blueprint: pale cool grid, elevation ticks, thin steel-blue rules, crisp technical icons | light drafting-paper strip with ruler tick marks; compass/drafting tools, blueprint sheet, ruler icons |
| **Graphite** | Dark technical carbon: almost-black grid, faint graphite grain, light-blue measurement marks | graphite bar with blue blueprint ticks; outline drafting icons in pale blue |

### phosphor (3 themes)

| Theme | Motif direction | Title bar / icons |
| --- | --- | --- |
| **Phosphor Green** | Radar/terminal glass: green CRT bezel, subtle graticule, blinking cursor block, scanlines | thin metal bezel with green tube line; radar sweep, marine buoy, terminal prompt icons |
| **Amber CRT** | Vintage amber monitor/oscilloscope: warm glass glow, dial ticks, beige plastic bezel | amber tube strip with bezel screws; oscilloscope wave, cassette, lamp icons |
| **Paper CRT** | Light e-ink terminal: pale phosphor paper, green pixel grid, crisp 1-bit icons | off-white bezel with green rule; terminal pager, printed slip, mail slot icons |

### brutal (2 themes)

| Theme | Motif direction | Title bar / icons |
| --- | --- | --- |
| **Brutal** | Swiss punk poster: raw newsprint, red tape, black marker titles, halftone dots, cut-out arrows | white paper bar with black 3 px frame and red tape corner; scissors, tape roll, megaphone, bold arrow icons (1.3x stroke) |
| **Brutal Ink** | Black-and-yellow zine/photocopy: hazard stripes, xerox grain, stapled corners, cut-out letters | heavy bone/yellow title strip with black outline; skull stamp, staple, hazard stripe, lightning icons |

## 4. Delivery phases and files

**Phase 0 — motif contract (no visual change).** Add optional `motif`, `icon_pack`,
`fonts`, `title_bar_motif` handling to `lib/awmlib.py` (`apply_theme`, theme accessors),
`lib/widgets/design.py` (`MOTIFS`, `apply_palette` extension), `compositor/src/config/toml.rs`,
`compositor/src/config/types.rs` and `compositor/src/decorations.rs`. Extend
`tests/test_tools.py` for optional fields and fallback. Document in `docs/THEMES.md`.

**Phase 1 — Ink Caribbean pilot.** Add `lib/assets/themes/ink-pirate/icons/*.svg`, fonts in
`lib/assets/fonts/`, motif tokens in `themes.json`, title-bar renderer in
`decorations.rs`, SVG loader/recolour cache in `dotmatrix.py`, bar/dock/card rules in
`bar_skin.py`/`widgets/bar.py`/`widgets/dock.py`, install rules in `install.sh`. Update
`docs/THEMES.md`, add a visual regression snapshot list and run the contrast tests.

**Phase 2 — Paper, Slate, Phosphor.** Apply the letterpress, blueprint and CRT motifs,
mostly through tokens plus one title-bar motif per family and small SVG packs. This keeps
the Rust work bounded to two or three reversible bar renderers.

**Phase 3 — dotmatrix and brutal motifs.** Six distinct dot-matrix motifs and two poster
motifs. Prefer procedural accents (grain, pinstripes, dial ticks) over large icon packs;
reuse the Ink SVG loader and add small per-theme icon sets only where they replace generic
icons.

### Acceptance checks

- `python3 -m unittest discover tests` passes; contrast floors hold for every shipped
  theme; the name/about/mode/style contract stays green.
- Every new theme field is optional and has a fallback; removing an SVG or font leaves a
  complete, readable UI.
- Title bars stay cached per width/focus/scale; icon rasterisation is cached; no
  per-frame SVG or disk reads.
- Hit boxes, keyboard focus, window controls and tooltips keep their current behaviour.
- At 1920x1036 and 1920x1080, verify calm windows, focused/unfocused title bars, dock
  hover, long titles, 2x UI scale and all contrast pairs before marking a theme done.
