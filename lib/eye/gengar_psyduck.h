/* Gengar + Psyduck night variant: the Gengar scene with Psyduck standing in the
 * lower-left foreground. Psyduck is modelled in ASCII cells from the official art:
 * yellow round head and pear body, three short thick black hair tufts, big white
 * eyes with tiny pupils, large cream bill with a raised bridge, hands wrapped over
 * the head corners, cream webbed feet and a pale yellow tail. It follows the pointer,
 * blinks and panics when Gengar attacks. About 0.7 s after each Gengar attack, Psyduck counters
 * with one of its real level-up moves: Water Gun, Confusion, Zen Headbutt, Aqua Tail
 * and Hydro Pump (Scarlet/Violet learnset, levels 3, 6, 18, 24 and 36).
 * Everything is drawn in ASCII cells: no image is loaded at runtime. */

#define GP_TAU 6.283185307f
#define GP_GROUND .680f
#define GP_X (-1.27f)
#define GP_SCALE .75f

enum {
    GP_WATER_GUN,
    GP_CONFUSION,
    GP_ZEN_HEADBUTT,
    GP_AQUA_TAIL,
    GP_HYDRO_PUMP,
    GP_MOVES
};

typedef struct {
    const char *name;
    float charge;   /* seconds to gather the move */
    float speed;    /* projectile speed in world units per second */
    float r, g, b;  /* main colour */
    float r2, g2, b2; /* highlight colour */
    float impact;   /* impact ring radius */
} GpMove;

static const GpMove gp_move[GP_MOVES] = {
    {"Water Gun",    0.38f, 0.95f, 0.22f, 0.62f, 1.00f, 0.80f, 0.95f, 1.00f, 0.20f},
    {"Confusion",    0.55f, 0.95f, 0.95f, 0.45f, 0.92f, 1.00f, 0.86f, 1.00f, 0.32f},
    {"Zen Headbutt", 0.48f, 1.15f, 0.38f, 0.55f, 1.00f, 0.82f, 0.92f, 1.00f, 0.26f},
    {"Aqua Tail",    0.44f, 0.00f, 0.18f, 0.78f, 0.95f, 0.78f, 0.98f, 1.00f, 0.30f},
    {"Hydro Pump",   0.78f, 1.25f, 0.12f, 0.40f, 1.00f, 0.72f, 0.94f, 1.00f, 0.42f},
};

typedef struct {
    float lookx, looky;
    float startle;
    int bw, bh;
    int attack;     /* 0 idle, 1 charge, 2 cast */
    int move, moves, prev_ge;
    float phase, charge, blife, cooldown;
    float bx, by, bvx, bvy, ox, oy, ix, iy, iage;
    float trx[22], try_[22];
    int trn;
} GpState;

static GpState gp;

static void gp_put(int i, int j, char ch, float r, float g, float b) {
    if ((unsigned)i < (unsigned)GW && (unsigned)j < (unsigned)GH)
        cell(i, j, ch, r, g, b);
}

static float gp_cap(float x, float y, float ax, float ay, float bx, float by,
                    float ra, float rb) {
    float dx = bx - ax, dy = by - ay;
    float h = sat(((x - ax) * dx + (y - ay) * dy) / fmaxf(dx * dx + dy * dy, 1e-7f));
    return hypotf(x - (ax + dx * h), y - (ay + dy * h)) - (ra + (rb - ra) * h);
}

static float gp_spike(float x, float y, float ax, float ay, float bx, float by,
                      float cx, float cy, float ra, float rb, float rc) {
    return fminf(gp_cap(x, y, ax, ay, bx, by, ra, rb),
                 gp_cap(x, y, bx, by, cx, cy, rb, rc));
}

static float gp_ell(float x, float y, float cx, float cy, float rx, float ry) {
    float dx = (x - cx) / rx, dy = (y - cy) / ry;
    return (hypotf(dx, dy) - 1.f) * fminf(rx, ry);
}

static float gp_ellp(float x, float y, float cx, float cy, float rx, float ry, float p) {
    float dx = fabsf(x - cx) / rx, dy = fabsf(y - cy) / ry;
    float r = powf(powf(dx, p) + powf(dy, p), 1.f / p);
    return (r - 1.f) * fminf(rx, ry);
}

/* One thick arm bowing out from the shoulder and up the side of the head, ending in a
 * palm and three stubby fingers wrapped over the top corner of the head, as in the
 * official art. es = -1 left arm, +1 right arm. */
static float gp_arm_sdf(float u, float v, float hx, float hy, float ch, float sh,
                        float press, float elx, float hly, float ely, float es) {
    float hlx = es * (.155f - press);
    float handx = hx + hlx * ch - hly * sh;
    float handy = hy + hlx * sh + hly * ch;
    float shx = es * .138f, shy = -.405f;
    float wx = handx + es * .022f, wy = handy + .036f;
    float d = gp_cap(u, v, shx, shy, elx, ely, .050f, .039f);
    d = fminf(d, gp_cap(u, v, elx, ely, wx, wy, .039f, .034f));
    d = smin(d, gp_ell(u, v, handx, handy, .050f, .047f), .020f);
    /* Fingers and their grooves only exist in a small box above the palm. */
    if (fabsf(u - handx) < .072f && v > handy - .090f && v < handy + .018f) {
        /* three short fingers pressing on the head, tips reaching the crown */
        d = fminf(d, gp_cap(u, v, handx - es * .018f, handy - .010f,
                            handx - es * .036f, handy - .056f, .023f, .014f));
        d = fminf(d, gp_cap(u, v, handx - es * .002f, handy - .013f,
                            handx - es * .008f, handy - .064f, .024f, .014f));
        d = fminf(d, gp_cap(u, v, handx + es * .017f, handy - .008f,
                            handx + es * .018f, handy - .052f, .022f, .013f));
        /* dark grooves between the three fingers so they read separately */
        d = fmaxf(d, -gp_cap(u, v, handx - es * .010f, handy - .024f,
                             handx - es * .024f, handy - .056f, .0060f, .0052f));
        d = fmaxf(d, -gp_cap(u, v, handx + es * .009f, handy - .024f,
                             handx + es * .003f, handy - .056f, .0060f, .0052f));
    }
    return d;
}

