# Plan — themes inspired by `dhrruvsharma/shell`

Source studied: <https://github.com/dhrruvsharma/shell> (GPL-3.0-or-later, same
licence as AsciiWm). It is a Quickshell rice for Hyprland, niri and Umbriel. Its
theme model is different from ours, so this plan takes **ideas and visual
directions**, not QML code.

## 1. What the source does

- **17 desktop themes** (`quickshell/services/DesktopTheme.qml`): HUD, Mainframe,
  Astral, Still, Cave Abode, Neon Noir, Wabi-sabi, Art Deco, Cathedral,
  Broadsheet, Wasteland, Observatory, Abyss, Devaloka, Siege, Sekiro, Grimoire.
  The README lists 15 (without Sekiro and Grimoire, added later).
- **One entry per theme** carries: `id`, `name`, `tagline`, `description`,
  window rules (`hypr`: rounding, shadow range/power, focus glow, borders,
  dimming of inactive windows, hard offset shadows), bar look (`bar`: shape,
  font, weight, size delta, letter spacing, caps, hairline border, UI font),
  an `effects` pair (`subtle` / `strong` screen shader grades) and a list of
  `changes` shown in the picker.
- **18 bar shapes**: round, chamfer, square, pill, soft, seal, neon, pebble,
  deco, cusp, print, plate, scale, lume, zari, crenel, posture, thorn. Shapes
  are cut by masks (`HudMask`, `NeonMask`, `DecoMask`, `CuspMask`, `CrenelMask`,
  `PostureMask`, `ThemeShapes.qml`: stepped corners, cusps, Tudor arch,
  battlement, heater shield, banner, spindle, briar thorns).
- **Palette from the wallpaper**: colours come from the wallpaper (matugen /
  Material scheme). A `tone` transforms the accent and a second accent
  (`accentOf`, `accent2Of`): `neon`, `muted`, `gilt`, `jewel`, `print`, `dusty`,
  `brass`, `lume`, `temple`, `heraldic`, `shinobi`, `witchfire`.
- **Desktop layer over the wallpaper**: one `<Name>Layer.qml` per theme
  (brackets and dot grid for HUD, sunburst and gilt frame for Art Deco, washi
  paper and kintsugi seam for Wabi-sabi, halftone newsprint for Broadsheet,
  caustics for Abyss, shinobi HUD for Sekiro…), plus a themed clock widget.
- **Lock screen**: one theme per desktop theme (`modules/lock/themes/`), with its
  own surface art and clock.
- **Nothing animates continuously**; an idle desktop costs nothing extra.
- Fonts used per theme are mostly OFL faces (Josefin Sans, Grenze Gotisch, Old
  Standard TT, Big Shoulders Stencil, IM FELL English SC, EB Garamond, B612,
  Eczar, Germania One, Metamorphous, Zen Old Mincho).

## 2. What moves to AsciiWm, and how

AsciiWm already has the right hook: the **motif layer** (`docs/THEMES.md`,
"Optional art direction"; `docs/THEMES_REDESIGN.md`). A theme keeps its five
style families (`dotmatrix`, `paper`, `slate`, `phosphor`, `brutal`) and adds:

- `motif` → tokens in `lib/widgets/design.py` `MOTIFS` (surfaces, shapes,
  focused-app highlight, title-bar kind);
- `title_bar_motif` → renderer in `compositor/src/decorations.rs` (drawn once
  per size/focus into the cached buffer; hit boxes unchanged);
- `icon_pack` → original 24x24 SVGs in `lib/assets/themes/<pack>/icons/`;
- `fonts` → bundled family names layered over the family fonts.

What we deliberately do **not** copy:

- the QML code (different toolkit: Qt/Quickshell vs Rust compositor + GTK/Python
  widgets); a port is a rewrite, not a copy;
- the wallpaper palette pipeline (matugen/Material colours). AsciiWm themes are
  fixed palettes with one accent and strict WCAG floors (10:1 text, 4:1 dim,
  2.4:1 accent); wall-derived accents need a separate design later;
- the Material icon set and Android-style naming.

Code that is copied verbatim is possible only under GPL-3.0-or-later with the
source header kept (same licence). Prefer reimplementation from the description.

## 3. Proposed themes and motifs

Priority = value per effort. Each new theme is a full entry in
`compositor/themes.json` (contract complete) plus its motif tokens.

### Phase A — new themes that reuse the motif layer as it is

