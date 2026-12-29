/* Movie-accurate T-800 chrome endoskeleton with forward-tilted "eagle gaze" head in roaring flames.
 * High-resolution 420x420 baked anatomical chrome heightmap + fast zero-powf hot loop for smooth 60 FPS. */

#define TM_W 420
#define TM_H 420

typedef struct {
    float z, nx, ny;
    float ao, chrome_var;
    unsigned char mat; /* 0=empty, 1=chrome, 2=socket, 3=nose, 4=teeth, 5=piston, 6=cavity/vent, 7=seam, 8=hose */
} TmCell;

static TmCell *tm_map;

static float tm_bump(float x, float y, float a, float b) {
    return expf(-sq(x / a) - sq(y / b));
}

static float tm_seg(float x, float y, float ax, float ay, float bx, float by, float *t_out) {
    float dx = bx - ax, dy = by - ay;
    float t = sat(((x - ax) * dx + (y - ay) * dy) / fmaxf(dx * dx + dy * dy, 1e-6f));
    if (t_out)
        *t_out = t;
    return hypotf(x - (ax + dx * t), y - (ay + dy * t));
}

/* Fast integer-power approximations to avoid costly libm powf() in the per-cell loop. */
static inline float tm_p2(float x) { return x * x; }
static inline float tm_p4(float x) { float x2 = x * x; return x2 * x2; }
static inline float tm_p8(float x) { float x2 = x * x, x4 = x2 * x2; return x4 * x4; }

/* Deep angular orbital socket tucked sharply under the overhanging V-brow (eagle gaze). */
static float tm_socket_sd(float a, float v) {
    float x = a - .215f;
    float y = v + .055f;
    float top = -(y + .095f - .26f * (x + .10f));
    float bot = (y - .095f + .10f * (x - .04f));
    float inn = -(x + .125f) - .24f * y;
    float out = (x - .145f) + .26f * y;
    return fmaxf(fmaxf(top, bot), fmaxf(inn, out)) - .014f;
}

