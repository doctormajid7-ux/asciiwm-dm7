/* Gengar: a ghost that circles the pointer and attacks with its official move set.
 * Everything is drawn in ASCII cells: no image is loaded at runtime.
 *
 * Attack rotation, one move per cycle (see ge_move[]):
 *   1. Shadow Ball    - purple orb, violet trail, ring impact
 *   2. Sludge Bomb    - green toxic glob, bubbles and splat; poisons the pointer
 *   3. Dark Pulse     - dark crimson orb, black-violet shock rings and cracks
 *   4. Thunderbolt    - jagged yellow-white bolt straight from the hand
 *   5. Dazzling Gleam - fast pink/cyan star, radial rays
 *   6. Will-O-Wisp    - three blue flames flying to the pointer
 *   7. Hypnosis       - pink-violet pendulum rings; puts the pointer to sleep
 *   8. Dream Eater    - dark purple wave; drains the sleeping glow with Z marks
 *   9. Venoshock      - barrage of purple darts; stronger if Sludge Bomb poisoned
 *  10. Focus Blast    - compressed orange-white sphere, sharp shockwave, recoil
 *  11. Ice Punch      - lunge with a cyan-white fist arc and snowflake burst
 *  12. Hex            - five purple sigils closing on the pointer, x spiral
 *
 * Gengar turns in three-quarter view towards the pointer: the head and face shift,
 * the eyes widen on the near side, the ears and back spikes lean, and the arms
 * shorten on the far side. The body is the darker official violet: deep shadow,
 * restrained moonlit rim, red eyes, four-tooth grin, pointed ears, back spikes,
 * three-clawed hands and feet. */

#define GE_TAU 6.283185307f

enum {
    GE_SHADOW_BALL,
    GE_SLUDGE_BOMB,
    GE_DARK_PULSE,
    GE_THUNDERBOLT,
    GE_DAZZLING_GLEAM,
    GE_WILL_O_WISP,
    GE_HYPNOSIS,
    GE_DREAM_EATER,
    GE_VENOSHOCK,
    GE_FOCUS_BLAST,
    GE_ICE_PUNCH,
    GE_HEX,
    GE_MOVES
};

typedef struct {
    const char *name;
    float charge;   /* seconds to gather the move */
    float speed;    /* projectile speed in world units per second */
    float r, g, b;  /* main colour */
    float r2, g2, b2; /* highlight / secondary colour */
    float impact;   /* impact ring radius */
} GeMove;

static const GeMove ge_move[GE_MOVES] = {
    {"Shadow Ball",    0.85f, 0.72f, 0.62f, 0.22f, 0.98f, 0.94f, 0.86f, 1.00f, 0.50f},
    {"Sludge Bomb",    1.00f, 0.56f, 0.26f, 0.90f, 0.34f, 0.72f, 0.92f, 0.24f, 0.48f},
    {"Dark Pulse",     1.05f, 0.66f, 0.76f, 0.12f, 0.28f, 0.34f, 0.10f, 0.50f, 0.55f},
    {"Thunderbolt",    0.85f, 0.00f, 1.05f, 0.88f, 0.26f, 1.00f, 0.98f, 0.72f, 0.52f},
    {"Dazzling Gleam", 1.10f, 0.95f, 1.00f, 0.52f, 0.80f, 0.56f, 0.92f, 1.00f, 0.55f},
    {"Will-O-Wisp",    0.95f, 0.50f, 0.28f, 0.58f, 1.02f, 0.62f, 0.98f, 1.02f, 0.46f},
    {"Hypnosis",       0.80f, 0.50f, 0.90f, 0.42f, 1.00f, 1.00f, 0.76f, 1.00f, 0.42f},
    {"Dream Eater",    0.95f, 0.60f, 0.44f, 0.16f, 0.74f, 0.74f, 0.44f, 1.00f, 0.50f},
    {"Venoshock",      0.75f, 0.72f, 0.66f, 0.20f, 0.96f, 0.94f, 0.46f, 1.00f, 0.36f},
    {"Focus Blast",    1.30f, 0.68f, 1.00f, 0.62f, 0.14f, 1.00f, 0.94f, 0.72f, 0.52f},
    {"Ice Punch",      0.72f, 0.00f, 0.52f, 0.88f, 1.00f, 0.92f, 0.98f, 1.00f, 0.38f},
    {"Hex",            0.85f, 0.00f, 0.58f, 0.22f, 0.98f, 0.88f, 0.56f, 1.00f, 0.44f},
};

typedef struct {
    float x, y, px, py, orbit;
    float z, zt, ztimer; /* depth offset (positive = towards viewer), target, timer */
    int state; /* 0 float, 1 charge, 2 attack underway */
    int move; /* current / next move in ge_move[] */
    int attacks;
    float phase, cooldown;
    float ox, oy; /* held between the paws, and launch point of the move */
    float bx, by, bvx, bvy, blife;
    float trx[22], try_[22];
    int trn;
    float ix, iy, iage;
    float turn, tilt;       /* body facing, -1..1, smoothed towards the pointer */
    float sleep, drain, drain_max; /* Hypnosis glow left, Dream Eater drain wave */
    float recoil;           /* Focus Blast kick, slows the hover back */
    int poison, venom_boost;
    unsigned seed;
} GeState;

static GeState ge;
typedef struct {
    float r, g, b, d;
} GeSky, GeDyn;
static GeSky *ge_sky;
static GeDyn *ge_dyn;
static uint32_t *ge_base;
static int ge_bgw, ge_bgh;

static float ge_randf(unsigned *s) {
    *s = *s * 1664525u + 1013904223u;
    return ((*s >> 8) & 0xffff) / 65535.f;
}

#define GE_FOCUS 1.70f
/* Pinhole depth scale: closer (z > 0) enlarges every local sprite coordinate
 * uniformly, so body, ears, face, hands and feet keep the same proportions. */
static float ge_depth(void) { return GE_FOCUS / (GE_FOCUS - ge.z); }

static void ge_put(int i, int j, char ch, float r, float g, float b) {
    if ((unsigned)i < (unsigned)GW && (unsigned)j < (unsigned)GH)
        cell(i, j, ch, r, g, b);
}

/* Signed distance to a triangle, with its edge lengths precomputed once per frame. */
typedef struct {
    float ax, ay, bx, by, cx, cy;
    float l0, l1, l2;
} GeTri;

static GeTri ge_tri_make(float ax, float ay, float bx, float by, float cx, float cy) {
    float area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    if (area < 0.f) {
        float tx = bx, ty = by;
        bx = cx, by = cy, cx = tx, cy = ty;
    }
    GeTri t = {ax, ay, bx, by, cx, cy, 1.f, 1.f, 1.f};
    t.l0 = fmaxf(hypotf(bx - ax, by - ay), 1e-5f);
    t.l1 = fmaxf(hypotf(cx - bx, cy - by), 1e-5f);
    t.l2 = fmaxf(hypotf(ax - cx, ay - cy), 1e-5f);
    return t;
}

static inline float ge_trid(const GeTri *t, float u, float v) {
    float s0 = (t->bx - t->ax) * (v - t->ay) - (t->by - t->ay) * (u - t->ax);
    float s1 = (t->cx - t->bx) * (v - t->by) - (t->cy - t->by) * (u - t->bx);
    float s2 = (t->ax - t->cx) * (v - t->cy) - (t->ay - t->cy) * (u - t->cx);
    float d0 = s0 / t->l0;
    float d1 = s1 / t->l1;
    float d2 = s2 / t->l2;
    return -fminf(d0, fminf(d1, d2));
}

static uint32_t ge_cell_key(char ch, float r, float g, float b) {
    return (uint32_t)ch << 24 | ((uint32_t)(sat(r) * 255) & 0xfc) << 16 |
           ((uint32_t)(sat(g) * 255) & 0xfc) << 8 | ((uint32_t)(sat(b) * 255) & 0xfc);
}

/* Static night sky, fog, moon and moon halo are baked once per grid size. */
static void ge_bake_bg(void) {
    size_t n = (size_t)GW * GH;
    free(ge_base);
    free(ge_sky);
    free(ge_dyn);
    if (!(ge_base = malloc(n * sizeof *ge_base)) ||
        !(ge_sky = malloc(n * sizeof *ge_sky)) ||
        !(ge_dyn = calloc(n, sizeof *ge_dyn)))
        exit(1);
    ge_bgw = GW, ge_bgh = GH;
    float side = PW / (float)PH;
    float moonx = side * .72f, moony = -.76f, moonr = .195f;
    for (int j = 0; j < GH; j++) {
        float y = lg_y(j);
        for (int i = 0; i < GW; i++) {
            float x = lg_x(i);
            size_t k = (size_t)j * GW + i;
            float q = fbm((x + side) * 1.12f + 4.7f, y * 1.12f + 1.9f);
            float f2 = fbm((x + side) * 2.15f + 11.3f, y * 2.15f + 7.7f);
            float fog = sat((.62f * q + .38f * f2 - .30f) / .44f);
            float low = sat((y + .35f) / 1.35f);
            low = low * low * (3.f - 2.f * low);
            float r = .026f + .090f * fog + .024f * low;
            float g = .009f + .028f * fog + .009f * low;
            float b = .070f + .235f * fog + .110f * low;
            float dens = .020f + .20f * fog + .11f * low;
            float mdx = x - moonx, mdy = y - moony, md = hypotf(mdx, mdy);
            if (md < moonr + .05f) {
                float edge = sat((moonr - md) / .045f);
                float crater = noise(x * 17.f + 3.f, y * 17.f + 8.f);
                float shade = edge * (.55f + .35f * crater) * .92f;
                float w = sat(edge * 1.1f);
                r = mixf(r, .54f * shade, w);
                g = mixf(g, .43f * shade, w);
                b = mixf(b, .83f * shade, w);
                dens = mixf(dens, .14f + .22f * shade + .05f * crater, w);
            } else if (md < moonr + .45f) {
                float halo = .30f * expf(-(md - moonr) * 7.5f);
                r += halo * .16f, g += halo * .10f, b += halo * .45f, dens += halo * .22f;
            }
            ge_sky[k] = (GeSky){r, g, b, dens};
            ge_base[k] = ge_cell_key(shade(sat(dens), grain[k]), r, g, b);
        }
    }
}

