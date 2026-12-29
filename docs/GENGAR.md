# Gengar background

`gengar` is the AsciiWm background (`awm bg set gengar`). Gengar circles the pointer and
attacks in turn with moves from its official move set. Everything is drawn in ASCII cells
by `lib/eye/gengar.h`; no image is loaded at runtime.

## Look and view angles

- Darker official violet body: deep shadow, soft moonlit rim, dense glyph ramp
  (`@M8&%#*x+=-:.`) for the round belly and cheeks.
- Red slanted eyes with dark sockets, four-tooth grin with dark seams, inner-ear hollows,
  crown tuft, two back spikes per side, three-clawed hands and three-toed feet.
- Three-quarter view: Gengar turns his body and face a little towards the pointer. The
  head leans, the face and grin shift and tilt, the near eye opens wider than the far eye,
  the ears and back spikes lean towards the turn, and the far arm foreshortens. The near
  ear grows wider and taller with a larger inner hollow and catches more moonlight; the
  far ear shrinks, foreshortens and tucks behind the head in dimmer violet. Scale changes
  smoothly with the turn and is symmetric at rest. The turn is smoothed, so it follows
  the cursor without snapping. A vertical tilt adds a slight look up or down when the
  pointer is above or below him.
- Night scene: moon with halo, purple fog, stars, drifting embers and a soft pointer glow.

## Attack rotation

One move per cycle, in the order of `ge_move[]`:

| # | Move | Colour | Effect |
|---|------|--------|--------|
| 1 | Shadow Ball | violet | purple orb, ghostly trail, expanding ring |
| 2 | Sludge Bomb | toxic green | bubbling glob, green trail, splat; poisons the pointer |
| 3 | Dark Pulse | dark crimson | crimson orb, black-violet shock rings |
| 4 | Thunderbolt | yellow-white | jagged bolt from the hand to the pointer, sparks |
| 5 | Dazzling Gleam | pink and cyan | bright star orb, radial rays on impact |
| 6 | Will-O-Wisp | blue-white | three blue flames flying to the pointer |
| 7 | Hypnosis | pink-violet | pendulum rings; the pointer sleeps in slow pulse rings with `Z` marks |
| 8 | Dream Eater | dark purple | dark void orb; drains the sleeping glow, `Z` marks fly back to Gengar |
| 9 | Venoshock | purple and lime | three purple darts, five and wider when the pointer is poisoned; clears poison |
| 10 | Focus Blast | orange and white | compressed sphere with a white core, sharp rays and shockwave, heavy recoil |
| 11 | Ice Punch | cyan-white | short lunge with a fist arc, crescents and a six-armed snowflake burst |
| 12 | Hex | dark purple | five sigils close on the pointer inside a ghostly spiral, then an `x` spiral |

Each move has a short charge (0.72–1.30 s), then travels, strikes or closes on the
pointer, then leaves a fading impact (0.80 s) before the cooldown.

## Status effects

- **Poison** (Sludge Bomb): green bubbles circle the pointer until Venoshock lands.
  Venoshock then fires five darts, makes a wider impact and clears the poison.
- **Sleep** (Hypnosis): the pointer sleeps for 3.6 s in slow pink-violet rings with
  drifting `Z` marks. The cooldown after Hypnosis is short, so Dream Eater follows while
  the pointer still sleeps. Dream Eater drains the glow: `Z`, `z` and `x` marks fly from
  the pointer back into Gengar. Without sleep, the drain is weaker.
- **Recoil** (Focus Blast): Gengar kicks back on release, hangs back during the blast and
  floats in again slowly.

## Variant: `gengar-psyduck`

`gengar-psyduck` (`awm bg set gengar-psyduck`) keeps the same night scene, Gengar model
and twelve attacks, and adds Psyduck in the lower-left foreground. See
[GENGAR_PSYDUCK.md](GENGAR_PSYDUCK.md) for the model, the seventeen review passes and the five-pass performance audit.