/* Anatomical T-800 heightfield with forward-tilted eagle-gaze proportions (u in [-1.1,1.1], v in [-1.05,1.05]). */
static float tm_height(float u, float v, unsigned char *mat_out, float *ao_out) {
    float a = fabsf(u);
    unsigned char mat = 0;
    float z = -.30f;
    float ao = 1.0f;

    /* --- 1. Tall, sleek forward-tilted T-800 skull silhouette R(v) --- */
    float R = 0;
    if (v >= -.92f && v <= .66f) {
        if (v < -.24f) {
            float t = (v + .24f) / -.68f;
            R = .47f * powf(fmaxf(0, 1 - t * t), .46f);
        } else if (v < .10f) {
            float t = (v + .24f) / .34f;
            R = .47f + .032f * sinf(t * 3.14159f) - .022f * tm_bump(v + .16f, 0, .07f, 1);
        } else {
            float t = (v - .10f) / .56f;
            R = .48f * (1 - .62f * step3(.02f, .95f, t)) * sqrtf(fmaxf(0, 1 - powf(sat(t), 3.6f)));
            R -= .055f * tm_bump(v - .24f, 0, .095f, 1);
        }
    }

    if (R > .02f && a < R) {
        mat = 1;
        z = .58f * powf(fmaxf(0, 1 - sq(a / R)), .44f);
        z += .12f * sat((-.10f - v) / .75f) - .07f * sat((v - .25f) / .45f);

        /* Recessed U-shaped central forehead depression */
        float scoop = tm_bump(u, v + .42f, .135f, .155f);
        z -= .11f * scoop;
        ao *= (1 - .28f * scoop);

        /* Circular CPU port hatch on upper-left cranium */
        float cpu_r = hypotf((u + .185f) / .105f, (v + .68f) / .078f);
        if (cpu_r < 1.15f) {
            if (fabsf(cpu_r - .96f) < .11f) {
                z -= .038f;
                mat = 7;
            } else if (cpu_r < .85f) {
                z += .022f;
            }
        }

        /* Cranium panel seams */
        if (mat == 1) {
            if (fabsf(u - .015f) < .009f && v < -.56f && v > -.90f) {
                z -= .030f;
                mat = 7;
            } else if (fabsf(v + .55f) < .009f && u > -.08f && u < .28f) {
                z -= .026f;
                mat = 7;
            } else if (fabsf(a - (.38f - .06f * sat((v + .70f) / .45f))) < .010f && v < -.18f && v > -.78f) {
                z -= .032f;
                mat = 7;
            }
        }

        /* Heavy overhanging V-angled brow ridge (eagle-gaze scowl) */
        float brow_y = -.215f + .088f * cosf(sat(a / .42f) * 3.14159f);
        float brow_ridge = expf(-sq((v - brow_y) / .048f)) * sat((.46f - a) * 7);
        z += .21f * brow_ridge;
        z -= .08f * expf(-sq((v - (brow_y + .055f)) / .028f)) * sat((.42f - a) * 7);

        /* Sculpted zygomatic cheekbones & lower orbital chrome rim */
        z += .16f * tm_bump(a - .35f, v - .06f, .115f, .078f);
        z += .10f * tm_bump(a - .20f, v - .08f, .12f, .042f);

        /* Narrow chrome nasal bridge */
        z += .16f * expf(-sq(u / .048f)) * step3(-.20f, -.05f, v) * step3(.18f, .09f, v);

        /* Sculpted dental arch & contoured chin plate */
        z += .08f * tm_bump(u, v - .28f, .21f, .085f);
        z += .12f * tm_bump(u, v - .56f, .16f, .085f);
        z += .07f * tm_bump(a - .20f, v - .48f, .085f, .10f);

        /* Hollow cheek cavity */
        float cav = tm_bump(a - .29f, v - .26f, .092f, .115f);
        z -= .28f * cav;
        if (cav > .38f) {
            mat = 6;
            ao *= .35f;
        }

        /* 3 chin/jaw mechanical vents */
        float vc = hypotf(u / .052f, (v - .50f) / .085f);
        float vs = hypotf((a - .145f) / .048f, (v - .47f) / .082f);
        if (vc < 1.1f) {
            z -= .22f * expf(-sq(vc / .82f));
            if (vc < .84f) {
                mat = 6;
                ao *= .28f;
            }
        }
        if (vs < 1.1f) {
            z -= .22f * expf(-sq(vs / .82f));
            if (vs < .84f) {
                mat = 6;
                ao *= .28f;
            }
        }

        /* Deep jet-black angular orbital sockets */
        float sd = tm_socket_sd(a, v);
        if (sd < .048f) {
            z += .065f * expf(-sq((sd - .018f) / .018f));
            if (sd < .006f) {
                float t = sat((.006f - sd) / .055f);
                z -= .50f * t;
                mat = 2;
                ao *= (1 - .75f * t);
            }
        }

        /* Sharp inverted-V mechanical nasal aperture */
        float nw = .020f + .055f * sat((v - .04f) / .16f);
        float nose_r = hypotf(u / nw, (v - .135f) / .095f);
        if (nose_r < 1.2f) {
            z -= .38f * expf(-sq(nose_r / .84f));
            if (nose_r < .95f) {
                mat = 3;
                ao *= .22f;
            }
        }

        /* Compact realistic curved metallic teeth */
        float smile = v - .048f * sq(a / .21f);
        if (a < .215f && smile > .245f && smile < .405f && mat != 3) {
            mat = 4;
            z += .045f * cosf(u / .215f * 1.4f);
        }
    }

    /* --- 2. Twin Diagonal Cheek Hydraulic Pistons --- */
    {
        float tp = 0;
        float d1 = tm_seg(a, v, .21f, .52f, .33f, .19f, &tp);
        if (d1 < .030f) {
            float pz = .44f + .10f * sqrtf(fmaxf(0, 1 - sq(d1 / .030f)));
            if (tp > .48f)
                pz += .022f;
            if (pz > z || mat == 6) {
                z = fmaxf(z, pz);
                mat = 5;
                ao = 1.0f;
            }
        }
    }

    /* --- 3. Braided Ribbed Hydraulic Cables framing the neck --- */
    {
        float cx = .44f + .06f * sinf(sat((v - .05f) / .95f) * 2.4f);
        if (v > .04f && v < 1.02f && fabsf(a - cx) < .030f) {
            float hz = .34f + .08f * sqrtf(fmaxf(0, 1 - sq((a - cx) / .030f)));
            if (hz > z) {
                z = hz;
                mat = 8;
                ao = .95f;
            }
        }
    }

    /* --- 4. Armored Neck Spine & Diagonal Shoulder Hydraulic Cylinders --- */
    if (v > .52f) {
        float sw = .22f + .05f * sat((v - .58f) / .45f);
        if (a < sw) {
            float rib = .034f * sinf(v * 52);
            float sz = .30f * sqrtf(fmaxf(0, 1 - sq(a / sw))) + rib;
            if (sz > z) {
                z = sz;
                mat = 5;
                ao = .82f;
            }
        }
        float tp = 0;
        float ds1 = tm_seg(a, v, .36f, .64f, 1.05f, .86f, &tp);
        if (ds1 < .072f) {
            float pz = .38f + .14f * sqrtf(fmaxf(0, 1 - sq(ds1 / .072f)));
            if (tp > .35f && tp < .45f)
                pz += .035f;
            if (pz > z) {
                z = pz;
                mat = 5;
                ao = 1.0f;
            }
        }
        float ds2 = tm_seg(a, v, .22f, .78f, 1.06f, .98f, &tp);
        if (ds2 < .068f) {
            float pz = .34f + .12f * sqrtf(fmaxf(0, 1 - sq(ds2 / .068f)));
            if (pz > z) {
                z = pz;
                mat = 1;
                ao = .90f;
            }
        }
    }

    if (mat_out)
        *mat_out = mat;
    if (ao_out)
        *ao_out = ao;
    return z;
}