/* Cream webbed foot with three pointed toes. */
static float gp_foot_sdf(float u, float v, float fx0, float es) {
    float fy0 = -.018f;
    float d = gp_ell(u, v, fx0, fy0, .096f, .046f);
    d = smin(d, gp_cap(u, v, fx0, fy0, fx0 - es * .064f, fy0 + .036f, .028f, .014f), .014f);
    d = smin(d, gp_cap(u, v, fx0, fy0, fx0 + es * .004f, fy0 + .056f, .029f, .015f), .014f);
    d = smin(d, gp_cap(u, v, fx0, fy0, fx0 + es * .066f, fy0 + .032f, .028f, .014f), .014f);
    return d;
}

static void gp_shadow(void) {
    float cx = GP_X + .025f * GP_SCALE, cy = GP_GROUND + .010f * GP_SCALE;
    float rx = .345f * GP_SCALE, ry = .062f * GP_SCALE;
    int i0 = MAX(0, lg_i(cx - rx)), i1 = MIN(GW - 1, lg_i(cx + rx));
    int j0 = MAX(0, lg_j(cy - ry)), j1 = MIN(GH - 1, lg_j(cy + ry));
    for (int j = j0; j <= j1; j++) {
        float y = lg_y(j);
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i);
            float dx = (x - cx) / rx, dy = (y - cy) / ry;
            float d2 = dx * dx + dy * dy;
            if (d2 >= 1.f)
                continue;
            uint32_t k = cells[j * GW + i];
            if (!k)
                continue;
            float sh = sat(.68f * (1.f - d2) + .16f * expf(-d2 * 4.f));
            unsigned r = k >> 16 & 255, g = k >> 8 & 255, b = k & 255;
            float nr = (r / 255.f) * (1.f - sh) + .030f * sh;
            float ng = (g / 255.f) * (1.f - sh) + .020f * sh;
            float nb = (b / 255.f) * (1.f - sh) + .060f * sh;
            cell(i, j, (char)(k >> 24), sat(nr), sat(ng), sat(nb));
        }
    }
}

