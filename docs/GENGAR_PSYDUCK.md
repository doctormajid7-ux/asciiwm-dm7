# Gengar + Psyduck background variant

`gengar-psyduck` is a variant of the `gengar` background (`awm bg set gengar-psyduck`).
Gengar keeps the night scene, his twelve attacks and his perspective ears. Psyduck stands
in the lower-left foreground, follows the pointer and panics when Gengar charges or
attacks. After each Gengar attack ends, Psyduck counters with one of its own level-up
moves. Everything is drawn in ASCII cells by `lib/eye/gengar_psyduck.h`; no image is
loaded at runtime.

## Reference check (internet)

Checked on 2026-12-29 against the official artwork and move data:

- Official artwork (475x475 PNG, The Pokémon Company, via the PokeAPI sprite mirror):
  `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/54.png`
- Large artwork on Pokémon Database: `https://img.pokemondb.net/artwork/large/psyduck.jpg`
- Psyduck page (0.8 m, 19.6 kg, Water type): `https://pokemondb.net/pokedex/psyduck/moves`
- Learnset: Pokémon Database moves page and PokeAPI `https://pokeapi.co/api/v2/pokemon/psyduck`
  (Scarlet/Violet level-up: Water Gun 3, Confusion 6, Zen Headbutt 18, Aqua Tail 24,
  Hydro Pump 36; also Bubble, Scratch, Tail Whip, Water Sport, Fury Swipes, Disable,
  Water Pulse, Hypnosis, Screech, Psybeam, Soak, Psych Up, Amnesia, Surf, Wonder Room).

Measured from the official art: body plus arms bbox is 332x430 px (about 0.77 wide/tall);
the bill is about 80% of the head width and has a raised bridge between the eyes; the
eyes are about 22% of the head width with tiny dot pupils; the three hair tufts are short,
thick and black; both arms bow out and end in three fingers over the top corners of the
head; the bill and webbed feet are cream, and the small tail is pale yellow, not orange.

## Psyduck model

- Warm yellow round head and short pear body with a lit left side, cool violet rim and a
  ghostly bounce light on the shadow side; rounded hips and no visible neck.
- Three short, thick black hair tufts fanned on the crown, dark navy fill with a faint
  blue moon rim so they stay readable against the night sky.
- Big white eyes (about a quarter of the head width) with visible tiny dark pupils that
  follow the pointer, near/far eye perspective and a blink every few seconds.
- Large cream bill with a raised bridge between the eyes, two nostril dots, a dark seam
  when closed; when startled or casting water moves it opens on a dark mouth with a pink
  tongue and a shorter lower bill.
- Thick arms bowing out from the shoulders and wrapping up both sides of the head; each
  hand ends in three stubby fingers over the top corners of the head, and the hands
  tremble and press tighter when Gengar attacks.
- Cream webbed feet with three pointed toes and toe creases, short yellow legs, and a pale
  yellow two-point tail tucked behind the left hip; soft ground shadow.
- Reactions: head turn/tilt toward the pointer, body waddle, shiver, wide eyes, open bill
  and small flying panic drops while Gengar charges or lands a move.

## Movement and depth

- Psyduck is drawn at scale 0.90 (20% larger than the original 0.75). Between Gengar's
  moves, Psyduck now and then waddles to a nearby spot in the lower-left foreground:
  it moves mostly along X (up to 0.40 world units from home, kept inside the screen
  bounds for the current aspect ratio) and only 0.008..0.022 units along Y. The legs,
  feet and body sway during the walk, with a short pause before the next walk.
- Gengar slowly drifts in depth on the Z axis: a target between -0.25 and +0.29 is picked
  every 3.2..6.8 s and approached smoothly. The pinhole factor
  `GE_FOCUS / (GE_FOCUS - z)` with `GE_FOCUS = 1.70` gives about 0.87x..1.19x. It
  scales *all* local sprite coordinates uniformly around Gengar's anchor, so body,
  ears, face, hands and feet keep their proportions; the held orb, charge distance,
  Ice Punch fist, glow and spawn bounds use the same factor.

## Psyduck attacks

After Gengar's attack finishes, Psyduck waits 0.68 s and then plays the next move in its
Scarlet/Violet level-up order. The moves come from the verified learnset above:

| Move | Level | ASCII effect |
| --- | --- | --- |
| Water Gun | 3 | water droplets gather at the bill, then a thin cyan jet and droplet orb fly to the pointer and burst in a blue ripple |
| Confusion | 6 | three pink-violet headache rings close around Psyduck's head; a slow swirling orb with trailing sparks crosses to the pointer |
| Zen Headbutt | 18 | a blue-white ring tightens on the head, then a fast homing blue orb with streaks headbutts the pointer |
| Aqua Tail | 24 | a wide aqua crescent wave sweeps from the tail toward the pointer, with a wide ripple impact |
| Hydro Pump | 36 | the bill opens; a thick three-cell blue stream and a large orb punch the pointer with the biggest ripple |