static void tm_bake(void) {
    free(tm_map);
    if (!(tm_map = calloc(TM_W * TM_H, sizeof *tm_map)))
        exit(1);
    const float e = .005f;
    for (int j = 0; j < TM_H; j++) {
        for (int i = 0; i < TM_W; i++) {
            float u = (i / (TM_W - 1.f) * 2 - 1) * 1.08f;
            float v = (j / (TM_H - 1.f) * 2 - 1) * 1.02f;
            TmCell *c = &tm_map[j * TM_W + i];
            c->z = tm_height(u, v, &c->mat, &c->ao);
            if (c->mat == 0)
                continue;
            float zxl = tm_height(u - e, v, NULL, NULL), zxr = tm_height(u + e, v, NULL, NULL);
            float zyt = tm_height(u, v - e, NULL, NULL), zyb = tm_height(u, v + e, NULL, NULL);
            c->nx = (zxl - zxr) / (2 * e);
            c->ny = (zyt - zyb) / (2 * e);
            c->chrome_var = .86f + .28f * fbm(u * 6 + 11, v * 6 + 7);
        }
    }
}

static inline const TmCell *tm_at(float u, float v) {
    int i = (int)((u * .46296296f + .5f) * (TM_W - 1) + .5f);
    int j = (int)((v * .49019608f + .5f) * (TM_H - 1) + .5f);
    return (unsigned)i < TM_W && (unsigned)j < TM_H ? &tm_map[j * TM_W + i] : NULL;
}

