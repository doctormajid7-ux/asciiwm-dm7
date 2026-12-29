/* Psyduck: a ditzy yellow duck on a sunny beach with an animated sea and a red/white
 * parasol. It waddles after the pointer, looks at it, and sometimes falls on its back.
 * Everything is drawn in ASCII cells: no image is loaded at runtime. */

#define PS_TAU 6.283185307f
#define PS_PI 3.14159265f
#define PS_HORIZON (-.22f)
#define PS_GROUND .56f
#define PS_FEET 8

typedef struct {
    float x, px, moving, walk_phase;
    float lookx, looky;
    float fall_clock, fall, prev_fall;
    float wobble, flail, kick, bounce, dust, dust_x, dust_y;
    float fpx[PS_FEET], fpy[PS_FEET], fp_age[PS_FEET];
    int fpn;
    float fp_timer, fp_side;
    unsigned seed;
} PsState;

static PsState ps;
static float *ps_bg;
static int ps_bgw, ps_bgh;

static void ps_put(int i, int j, char ch, float r, float g, float b) {
    if ((unsigned)i < (unsigned)GW && (unsigned)j < (unsigned)GH)
        cell(i, j, ch, r, g, b);
}

/* Tapered 2D capsule: distance to segment a-b minus the interpolated radius. */
static float ps_cap(float x, float y, float ax, float ay, float bx, float by, float ra, float rb) {
    float dx = bx - ax, dy = by - ay;
    float h = sat(((x - ax) * dx + (y - ay) * dy) / fmaxf(dx * dx + dy * dy, 1e-7f));
    return hypotf(x - (ax + dx * h), y - (ay + dy * h)) - (ra + (rb - ra) * h);
}

static float ps_spike(float x, float y, float ax, float ay, float bx, float by,
                      float cx, float cy, float ra, float rb, float rc) {
    return fminf(ps_cap(x, y, ax, ay, bx, by, ra, rb), ps_cap(x, y, bx, by, cx, cy, rb, rc));
}

/* Static fields: soft cloud shapes and sand mottling, baked per grid size. */
static void ps_bake_bg(void) {
    size_t n = (size_t)GW * GH;
    free(ps_bg);
    if (!(ps_bg = malloc(n * 2 * sizeof *ps_bg)))
        exit(1);
    ps_bgw = GW, ps_bgh = GH;
    for (int j = 0; j < GH; j++) {
        float y = lg_y(j);
        for (int i = 0; i < GW; i++) {
            float x = lg_x(i);
            int k = j * GW + i;
            ps_bg[k] = fbm(x * .82f + 2.3f, y * 2.15f + 1.2f);
            ps_bg[n + k] = fbm(x * 2.55f + 7.1f, y * 3.20f + 4.4f);
        }
    }
}

