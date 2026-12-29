/* Gengar: a ghost that circles the pointer and fires Shadow Ball at it.
 * Everything is drawn in ASCII cells: no image is loaded at runtime. */

#define GE_TAU 6.283185307f

typedef struct {
    float x, y, px, py, orbit;
    int state; /* 0 float, 1 charge, 2 shadow ball in flight */
    float phase, cooldown;
    float ox, oy; /* shadow ball held between the paws */
    float bx, by, bvx, bvy, blife;
    float trx[22], try_[22];
    int trn;
    float ix, iy, iage;
    unsigned seed;
} GeState;

static GeState ge;
static float *ge_bg;
static int ge_bgw, ge_bgh;

static float ge_randf(unsigned *s) {
    *s = *s * 1664525u + 1013904223u;
    return ((*s >> 8) & 0xffff) / 65535.f;
}

static void ge_put(int i, int j, char ch, float r, float g, float b) {
    if ((unsigned)i < (unsigned)GW && (unsigned)j < (unsigned)GH)
        cell(i, j, ch, r, g, b);
}

/* Signed distance to a triangle: negative inside, positive outside. */
static float ge_tri(float u, float v, float ax, float ay, float bx, float by, float cx, float cy) {
    float area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    if (area < 0.f) {
        float tx = bx, ty = by;
        bx = cx, by = cy, cx = tx, cy = ty;
    }
    float s0 = (bx - ax) * (v - ay) - (by - ay) * (u - ax);
    float s1 = (cx - bx) * (v - by) - (cy - by) * (u - bx);
    float s2 = (ax - cx) * (v - cy) - (ay - cy) * (u - cx);
    float d0 = s0 / fmaxf(hypotf(bx - ax, by - ay), 1e-5f);
    float d1 = s1 / fmaxf(hypotf(cx - bx, cy - by), 1e-5f);
    float d2 = s2 / fmaxf(hypotf(ax - cx, ay - cy), 1e-5f);
    return -fminf(d0, fminf(d1, d2));
}

static void ge_bake_bg(void) {
    size_t n = (size_t)GW * GH;
    free(ge_bg);
    if (!(ge_bg = malloc(n * sizeof *ge_bg)))
        exit(1);
    ge_bgw = GW, ge_bgh = GH;
    float side = PW / (float)PH;
    for (int j = 0; j < GH; j++) {
        float y = lg_y(j);
        for (int i = 0; i < GW; i++) {
            float x = lg_x(i);
            float q = fbm((x + side) * 1.12f + 4.7f, y * 1.12f + 1.9f);
            float r = fbm((x + side) * 2.15f + 11.3f, y * 2.15f + 7.7f);
            float v = sat((.62f * q + .38f * r - .30f) / .44f);
            ge_bg[j * GW + i] = v;
        }
    }
}