static void gp_draw(float t) {
    bool blink = fmodf(t + .7f, 3.9f) < .12f && gp.startle < .35f;
    float st = gp.startle;
    float bopen = .060f * st * (.88f + .12f * sinf(t * 13.f));
    if (gp.attack) {
        float k = gp.attack == 1 ? sat(gp.phase / fmaxf(gp.charge, .01f)) : 1.f;
        if (gp.move == GP_WATER_GUN || gp.move == GP_HYDRO_PUMP)
            bopen = fmaxf(bopen, gp.attack == 2 ? .055f : .018f + .036f * k);
        else if (gp.move == GP_CONFUSION || gp.move == GP_ZEN_HEADBUTT)
            bopen = fmaxf(bopen, .016f * k);
    }
    float ry_lower = .027f + .011f * (1.f - st);
    float twag = 0.f;
    if (gp.attack && gp.move == GP_AQUA_TAIL) {
        float tu = gp.attack == 1 ? sat(gp.phase / fmaxf(gp.charge, .01f))
                                  : sinf(sat(gp.blife / .42f) * 3.14159f);
        twag = .18f * tu;
    }

    /* Head pose, shared by all cells. */
    float hx = .020f * gp.lookx + .004f * sinf(t * 1.3f);
    float hy = -.545f + .014f * gp.looky + .008f * sinf(t * 2.1f) - .018f * st;
    float ha = .10f * gp.lookx + .025f * sinf(t * 1.1f) +
               .040f * st * sinf(t * 23.f);
    ha = fminf(fmaxf(ha, -.32f), .32f);
    float ch = cosf(ha), sh = sinf(ha);
    float fx = .018f * gp.lookx;
    float body_ang = .020f * sinf(t * 1.6f) + .016f * sinf(t * 2.3f + 1.f) +
                     .012f * sinf(t * 37.f) * st;
    float body_c = cosf(body_ang), body_s = sinf(body_ang);
    float arm_press = .008f * st;
    float arm_hly = -.080f - .008f * st + .003f * sinf(t * 40.f) * st;
    float arm_flick = .004f * sinf(t * 38.f) * st;
    float arm_ely_l = -.455f + .008f * sinf(t * 1.5f + 1.6f) + arm_flick;
    float arm_ely_r = -.455f + .008f * sinf(t * 1.5f) + arm_flick;
    float foot_fx_l = -.124f + .006f * sinf(t * 1.7f + 1.7f);
    float foot_fx_r = .124f + .006f * sinf(t * 1.7f);
    float tcw = cosf(twag), tsw = sinf(twag);
    const float tb_x = -.170f, tb_y = -.165f;
    float t1_x = tb_x + (-.118f) * tcw - (-.044f) * tsw;
    float t1_y = tb_y + (-.118f) * tsw + (-.044f) * tcw;
    float t2_x = tb_x + (-.102f) * tcw - (.030f) * tsw;
    float t2_y = tb_y + (-.102f) * tsw + (.030f) * tcw;

    gp_shadow();

    int i0 = MAX(0, lg_i(GP_X - .37f * GP_SCALE)), i1 = MIN(GW - 1, lg_i(GP_X + .34f * GP_SCALE));
    int j0 = MAX(0, lg_j(GP_GROUND - .94f * GP_SCALE)), j1 = MIN(GH - 1, lg_j(GP_GROUND + .09f * GP_SCALE));
    for (int j = j0; j <= j1; j++) {
        float y = lg_y(j);
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i);
            float px = (x - GP_X) / GP_SCALE, py = (y - GP_GROUND) / GP_SCALE;
            float u = px * body_c + py * body_s;
            float v = -px * body_s + py * body_c;
            float rough = grain[j * GW + i];

            /* --- geometry --- */
            float dbelly = gp_ell(u, v, .010f, -.220f, .220f, .160f);
            float dchest = gp_ell(u, v, 0.f, -.370f, .168f, .106f);
            float dbody = smin(dbelly, dchest, .055f);
            if (v > -.145f) {
                float dleg_l = gp_cap(u, v, -.112f, -.100f, -.124f, -.036f, .050f, .038f);
                float dleg_r = gp_cap(u, v, .116f, -.100f, .128f, -.036f, .050f, .038f);
                dbody = smin(dbody, fminf(dleg_l, dleg_r), .028f);
            }
            float dxh = u - hx, dyh = v - hy;
            float hu = dxh * ch + dyh * sh;
            float hv = -dxh * sh + dyh * ch;
            float dhead = gp_ell(hu, hv, 0.f, 0.f, .202f, .166f);
            float dheadbody = smin(dbody, dhead, .052f);
            float billx = fx - .012f;

            /* Three short, thick black tufts, fanned on the crown. */
            float dhair = 1.f;
            if (fabsf(hu) < .155f && hv > -.270f && hv < -.090f) {
                dhair = gp_spike(hu, hv, -.036f + fx * .4f, -.145f,
                                 -.070f + fx * .4f, -.185f, -.108f + fx * .4f, -.222f,
                                 .038f, .026f, .008f);
                dhair = fminf(dhair, gp_spike(hu, hv, fx * .4f, -.148f, -.004f + fx * .4f,
                                              -.200f, .004f + fx * .4f, -.250f,
                                              .040f, .027f, .008f));
                dhair = fminf(dhair, gp_spike(hu, hv, .036f + fx * .4f, -.145f,
                                              .072f + fx * .4f, -.180f, .112f + fx * .4f, -.212f,
                                              .038f, .025f, .008f));
            }

            float dbu = 1.f, dbl = 1.f, dmouth = 1.f;
            if (fabsf(hu) < .210f && hv > -.075f && hv < .360f) {
                dbu = gp_ellp(hu, hv, billx, .094f, .168f, .086f, 2.35f);
                dbu = fminf(dbu, gp_ellp(hu, hv, billx, .020f, .098f, .074f, 2.2f));
                dbl = gp_ellp(hu, hv, billx, .154f + 2.1f * bopen, .136f, ry_lower, 2.3f);
                dmouth = gp_ell(hu, hv, billx, .158f + .45f * bopen,
                                .112f, .006f + bopen * .52f);
            }

            float arm_es = u < 0.f ? -1.f : 1.f;
            float arm_ex = arm_es * (.205f + .010f * st);
            float arm_ey = arm_es < 0.f ? arm_ely_l : arm_ely_r;
            float darm = 1.f;
            if (fabsf(u) > .04f && fabsf(u) < .33f && v > -.80f && v < .02f)
                darm = gp_arm_sdf(u, v, hx, hy, ch, sh, arm_press, arm_ex, arm_hly, arm_ey, arm_es);
            float foot_es = u < 0.f ? -1.f : 1.f;
            float foot_fx = foot_es < 0.f ? foot_fx_l : foot_fx_r;
            float dfoot = 1.f;
            if (v > -.12f && v < .14f && fabsf(u) > .004f)
                dfoot = gp_foot_sdf(u, v, foot_fx, foot_es);
            float dtail = 1.f;
            if (u < -.05f && u > -.35f && v > -.26f && v < -.06f) {
                dtail = gp_cap(u, v, tb_x, tb_y, t1_x, t1_y, .052f, .015f);
                dtail = smin(dtail, gp_cap(u, v, tb_x, tb_y, t2_x, t2_y, .048f, .013f), .020f);
            }

            /* --- top layer: eyes --- */
            bool drew = false;
            for (int e = 0; e < 2 && !drew && fabsf(hu) < .170f && hv > -.135f && hv < .040f; e++) {
                float es = e ? 1.f : -1.f;
                float ex = fx + es * (.082f + .005f * gp.lookx);
                float ey = -.050f + .003f * gp.looky;
                float sc = 1.f + .06f * es * gp.lookx + .05f * st;
                float rx = .053f * sc, ry = .061f * sc;
                float de = gp_ell(hu, hv, ex, ey, rx, ry);
                if (de >= 0.f)
                    continue;
                if (blink) {
                    /* closed lid: a dark lash line, yellow skin shows around it */
                    if (fabsf(hv - (ey + .004f)) < .010f && fabsf(hu - ex) < rx * .78f) {
                        gp_put(i, j, '=', .27f, .16f, .075f);
                        drew = true;
                    }
                    continue;
                }
                drew = true;
                if (de > -.0115f) {
                    gp_put(i, j, '#', .12f, .07f, .07f);
                } else {
                    float prad = .0132f - .0018f * st;
                    float dpu = gp_ell(hu, hv, ex + gp.lookx * .009f,
                                       ey + gp.looky * .006f, prad, prad * 1.1f);
                    if (dpu < 0.f) {
                        gp_put(i, j, ' ', .02f, .02f, .03f);
                    } else {
                        float esh = sat(.88f - (hv - ey) * 1.2f);
                        gp_put(i, j, '@', .92f + .08f * esh, .90f + .09f * esh,
                               .85f + .12f * esh);
                    }
                }
            }
            if (drew)
                continue;

            /* --- upper bill --- */
            if (dbu < 0.f) {
                if (dbu > -.015f) {
                    gp_put(i, j, '#', .27f, .18f, .09f);
                    continue;
                }
                float ndx = fabsf(hu - billx) - .034f;
                float ndy = hv - .004f;
                if (ndx * ndx + ndy * ndy < .00034f) {
                    gp_put(i, j, '.', .31f, .19f, .08f);
                    continue;
                }
                float seam_y = .150f - .022f * sq((hu - billx) / .147f);
                if (bopen < .004f && fabsf(hv - seam_y) < .0135f &&
                    fabsf(hu - billx) < .151f) {
                    gp_put(i, j, '=', .30f, .19f, .09f);
                    continue;
                }
                float nx = (hu - billx) / .168f, ny = (hv - .090f) / .086f;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.42f * nx - .58f * ny + .68f * nz);
                float shd = sat(.28f + .76f * dif + .14f * sat(-ny));
                float cr = mixf(.80f, .98f, shd), cg = mixf(.67f, .87f, shd),
                      cb = mixf(.40f, .62f, shd);
                gp_put(i, j, shade(.61f + .35f * shd, rough), cr, cg, cb);
                continue;
            }

            /* --- open mouth and tongue --- */
            if (bopen > .003f && dmouth < 0.f) {
                float tng = gp_ell(hu, hv, billx, .158f + .52f * bopen, .056f, .012f + .20f * bopen);
                if (tng < 0.f)
                    gp_put(i, j, '~', .52f, .20f, .22f);
                else
                    gp_put(i, j, '=', .21f, .065f, .085f);
                continue;
            }

            /* --- lower bill --- */
            if (dbl < 0.f) {
                if (dbl > -.014f) {
                    gp_put(i, j, '#', .27f, .18f, .09f);
                    continue;
                }
                float nx = (hu - billx) / .136f, ny = (hv - (.154f + 2.1f * bopen)) / ry_lower;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.42f * nx - .58f * ny + .68f * nz);
                float shd = sat(.24f + .74f * dif);
                float cr = mixf(.70f, .89f, shd), cg = mixf(.57f, .77f, shd),
                      cb = mixf(.33f, .53f, shd);
                gp_put(i, j, shade(.58f + .36f * shd, rough), cr, cg, cb);
                continue;
            }

            /* --- black hair tufts --- */
            if (dhair < 0.f) {
                if (dhair > -.006f) {
                    gp_put(i, j, '+', .27f, .29f, .46f);
                } else {
                    float hl = sat(.24f - hu * .7f - (hv + .19f) * 1.0f);
                    if (hl > .42f)
                        gp_put(i, j, '8', .16f, .18f, .30f);
                    else
                        gp_put(i, j, 'M', .075f, .085f, .16f);
                }
                continue;
            }

            /* --- head and body (union) --- */
            if (dheadbody < 0.f) {
                if (dheadbody > -.015f) {
                    gp_put(i, j, '#', .15f, .08f, .10f);
                    continue;
                }
                float nx, ny;
                if (dhead < dbody) {
                    nx = hu / .200f, ny = hv / .166f;
                } else {
                    nx = u / .215f, ny = (v + .222f) / .158f;
                }
                float r = hypotf(nx, ny);
                if (r > 1.f) {
                    nx /= r, ny /= r, r = 1.f;
                }
                float nz = sqrtf(fmaxf(0.f, 1.f - r * r));
                float dif = sat(-.44f * nx - .58f * ny + .69f * nz);
                float rim = sat(1.f - nz) * sat(.54f - .44f * nx - .52f * ny);
                float shd = sat(.24f + .78f * dif + .14f * rim);
                float belly = sat(1.f - sq((u - .025f) / .125f) - sq((v + .285f) / .150f));
                float cool = sat(.55f + .45f * nx) * sat(1.f - nz * 1.1f);
                float cr = mixf(.50f, 1.0f, shd) + .035f * rim + .030f * belly + .02f * cool;
                float cg = mixf(.33f, .88f, shd) + .025f * rim + .030f * belly;
                float cb = mixf(.025f, .20f, shd) + .085f * rim + .018f * belly + .07f * cool;
                gp_put(i, j, shade(.50f + .42f * shd, rough), sat(cr), sat(cg), sat(cb));
                continue;
            }

            /* --- arms and three-finger hands wrapped over the head corners --- */
            if (darm < 0.f) {
                if (darm > -.013f) {
                    gp_put(i, j, '#', .20f, .115f, .045f);
                    continue;
                }
                float es = arm_es;
                float eps = .006f;
                float gx_ = (gp_arm_sdf(u + eps, v, hx, hy, ch, sh, arm_press, arm_ex,
                                        arm_hly, arm_ey, es) - darm) / eps;
                float gy_ = (gp_arm_sdf(u, v + eps, hx, hy, ch, sh, arm_press, arm_ex,
                                        arm_hly, arm_ey, es) - darm) / eps;
                float gl = fminf(1.f, hypotf(gx_, gy_));
                float nx = gl > 1e-4f ? gx_ / fmaxf(hypotf(gx_, gy_), 1e-4f) * gl : 0.f;
                float ny = gl > 1e-4f ? gy_ / fmaxf(hypotf(gx_, gy_), 1e-4f) * gl : 0.f;
                float nz = sqrtf(fmaxf(0.f, 1.f - gl * gl));
                float dif = sat(-.42f * nx - .58f * ny + .70f * nz);
                float rim = sat(1.f - nz) * sat(.55f - .45f * nx - .55f * ny);
                float shd = sat(.24f + .78f * dif + .15f * rim);
                float cr = mixf(.49f, 1.0f, shd) + .04f * rim;
                float cg = mixf(.31f, .87f, shd) + .03f * rim;
                float cb = mixf(.02f, .19f, shd) + .08f * rim;
                gp_put(i, j, shade(.48f + .42f * shd, rough), sat(cr), sat(cg), sat(cb));
                continue;
            }

            /* --- cream webbed feet --- */
            if (dfoot < 0.f) {
                float es = foot_es;
                float fx0 = foot_fx;
                float fy0 = -.018f;
                bool notch = gp_cap(u, v, fx0 + es * .021f, fy0 + .012f,
                                    fx0 + es * .027f, fy0 + .046f, .0070f, .0070f) < 0.f ||
                             gp_cap(u, v, fx0 + es * .021f, fy0 + .012f,
                                    fx0 - es * .013f, fy0 + .046f, .0065f, .0065f) < 0.f;
                if (dfoot > -.0125f || notch) {
                    gp_put(i, j, '#', .24f, .16f, .09f);
                    continue;
                }
                float nx = (u - fx0) / .115f, ny = (v + .010f) / .095f;
                float r2 = fminf(nx * nx + ny * ny, 1.f);
                float nz = sqrtf(fmaxf(0.f, 1.f - r2));
                float dif = sat(-.42f * nx - .58f * ny + .72f * nz);
                float rim = sat(1.f - nz) * sat(.55f - .45f * nx - .50f * ny);
                float shd = sat(.42f + .58f * dif + .16f * rim);
                float cr = mixf(.78f, 1.0f, shd) + .03f * rim;
                float cg = mixf(.70f, .96f, shd) + .03f * rim;
                float cb = mixf(.52f, .86f, shd) + .05f * rim;
                gp_put(i, j, shade(.58f + .36f * shd, rough), sat(cr), sat(cg), sat(cb));
                continue;
            }

            /* --- pale yellow tail tucked behind the hip --- */
            if (dtail < 0.f) {
                if (dtail > -.010f) {
                    gp_put(i, j, '#', .29f, .18f, .07f);
                    continue;
                }
                float shd = sat(.52f - (v + .18f) * .8f);
                float cr = mixf(.80f, 1.0f, shd), cg = mixf(.68f, .93f, shd),
                      cb = mixf(.36f, .56f, shd);
                gp_put(i, j, shade(.54f + .36f * shd, rough), cr, cg, cb);
                continue;
            }
        }
    }
    /* little panic drops flying off when startled */
    if (st > .35f) {
        float svis = sat((st - .35f) * 1.8f);
        for (int k = 0; k < 3; k++) {
            float ph = fmodf(t * 1.45f + k * .33f, 1.f);
            float u = .150f + .030f * k + .175f * ph;
            float v = -.740f - .030f * k - .120f * ph + .045f * ph * ph;
            float wx = GP_X + (k == 1 ? -u : u) * GP_SCALE;
            float wy = GP_GROUND + v * GP_SCALE;
            int ii = lg_i(wx), jj = lg_j(wy);
            float fade = svis * (1.f - ph) * (.55f + .45f * sinf(ph * 3.14159f));
            if (fade < .12f)
                continue;
            gp_put(ii, jj, (char)(k == 1 ? 39 : '~'), .62f * fade + .10f,
                   .78f * fade + .10f, .96f * fade + .10f);
            gp_put(ii, jj + 1, (char)39, .50f * fade + .08f, .68f * fade + .08f,
                   .92f * fade + .10f);
        }
    }
}