static void ge_update(float dt) {
    float t = lg_time, side = PW / (float)PH;
    /* Gengar turns his body and face a little towards the pointer. */
    float want_turn = fminf(fmaxf((lg_px - ge.x) / .60f, -1.f), 1.f);
    float want_tilt = fminf(fmaxf((lg_py - ge.y) / .60f, -1.f), 1.f);
    float tk = 1.f - expf(-dt * (ge.state >= 1 ? 6.0f : 4.2f));
    ge.turn += (want_turn - ge.turn) * tk;
    ge.tilt += (want_tilt - ge.tilt) * tk;
    if (ge.sleep > 0.f)
        ge.sleep = fmaxf(0.f, ge.sleep - dt);
    if (ge.drain > 0.f)
        ge.drain = fmaxf(0.f, ge.drain - dt);
    if (ge.recoil > 0.f)
        ge.recoil = fmaxf(0.f, ge.recoil - dt);
    ge.ztimer -= dt;
    if (ge.ztimer <= 0.f) {
        ge.zt = -.25f + .54f * ge_randf(&ge.seed);
        ge.ztimer = 3.2f + 3.6f * ge_randf(&ge.seed);
    }
    float zk = 1.f - expf(-dt * 1.05f);
    ge.z += (ge.zt - ge.z) * zk;
    float k = 1.f - expf(-dt * 5.2f);
    if (ge.state == 2)
        k *= .12f; /* hangs back while the attack goes out */
    if (ge.recoil > 0.f)
        k *= .25f; /* Focus Blast pushes him back before he floats in again */
    float rx = ge.state >= 1 ? .68f : .54f;
    float ry = ge.state >= 1 ? .60f : .46f;
    float ang = t * .80f;
    float wob = 1.f + .07f * sinf(t * 1.7f);
    float txp = lg_px + cosf(ang) * rx * wob;
    float typ = lg_py + sinf(ang) * ry * wob + .022f * sinf(t * 2.6f);
    float ps = ge_depth();
    float xmax = side - .38f * ps, ymax = 1.f - .42f * ps;
    if (xmax < .36f)
        xmax = .36f;
    if (ymax < .36f)
        ymax = .36f;
    txp = fminf(fmaxf(txp, -xmax), xmax);
    typ = fminf(fmaxf(typ, -ymax), ymax);
    ge.px = ge.x, ge.py = ge.y;
    ge.x += (txp - ge.x) * k;
    ge.y += (typ - ge.y) * k;
    /* Depth scale can grow while hovering; keep the scaled sprite inside the screen. */
    ge.x = fminf(fmaxf(ge.x, -xmax), xmax);
    ge.y = fminf(fmaxf(ge.y, -ymax), ymax);
    if (ge.state == 0) {
        if (ge.iage >= 0.f) {
            ge.iage += dt;
            if (ge.iage > .80f)
                ge.iage = -1.f;
        }
        ge.cooldown -= dt;
        if (ge.cooldown <= 0.f) {
            ge.move = ge.attacks % GE_MOVES;
            ge.attacks++;
            ge.venom_boost = 0;
            ge.state = 1, ge.phase = 0.f;
        }
    } else if (ge.state == 1) {
        const GeMove *mv = &ge_move[ge.move];
        ge.phase += dt;
        float charge = sat(ge.phase / mv->charge);
        float a = atan2f(lg_py - ge.y, lg_px - ge.x);
        float dist = (ge.move == GE_THUNDERBOLT ? .235f + .035f * charge : .37f + .04f * charge) * ps;
        ge.ox = ge.x + cosf(a) * dist;
        ge.oy = ge.y + sinf(a) * dist - .015f * ps;
        if (ge.phase >= mv->charge) {
            ge.state = 2, ge.phase = 0.f, ge.blife = 0.f, ge.trn = 0;
            ge.bx = ge.ox, ge.by = ge.oy;
            if (ge.move == GE_THUNDERBOLT) {
                ge.bx = lg_px, ge.by = lg_py;
                ge.bvx = ge.bvy = 0.f;
            } else if (ge.move == GE_ICE_PUNCH || ge.move == GE_HEX) {
                ge.bx = lg_px, ge.by = lg_py;
                ge.bvx = ge.bvy = 0.f;
            } else {
                float dx = lg_px - ge.bx, dy = lg_py - ge.by, l = hypotf(dx, dy) + 1e-4f;
                ge.bvx = dx / l * mv->speed, ge.bvy = dy / l * mv->speed;
                if (ge.move == GE_VENOSHOCK)
                    ge.venom_boost = ge.poison;
                if (ge.move == GE_FOCUS_BLAST) {
                    float dx2 = lg_px - ge.x, dy2 = lg_py - ge.y, l2 = hypotf(dx2, dy2) + 1e-4f;
                    ge.x -= dx2 / l2 * .055f, ge.y -= dy2 / l2 * .055f;
                    ge.recoil = .34f;
                }
            }
        }
    } else {
        const GeMove *mv = &ge_move[ge.move];
        ge.phase += dt, ge.blife += dt;
        if (ge.move == GE_THUNDERBOLT) {
            ge.bx = lg_px, ge.by = lg_py;
            if (ge.iage >= 0.f) {
                ge.iage += dt;
                if (ge.iage > .80f)
                    ge.iage = -1.f;
            }
            if (ge.blife >= .34f) {
                ge.ix = lg_px, ge.iy = lg_py, ge.iage = 0.f;
                ge.state = 0;
                ge.cooldown = 2.3f + 1.9f * ge_randf(&ge.seed);
            }
            return;
        }
        if (ge.move == GE_ICE_PUNCH) {
            /* A short lunge: Gengar closes on the pointer, then the fist lands. */
            float dx = lg_px - ge.x, dy = lg_py - ge.y, d = hypotf(dx, dy) + 1e-4f;
            if (d > .33f) {
                float step = fminf(d - .33f, dt * 1.9f);
                ge.x += dx / d * step, ge.y += dy / d * step;
            }
            if (ge.blife >= .30f) {
                ge.ix = lg_px, ge.iy = lg_py, ge.iage = 0.f;
                ge.state = 0;
                ge.cooldown = 1.9f + 1.5f * ge_randf(&ge.seed);
            }
            return;
        }
        if (ge.move == GE_HEX) {
            if (ge.blife >= .46f) {
                ge.ix = lg_px, ge.iy = lg_py, ge.iage = 0.f;
                if (ge.sleep > 0.f)
                    ge.sleep = fmaxf(0.f, ge.sleep - .5f);
                ge.state = 0;
                ge.cooldown = 2.1f + 1.6f * ge_randf(&ge.seed);
            }
            return;
        }
        float dx = lg_px - ge.bx, dy = lg_py - ge.by, l = hypotf(dx, dy) + 1e-4f;
        float hk = 1.f - expf(-dt * (ge.move == GE_SLUDGE_BOMB ? 2.8f :
                                     ge.move == GE_WILL_O_WISP ? 3.2f :
                                     ge.move == GE_HYPNOSIS || ge.move == GE_FOCUS_BLAST ? 3.4f : 4.2f));
        ge.bvx += (dx / l * mv->speed - ge.bvx) * hk;
        ge.bvy += (dy / l * mv->speed - ge.bvy) * hk;
        ge.bx += ge.bvx * dt, ge.by += ge.bvy * dt;
        if (ge.move == GE_WILL_O_WISP) {
            ge.bx += cosf(ge.blife * 5.4f) * .0018f;
            ge.by += sinf(ge.blife * 6.8f) * .0018f;
        }
        if (ge.trn < 22)
            ge.trn++;
        for (int q = ge.trn - 1; q > 0; q--)
            ge.trx[q] = ge.trx[q - 1], ge.try_[q] = ge.try_[q - 1];
        ge.trx[0] = ge.bx, ge.try_[0] = ge.by;
        float hx = lg_px - ge.bx, hy = lg_py - ge.by;
        float hit = ge.move == GE_DAZZLING_GLEAM ? .095f : ge.move == GE_HYPNOSIS ? .090f : .075f;
        if (hypotf(hx, hy) < hit || ge.blife > (ge.move == GE_SLUDGE_BOMB ? 3.2f : 2.8f)) {
            ge.ix = lg_px, ge.iy = lg_py, ge.iage = 0.f;
            if (ge.move == GE_HYPNOSIS) {
                ge.sleep = 3.6f;
                ge.cooldown = 1.0f + .5f * ge_randf(&ge.seed);
            } else if (ge.move == GE_DREAM_EATER) {
                ge.drain = ge.sleep > 0.f ? 1.0f : .65f;
                ge.drain_max = ge.drain;
                ge.sleep = 0.f;
                ge.cooldown = 2.3f + 1.9f * ge_randf(&ge.seed);
            } else {
                if (ge.move == GE_SLUDGE_BOMB)
                    ge.poison = 1;
                else if (ge.move == GE_VENOSHOCK)
                    ge.poison = 0;
                ge.cooldown = 2.3f + 1.9f * ge_randf(&ge.seed);
            }
            ge.state = 0;
        }
    }
}

static void ge_draw_stars(float t) {
    float side = PW / (float)PH;
    for (int k = 0; k < 74; k++) {
        float sx = (rand1((uint32_t)k * 3 + 11) * 2.f - 1.f) * (side - .05f);
        float sy = (rand1((uint32_t)k * 3 + 12) * 2.f - 1.f) * .94f;
        float tw = .42f + .58f * sat(sinf(t * (.35f + rand1((uint32_t)k + 200) * .9f) + k * 1.3f));
        char ch = k % 7 == 0 ? '+' : k % 3 == 0 ? ':' : '.';
        float a = (.38f + .26f * rand1((uint32_t)k + 90)) * tw;
        ge_put(lg_i(sx), lg_j(sy), ch, .52f * a + .10f, .44f * a + .08f, .86f * a + .12f);
    }
}

static void ge_draw_embers(float t) {
    float side = PW / (float)PH;
    for (int k = 0; k < 24; k++) {
        float speed = .012f + .028f * rand1((uint32_t)k + 44);
        float span = 2.f * side + .4f;
        float x = fmodf(rand1((uint32_t)k + 7) * span + t * speed * (k & 1 ? 1.f : -.7f), span) - side - .1f;
        float y = .18f + .80f * rand1((uint32_t)k + 21) + .05f * sinf(t * (.5f + rand1((uint32_t)k + 3)) + k);
        float a = .26f + .26f * sat(sinf(t * 1.1f + k * 1.9f));
        ge_put(lg_i(x), lg_j(y), k & 1 ? '~' : '.', .34f * a, .10f * a, .68f * a);
    }
}

static void ge_draw_trail(float t) {
    if (ge.trn == 0 || ge.move == GE_THUNDERBOLT)
        return;
    const GeMove *mv = &ge_move[ge.move];
    for (int q = 1; q < ge.trn; q++) {
        float f = 1.f - q / (float)ge.trn;
        float wobx = sinf(q * .85f - t * 9.f) * (.010f + .022f * f);
        float woby = cosf(q * 1.3f + t * 7.f) * (.010f + .018f * f);
        int i = lg_i(ge.trx[q] + wobx), j = lg_j(ge.try_[q] + woby);
        float a = .16f + .60f * f;
        char ch;
        float r, g, b, sr, sg, sb;
        switch (ge.move) {
        case GE_SLUDGE_BOMB:
            ch = q < 6 ? 'o' : q < 13 ? '~' : '.';
            r = mv->r * a + .04f, g = mv->g * a + .03f, b = mv->b * a + .02f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .03f; sb = mv->b2 * a + .02f;
            break;
        case GE_DARK_PULSE:
            ch = q < 5 ? 'O' : q < 12 ? 'o' : ':';
            r = mv->r * a * .85f + .05f, g = mv->g * a * .7f + .02f, b = mv->b * a * .8f + .05f;
            sr = mv->r2 * a + .05f; sg = mv->g2 * a + .02f; sb = mv->b2 * a + .06f;
            break;
        case GE_DAZZLING_GLEAM:
            ch = q < 6 ? '*' : q < 13 ? '+' : '.';
            r = mv->r * a + .06f; g = mv->g * a + .04f; b = mv->b * a + .06f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .04f; sb = mv->b2 * a + .06f;
            break;
        case GE_WILL_O_WISP:
            ch = q < 6 ? '*' : q < 12 ? '~' : '.';
            r = mv->r * a + .03f; g = mv->g * a + .04f; b = mv->b * a + .08f;
            sr = mv->r2 * a + .05f; sg = mv->g2 * a + .06f; sb = mv->b2 * a + .08f;
            break;
        case GE_HYPNOSIS:
            ch = q < 6 ? 'o' : q < 13 ? '~' : '.';
            r = mv->r * a + .05f; g = mv->g * a + .03f; b = mv->b * a + .06f;
            sr = mv->r2 * a + .05f; sg = mv->g2 * a + .04f; sb = mv->b2 * a + .07f;
            break;
        case GE_DREAM_EATER:
            ch = q < 5 ? 'x' : q < 12 ? ':' : '.';
            r = mv->r * a * .85f + .04f; g = mv->g * a * .8f + .02f; b = mv->b * a * .85f + .05f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .03f; sb = mv->b2 * a + .06f;
            break;
        case GE_VENOSHOCK:
            ch = q < 6 ? 'o' : q < 12 ? ':' : '.';
            r = mv->r * a + .05f; g = mv->g * a + .02f; b = mv->b * a + .07f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .04f; sb = mv->b2 * a + .06f;
            break;
        case GE_FOCUS_BLAST:
            ch = q < 5 ? '@' : q < 11 ? '*' : '.';
            r = mv->r * a + .06f; g = mv->g * a + .05f; b = mv->b * a + .03f;
            sr = mv->r2 * a + .05f; sg = mv->g2 * a + .05f; sb = mv->b2 * a + .05f;
            break;
        case GE_HEX:
            ch = q < 6 ? 'x' : q < 12 ? '~' : '.';
            r = mv->r * a + .04f; g = mv->g * a + .02f; b = mv->b * a + .07f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .03f; sb = mv->b2 * a + .06f;
            break;
        default:
            ch = q < 6 ? '*' : q < 13 ? '~' : '.';
            r = mv->r * a + .08f; g = mv->g * a + .03f; b = mv->b * a + .10f;
            sr = mv->r2 * a + .04f; sg = mv->g2 * a + .02f; sb = mv->b2 * a + .06f;
            break;
        }
        ge_put(i, j, ch, r, g, b);
        if (q < 11 && (q & 1))
            ge_put(i + 1, j + (q & 2 ? 1 : -1), ':',
                   mixf(r, sr, .65f), mixf(g, sg, .65f), mixf(b, sb, .65f));
    }
}