static void terminator_scene(bool first) {
    float dt = lg_clock(first);
    (void)dt;
    if (first || !tm_map)
        tm_bake();
    lg_flick(7, .68f);
    /* Gentle CPU pacing so the compositor and window switching always stay fluid */
    pace = coast > 0 ? 33000 : 50000;

    float side = PW / (float)PH;
    float yaw = sat(lg_px / fmaxf(side, .5f) * .5f + .5f) * .34f - .17f;
    float pitch = .12f + (sat(lg_py * .5f + .5f) * .16f - .08f);
    float breath = .005f * sinf(lg_time * 1.0f);
    float sc = 1.04f, inv_sc = 1.f / sc;
    float fx = lg_px * .035f, fy = .02f + lg_py * .018f + breath;
    float sy = sinf(yaw), inv_cy = 1.f / cosf(yaw);
    float pulse = .92f + .08f * sinf(lg_time * 3.0f) + .40f * lg_kick;
    float flicker = .88f + .12f * sinf(lg_time * 13.7f) * cosf(lg_time * 7.3f);
    float t = lg_time;

    float eye_lx = fx - .205f * sc, eye_rx = fx + .205f * sc, eye_y = fy - .090f * sc;
    /* Precompute gaze vectors for both eyes once per frame (instead of per cell!) */
    float glx = lg_px - eye_lx, gly = lg_py - eye_y;
    float gln = 1.f / sqrtf(glx * glx + gly * gly + .12f);
    float ox_l = glx * gln * .34f, oy_l = gly * gln * .26f - .10f;
    float grx = lg_px - eye_rx, gry = lg_py - eye_y;
    float grn = 1.f / sqrtf(grx * grx + gry * gry + .12f);
    float ox_r = grx * grn * .34f, oy_r = gry * grn * .26f - .10f;

    float t15 = t * 1.50f, t24 = t * 2.40f, t44 = t * 4.4f;
    int t7 = (int)(t * 7.f);
    float inv_ph2 = 2.f / PH, half_w = PW * .5f, half_h = PH * .5f;
    float sy75 = sy * .75f, pi75 = pitch * .75f;
    float fire_mul = .75f + .30f * flicker;

    for (int j = 0; j < GH; j++) {
        float y = ((j + .5f) * CH - half_h) * inv_ph2;
        float v = (y - fy) * inv_sc;
        bool v_in = v > -.98f && v < 1.00f;
        float row_sway = .30f * sinf(t * .85f + y * 2.0f);
        float row_spark_sway = sinf(y * 3.0f + t * 1.4f) * .85f;
        float sy_e = y * 12.f + t44;
        int ey_i = (int)floorf(sy_e);
        float dy_e = sy_e - ey_i - .5f;
        float y_warp = y * 2.2f + t15;
        float y_tong = y * 3.0f + t24;
        float y_bg = .24f + .22f * sat(y * .5f + .5f);
        float y_diag = .44f + y * .74f;
        float dy_eye = y - eye_y;
        float dy_eye2 = dy_eye * dy_eye;
        int row_off = j * GW;

        for (int i = 0; i < GW; i++) {
            float x = ((i + .5f) * CW - half_w) * inv_ph2;
            float u = (x - fx) * inv_sc;
            float rough = grain[row_off + i];

            /* --- 1. Fast 2-octave animated flames (5x faster than double 5-octave fbm) --- */
            float n1 = noise(x * 2.1f + row_sway, y_warp);
            float n2 = noise(x * 4.4f + (n1 - .5f) * 1.9f, y_tong);
            float tongues = n1 * .55f + n2 * .45f;
            float diag = sat(y_diag + fabsf(x) * .26f);
            float fire = sat((diag * 1.24f + tongues * 1.15f - .82f) * 1.55f) * flicker;

            /* Fast sparks */
            float sx = x * 12.f + row_spark_sway;
            int ex_i = (int)floorf(sx);
            float em = lattice(ex_i, ey_i);
            float spark = 0;
            if (em > .935f) {
                float dx_e = sx - ex_i - .5f;
                spark = sat(1.f - (dx_e * dx_e + dy_e * dy_e) * 12.f);
            }

            float f2 = fire * fire;
            float f3 = f2 * fire;
            float bg_glow = sat(y_bg + .24f * n1);
            float r = fmaxf(bg_glow * .65f, fire * 1.22f) + spark * 1.15f;
            float g = bg_glow * .06f + (fire * .45f + f2 * .55f) * .96f + spark * .62f;
            float b = bg_glow * .05f + f3 * .54f + spark * .14f;
            float d = fmaxf(bg_glow * .22f, fire * .92f) + spark * .85f;
            char ch = 0;
            if (spark > .45f)
                ch = em > .975f ? '*' : em > .955f ? '+' : '.';
            else if (fire > .74f)
                ch = "WM#@$"[((int)(rough * 5.f) + t7) % 5];
            else if (fire > .34f)
                ch = "^~)(|/\\"[((int)(rough * 7.f + tongues * 5.f)) % 7];

            /* --- 2. Fast Mirror-Chrome T-800 Endoskeleton (2-pass parallax, zero powf) --- */
            if (v_in && fabsf(u) < 1.06f) {
                const TmCell *s = tm_at(u, v);
                float z0 = (s && s->mat && s->z > 0) ? s->z : 0;
                float lu = (u - (z0 - .28f) * sy) * inv_cy;
                float lv = v - (z0 - .28f) * pitch;
                s = tm_at(lu, lv);
                if (s && s->mat && s->z > 0) {
                    lu = (u - (s->z - .28f) * sy) * inv_cy;
                    lv = v - (s->z - .28f) * pitch;
                    s = tm_at(lu, lv);
                }
                if (s && s->mat && s->z > .01f) {
                    float nx = s->nx + sy75;
                    float ny = s->ny + pi75;
                    float inv = 1.f / sqrtf(nx * nx + ny * ny + 1.f);
                    nx *= inv, ny *= inv;
                    float nz = inv;

                    float rim = tm_p2(1.f - nz);
                    float env_c = sat(.5f + .5f * cosf(ny * 4.8f - nx * 2.2f + .6f));
                    float env = env_c * env_c;
                    float spec_top = tm_p8(sat(-nx * .32f - ny * .66f + nz * .68f)) * 1.35f;
                    float spec_r = tm_p8(sat(nx * .52f - ny * .48f + nz * .70f)) * 1.10f;
                    float an = fabsf(nx);
                    float fire_rim = (sat(an * .80f + ny * .50f) * .45f + .90f * rim) * fire_mul;
                    float spec_fire = tm_p8(sat(an * .65f + ny * .45f + nz * .60f)) * .95f * flicker;
                    float ao = s->ao * sat(.28f + s->z * 1.25f) * s->chrome_var;

                    float silver = .14f + .44f * env + .82f * spec_top + .64f * spec_r;
                    float cr = (silver * .96f + .88f * fire_rim + .85f * spec_fire) * ao;
                    float cg = (silver * .98f + .42f * fire_rim + .48f * spec_fire) * ao;
                    float cb = (silver * 1.04f + .08f * fire_rim + .12f * spec_fire) * ao;
                    float cd = (.18f + .66f * silver + .44f * fire_rim + .35f * spec_fire) * ao;
                    char cch = 0;

                    if (s->mat == 7) {
                        cr *= .22f, cg *= .22f, cb *= .25f, cd *= .38f;
                    } else if (s->mat == 6) {
                        cr = .06f + .10f * fire_rim;
                        cg = .04f + .04f * fire_rim;
                        cb = .05f;
                        cd = .10f + .10f * fire_rim;
                    } else if (s->mat == 8) {
                        float braid = .55f + .45f * sinf(lv * 95.f);
                        float bm = braid * 1.15f;
                        cr *= bm, cg *= bm, cb *= bm, cd *= braid * 1.1f;
                        cch = braid > .65f ? '=' : ':';
                    } else if (s->mat == 5) {
                        float sv = sat(.5f + .5f * sinf(lu * 55.f + lv * 18.f));
                        float sheen = .60f + .55f * sv * sv;
                        cr *= sheen, cg *= sheen, cb *= sheen;
                        cd = fminf(1.f, cd * sheen);
                        if (lv > .54f && fabsf(lu) < .22f && sinf(lv * 52.f) > .3f)
                            cch = '=';
                    } else if (s->mat == 3) {
                        if (fabsf(lu) < .012f) {
                            cr = .48f + .30f * fire_rim, cg = .48f + .12f * fire_rim, cb = .52f, cd = .55f, cch = '|';
                        } else {
                            cr = .03f, cg = .015f, cb = .02f, cd = .04f, cch = ' ';
                        }
                    } else if (s->mat == 4) {
                        float alu = fabsf(lu);
                        float smile = lv - .048f * sq(alu * 4.7619f);
                        float bite = smile - .325f;
                        float tt = lu * 26.3158f;
                        float tooth = fabsf(tt - floorf(tt) - .5f) * 2.f;
                        float gum = step3(.245f, .272f, smile) * step3(.405f, .378f, smile);
                        float w = (.52f + .52f * env + .28f * fire_rim) * (1.f - .58f * tm_p4(tooth)) * (.55f + .45f * gum);
                        if (fabsf(bite) < .010f) {
                            cr = .06f, cg = .02f, cb = .02f, cd = .12f, cch = '=';
                        } else {
                            cr = 1.02f * w, cg = .96f * w, cb = .88f * w, cd = .42f + .52f * w;
                            cch = tooth > .76f ? '|' : 0;
                        }
                    } else if (s->mat == 2) {
                        cr = .02f, cg = .008f, cb = .012f, cd = .03f, cch = ' ';
                        bool left_eye = lu < 0;
                        float ex = (lu - (left_eye ? -.205f : .205f)) * 9.5238f;
                        float ey = (lv + .090f) * 12.8205f;
                        float ring2 = ex * ex + ey * ey;
                        if (ring2 > .46f && ring2 < .74f) {
                            cr = .16f, cg = .15f, cb = .18f, cd = .22f;
                            cch = ex < 0 ? '(' : ')';
                        }
                        float edx = ex - (left_eye ? ox_l : ox_r);
                        float edy = (ey - (left_eye ? oy_l : oy_r)) * .95f;
                        float er2 = edx * edx + edy * edy;
                        float glow = expf(-er2 * 4.5f) * pulse;
                        cr += 1.25f * glow;
                        cg += .14f * glow * glow;
                        cb += .05f * glow * glow;
                        cd = fmaxf(cd, .90f * glow);
                        if (er2 < .2304f) {
                            if (er2 < .0324f) {
                                cr = 1.60f * pulse, cg = 1.15f * pulse, cb = .80f * pulse, cd = 1.0f;
                                cch = '@';
                            } else if (er2 < .1156f) {
                                cr = 1.45f * pulse, cg = .18f * pulse, cb = .06f * pulse, cd = .98f;
                                cch = 'O';
                            } else {
                                cr = .95f * pulse, cg = .05f, cb = .03f, cd = .78f;
                                cch = 'o';
                            }
                        }
                    }

                    /* Red bounce light (only computed near eyes!) */
                    float ey_d = lv + .090f;
                    float ed2 = fminf(sq(lu + .205f), sq(lu - .205f)) + ey_d * ey_d;
                    if (ed2 < .10f) {
                        float eye_spill = expf(-ed2 * 34.f) * .45f * pulse;
                        cr += eye_spill, cg += .04f * eye_spill;
                    }

                    /* Translucent foreground flame wisps around lower neck & shoulders */
                    if (v > .36f) {
                        float fg_fire = sat((v - .54f) * 1.15f + tongues * .60f - .54f) * flicker;
                        if (fg_fire > .18f) {
                            float f = sat(fg_fire * 1.10f);
                            cr = mixf(cr, 1.22f, f * .70f);
                            cg = mixf(cg, .60f * f, f * .66f);
                            cb = mixf(cb, .10f, f * .58f);
                            cd = fmaxf(cd, f * .86f);
                            if (f > .56f)
                                cch = '^';
                        }
                    }

                    r = cr, g = cg, b = cb, d = cd, ch = cch;
                }
            }

            /* Tight pinpoint red eye bloom (only computed near eyes!) */
            if (dy_eye2 < .12f) {
                float d2l = sq(x - eye_lx) + dy_eye2;
                float d2r = sq(x - eye_rx) + dy_eye2;
                if (d2l < .12f || d2r < .12f) {
                    float bloom = ((d2l < .12f ? expf(-d2l * 28.f) : 0) +
                                   (d2r < .12f ? expf(-d2r * 28.f) : 0)) * .22f * pulse;
                    r += bloom;
                    g += bloom * .05f;
                }
            }

            cell(i, j, ch ? ch : shade(d, rough), r, g, b);
        }
    }
}