static float gp_head_x(void) {
    return GP_X + (.020f * gp.lookx - .010f) * GP_SCALE;
}

static float gp_head_y(void) {
    return GP_GROUND + (-.545f + .014f * gp.looky) * GP_SCALE;
}

static float gp_muzzle_x(void) {
    return GP_X + (.020f * gp.lookx - .026f) * GP_SCALE;
}

static float gp_muzzle_y(void) {
    return GP_GROUND + (-.545f + .014f * gp.looky + .158f) * GP_SCALE;
}

static void gp_ring(float cx, float cy, float radius, float width, float a,
                    float r, float g, float b, char ch) {
    if (a < .004f || radius < .01f || width < .008f)
        return;
    int i0 = MAX(0, lg_i(cx - radius - width)), i1 = MIN(GW - 1, lg_i(cx + radius + width));
    int j0 = MAX(0, lg_j(cy - radius - width)), j1 = MIN(GH - 1, lg_j(cy + radius + width));
    for (int j = j0; j <= j1; j++) {
        float y = lg_y(j);
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i);
            float d = fabsf(hypotf(x - cx, y - cy) - radius);
            if (d >= width)
                continue;
            float k = (1.f - d / width) * a;
            if (k < .10f)
                continue;
            gp_put(i, j, ch, mixf(r * .55f, r, k), mixf(g * .55f, g, k), mixf(b * .55f, b, k));
        }
    }
}