static void ge_update(float dt) {
    float t = lg_time, side = PW / (float)PH;
    float k = 1.f - expf(-dt * 5.2f);
    if (ge.state == 2)
        k *= .12f; /* hangs back while the Shadow Ball flies */
    float rx = ge.state >= 1 ? .68f : .54f;
    float ry = ge.state >= 1 ? .60f : .46f;
    float ang = t * .80f;
    float wob = 1.f + .07f * sinf(t * 1.7f);
    float txp = lg_px + cosf(ang) * rx * wob;
    float typ = lg_py + sinf(ang) * ry * wob + .022f * sinf(t * 2.6f);
    float xmax = side - .38f, ymax = 1.f - .42f;
    if (xmax < .36f)
        xmax = .36f;
    if (ymax < .36f)
        ymax = .36f;
    txp = fminf(fmaxf(txp, -xmax), xmax);
    typ = fminf(fmaxf(typ, -ymax), ymax);
    ge.px = ge.x, ge.py = ge.y;
    ge.x += (txp - ge.x) * k;
    ge.y += (typ - ge.y) * k;
    if (ge.state == 0) {
        if (ge.iage >= 0.f) {
            ge.iage += dt;
            if (ge.iage > .72f)
                ge.iage = -1.f;
        }
        ge.cooldown -= dt;
        if (ge.cooldown <= 0.f) {
            ge.state = 1, ge.phase = 0.f;
        }
    } else if (ge.state == 1) {
        ge.phase += dt;
        float charge = sat(ge.phase);
        float a = atan2f(lg_py - ge.y, lg_px - ge.x);
        float dist = .37f + .04f * charge;
        ge.ox = ge.x + cosf(a) * dist;
        ge.oy = ge.y + sinf(a) * dist - .015f;
        if (ge.phase >= 1.f) {
            ge.state = 2, ge.phase = 0.f, ge.blife = 0.f, ge.trn = 0;
            ge.bx = ge.ox, ge.by = ge.oy;
            float dx = lg_px - ge.bx, dy = lg_py - ge.by, l = hypotf(dx, dy) + 1e-4f;
            ge.bvx = dx / l * .72f, ge.bvy = dy / l * .72f;
        }
    } else {
        ge.phase += dt, ge.blife += dt;
        float dx = lg_px - ge.bx, dy = lg_py - ge.by, l = hypotf(dx, dy) + 1e-4f;
        float hk = 1.f - expf(-dt * 4.2f);
        ge.bvx += (dx / l * .72f - ge.bvx) * hk;
        ge.bvy += (dy / l * .72f - ge.bvy) * hk;
        ge.bx += ge.bvx * dt, ge.by += ge.bvy * dt;
        if (ge.trn < 22)
            ge.trn++;
        for (int q = ge.trn - 1; q > 0; q--)
            ge.trx[q] = ge.trx[q - 1], ge.try_[q] = ge.try_[q - 1];
        ge.trx[0] = ge.bx, ge.try_[0] = ge.by;
        float hx = lg_px - ge.bx, hy = lg_py - ge.by;
        if (hypotf(hx, hy) < .07f || ge.blife > 2.8f) {
            ge.ix = lg_px, ge.iy = lg_py, ge.iage = 0.f;
            ge.state = 0;
            ge.cooldown = 3.2f + 3.0f * ge_randf(&ge.seed);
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
        float a = (.42f + .28f * rand1((uint32_t)k + 90)) * tw;
        ge_put(lg_i(sx), lg_j(sy), ch, .58f * a + .12f, .48f * a + .10f, .92f * a + .14f);
    }
}

static void ge_draw_embers(float t) {
    float side = PW / (float)PH;
    for (int k = 0; k < 24; k++) {
        float speed = .012f + .028f * rand1((uint32_t)k + 44);
        float span = 2.f * side + .4f;
        float x = fmodf(rand1((uint32_t)k + 7) * span + t * speed * (k & 1 ? 1.f : -.7f), span) - side - .1f;
        float y = .18f + .80f * rand1((uint32_t)k + 21) + .05f * sinf(t * (.5f + rand1((uint32_t)k + 3)) + k);
        float a = .30f + .30f * sat(sinf(t * 1.1f + k * 1.9f));
        ge_put(lg_i(x), lg_j(y), k & 1 ? '~' : '.', .36f * a, .11f * a, .72f * a);
    }
}

static void ge_draw_trail(float t) {
    for (int q = 1; q < ge.trn; q++) {
        float f = 1.f - q / (float)ge.trn;
        float wobx = sinf(q * .85f - t * 9.f) * (.010f + .022f * f);
        float woby = cosf(q * 1.3f + t * 7.f) * (.010f + .018f * f);
        int i = lg_i(ge.trx[q] + wobx), j = lg_j(ge.try_[q] + woby);
        float a = .18f + .62f * f;
        char ch = q < 6 ? '*' : q < 13 ? '~' : '.';
        ge_put(i, j, ch, .72f * a + .08f, .24f * a + .03f, 1.15f * a + .10f);
        if (q < 11 && (q & 1))
            ge_put(i + 1, j + (q & 2 ? 1 : -1), ':', .45f * a + .04f, .13f * a, .85f * a + .06f);
    }
}

static void ge_draw_orb(float cx, float cy, float radius, float t, float power) {
    if (radius < .012f)
        return;
    int i0 = MAX(0, lg_i(cx - radius * 1.6f)), i1 = MIN(GW - 1, lg_i(cx + radius * 1.6f));
    int j0 = MAX(0, lg_j(cy - radius * 1.6f)), j1 = MIN(GH - 1, lg_j(cy + radius * 1.6f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float dx = lg_x(i) - cx, dy = lg_y(j) - cy;
            float q = hypotf(dx, dy) / radius;
            if (q > 1.55f)
                continue;
            float ang = atan2f(dy, dx);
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

static void ge_draw_charge(float t, float charge) {
    for (int k = 0; k < 16; k++) {
        float life = fmodf(t * .95f + k * .173f, 1.f);
        float a = k * 2.399f + t * 2.0f + life * 3.0f;
        float rad = .30f * (1.f - life) + .035f;
        float px = ge.ox + cosf(a) * rad;
        float py = ge.oy + sinf(a) * rad * .85f;
        float b = (1.f - life) * (.35f + .65f * charge);
        ge_put(lg_i(px), lg_j(py), life < .5f ? '*' : '.', .78f * b + .08f, .30f * b + .03f,
               1.22f * b + .10f);
    }
}

/* Signed distance to a capsule (a rounded segment). */
static float ge_capsule(float px, float py, float ax, float ay, float bx, float by, float r) {
    float bax = bx - ax, bay = by - ay;
    float h = sat(((px - ax) * bax + (py - ay) * bay) / (bax * bax + bay * bay + 1e-8f));
    return hypotf(px - ax - bax * h, py - ay - bay * h) - r;
}

/* Gengar, front view: a round body, two big pointed ears, a crown tuft, two back
 * spikes per side, red slanted eyes, a wide four-tooth grin, short arms with three
 * fingers and stubby feet with three toes. World units, y down. */
static void ge_draw_sprite(float t, int charging, float charge, float orbx, float orby) {
    float gx = ge.x, gy = ge.y;
    float tx = ge.state == 2 ? ge.bx : lg_px, ty = ge.state == 2 ? ge.by : lg_py;
    float gax = tx - gx, gay = ty - gy;
    float lookx = fminf(fmaxf(gax * 1.2f, -1.f), 1.f);
    float looky = fminf(fmaxf(gay * 1.2f, -1.f), 1.f);
    float open = charging ? .45f + .55f * charge : ge.state == 2 ? .55f : 0.f;
    float lift = charging ? .45f + .55f * charge : ge.state == 2 ? .40f : 0.f;
    int j0 = MAX(0, lg_j(gy - .37f)), j1 = MIN(GH - 1, lg_j(gy + .40f));
    int i0 = MAX(0, lg_i(gx - .36f)), i1 = MIN(GW - 1, lg_i(gx + .36f));
    const float lx = -.30f, ly = -.40f, lz = .86f;
    float tw = .005f * sinf(t * 1.8f); /* ear tips breathe a little */
    /* Arm frame: a stubby limb that lifts while charging, three pointed fingers. */
    float th = .28f - 1.05f * lift;
    float arm_sx = .165f, arm_sy = .062f;
    float hand_x = arm_sx + .115f * cosf(th), hand_y = arm_sy + .115f * sinf(th);
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float x = lg_x(i), y = lg_y(j);
            float u = x - gx, v = y - gy;
            float au = fabsf(u);
            float side = u < 0.f ? -1.f : 1.f;
            /* One round body: narrow dome at the head, full cheeks and belly. */
            float dbody = smin(ell(u, v - .073f, 0.f, .198f, .228f, 1.f),
                               ell(u, v - .130f, 0.f, .207f, .172f, 1.f), .060f);
            /* Big pointed ears leaning out from the top of the head. */
            float dear = ge_tri(au, v, .048f, -.158f, .165f, -.055f, .238f + tw, -.332f - tw);
            float dinner = ge_tri(au, v, .100f, -.162f, .148f, -.126f, .204f + tw, -.274f - tw);
            /* Crown tuft: a tall middle spike and shorter sides between the ears. */
            float dcrown = fminf(ge_tri(u, v, -.045f, -.150f, .045f, -.150f, .000f, -.234f),
                                ge_tri(au, v, .036f, -.148f, .098f, -.118f, .086f, -.206f));
            /* Two small back spikes per side, behind the shoulders and the hips. */
            float dback = fminf(ge_tri(au, v, .148f, -.088f, .178f, -.020f, .252f, -.060f),
                                ge_tri(au, v, .186f, .132f, .188f, .204f, .254f, .182f));
            /* Short arms with three points on each hand. */
            float darm = ge_capsule(au, v, arm_sx, arm_sy, hand_x, hand_y, .040f);
            float dfing = 1.f;
            for (int k = -1; k <= 1; k++) {
                float a = th + k * .66f;
                float bx1 = hand_x + .036f * cosf(a - .24f), by1 = hand_y + .036f * sinf(a - .24f);
                float bx2 = hand_x + .036f * cosf(a + .24f), by2 = hand_y + .036f * sinf(a + .24f);
                dfing = fminf(dfing, ge_tri(au, v, bx1, by1, bx2, by2,
                                            hand_x + .074f * cosf(a), hand_y + .074f * sinf(a)));
            }
            float dhand = smin(darm, dfing, .010f);
            /* Stubby feet with three small toes. */
            float foot_sw = .004f * sinf(t * 2.1f + (u < 0.f ? 0.f : 1.4f));
            float fx = .112f, fy = .320f + foot_sw;
            float dleg = smin(ell(au - .094f, v - .282f - foot_sw, 0.f, .048f, .038f, 1.f),
                              ell(au - fx, v - fy, 0.f, .052f, .034f, 1.f), .018f);
            float dtoe = 1.f;
            for (int k = -1; k <= 1; k++) {
                float a = 1.02f + k * .44f;
                float bx1 = fx + .036f * cosf(a - .25f), by1 = fy + .036f * sinf(a - .25f);
                float bx2 = fx + .036f * cosf(a + .25f), by2 = fy + .036f * sinf(a + .25f);
                dtoe = fminf(dtoe, ge_tri(au, v, bx1, by1, bx2, by2,
                                          fx + .070f * cosf(a), fy + .070f * sinf(a)));
            }
            float dfoot = smin(dleg, dtoe, .008f);
            float dhead = smin(dbody, smin(dear, dcrown, .014f), .020f);
            float dmin = fminf(fminf(dhead, dback), fminf(dhand, dfoot));
            if (dmin >= 0.f)
                continue;
            /* ---- Face ---- */
            /* Tall slanted eyes: outer corner high, inner corner low, red-orange. */
            float ex = au - .074f, ey = v + .014f;
            float qe = (ex * ex) / (.034f * .034f) + (ey * ey) / (.054f * .054f);
            float lid = -.008f - .95f * ex;
            if (qe < 1.f && ey > lid) {
                float px = ex + .005f - side * lookx * .010f;
                float py = ey + .004f - looky * .012f;
                if ((px * px) / (.008f * .008f) + (py * py) / (.026f * .026f) < 1.f) {
                    float hx = px - .004f, hy = py - .015f;
                    if (hx * hx + hy * hy < .000080f)
                        ge_put(i, j, '*', .98f, .95f, .92f);
                    else
                        ge_put(i, j, ' ', .02f, .01f, .03f);
                    continue;
                }
                float glow = .90f + .20f * (charging ? charge : ge.state == 2 ? .60f : 0.f);
                float core = sat(1.f - qe * .55f);
                char ch = qe < .52f ? '@' : qe < .82f ? 'O' : 'o';
                ge_put(i, j, ch, (.98f + .02f * core) * glow, (.26f + .26f * core) * glow,
                       (.20f + .16f * core) * glow);
                continue;
            }
            /* Thin dark rim around the eyes. */
            float qo = (ex * ex) / (.044f * .044f) + (ey * ey) / (.066f * .066f);
            if (qo < 1.f && ey > lid - .016f && dbody < 0.f) {
                ge_put(i, j, ':', .075f, .045f, .130f);
                continue;
            }
            /* Wide grin: four big teeth in a dark frame, curving up at the corners. */
            float q = u / .134f;
            if (fabsf(q) < 1.f) {
                float curve = sqrtf(fmaxf(0.f, 1.f - q * q));
                float topy = .068f - .032f * q * q;
                float boty = .036f + .134f * curve;
                if (v > topy && v < boty) {
                    float t01 = (v - topy) / fmaxf(boty - topy, 1e-4f);
                    float seams = fminf(fabsf(q), fminf(fabsf(q - .5f), fabsf(q + .5f)));
                    if (t01 < .14f || t01 > .86f - .42f * open) {
                        ge_put(i, j, 'M', .065f, .038f, .115f);
                    } else if (seams < .060f) {
                        ge_put(i, j, 'M', .070f, .040f, .125f);
                    } else {
                        float wet = sat((t01 - (.48f - .34f * open)) * 4.5f);
                        float r = mixf(.93f, .76f, wet), g = mixf(.94f, .80f, wet);
                        float edge = 1.f - sat((seams - .060f) / .10f) * .18f;
                        char ch = seams < .17f ? '8' : wet > .55f ? 'M' : '@';
                        ge_put(i, j, ch, r * edge, g * edge, mixf(1.f, .95f, wet));
                    }
                    continue;
                }
                /* Dark outline hugging the grin. */
                if (v > topy - .012f && v < boty + .012f && au < .144f) {
                    ge_put(i, j, 'M', .065f, .038f, .115f);
                    continue;
                }
            }
            /* Inner ear: a darker hollow. */
            if (dinner < 0.f && dear < 0.f) {
                float k = sat(.50f - v * .9f);
                ge_put(i, j, k > .44f ? 'x' : ':', .20f, .13f, .36f);
                continue;
            }
            /* ---- Purple skin, shaded as a round body ---- */
            float nx = u / .225f, ny = (v - .070f) / .255f;
            float rr = nx * nx + ny * ny;
            if (rr > .92f) {
                float inv = .96f / sqrtf(rr);
                nx *= inv, ny *= inv, rr = nx * nx + ny * ny;
            }
            float nz = sqrtf(fmaxf(0.f, 1.f - rr));
            float diff = sat(nx * lx + ny * ly + nz * lz);
            diff = sat(diff + .12f * sat(ny + .2f));
            float shade = .56f + .44f * diff;
            float edge = -dmin;
            float rim = sat(1.f - nz);
            rim = rim * rim * (.30f + .70f * sat(nx * .55f - ny * .50f + .25f));
            rim = fmaxf(rim, .62f * sat(1.f - edge * 80.f) * sat(.35f + .65f * (nx * .40f - ny * .60f + .25f)));
            float cr = mixf(.36f, .78f, shade), cg = mixf(.28f, .69f, shade), cb = mixf(.58f, 1.f, shade);
            cr += .18f * rim, cg += .13f * rim, cb += .26f * rim;
            bool on_back = dback < 0.f && dbody >= 0.f && dhead >= 0.f && dhand >= 0.f && dfoot >= 0.f;
            if (on_back)
                cr *= .80f, cg *= .76f, cb *= .88f;
            if (dfoot < 0.f && dbody >= 0.f)
                cr *= 1.08f, cg *= 1.06f, cb *= 1.05f;
            /* Seams where the arms and the legs leave the body. */
            if (dbody < 0.f && ((darm > -.012f && darm < .004f) || (dleg > -.012f && dleg < .004f)))
                cr *= .60f, cg *= .57f, cb *= .68f;
            if (charging || ge.state == 2) {
                float odx = x - orbx, ody = y - orby;
                float add = (charging ? charge * .55f : .50f) / (1.f + (odx * odx + ody * ody) * 45.f);
                cr += add * 1.1f, cg += add * .45f, cb += add * 1.4f;
            }
            static const char body_chars[] = "@M8&%#*x+=-:.";
            int idx = (int)((1.f - sat(shade + .10f * rim)) * 11.99f + (grain[j * GW + i] - .5f) * .7f);
            idx = idx < 0 ? 0 : idx > 11 ? 11 : idx;
            float pulse = .96f + .04f * sinf(t * 2.2f);
            ge_put(i, j, body_chars[idx], cr * pulse, cg * pulse, cb * pulse);
        }
}

static void ge_draw_impact(float t) {
    if (ge.iage < 0.f)
        return;
    float u = sat(ge.iage / .72f), fade = 1.f - u;
    float ringr = .04f + .50f * (1.f - sq(1.f - u));
    float thick = .026f + .020f * fade;
    int i0 = MAX(0, lg_i(ge.ix - ringr - thick - .08f)), i1 = MIN(GW - 1, lg_i(ge.ix + ringr + thick + .08f));
    int j0 = MAX(0, lg_j(ge.iy - ringr - thick - .08f)), j1 = MIN(GH - 1, lg_j(ge.iy + ringr + thick + .08f));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++) {
            float dx = lg_x(i) - ge.ix, dy = lg_y(j) - ge.iy;
            float d = hypotf(dx, dy), q = (d - ringr) / thick;
            if (fabsf(q) < 1.f) {
                float a = (1.f - fabsf(q)) * fade;
                char ch = q < -.25f ? '@' : q < .15f ? 'O' : q < .55f ? '*' : '.';
                float hi = .65f + .35f * sat(sinf(atan2f(dy, dx) * 7.f - t * 6.f));
                ge_put(i, j, ch, (.95f * a + .12f) * hi, (.55f * a + .10f) * hi, 1.0f * a + .06f);
            }
        }
    if (u < .42f) {
        float fr = .16f * (1.f - u / .42f);
        for (int j = MAX(0, lg_j(ge.iy - fr)); j <= MIN(GH - 1, lg_j(ge.iy + fr)); j++)
            for (int i = MAX(0, lg_i(ge.ix - fr)); i <= MIN(GW - 1, lg_i(ge.ix + fr)); i++) {
                float d = hypotf(lg_x(i) - ge.ix, lg_y(j) - ge.iy);
                if (d < fr) {
                    float a = 1.f - d / fr;
                    ge_put(i, j, a > .55f ? '@' : a > .25f ? '*' : '.', .96f, .66f + .32f * a, 1.0f);
                }
            }
    }
    for (int k = 0; k < 26; k++) {
        float a = k * 2.399f + .6f;
        float sp = .25f + .75f * rand1((uint32_t)k * 13 + 5);
        float rr = .06f + sp * .46f * (1.f - sq(1.f - u));
        float px = ge.ix + cosf(a) * rr;
        float py = ge.iy + sinf(a) * rr * .9f + .04f * u * u;
        float fa = fade * (.35f + .65f * rand1((uint32_t)k + 9));
        ge_put(lg_i(px), lg_j(py), k % 3 == 0 ? '*' : k % 3 == 1 ? '+' : '.', .90f * fa + .08f,
               .44f * fa + .04f, 1.05f * fa + .08f);
    }
}

static void ge_draw_reticle(float t) {
    if (ge.state != 1 && ge.state != 2)
        return;
    float rad = .085f + .012f * sinf(t * 5.f);
    for (int k = 0; k < 8; k++) {
        float a = k * GE_TAU / 8.f + t * .4f;
        ge_put(lg_i(lg_px + cosf(a) * rad), lg_j(lg_py + sinf(a) * rad), k & 1 ? '.' : '+',
               .55f, .32f, .95f);
    }
}

static void gengar_scene(bool first) {
    float dt = lg_clock(first);
    pace = 33000;
    if (first || GW != ge_bgw || GH != ge_bgh || !ge_bg) {
        ge_bake_bg();
        ge.seed = 0x9e3779b9u;
        float side = PW / (float)PH;
        ge.x = fminf(fmaxf(lg_px + .40f, -side + .36f), side - .36f);
        ge.y = fminf(fmaxf(lg_py - .10f, -.64f), .64f);
        ge.px = ge.x, ge.py = ge.y;
        ge.state = 0, ge.phase = 0.f, ge.cooldown = 1.4f, ge.iage = -1.f, ge.trn = 0;
        ge.ox = ge.x, ge.oy = ge.y;
        ge.bx = ge.x, ge.by = ge.y, ge.bvx = ge.bvy = 0.f, ge.blife = 0.f;
        ge.ix = ge.iy = 0.f;
    }
    if (dt > .06f)
        dt = .06f;
    ge_update(dt);
    float t = lg_time;
    float charge = ge.state == 1 ? sat(ge.phase) : 0.f;
    int orb_on = ge.state == 1 || ge.state == 2;
    float orbx = ge.state == 1 ? ge.ox : ge.bx;
    float orby = ge.state == 1 ? ge.oy : ge.by;
    float orbr = ge.state == 1 ? .025f + .065f * charge : .090f;
    float orbpower = ge.state == 1 ? .25f + .75f * charge : 1.f;
    float side = PW / (float)PH;
    float moonx = side * .72f, moony = -.76f, moonr = .195f;

    for (int j = 0; j < GH; j++) {
        float y = lg_y(j);
        for (int i = 0; i < GW; i++) {
            float x = lg_x(i);
            int k = j * GW + i;
            float fog = ge_bg[k];
            float low = sat((y + .35f) / 1.35f);
            low = low * low * (3.f - 2.f * low);
            float r = .030f + .10f * fog + .028f * low;
            float g = .010f + .032f * fog + .010f * low;
            float b = .075f + .26f * fog + .12f * low;
            float dens = .020f + .20f * fog + .11f * low;
            float mdx = x - moonx, mdy = y - moony, md = hypotf(mdx, mdy);
            if (md < moonr + .05f) {
                float edge = sat((moonr - md) / .045f);
                float crater = noise(x * 17.f + 3.f, y * 17.f + 8.f);
                float shade = edge * (.55f + .35f * crater) * (.92f + .08f * sinf(t * .6f));
                float w = sat(edge * 1.1f);
                r = mixf(r, .56f * shade, w);
                g = mixf(g, .45f * shade, w);
                b = mixf(b, .84f * shade, w);
                dens = mixf(dens, .14f + .22f * shade + .05f * crater, w);
            } else if (md < moonr + .45f) {
                float halo = .30f * expf(-(md - moonr) * 7.5f);
                r += halo * .16f, g += halo * .10f, b += halo * .45f, dens += halo * .22f;
            }
            {
                float dx = x - ge.x, dy = y - ge.y, d2 = dx * dx + dy * dy;
                if (d2 < 1.4f) {
                    float a = .22f / (1.f + d2 * 18.f);
                    r += a * 1.1f, g += a * .25f, b += a * 1.9f, dens += a * .9f;
                }
            }
            if (orb_on && (ge.state == 2 || charge > .10f)) {
                float dx = x - orbx, dy = y - orby, d2 = dx * dx + dy * dy;
                float rad = orbr * 2.0f;
                if (fabsf(dx) < rad && fabsf(dy) < rad && d2 < rad * rad) {
                    float a = (ge.state == 1 ? .35f + .50f * charge : .85f) / (1.f + d2 * 28.f);
                    r += a * 1.25f, g += a * .40f, b += a * 2.0f, dens += a * 1.3f;
                }
            }
            if (ge.iage >= 0.f) {
                float dx = x - ge.ix, dy = y - ge.iy;
                if (fabsf(dx) < .80f && fabsf(dy) < .80f) {
                    float u = sat(ge.iage / .68f), fade = 1.f - u;
                    float d = hypotf(dx, dy);
                    float ringr = .04f + .50f * (1.f - sq(1.f - u));
                    float ring = expf(-sq((d - ringr) / .040f)) * fade;
                    float core = expf(-sq(d / fmaxf(.03f, .15f * (1.f - .7f * u)))) * fade * fade;
                    float a = ring * 1.35f + core * 1.35f;
                    r += a * 1.4f, g += a * .72f, b += a * 1.9f, dens += a * 1.3f;
                }
            }
            {
                float dx = x - lg_px, dy = y - lg_py, d2 = dx * dx + dy * dy;
                if (d2 < .25f) {
                    float a = .06f / (1.f + d2 * 150.f);
                    r += a * .8f, g += a * .35f, b += a * 1.3f, dens += a * .7f;
                }
            }
            cell(i, j, shade(sat(dens), grain[k]), sat(r), sat(g), sat(b));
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
    if (orb_on && (ge.state == 2 || charge > .10f))
        ge_draw_orb(orbx, orby, orbr, t, orbpower);
    ge_draw_impact(t);
}
