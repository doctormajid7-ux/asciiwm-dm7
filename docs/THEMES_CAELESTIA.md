# Plan — Caelestia shell look

Source studied: <https://github.com/caelestia-dots/shell> (GPL-3.0-or-later).
It is a Quickshell/QML shell for Hyprland: vertical bar, launcher, dashboard,
notifications, OSD, sidebar and lock screen. Its look is Material You: a palette
generated from the wallpaper, Google Sans Flex type, pill controls, large rounded
surfaces, tonal elevation and short fluid transitions. We take the visual
direction and tokens, not QML code.

## What moves to AsciiWm

- **Two themes** in `compositor/themes.json`: `caelestia` (dark, Caelestia's
  default rose palette: `#191114` background, `#261d20` raised surface,
  `#efdfe2` text, `#ffb0ca` primary) and `caelestia-light` (porcelain rose
  `#fff8f8`, plum `#8b4a62`).
- **Font**: Google Sans Flex from the upstream repository
  (`assets/fonts/GoogleSansFlex.ttf`) with its SIL OFL 1.1 licence
  (`assets/fonts/GoogleSansFlex-OFL.txt`). It is used for display, brand, title
  and UI; JetBrains Mono stays for monospace.
- **Motif** `caelestia` in `lib/widgets/design.py`: `island_border` 0, island
  radius 24 px, card radius 28 px, pill buttons and dock keys (`99 px`), tonal
  focus ring instead of a hard border, soft shadows and no scanlines.
- **Title bar**: the existing `pill` motif draws rounded capsules and needs no
  new compositor code. Windows use 20 px corners, 1 px outline and shadow.
- **Complete bar**: under the `caelestia` motif the bar keeps its full status set
  (launcher, favourites, open apps, focused window, weather, media, tray, network,
  CPU/RAM, volume, brightness, battery, clock, settings and power), even when the
  saved Work profile hides some of them. Extra tools give way first on narrow
  screens.
- **Dashboard**: clicking the clock or the weather opens a centered Material You
  panel (`widgets/dashboard.py`, `awmw toggle dashboard`). It gathers weather and
  a 5-day forecast (with city search), a month calendar, the notification centre
  (history kept by `notices.py`) and media controls (previous, play/pause, next,
  progress). Escape, the close button or a click elsewhere closes it.
- **Palettes**: Wallpaper in Settings still generates the dynamic dark palette
  from the current wallpaper (`awmlib.auto_theme`); the two Caelestia themes
  give the same look with fixed colours and pass the 10:1 / 4:1 / 2.4:1
  contrast floors.

## Contrast check

| Theme | Text on bar | Dim on bar | Accent on bar |
| --- | --- | --- | --- |
| `caelestia` | 14.4:1 | 10.9:1 | 10.9:1 |
| `caelestia-light` | 16.4:1 | 7.8:1 | 6.2:1 |