static void gp_orb(float cx, float cy, float rad, float t, float power,
                   const GpMove *mv, int kind) {
    float lim = rad * 2.2f;
    int i0 = MAX(0, lg_i(cx - lim)), i1 = MIN(GW - 1, lg_i(cx + lim));
    int j0 = MAX(0, lg_j(cy - lim)), j1 = MIN(GH - 1, lg_j(cy + lim));
    for (int j = j0; j <= j1; j++) {
        float y = lg_y(j);
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i);
            float dx = x - cx, dy = y - cy, d = hypotf(dx, dy);
            if (d > lim)
                continue;
            float r = mv->r, g = mv->g, b = mv->b;
            char ch = 'o';
            if (d < rad * .52f) {
                ch = '@';
                r = mv->r2; g = mv->g2; b = mv->b2;
            } else if (d < rad) {
                float ang = atan2f(dy, dx);
                float swirl = .5f + .5f * sinf(ang * (kind == GP_CONFUSION ? 3.f : 2.f) + t * 9.f);
                ch = swirl > .55f ? '*' : 'o';
                r = mixf(r, mv->r2, swirl * .7f);
                g = mixf(g, mv->g2, swirl * .7f);
                b = mixf(b, mv->b2, swirl * .7f);
            } else if (d < lim) {
                float k = (1.f - (d - rad) / (lim - rad)) * power;
                if (k < .22f)
                    continue;
                ch = '.';
                r = mixf(r, mv->r2, .5f);
                g = mixf(g, mv->g2, .5f);
                b = mixf(b, mv->b2, .5f);
            }
            gp_put(i, j, ch, sat(r * (.72f + .28f * power)),
                   sat(g * (.72f + .28f * power)), sat(b * (.72f + .28f * power)));
        }
    }
}