| New theme | Family / mode | Accent | Motif idea |
| --- | --- | --- | --- |
| **HUD** | `slate` / dark | `#ffb000` amber | chamfered islands (cut 6 px corners), dot grid + corner brackets drawn in the wallpaper margin if a motif accent layer exists later; square title bar, mono display; level readout |
| **Neon Noir** | `slate` / dark | `#ff2fb3` magenta + cyan line | cut-corner tags, 1 px neon border, darker inactive windows, duotone glow on focused app |
| **Broadsheet** | `paper` / light | `#b3261e` spot red | newsprint panels (`#ece6d6`), 0 px corners, hard 6 px offset shadows (like `brutal`), ruled small-caps titles; `title_bar_motif` = "print" |
| **Art Deco** | `slate` / dark | `#c9a227` gilt | black lacquer + gold hairline, stepped-corner islands (deco cut), spaced capitals font, stepped title bar |
| **Observatory** | `paper` / dark | `#b98a3e` brass | brass rules, deep night-blue surfaces, graduated scale ticks on the bar/title bar; reuse bundled IM Fell English for titles |

### Phase B — motifs that need a new title-bar renderer and icon pack

| New theme | Family / mode | Accent | Motif idea |
| --- | --- | --- | --- |
| **Cathedral** | `paper` / dark | `#b0304a` jewel red + blue | cusped corners (quarter-circle scoops), leaded two-colour border, blackletter title font (Grenze Gotisch, OFL), rose-window close button |
| **Abyss** | `slate` / dark | `#86e0d1` lume teal | rounded windowed panels, bioluminescent glow on active island, backlit light strip along the bar, capsule title bar |
| **Wasteland** | `brutal` / dark | `#ffb000` hazard amber + `#b5532a` rust | riveted plate islands (bolt dots at corners), stencil capitals (Big Shoulders Stencil, OFL), hazard-stripe accent on focused app, scuffed title bar |
| **Wabi-sabi** | `paper` / light | `#8a6f4d` earth + muted | pebble corners (each corner a different radius: 1, 0.5, 1.15, 0.65), washi paper cards, gold kintsugi seam on focused title; serif Mincho-like title face |

### Phase C — larger motifs (menu art, ambient accents)

| New theme | Family / mode | Accent | Motif idea |
| --- | --- | --- | --- |
| **Devaloka** | `paper` / dark | `#f2a33a` marigold + pigment | temple-border band on bar/dock, lac-red deep surfaces, zari gold rule, rangoli corner ornament |
| **Siege** | `brutal` / dark | `#b3202a` heraldic red + steel | crenellated (battlement) top edge on title bar and islands, heater-shield close button, banner tabs |
| **Grimoire** | `paper` / dark | `#8fd14f` witchfire + bone | thorned hairlines (briar along borders), black candle accent, bone text on ink surfaces |
| **Still** | `paper` / dark | `#9aa0a6` soft grey-blue | soft 14 px corners, no borders, light type, large quiet clock in the bar; minimal tokens |
| **Astral** | `slate` / dark | `#7aa2ff` nebula blue | pill islands, hairline border, faint star dots in the dock/title bar; orbital clock mark |
| **Cave Abode** | `paper` / light | `#3f6b4f` jade + ink | seal-cut corners (3 px), ink-wash edges on cards, mist gradient in the bar, serif titles |

Mainframe and Phosphor overlap with the existing `phosphor` family, so it is a
motif on **Phosphor Green** (console frame + prompt clock), not a new theme.
Astral and Still can wait if one is enough.

## 4. Work per phase

1. **Data**: add the theme entries to `compositor/themes.json` (name, about,
   mode, style, `bar`, `accent`, `windows`, `motif`, `icon_pack`, `fonts`,
   `title_bar_motif`). Keep `docs/THEMES.md` lists current.
2. **Motif tokens**: add one `MOTIFS[name]` dict in `lib/widgets/design.py`
   (font display/brand/title, radii, border colours, highlight style) and
   branch `motif_bar_css()` / `motif_card_css()` for the motif; keep each branch
   short and token-driven.
3. **Title bar** (Phase B/C): add a `TitleBarMotif` variant in
   `compositor/src/config/types.rs` + validation in `toml.rs`, and a
   procedural `draw_<motif>_title_bar()` in `decorations.rs` modelled on
   `draw_caribbean_title_bar()`. Same hit boxes and geometry.