static void ps_update(float dt) {
    float t = lg_time, side = PW / (float)PH;
    float tx = fminf(fmaxf(lg_px * .92f + .02f, -side + .62f), .22f);

    ps.fall_clock += dt;
    float ph = fmodf(ps.fall_clock, 13.f);
    if (ph < 0.f)
        ph += 13.f;
    float fall = 0.f, wob = 0.f, flail = 0.f, bounce = 0.f, kick = 0.f;
    if (ph >= 8.f && ph < 9.2f) {
        /* Wobble on its feet, arms starting to lift. */
        float u = (ph - 8.f) / 1.2f;
        wob = u * .13f * sinf(u * 24.f);
        flail = step3(.3f, 1.f, u) * .6f;
    } else if (ph >= 9.2f && ph < 10.f) {
        /* Tip backwards. */
        float u = (ph - 9.2f) / .8f;
        fall = u * u * u;
        flail = .6f + .4f * sinf(u * PS_PI * .5f);
        kick = .25f * u;
    } else if (ph >= 10.f && ph < 11.4f) {
        /* Flat on its back, feet kicking and arms flailing. */
        float d = ph - 10.f;
        fall = 1.f;
        bounce = .085f * expf(-5.5f * d) * fabsf(sinf(13.f * d));
        flail = .85f;
        kick = .48f * sinf(d * 11.f);
    } else if (ph >= 11.4f && ph < 12.6f) {
        /* Get back up. */
        float u = (ph - 11.4f) / 1.2f;
        fall = 1.f - step3(0.f, 1.f, u);
        flail = .55f * (1.f - u);
        kick = .20f * (1.f - u) * sinf(u * 10.f);
    }
    ps.fall = fall, ps.wobble = wob, ps.flail = flail, ps.bounce = bounce, ps.kick = kick;

    float upright = 1.f - sat(fall * 1.7f);
    float prev = ps.x;
    float k = 1.f - expf(-dt * (1.7f + 2.1f * ps.moving));
    ps.x += (tx - ps.x) * k * upright;
    float vx = dt > 1e-5f ? (ps.x - prev) / dt : 0.f;
    ps.moving = fmaxf(ps.moving * expf(-dt * 5.f), sat(fabsf(vx) / .62f) * upright);
    ps.px = prev;
    ps.walk_phase += dt * (2.2f + 9.2f * ps.moving);

    float lx = fminf(fmaxf((lg_px - ps.x) * 1.35f, -1.f), 1.f);
    float ly = fminf(fmaxf((lg_py - (PS_GROUND - .46f)) * 1.10f, -.75f), .75f);
    if (fall > .5f) {
        /* Dazed gaze while flat on the sand. */
        lx = .55f * sinf(t * 6.5f);
        ly = .35f * cosf(t * 5.2f);
    }
    float kl = dt > 1e-5f ? 1.f - expf(-dt * 8.f) : 1.f;
    ps.lookx += (lx - ps.lookx) * kl;
    ps.looky += (ly - ps.looky) * kl;

    if (fall > .92f && ps.prev_fall <= .92f) {
        ps.dust = .65f;
        ps.dust_x = ps.x + .22f;
        ps.dust_y = PS_GROUND - .015f;
    }
    ps.prev_fall = fall;
    if (ps.dust > 0.f)
        ps.dust = fmaxf(0.f, ps.dust - dt);

    for (int q = 0; q < ps.fpn; q++)
        ps.fp_age[q] += dt;
    while (ps.fpn > 0 && ps.fp_age[ps.fpn - 1] > 4.5f)
        ps.fpn--;
    ps.fp_timer -= dt;
    if (ps.moving > .22f && fall < .06f && ps.fp_timer <= 0.f) {
        ps.fp_timer = .24f;
        if (ps.fpn == PS_FEET) {
            memmove(ps.fp_age, ps.fp_age + 1, (PS_FEET - 1) * sizeof *ps.fp_age);
            memmove(ps.fpx, ps.fpx + 1, (PS_FEET - 1) * sizeof *ps.fpx);
            memmove(ps.fpy, ps.fpy + 1, (PS_FEET - 1) * sizeof *ps.fpy);
            ps.fpn--;
        }
        ps.fpx[ps.fpn] = ps.x + ps.fp_side * .075f;
        ps.fpy[ps.fpn] = PS_GROUND + .020f;
        ps.fp_age[ps.fpn] = 0.f;
        ps.fpn++;
        ps.fp_side = -ps.fp_side;
    }
}

static void ps_draw_footprints(void) {
    for (int q = 0; q < ps.fpn; q++) {
        float a = 1.f - ps.fp_age[q] / 4.5f;
        if (a < .12f)
            continue;
        float cx = ps.fpx[q], cy = ps.fpy[q];
        int i0 = MAX(0, lg_i(cx - .065f)), i1 = MIN(GW - 1, lg_i(cx + .065f));
        int j0 = MAX(0, lg_j(cy - .030f)), j1 = MIN(GH - 1, lg_j(cy + .030f));
        for (int j = j0; j <= j1; j++)
            for (int i = i0; i <= i1; i++) {
                float dx = (lg_x(i) - cx) / .055f, dy = (lg_y(j) - cy) / .024f;
                if (dx * dx + dy * dy < 1.f) {
                    float l = .20f + .22f * a;
                    ps_put(i, j, dy > .10f ? '=' : '.', .56f * l + .10f, .43f * l + .06f, .24f * l + .03f);
                }
            }
    }
}