The attack state has its own charge, cast and impact timers (`gp_update_attack`), target
tracks the live pointer, and `gp_draw_attack` draws it in the same ASCII grid on top of
the scene. Psyduck's startle reaction fades while it counterattacks so the charge reads as
a deliberate move. Gengar's twelve moves are unchanged.

## Nineteen review passes

Each pass was rendered with a preview harness at 1920x1080 and inspected (calm, blink,
pointer positions and attack frames), then corrected.

1. **Silhouette and placement.** First model was larger than Gengar and too close to the
   center; bill was a thin muddy band, hair was nearly invisible, hands and tail read as
   blobs. Scaled Psyduck to 0.75, moved the anchor to the lower-left and redrew outlines.
2. **Head details.** Rebuilt the hair tufts with a solid dark fill and brighter blue
   moon rim; enlarged the bill, lightened its cream palette and sharpened the nostrils
   and seam.
3. **Face layout.** Moved the eyes up, lowered and enlarged the bill, enlarged the head
   and changed the bill/eye overlap so the cream bill shows four rows above the seam.
4. **Proportions and pupils.** Shortened the body, lowered the head onto the shoulders,
   made the eyes big tilted ovals and restrained the pupil offset so the dots stay inside
   the white instead of merging with the outline.
5. **Arms and hands.** Reworked the arm pose several times (elbows closer to the body,
   palms on the temples, longer three-finger hands with dark grooves) and thickened the
   fingers so their yellow cores survive the ASCII grid.
6. **Legs, feet and tail.** Added short legs to join body and feet, raised the feet into
   the body silhouette and pointed the tail upward behind the hip.
7. **Gaze and pointer tests.** Rendered pointer at center, left/bottom, top-left and
   bottom-right. Head turn/tilt, pupil shift and hand sway follow the pointer; no part of
   the duck leaves the screen or clips.
8. **Night lighting and materials.** Brightened the orange feet with flatter normals and
   rim light, deepened the ground shadow, added a cool bounce light on the shadow side of
   the yellow skin and strengthened the closed-bill seam so it survives every head bob.
9. **Blink and panic.** Replaced the disappearing blink with a dark lash line, enlarged
   the open bill and tongue with a visible lower mandible, and added three small flying
   panic drops plus a body shiver during charge and impact.
10. **Final checks.** Verified at 1920x1080 and 1920x1036, checked calm/blink/open-bill
    frames, ran the preview over 120 frames (about 6.4 ms/frame with `-O1`), built
    `eye-render`, generated the still presets and confirmed the existing `gengar` and
    `psyduck` scenes still build.
11. **Internet reference correction.** Compared a fresh preview against the official artwork
    (PokeAPI mirror) and Pokémon Database art. Corrected the orange feet to cream, made the
    bill wider with a raised bridge, nostrils and taller lower lip, shrank the eyes and
    enlarged the pupils to visible dots, shortened and spread the three hair tufts, moved
    the arms/hands in front of the head with fingers over the crown corners, widened the
    hips, and enlarged and lightened the tail.
12. **Attack pass.** Rendered charge, cast and impact frames for all five moves (Water Gun
    frames 180/210/240/280, Confusion 500/560/620, Zen Headbutt 760/800, Aqua Tail
    1000/1040, Hydro Pump 1340/1400/1420) with the preview harness. Fixed the slow
    Confusion projectile, removed a duplicate Hydro Pump halo, and shrank the oversized
    impact rings before the final build and preset render.
13. **Psyduck polish against the artwork.** Shrank the pupils, warmed the cream bill, raised
    its bridge, lengthened and darkened the three hair tufts, added dark grooves between
    the fingers, and enlarged the pale-yellow tail so it reads behind the hip.
14. **Gengar polish.** Narrowed and slanted the eyes, lengthened the claws and toes with
    dark grooves and a cool glint, and moved the body to the darker official violet palette.
15. **Gengar attacks.** Drew the Thunderbolt orb as a filled core with a bright centre,
    reduced the sky orb halo, held the charge orb closer to the hand, and thickened the
    bolt with a secondary filament.
16. **Psyduck attacks.** Reduced the Confusion rings around the head, tuned the charge
    orbs, added droplets and clearer jets to Water Gun and Hydro Pump, turned Confusion
    into a double helix with rings, added speed lines and a star to Zen Headbutt, made
    Aqua Tail brighter with a turning tail (`twag`), and gave each impact its own particles.