4. **Icons**: original SVGs in `lib/assets/themes/<pack>/icons/` only where a
   motif replaces generic symbols (close, search, volume, battery, wifi,
   settings…). Recolour cache is already in place.
5. **Fonts**: bundle only OFL faces, with their licence texts in
   `assets/fonts/`; one display face per motif, reuse Geist/Liberation Serif
   otherwise. `install.sh` already copies `assets/fonts/*` and
   `lib/assets/themes/*`.
6. **Checks**: extend `tests/test_tools.py` (valid `motif`, `title_bar_motif`,
   `icon_pack`, `fonts` names; contrast floors; fallback when an asset or a
   motif is missing). Run `python3 -m unittest discover tests`.
7. **Visual check list** (same as `THEMES_REDESIGN.md`): calm, focused and
   unfocused windows, long titles, narrow bar, bar/dock islands, cards and
   menus, hover/active states, 1x and 2x scale.

## 5. Suggested order

1. Bring the existing motif work to the installed copy first: the installed
   `~/.local/share/asciiwm` still has the old `themes.json`, `widgets/design.py`,
   `awmlib.py`, no `assets/themes/ink-pirate` icons and no Pirata One /
   IM Fell fonts. Run the install/stage step and check Ink.
2. Phase A: Broadsheet (reuses `paper` + `print` title bar), HUD, Neon Noir,
   Art Deco, Observatory.
3. Phase B: Cathedral, Abyss, Wasteland, Wabi-sabi.
4. Phase C only after review of the above.


## 6. Fidelity map

The 16 shell motifs now take their bar shape, fonts, weights, spacing, borders and
secondary accent from the upstream `DesktopTheme.qml` entries. Fonts not published
under OFL (Fragile Bombers, KogniGear, ESPACION) use close OFL faces: Chakra Petch,
Rubik and Adwaita Sans. Everything listed here ships in `assets/fonts/` with its
licence file.

| Motif | Shape | Title font (weight) | UI font | Display font | Secondary accent |
| --- | --- | --- | --- | --- | --- |
| HUD | chamfer TL/BR | JetBrains Mono (SemiBold) | JetBrains Mono | Orbitron | cyan |
| Neon Noir | cut TR | Rubik (Medium) | Rubik | Chakra Petch | cyan |
| Broadsheet | print | Old Standard TT (Bold, caps) | Old Standard TT | Playfair Display | ink |
| Art Deco | deco (caps) | Josefin Sans (SemiBold) | Josefin Sans | Poiret One | gold |
| Observatory | scale | IM FELL English SC | EB Garamond | Michroma | brass |
| Cathedral | cusp (trefoil) | Grenze Gotisch (Medium) | Alegreya | UnifrakturMaguntia | blue |
| Abyss | lume (caps) | B612 (Bold) | B612 | Michroma | cyan |
| Wasteland | plate (caps) | Big Shoulders Stencil (Bold) | Barlow Semi Condensed | Stardos Stencil | rust |
| Wabi-sabi | pebble | Noto Serif CJK JP | Noto Serif CJK JP | Noto Serif CJK JP | kintsugi gold |
| Devaloka | zari (temple border) | Eczar (SemiBold) | Tiro Devanagari Sanskrit | Eczar | vermilion |
| Siege | crenel (battlements) | Germania One | Texturina | Germania One | stone |
| Sekiro | posture (tapered ends) | Zen Old Mincho (Bold) | Spectral | Zen Old Mincho | gold |
| Grimoire | thorn (briars) | Metamorphous | Spectral | Metamorphous | parchment |
| Still | soft | Adwaita Sans (Light) | Adwaita Sans | Adwaita Sans | grey |
| Astral | pill | Adwaita Sans (Medium) | Adwaita Sans | Adwaita Sans | starlight |
| Cave Abode | seal (stamp) | Noto Serif (Medium) | Noto Serif | Noto Serif | clay |

`design._motif_look()` reproduces the upstream card and island treatments: scan
lines and amber frame for HUD, scanlines and magenta glow for Neon Noir, halftone
print with hard offset shadow for Broadsheet, gold double rules for Art Deco, brass
rules for Observatory, Gothic trefoil border for Cathedral, teal lume ring for
Abyss, stencil plate for Wasteland, washi and kintsugi seam for Wabi-sabi, temple
borders for Devaloka, battlement edges for Siege, tapered red rule for Sekiro, thorns
for Grimoire, soft borders for Still, star field and pill for Astral, seal stamp for
Cave Abode.