static void gp_draw_aqua_tail(void) {
    const GpMove *mv = &gp_move[gp.move];
    float sx = GP_X - .235f * GP_SCALE;
    float sy = GP_GROUND + (-.180f) * GP_SCALE;
    float dxp = lg_px - sx, dyp = lg_py - sy;
    float dist = hypotf(dxp, dyp);
    float ang = atan2f(dyp, dxp);
    float dur = fminf(.65f, fmaxf(.28f, dist / 2.2f));
    float u = sat(gp.blife / dur);
    float rf = .05f + (dist + .10f) * (1.f - sq(1.f - u));
    float reach = 1.05f - .30f * u;
    float width = .095f - .045f * u;
    int i0 = MAX(0, lg_i(sx - rf - .2f)), i1 = MIN(GW - 1, lg_i(sx + rf + .2f));
    int j0 = MAX(0, lg_j(sy - rf - .2f)), j1 = MIN(GH - 1, lg_j(sy + rf + .2f));
    for (int j = j0; j <= j1; j++) {
        float y = lg_y(j);
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i);
            float dx = x - sx, dy = y - sy, d = hypotf(dx, dy);
            if (d < .02f || d > rf + width * 3.0f)
                continue;
            float da = atan2f(sinf(atan2f(dy, dx) - ang), cosf(atan2f(dy, dx) - ang));
            if (fabsf(da) > reach)
                continue;
            float main = 1.f - fabsf(d - rf) / width;
            float wake = 1.f - fabsf(d - (rf - width * 2.0f)) / (width * .7f);
            float edge = 1.f - fabsf(fabsf(da) - reach) / .20f;
            if (main <= 0.f && wake <= 0.f && edge <= 0.f)
                continue;
            float k = sat(fmaxf(main * 1.18f, fmaxf(wake * .50f, edge * .78f))) * (.70f + .30f * u);
            float r = mv->r, g = mv->g, b = mv->b;
            char ch = '~';
            if (k > .72f) {
                ch = '@';
                r = mv->r2; g = mv->g2; b = mv->b2;
            } else if (k > .40f) {
                ch = '*';
                r = mixf(r, mv->r2, .55f);
                g = mixf(g, mv->g2, .55f);
                b = mixf(b, mv->b2, .55f);
            }
            gp_put(i, j, ch, sat(r * k + .02f), sat(g * k + .02f), sat(b * k + .04f));
        }
    }
}

static void gp_draw_stream(int kind) {
    const GpMove *mv = &gp_move[gp.move];
    int thick = kind == GP_HYDRO_PUMP ? 1 : 0;
    for (int q = gp.trn - 1; q >= 0; q--) {
        float f = 1.f - q / (float)MAX(gp.trn, 1);
        float x = gp.trx[q], y = gp.try_[q];
        int bi = lg_i(x), bj = lg_j(y);
        for (int dj = -thick; dj <= thick; dj++) {
            for (int di = -thick; di <= thick; di++) {
                if (thick && abs(di) + abs(dj) > 2)
                    continue;
                float k = .42f + .58f * f;
                char ch;
                if (kind == GP_HYDRO_PUMP)
                    ch = di == 0 && dj == 0 ? (q % 3 == 0 ? '@' : 'O') :
                         ((di + dj) & 1 ? '~' : '*');
                else
                    ch = di == 0 && dj == 0 ? (q % 2 ? '@' : '*') :
                         ((di + dj) & 1 ? 'o' : '~');
                float r = mixf(mv->r, mv->r2, .24f + .42f * f);
                float g = mixf(mv->g, mv->g2, .24f + .42f * f);
                float b = mixf(mv->b, mv->b2, .24f + .42f * f);
                gp_put(bi + di, bj + dj, ch, sat(r * k + .04f), sat(g * k + .04f), sat(b * k + .06f));
            }
        }
        /* stray droplets make the thin Water Gun read at cell size */
        if (kind == GP_WATER_GUN && (q % 3 == 1)) {
            float spray = sinf(q * 1.7f + gp.blife * 20.f);
            gp_put(bi + (spray > 0.f ? 1 : -1), bj + (q & 2 ? -1 : 1), '.',
                   sat(mv->r2 * .48f * f + .10f), sat(mv->g2 * .70f * f + .12f),
                   sat(mv->b2 * .85f * f + .08f));
        } else if (kind == GP_HYDRO_PUMP && (q % 4 == 2)) {
            float spray = sinf(q * 1.1f + gp.blife * 14.f);
            gp_put(bi + (q & 1 ? 2 : -2), bj + (spray > 0.f ? 2 : -2), '*',
                   mv->r2 * .72f * f + .05f, mv->g2 * .82f * f + .05f, mv->b2 * .92f * f + .05f);
        }
    }
}