static void ge_draw_orb(float cx, float cy, float radius, float t, float power) {
    if (radius < .012f)
        return;
    const GeMove *mv = &ge_move[ge.move];
    int i0 = MAX(0, lg_i(cx - radius * 1.6f)), i1 = MIN(GW - 1, lg_i(cx + radius * 1.6f));
    int j0 = MAX(0, lg_j(cy - radius * 1.6f)), j1 = MIN(GH - 1, lg_j(cy + radius * 1.6f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float dx = lg_x(i) - cx, dy = lg_y(j) - cy;
            float q = hypotf(dx, dy) / radius;
            if (q > 1.55f)
                continue;
            float ang = atan2f(dy, dx);
            if (ge.move == GE_THUNDERBOLT) {
                if (q < .58f) {
                    float core = q < .32f ? 1.04f : .92f;
                    ge_put(i, j, q < .32f ? '@' : 'O', 1.02f * core * power,
                           .98f * core * power, .78f * core * power);
                } else if (q <= 1.04f) {
                    float jag = sinf(ang * 9.f + t * 16.f + q * 8.f);
                    float hi = .62f + .38f * sat(jag);
                    char ch = q > .90f ? '*' : jag > .30f ? '@' : jag > -.15f ? '+' : '~';
                    ge_put(i, j, ch, (1.02f * hi + .04f) * power,
                           (.90f * hi + .03f) * power, (.34f + .25f * hi) * power);
                } else {
                    float w = (q - 1.04f) / .51f;
                    float sw = sinf(ang * 7.f - t * 11.f + q * 9.f);
                    if (sw > .20f && (((i + j) & 1) || w < .35f)) {
                        float a = (1.f - w) * (.55f + .45f * sw) * power;
                        ge_put(i, j, sw > .55f ? '*' : '~', 1.02f * a + .05f,
                               .90f * a + .04f, .32f * a + .03f);
                    }
                }
            } else if (ge.move == GE_SLUDGE_BOMB) {
                if (q < .55f) {
                    float bub = sinf(ang * 3.f + q * 11.f - t * 8.f);
                    if (bub > .20f)
                        ge_put(i, j, bub > .65f ? 'O' : 'o', mv->r * power * .42f,
                               mv->g * power * .55f, mv->b * power * .55f);
                    else
                        ge_put(i, j, ' ', 0.f, 0.f, 0.f);
                } else if (q <= 1.05f) {
                    float rim = .62f + .38f * sat(sinf(ang * 4.f + t * 7.f + q * 6.f));
                    float hi = expf(-sq((ang + 2.2f) / .60f)) * q;
                    char ch = q > .88f ? 'O' : q > .74f ? '*' : '%';
                    ge_put(i, j, ch, (mv->r * rim + .08f + mv->r2 * hi) * power,
                           (mv->g * rim + .08f + mv->g2 * hi) * power,
                           (mv->b * rim + .04f) * power);
                } else {
                    float w = (q - 1.05f) / .50f;
                    if (sinf(ang * 5.f - t * 5.f) > .25f && (((i + j) & 1) || w < .45f)) {
                        float a = (1.f - w) * power * .85f;
                        ge_put(i, j, w < .45f ? '~' : '.', mv->r * a, mv->g * a, mv->b * a);
                    }
                }
            } else if (ge.move == GE_DARK_PULSE) {
                if (q < .58f) {
                    float sw = sinf(ang * 2.f + q * 8.f - t * 9.f);
                    ge_put(i, j, sw > .35f ? 'x' : ' ', mv->r2 * power * .45f,
                           mv->g2 * power * .45f, mv->b2 * power * .55f);
                } else if (q <= 1.02f) {
                    float rim = .55f + .45f * sat(sinf(ang * 6.f - t * 12.f));
                    char ch = q > .90f ? '@' : q > .76f ? 'O' : '*';
                    ge_put(i, j, ch, (mv->r * rim + .05f) * power,
                           (mv->g * rim + .02f) * power, (mv->b * rim + .08f) * power);
                } else {
                    float w = (q - 1.02f) / .53f;
                    float sw = sinf(ang * 3.f + t * 10.f + q * 7.f);
                    if (sw > .15f && ((i + j) & 1)) {
                        float a = (1.f - w) * (.5f + .5f * sw) * power * .75f;
                        ge_put(i, j, sw > .6f ? '~' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else if (ge.move == GE_DAZZLING_GLEAM) {
                if (q < .34f) {
                    ge_put(i, j, '@', 1.f * power, .95f * power, 1.f * power);
                } else if (q <= 1.02f) {
                    float ray = sinf(ang * 4.f + t * 6.f);
                    char ch = q > .86f ? '*' : ray > .2f ? '+' : 'x';
                    int alt = ((int)(ang / GE_TAU * 8.f + 8.f)) & 1;
                    ge_put(i, j, ch, (alt ? mv->r : mv->r2) * power + .08f,
                           (alt ? mv->g : mv->g2) * power + .06f,
                           (alt ? mv->b : mv->b2) * power + .08f);
                } else {
                    float w = (q - 1.02f) / .53f;
                    if (sinf(ang * 6.f + t * 8.f + q * 5.f) > .1f && (((i + j) & 1) || w < .35f)) {
                        float a = (1.f - w) * power;
                        int alt = ((int)(ang / GE_TAU * 8.f + 8.f)) & 1;
                        ge_put(i, j, w < .35f ? '+' : '.', (alt ? mv->r2 : mv->r) * a,
                               (alt ? mv->g2 : mv->g) * a, (alt ? mv->b2 : mv->b) * a);
                    }
                }
            } else if (ge.move == GE_WILL_O_WISP) {
                if (q < .42f) {
                    ge_put(i, j, '@', .92f * power, .98f * power, 1.f * power);
                } else if (q <= 1.0f) {
                    float flame = sat(1.f - q) * (.72f + .28f * sinf(ang * 3.f - t * 13.f));
                    char ch = q > .82f ? 'O' : q > .60f ? '*' : '~';
                    ge_put(i, j, ch, (mv->r * flame + .10f) * power, (mv->g * flame + .12f) * power,
                           (mv->b * flame + .10f) * power);
                } else {
                    float w = (q - 1.0f) / .45f;
                    float sw = sinf(ang * 3.f - t * 8.f + q * 6.f);
                    if (sw > .20f && ((i + j) & 1 || sw > .6f)) {
                        float a = (1.f - w) * (.45f + .55f * sw) * power;
                        ge_put(i, j, sw > .55f ? '~' : '.', mv->r * a, mv->g * a, mv->b * a);
                    }
                }
            } else if (ge.move == GE_HYPNOSIS) {
                /* Swirling pink-violet pendulum rings. */
                if (q < .30f) {
                    ge_put(i, j, q < .15f ? '@' : 'o', .95f * power, .48f * power, 1.0f * power);
                } else if (q <= 1.0f) {
                    float band = .55f + .45f * sat(sinf(q * 12.f - t * 7.f + ang * 2.f));
                    if (band > .22f || q > .75f) {
                        char ch = q > .88f ? 'O' : band > .72f ? '@' : band > .40f ? 'o' : '~';
                        ge_put(i, j, ch, (mv->r * band + .08f + mv->r2 * (1.f - q) * .25f) * power,
                               (mv->g * band + .06f + mv->g2 * (1.f - q) * .20f) * power,
                               (mv->b * band + .08f) * power);
                    }
                } else {
                    float w = (q - 1.0f) / .55f;
                    if (sinf(ang * 4.f + q * 10.f - t * 6.f) > .15f && (((i + j) & 1) || w < .4f)) {
                        float a = (1.f - w) * power * .85f;
                        ge_put(i, j, w < .4f ? '~' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else if (ge.move == GE_DREAM_EATER) {
                /* A dark violet void with a hungry wispy rim. */
                if (q < .72f) {
                    float sw = sinf(ang * 3.f + q * 12.f - t * 8.f);
                    if (q < .26f)
                        ge_put(i, j, '@', mv->r * power * .85f + .10f, mv->g * power * .6f + .06f, mv->b * power * .95f + .12f);
                    else if (sw > .05f)
                        ge_put(i, j, sw > .62f ? 'x' : 'o', (mv->r * .55f + .06f) * power,
                               (mv->g * .55f + .04f) * power, (mv->b * .70f + .08f) * power);
                    else
                        ge_put(i, j, ' ', 0.f, 0.f, 0.f);
                } else if (q <= 1.04f) {
                    float rim = .62f + .38f * sat(sinf(ang * 5.f - t * 10.f));
                    char ch = q > .92f ? 'O' : q > .80f ? '*' : 'x';
                    ge_put(i, j, ch, (mv->r * rim + .07f) * power, (mv->g * rim + .04f) * power,
                           (mv->b * rim + .10f) * power);
                } else {
                    float w = (q - 1.04f) / .51f;
                    float sw = sinf(ang * 3.f + t * 9.f + q * 7.f);
                    if (sw > .15f && ((i + j) & 1)) {
                        float a = (1.f - w) * (.5f + .5f * sw) * power * .8f;
                        ge_put(i, j, sw > .6f ? 'x' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else if (ge.move == GE_VENOSHOCK) {
                /* A compact purple dart with a hot lilac core. */
                if (q < .42f)
                    ge_put(i, j, '@', .96f * power, .86f * power, 1.02f * power);
                else if (q <= 1.0f) {
                    float rim = .60f + .40f * sat(sinf(ang * 4.f + q * 9.f - t * 15.f));
                    char ch = q > .86f ? 'O' : q > .62f ? '*' : '#';
                    ge_put(i, j, ch, (mv->r * rim + .10f) * power, (mv->g * rim + .06f) * power,
                           (mv->b * rim + .12f) * power);
                } else {
                    float w = (q - 1.0f) / .55f;
                    if (sinf(ang * 5.f - t * 13.f) > .2f && ((i + j) & 1)) {
                        float a = (1.f - w) * power * .8f;
                        ge_put(i, j, w < .45f ? 'o' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else if (ge.move == GE_FOCUS_BLAST) {
                /* Compressed orange sphere with a white-hot core. */
                if (q < .42f)
                    ge_put(i, j, '@', 1.04f * power, 1.0f * power, .88f * power);
                else if (q <= 1.0f) {
                    float band = .68f + .32f * sat(sinf(ang * 5.f + t * 18.f + q * 6.f));
                    char ch = q > .86f ? 'O' : band > .62f ? '#' : '%';
                    ge_put(i, j, ch, (mv->r * band + .08f) * power, (mv->g * band + .07f) * power,
                           (mv->b * band + .04f) * power);
                } else {
                    float w = (q - 1.0f) / .55f;
                    if (sinf(ang * 6.f + t * 20.f + q * 8.f) > .1f) {
                        float a = (1.f - w) * power * .9f;
                        int alt = ((int)(ang / GE_TAU * 8.f + 8.f)) & 1;
                        ge_put(i, j, w < .4f ? '+' : '.', (alt ? mv->r : mv->r2) * a,
                               (alt ? mv->g : mv->g2) * a, (alt ? mv->b : mv->b2) * a);
                    }
                }
            } else if (ge.move == GE_ICE_PUNCH) {
                /* A cold white-cyan fist. */
                if (q < .50f)
                    ge_put(i, j, '@', .96f * power, 1.0f * power, 1.05f * power);
                else if (q <= 1.0f) {
                    float rim = .62f + .38f * sat(sinf(ang * 5.f + t * 14.f + q * 7.f));
                    char ch = q > .86f ? 'O' : q > .62f ? '*' : '+';
                    ge_put(i, j, ch, (mv->r * rim + .08f) * power, (mv->g * rim + .10f) * power,
                           (mv->b * rim + .12f) * power);
                } else {
                    float w = (q - 1.0f) / .55f;
                    if (sinf(ang * 6.f + q * 9.f - t * 10.f) > .25f && ((i + j) & 1)) {
                        float a = (1.f - w) * power * .85f;
                        ge_put(i, j, w < .45f ? '+' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else if (ge.move == GE_HEX) {
                /* A small cursed sigil, purple and restless. */
                float sw = sinf(ang * 5.f + q * 10.f - t * 9.f);
                if (q < .5f)
                    ge_put(i, j, sw > .2f ? 'x' : '@', .62f * power, .26f * power, 1.0f * power);
                else if (q <= 1.0f) {
                    char ch = q > .86f ? 'O' : sw > .45f ? 'x' : sw > 0.f ? 'o' : '~';
                    ge_put(i, j, ch, (mv->r * .75f + .14f) * power, (mv->g * .75f + .08f) * power,
                           (mv->b * .85f + .14f) * power);
                } else {
                    float w = (q - 1.0f) / .55f;
                    if (sinf(ang * 3.f - t * 11.f + q * 6.f) > .2f && ((i + j) & 1)) {
                        float a = (1.f - w) * power * .8f;
                        ge_put(i, j, w < .45f ? '~' : '.', mv->r2 * a, mv->g2 * a, mv->b2 * a);
                    }
                }
            } else {
                /* Shadow Ball */
                if (q < .60f) {
                    float sw = sinf(ang * 3.f + q * 7.f - t * 12.f);
                    if (sw > .55f)
                        ge_put(i, j, sw > .85f ? '~' : 'o', .32f * power, .08f * power, .66f * power);
                    else
                        ge_put(i, j, ' ', 0.f, 0.f, 0.f);
                } else if (q <= 1.02f) {
                    float rim = .68f + .32f * sat(sinf(ang * 5.f + t * 10.f + .8f));
                    float hi = expf(-sq((ang + 2.35f) / .55f)) * q;
                    char ch = q > .88f ? 'O' : q > .74f ? '*' : '%';
                    ge_put(i, j, ch, (.66f * rim + .20f + .50f * hi) * power,
                           (.32f * rim + .10f + .46f * hi) * power, (1.0f * rim + .05f + .40f * hi) * power);
                } else {
                    float w = (q - 1.02f) / .53f;
                    float sw = sinf(ang * 4.f + t * 14.f + q * 8.f);
                    if (sw > .30f && (((i + j) & 1) || sw > .6f)) {
                        float a = (1.f - w) * (sw * .6f + .4f) * power;
                        ge_put(i, j, sw > .55f ? '~' : '.', .52f * a, .18f * a, 1.05f * a);
                    }
                }
            }
        }
}

static void ge_draw_wisps(float t) {
    for (int k = 0; k < 3; k++) {
        float cx = ge.bx, cy = ge.by;
        int at = k * 7;
        if (k == 1) {
            if (ge.trn <= at)
                continue;
            cx = ge.trx[at] + .026f * cosf(t * 7.f + 1.f);
            cy = ge.try_[at] - .020f + .020f * sinf(t * 8.f);
        } else if (k == 2) {
            at = 14;
            if (ge.trn <= at)
                continue;
            cx = ge.trx[at] + .026f * cosf(t * 6.f + 3.4f);
            cy = ge.try_[at] + .020f + .020f * sinf(t * 7.f + 1.2f);
        }
        ge_draw_orb(cx, cy, .062f - k * .010f, t, .96f - k * .16f);
    }
}

/* Venoshock: three darts in a fan, or five when the pointer is poisoned. */
static void ge_draw_venom(float t) {
    if (ge.move != GE_VENOSHOCK || ge.state != 2)
        return;
    const GeMove *mv = &ge_move[ge.move];
    int n = ge.venom_boost ? 5 : 3;
    float dx = lg_px - ge.x, dy = lg_py - ge.y, l = hypotf(dx, dy) + 1e-4f;
    float nx = -dy / l, ny = dx / l;
    for (int k = 0; k < n; k++) {
        float off = (k - (n - 1) * .5f) * (.028f + .006f * ge.venom_boost);
        int at = 1 + (k % 3) * 3;
        float cx = ge.bx, cy = ge.by;
        if (ge.trn > at) {
            cx = ge.trx[at], cy = ge.try_[at];
        }
        float wob = sinf(t * 16.f + k * 1.7f) * .006f;
        cx += nx * (off + wob), cy += ny * (off + wob);
        float rad = .030f - k * .0018f;
        int i0 = MAX(0, lg_i(cx - rad * 1.9f)), i1 = MIN(GW - 1, lg_i(cx + rad * 1.9f));
        int j0 = MAX(0, lg_j(cy - rad * 1.9f)), j1 = MIN(GH - 1, lg_j(cy + rad * 1.9f));
        for (int j = j0; j <= j1; j++)
            for (int i = i0; i <= i1; i++) {
                float ex = lg_x(i) - cx, ey = lg_y(j) - cy;
                float q = hypotf(ex, ey) / rad;
                if (q > 1.15f)
                    continue;
                char ch = q < .42f ? '@' : q < .82f ? 'o' : '.';
                float hi = ge.venom_boost ? 1.12f : .94f;
                ge_put(i, j, ch, (mv->r * hi + .10f) * (1.f - .35f * q),
                       (mv->g * hi + .06f) * (1.f - .35f * q),
                       (mv->b * hi + .14f) * (1.f - .35f * q));
            }
    }
}

/* Ice Punch: a short lunge, a cyan-white fist arc and a six-armed snowflake. */
static void ge_draw_icepunch(float t) {
    if (ge.state != 2 || ge.move != GE_ICE_PUNCH)
        return;
    float u = sat(ge.blife / .30f);
    float a = atan2f(lg_py - ge.y, lg_px - ge.x);
    float ca = cosf(a), sa = sinf(a);
    /* Heel of the palm comes forward with the lunge. */
    float ps = ge_depth();
    float hx = ge.x + ca * (.21f + .05f * u) * ps, hy = ge.y + sa * (.21f + .05f * u) * ps - .014f * ps;
    for (int s = 1; s <= 15; s++) {
        float f = s / 15.f;
        float cx = hx + (lg_px - hx) * f, cy = hy + (lg_py - hy) * f;
        int i = lg_i(cx), j = lg_j(cy);
        ge_put(i, j, '@', .98f, 1.02f, 1.06f);
        ge_put(i + 1, j, '*', .46f, .86f, 1.04f);
        ge_put(i, j - 1, '+', .52f, .90f, 1.04f);
        ge_put(i - 1, j, 'o', .32f, .64f, .96f);
    }
    /* Three crescent arcs ahead of the fist. */
    for (int k = 0; k < 3; k++) {
        float rr = .070f + .080f * u - k * .020f;
        for (int s = 0; s < 25; s++) {
            float ang = a + (s / 24.f - .5f) * 2.15f;
            float cx = lg_px + cosf(ang) * rr, cy = lg_py + sinf(ang) * rr;
            float fade = 1.f - .28f * k;
            ge_put(lg_i(cx), lg_j(cy), k == 0 ? '*' : k == 1 ? '+' : '.',
                   .62f * fade + .16f, .92f * fade + .06f, 1.04f * fade + .02f);
        }
    }
    /* Snowflake burst. */
    float sr = .085f + .125f * u;
    for (int k = 0; k < 6; k++) {
        float ang = k * GE_TAU / 6.f + .35f + t * 1.2f;
        for (int q = 1; q <= 7; q++) {
            float f = q / 7.f;
            if (q >= 3 && f < .55f)
                continue;
            float cx = lg_px + cosf(ang) * sr * f, cy = lg_py + sinf(ang) * sr * f;
            ge_put(lg_i(cx), lg_j(cy), q < 3 ? '*' : q < 5 ? '+' : '.',
                   .72f * (1.f - f * .35f) + .18f, .98f - f * .12f, 1.05f);
        }
    }
}

/* Hex: five purple sigils close on the pointer inside a ghostly spiral. */
static void ge_draw_hex(float t) {
    if (ge.state != 2 || ge.move != GE_HEX)
        return;
    const GeMove *mv = &ge_move[ge.move];
    float u = sat(ge.blife / .46f);
    float rad = .34f * (1.f - u) + .035f;
    float spin = t * 2.4f;
    for (int k = 0; k < 5; k++) {
        float ang = k * GE_TAU / 5.f + spin;
        float sx = lg_px + cosf(ang) * rad, sy = lg_py + sinf(ang) * rad * .86f;
        int ci = lg_i(sx), cj = lg_j(sy);
        for (int q = -2; q <= 2; q++)
            for (int r = -2; r <= 2; r++) {
                if (fabsf((float)q) == 2.f && fabsf((float)r) == 2.f)
                    continue;
                if ((fabsf((float)q) == 2.f || fabsf((float)r) == 2.f) && ((q + r) & 1))
                    continue;
                char ch = (q == 0 && r == 0) ? 'X' : (abs(q) + abs(r) <= 1) ? 'x' : '~';
                ge_put(ci + q, cj + r, ch, mv->r * .85f + .18f, mv->g * .85f + .10f,
                       mv->b * .95f + .14f);
            }
    }
    for (int k = 0; k < 48; k++) {
        float f = k / 47.f;
        float ang = f * 7.5f + spin * 1.8f + u * 4.f;
        float rr = rad * (1.f - .62f * f);
        ge_put(lg_i(lg_px + cosf(ang) * rr), lg_j(lg_py + sinf(ang) * rr * .86f),
               k % 3 == 0 ? 'x' : k % 3 == 1 ? '~' : '.',
               mv->r2 * (.55f - .25f * f) + .05f, mv->g2 * (.55f - .25f * f) + .04f,
               mv->b2 * (.60f - .20f * f) + .08f);
    }
}

static void ge_draw_bolt(float t) {
    if (ge.move != GE_THUNDERBOLT || ge.state != 2)
        return;
    float x0 = ge.ox, y0 = ge.oy, x1 = lg_px, y1 = lg_py;
    float dx = x1 - x0, dy = y1 - y0, len = hypotf(dx, dy);
    if (len < .01f)
        return;
    float nx = -dy / len, ny = dx / len;
    float fade = sat(1.f - ge.blife / .34f);
    int steps = (int)(len / .028f) + 8;
    if (steps > 78)
        steps = 78;
    int tick = (int)(t * 36.f);
    float prevx = x0, prevy = y0;
    for (int s = 1; s <= steps; s++) {
        float f = s / (float)steps;
        float jitter = (rand1((uint32_t)(tick * 131 + s * 17)) - .5f) * .10f *
                       sinf(f * 3.14159f) * (.40f + .60f * fade);
        float px = x0 + dx * f + nx * jitter;
        float py = y0 + dy * f + ny * jitter;
        for (int q = 1; q <= 2; q++) {
            float ff = q / 2.f;
            float mx = prevx + (px - prevx) * ff, my = prevy + (py - prevy) * ff;
            int i = lg_i(mx), j = lg_j(my);
            ge_put(i, j, '@', .98f * (.55f + .45f * fade), .94f * (.55f + .45f * fade), .70f);
            if (fade > .22f) {
                ge_put(i + 1, j, '*', .95f * fade, .78f * fade, .24f * fade);
                ge_put(i - 1, j, '+', .84f * fade, .64f * fade, .16f * fade);
                ge_put(i, j + 1, '*', .88f * fade, .72f * fade, .22f * fade);
                ge_put(i, j - 1, '~', .62f * fade, .46f * fade, .12f * fade);
            }
        }
        if (s % 7 == 3 && f < .88f) {
            float j2 = (rand1((uint32_t)(tick * 71 + s * 9)) - .5f) * .22f;
            for (int q = 1; q <= 4; q++) {
                float ff = q / 4.f;
                float bx = x0 + dx * (f + .09f * ff) + nx * (jitter + (j2 - jitter) * ff);
                float by = y0 + dy * (f + .09f * ff) + ny * (jitter + (j2 - jitter) * ff);
                ge_put(lg_i(bx), lg_j(by), q < 3 ? '~' : '.', .72f * fade + .10f,
                       .55f * fade + .06f, .16f * fade + .04f);
            }
        }
        prevx = px, prevy = py;
    }
    /* hot core with a second jittered filament makes the bolt readable at cell size */
    for (int q = 1; q <= 12; q++) {
        float f = q / 12.f;
        float px = x0 + dx * f, py = y0 + dy * f;
        float jit = (rand1((uint32_t)(tick * 53 + q * 29)) - .5f) * .055f * sinf(f * 3.14159f);
        ge_put(lg_i(px + nx * jit), lg_j(py + ny * jit), q & 1 ? '+' : '*',
               .98f * (.60f + .40f * fade), .92f * (.60f + .40f * fade), .48f);
        if (fade > .35f)
            ge_put(lg_i(px - nx * jit * 1.4f), lg_j(py - ny * jit * 1.4f), '~',
                   .86f * fade, .72f * fade, .26f * fade);
    }
    ge_put(lg_i(x0), lg_j(y0), '*', 1.f, .98f, .80f);
    ge_put(lg_i(x1), lg_j(y1), '*', 1.f, .96f, .74f);
}

static void ge_draw_charge(float t, float charge) {
    const GeMove *mv = &ge_move[ge.move];
    for (int k = 0; k < 16; k++) {
        float life = fmodf(t * .95f + k * .173f, 1.f);
        float a = k * 2.399f + t * 2.0f + life * 3.0f;
        float rad = .30f * (1.f - life) + .035f;
        float px = ge.ox + cosf(a) * rad;
        float py = ge.oy + sinf(a) * rad * .85f;
        float b = (1.f - life) * (.35f + .65f * charge);
        int alt = k & 1;
        ge_put(lg_i(px), lg_j(py), life < .5f ? '*' : '.',
               ((alt ? mv->r2 : mv->r) * b + .06f),
               ((alt ? mv->g2 : mv->g) * b + .04f),
               ((alt ? mv->b2 : mv->b) * b + .08f));
    }
}

/* Signed distance to a capsule (a rounded segment). */
static float ge_capsule(float px, float py, float ax, float ay, float bx, float by, float r) {
    float bax = bx - ax, bay = by - ay;
    float h = sat(((px - ax) * bax + (py - ay) * bay) / (bax * bax + bay * bay + 1e-8f));
    return hypotf(px - ax - bax * h, py - ay - bay * h) - r;
}

/* Gengar, front view: a round dark-violet body, two big pointed ears, a crown tuft,
 * two back spikes per side, red slanted eyes, a wide four-tooth grin, short arms with
 * three claws and stubby feet with three toes. World units, y down. */
static void ge_draw_sprite(float t, int charging, float charge, float orbx, float orby) {
    float gx = ge.x, gy = ge.y;
    float ps = ge_depth(); /* whole sprite scales around its anchor as Gengar moves in Z */
    float tx = ge.state == 2 ? ge.bx : lg_px, ty = ge.state == 2 ? ge.by : lg_py;
    float gax = (tx - gx) / fmaxf(ps, .5f), gay = (ty - gy) / fmaxf(ps, .5f);
    float lookx = fminf(fmaxf(gax * 1.2f, -1.f), 1.f);
    float looky = fminf(fmaxf(gay * 1.2f, -1.f), 1.f);
    float open = charging ? .45f + .55f * charge : ge.state == 2 ? .55f : 0.f;
    float lift = charging ? .45f + .55f * charge : ge.state == 2 ? .40f : 0.f;
    int j0 = MAX(0, lg_j(gy - .37f * ps)), j1 = MIN(GH - 1, lg_j(gy + .40f * ps));
    int i0 = MAX(0, lg_i(gx - .36f * ps)), i1 = MIN(GW - 1, lg_i(gx + .36f * ps));
    const float lx = -.34f, ly = -.42f, lz = .84f;
    const GeMove *mv = &ge_move[ge.move];
    float tw = .005f * sinf(t * 1.8f); /* ear tips breathe a little */
    /* Three-quarter view: the whole body leans, the face shifts towards the pointer
     * and the near side opens while the far side tucks in. */
    float tr = fminf(fmaxf(ge.turn, -1.f), 1.f);
    float tl = fminf(fmaxf(ge.tilt, -1.f), 1.f);
    float face_x = tr * .052f, face_y = tl * .020f;
    float lean = tr * .050f;
    /* Arm frame: a stubby limb that lifts while attacking, three pointed claws. */
    float th = .22f - 1.05f * lift;
    float arm_sx = .165f, arm_sy = .062f;
    float hand_xs[2], hand_ys[2], foot_sws[2];
    GeTri ear_tri[2], inner_tri[2], back_tri[2][2], finger_tri[2][3], toe_tri[2][3];
    float cth = cosf(th), sth = sinf(th);
    for (int sdi = 0; sdi < 2; sdi++) {
        float sd = sdi ? 1.f : -1.f;
        hand_xs[sdi] = arm_sx + .115f * (1.f - .16f * sd * tr) * cth;
        hand_ys[sdi] = arm_sy + .115f * (1.f - .16f * sd * tr) * sth;
        for (int k = 0; k < 3; k++) {
            float kf = k - 1.f;
            float a = th + kf * .70f;
            float bx1 = hand_xs[sdi] + .034f * cosf(a - .24f);
            float by1 = hand_ys[sdi] + .034f * sinf(a - .24f);
            float bx2 = hand_xs[sdi] + .034f * cosf(a + .24f);
            float by2 = hand_ys[sdi] + .034f * sinf(a + .24f);
            finger_tri[sdi][k] = ge_tri_make(bx1, by1, bx2, by2,
                                             hand_xs[sdi] + .090f * cosf(a),
                                             hand_ys[sdi] + .090f * sinf(a));
        }
        foot_sws[sdi] = .004f * sinf(t * 2.1f + (sdi ? 1.4f : 0.f));
        float fy = .320f + foot_sws[sdi];
        for (int k = 0; k < 3; k++) {
            float kf = k - 1.f;
            float a = 1.02f + kf * .48f;
            float bx1 = .112f + .034f * cosf(a - .25f), by1 = fy + .034f * sinf(a - .25f);
            float bx2 = .112f + .034f * cosf(a + .25f), by2 = fy + .034f * sinf(a + .25f);
            toe_tri[sdi][k] = ge_tri_make(bx1, by1, bx2, by2,
                                           .112f + .086f * cosf(a), fy + .086f * sinf(a));
        }
        float spike = -.040f * sd * tr;
        back_tri[sdi][0] = ge_tri_make(.148f, -.088f, .178f, -.020f, .252f + spike, -.060f);
        back_tri[sdi][1] = ge_tri_make(.186f, .132f, .188f, .204f, .254f + spike, .182f);
        float ear_near = -sd * tr;
        float ear_ew = 1.f + .17f * ear_near, ear_eh = 1.f + .25f * ear_near;
        float ear_bx = .055f, ear_by = -.158f;
        float ear_ox = ear_bx + .110f * ear_ew;
        float ear_oy = -.058f + .010f * (1.f - ear_eh) - .004f * ear_near;
        float ear_tx = ear_bx + .183f * (1.f + .12f * ear_near) + .016f * tr + tw;
        float ear_ty = ear_by - .174f * ear_eh - tw + .012f * tl;
        ear_tri[sdi] = ge_tri_make(ear_bx, ear_by, ear_ox, ear_oy, ear_tx, ear_ty);
        float in_ax = ear_bx + .045f * ear_ew, in_ay = ear_by - .004f * ear_eh;
        float in_bx = ear_bx + .093f * ear_ew, in_by = ear_by + .032f * ear_eh;
        float in_cx = ear_bx + .149f * ear_ew + .013f * tr;
        float in_cy = ear_by - .116f * ear_eh - .7f * tw + .008f * tl;
        inner_tri[sdi] = ge_tri_make(in_ax, in_ay, in_bx, in_by, in_cx, in_cy);
    }
    GeTri crown_main = ge_tri_make(-.045f, -.150f, .045f, -.150f, .000f, -.234f);
    GeTri crown_side = ge_tri_make(.036f, -.148f, .098f, -.118f, .086f, -.206f);
    const float pulse = .96f + .04f * sinf(t * 2.2f);
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i), y = lg_y(j);
            float u0 = (x - gx) / ps, v0 = (y - gy) / ps;
            float head = sat((.10f - v0) / .38f);
            float u = u0 - lean * head;
            float v = v0 - tl * .012f * head;
            float au = fabsf(u);
            int side_idx = u < 0.f ? 0 : 1;
            float fu = u - face_x, fv = v - face_y;
            float fa = fabsf(fu);
            float fside = fu < 0.f ? -1.f : 1.f;
            float near = 1.f - .17f * fside * tr; /* near eye opens wider, far eye narrows */
            float hu = u - face_x * .60f, hau = fabsf(hu);
            float hand_x = hand_xs[side_idx], hand_y = hand_ys[side_idx];
            /* One round body: narrow dome at the head, full cheeks and belly. */
            float dbody = smin(ell(u, v - .073f, 0.f, .198f, .228f, 1.f),
                               ell(u, v - .130f, 0.f, .207f, .172f, 1.f), .060f);
            /* Big pointed ears leaning out from the top of the head. */
            float ear_side = hu < 0.f ? -1.f : 1.f;
            float ear_near = -ear_side * tr; /* +1 near ear, -1 far ear */
            int ear_idx = hu < 0.f ? 0 : 1;
            float dear = 1.f, dinner = 1.f, dcrown = 1.f;
            if (v < .04f) {
                dear = ge_trid(&ear_tri[ear_idx], hau, v);
                dinner = ge_trid(&inner_tri[ear_idx], hau, v);
                /* Crown tuft: a tall middle spike and shorter sides between the ears. */
                dcrown = fminf(ge_trid(&crown_main, hu, v), ge_trid(&crown_side, hau, v));
            }
            /* Two back spikes per side; the near side shows more of them. */
            float dback = 1.f;
            if (au > .12f && v > -.14f && v < .24f)
                dback = fminf(ge_trid(&back_tri[side_idx][0], au, v),
                              ge_trid(&back_tri[side_idx][1], au, v));
            /* Short arms with three points on each hand; the far arm foreshortens. */
            float darm = 1.f, dfing = 1.f, dfing2 = 1.f, dhand = 1.f;
            if (au > .07f && v > -.20f && v < .28f) {
                darm = ge_capsule(au, v, arm_sx, arm_sy, hand_x, hand_y, .040f);
                for (int k = 0; k < 3; k++) {
                    float dk = ge_trid(&finger_tri[side_idx][k], au, v);
                    if (dk < dfing) { dfing2 = dfing; dfing = dk; }
                    else if (dk < dfing2) dfing2 = dk;
                }
                dhand = smin(darm, dfing, .010f);
            }
            /* Stubby feet with three small toes. */
            float dleg = 1.f, dtoe = 1.f, dtoe2 = 1.f, dfoot = 1.f;
            if (v > .19f) {
                float foot_sw = foot_sws[side_idx];
                float fx = .112f, fy = .320f + foot_sw;
                dleg = smin(ell(au - .094f, v - .282f - foot_sw, 0.f, .048f, .038f, 1.f),
                            ell(au - fx, v - fy, 0.f, .052f, .034f, 1.f), .018f);
                for (int k = 0; k < 3; k++) {
                    float dk = ge_trid(&toe_tri[side_idx][k], au, v);
                    if (dk < dtoe) { dtoe2 = dtoe; dtoe = dk; }
                    else if (dk < dtoe2) dtoe2 = dk;
                }
                dfoot = smin(dleg, dtoe, .008f);
            }
            float dhead = smin(dbody, smin(dear, dcrown, .014f), .020f);
            float dmin = fminf(fminf(dhead, dback), fminf(dhand, dfoot));
            if (dmin >= 0.f)
                continue;
            /* ---- Face (shifted towards the pointer, near eye wider) ---- */
            /* Tall slanted eyes: outer corner high, inner corner low, deep red. */
            float ex = fa - .074f, ey = fv + .014f;
            float ew = .035f * near, eh = .049f * (1.f + .05f * fside * tr);
            float qe = (ex * ex) / (ew * ew) + (ey * ey) / (eh * eh);
            float lid = -.005f - 1.08f * ex;
            if (qe < 1.f && ey > lid) {
                float px = ex + .005f - fside * lookx * .010f;
                float py = ey + .004f - looky * .012f;
                if ((px * px) / (.008f * .008f) + (py * py) / (.026f * .026f) < 1.f) {
                    float hx = px - .004f, hy = py - .015f;
                    if (hx * hx + hy * hy < .000070f)
                        ge_put(i, j, '*', .96f, .92f, .90f);
                    else
                        ge_put(i, j, ' ', .02f, .01f, .03f);
                    continue;
                }
                float glow = .92f + .18f * (charging ? charge : ge.state == 2 ? .60f : 0.f);
                float core = sat(1.f - qe * .55f);
                char ch = qe < .52f ? '@' : qe < .82f ? 'O' : 'o';
                ge_put(i, j, ch, (.94f + .04f * core) * glow, (.16f + .20f * core) * glow,
                       (.13f + .13f * core) * glow);
                continue;
            }
            /* Dark socket rim above and around the eyes, with a thin red edge. */
            float ow = .046f * near;
            float qo = (ex * ex) / (ow * ow) + (ey * ey) / (.068f * .068f);
            if (qo < 1.f && ey > lid - .020f && dbody < 0.f) {
                ge_put(i, j, ':', .045f, .030f, .085f);
                continue;
            }
            /* Wide grin: four big teeth in a dark frame, tilting with the turn. */
            float q = fu / .134f;
            if (fabsf(q) < 1.f) {
                float curve = sqrtf(fmaxf(0.f, 1.f - q * q));
                float tilt_mouth = tr * fu * .12f;
                float topy = .068f - .032f * q * q - tilt_mouth;
                float boty = .036f + .134f * curve - tilt_mouth;
                if (fv > topy && fv < boty) {
                    float t01 = (fv - topy) / fmaxf(boty - topy, 1e-4f);
                    float seams = fminf(fabsf(q), fminf(fabsf(q - .5f), fabsf(q + .5f)));
                    if (t01 < .16f || t01 > .87f - .42f * open) {
                        ge_put(i, j, 'M', .055f, .032f, .095f);
                    } else if (seams < .070f) {
                        ge_put(i, j, 'M', .060f, .034f, .105f);
                    } else {
                        float wet = sat((t01 - (.48f - .34f * open)) * 4.5f);
                        float r = mixf(.84f, .62f, wet), g = mixf(.86f, .68f, wet);
                        float edge = 1.f - sat((seams - .070f) / .12f) * .22f;
                        float bite = t01 < .26f ? .86f : 1.f; /* shadow under the upper lip */
                        char ch = seams < .18f ? '8' : wet > .55f ? 'M' : '@';
                        ge_put(i, j, ch, r * edge * bite, g * edge * bite, mixf(.91f, .84f, wet) * bite);
                    }
                    continue;
                }
                /* Dark outline hugging the grin, plus cheek creases. */
                if (fv > topy - .013f && fv < boty + .013f && fa < .146f) {
                    ge_put(i, j, 'M', .050f, .028f, .085f);
                    continue;
                }
            }
            if (fv > .055f && fv < .105f && fa > .128f && fa < .156f && dbody < 0.f) {
                ge_put(i, j, ':', .075f, .050f, .135f);
                continue;
            }
            /* Inner ear: a darker hollow, smaller and dimmer on the far ear. */
            if (dinner < 0.f && dear < 0.f) {
                float k = sat(.55f - v * .9f);
                float es = .72f + .28f * sat(.5f + .5f * ear_near);
                ge_put(i, j, k > .44f ? 'x' : ':', .115f * es, .075f * es, .235f * es);
                continue;
            }
            /* ---- Dark violet skin, shaded as a round body ---- */
            float nx = u / .225f, ny = (v - .070f) / .255f;
            float rr = nx * nx + ny * ny;
            if (rr > .92f) {
                float inv = .96f / sqrtf(rr);
                nx *= inv, ny *= inv, rr = nx * nx + ny * ny;
            }
            float nz = sqrtf(fmaxf(0.f, 1.f - rr));
            float diff = sat(nx * lx + ny * ly + nz * lz + .24f * tr * (nz - .25f));
            diff = sat(diff + .10f * sat(ny + .12f));
            float shade = .46f + .54f * diff;
            /* Belly and lower body fall into a deeper shadow. */
            float under = sat((v - .035f) / .30f);
            shade *= 1.f - .16f * under * under;
            float edge = -dmin;
            /* Dark contour, so the body stays dark against the night. */
            float outline = sat(1.f - edge * 110.f) * .28f;
            /* Cool moonlit rim from the top left, restrained. */
            float rim = sat(1.f - nz);
            float sideline = sat(nx * -.55f - ny * .55f + .22f);
            float rimlight = rim * rim * (.22f + .78f * sideline) +
                             .32f * sat(1.f - edge * 80.f) * sideline;
            float sr = mixf(.205f, .565f, shade), sg = mixf(.125f, .355f, shade);
            float sb = mixf(.315f, .660f, shade);
            sr *= 1.f - outline, sg *= 1.f - outline, sb *= 1.f - outline;
            sr += .120f * rimlight * (1.f - outline * .5f);
            sg += .095f * rimlight * (1.f - outline * .5f);
            sb += .190f * rimlight * (1.f - outline * .5f);
            /* Ear depth: the near ear catches the moonlight, the far ear falls back. */
            bool on_ear = dear < 0.f && dbody >= 0.f;
            if (on_ear) {
                float es = .68f + .32f * sat(.5f + .5f * ear_near);
                sr *= es, sg *= es, sb *= 1.f - (1.f - es) * .85f;
                float er = sat(-dear * 90.f) * sat(.5f + .5f * ear_near);
                sr += .055f * er, sg += .045f * er, sb += .095f * er;
            }
            bool on_back = dback < 0.f && dbody >= 0.f && dhead >= 0.f && dhand >= 0.f && dfoot >= 0.f;
            if (on_back)
                sr *= .66f, sg *= .60f, sb *= .80f;
            if (dfoot < 0.f && dbody >= 0.f) {
                float toes = sat((v - .335f) * 24.f);
                sr *= .88f - .12f * toes, sg *= .88f - .12f * toes, sb *= .90f - .10f * toes;
            }
            if (dhand < 0.f && dbody >= 0.f)
                sr *= .90f, sg *= .86f, sb *= .94f;
            /* Seams where the arms, claws and legs leave the body. */
            if (dfing < 0.f) {
                float claw = sat((au - hand_x + .028f) / .085f);
                sr *= 1.f - .16f * claw, sg *= 1.f - .16f * claw, sb *= 1.f - .12f * claw;
                /* dark groove between neighbouring claws, cool glint on the tips */
                float crease = sat(1.f - (dfing2 - dfing) * 170.f);
                float tip = sat((au - hand_x - .036f) * 20.f) * sat(-dfing * 45.f);
                sr = sr * (1.f - .34f * crease) + .085f * tip;
                sg = sg * (1.f - .34f * crease) + .075f * tip;
                sb = sb * (1.f - .32f * crease) + .145f * tip;
            }
            if (dtoe < 0.f) {
                float toe = sat((v - .336f) * 30.f);
                sr *= 1.f - .20f * toe, sg *= 1.f - .20f * toe, sb *= 1.f - .16f * toe;
                float crease = sat(1.f - (dtoe2 - dtoe) * 180.f);
                sr *= 1.f - .30f * crease, sg *= 1.f - .30f * crease, sb *= 1.f - .28f * crease;
            }
            if (dbody < 0.f && ((darm > -.014f && darm < .004f) || (dleg > -.014f && dleg < .004f)))
                sr *= .52f, sg *= .50f, sb *= .62f;
            /* Darker hollow between the ears and under the crown. */
            if (v < -.145f && hau < .075f && dbody < 0.f) {
                sr *= .76f, sg *= .74f, sb *= .82f;
            }
            if (charging || ge.state == 2) {
                float odx = x - orbx, ody = y - orby;
                float add = (charging ? charge * .40f : .36f) / (1.f + (odx * odx + ody * ody) * 45.f);
                sr += add * (mv->r * .9f + .15f);
                sg += add * (mv->g * .75f + .08f);
                sb += add * (mv->b * .95f + .18f);
            }
            static const char body_chars[] = "@M8&%#*x+=-:.";
            int idx = (int)((1.f - sat(shade + .08f * rimlight)) * 11.99f + (grain[j * GW + i] - .5f) * .7f);
            idx = idx < 0 ? 0 : idx > 11 ? 11 : idx;
            ge_put(i, j, body_chars[idx], sr * pulse, sg * pulse, sb * pulse);
        }
}

static void ge_draw_impact(float t) {
    if (ge.iage < 0.f)
        return;
    const GeMove *mv = &ge_move[ge.move];
    float u = sat(ge.iage / .80f), fade = 1.f - u;
    float imp = mv->impact * ((ge.move == GE_VENOSHOCK && ge.venom_boost) ? 1.35f : 1.f);
    float ringr = .04f + imp * (1.f - sq(1.f - u));
    float thick = (.024f + .020f * fade) * (ge.move == GE_FOCUS_BLAST ? .72f : 1.f);
    int i0 = MAX(0, lg_i(ge.ix - ringr - thick - .10f)), i1 = MIN(GW - 1, lg_i(ge.ix + ringr + thick + .10f));
    int j0 = MAX(0, lg_j(ge.iy - ringr - thick - .10f)), j1 = MIN(GH - 1, lg_j(ge.iy + ringr + thick + .10f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float dx = lg_x(i) - ge.ix, dy = lg_y(j) - ge.iy;
            float d = hypotf(dx, dy), q = (d - ringr) / thick;
            if (fabsf(q) < 1.f) {
                float a = (1.f - fabsf(q)) * fade;
                float hi = .60f + .40f * sat(sinf(atan2f(dy, dx) * 7.f - t * 7.f));
                char ch;
                float r, g, b;
                if (ge.move == GE_SLUDGE_BOMB) {
                    ch = q < -.25f ? 'o' : q < .20f ? 'O' : q < .55f ? '~' : '.';
                    r = mv->r * a * hi + .04f; g = mv->g * a * hi + .10f; b = mv->b * a + .03f;
                } else if (ge.move == GE_DARK_PULSE) {
                    ch = q < -.25f ? '@' : q < .15f ? 'O' : q < .55f ? '*' : ':';
                    r = mv->r * a * hi + .06f; g = mv->g * a * .8f + .02f; b = mv->b * a * .8f + .06f;
                } else if (ge.move == GE_THUNDERBOLT) {
                    ch = q < -.25f ? '@' : q < .15f ? 'O' : q < .55f ? '*' : '+';
                    r = mv->r * a * hi + .10f; g = mv->g * a * hi + .08f; b = mv->b * a * hi + .03f;
                } else if (ge.move == GE_DAZZLING_GLEAM) {
                    ch = q < -.25f ? '@' : q < .15f ? '*' : q < .55f ? '+' : '.';
                    int alt = ((int)(atan2f(dy, dx) / GE_TAU * 12.f + 12.f)) & 1;
                    r = (alt ? mv->r : mv->r2) * a * hi + .06f;
                    g = (alt ? mv->g : mv->g2) * a * hi + .05f;
                    b = (alt ? mv->b : mv->b2) * a * hi + .08f;
                } else if (ge.move == GE_WILL_O_WISP) {
                    ch = q < -.25f ? '*' : q < .15f ? 'O' : q < .55f ? '~' : '.';
                    r = mv->r * a * .8f + .03f; g = mv->g * a * hi + .05f; b = mv->b * a * hi + .08f;
                } else if (ge.move == GE_HYPNOSIS) {
                    ch = q < -.25f ? '@' : q < .15f ? 'O' : q < .55f ? 'o' : '~';
                    r = mv->r * a * hi + .08f; g = mv->g * a * hi + .05f; b = mv->b * a + .08f;
                } else if (ge.move == GE_DREAM_EATER) {
                    ch = q < -.25f ? 'x' : q < .15f ? 'O' : q < .55f ? 'o' : ':';
                    r = mv->r * a * hi + .06f; g = mv->g * a * .85f + .03f; b = mv->b * a * .9f + .08f;
                } else if (ge.move == GE_VENOSHOCK) {
                    ch = q < -.20f ? '@' : q < .15f ? 'O' : q < .50f ? 'o' : '.';
                    r = mv->r * a * hi + .07f; g = mv->g * a + (ge.venom_boost ? .20f * hi : .04f);
                    b = mv->b * a * hi + .09f;
                } else if (ge.move == GE_FOCUS_BLAST) {
                    ch = q < -.25f ? '@' : q < .10f ? '*' : q < .50f ? '+' : 'x';
                    r = (mv->r * a + .12f) * hi; g = (mv->g * a + .10f) * hi; b = mv->b * a * hi + .08f;
                } else if (ge.move == GE_ICE_PUNCH) {
                    ch = q < -.25f ? '@' : q < .10f ? '*' : q < .50f ? '+' : 'o';
                    r = mv->r * a * .85f + .10f * hi; g = mv->g * a * hi + .08f; b = mv->b * a * hi + .08f;
                } else if (ge.move == GE_HEX) {
                    ch = q < -.25f ? 'X' : q < .15f ? 'x' : q < .50f ? 'o' : '~';
                    r = mv->r * a * hi + .07f; g = mv->g * a * .85f + .04f; b = mv->b * a * hi + .10f;
                } else {
                    ch = q < -.25f ? '@' : q < .15f ? 'O' : q < .55f ? '*' : '.';
                    r = (.95f * a + .10f) * hi; g = (.55f * a + .08f) * hi; b = 1.0f * a + .07f;
                }
                ge_put(i, j, ch, r, g, b);
            }
        }
    if (u < .42f) {
        float fr = .16f * (1.f - u / .42f);
        for (int j = MAX(0, lg_j(ge.iy - fr)); j <= MIN(GH - 1, lg_j(ge.iy + fr)); j++)
            for (int i = MAX(0, lg_i(ge.ix - fr)); i <= MIN(GW - 1, lg_i(ge.ix + fr)); i++) {
                float d = hypotf(lg_x(i) - ge.ix, lg_y(j) - ge.iy);
                if (d < fr) {
                    float a = 1.f - d / fr;
                    int alt = ge.move == GE_DAZZLING_GLEAM ? ((i + j) & 1) : 0;
                    ge_put(i, j, a > .55f ? '@' : a > .25f ? '*' : '.',
                           mixf(mv->r, mv->r2, alt ? .8f : .2f) * (.35f + .65f * a) + .05f,
                           mixf(mv->g, mv->g2, alt ? .8f : .2f) * (.35f + .65f * a) + .05f,
                           mixf(mv->b, mv->b2, alt ? .8f : .2f) * (.35f + .65f * a) + .05f);
                }
            }
    }
    if (ge.move == GE_DARK_PULSE && u < .85f) {
        float r2 = ringr * .68f, thin = .018f;
        for (int j = MAX(0, lg_j(ge.iy - r2 - .08f)); j <= MIN(GH - 1, lg_j(ge.iy + r2 + .08f)); j++)
            for (int i = MAX(0, lg_i(ge.ix - r2 - .08f)); i <= MIN(GW - 1, lg_i(ge.ix + r2 + .08f)); i++) {
                float dx = lg_x(i) - ge.ix, dy = lg_y(j) - ge.iy, d = hypotf(dx, dy);
                float q = (d - r2) / thin;
                if (fabsf(q) < 1.f) {
                    float a = (1.f - fabsf(q)) * fade * .80f;
                    ge_put(i, j, q < 0.f ? 'o' : '~', mv->r2 * a + .05f, mv->g2 * a + .02f, mv->b2 * a + .07f);
                }
            }
    }
    if (ge.move == GE_DAZZLING_GLEAM && u < .75f) {
        for (int k = 0; k < 12; k++) {
            float a = k * GE_TAU / 12.f + t * .45f;
            float len = (.10f + .38f * (1.f - sq(1.f - u))) * (k & 1 ? 1.f : .72f);
            for (int q = 1; q <= 9; q++) {
                float f = q / 9.f;
                float px = ge.ix + cosf(a) * len * f, py = ge.iy + sinf(a) * len * f;
                int alt = k & 1;
                float v = fade * (.45f + .55f * (1.f - f));
                ge_put(lg_i(px), lg_j(py), q < 3 ? '*' : q < 7 ? '+' : '.',
                       (alt ? mv->r : mv->r2) * v + .04f, (alt ? mv->g : mv->g2) * v + .04f,
                       (alt ? mv->b : mv->b2) * v + .06f);
            }
        }
    }
    if (ge.move == GE_THUNDERBOLT && u < .60f) {
        for (int k = 0; k < 16; k++) {
            float a = k * 2.399f + .4f;
            float sp = .25f + .75f * rand1((uint32_t)k * 13 + 5);
            float len = (.08f + sp * .36f * (1.f - sq(1.f - u)));
            float px = ge.ix, py = ge.iy;
            for (int q = 1; q <= 4; q++) {
                float f = q / 4.f;
                float jit = (rand1((uint32_t)(k * 17 + q + (int)(t * 30.f))) - .5f) * .04f;
                float qx = px + cosf(a) * len * f + cosf(a + 1.57f) * jit;
                float qy = py + sinf(a) * len * f + sinf(a + 1.57f) * jit;
                float fa = fade * (1.f - f * .5f);
                ge_put(lg_i(qx), lg_j(qy), q < 2 ? '*' : q < 3 ? '+' : '.',
                       .98f * fa + .08f, .86f * fa + .06f, .28f * fa + .03f);
            }
        }
    }
    if (ge.move == GE_HYPNOSIS && u < .70f) {
        for (int k = 0; k < 3; k++) {
            float rr = ringr * (.42f + .23f * k) * (1.f - .25f * u);
            for (int s = 0; s < 48; s++) {
                float ang = s * GE_TAU / 48.f;
                float wav = rr + .012f * sinf(ang * 4.f - t * 6.f + k);
                float v = fade * (.85f - .20f * k);
                ge_put(lg_i(ge.ix + cosf(ang) * wav), lg_j(ge.iy + sinf(ang) * wav * .88f),
                       k == 0 ? 'o' : k == 1 ? '~' : '.', mv->r * v + .08f, mv->g * v + .05f, mv->b * v + .08f);
            }
        }
    }
    if (ge.move == GE_FOCUS_BLAST && u < .72f) {
        for (int k = 0; k < 12; k++) {
            float a = k * GE_TAU / 12.f + .15f;
            float len = (.10f + .46f * (1.f - sq(1.f - u))) * (k & 1 ? 1.f : .72f);
            for (int q = 2; q <= 10; q++) {
                float f = q / 10.f;
                float v = fade * (1.f - f * .60f);
                ge_put(lg_i(ge.ix + cosf(a) * len * f), lg_j(ge.iy + sinf(a) * len * f),
                       q < 4 ? '*' : q < 7 ? '+' : '.', 1.0f * v + .10f,
                       (k & 1 ? .86f : .72f) * v + .07f, (k & 1 ? .42f : .20f) * v + .04f);
            }
        }
    }
    if (ge.move == GE_ICE_PUNCH && u < .70f) {
        for (int k = 0; k < 6; k++) {
            float a = k * GE_TAU / 6.f + t * .6f;
            float len = .10f + .36f * (1.f - sq(1.f - u));
            for (int q = 1; q <= 8; q++) {
                float f = q / 8.f;
                float v = fade * (1.f - f * .45f);
                ge_put(lg_i(ge.ix + cosf(a) * len * f), lg_j(ge.iy + sinf(a) * len * f),
                       q < 3 ? '*' : q < 5 ? '+' : '.', .62f * v + .16f, .96f * v + .06f, 1.04f * v + .04f);
            }
        }
    }
    if (ge.move == GE_HEX && u < .85f) {
        for (int k = 0; k < 72; k++) {
            float f = k / 71.f;
            float ang = f * 8.5f + t * 3.2f - u * 5.0f;
            float rr = ringr * (.22f + .82f * f) * (1.f - .35f * u);
            float v = fade * (.55f + .45f * (1.f - f));
            ge_put(lg_i(ge.ix + cosf(ang) * rr), lg_j(ge.iy + sinf(ang) * rr * .90f),
                   k % 4 == 0 ? 'X' : k % 4 == 1 ? 'x' : k % 4 == 2 ? '~' : '.',
                   mv->r2 * v + .06f, mv->g2 * v + .04f, mv->b2 * v + .08f);
        }
    }
    int count = ge.move == GE_DAZZLING_GLEAM ? 26 : (ge.move == GE_VENOSHOCK && ge.venom_boost) ? 34 : 20;
    for (int k = 0; k < count; k++) {
        float a = k * 2.399f + .6f;
        float sp = .25f + .75f * rand1((uint32_t)k * 13 + 5);
        float rr = .06f + sp * mv->impact * .90f * (1.f - sq(1.f - u));
        float px = ge.ix + cosf(a) * rr;
        float py = ge.iy + sinf(a) * rr * .9f + .04f * u * u;
        if (ge.move == GE_WILL_O_WISP)
            py -= .12f * u;
        float fa = fade * (.35f + .65f * rand1((uint32_t)k + 9));
        int alt = ge.move == GE_DAZZLING_GLEAM ? (k & 1) : 0;
        char ch = ge.move == GE_SLUDGE_BOMB ? (k % 3 == 0 ? 'o' : '~') :
                  k % 3 == 0 ? '*' : k % 3 == 1 ? '+' : '.';
        ge_put(lg_i(px), lg_j(py), ch,
               (alt ? mv->r2 : mv->r) * fa + .07f, (alt ? mv->g2 : mv->g) * fa + .05f,
               (alt ? mv->b2 : mv->b) * fa + .06f);
    }
}

/* Status marks on the pointer: Hypnosis sleep rings and Z, Sludge poison bubbles,
 * and the Z pulled back towards Gengar while Dream Eater drains. */
static void ge_draw_status(float t) {
    if (ge.sleep > 0.f) {
        float pulse = .5f + .5f * sinf(t * 2.6f);
        float fade = sat(ge.sleep / .8f);
        for (int k = 0; k < 2; k++) {
            float rad = .12f + .035f * k + .018f * pulse;
            for (int q = 0; q < 22; q++) {
                float ang = q * GE_TAU / 22.f + t * .28f;
                ge_put(lg_i(lg_px + cosf(ang) * rad), lg_j(lg_py + sinf(ang) * rad * .88f),
                       k == 0 ? '~' : '.', (.72f + .18f * pulse) * fade,
                       (.34f + .12f * pulse) * fade, (.98f + .02f * pulse) * fade);
            }
        }
        for (int k = 0; k < 3; k++) {
            float life = fmodf(t * .42f + k * .33f, 1.f);
            float zx = lg_px + .045f + .065f * k + .02f * sinf(t * 1.5f + k * 2.f);
            float zy = lg_py - .12f - .12f * life - .025f * k;
            ge_put(lg_i(zx), lg_j(zy), k == 1 ? 'z' : 'Z',
                   (.92f - .55f * life) * fade, (.72f - .40f * life) * fade, (1.02f - .35f * life) * fade);
        }
    }
    if (ge.poison) {
        for (int k = 0; k < 7; k++) {
            float life = fmodf(t * .55f + k * .143f, 1.f);
            float ang = k * 2.399f + t * .6f;
            float rad = .13f + .055f * sinf(t * 2.2f + k) + .03f * life;
            float bub = 1.f - life;
            ge_put(lg_i(lg_px + cosf(ang) * rad), lg_j(lg_py + sinf(ang) * rad * .8f - .05f * life),
                   life < .5f ? 'o' : '.', .30f * bub + .05f, .88f * bub + .08f, .32f * bub + .04f);
        }
    }
    if (ge.drain > 0.f) {
        float dmax = ge.drain_max > 0.f ? ge.drain_max : 1.0f;
        float du = sat(1.f - ge.drain / dmax);
        float fade = sat(ge.drain / .45f);
        for (int k = 0; k < 24; k++) {
            float a = k * 2.399f + t * 3.2f;
            float life = fmodf(k * .17f + du * 1.6f, 1.f);
            float sx = lg_px + cosf(a) * .14f * (1.f - .4f * life);
            float sy = lg_py + sinf(a) * .12f * (1.f - .4f * life);
            float ex = ge.x + cosf(a + 1.3f) * .12f * ge_depth();
            float ey = ge.y + sinf(a + 1.3f) * .12f * ge_depth();
            float cx = sx + (ex - sx) * life, cy = sy + (ey - sy) * life - .06f * sinf(life * 3.14159f);
            char ch = k % 4 == 0 ? 'Z' : k % 4 == 1 ? 'z' : k % 2 ? 'x' : '.';
            float v = fade * (.4f + .6f * (1.f - life));
            ge_put(lg_i(cx), lg_j(cy), ch, .70f * v + .08f, .34f * v + .04f, 1.0f * v + .06f);
        }
    }
}

static void ge_draw_reticle(float t) {
    if (ge.state != 1 && ge.state != 2)
        return;
    const GeMove *mv = &ge_move[ge.move];
    float rad = .085f + .012f * sinf(t * 5.f);
    for (int k = 0; k < 8; k++) {
        float a = k * GE_TAU / 8.f + t * .4f;
        int alt = k & 1;
        ge_put(lg_i(lg_px + cosf(a) * rad), lg_j(lg_py + sinf(a) * rad), alt ? '.' : '+',
               (alt ? mv->r2 : mv->r) * .78f + .05f, (alt ? mv->g2 : mv->g) * .78f + .04f,
               (alt ? mv->b2 : mv->b) * .78f + .07f);
    }
}

static float ge_last_dt;

static void gengar_scene(bool first) {
    float dt = lg_clock(first);
    pace = 33000;
    if (first || GW != ge_bgw || GH != ge_bgh || !ge_base || !ge_sky || !ge_dyn) {
        ge_bake_bg();
        ge.seed = 0x9e3779b9u;
        float side = PW / (float)PH;
        ge.x = fminf(fmaxf(lg_px + .40f, -side + .36f), side - .36f);
        ge.y = fminf(fmaxf(lg_py - .10f, -.64f), .64f);
        ge.px = ge.x, ge.py = ge.y;
        ge.state = 0, ge.phase = 0.f, ge.cooldown = 1.4f, ge.iage = -1.f, ge.trn = 0;
        ge.move = 0, ge.attacks = 0;
        ge.ox = ge.x, ge.oy = ge.y;
        ge.bx = ge.x, ge.by = ge.y, ge.bvx = ge.bvy = 0.f, ge.blife = 0.f;
        ge.ix = ge.iy = 0.f;
        ge.turn = fminf(fmaxf((lg_px - ge.x) / .60f, -1.f), 1.f);
        ge.tilt = fminf(fmaxf((lg_py - ge.y) / .60f, -1.f), 1.f);
        ge.sleep = ge.drain = ge.recoil = 0.f;
        ge.drain_max = 1.f;
        ge.poison = ge.venom_boost = 0;
        ge.z = 0.f, ge.zt = .16f, ge.ztimer = 2.0f;
    }
    if (dt > .06f)
        dt = .06f;
    ge_last_dt = dt;
    ge_update(dt);
    float t = lg_time;
    const GeMove *mv = &ge_move[ge.move];
    float charge = ge.state == 1 ? sat(ge.phase / mv->charge) : 0.f;
    int orb_on = ge.state == 1 || ge.state == 2;
    float orbx = ge.state == 1 ? ge.ox : ge.bx;
    float orby = ge.state == 1 ? ge.oy : ge.by;
    float ps = ge_depth();
    float orbr = (ge.state == 1 ? .025f + .065f * charge : .090f) * ps;
    float orbpower = ge.state == 1 ? .25f + .75f * charge : 1.f;
    if (ge.move == GE_WILL_O_WISP && ge.state == 2)
        orbr = .066f * ps;
    size_t ncell = (size_t)GW * GH;
    /* Restore the precomputed sky, then only touch cells inside active effect boxes. */
    for (int j = 0; j < GH; j++) {
        uint32_t *crow = cells + (size_t)j * GW;
        const uint32_t *brow = ge_base + (size_t)j * GW;
        for (int i = 0; i < GW; i++) {
            if (crow[i] != brow[i]) {
                crow[i] = brow[i];
                if (i < dmg[0]) dmg[0] = i;
                if (j < dmg[1]) dmg[1] = j;
                if (i > dmg[2]) dmg[2] = i;
                if (j > dmg[3]) dmg[3] = j;
            }
        }
    }
    memset(ge_dyn, 0, ncell * sizeof *ge_dyn);
    int ai0 = GW, ai1 = -1, aj0 = GH, aj1 = -1;
#define GE_ADD_DYN(ii, jj, vr, vg, vb, vd) do { \
    size_t _k = (size_t)(jj) * GW + (ii); \
    ge_dyn[_k].r += (vr); ge_dyn[_k].g += (vg); \
    ge_dyn[_k].b += (vb); ge_dyn[_k].d += (vd); \
} while (0)
    {
        /* soft Gengar glow */
        float rad = .70f * ps, rad2 = rad * rad;
        int i0 = MAX(0, lg_i(ge.x - rad)), i1 = MIN(GW - 1, lg_i(ge.x + rad));
        int j0 = MAX(0, lg_j(ge.y - rad)), j1 = MIN(GH - 1, lg_j(ge.y + rad));
        for (int j = j0; j <= j1; j++) {
            float dy = lg_y(j) - ge.y;
            for (int i = i0; i <= i1; i++) {
                float dx = lg_x(i) - ge.x, d2 = dx * dx + dy * dy;
                if (d2 >= rad2) continue;
                float a = .18f / (1.f + d2 * 18.f);
                GE_ADD_DYN(i, j, a * 1.1f, a * .25f, a * 1.9f, a * .9f);
            }
        }
        ai0 = MIN(ai0, i0), ai1 = MAX(ai1, i1), aj0 = MIN(aj0, j0), aj1 = MAX(aj1, j1);
    }
    if (orb_on && (ge.state == 2 || charge > .10f)) {
        float rad = orbr * 1.65f, rad2 = rad * rad;
        int i0 = MAX(0, lg_i(orbx - rad)), i1 = MIN(GW - 1, lg_i(orbx + rad));
        int j0 = MAX(0, lg_j(orby - rad)), j1 = MIN(GH - 1, lg_j(orby + rad));
        for (int j = j0; j <= j1; j++) {
            float dy = lg_y(j) - orby;
            for (int i = i0; i <= i1; i++) {
                float dx = lg_x(i) - orbx, d2 = dx * dx + dy * dy;
                if (d2 >= rad2) continue;
                float a = (ge.state == 1 ? .08f + .14f * charge : .16f) / (1.f + d2 * 62.f);
                GE_ADD_DYN(i, j, a * (.10f + .95f * mv->r), a * (.05f + .80f * mv->g),
                           a * (.12f + .90f * mv->b), a * 1.1f);
            }
        }
        ai0 = MIN(ai0, i0), ai1 = MAX(ai1, i1), aj0 = MIN(aj0, j0), aj1 = MAX(aj1, j1);
    }
    if (ge.iage >= 0.f) {
        float u = sat(ge.iage / .76f), fade = 1.f - u;
        float imp = mv->impact * ((ge.move == GE_VENOSHOCK && ge.venom_boost) ? 1.35f : 1.f);
        float ringr = .04f + imp * (1.f - sq(1.f - u));
        float corew = fmaxf(.03f, .15f * (1.f - .7f * u));
        float rad = MAX(fminf(.80f, ringr + .14f), corew * 2.4f);
        int i0 = MAX(0, lg_i(ge.ix - rad)), i1 = MIN(GW - 1, lg_i(ge.ix + rad));
        int j0 = MAX(0, lg_j(ge.iy - rad)), j1 = MIN(GH - 1, lg_j(ge.iy + rad));
        for (int j = j0; j <= j1; j++) {
            float dy = lg_y(j) - ge.iy;
            for (int i = i0; i <= i1; i++) {
                float dx = lg_x(i) - ge.ix, d2 = dx * dx + dy * dy;
                if (d2 >= rad * rad) continue;
                float d = sqrtf(d2);
                float ring = expf(-sq((d - ringr) / .040f)) * fade;
                float core = expf(-sq(d / corew)) * fade * fade;
                float a = ring * 1.25f + core * 1.20f;
                GE_ADD_DYN(i, j, a * (.35f + 1.05f * mv->r), a * (.20f + .70f * mv->g),
                           a * (.35f + 1.00f * mv->b), a * 1.3f);
            }
        }
        ai0 = MIN(ai0, i0), ai1 = MAX(ai1, i1), aj0 = MIN(aj0, j0), aj1 = MAX(aj1, j1);
    }
    {
        float rad = .50f, rad2 = .25f;
        int i0 = MAX(0, lg_i(lg_px - rad)), i1 = MIN(GW - 1, lg_i(lg_px + rad));
        int j0 = MAX(0, lg_j(lg_py - rad)), j1 = MIN(GH - 1, lg_j(lg_py + rad));
        for (int j = j0; j <= j1; j++) {
            float dy = lg_y(j) - lg_py;
            for (int i = i0; i <= i1; i++) {
                float dx = lg_x(i) - lg_px, d2 = dx * dx + dy * dy;
                if (d2 >= rad2) continue;
                float a = .055f / (1.f + d2 * 150.f);
                GE_ADD_DYN(i, j, a * .8f, a * .35f, a * 1.3f, a * .7f);
            }
        }
        ai0 = MIN(ai0, i0), ai1 = MAX(ai1, i1), aj0 = MIN(aj0, j0), aj1 = MAX(aj1, j1);
    }
#undef GE_ADD_DYN
    if (ai1 >= ai0 && aj1 >= aj0) {
        for (int j = aj0; j <= aj1; j++)
            for (int i = ai0; i <= ai1; i++) {
                size_t k = (size_t)j * GW + i;
                const GeDyn *dy = ge_dyn + k;
                if (dy->d <= 0.f)
                    continue;
                const GeSky *sky = ge_sky + k;
                cell(i, j, shade(sat(sky->d + dy->d), grain[k]), sat(sky->r + dy->r),
                     sat(sky->g + dy->g), sat(sky->b + dy->b));
            }
    }
    ge_draw_stars(t);
    ge_draw_embers(t);
    ge_draw_reticle(t);
    if (ge.state == 2)
        ge_draw_trail(t);
    if (ge.state == 1)
        ge_draw_charge(t, charge);
    ge_draw_sprite(t, ge.state == 1, charge, orbx, orby);
    if (ge.state == 2 && ge.move == GE_THUNDERBOLT) {
        ge_draw_bolt(t);
    } else if (ge.state == 2 && ge.move == GE_ICE_PUNCH) {
        ge_draw_icepunch(t);
    } else if (ge.state == 2 && ge.move == GE_HEX) {
        ge_draw_hex(t);
    } else if (orb_on && (ge.state == 2 || charge > .10f)) {
        if (ge.state == 2 && ge.move == GE_WILL_O_WISP)
            ge_draw_wisps(t);
        else
            ge_draw_orb(orbx, orby, orbr, t, orbpower);
    }
    if (ge.move == GE_VENOSHOCK)
        ge_draw_venom(t);
    ge_draw_impact(t);
    ge_draw_status(t);
}