static void ps_draw_parasol(float t) {
    float side = PW / (float)PH;
    float sway = .024f * sinf(t * .9f) + .007f * sinf(t * 2.15f);
    float bx = fminf(1.17f, side - .40f), by = .595f;
    float ccx = bx - .13f + sway * 1.9f, ccy = -.100f;
    float rxc = .430f, ryc = .208f;
    float topx = ccx + sway * .4f, topy = ccy - ryc - .045f;
    float ang = .045f * sinf(t * .9f + .6f);
    float ca = cosf(ang), sa = sinf(ang);

    int i0 = MAX(0, lg_i(ccx - rxc - .06f)), i1 = MIN(GW - 1, lg_i(ccx + rxc + .06f));
    int j0 = MAX(0, lg_j(ccy - ryc - .10f)), j1 = MIN(GH - 1, lg_j(by + .04f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i), y = lg_y(j);
            float rough = grain[j * GW + i];
            /* Wooden pole, slightly tilted with the breeze. */
            float pd = ps_cap(x, y, bx, by, topx, topy + .06f, .015f, .010f);
            if (pd < 0.f) {
                float lit = sat(.55f + (bx - x) * 28.f);
                char ch = '|';
                if (pd > -.008f) {
                    ps_put(i, j, '#', .20f + .08f * lit, .105f + .04f * lit, .04f);
                } else {
                    ps_put(i, j, ch, .48f + .30f * lit, .29f + .20f * lit, .13f + .10f * lit);
                }
                continue;
            }
            /* Canopy: scalloped dome, eight alternating red and white gores. */
            float dx = x - ccx, dy = y - ccy;
            float cu = dx * ca + dy * sa, cv = -dx * sa + dy * ca;
            float ex = cu / rxc, ey = cv / ryc;
            float er = hypotf(ex, ey);
            float under = .030f + .050f * fmaxf(0.f, 1.f - ex * ex) +
                          .015f * (0.5f + 0.5f * cosf(ex * PS_PI * 5.f));
            if (er < 1.f && cv < under) {
                float apex = cv + ryc * 1.12f;
                float a = atan2f(cu, fmaxf(apex, .02f));
                float g = (a + PS_PI * .5f) / (PS_PI / 8.f);
                int gi = (int)floorf(g);
                float gf = g - floorf(g);
                bool red = (gi & 1) != 0;
                float lit = sat(.62f - ey * .38f + .20f * (-ex * .5f - ey * .35f + .15f));
                float rim = sat(er - .82f) * 1.4f;
                float underdark = sat((cv - (under - .060f)) / .060f);
                float r, gg, b, dens;
                if (red) {
                    r = mixf(.48f, .94f, lit) + .06f * rim;
                    gg = mixf(.045f, .23f, lit) + .03f * rim;
                    b = mixf(.055f, .21f, lit) + .03f * rim;
                } else {
                    r = mixf(.60f, 1.0f, lit);
                    gg = mixf(.57f, .96f, lit);
                    b = mixf(.51f, .89f, lit);
                }
                dens = .52f + .38f * lit;
                char ch = shade(sat(dens), rough);
                if (gf < .085f || gf > .915f) {
                    r *= .68f, gg *= .66f, b *= .68f;
                    ch = fabsf(cu) < rxc * .18f ? '|' : cu < 0.f ? '/' : '\\';
                }
                if (er > .945f || cv > under - .014f) {
                    r = .22f + .10f * lit, gg = .08f + .05f * lit, b = .075f + .04f * lit;
                    ch = '#';
                }
                if (underdark > .55f) {
                    r *= .78f, gg *= .76f, b *= .78f;
                }
                ps_put(i, j, ch, r, gg, b);
            }
        }
    /* Finial ball at the very top. */
    int ti = lg_i(topx - sway * .2f), tj = lg_j(topy + .015f);
    ps_put(ti, tj, 'O', .78f, .56f, .26f);
    ps_put(ti, tj - 1, 'o', .86f, .66f, .34f);
}