static void gp_draw_attack(float t) {
    if (gp.attack == 0 && gp.iage < 0.f)
        return;
    const GpMove *mv = &gp_move[gp.move];
    float hxw = gp_head_x(), hyw = gp_head_y();
    if (gp.attack == 1) {
        float k = sat(gp.phase / fmaxf(gp.charge, .01f));
        float mx = gp_muzzle_x(), my = gp_muzzle_y();
        if (gp.move == GP_WATER_GUN || gp.move == GP_HYDRO_PUMP) {
            float rad = .012f + (gp.move == GP_HYDRO_PUMP ? .040f : .028f) * k;
            gp_orb(mx, my, rad, t, .55f + .45f * k, mv, GP_WATER_GUN);
            gp_ring(mx, my, rad * 1.45f, .028f, .62f * k, mv->r2, mv->g2, mv->b2, 'o');
        } else if (gp.move == GP_CONFUSION) {
            /* rings orbit the head, the face stays readable */
            for (int q = 0; q < 3; q++) {
                float rad = .056f + .028f * k + .028f * q;
                float a = (.62f - .15f * q) * k;
                gp_ring(hxw, hyw, rad, .026f, a, mv->r, mv->g, mv->b, q == 1 ? '*' : 'o');
                gp_ring(hxw, hyw, rad + .010f, .016f, a * .50f, mv->r2, mv->g2, mv->b2, '+');
            }
            gp_orb(hxw, hyw - .030f, .014f + .012f * k, t, k, mv, GP_CONFUSION);
        } else if (gp.move == GP_ZEN_HEADBUTT) {
            gp_ring(hxw, hyw, .074f + .030f * k, .030f, .72f * k, mv->r2, mv->g2, mv->b2, '*');
            gp_orb(hxw, hyw, .024f + .016f * k, t, .75f * k, mv, GP_ZEN_HEADBUTT);
        } else {
            float sx = GP_X - .235f * GP_SCALE, sy = GP_GROUND + (-.180f) * GP_SCALE;
            for (int q = 0; q < 2; q++)
                gp_ring(sx, sy, .050f + .038f * k + q * .038f, .026f,
                        (.72f - .18f * q) * k, mv->r, mv->g, mv->b, q ? '~' : 'o');
        }
    } else if (gp.attack == 2) {
        if (gp.move == GP_AQUA_TAIL) {
            gp_draw_aqua_tail();
        } else if (gp.move == GP_WATER_GUN || gp.move == GP_HYDRO_PUMP) {
            gp_draw_stream(gp.move);
            gp_orb(gp.bx, gp.by, gp.move == GP_HYDRO_PUMP ? .055f : .032f, t, 1.f, mv, gp.move);
            if (gp.move == GP_HYDRO_PUMP)
                gp_ring(gp.bx, gp.by, .105f + .014f * sinf(t * 14.f), .030f, .70f,
                        mv->r2, mv->g2, mv->b2, '~');
        } else if (gp.move == GP_CONFUSION) {
            for (int q = gp.trn - 1; q >= 0; q -= 2) {
                float ph = q * 1.2f + gp.blife * 13.f;
                float px = gp.trx[q], py = gp.try_[q];
                for (int s = -1; s <= 1; s += 2) {
                    float ox = .018f * sinf(ph + (s > 0 ? 1.5708f : 0.f));
                    float oy = .018f * cosf(ph + (s > 0 ? 1.5708f : 0.f));
                    gp_put(lg_i(px + ox), lg_j(py + oy), (q + s) % 4 ? '+' : '*',
                           mixf(mv->r, mv->r2, .60f), mixf(mv->g, mv->g2, .60f),
                           mixf(mv->b, mv->b2, .60f));
                }
            }
            gp_orb(gp.bx, gp.by, .045f + .008f * sinf(t * 11.f), t, 1.f, mv, GP_CONFUSION);
            gp_ring(gp.bx, gp.by, .078f, .028f, .62f, mv->r2, mv->g2, mv->b2, '+');
            gp_ring(gp.bx, gp.by, .108f + .010f * sinf(t * 8.f), .020f, .36f,
                    mv->r, mv->g, mv->b, '~');
        } else {
            for (int q = gp.trn - 1; q >= 0; q -= 2) {
                float f = 1.f - q / (float)MAX(gp.trn, 1);
                float px = gp.trx[q], py = gp.try_[q];
                gp_put(lg_i(px), lg_j(py), f > .5f ? '=' : '-',
                       mixf(mv->r, mv->r2, .5f * f), mixf(mv->g, mv->g2, .5f * f),
                       mixf(mv->b, mv->b2, .5f * f));
            }
            /* speed lines and a four-point star halo for the headbutt */
            float sp = hypotf(gp.bvx, gp.bvy) + 1e-4f;
            float dxn = gp.bvx / sp, dyn = gp.bvy / sp;
            float nx = -dyn, ny = dxn;
            for (int k = -1; k <= 1; k++)
                for (int q = 1; q <= 3; q++) {
                    float back = q * .024f;
                    gp_put(lg_i(gp.bx - dxn * back + nx * k * .018f),
                           lg_j(gp.by - dyn * back + ny * k * .018f), q == 1 ? '=' : '-',
                           mv->r2 * (.7f - .15f * q) + .06f, mv->g2 * (.7f - .15f * q) + .06f,
                           mv->b2 * (.7f - .15f * q) + .06f);
                }
            for (int k = 0; k < 4; k++) {
                float a = k * 1.5708f + .7854f;
                gp_put(lg_i(gp.bx + cosf(a) * .085f), lg_j(gp.by + sinf(a) * .085f), '*',
                       .92f, .96f, 1.0f);
            }
            gp_orb(gp.bx, gp.by, .050f, t, 1.f, mv, GP_ZEN_HEADBUTT);
            gp_ring(gp.bx, gp.by, .080f, .030f, .60f, mv->r2, mv->g2, mv->b2, '*');
        }
    }
    if (gp.iage >= 0.f) {
        float u = sat(gp.iage / .62f), fade = 1.f - u;
        float ringr = .03f + mv->impact * (1.f - sq(1.f - u));
        char ringch = gp.move == GP_WATER_GUN || gp.move == GP_HYDRO_PUMP ||
                      gp.move == GP_AQUA_TAIL ? '~' :
                      gp.move == GP_CONFUSION || gp.move == GP_ZEN_HEADBUTT ? '*' : 'o';
        gp_ring(gp.ix, gp.iy, ringr, .030f, fade * 1.1f, mv->r, mv->g, mv->b, ringch);
        gp_ring(gp.ix, gp.iy, ringr * .62f, .022f, fade * .85f, mv->r2, mv->g2, mv->b2, '+');
        if (u < .35f) {
            float k = 1.f - u / .35f;
            gp_orb(gp.ix, gp.iy, .030f * k + .008f, t, k, mv, gp.move);
        }
        if (u < .82f) {
            int n = gp.move == GP_HYDRO_PUMP ? 16 : 10;
            for (int k = 0; k < n; k++) {
                float a = k * 2.399f + .4f;
                float reach = mv->impact * (.22f + .42f * u) * (k & 1 ? 1.f : .68f);
                float px = gp.ix + cosf(a) * (ringr + reach);
                float py = gp.iy + sinf(a) * (ringr + reach) * .86f;
                if (gp.move == GP_AQUA_TAIL)
                    py += .035f * u + .020f * (k & 2 ? 1.f : 0.f);
                char ch = '.';
                float cr = mv->r2, cg = mv->g2, cb = mv->b2;
                if (gp.move == GP_CONFUSION) {
                    ch = k & 1 ? '+' : 'x';
                } else if (gp.move == GP_ZEN_HEADBUTT) {
                    ch = k & 1 ? '*' : '+';
                    cr = .92f; cg = .96f; cb = 1.0f;
                } else if (gp.move == GP_AQUA_TAIL) {
                    ch = k & 1 ? '~' : '.';
                    cr = .62f; cg = .90f; cb = 1.0f;
                } else if (gp.move == GP_WATER_GUN) {
                    ch = k % 3 == 0 ? '*' : '.';
                } else {
                    ch = k % 3 == 0 ? '@' : k % 3 == 1 ? '*' : '.';
                }
                float pf = fade * (.45f + .55f * (1.f - u));
                gp_put(lg_i(px), lg_j(py), ch, sat(cr * pf + .08f), sat(cg * pf + .08f),
                       sat(cb * pf + .12f));
            }
        }
    }
}