17. **Duo integration.** Raised the Psyduck counter delay from 0.50 s to 0.68 s so Gengar's
    impact finishes first, lightened the tail, enlarged the nostrils and updated the model
    header notes.

18. **Reference proportions and Gengar perspective.** Gengar's near ear and eye now open wider and the far ones foreshorten, matching the three-quarter view described in `GENGAR.md`. Psyduck follows the reference art: short thick head tufts, shorter arms held close to the head, a small pale tail, and a slightly wider, stockier body and bill.

19. **Measured proportions from both reference images.** Fitted the head ellipse in each image (radii 151x118 and 207x165 px) and converted every landmark to model units. The eyes moved left of the head centre (-0.14 and +0.05 local), are wider than tall and asymmetric (the right eye is about 25% larger), with small pupils. The bill moved left and down (centre x -0.113, top 0.00 to bottom 0.23 local) and the extra seam line was removed. The three hair tufts were rebuilt as short, blunt brush strokes on the back of the crown, spanning u -0.02..0.15 with clear gaps and rising about 0.10 above the head. The belly grew to 0.476x0.370 local and sits 0.03 lower, the feet shrank and rose to meet it, and the near right arm became fuller with its hand lower on the side.

## Performance audit (five passes)

Measured with a 1920x1080 preview harness (ASCII grid 275x90), 3000 frames, fixed pointer
at the centre, `-O2`, in milliseconds per frame including glyph rasterisation (`blit`):

| Step | `gengar` scene | blit | total | `gengar-psyduck` scene | blit | total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before audit | 2.626 | 0.469 | 3.095 | 4.621 | 0.491 | 5.112 |
| Pass 1 | 2.626 | 0.469 | 3.095 | 3.183 | 0.529 | 3.712 |
| Pass 2 | 1.549 | 0.321 | 1.870 | 2.079 | 0.363 | 2.443 |
| Pass 3 | 0.802 | 0.316 | 1.117 | 1.388 | 0.372 | 1.760 |
| Pass 4 | 0.69 | 0.36 | 1.05 | 1.14 | 0.40 | 1.55 |
| Pass 5 | 0.68 | 0.36 | 1.04 | 1.05 | 0.40 | 1.45 |

Run-to-run variation is about 3–5 %. Budget at 60 fps is 16.7 ms; the slowest frame
includes the one-time background bake and stays under 8 ms.

1. **Psyduck hot loops.** Hoisted trigonometry out of the cell loop, evaluated one arm
   and one foot SDF per side, and gated hair, bill, eyes, arms, feet and tail by zones.
   `gengar-psyduck` dropped to 3.712 ms with no visual change.
2. **Gengar static sky.** Baked the night sky, fog, moon and halo once into
   `ge_base`/`ge_sky`; restored the grid with a fast row pass, bounded all dynamic light
   additions to their active boxes (`ge_dyn`). Static moon halo uses a 0.92 factor. Both
   scenes became 1.8–2.4× faster; the distant halo/lune change is subtle and accepted.
3. **Gengar sprite geometry.** Replaced per-cell triangle construction with `GeTri` and
   `ge_tri_make`/`ge_trid` precomputed once per frame, and hoisted finger/toe tangents.
   Sprite pixel diff was 0; `gengar` total fell from 1.870 to 1.117 ms and
   `gengar-psyduck` from 2.443 to 1.760 ms.
4. **Tight region gates.** Gated Gengar's ears/crown, back spikes, arms/fingers and
   legs/feet by conservative boxes, and tightened Psyduck's scan bounds and leg gate.
   Gengar sprite and calm frame diffs were 0 after correcting an overly tight test bound
   that clipped the top of Psyduck's head (caught by the pixel diff before keeping it).
5. **Final micro-pass.** Hoisted Gengar's `pulse` sine out of the sprite loop and limited
   Psyduck finger/groove SDFs to a small box around the palm. Calm and attack frames had
   0 changed pixels. `gengar` total ≈1.04 ms, `gengar-psyduck` total ≈1.45 ms (about
   3.0× and 3.5× faster than before the audit).

**Rejected:** tracking dirty cells in `cell()` for `blit` was implemented and measured,
then reverted. The scene already changes a dense set of cells, so the append bookkeeping
and duplicate entries made both scenes slower; the full-grid compare-and-rasterise path
stayed faster. **Not applied, possible later:** SIMD or glyph-mask blit, replacing the six
`powf` calls in the Psyduck bill SDF with a cheaper elliptic approximation, and lowering
idle frame rate (behaviour change). Static caches (`ge_base`, `ge_sky`, `ge_dyn`) allocate
about 1 MB once, with no per-frame heap allocation in either scene.