static void ps_draw_duck(float t) {
    float ang = 1.24f * ps.fall + ps.wobble;
    float lift = .052f * sinf(1.24f * ps.fall);
    float ay = PS_GROUND - lift - ps.bounce;
    float cg = cosf(ang), sg = sinf(ang);
    float hcx = ps.lookx * .024f, hcy = -.455f + ps.looky * .012f;
    float ha = ps.lookx * .30f + ps.wobble * .8f +
               .035f * sinf(ps.walk_phase) * ps.moving;
    float hc = cosf(ha), hs = sinf(ha);
    float f = ps.flail;
    float bopen = sat((ps.fall - .28f) * 1.5f) * (.52f + .24f * sat(sinf(t * 7.2f)));
    float blink = fmodf(t + .8f, 3.9f) < .11f && ps.fall < .3f;
    float gx = ps.lookx * .024f, gy = ps.looky * .019f;
    if (ps.fall > .5f) {
        gx = .024f * sinf(t * 6.5f);
        gy = .018f * cosf(t * 5.2f);
    }
    float waddle = sinf(ps.walk_phase) * ps.moving;

    int i0 = MAX(0, lg_i(ps.x - .52f)), i1 = MIN(GW - 1, lg_i(ps.x + .95f));
    int j0 = MAX(0, lg_j(ay - .92f)), j1 = MIN(GH - 1, lg_j(ay + .11f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i), y = lg_y(j);
            float px = x - ps.x, py = y - ay;
            /* Inverse of the fall rotation around the feet: local u, v (v < 0 is up). */
            float u = px * cg + py * sg;
            float v = -px * sg + py * cg;
            if (ps.fall > .08f && (u > .92f || v > .16f || hypotf(u + .18f, v + .26f) > 1.02f))
                continue;
            float au = fabsf(u);
            float side = u < 0.f ? -1.f : 1.f;
            float rough = grain[j * GW + i];

            /* Head-local coordinates, tilted toward the pointer and tilted as it falls. */
            float hdx = u - hcx, hdy = v - hcy;
            float hu = hdx * hc + hdy * hs;
            float hv = -hdx * hs + hdy * hc;
            float auh = fabsf(hu);

            /* Body: pear-shaped belly + chest, short enough to show the feet. */
            float dbelly = ell(u, v + .225f, 0.f, .198f, .185f, 1.f);
            float dchest = ell(u, v + .330f, 0.f, .155f, .140f, 1.f);
            float dbody = smin(dbelly, dchest, .055f);
            /* Broad head with round cheeks. */
            float dcran = ell(hu, hv, 0.f, .175f, .152f, 1.f);
            float dcheek = ell(auh - .098f, hv - .040f, 0.f, .090f, .072f, 1.f);
            float dhead = smin(dcran, dcheek, .050f);
            float dheadbody = smin(dbody, dhead, .045f);

            /* Arms: hands on the temples when calm, flailing wide otherwise. */
            float wave = sinf(t * 14.f + (side < 0.f ? 0.f : PS_PI));
            float shx = .148f, shy = -.345f;
            float elx = mixf(.228f, .266f, f);
            float ely = mixf(-.405f, -.405f + .050f * wave, f) +
                        .010f * sinf(ps.walk_phase + (side < 0.f ? 0.f : 1.5f)) * ps.moving;
            float wrx = mixf(.176f, .345f, f);
            float wry = mixf(-.530f, -.525f + .086f * wave, f) +
                        .010f * sinf(ps.walk_phase + (side < 0.f ? 0.f : 1.5f)) * ps.moving;
            float d_ua = ps_cap(au, v, shx, shy, elx, ely, .054f, .046f);
            float d_fa = ps_cap(au, v, elx, ely, wrx, wry, .046f, .036f);
            float d_hand = ell(au - wrx, v - wry, 0.f, .040f, .035f, 1.f);
            float darm = smin(smin(d_ua, d_fa, .020f), d_hand, .018f);

            /* Stubby orange webbed feet at the ground line. */
            float kick = ps.kick * (side < 0.f ? 1.f : -1.f) * .95f;
            float fa = .18f + kick + waddle * .20f * side;
            float fdx = au - .108f, fdy = v + .024f;
            float fu = fdx * cosf(fa) + fdy * sinf(fa);
            float fv = -fdx * sinf(fa) + fdy * cosf(fa);
            float dfoot = ell(fu, fv, 0.f, .080f, .036f, 1.f);
            float toe_notch = (fabsf(fv - .014f) < .0055f || fabsf(fv + .014f) < .0055f) && fu > .012f;

            /* Bill: big cream duck bill, opening when it is knocked down. */
            float dtop = ell(hu, hv - .050f, 0.f, .108f, .050f, 1.f);
            float dlow = ell(hu, hv - (.098f + bopen * .036f), 0.f, .140f, .068f, 1.f);
            float dbill = smin(dtop, dlow, .014f);
            float seam_y = .078f + .018f * sq(hu / .140f) + bopen * .036f;
            float mouth_w = .007f + .016f * bopen;
            float nostril = hypotf(auh - .027f, hv - .019f);

            /* Bulging white eyes with tiny pupils that converge on the pointer. */
            float sideh = hu < 0.f ? -1.f : 1.f;
            float de = hypotf(auh - .076f, hv + .016f) - .051f;
            float pgx = auh - .076f - sideh * gx;
            float pgy = hv + .016f - gy;
            float dpu = hypotf(pgx, pgy) - .0125f;
            float dgl = hypotf(pgx + sideh * .0048f, pgy + .0056f) - .0044f;

            /* Three black hair tufts on top of the head. */
            float dhair = fminf(
                ps_spike(hu, hv, -.058f, -.128f, -.105f, -.202f, -.162f, -.282f, .030f, .021f, .010f),
                fminf(ps_spike(hu, hv, 0.f, -.138f, -.002f, -.238f, -.012f, -.342f, .034f, .023f, .010f),
                      ps_spike(hu, hv, .058f, -.128f, .105f, -.202f, .162f, -.282f, .030f, .021f, .010f)));

            bool in_hair = dhair < 0.f;
            bool in_eye = de < 0.f;
            bool in_bill = dbill < 0.f;
            bool in_arm = darm < 0.f;
            bool in_foot = dfoot < 0.f;
            bool in_head = dheadbody < 0.f;
            if (!(in_hair || in_eye || in_bill || in_arm || in_foot || in_head))
                continue;

            if (in_hair) {
                float hl = sat(.28f + .42f * (-hu * 2.f - (hv + .22f) * 1.6f));
                float cr = .025f + .10f * hl, cg2 = .022f + .075f * hl, cb = .042f + .13f * hl;
                ps_put(i, j, hl > .58f ? '8' : '@', cr, cg2, cb);
                continue;
            }
            if (in_eye) {
                if (de > -.0095f) {
                    ps_put(i, j, '#', .10f, .07f, .04f);
                } else if (blink) {
                    ps_put(i, j, '=', .48f, .30f, .04f);
                } else if (dgl < 0.f) {
                    ps_put(i, j, '*', .99f, .98f, .96f);
                } else if (dpu < 0.f) {
                    ps_put(i, j, ' ', .015f, .012f, .02f);
                } else {
                    float esh = sat(.88f - (hv + .016f) * 1.3f);
                    ps_put(i, j, '@', .91f + .09f * esh, .89f + .09f * esh, .84f + .12f * esh);
                }
                continue;
            }
            if (in_bill) {
                if (dbill > -.0125f) {
                    ps_put(i, j, '#', .27f + .08f * sat(-hv * 2.f), .17f + .05f * sat(-hv * 2.f), .06f);
                    continue;
                }
                if (nostril < .009f) {
                    ps_put(i, j, '.', .25f, .15f, .07f);
                    continue;
                }
                if (fabsf(hv - seam_y) < mouth_w && auh < .122f) {
                    ps_put(i, j, '=', .20f + .07f * bopen, .065f + .025f * bopen, .055f);
                    continue;
                }
                float nx = hu / .140f, ny = (hv - .090f) / .080f;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.40f * nx - .55f * ny + .68f * nz);
                float shd = sat(.30f + .72f * dif + .15f * sat(-ny));
                float cr = mixf(.80f, 1.0f, shd), cg2 = mixf(.69f, .97f, shd), cb = mixf(.46f, .84f, shd);
                ps_put(i, j, shade(.52f + .40f * shd, rough), cr, cg2, cb);
                continue;
            }
            if (in_arm) {
                if (darm > -.011f) {
                    ps_put(i, j, '#', .21f, .115f, .025f);
                    continue;
                }
                float nx = (au - .22f) / .26f, ny = (v + .44f) / .17f;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.42f * nx - .60f * ny + .68f * nz);
                float rim = sat(1.f - nz) * sat(.52f - .35f * nx - .55f * ny);
                float shd = sat(.20f + .78f * dif + .16f * rim);
                float cr = mixf(.49f, .95f, shd) + .04f * rim;
                float cg2 = mixf(.27f, .78f, shd) + .03f * rim;
                float cb = mixf(.02f, .13f, shd) + .015f * rim;
                ps_put(i, j, shade(.44f + .43f * shd, rough), cr, cg2, cb);
                continue;
            }
            if (in_foot) {
                if (dfoot > -.010f || toe_notch) {
                    ps_put(i, j, '#', .29f, .135f, .025f);
                    continue;
                }
                float nx = fu / .078f, ny = fv / .036f;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.42f * nx - .60f * ny + .65f * nz);
                float shd = sat(.22f + .78f * dif);
                float cr = mixf(.52f, .98f, shd), cg2 = mixf(.25f, .66f, shd), cb = mixf(.02f, .12f, shd);
                ps_put(i, j, shade(.46f + .42f * shd, rough), cr, cg2, cb);
                continue;
            }
            /* Head and body: warm yellow with its dark outline. */
            if (dheadbody > -.013f) {
                ps_put(i, j, '#', .22f + .06f * sat(-v), .115f + .04f * sat(-v), .025f);
                continue;
            }
            float nx, ny;
            if (dhead < dbody) {
                nx = hu / .190f, ny = hv / .165f;
            } else {
                nx = u / .198f, ny = (v + .225f) / .190f;
            }
            float r2 = fminf(nx * nx + ny * ny, 1.f);
            float nz = sqrtf(fmaxf(0.f, 1.f - r2));
            float dif = sat(-.42f * nx - .62f * ny + .68f * nz);
            float rim = sat(1.f - nz) * sat(.52f - .35f * nx - .55f * ny);
            float shd = sat(.22f + .80f * dif + .17f * rim);
            float belly = sat(1.f - sq((u - .02f) / .12f) - sq((v + .30f) / .13f));
            float cr = mixf(.57f, 1.0f, shd) + .05f * rim + .035f * belly;
            float cg2 = mixf(.35f, .84f, shd) + .04f * rim + .035f * belly;
            float cb = mixf(.025f, .16f, shd) + .02f * rim + .025f * belly;
            ps_put(i, j, shade(.46f + .44f * shd, rough), cr, cg2, cb);
        }

    /* Dizzy stars circling the head while lying on the back. */
    if (ps.fall > .72f) {
        float halo = sat((ps.fall - .72f) * 5.f);
        float hlx = 0.f, hly = -.56f;
        float hwx = ps.x + hlx * cg - hly * sg;
        float hwy = ay + hlx * sg + hly * cg;
        for (int k = 0; k < 5; k++) {
            float a = t * 2.7f + k * 1.2566f;
            float sx = hwx + cosf(a) * .115f;
            float sy = hwy - .065f + sinf(a) * .040f;
            int ii = lg_i(sx), jj = lg_j(sy);
            float tw = .65f + .35f * sinf(t * 6.f + k * 2.1f);
            ps_put(ii, jj, k & 1 ? '+' : '*', .96f * tw * halo, .84f * tw * halo, .32f * tw * halo);
        }
    }
    /* Sand dust puff when Psyduck lands on its back. */
    if (ps.dust > 0.f) {
        float u = 1.f - ps.dust / .65f, a = ps.dust / .65f;
        for (int k = 0; k < 12; k++) {
            float an = k * .704f + .3f;
            float rr = .05f + .30f * u;
            float dx = ps.dust_x + cosf(an) * rr * 1.35f;
            float dy = ps.dust_y + sinf(an) * rr * .34f - .045f * u * u;
            char ch = k % 3 == 0 ? '+' : k % 3 == 1 ? ':' : '.';
            ps_put(lg_i(dx), lg_j(dy), ch, .82f * a + .22f, .72f * a + .17f, .48f * a + .10f);
        }
    }
}