static void gp_start_attack(void) {
    gp.attack = 1;
    gp.move = gp.moves % GP_MOVES;
    gp.moves++;
    gp.phase = 0.f;
    gp.charge = gp_move[gp.move].charge;
    gp.blife = 0.f;
    gp.trn = 0;
}

static void gp_update_attack(float dt) {
    if (gp.iage >= 0.f) {
        gp.iage += dt;
        if (gp.iage > .62f)
            gp.iage = -1.f;
    }
    if (gp.attack == 0) {
        if (gp.cooldown > 0.f) {
            gp.cooldown -= dt;
            if (gp.cooldown <= 0.f && ge.state == 0)
                gp_start_attack();
        }
        return;
    }
    float mx = gp_muzzle_x(), my = gp_muzzle_y();
    if (gp.attack == 1) {
        gp.phase += dt;
        gp.ox = mx, gp.oy = my;
        if (gp.phase < gp.charge)
            return;
        gp.attack = 2;
        gp.phase = 0.f;
        gp.blife = 0.f;
        gp.trn = 0;
        gp.bx = mx, gp.by = my;
        if (gp.move == GP_AQUA_TAIL) {
            gp.bvx = gp.bvy = 0.f;
        } else if (gp.move == GP_ZEN_HEADBUTT) {
            gp.bx = gp_head_x();
            gp.by = gp_head_y();
            float dx = lg_px - gp.bx, dy = lg_py - gp.by, l = hypotf(dx, dy) + 1e-4f;
            gp.bvx = dx / l * gp_move[gp.move].speed;
            gp.bvy = dy / l * gp_move[gp.move].speed;
        } else {
            float dx = lg_px - gp.bx, dy = lg_py - gp.by, l = hypotf(dx, dy) + 1e-4f;
            gp.bvx = dx / l * gp_move[gp.move].speed;
            gp.bvy = dy / l * gp_move[gp.move].speed;
        }
        return;
    }
    const GpMove *mv = &gp_move[gp.move];
    gp.phase += dt;
    gp.blife += dt;
    if (gp.move == GP_AQUA_TAIL) {
        float sx = GP_X - .235f * GP_SCALE, sy = GP_GROUND + (-.180f) * GP_SCALE;
        float dist = hypotf(lg_px - sx, lg_py - sy);
        float dur = fminf(.65f, fmaxf(.28f, dist / 2.2f));
        if (gp.blife >= dur) {
            gp.ix = lg_px, gp.iy = lg_py, gp.iage = 0.f;
            gp.attack = 0, gp.cooldown = -1.f;
        }
        return;
    }
    float dx = lg_px - gp.bx, dy = lg_py - gp.by, l = hypotf(dx, dy) + 1e-4f;
    float hk = 1.f - expf(-dt * (gp.move == GP_CONFUSION ? 3.2f : 4.8f));
    gp.bvx += (dx / l * mv->speed - gp.bvx) * hk;
    gp.bvy += (dy / l * mv->speed - gp.bvy) * hk;
    gp.bx += gp.bvx * dt, gp.by += gp.bvy * dt;
    if (gp.move == GP_WATER_GUN || gp.move == GP_HYDRO_PUMP) {
        float wob = (gp.move == GP_HYDRO_PUMP ? .012f : .006f) * sinf(gp.blife * 22.f);
        gp.by += wob * dt * 8.f;
    }
    if (gp.trn < 22)
        gp.trn++;
    for (int q = gp.trn - 1; q > 0; q--)
        gp.trx[q] = gp.trx[q - 1], gp.try_[q] = gp.try_[q - 1];
    gp.trx[0] = gp.bx, gp.try_[0] = gp.by;
    float hit = .088f;
    if (hypotf(lg_px - gp.bx, lg_py - gp.by) < hit || gp.blife > 1.6f) {
        gp.ix = lg_px, gp.iy = lg_py, gp.iage = 0.f;
        gp.attack = 0, gp.cooldown = -1.f;
    }
}

static void gengar_psyduck_scene(bool first) {
    gengar_scene(first);
    if (first || GW != gp.bw || GH != gp.bh) {
        gp.bw = GW, gp.bh = GH;
        float tx = fminf(fmaxf((lg_px - GP_X) / 1.5f, -1.f), 1.f);
        float ty = fminf(fmaxf((lg_py - (GP_GROUND - .50f * GP_SCALE)) / .62f, -1.f), 1.f);
        gp.lookx = tx, gp.looky = ty, gp.startle = 0.f;
        gp.attack = 0, gp.move = 0, gp.moves = 0, gp.prev_ge = 0;
        gp.phase = gp.charge = gp.blife = 0.f, gp.cooldown = -1.f;
        gp.iage = -1.f, gp.trn = 0, gp.bx = gp.by = gp.ix = gp.iy = 0.f;
    }
    float dt = ge_last_dt;
    if (dt < 0.f)
        dt = 0.f;
    float tx = fminf(fmaxf((lg_px - GP_X) / 1.5f, -1.f), 1.f);
    float ty = fminf(fmaxf((lg_py - (GP_GROUND - .50f * GP_SCALE)) / .62f, -1.f), 1.f);
    float k = dt > 1e-5f ? 1.f - expf(-dt * 7.f) : 1.f;
    gp.lookx += (tx - gp.lookx) * k;
    gp.looky += (ty - gp.looky) * k;
    /* Counterattack once Gengar's move ends. */
    if (gp.prev_ge == 2 && ge.state == 0 && gp.attack == 0 && gp.cooldown <= 0.f)
        gp.cooldown = .68f;
    gp.prev_ge = ge.state;
    gp_update_attack(dt);
    float target = gp.attack ? 0.f : ge.state == 2 ? .95f : ge.state == 1 ? .60f : ge.iage >= 0.f ? 1.f : 0.f;
    float ks = dt > 1e-5f ? 1.f - expf(-dt * 4.5f) : 1.f;
    gp.startle += (target - gp.startle) * ks;
    gp.startle = sat(gp.startle);
    gp_draw(lg_time);
    gp_draw_attack(lg_time);
}