static void psyduck_scene(bool first) {
    float dt = lg_clock(first);
    pace = 33000;
    float side = PW / (float)PH;
    if (first || GW != ps_bgw || GH != ps_bgh || !ps_bg) {
        ps_bake_bg();
        ps.seed = 0x51f15e5du;
        ps.x = fminf(fmaxf(lg_px * .92f + .02f, -side + .62f), .22f);
        ps.px = ps.x;
        ps.moving = 0.f, ps.walk_phase = 0.f, ps.fall_clock = 2.5f;
        ps.fall = 0.f, ps.prev_fall = 0.f, ps.wobble = 0.f, ps.flail = 0.f, ps.kick = 0.f, ps.bounce = 0.f;
        ps.dust = 0.f, ps.dust_x = ps.x, ps.dust_y = PS_GROUND;
        ps.fpn = 0, ps.fp_timer = 0.f, ps.fp_side = 1.f;
        ps.lookx = fminf(fmaxf((lg_px - ps.x) * 1.35f, -1.f), 1.f);
        ps.looky = fminf(fmaxf((lg_py - (PS_GROUND - .46f)) * 1.10f, -.75f), .75f);
    }
    if (dt > .06f)
        dt = .06f;
    ps_update(dt);
    float t = lg_time;
    float sunx = -side * .68f, suny = -.70f;
    float shore_base = .265f;
    float pbx = fminf(1.17f, side - .40f);
    size_t n = (size_t)GW * GH;

    for (int j = 0; j < GH; j++) {
        float y = lg_y(j);
        for (int i = 0; i < GW; i++) {
            float x = lg_x(i);
            int k = j * GW + i;
            float rough = grain[k];
            float cloud = ps_bg[k], sandf = ps_bg[n + k];
            float shore = shore_base + .028f * sinf(t * .75f + x * .9f) +
                          .012f * sinf(t * 1.6f - x * 1.9f);
            float cr, cg, cb, dens;
            char ch = 0;

            if (y < PS_HORIZON) {
                /* Sky: bright day gradient, drifting soft clouds, warm sun. */
                float up = sat((PS_HORIZON - y) * 1.28f);
                cr = mixf(.80f, .16f, up);
                cg = mixf(.92f, .50f, up);
                cb = mixf(.95f, .84f, up);
                float sdx = x - sunx, sdy = y - suny, sdist = hypotf(sdx, sdy);
                float glow = expf(-sdist * 2.4f);
                cr += .24f * glow, cg += .16f * glow, cb += .04f * glow;
                float cm = 0.f;
                float band = sat(1.f - sq((y + .50f) / .30f));
                if (band > 0.f) {
                    float ca = cloud + .075f * sinf(x * 2.1f + y * 4.3f - t * .22f);
                    cm = sat((ca - .55f) * 4.5f) * band;
                    cr = mixf(cr, .98f, cm * .80f);
                    cg = mixf(cg, .96f, cm * .80f);
                    cb = mixf(cb, .92f, cm * .80f);
                }
                dens = .10f + .11f * up + .20f * cm;
                if (sdist < .135f) {
                    float disc = sat((.135f - sdist) / .020f);
                    cr = mixf(cr, 1.0f, disc);
                    cg = mixf(cg, .92f, disc);
                    cb = mixf(cb, .58f, disc);
                    dens = fmaxf(dens, .80f + .14f * disc);
                    if (sdist < .085f)
                        ch = '@';
                }
                float hz = sat(1.f - (PS_HORIZON - y) / .16f);
                cr = mixf(cr, .98f, .25f * hz);
                cg = mixf(cg, .90f, .22f * hz);
                cb = mixf(cb, .80f, .20f * hz);
                dens += .05f * hz;
            } else if (y < shore) {
                /* Sea: turquoise bands with moving wave crests and a foamy shore. */
                float dp = sat((y - PS_HORIZON) / (shore_base + .04f - PS_HORIZON));
                float w1 = sinf(x * 3.3f + (y - PS_HORIZON) * 31.f - t * 2.1f +
                                1.15f * sinf(x * 1.5f - t * .45f));
                float w2 = sinf(x * 7.2f - y * 19.f + t * 1.35f + 1.6f * sinf(x * .8f + t * .3f));
                float br = .86f + .28f * w1 + .10f * w2;
                cr = mixf(.055f, .09f, dp) * br;
                cg = mixf(.38f, .70f, dp) * br;
                cb = mixf(.60f, .80f, dp) * br;
                float crest = sat((w1 - .35f) * 2.2f);
                cr = mixf(cr, .34f, crest * .35f);
                cg = mixf(cg, .88f, crest * .35f);
                cb = mixf(cb, .93f, crest * .35f);
                float foam = sat((w1 - .72f) * 5.6f) * (.50f + .50f * sat(w2 * .5f + .5f));
                /* Sun glitter path on the water. */
                float spx = sunx + .12f + .055f * sinf(y * 24.f + t * .9f);
                float glint = expf(-sq((x - spx) / .095f)) * sat(sinf(y * 82.f - t * 4.2f + x * 13.f));
                cr += .34f * glint + .06f * foam, cg += .30f * glint + .30f * foam, cb += .18f * glint + .26f * foam;
                dens = .095f + .09f * br + .12f * crest + .24f * foam;
                if (y < PS_HORIZON + .035f) {
                    float hw = sat(1.f - (y - PS_HORIZON) / .035f);
                    cr = mixf(cr, .82f, .38f * hw);
                    cg = mixf(cg, .92f, .38f * hw);
                    cb = mixf(cb, .93f, .38f * hw);
                    dens *= .8f;
                }
                float lap = .026f + .020f * sinf(t * 1.15f + x * 2.1f) +
                            .009f * sinf(t * 2.3f - x * 4.3f);
                if (y > shore - lap) {
                    float fs = .52f + .48f * sinf(x * 17.f + t * 3.1f + y * 42.f);
                    float m = .45f + .50f * fs;
                    cr = mixf(cr, .93f, m);
                    cg = mixf(cg, .97f, m);
                    cb = mixf(cb, .99f, m);
                    dens = .44f + .34f * fs;
                    ch = fs > .52f ? '~' : fs > .25f ? '=' : '-';
                } else if (foam > .28f) {
                    ch = foam > .62f ? '~' : w2 > 0.f ? '=' : '-';
                } else if (w1 > .55f) {
                    ch = w2 > .05f ? '~' : '-';
                    dens = fmaxf(dens, .20f);
                }
            } else {
                /* Sand: warm and dry, a darker wet band near the water. */
                float below = y - shore;
                float wet = sat(1.f - below / .062f);
                float rip = sinf(x * 5.2f + y * 11.5f + sandf * 5.f + .4f * sinf(x * 1.1f));
                float dune = .5f + .5f * sinf(x * 1.3f + y * 2.6f + sandf * 3.f);
                float lit = sat(.45f + .28f * dune + .14f * rip + (sandf - .5f) * .34f);
                cr = mixf(.66f, 1.0f, lit);
                cg = mixf(.50f, .84f, lit);
                cb = mixf(.29f, .54f, lit);
                cr = mixf(cr, .46f, wet * .70f);
                cg = mixf(cg, .36f, wet * .70f);
                cb = mixf(cb, .25f, wet * .70f);
                dens = .09f + .10f * lit + .05f * sandf;
                float ripple = sinf(x * 6.5f - y * 17.f + t * 1.8f + 2.f * sandf);
                if (wet > .25f) {
                    dens += .05f * wet;
                    if (ripple > .70f) {
                        float m = sat((ripple - .70f) * 5.f) * wet;
                        cr = mixf(cr, .88f, m * .55f);
                        cg = mixf(cg, .85f, m * .55f);
                        cb = mixf(cb, .76f, m * .55f);
                        if (m > .3f)
                            ch = '~';
                    }
                }
                float edge = .014f + .009f * sinf(x * 13.5f - t * 2.3f) + .004f * sinf(x * 29.f + t * 3.1f);
                if (below < edge) {
                    cr = mixf(cr, .93f, .86f), cg = mixf(cg, .97f, .86f), cb = mixf(cb, .98f, .86f);
                    dens = .62f, ch = '~';
                } else if (!ch && below > .08f && grain[k] > .9972f) {
                    cr = .92f, cg = .86f, cb = .70f, dens = .68f;
                    ch = grain[k] > .9988f ? '*' : 'o';
                }
                /* Soft shadows from the parasol and from Psyduck. */
                float sh = 0.f;
                float pdx = (x - (pbx - .06f)) / .40f, pdy = (y - .585f) / .062f;
                sh = fmaxf(sh, .36f * expf(-(pdx * pdx + pdy * pdy) * 1.7f));
                float drx = mixf(.15f, .42f, ps.fall);
                float ddx = (x - (ps.x + .03f + .22f * ps.fall)) / drx;
                float ddy = (y - (PS_GROUND + .010f)) / mixf(.038f, .056f, ps.fall);
                sh = fmaxf(sh, .48f * expf(-(ddx * ddx + ddy * ddy) * 1.9f));
                cr *= 1.f - sh, cg *= 1.f - sh * .92f, cb *= 1.f - sh * .86f;
            }
            if (!ch)
                ch = shade(sat(dens), rough);
            cell(i, j, ch, sat(cr), sat(cg), sat(cb));
        }
    }
    ps_draw_footprints();
    ps_draw_parasol(t);
    ps_draw_duck(t);
}
