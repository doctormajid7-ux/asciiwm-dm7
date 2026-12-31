/* Starters : Bulbasaur, Charmander et Squirtle en ASCII natif (eye-render).
 * Tout est dessiné directement dans la grille de cases, sans image chargée à
 * l'exécution : les sprites (251 Pokémon, générations 1 et 2 ; 9 variantes de regard pour les 46
 * à yeux de native/parts.json ; ailes pour les volants, flamme de queue)
 * et les 12 décors viennent de l'atlas binaire assets/pokemon/starters.bin,
 * généré hors ligne par tools/native-data.mjs.
 *
 * Trois emplacements (gauche, centre, droite) et un décor se choisissent dans
 * starters.cfg (cwd de eye-render), relu à chaud via st_read_config() :
 *   backdrop=night|forest|cave|shore|meadow|ocean
 *   pokemon=25,6,133        (0 ou absent = emplacement vide ; défaut 1,4,7)
 *
 * Les Pokémon se baladent (X et un peu Z avec perspective), suivent le pointeur
 * du regard (starters), s'arrêtent pour l'attaquer et jouent leurs attaques en
 * rotation selon leurs types (lianes, feuilles, Lance-Soleil, Flammèche, jet,
 * étoile, eau, bulles, Hydrocanon, éclair, vent, morsure, tranchage, roche,
 * laser psy, ombre, glace), sans afficher de nom d'attaque. Le portage
 * reprend les formules de src/startersScene.js dans une grille de pixels
 * virtuelle (7×12 par case) puis convertit chaque dessin en cases. */

#define ST_N 3
#define ST_PI 3.14159265f
#define ST_TAU 6.283185307f
#define ST_FX_BOOST 1.35f
#define ST_MAX_SHOTS 64
#define ST_MAX_STREAMS 4
#define ST_MAX_BEAMS 4
#define ST_MAX_VINES 4
#define ST_MAX_ARCS 8
#define ST_MAX_RINGS 24
#define ST_MAX_PARTS 224
#define ST_MAX_POLLEN 20
#define ST_AMBIENT_LEAVES 5
#define ST_AMB_N 24
#define ST_SEA_FISH 8
#define ST_SEA_KELP 12
#define ST_SEA_BUBBLES 14

/* Types d'attaques. */
enum { ST_VINES, ST_LEAVES, ST_SOLAR, ST_EMBER, ST_FLAME, ST_STAR, ST_WATER, ST_BUBBLES, ST_HYDRO,
       ST_BOLT, ST_GUST, ST_BITE, ST_SLASH, ST_ROCK, ST_PSY, ST_SHADOW, ST_ICE,
       ST_SPORE, ST_MOON, ST_DRAGON, ST_SAND };
enum { ST_SH_LEAF, ST_SH_FIREBALL, ST_SH_STAR, ST_SH_BUBBLE, ST_SH_ROCK, ST_SH_SHADOW, ST_SH_ICE, ST_SH_MOON };
enum { ST_PT_GLOW, ST_PT_FLAME, ST_PT_DROP, ST_PT_LEAF };

/* --- atlas binaire assets/pokemon/starters.bin (11 décors + 251 sprites) --- */

#define ST_MAX_DEX 251
#define ST_MAX_BG 12
#define ST_MAX_FRAMES 9

typedef struct {
    int dex;
    int kinds[3];
    float facing, vbw, vbh;
    float mouthU, mouthV, focusU, focusV;
    int flame; float flameU, flameV;
    int wing, swim;
    float scale;
    float px, pz, minX, maxX, minZ, maxZ, stepRate, hop, rock, walkSpeed;
} StDef;

/* Taille relative par espèce (indice = dex) : issue de la taille réelle du
   Pokédex, avec quelques grands gabarits forcés (Léviator, Onix, Ronflex…). */
static const float st_size[ST_MAX_DEX + 1] = {
    1.00f,
    0.83f, 0.90f, 1.25f, 0.80f, 0.92f, 1.22f, 0.78f, 0.90f, 1.22f, 0.74f,
    0.83f, 0.92f, 0.74f, 0.80f, 0.90f, 0.74f, 0.92f, 1.02f, 0.74f, 0.83f,
    0.74f, 0.95f, 1.14f, 1.50f, 0.76f, 0.85f, 0.80f, 0.90f, 0.76f, 0.85f,
    0.97f, 0.78f, 0.88f, 1.00f, 0.80f, 0.97f, 0.80f, 0.92f, 0.78f, 0.90f,
    0.85f, 1.04f, 0.78f, 0.85f, 0.95f, 0.74f, 0.90f, 0.90f, 1.02f, 0.74f,
    0.83f, 0.76f, 0.90f, 0.85f, 1.07f, 0.78f, 0.90f, 0.83f, 1.15f, 0.80f,
    0.90f, 0.97f, 0.88f, 0.97f, 1.02f, 0.85f, 1.04f, 1.15f, 0.83f, 0.90f,
    1.07f, 0.88f, 1.04f, 0.76f, 0.90f, 1.15f, 0.90f, 1.15f, 0.95f, 1.04f,
    0.74f, 0.90f, 0.85f, 1.00f, 1.09f, 0.92f, 1.07f, 0.88f, 1.15f, 0.74f,
    1.02f, 0.97f, 1.04f, 1.02f, 1.70f, 0.90f, 1.04f, 0.76f, 0.97f, 0.78f,
    0.95f, 0.76f, 1.20f, 0.76f, 0.90f, 1.02f, 1.00f, 0.95f, 0.80f, 0.95f,
    0.90f, 1.20f, 0.92f, 0.90f, 1.25f, 0.76f, 0.95f, 0.80f, 0.97f, 0.85f,
    0.92f, 0.97f, 1.02f, 1.00f, 0.92f, 0.97f, 1.02f, 1.00f, 0.88f, 1.85f,
    1.35f, 0.74f, 0.74f, 0.90f, 0.85f, 0.88f, 0.85f, 0.76f, 0.90f, 0.78f,
    0.97f, 1.09f, 1.45f, 1.20f, 1.15f, 1.25f, 1.30f, 1.45f, 1.35f, 1.30f,
    0.76f,
    0.82f, 0.91f, 1.20f, 0.74f, 0.82f, 1.20f, 0.74f, 0.88f, 1.30f, 0.79f,
    1.09f, 0.76f, 1.03f, 0.85f, 0.97f, 0.74f, 0.88f, 1.09f, 0.74f, 0.91f,
    0.74f, 0.74f, 0.74f, 0.74f, 0.74f, 0.74f, 1.00f, 0.74f, 0.79f, 1.15f,
    0.74f, 0.74f, 0.79f, 0.91f, 0.88f, 0.74f, 0.74f, 0.79f, 0.79f, 0.74f,
    0.79f, 0.91f, 0.74f, 0.97f, 0.82f, 0.85f, 0.74f, 1.15f, 0.76f, 0.74f,
    0.94f, 1.00f, 0.74f, 0.91f, 1.00f, 0.88f, 1.75f, 0.74f, 0.97f, 0.74f,
    1.15f, 0.74f, 1.15f, 0.82f, 0.74f, 1.25f, 0.76f, 0.79f, 0.74f, 0.88f,
    0.74f, 0.74f, 0.82f, 0.82f, 1.18f, 1.06f, 0.74f, 0.97f, 1.20f, 0.74f,
    1.05f, 0.74f, 0.97f, 0.91f, 0.76f, 0.97f, 0.74f, 0.74f, 0.76f, 0.91f,
    1.25f, 1.25f, 1.30f, 1.25f, 0.74f, 0.91f, 1.30f, 1.85f, 1.85f, 0.74f,
};

/* Taille réelle (hauteur Pokédex en mètres, indice = dex) pour l'option
   realsize : l'échelle vaut la hauteur, bornée [.35, 3]. */
static const float st_real_h[ST_MAX_DEX + 1] = {
    0.f,
    0.7f, 1.0f, 2.0f, 0.6f, 1.1f, 1.7f, 0.5f, 1.0f, 1.6f, 0.3f,
    0.7f, 1.1f, 0.3f, 0.6f, 1.0f, 0.3f, 1.1f, 1.5f, 0.3f, 0.7f,
    0.3f, 1.2f, 2.0f, 3.5f, 0.4f, 0.8f, 0.6f, 1.0f, 0.4f, 0.8f,
    1.3f, 0.5f, 0.9f, 1.4f, 0.6f, 1.3f, 0.6f, 1.1f, 0.5f, 1.0f,
    0.8f, 1.6f, 0.5f, 0.8f, 1.2f, 0.3f, 1.0f, 1.0f, 1.5f, 0.2f,
    0.7f, 0.4f, 1.0f, 0.8f, 1.7f, 0.5f, 1.0f, 0.7f, 1.9f, 0.6f,
    1.0f, 1.3f, 0.9f, 1.3f, 1.5f, 0.8f, 1.6f, 1.6f, 0.7f, 1.0f,
    1.7f, 0.9f, 1.6f, 0.4f, 1.0f, 1.4f, 1.0f, 1.7f, 1.2f, 1.6f,
    0.3f, 1.0f, 0.8f, 1.4f, 1.8f, 1.1f, 1.7f, 0.9f, 1.2f, 0.3f,
    1.5f, 1.3f, 1.6f, 1.5f, 8.8f, 1.0f, 1.6f, 0.4f, 1.3f, 0.5f,
    1.2f, 0.4f, 2.0f, 0.4f, 1.0f, 1.5f, 1.4f, 1.2f, 0.6f, 1.2f,
    1.0f, 1.9f, 1.1f, 1.0f, 2.2f, 0.4f, 1.2f, 0.6f, 1.3f, 0.8f,
    1.1f, 1.3f, 1.5f, 1.4f, 1.1f, 1.3f, 1.5f, 1.4f, 0.9f, 6.5f,
    2.5f, 0.3f, 0.3f, 1.0f, 0.8f, 0.9f, 0.8f, 0.4f, 1.0f, 0.5f,
    1.3f, 1.8f, 2.1f, 1.7f, 1.6f, 2.0f, 1.8f, 4.0f, 2.2f, 2.0f,
    0.4f,
    0.90f, 1.20f, 1.80f, 0.50f, 0.90f, 1.70f, 0.60f, 1.10f, 2.30f, 0.80f,
    1.80f, 0.70f, 1.60f, 1.00f, 1.40f, 0.50f, 1.10f, 1.80f, 0.50f, 1.20f,
    0.30f, 0.30f, 0.30f, 0.30f, 0.60f, 0.20f, 1.50f, 0.60f, 0.80f, 1.40f,
    0.40f, 0.40f, 0.80f, 1.20f, 1.10f, 0.40f, 0.60f, 0.80f, 0.80f, 0.30f,
    0.80f, 1.20f, 0.40f, 1.40f, 0.90f, 1.00f, 0.50f, 2.00f, 0.70f, 0.50f,
    1.30f, 1.50f, 0.60f, 1.20f, 1.50f, 1.10f, 9.20f, 0.60f, 1.40f, 0.50f,
    1.80f, 0.60f, 1.50f, 0.90f, 0.60f, 1.80f, 0.70f, 0.80f, 0.40f, 1.10f,
    0.60f, 0.60f, 0.90f, 0.90f, 2.10f, 1.70f, 0.60f, 1.40f, 1.80f, 0.50f,
    1.10f, 0.60f, 1.40f, 1.20f, 0.70f, 1.40f, 0.40f, 0.60f, 0.70f, 1.20f,
    1.50f, 1.90f, 2.10f, 2.00f, 0.60f, 1.20f, 2.00f, 5.20f, 3.80f, 0.60f,
};

typedef struct {
    int present, w, h, nframes;
    float aspect;
    int kinds[3];
    int flame, wing, swim;
    float facing, mouthU, mouthV, focusU, focusV, flameU, flameV;
    const uint32_t *frames[ST_MAX_FRAMES];
} StAtlasRec;

static StDef st_def[ST_N];
static StAtlasRec st_atlas[ST_MAX_DEX + 1];
static uint32_t *st_bin;
static int st_atlas_ok;
static const uint32_t *st_bg_tbl[ST_MAX_BG];
static int st_bg_w = 274, st_bg_h = 90, st_nbg;
static const char *const st_bg_id[ST_MAX_BG] = {"night", "forest", "cave", "shore", "meadow",
    "volcano", "bamboo", "ruins", "swamp", "snowpeak", "rooftop", "ocean"};
static int st_bg_sel;
static int st_dex_sel[ST_N] = {1, 4, 7};
static float st_realsize = 0.f;   /* 1 = tailles réelles du Pokédex */
static float st_attack_pct = 70.f; /* fréquence des attaques en % (défaut 70) */
static char st_cfg_text[512];
static int st_cfg_inited, st_reload = 1;

static uint32_t st_rd32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static unsigned st_rd16(const unsigned char *p) { return (unsigned)p[0] | ((unsigned)p[1] << 8); }

static void st_load_atlas(void) {
    if (st_atlas_ok)
        return;
    st_atlas_ok = 1; /* une seule tentative */
    FILE *f = fopen("assets/pokemon/starters.bin", "rb");
    if (!f)
        return;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    st_bin = sz >= 12 ? malloc((size_t)sz) : NULL;
    if (!st_bin || fread(st_bin, 1, (size_t)sz, f) != (size_t)sz) {
        fclose(f);
        free(st_bin);
        st_bin = NULL;
        return;
    }
    fclose(f);
    const unsigned char *p = (const unsigned char *)st_bin, *end = p + sz;
    if (memcmp(p, "AWMS", 4) || st_rd32(p + 4) < 2)
        return;
    p += 12; /* magie + version + nombre de décors */
    int nbg = (int)st_rd32(p - 4);
    for (int k = 0; k < nbg; k++) {
        if (p + 8 > end) {
            nbg = k;
            break;
        }
        int w = (int)st_rd32(p), h = (int)st_rd32(p + 4);
        p += 8;
        if (w < 1 || h < 1 || p + (size_t)w * h * 4 > end) {
            nbg = k;
            break;
        }
        if (k == 0) {
            st_bg_w = w;
            st_bg_h = h;
        }
        if (k < ST_MAX_BG && w == st_bg_w && h == st_bg_h)
            st_bg_tbl[k] = (const uint32_t *)p;
        p += (size_t)w * h * 4;
    }
    st_nbg = nbg > ST_MAX_BG ? ST_MAX_BG : nbg;
    if (p + 4 > end)
        return;
    int nspr = (int)st_rd32(p);
    p += 4;
    for (int k = 0; k < nspr; k++) {
        if (p + 44 > end)
            break;
        int dex = (int)st_rd16(p), w = (int)st_rd16(p + 2), h = (int)st_rd16(p + 4), nf = (int)st_rd16(p + 6);
        float fv[8];
        memcpy(fv, p + 8, 4);
        int k0 = p[12], k1 = p[13], k2 = p[14], flags = p[15];
        memcpy(fv + 1, p + 16, 28); /* facing, mouthU/V, focusU/V, flameU/V */
        p += 44;
        if (nf > ST_MAX_FRAMES)
            nf = ST_MAX_FRAMES;
        if (dex < 1 || dex > ST_MAX_DEX || w < 1 || h < 1 || p + (size_t)w * h * 4 * nf > end)
            break;
        StAtlasRec *r = &st_atlas[dex];
        r->present = 1;
        r->w = w,
        r->h = h,
        r->nframes = nf;
        r->aspect = fv[0];
        r->kinds[0] = k0, r->kinds[1] = k1, r->kinds[2] = k2;
        r->facing = fv[1], r->mouthU = fv[2], r->mouthV = fv[3];
        r->focusU = fv[4], r->focusV = fv[5], r->flameU = fv[6], r->flameV = fv[7];
        r->flame = (flags & 2) ? 1 : 0;
        r->wing = flags & 1;
        r->swim = (flags & 4) ? 1 : 0;
        for (int fr = 0; fr < nf; fr++)
            r->frames[fr] = (const uint32_t *)p + (size_t)fr * w * h;
        p += (size_t)w * h * 4 * nf;
    }
}

/* Personnalisation : starters.cfg (cwd de eye-render).
   backdrop=night|forest|cave|shore|meadow ; pokemon=25,6,133 (0 = vide). */

static void st_read_config(void) {
    st_load_atlas();
    char buf[512] = "";
    FILE *f = fopen("starters.cfg", "r");
    if (f) {
        size_t n = fread(buf, 1, sizeof buf - 1, f);
        buf[n] = 0;
        fclose(f);
    }
    if (st_cfg_inited && !strcmp(buf, st_cfg_text))
        return;
    st_cfg_inited = 1;
    strncpy(st_cfg_text, buf, sizeof st_cfg_text - 1);
    st_cfg_text[sizeof st_cfg_text - 1] = 0;
    int bg = 0, dex[ST_N] = {1, 4, 7}, realsize = 0, atk = 70;
    char *save = NULL;
    for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        while (*line == ' ' || *line == '\t')
            line++;
        if (!strncmp(line, "backdrop=", 9)) {
            char name[24];
            size_t k = 0;
            for (const char *q = line + 9; *q && *q != '\r' && *q != ' ' && *q != '\t' && k < sizeof name - 1; q++)
                name[k++] = *q;
            name[k] = 0;
            for (int b = 0; b < ST_MAX_BG && b < st_nbg; b++)
                if (!strcmp(name, st_bg_id[b]))
                    bg = b;
        } else if (!strncmp(line, "pokemon=", 8)) {
            int idx = 0;
            const char *q = line + 8;
            while (*q && idx < ST_N) {
                if (*q < '0' || *q > '9') {
                    q++;
                    continue;
                }
                int v = 0;
                while (*q >= '0' && *q <= '9') {
                    v = v * 10 + (*q - '0');
                    q++;
                }
                dex[idx++] = v >= 1 && v <= ST_MAX_DEX ? v : 0;
            }
        } else if (!strncmp(line, "realsize=", 9)) {
            const char *q = line + 9;
            realsize = (*q == '1' || *q == 't' || *q == 'T' || *q == 'o' || *q == 'O' || *q == 'y') ? 1 : 0;
        } else if (!strncmp(line, "attack=", 7)) {
            int v = atoi(line + 7);
            if (v >= 25 && v <= 200)
                atk = v;
        }
    }
    int changed = bg != st_bg_sel || (realsize ? 1.f : 0.f) != st_realsize;
    for (int i = 0; i < ST_N; i++)
        if (dex[i] != st_dex_sel[i])
            changed = 1;
    st_bg_sel = bg;
    st_realsize = realsize ? 1.f : 0.f;
    st_attack_pct = (float)atk;
    for (int i = 0; i < ST_N; i++)
        st_dex_sel[i] = dex[i];
    if (changed)
        st_reload = 1;
}

static int st_bg_is_ocean(void);
static int st_is_swimming(const StDef *d) { return d->swim && st_bg_is_ocean(); }
static int st_airborne(const StDef *d) { return d->wing || st_is_swimming(d); }

static void st_make_def(int ai) {
    static const float place[ST_N][10] = {
        {.23f, .52f, .05f, .52f, -.55f, 1.12f, 9.5f, .022f, 2.2f, .075f},
        {.50f, .38f, .25f, .75f, -.55f, 1.12f, 10.f, .045f, 4.5f, .085f},
        {.77f, .62f, .48f, .95f, -.55f, 1.12f, 10.5f, .05f, 5.5f, .095f},
    };
    StDef *d = &st_def[ai];
    memset(d, 0, sizeof *d);
    int dex = st_dex_sel[ai];
    const StAtlasRec *r = &st_atlas[dex >= 1 && dex <= ST_MAX_DEX ? dex : 0];
    if (!r->present)
        dex = 0;
    d->dex = dex;
    if (!dex)
        return;
    d->kinds[0] = r->kinds[0], d->kinds[1] = r->kinds[1], d->kinds[2] = r->kinds[2];
    float szv = st_size[dex >= 1 && dex <= ST_MAX_DEX ? dex : 1];
    if (st_realsize > .5f) {
        float hm = st_real_h[dex >= 1 && dex <= ST_MAX_DEX ? dex : 1];
        szv = fminf(3.0f, fmaxf(.35f, hm));
    }
    d->scale = szv;
    d->vbw = r->aspect * 200.f * d->scale;
    d->vbh = 200.f * d->scale;
    d->facing = r->facing < 0.f ? -1.f : 1.f;
    d->mouthU = r->mouthU, d->mouthV = r->mouthV;
    d->focusU = r->focusU, d->focusV = r->focusV;
    d->flame = r->flame, d->flameU = r->flameU, d->flameV = r->flameV;
    d->wing = r->wing;
    d->swim = r->swim;
    d->px = place[ai][0], d->pz = place[ai][1];
    d->minX = place[ai][2], d->maxX = place[ai][3], d->minZ = place[ai][4], d->maxZ = place[ai][5];
    /* Marcheurs : Z limité à [.08, 1] pour que les pieds restent sur le sol
       du décor (y = 580 à 828 px). Volants et nageurs gardent toute la
       profondeur (-.55 à 1.12). */
    if (!st_airborne(d)) {
        d->minZ = fmaxf(d->minZ, .08f);
        d->maxZ = fminf(d->maxZ, 1.f);
        d->pz = fminf(fmaxf(d->pz, d->minZ), d->maxZ);
    }
    d->stepRate = place[ai][6], d->hop = place[ai][7], d->rock = place[ai][8], d->walkSpeed = place[ai][9];
}

typedef struct {
    float x, z, targetX, targetZ;
    float y, targetY; /* altitude des volants (0..1), indépendante de X et Z */
    int walking; float walkDir; float hopPhase, walkBlend, hopPx;
    float face, lookX, lookY, yaw; int gazeIdx; float fireBoost;
    int attackKind;
    float attackT, attackDur;
    float nextWander, nextAttack; int moveIndex;
    /* géométrie écran (px virtuels : GW×CW × GH×CH) */
    float cx, groundY, topY, k, sx, sy, tilt, divW, divH, hover;
} StActor;

typedef struct {
    int kind; float x0, y0, x1, y1, t, delay, dur, arc, size, rot, vr, trail, wob; int hue;
} StShot;
typedef struct {
    int flame; float x0, y0, tx, ty, t, dur, warm, acc, rate, splash, ring;
} StStream;
typedef struct {
    int style; float x0, y0, tx, ty, t, charge, fire, fade, acc, ring;
} StBeam;
typedef struct { float x0, y0, t, dur, seed; int hit; } StVine;
/* Effets chaînés : 0 éclair, 1 vent, 2 morsure, 3 tranchage. */
typedef struct { int kind; float x0, y0, tx, ty, t, dur, seed; } StArc;
typedef struct { float x, y, r0, r1, dur, width, t, cr, cg, cb; } StRing;
typedef struct {
    int kind, add; float x, y, vx, vy, life, max, size, rot, vr, g, drag, alpha, wob, cr, cg, cb;
} StPart;

static StActor st_a[ST_N];
static StShot st_shots[ST_MAX_SHOTS]; static int st_nshots;
static StStream st_streams[ST_MAX_STREAMS]; static int st_nstreams;
static StBeam st_beams[ST_MAX_BEAMS]; static int st_nbeams;
static StVine st_vines[ST_MAX_VINES]; static int st_nvines;
static StArc st_arcs[ST_MAX_ARCS]; static int st_narcs;
static StRing st_rings[ST_MAX_RINGS]; static int st_nrings;
static StPart st_parts[ST_MAX_PARTS]; static int st_nparts;
static uint32_t *st_fb, *st_bgmap;
static int st_bgw, st_bgh;
static float st_time, st_nextAttackAt;
static unsigned st_seed = 0x51f15e5du;
static float st_pollen[ST_MAX_POLLEN][4];      /* x, y, s, ph, sp ranges (x,y,s,ph) + sp dans [3] */
static float st_aleaf[ST_AMBIENT_LEAVES][6];   /* x, y, s, ph, rot, vr */
static float st_amb[ST_AMB_N][5];              /* x, y, taille, phase, vitesse */
static float st_fish[ST_SEA_FISH][7];          /* x, y, vitesse, sens, phase, taille, teinte */
static float st_kelp[ST_SEA_KELP][5];          /* x, hauteur, lanières, phase, inclinaison */
static float st_bub[ST_SEA_BUBBLES][4];        /* x, y0, vitesse, taille */

static float st_rf(void) {
    st_seed = st_seed * 1664525u + 1013904223u;
    return ((st_seed >> 8) & 0xffff) / 65535.f;
}
static float st_range(float a, float b) { return a + st_rf() * (b - a); }
static float st_ease_out(float t) { t = sat(t); float u = 1.f - t; return 1.f - u * u * u; }
static float st_ease_in_out(float t) {
    t = sat(t);
    return t < .5f ? 2.f * t * t : 1.f - powf(-2.f * t + 2.f, 2.f) * .5f;
}

/* --- framebuffer de cases (clé = case<<24 | r<<16 | g<<8 | b) ---------------- */

static uint32_t st_pack(char ch, float r, float g, float b) {
    uint32_t R = (uint32_t)(sat(r) * 255.f) & 0xfc;
    uint32_t G = (uint32_t)(sat(g) * 255.f) & 0xfc;
    uint32_t B = (uint32_t)(sat(b) * 255.f) & 0xfc;
    return ((uint32_t)(unsigned char)ch << 24) | (R << 16) | (G << 8) | B;
}
static void st_set_px(int i, int j, uint32_t key) {
    if ((unsigned)i < (unsigned)GW && (unsigned)j < (unsigned)GH)
        st_fb[(size_t)j * GW + i] = key;
}
static int st_level_of(char ch) {
    if (ch == ' ')
        return 0;
    for (int k = 15; k >= 1; k--)
        if (glyphs[k] == ch)
            return k;
    return 2;
}
static void st_add_px(int i, int j, float dr, float dg, float db) {
    if ((unsigned)i >= (unsigned)GW || (unsigned)j >= (unsigned)GH)
        return;
    size_t k = (size_t)j * GW + i;
    uint32_t key = st_fb[k];
    int r = (key >> 16) & 255, g = (key >> 8) & 255, b = key & 255;
    r = MIN(255, r + (int)(dr * 255.f));
    g = MIN(255, g + (int)(dg * 255.f));
    b = MIN(255, b + (int)(db * 255.f));
    char ch = (char)(key >> 24);
    if ((unsigned char)ch < 32)
        ch = ' ';
    float lum = (.2126f * r + .7152f * g + .0722f * b) / 255.f;
    int lvl = MIN(15, (int)(sat(lum * 1.12f) * 15.99f));
    char nch = lvl > st_level_of(ch) ? glyphs[lvl] : ch;
    st_fb[k] = st_pack(nch, r / 255.f, g / 255.f, b / 255.f);
}
static void st_blend_px(int i, int j, float r, float g, float b, float a) {
    if ((unsigned)i >= (unsigned)GW || (unsigned)j >= (unsigned)GH)
        return;
    a = sat(a);
    size_t k = (size_t)j * GW + i;
    uint32_t key = st_fb[k];
    int R = (key >> 16) & 255, G = (key >> 8) & 255, B = key & 255;
    char ch = (char)(key >> 24);
    if ((unsigned char)ch < 32)
        ch = ' ';
    R = (int)(R * (1.f - a) + r * 255.f * a);
    G = (int)(G * (1.f - a) + g * 255.f * a);
    B = (int)(B * (1.f - a) + b * 255.f * a);
    float lum = (.2126f * R + .7152f * G + .0722f * B) / 255.f;
    int lvl = MAX(1, MIN(15, (int)(sat(lum * 1.12f) * 15.99f)));
    char nch = glyphs[lvl];
    if (a < .99f && st_level_of(ch) > lvl)
        nch = ch;
    st_fb[k] = st_pack(nch, R / 255.f, G / 255.f, B / 255.f);
}

/* --- primitives de dessin (px virtuels) ------------------------------------- */

static void st_glow(float px, float py, float rad, float r, float g, float b, float alpha) {
    if (rad < 1.f || alpha <= .01f)
        return;
    float req = rad * 1.8f;
    int i0 = MAX(0, (int)floorf((px - req) / CW)), i1 = MIN(GW - 1, (int)floorf((px + req) / CW));
    int j0 = MAX(0, (int)floorf((py - req) / CH)), j1 = MIN(GH - 1, (int)floorf((py + req) / CH));
    float inv = 1.f / (rad * rad);
    for (int j = j0; j <= j1; j++) {
        float dy = (j + .5f) * CH - py;
        for (int i = i0; i <= i1; i++) {
            float dx = (i + .5f) * CW - px;
            float d2 = (dx * dx + dy * dy) * inv;
            if (d2 >= 3.24f)
                continue;
            float a = alpha * expf(-d2 * 1.6f);
            st_add_px(i, j, r * a * 1.5f, g * a * 1.5f, b * a * 1.5f);
        }
    }
}
/* Halo des effets : _glow du web (taille = diamètre × FX_BOOST). */
static void st_fx_glow(float px, float py, float size, float r, float g, float b, float alpha) {
    st_glow(px, py, size * ST_FX_BOOST * .5f, r, g, b, alpha);
}
static void st_line(float x0, float y0, float x1, float y1, float width, float r, float g, float b,
                    float alpha, int add) {
    float dx = x1 - x0, dy = y1 - y0;
    float l2 = dx * dx + dy * dy;
    if (l2 < 1e-6f)
        l2 = 1e-6f;
    float hw = fmaxf(width * .5f, 1.f);
    float pad = hw + fmaxf(CW, CH) * .5f;
    int i0 = MAX(0, (int)floorf((fminf(x0, x1) - pad) / CW)), i1 = MIN(GW - 1, (int)floorf((fmaxf(x0, x1) + pad) / CW));
    int j0 = MAX(0, (int)floorf((fminf(y0, y1) - pad) / CH)), j1 = MIN(GH - 1, (int)floorf((fmaxf(y0, y1) + pad) / CH));
    for (int j = j0; j <= j1; j++) {
        float cy = (j + .5f) * CH;
        for (int i = i0; i <= i1; i++) {
            float cx = (i + .5f) * CW;
            float t = sat(((cx - x0) * dx + (cy - y0) * dy) / l2);
            float d = hypotf(cx - (x0 + dx * t), cy - (y0 + dy * t));
            if (d > hw)
                continue;
            float a = alpha * (1.f - .45f * (d / hw) * (d / hw));
            if (add)
                st_add_px(i, j, r * a, g * a, b * a);
            else
                st_blend_px(i, j, r, g, b, a);
        }
    }
}
static void st_quad(float x0, float y0, float cx, float cy, float x1, float y1, float width,
                    float r, float g, float b, float alpha) {
    float px = x0, py = y0;
    for (int k = 1; k <= 12; k++) {
        float t = k / 12.f, u = 1.f - t;
        float qx = u * u * x0 + 2 * u * t * cx + t * t * x1;
        float qy = u * u * y0 + 2 * u * t * cy + t * t * y1;
        st_line(px, py, qx, qy, width, r, g, b, alpha, 0);
        px = qx, py = qy;
    }
}
static void st_ring_light(float cx0, float cy0, float radius, float width, float r, float g, float b, float alpha) {
    if (radius <= 0.f || alpha <= .01f)
        return;
    float hw = fmaxf(width * .5f, .8f);
    float req = radius + hw + 8.f;
    int i0 = MAX(0, (int)floorf((cx0 - req) / CW)), i1 = MIN(GW - 1, (int)floorf((cx0 + req) / CW));
    int j0 = MAX(0, (int)floorf((cy0 - req) / CH)), j1 = MIN(GH - 1, (int)floorf((cy0 + req) / CH));
    for (int j = j0; j <= j1; j++) {
        float dy = (j + .5f) * CH - cy0;
        for (int i = i0; i <= i1; i++) {
            float dx = (i + .5f) * CW - cx0;
            float d = fabsf(hypotf(dx, dy) - radius);
            if (d > hw)
                continue;
            float a = alpha * (1.f - .4f * d / hw);
            st_add_px(i, j, r * a, g * a, b * a);
        }
    }
}
static void st_ellipse(float px, float py, float rx, float ry, float rot, float r, float g, float b,
                       float alpha, int add) {
    if (rx < .8f || ry < .8f || alpha <= .01f)
        return;
    float c = cosf(rot), s = sinf(rot);
    float req = fmaxf(rx, ry) + 8.f;
    int i0 = MAX(0, (int)floorf((px - req) / CW)), i1 = MIN(GW - 1, (int)floorf((px + req) / CW));
    int j0 = MAX(0, (int)floorf((py - req) / CH)), j1 = MIN(GH - 1, (int)floorf((py + req) / CH));
    for (int j = j0; j <= j1; j++) {
        float dy = (j + .5f) * CH - py;
        for (int i = i0; i <= i1; i++) {
            float dx = (i + .5f) * CW - px;
            float u = (dx * c + dy * s) / rx, v = (-dx * s + dy * c) / ry;
            float d2 = u * u + v * v;
            if (d2 >= 1.f)
                continue;
            float a = alpha * (1.f - .3f * d2);
            if (add)
                st_add_px(i, j, r * a, g * a, b * a);
            else
                st_blend_px(i, j, r, g, b, a);
        }
    }
}
static int st_in_poly(const float *vx, const float *vy, int n, float x, float y) {
    int in = 0;
    for (int a = 0, b = n - 1; a < n; b = a++) {
        if (((vy[a] > y) != (vy[b] > y)) &&
            (x < (vx[b] - vx[a]) * (y - vy[a]) / (vy[b] - vy[a]) + vx[a]))
            in = !in;
    }
    return in;
}
static void st_star_fill(float px, float py, float R, float rot, float r, float g, float b, float alpha) {
    if (R < 1.2f)
        return;
    float vx[10], vy[10];
    for (int k = 0; k < 10; k++) {
        float rad = (k & 1) ? R * .5f : R;
        float a = rot + k * ST_PI / 5.f - ST_PI * .5f;
        vx[k] = px + cosf(a) * rad;
        vy[k] = py + sinf(a) * rad;
    }
    int i0 = MAX(0, (int)floorf((px - R) / CW)), i1 = MIN(GW - 1, (int)floorf((px + R) / CW));
    int j0 = MAX(0, (int)floorf((py - R) / CH)), j1 = MIN(GH - 1, (int)floorf((py + R) / CH));
    for (int j = j0; j <= j1; j++)
        for (int i = i0; i <= i1; i++)
            if (st_in_poly(vx, vy, 10, (i + .5f) * CW, (j + .5f) * CH))
                st_blend_px(i, j, r, g, b, alpha);
}
static void st_darken(float px, float py, float rx, float ry, float alpha) {
    if (rx < 1.f || ry < 1.f || alpha <= .01f)
        return;
    int i0 = MAX(0, (int)floorf((px - rx) / CW)), i1 = MIN(GW - 1, (int)floorf((px + rx) / CW));
    int j0 = MAX(0, (int)floorf((py - ry) / CH)), j1 = MIN(GH - 1, (int)floorf((py + ry) / CH));
    for (int j = j0; j <= j1; j++) {
        float dy = ((j + .5f) * CH - py) / ry;
        for (int i = i0; i <= i1; i++) {
            float dx = ((i + .5f) * CW - px) / rx;
            float d2 = dx * dx + dy * dy;
            if (d2 >= 1.f)
                continue;
            float a = alpha * (1.f - d2) * (1.f - d2);
            size_t k = (size_t)j * GW + i;
            uint32_t key = st_fb[k];
            int R = (key >> 16) & 255, G = (key >> 8) & 255, B = key & 255;
            R = (int)(R * (1.f - a));
            G = (int)(G * (1.f - a));
            B = (int)(B * (1.f - a));
            st_fb[k] = (key & 0xff000000u) | ((uint32_t)R << 16) | ((uint32_t)G << 8) | (uint32_t)B;
        }
    }
}
/* --- décor (table 274×90 échantillonnée en « cover ») ----------------------- */

static int st_bg_is(const char *id) {
    return st_bg_sel >= 0 && st_bg_sel < ST_MAX_BG && st_bg_sel < st_nbg &&
           !strcmp(st_bg_id[st_bg_sel], id);
}
static int st_bg_is_ocean(void) { return st_bg_is("ocean"); }

static void st_build_bgmap(void) {
    free(st_bgmap);
    st_bgmap = malloc((size_t)GW * GH * sizeof *st_bgmap);
    if (!st_bgmap)
        exit(1);
    st_bgw = GW, st_bgh = GH;
    const uint32_t *bg = st_nbg > 0 ? st_bg_tbl[MAX(0, MIN(st_nbg - 1, st_bg_sel))] : NULL;
    int bw = st_bg_w, bh = st_bg_h;
    float a0 = (bw * CW) / (float)(bh * CH);
    float a = (GW * CW) / (float)(GH * CH);
    for (int j = 0; j < GH; j++)
        for (int i = 0; i < GW; i++) {
            float u = (i + .5f) / GW, v = (j + .5f) / GH, ur = u, vr = v;
            if (a > a0)
                vr = 1.f - (1.f - v) * (a0 / a);
            else
                ur = .5f + (u - .5f) * (a / a0);
            int bi = MAX(0, MIN(bw - 1, (int)(ur * bw)));
            int bj = MAX(0, MIN(bh - 1, (int)(vr * bh)));
            uint32_t ck = bg ? bg[bj * bw + bi] : 0;
            if ((ck >> 24) < 32)
                ck = 0x20000000u;
            st_bgmap[(size_t)j * GW + i] = ck;
        }
}

/* --- acteurs : géométrie, simulation --------------------------------------- */

static void st_geometry(StActor *a, int ai) {
    const StDef *d = &st_def[ai];
    float vw = GW * CW, vh = GH * CH;
    float curX = tail[0].x * vw;
    int swimming = st_is_swimming(d);
    int flyer = d->wing || swimming;
    float k = .72f + .56f * a->z;
    float hover = flyer ? vh * (swimming ? .08f + .30f * a->y : .06f + .24f * a->y) +
                              (4.f + 3.f * sinf(st_time * 2.6f + d->dex * 1.3f)) * k
                        : 0.f;
    if (swimming)
        hover += sinf(st_time * 1.7f + d->dex * .9f) * 7.f * k;
    a->hover = hover;
    float groundY = vh * (.62f + .30f * a->z) - hover;
    float cx = a->x * vw;
    float lunge = a->attackKind >= 0 ? sinf(sat(a->attackT / .5f) * ST_PI) : 0.f;
    float breath = 1.f + .016f * sinf(st_time * 2.f + d->dex * 1.7f);
    float sx = 2.f - breath, sy = breath;
    if (a->walkBlend > .001f) {
        float bounce = 1.f + .04f * cosf(a->hopPhase * 2.f) * a->walkBlend;
        sy *= bounce;
        sx *= 1.f - (bounce - 1.f) * .55f;
    }
    if (lunge > 0.f) {
        sy *= 1.f + .055f * lunge;
        sx *= 1.f + .03f * lunge;
    }
    float rock = sinf(a->hopPhase) * d->rock * a->walkBlend * (a->walkDir ? a->walkDir : 1.f);
    float lean = a->lookX * 2.6f + a->yaw * 3.f;
    float aim = a->attackKind >= 0 ? lunge * 7.f * (curX >= cx ? 1.f : -1.f) : 0.f;
    float tilt = rock + lean + aim;
    if (swimming)
        tilt += sinf(st_time * 2.1f + d->dex * 1.3f) * 5.f;
    a->k = k, a->sx = sx, a->sy = sy, a->tilt = tilt;
    a->cx = cx, a->groundY = groundY, a->topY = groundY - a->hopPx - a->divH * k * sy;
    float faceSign = a->face < 0.f ? -1.f : 1.f;
    int ex = (int)lroundf(fminf(fmaxf(a->lookX * faceSign, -1.f), 1.f));
    int ey = (int)lroundf(fminf(fmaxf(a->lookY, -1.f), 1.f));
    a->gazeIdx = (ey + 1) * 3 + (ex + 1);
    int fireMove = a->attackKind == ST_EMBER || a->attackKind == ST_FLAME || a->attackKind == ST_STAR;
    a->fireBoost = fireMove ? 1.9f : 1.f;
}

static void st_anchor(StActor *a, int ai, int focus, float *ox, float *oy) {
    const StDef *d = &st_def[ai];
    float u = focus ? d->focusU : d->mouthU;
    float v = focus ? d->focusV : d->mouthV;
    *ox = a->cx + (u - .5f) * a->divW * a->face * a->k * a->sx * cosf(a->yaw);
    *oy = a->groundY - a->hopPx - a->divH * a->k * a->sy * (1.f - v);
}

/* Position à l'écran approchée : x horizontal, sy vertical (0 haut, 1 bas) en
   tenant compte de la profondeur et, pour les volants, de l'altitude. */
static float st_sy(float z, int air, float y) {
    return .62f + .30f * z - (air ? .06f + .24f * y : 0.f);
}

/* Marge de dégagement de la cible (x, z, y) par rapport aux autres Pokémon à
   l'écran, selon leur taille réelle : > 1 = aucun chevauchement. */
static float st_clear_score(int ai, float x, float z, float y) {
    int air = st_airborne(&st_def[ai]);
    float vw = GW * CW, vh = GH * CH;
    float sy = st_sy(z, air, y);
    float ki = .72f + .56f * z;
    float wi = st_a[ai].divW * ki / vw, hi = st_a[ai].divH * ki / vh;
    float score = 9.f;
    for (int o = 0; o < ST_N; o++) {
        if (o == ai || !st_def[o].dex)
            continue;
        const StActor *b = &st_a[o];
        float ko = .72f + .56f * b->z;
        float wo = b->divW * ko / vw, ho = b->divH * ko / vh;
        float sx = fabsf(x - b->x) / fmaxf(.05f, .27f * (wi + wo));
        float syv = fabsf(sy - st_sy(b->z, st_airborne(&st_def[o]), b->y)) / fmaxf(.05f, .28f * (hi + ho));
        score = fminf(score, fmaxf(sx, syv));
    }
    return score;
}

static void st_plan_wander(StActor *a, int ai) {
    const StDef *d = &st_def[ai];
    int air = st_airborne(d);
    float nx = a->x, nz = a->z, ny = air ? a->y : 0.f;
    int ok = 0;
    for (int k = 0; k < 60 && !ok; k++) {
        float cx = a->x, cz = a->z;
        if (k < 24) {
            /* La plupart du temps dans une bande de distance correcte ;
               parfois une excursion tout près de l'écran ou très loin. */
            float r = st_rf();
            if (r < .68f) {
                float b0 = fmaxf(d->minZ, .30f), b1 = fminf(d->maxZ, .74f);
                cz = fminf(fmaxf(a->z + st_range(-.13f, .13f), b0), b1);
            } else if (r < .88f) {
                cz = st_range(d->minZ, d->maxZ);
            }
            if (st_rf() < .90f)
                cx = st_range(d->minX, d->maxX);
        } else {
            /* Secours : tirage complet dans la zone. */
            cx = st_range(d->minX, d->maxX);
            cz = st_range(d->minZ, d->maxZ);
        }
        float cy = 0.f;
        if (air) {
            /* Altitude choisie séparément de X et Z : vol ou nage sur les 3 axes. */
            cy = st_range(.05f, 1.f);
            if (fabsf(cy - a->y) < .15f)
                cy = a->y < .5f ? st_range(.55f, 1.f) : st_range(.05f, .45f);
        }
        if (fabsf(cx - a->x) < .05f && fabsf(cz - a->z) < .04f &&
            (!air || fabsf(cy - a->y) < .12f))
            continue;
        if (st_clear_score(ai, cx, cz, cy) >= 1.f) {
            nx = cx, nz = cz, ny = cy;
            ok = 1;
        }
    }
    if (!ok) /* aucune place libre : on reste sur place et on réessaie plus tard */
        nx = a->x, nz = a->z, ny = air ? a->y : 0.f;
    a->targetX = nx, a->targetZ = nz;
    if (air)
        a->targetY = ny;
    a->walking = 1;
    a->nextWander = st_time + st_range(2.4f, 5.2f);
}

static void st_walk(StActor *a, int ai, float dt) {
    const StDef *d = &st_def[ai];
    int air = st_airborne(d);
    float vw = GW * CW;
    float marginX = fminf(.45f, (a->divW * (.72f + .56f * a->z) * .5f) / vw);
    float tx = fminf(fmaxf(a->targetX, marginX), 1.f - marginX);
    float dz = a->targetZ - a->z, dx = tx - a->x;
    int moved = 0;
    float nx = a->x, nz = a->z, ny = a->y;
    float ndir = a->walkDir;
    if (fabsf(dx) > .003f) {
        float spd = d->walkSpeed * (.55f + .65f * a->z) * (st_is_swimming(d) ? 1.25f : 1.f);
        float step = (dx > 0.f ? 1.f : -1.f) * spd * dt;
        nx = fabsf(step) >= fabsf(dx) ? tx : a->x + step;
        ndir = dx > 0.f ? 1.f : -1.f;
        moved = 1;
    }
    if (fabsf(dz) > .002f) {
        float step = (dz > 0.f ? 1.f : -1.f) * .11f * dt;
        nz = fabsf(step) >= fabsf(dz) ? a->targetZ : a->z + step;
        moved = 1;
    }
    if (air && fabsf(a->targetY - a->y) > .003f) {
        float dy = a->targetY - a->y;
        float step = (dy > 0.f ? 1.f : -1.f) * (st_is_swimming(d) ? .09f : .12f) * dt;
        ny = fabsf(step) >= fabsf(dy) ? a->targetY : a->y + step;
        moved = 1;
    }
    if (!moved) {
        a->x = tx, a->z = a->targetZ;
        a->walking = 0;
        a->nextWander = st_time + st_range(2.6f, 5.6f);
    } else if (st_clear_score(ai, nx, nz, air ? ny : 0.f) < 1.f) {
        /* Le pas suivant ferait chevaucher un autre Pokémon : on s'arrête là
           et on choisira une autre cible un peu plus tard. */
        a->walking = 0;
        a->nextWander = st_time + st_range(1.0f, 2.2f);
    } else {
        a->x = nx, a->z = nz;
        if (air)
            a->y = ny;
        a->walkDir = ndir;
    }
    a->hopPhase += dt * d->stepRate;
    a->walkBlend += (1.f - a->walkBlend) * fminf(1.f, dt * 7.f);
}

/* --- effets : création ------------------------------------------------------ */

static StShot *st_new_shot(void) { return st_nshots < ST_MAX_SHOTS ? &st_shots[st_nshots++] : NULL; }
static StStream *st_new_stream(void) {
    return st_nstreams < ST_MAX_STREAMS ? &st_streams[st_nstreams++] : NULL;
}
static StBeam *st_new_beam(void) { return st_nbeams < ST_MAX_BEAMS ? &st_beams[st_nbeams++] : NULL; }
static StVine *st_new_vine(void) { return st_nvines < ST_MAX_VINES ? &st_vines[st_nvines++] : NULL; }
static StArc *st_new_arc(void) { return st_narcs < ST_MAX_ARCS ? &st_arcs[st_narcs++] : NULL; }
static void st_add_ring(float x, float y, float r0, float r1, float dur, float width,
                        float r, float g, float b) {
    if (st_nrings >= ST_MAX_RINGS)
        return;
    st_rings[st_nrings++] = (StRing){x, y, r0, r1, dur, width, 0.f, r, g, b};
}
static StPart *st_new_part(void) { return st_nparts < ST_MAX_PARTS ? &st_parts[st_nparts++] : NULL; }

static float st_spawn_move(StActor *a, int ai, int kind) {
    float vw = GW * CW, vh = GH * CH, u = vh / 900.f;
    float toX = tail[0].x * vw, toY = tail[0].y * vh;
    int fromFocus = kind == ST_VINES || kind == ST_LEAVES || kind == ST_SOLAR || kind == ST_HYDRO || kind == ST_PSY ||
                    kind == ST_SPORE || kind == ST_MOON || kind == ST_DRAGON;
    float fx0, fy0;
    st_anchor(a, ai, fromFocus, &fx0, &fy0);
    switch (kind) {
    case ST_VINES: {
        StVine *v = st_new_vine();
        if (v)
            *v = (StVine){fx0, fy0, 0.f, 1.05f, st_range(0.f, ST_TAU), 0};
        return .95f;
    }
    case ST_LEAVES:
        for (int i = 0; i < 6; i++) {
            StShot *s = st_new_shot();
            if (!s)
                break;
            *s = (StShot){ST_SH_LEAF, fx0, fy0, toX + st_range(-28.f, 28.f) * u, toY + st_range(-24.f, 24.f) * u,
                          0.f, .1f + i * .055f, .5f + i * .02f, st_range(40.f, 95.f) * u,
                          st_range(13.f, 19.f) * u, st_range(0.f, ST_TAU), st_range(-13.f, 13.f), 0.f, 0.f, i % 3};
        }
        return .7f;
    case ST_SOLAR:
    case ST_HYDRO:
    case ST_PSY: {
        int style = kind == ST_SOLAR ? 1 : kind == ST_PSY ? 2 : 0;
        StBeam *b = st_new_beam();
        if (b)
            *b = (StBeam){style, fx0, fy0, toX, toY, 0.f, style == 1 ? .55f : style == 2 ? .42f : .26f,
                          style == 1 ? .6f : style == 2 ? 1.05f : .85f, .2f, 0.f, 0.f};
        return style == 1 ? 1.35f : style == 2 ? 1.25f : 1.2f;
    }
    case ST_EMBER:
        for (int i = 0; i < 5; i++) {
            StShot *s = st_new_shot();
            if (!s)
                break;
            *s = (StShot){ST_SH_FIREBALL, fx0, fy0, toX + st_range(-30.f, 30.f) * u, toY + st_range(-24.f, 24.f) * u,
                          0.f, i * .085f, .4f + i * .025f, st_range(26.f, 60.f) * u,
                          st_range(12.f, 17.f) * u, 0.f, 0.f, 0.f, 0.f, 0};
        }
        return .65f;
    case ST_FLAME:
    case ST_WATER: {
        int flame = kind == ST_FLAME;
        StStream *st = st_new_stream();
        if (st)
            *st = (StStream){flame, fx0, fy0, toX, toY, 0.f, flame ? 1.25f : 1.05f, .14f, 0.f,
                             flame ? 170.f : 210.f, 0.f, 0.f};
        return flame ? 1.25f : 1.05f;
    }
    case ST_STAR: {
        StShot *s = st_new_shot();
        if (s)
            *s = (StShot){ST_SH_STAR, fx0, fy0, toX, toY, 0.f, .08f, .6f, 40.f * u, 34.f * u, 0.f, 9.f, 0.f, 0.f, 0};
        return .9f;
    }
    case ST_BUBBLES:
        for (int i = 0; i < 7; i++) {
            StShot *s = st_new_shot();
            if (!s)
                break;
            *s = (StShot){ST_SH_BUBBLE, fx0, fy0, toX + st_range(-34.f, 34.f) * u, toY + st_range(-26.f, 26.f) * u,
                          0.f, i * .07f, .68f + i * .03f, st_range(30.f, 80.f) * u,
                          st_range(9.f, 20.f) * u, 0.f, 0.f, 0.f, st_range(0.f, ST_TAU), 0};
        }
        return .85f;
    case ST_BOLT: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){0, fx0, fy0, toX, toY, 0.f, .62f, st_range(0.f, 9.f)};
        return .7f;
    }
    case ST_GUST: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){1, fx0, fy0, toX, toY, 0.f, 1.15f, st_range(0.f, 6.f)};
        return 1.05f;
    }
    case ST_BITE: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){2, toX, toY, toX, toY, 0.f, .7f, 0.f};
        return .75f;
    }
    case ST_SLASH: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){3, toX, toY, toX, toY, 0.f, .6f, st_range(0.f, 1.f)};
        return .65f;
    }
    case ST_ROCK:
        for (int i = 0; i < 4; i++) {
            StShot *s = st_new_shot();
            if (!s)
                break;
            *s = (StShot){ST_SH_ROCK, fx0, fy0, toX + st_range(-24.f, 24.f) * u, toY + st_range(-10.f, 18.f) * u,
                          0.f, i * .09f, .62f + i * .03f, st_range(55.f, 105.f) * u,
                          st_range(13.f, 20.f) * u, st_range(0.f, ST_TAU), st_range(-7.f, 7.f), 0.f, 0.f, i % 2};
        }
        return .95f;
    case ST_SHADOW: {
        StShot *s = st_new_shot();
        if (s)
            *s = (StShot){ST_SH_SHADOW, fx0, fy0, toX, toY, 0.f, .08f, .78f, 26.f * u, 20.f * u,
                          0.f, 0.f, 0.f, 0.f, 0};
        return .95f;
    }
    case ST_ICE:
        for (int i = 0; i < 6; i++) {
            StShot *s = st_new_shot();
            if (!s)
                break;
            *s = (StShot){ST_SH_ICE, fx0, fy0, toX + st_range(-26.f, 26.f) * u, toY + st_range(-22.f, 22.f) * u,
                          0.f, i * .06f, .42f + i * .02f, 0.f, st_range(11.f, 16.f) * u, 0.f, 0.f, 0.f, 0.f, i % 2};
        }
        return .72f;
    case ST_SPORE: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){4, fx0, fy0, toX, toY, 0.f, 1.05f, st_range(0.f, 9.f)};
        return .95f;
    }
    case ST_MOON: {
        StShot *s = st_new_shot();
        if (s)
            *s = (StShot){ST_SH_MOON, fx0, fy0, toX, toY, 0.f, .1f, .82f, 46.f * u, 28.f * u, 0.f, 0.f, 0.f, 0.f, 0};
        return .95f;
    }
    case ST_DRAGON: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){5, fx0, fy0, toX, toY, 0.f, 1.05f, st_range(0.f, 9.f)};
        return 1.0f;
    }
    case ST_SAND: {
        StArc *q = st_new_arc();
        if (q)
            *q = (StArc){6, fx0, fy0, toX, toY, 0.f, .98f, st_range(0.f, 9.f)};
        return .95f;
    }
    default:
        return .6f;
    }
}

static void st_start_attack(int ai) {
    StActor *a = &st_a[ai];
    const StDef *d = &st_def[ai];
    int mi = a->moveIndex % 3;
    a->moveIndex++;
    a->walking = 0;
    a->attackKind = d->kinds[mi];
    a->attackT = 0.f;
    a->attackDur = st_spawn_move(a, ai, a->attackKind);
    float paceK = 100.f / st_attack_pct;
    a->nextAttack = st_time + st_range(3.2f, 6.4f) * paceK;
    st_nextAttackAt = st_time + a->attackDur * .62f + st_range(.55f, 1.15f) * paceK;
}

static void st_shot_pos(const StShot *s, float *x, float *y, float *p) {
    float q = sat((s->t - s->delay) / s->dur);
    *p = q;
    *x = s->x0 + (s->x1 - s->x0) * q;
    *y = s->y0 + (s->y1 - s->y0) * q - s->arc * sinf(ST_PI * q);
}

static void st_burst(float x, float y, int count, const float (*cols)[3], float vmin, float vmax, float u) {
    for (int i = 0; i < count; i++) {
        StPart *p = st_new_part();
        if (!p)
            return;
        float a = st_range(0.f, ST_TAU), v = st_range(vmin, vmax) * u;
        const float *c = cols[i % 3];
        *p = (StPart){ST_PT_GLOW, 1, x + cosf(a) * 4.f * u, y + sinf(a) * 4.f * u,
                      cosf(a) * v, sinf(a) * v - 40.f * u, st_range(.28f, .55f), 0.f,
                      st_range(5.f, 11.f) * u, 0.f, 0.f, 60.f * u, 2.4f, .9f, 0.f, c[0], c[1], c[2]};
        p->max = p->life;
    }
}

/* --- effets : simulation ---------------------------------------------------- */

static void st_step_fx(float dt) {
    float vw = GW * CW, vh = GH * CH, u = vh / 900.f;
    float curX = tail[0].x * vw, curY = tail[0].y * vh;

    for (int i = st_nshots - 1; i >= 0; i--) {
        StShot *s = &st_shots[i];
        s->t += dt;
        /* Visée : le projectile poursuit le curseur pendant son vol. */
        if (s->t > s->delay && s->t < s->delay + s->dur) {
            float home = fminf(1.f, dt * 9.f);
            s->x1 += (curX - s->x1) * home;
            s->y1 += (curY - s->y1) * home;
        }
        if (s->kind == ST_SH_MOON && s->t > s->delay && s->t < s->delay + s->dur) {
            s->trail -= dt;
            if (s->trail <= 0.f) {
                s->trail = .03f;
                float x, y, p;
                st_shot_pos(s, &x, &y, &p);
                StPart *pt = st_new_part();
                if (pt) {
                    *pt = (StPart){ST_PT_GLOW, 1, x + st_range(-5.f, 5.f) * u, y + st_range(-5.f, 5.f) * u,
                                   st_range(-25.f, 25.f) * u, st_range(-35.f, 10.f) * u,
                                   st_range(.22f, .4f), 0.f, st_range(5.f, 10.f) * u, 0.f, 0.f,
                                   -30.f * u, 1.4f, .9f, 0.f, 1.f, .62f, .88f};
                    pt->max = pt->life;
                }
            }
        }
        if (s->kind == ST_SH_FIREBALL || s->kind == ST_SH_STAR) {
            s->trail -= dt;
            if (s->t > s->delay && s->t < s->delay + s->dur && s->trail <= 0.f) {
                s->trail = s->kind == ST_SH_STAR ? .016f : .03f;
                float x, y, p;
                st_shot_pos(s, &x, &y, &p);
                StPart *pt = st_new_part();
                if (pt) {
                    int star = s->kind == ST_SH_STAR;
                    *pt = (StPart){ST_PT_GLOW, 1, x + st_range(-4.f, 4.f) * u, y + st_range(-4.f, 4.f) * u,
                                   st_range(-30.f, 30.f) * u, st_range(-45.f, 10.f) * u,
                                   st_range(.18f, .36f), 0.f, st_range(5.f, 10.f) * u, 0.f, 0.f,
                                   -60.f * u, 1.5f, .9f, 0.f,
                                   star ? 1.f : 1.f, star ? .48f : .745f, star ? .125f : .25f};
                    pt->max = pt->life;
                }
            }
        }
        if (s->kind == ST_SH_SHADOW && s->t > s->delay && s->t < s->delay + s->dur) {
            s->trail -= dt;
            if (s->trail <= 0.f) {
                s->trail = .025f;
                float x, y, p;
                st_shot_pos(s, &x, &y, &p);
                StPart *pt = st_new_part();
                if (pt) {
                    *pt = (StPart){ST_PT_GLOW, 1, x + st_range(-5.f, 5.f) * u, y + st_range(-5.f, 5.f) * u,
                                   st_range(-25.f, 25.f) * u, st_range(-35.f, 10.f) * u,
                                   st_range(.22f, .4f), 0.f, st_range(7.f, 13.f) * u, 0.f, 0.f,
                                   -40.f * u, 1.6f, .9f, 0.f, .48f, .22f, .85f};
                    pt->max = pt->life;
                }
            }
        }
        if (s->t < s->delay + s->dur)
            continue;
        StShot done = *s;
        st_shots[i] = st_shots[--st_nshots];
        if (done.kind == ST_SH_LEAF) {
            st_add_ring(done.x1, done.y1, 6.f * u, 34.f * u, .32f, 3.f * u, .61f, .89f, .44f);
            for (int k = 0; k < 5; k++) {
                StPart *p = st_new_part();
                if (!p)
                    break;
                float a = st_range(0.f, ST_TAU), v = st_range(90.f, 220.f) * u;
                int lime = k % 2;
                *p = (StPart){ST_PT_LEAF, 0, done.x1, done.y1, cosf(a) * v, sinf(a) * v - 40.f * u,
                              st_range(.35f, .6f), 0.f, st_range(7.f, 11.f) * u,
                              st_range(0.f, ST_TAU), st_range(-12.f, 12.f), 320.f * u, 2.2f, .9f, 0.f,
                              lime ? .62f : .40f, lime ? .90f : .75f, lime ? .45f : .29f};
                p->max = p->life;
            }
        } else if (done.kind == ST_SH_FIREBALL) {
            st_add_ring(done.x1, done.y1, 5.f * u, 30.f * u, .26f, 3.f * u, 1.f, .70f, .28f);
            static const float cols[3][3] = {{1.f, .745f, .25f}, {1.f, .48f, .125f}, {.92f, .24f, .12f}};
            st_burst(done.x1, done.y1, 8, cols, 60.f, 190.f, u);
        } else if (done.kind == ST_SH_STAR) {
            st_add_ring(done.x1, done.y1, 10.f * u, 88.f * u, .5f, 6.f * u, 1.f, .70f, .28f);
            st_add_ring(done.x1, done.y1, 6.f * u, 56.f * u, .38f, 3.f * u, 1.f, .88f, .54f);
            static const float cols[3][3] = {{1.f, .745f, .25f}, {1.f, .48f, .125f}, {.92f, .24f, .12f}};
            st_burst(done.x1, done.y1, 26, cols, 90.f, 340.f, u);
        } else if (done.kind == ST_SH_ROCK) {
            st_add_ring(done.x1, done.y1, 6.f * u, 40.f * u, .34f, 3.5f * u, .80f, .72f, .61f);
            static const float cols[3][3] = {{.76f, .70f, .60f}, {.56f, .48f, .38f}, {.88f, .84f, .76f}};
            st_burst(done.x1, done.y1, 10, cols, 70.f, 230.f, u);
            for (int k = 0; k < 5; k++) {
                StPart *p = st_new_part();
                if (!p)
                    break;
                float a = st_range(-ST_PI, 0.f), v = st_range(90.f, 260.f) * u;
                *p = (StPart){ST_PT_DROP, 0, done.x1, done.y1, cosf(a) * v, sinf(a) * v,
                              st_range(.3f, .55f), 0.f, st_range(4.f, 7.f) * u, 0.f, 0.f,
                              620.f * u, 0.f, .9f, 0.f, .55f, .47f, .37f};
                p->max = p->life;
            }
        } else if (done.kind == ST_SH_MOON) {
            st_add_ring(done.x1, done.y1, 8.f * u, 96.f * u, .46f, 5.f * u, 1.f, .72f, .92f);
            st_add_ring(done.x1, done.y1, 5.f * u, 58.f * u, .34f, 3.f * u, 1.f, .95f, .98f);
            static const float cols[3][3] = {{1.f, .62f, .90f}, {1.f, .86f, .97f}, {.80f, .62f, 1.f}};
            st_burst(done.x1, done.y1, 22, cols, 80.f, 310.f, u);
        } else if (done.kind == ST_SH_SHADOW) {
            st_add_ring(done.x1, done.y1, 10.f * u, 96.f * u, .5f, 6.f * u, .55f, .25f, .85f);
            st_add_ring(done.x1, done.y1, 6.f * u, 58.f * u, .38f, 3.f * u, .20f, .08f, .38f);
            static const float cols[3][3] = {{.60f, .28f, .95f}, {.32f, .12f, .58f}, {.86f, .66f, 1.f}};
            st_burst(done.x1, done.y1, 22, cols, 80.f, 300.f, u);
        } else if (done.kind == ST_SH_ICE) {
            st_add_ring(done.x1, done.y1, done.size * .4f, done.size * 2.2f, .28f, 2.5f * u, .72f, .93f, 1.f);
            for (int k = 0; k < 4; k++) {
                StPart *p = st_new_part();
                if (!p)
                    break;
                float a = st_range(0.f, ST_TAU), v = st_range(70.f, 200.f) * u;
                *p = (StPart){ST_PT_DROP, 0, done.x1, done.y1, cosf(a) * v, sinf(a) * v,
                              st_range(.22f, .4f), 0.f, st_range(3.f, 5.5f) * u, 0.f, 0.f,
                              360.f * u, 0.f, .9f, 0.f, .78f, .94f, 1.f};
                p->max = p->life;
            }
        } else if (done.kind == ST_SH_BUBBLE) {
            st_add_ring(done.x1, done.y1, done.size * .6f, done.size * 2.6f, .3f, 2.5f * u, .80f, .94f, 1.f);
            for (int k = 0; k < 4; k++) {
                StPart *p = st_new_part();
                if (!p)
                    break;
                float a = st_range(-ST_PI, 0.f), v = st_range(60.f, 150.f) * u;
                *p = (StPart){ST_PT_DROP, 0, done.x1, done.y1, cosf(a) * v, sinf(a) * v,
                              st_range(.25f, .45f), 0.f, st_range(3.f, 5.5f) * u, 0.f, 0.f,
                              420.f * u, 0.f, .9f, 0.f, .275f, .667f, .98f};
                p->max = p->life;
            }
        }
    }

    for (int i = st_nstreams - 1; i >= 0; i--) {
        StStream *st = &st_streams[i];
        st->t += dt;
        st->tx += (curX - st->tx) * fminf(1.f, dt * 6.f);
        st->ty += (curY - st->ty) * fminf(1.f, dt *6.f);
        if (st->t >= st->warm && st->t <= st->dur - st->warm) {
            int flame = st->flame;
            float dx = st->tx - st->x0, dy = st->ty - st->y0;
            float len = hypotf(dx, dy);
            if (len < 1e-4f)
                len = 1e-4f;
            dx /= len, dy /= len;
            st->acc += dt * st->rate;
            while (st->acc >= 1.f) {
                st->acc -= 1.f;
                float spread = (flame ? .17f : .085f) * (st_rf() * 2.f - 1.f);
                float ca = cosf(spread), sa = sinf(spread);
                float dirx = dx * ca - dy * sa, diry = dx * sa + dy * ca;
                float sp = fminf(fmaxf(len / (flame ? .34f : .3f), 420.f * u), 5000.f * u) *
                           st_range(.92f, 1.06f);
                StPart *p = st_new_part();
                if (!p)
                    continue;
                if (flame) {
                    *p = (StPart){ST_PT_FLAME, 1, st->x0 + dirx * 12.f * u, st->y0 + diry * 12.f * u,
                                  dirx * sp, diry * sp - 20.f * u, st_range(.34f, .5f), 0.f,
                                  st_range(10.f, 18.f) * u, 0.f, 0.f, -20.f * u, .9f, .9f, 0.f, 1.f, .48f, .125f};
                } else {
                    *p = (StPart){ST_PT_DROP, 0, st->x0 + dirx * 10.f * u, st->y0 + diry * 10.f * u,
                                  dirx * sp, diry * sp - 30.f * u, st_range(.3f, .42f), 0.f,
                                  st_range(4.f, 7.5f) * u, 0.f, 0.f, 260.f * u, .25f, .9f, 0.f,
                                  .275f, .667f, .98f};
                }
                p->max = p->life;
            }
            st->splash -= dt;
            if (st->splash <= 0.f) {
                st->splash = .055f;
                if (flame) {
                    for (int k = 0; k < 3; k++) {
                        StPart *p = st_new_part();
                        if (!p)
                            break;
                        float a = st_range(0.f, ST_TAU), v = st_range(70.f, 230.f) * u;
                        *p = (StPart){ST_PT_GLOW, 1, st->tx, st->ty, cosf(a) * v, sinf(a) * v - 60.f * u,
                                      st_range(.25f, .45f), 0.f, st_range(4.f, 8.f) * u, 0.f, 0.f,
                                      -50.f * u, 2.2f, .9f, 0.f,
                                      k == 0 ? 1.f : 1.f, k == 0 ? .745f : .48f, k == 0 ? .25f : .125f};
                        p->max = p->life;
                    }
                } else {
                    StPart *p = st_new_part();
                    if (p) {
                        float a = st_range(-ST_PI * .9f, -ST_PI * .1f), v = st_range(80.f, 180.f) * u;
                        *p = (StPart){ST_PT_DROP, 0, st->tx, st->ty, cosf(a) * v, sinf(a) * v,
                                      st_range(.25f, .4f), 0.f, st_range(3.5f, 6.f) * u, 0.f, 0.f,
                                      520.f * u, 0.f, .9f, 0.f, .59f, .89f, 1.f};
                        p->max = p->life;
                    }
                }
            }
            st->ring -= dt;
            if (st->ring <= 0.f) {
                st->ring = .22f;
                if (flame)
                    st_add_ring(st->tx, st->ty, 4.f * u, 30.f * u, .3f, 2.5f * u, 1.f, .78f, .42f);
                else
                    st_add_ring(st->tx, st->ty, 4.f * u, 30.f * u, .3f, 2.5f * u, .80f, .94f, 1.f);
            }
        }
        if (st->t >= st->dur)
            st_streams[i] = st_streams[--st_nstreams];
    }

    for (int i = st_nbeams - 1; i >= 0; i--) {
        StBeam *b = &st_beams[i];
        b->t += dt;
        if (b->t < b->charge + b->fire) {
            b->tx += (curX - b->tx) * fminf(1.f, dt * 7.f);
            b->ty += (curY - b->ty) * fminf(1.f, dt * 7.f);
        }
        int style = b->style;
        if (b->t < b->charge) {
            b->acc += dt * (style == 1 ? 70.f : style == 2 ? 60.f : 40.f);
            while (b->acc >= 1.f) {
                b->acc -= 1.f;
                float a = st_range(0.f, ST_TAU), r = st_range(40.f, 110.f) * u;
                float px = b->x0 + cosf(a) * r, py = b->y0 + sinf(a) * r;
                StPart *p = st_new_part();
                if (!p)
                    continue;
                *p = (StPart){ST_PT_GLOW, 1, px, py, (b->x0 - px) * 3.2f, (b->y0 - py) * 3.2f,
                              .3f, 0.f, st_range(3.f, 6.f) * u, 0.f, 0.f, 0.f, 0.f, .9f, 0.f,
                              style == 1 ? 1.f : style == 2 ? .80f : .59f,
                              style == 1 ? .85f : style == 2 ? .55f : .89f,
                              style == 1 ? .36f : 1.f};
                p->max = p->life;
            }
            if (b->t + dt >= b->charge) {
                if (style == 1)
                    st_add_ring(b->x0, b->y0, 6.f * u, 46.f * u, .32f, 3.f * u, 1.f, .91f, .30f);
                else if (style == 2)
                    st_add_ring(b->x0, b->y0, 6.f * u, 46.f * u, .32f, 3.f * u, .80f, .55f, 1.f);
                else
                    st_add_ring(b->x0, b->y0, 6.f * u, 46.f * u, .32f, 3.f * u, .61f, .89f, 1.f);
            }
        } else if (b->t < b->charge + b->fire) {
            b->acc += dt * (style == 1 ? 80.f : style == 2 ? 110.f : 140.f);
            while (b->acc >= 1.f) {
                b->acc -= 1.f;
                StPart *p = st_new_part();
                if (!p)
                    continue;
                if (style == 1) {
                    float a = st_range(0.f, ST_TAU), v = st_range(80.f, 320.f) * u;
                    *p = (StPart){ST_PT_GLOW, 1, b->tx, b->ty, cosf(a) * v, sinf(a) * v - 40.f * u,
                                  st_range(.25f, .45f), 0.f, st_range(4.f, 9.f) * u, 0.f, 0.f,
                                  80.f * u, 2.4f, .9f, 0.f, 1.f, .85f, .36f};
                } else if (style == 2) {
                    float a = st_range(0.f, ST_TAU), v = st_range(60.f, 260.f) * u;
                    *p = (StPart){ST_PT_GLOW, 1, b->tx, b->ty, cosf(a) * v, sinf(a) * v - 30.f * u,
                                  st_range(.3f, .5f), 0.f, st_range(5.f, 10.f) * u, 0.f, 0.f,
                                  40.f * u, 1.8f, .9f, 0.f,
                                  st_rf() < .5f ? .80f : .42f, st_rf() < .5f ? .55f : .38f, 1.f};
                } else {
                    float a = st_range(-ST_PI, 0.f), w = st_range(90.f, 300.f) * u;
                    *p = (StPart){ST_PT_DROP, 0, b->tx, b->ty, cosf(a) * w, sinf(a) * w,
                                  st_range(.3f, .5f), 0.f, st_range(4.f, 8.f) * u, 0.f, 0.f,
                                  600.f * u, .5f, .9f, 0.f, .59f, .89f, 1.f};
                }
                p->max = p->life;
            }
            b->ring -= dt;
            if (b->ring <= 0.f) {
                b->ring = .16f;
                if (style == 1)
                    st_add_ring(b->tx, b->ty, 6.f * u, 54.f * u, .34f, 3.5f * u, 1.f, .95f, .63f);
                else if (style == 2)
                    st_add_ring(b->tx, b->ty, 6.f * u, 54.f * u, .34f, 3.5f * u, .86f, .62f, 1.f);
                else
                    st_add_ring(b->tx, b->ty, 6.f * u, 54.f * u, .34f, 3.5f * u, .80f, .94f, 1.f);
            }
        }
        if (b->t >= b->charge + b->fire + b->fade)
            st_beams[i] = st_beams[--st_nbeams];
    }

    for (int i = st_nvines - 1; i >= 0; i--) {
        StVine *v = &st_vines[i];
        v->t += dt;
        if (v->t >= .22f && !v->hit) {
            v->hit = 1;
            st_add_ring(curX, curY, 8.f * u, 52.f * u, .36f, 3.5f * u, .65f, .93f, .49f);
            for (int k = 0; k < 10; k++) {
                StPart *p = st_new_part();
                if (!p)
                    break;
                float a = st_range(0.f, ST_TAU), sp = st_range(100.f, 300.f) * u;
                int lime = k % 2;
                *p = (StPart){ST_PT_LEAF, 0, curX, curY, cosf(a) * sp, sinf(a) * sp - 60.f * u,
                              st_range(.4f, .65f), 0.f, st_range(8.f, 13.f) * u,
                              st_range(0.f, ST_TAU), st_range(-12.f, 12.f), 380.f * u, 2.f, .9f, 0.f,
                              lime ? .62f : .40f, lime ? .90f : .75f, lime ? .45f : .29f};
                p->max = p->life;
            }
        }
        if (v->t >= v->dur)
            st_vines[i] = st_vines[--st_nvines];
    }

    for (int i = st_narcs - 1; i >= 0; i--) {
        StArc *q = &st_arcs[i];
        float prev = q->t;
        q->t += dt;
        if (q->kind == 0) {           /* éclair */
            if (q->t < .22f) {
                q->tx += (curX - q->tx) * fminf(1.f, dt * 14.f);
                q->ty += (curY - q->ty) * fminf(1.f, dt * 14.f);
            }
            if (prev < .1f && q->t >= .1f) {
                st_add_ring(q->tx, q->ty, 6.f * u, 62.f * u, .34f, 4.f * u, 1.f, .95f, .55f);
                static const float cols[3][3] = {{1.f, .95f, .45f}, {1.f, .85f, .25f}, {1.f, 1.f, .85f}};
                st_burst(q->tx, q->ty, 12, cols, 90.f, 320.f, u);
            }
        } else if (q->kind == 1) {    /* vent */
            q->tx += (curX - q->tx) * fminf(1.f, dt * 4.f);
            q->ty += (curY - q->ty) * fminf(1.f, dt * 4.f);
            q->seed += dt * 6.f;
            if (q->t > .1f && q->t < q->dur - .15f) {
                for (int k = 0; k < 2; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float prog = st_range(.15f, 1.f);
                    float px = q->x0 + (q->tx - q->x0) * prog;
                    float py = q->y0 + (q->ty - q->y0) * prog + sinf(q->seed * 2.f + prog * 7.f) * 34.f * u;
                    *p = (StPart){ST_PT_GLOW, 1, px, py, st_range(-40.f, 40.f) * u, st_range(-25.f, 25.f) * u,
                                  st_range(.25f, .45f), 0.f, st_range(4.f, 8.f) * u, 0.f, 0.f, 0.f, 0.f, .55f, 0.f,
                                  .84f, .96f, 1.f};
                    p->max = p->life;
                }
            }
        } else if (q->kind == 4) {    /* spores */
            q->tx += (curX - q->tx) * fminf(1.f, dt * 5.f);
            q->ty += (curY - q->ty) * fminf(1.f, dt * 5.f);
            if (q->t > .12f && q->t < q->dur - .2f) {
                for (int k = 0; k < 2; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float pr = st_range(.1f, 1.f);
                    float px = q->x0 + (q->tx - q->x0) * pr + st_range(-34.f, 34.f) * u;
                    float py = q->y0 + (q->ty - q->y0) * pr + st_range(-26.f, 26.f) * u;
                    *p = (StPart){ST_PT_GLOW, 1, px, py, st_range(-30.f, 30.f) * u, st_range(-24.f, 8.f) * u,
                                  st_range(.35f, .65f), 0.f, st_range(4.f, 9.f) * u, 0.f, 0.f, 0.f, 1.1f, .8f, 0.f,
                                  st_rf() < .5f ? .58f : .84f, st_rf() < .5f ? .92f : .74f, st_rf() < .5f ? .30f : .95f};
                    p->max = p->life;
                }
            }
            if (prev < .66f && q->t >= .66f) {
                st_add_ring(q->tx, q->ty, 8.f * u, 62.f * u, .4f, 3.5f * u, .62f, .92f, .38f);
                static const float cols[3][3] = {{.62f, .92f, .36f}, {.84f, .96f, .50f}, {.72f, .55f, .95f}};
                st_burst(q->tx, q->ty, 14, cols, 70.f, 250.f, u);
            }
        } else if (q->kind == 5) {    /* dragon */
            q->tx += (curX - q->tx) * fminf(1.f, dt * 6.f);
            q->ty += (curY - q->ty) * fminf(1.f, dt * 6.f);
            if (q->t > .1f && q->t < q->dur - .18f) {
                for (int k = 0; k < 2; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float pr = st_range(.1f, 1.f);
                    float px = q->x0 + (q->tx - q->x0) * pr;
                    float py = q->y0 + (q->ty - q->y0) * pr + sinf(pr * 9.f - q->t * 13.f) * 30.f * u;
                    *p = (StPart){ST_PT_GLOW, 1, px, py, st_range(-30.f, 30.f) * u, st_range(-30.f, 20.f) * u,
                                  st_range(.25f, .45f), 0.f, st_range(4.f, 8.f) * u, 0.f, 0.f, 0.f, .8f, .9f, 0.f,
                                  st_rf() < .5f ? .45f : .62f, st_rf() < .5f ? .48f : .86f, 1.f};
                    p->max = p->life;
                }
            }
            if (prev < .70f && q->t >= .70f) {
                st_add_ring(q->tx, q->ty, 10.f * u, 74.f * u, .42f, 4.f * u, .52f, .68f, 1.f);
                st_add_ring(q->tx, q->ty, 6.f * u, 44.f * u, .32f, 3.f * u, .82f, .90f, 1.f);
                static const float cols[3][3] = {{.40f, .44f, 1.f}, {.62f, .86f, 1.f}, {.92f, .95f, 1.f}};
                st_burst(q->tx, q->ty, 18, cols, 80.f, 300.f, u);
            }
        } else if (q->kind == 6) {    /* sable */
            q->tx += (curX - q->tx) * fminf(1.f, dt * 4.f);
            q->ty += (curY - q->ty) * fminf(1.f, dt * 4.f);
            if (q->t > .12f && q->t < q->dur - .2f) {
                for (int k = 0; k < 3; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float pr = st_range(.15f, 1.f), a = st_range(0.f, ST_TAU), v = st_range(40.f, 140.f) * u;
                    float px = q->x0 + (q->tx - q->x0) * pr, py = q->y0 + (q->ty - q->y0) * pr;
                    *p = (StPart){ST_PT_DROP, 0, px, py, cosf(a) * v, sinf(a) * v - 20.f * u,
                                  st_range(.3f, .55f), 0.f, st_range(3.f, 6.f) * u, 0.f, 0.f, 140.f * u, .4f, .85f, 0.f,
                                  st_rf() < .5f ? .86f : .66f, st_rf() < .5f ? .70f : .56f, st_rf() < .5f ? .40f : .30f};
                    p->max = p->life;
                }
            }
            if (prev < .68f && q->t >= .68f) {
                st_add_ring(q->tx, q->ty, 8.f * u, 60.f * u, .38f, 3.5f * u, .88f, .72f, .42f);
                static const float cols[3][3] = {{.86f, .70f, .42f}, {.68f, .56f, .34f}, {1.f, .90f, .64f}};
                st_burst(q->tx, q->ty, 14, cols, 60.f, 230.f, u);
            }
        } else if (q->kind == 2) {    /* morsure */
            if (prev < .42f && q->t >= .42f) {
                st_add_ring(q->tx, q->ty, 8.f * u, 60.f * u, .3f, 4.f * u, .74f, .55f, 1.f);
                for (int k = 0; k < 8; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float a = st_range(0.f, ST_TAU), v = st_range(80.f, 240.f) * u;
                    *p = (StPart){ST_PT_DROP, 1, q->tx, q->ty, cosf(a) * v, sinf(a) * v,
                                  st_range(.2f, .35f), 0.f, st_range(3.f, 5.f) * u, 0.f, 0.f,
                                  120.f * u, .6f, .9f, 0.f, .82f, .66f, 1.f};
                    p->max = p->life;
                }
            }
        } else {                      /* tranchage */
            if (prev < .12f && q->t >= .12f) {
                st_add_ring(q->tx, q->ty, 8.f * u, 64.f * u, .3f, 4.f * u, .95f, .98f, 1.f);
                for (int k = 0; k < 7; k++) {
                    StPart *p = st_new_part();
                    if (!p)
                        break;
                    float a = st_range(0.f, ST_TAU), v = st_range(100.f, 280.f) * u;
                    *p = (StPart){ST_PT_GLOW, 1, q->tx, q->ty, cosf(a) * v, sinf(a) * v,
                                  st_range(.18f, .32f), 0.f, st_range(3.f, 6.f) * u, 0.f, 0.f,
                                  0.f, 0.f, .95f, 0.f, .92f, .97f, 1.f};
                    p->max = p->life;
                }
            }
        }
        if (q->t >= q->dur)
            st_arcs[i] = st_arcs[--st_narcs];
    }

    for (int i = st_nrings - 1; i >= 0; i--) {
        st_rings[i].t += dt;
        if (st_rings[i].t >= st_rings[i].dur)
            st_rings[i] = st_rings[--st_nrings];
    }

    for (int i = st_nparts - 1; i >= 0; i--) {
        StPart *p = &st_parts[i];
        p->life -= dt;
        if (p->life <= 0.f) {
            st_parts[i] = st_parts[--st_nparts];
            continue;
        }
        p->vy += p->g * dt;
        if (p->drag > 0.f) {
            float d = expf(-p->drag * dt);
            p->vx *= d;
            p->vy *= d;
        }
        p->x += p->vx * dt;
        p->y += p->vy * dt;
        p->rot += p->vr * dt;
        if (p->kind == ST_PT_LEAF)
            p->x += sinf(st_time * 6.f + p->max * 40.f) * 22.f * dt;
    }
}

static void st_simulate(float dt) {
    float vw = GW * CW, vh = GH * CH;
    float curX = tail[0].x * vw, curY = tail[0].y * vh;
    st_time += dt;
    for (int ai = 0; ai < ST_N; ai++) {
        StActor *a = &st_a[ai];
        const StDef *d = &st_def[ai];
        if (!d->dex)
            continue;
        if (a->attackKind >= 0) {
            a->attackT += dt;
            if (a->attackT >= a->attackDur)
                a->attackKind = -1;
        }
        if (a->attackKind < 0) {
            if (!a->walking && st_time >= a->nextWander)
                st_plan_wander(a, ai);
            if (a->walking)
                st_walk(a, ai, dt);
        }
        float k = .72f + .56f * a->z;
        float groundY = vh * (.62f + .30f * a->z);
        float cx = a->x * vw;
        float eyeY = groundY - a->divH * k * .66f;
        float gx = fminf(fmaxf((curX - cx) / (vw * .34f), -1.f), 1.f);
        float gy = fminf(fmaxf((curY - eyeY) / (vh * .3f), -1.f), 1.f);
        float follow = fminf(1.f, dt * 7.f);
        a->lookX += (gx - a->lookX) * follow;
        a->lookY += (gy - a->lookY) * follow;
        float wantDir = (a->walking && fabsf(a->targetX - a->x) > .008f)
                            ? (a->targetX > a->x ? 1.f : -1.f)
                            : (curX >= cx ? 1.f : -1.f);
        float targetFace = wantDir * d->facing;
        a->face += (targetFace - a->face) * fminf(1.f, dt * 10.f);
        /* Rotation légère en perspective : le corps s'oriente vers le curseur. */
        float gyaw = fminf(fmaxf(gx, -1.f), 1.f) * (a->attackKind >= 0 ? .56f : .46f);
        a->yaw += (gyaw - a->yaw) * fminf(1.f, dt * 5.f);
        float hopNow = (a->walking && !st_airborne(d)) ? fabsf(sinf(a->hopPhase)) * d->hop * a->divH : 0.f;
        a->hopPx += (hopNow - a->hopPx) * fminf(1.f, dt * 16.f);
        if (!a->walking)
            a->hopPhase += dt * d->stepRate * .6f;
        a->walkBlend += ((a->walking ? 1.f : 0.f) - a->walkBlend) * fminf(1.f, dt * 6.f);
    }
    if (st_time >= st_nextAttackAt) {
        int busy = 0;
        for (int ai = 0; ai < ST_N; ai++)
            if (st_def[ai].dex && st_a[ai].attackKind >= 0)
                busy = 1;
        if (!busy) {
            int best = -1;
            float bestT = 1e9f;
            for (int ai = 0; ai < ST_N; ai++)
                if (st_def[ai].dex && st_time >= st_a[ai].nextAttack && st_a[ai].nextAttack < bestT) {
                    best = ai;
                    bestT = st_a[ai].nextAttack;
                }
            if (best >= 0) {
                st_start_attack(best);
            } else {
                float mn = 1e9f;
                for (int ai = 0; ai < ST_N; ai++)
                    if (st_def[ai].dex)
                        mn = fminf(mn, st_a[ai].nextAttack);
                st_nextAttackAt = mn;
            }
        }
    }
    st_step_fx(dt);
}

/* --- rendu ------------------------------------------------------------------ */

/* Volant au sprite à ailes repliées (Roucool 16 seulement) : deux ailes
   déployées effilées sont dessinées et battent derrière le corps.
   Couleurs : aile claire, bord sombre. */
typedef struct { int dex; float r, g, b, dr, dg, db; } StFoldWing;
static const StFoldWing st_foldwing[] = {
    {16, .78f, .66f, .46f, .48f, .36f, .24f},
};
static const StFoldWing *st_foldwing_of(int dex) {
    for (int i = 0; i < (int)(sizeof st_foldwing / sizeof st_foldwing[0]); i++)
        if (st_foldwing[i].dex == dex)
            return &st_foldwing[i];
    return NULL;
}

/* Plume courbe effilée : largeur w0 à la racine, w1 à la pointe. */
static void st_wing_feather(float x0, float y0, float cx, float cy, float x1, float y1,
                            float w0, float w1, float r, float g, float b, float alpha) {
    float px = x0, py = y0;
    for (int k = 1; k <= 14; k++) {
        float t = k / 14.f, u = 1.f - t;
        float qx = u * u * x0 + 2 * u * t * cx + t * t * x1;
        float qy = u * u * y0 + 2 * u * t * cy + t * t * y1;
        st_line(px, py, qx, qy, w0 + (w1 - w0) * t, r, g, b, alpha, 0);
        px = qx, py = qy;
    }
}

static void st_draw_actor(int ai) {
    StActor *a = &st_a[ai];
    const StDef *d = &st_def[ai];
    const StAtlasRec *rec = &st_atlas[d->dex];
    if (!rec->present)
        return;
    int frame = rec->nframes > 1 ? MAX(0, MIN(rec->nframes - 1, a->gazeIdx)) : 0;
    const uint32_t *cells = rec->frames[frame];
    int sw = rec->w, sh = rec->h;
    float faceSign = a->face < 0.f ? -1.f : 1.f;
    float sxT = faceSign * a->k * a->sx, syT = a->k * a->sy;
    if (fabsf(sxT) < .08f)
        sxT = (sxT < 0.f ? -1.f : 1.f) * .08f;
    float syw = sinf(a->yaw), cyw = cosf(a->yaw);
    float th = a->tilt * ST_PI / 180.f, c = cosf(th), s = sinf(th);
    float baseY = a->groundY - a->hopPx;
    const StFoldWing *fw = d->wing && !st_is_swimming(d) ? st_foldwing_of(d->dex) : NULL;
    if (fw) {
        float kk = a->k, hs = a->divH * kk, ws = a->divW * kk;
        float shY = baseY - hs * .52f;
        float fl = st_time * 9.5f + d->dex * .7f;
        float beat = sinf(fl), sweep = cosf(fl);
        /* Envergure, largeur et amplitude bornées : lisibles sur les petits
           sprites (réelsize). */
        float reach0 = fminf(108.f, fmaxf(64.f, ws * .28f));
        float wid = fminf(28.f, fmaxf(14.f, hs * .115f));
        float lift = fminf(62.f, hs * .20f);
        for (int sgn = -1; sgn <= 1; sgn += 2) {
            float rx = a->cx + sgn * ws * .07f, ry = shY;
            float span = reach0 * (1.f + .08f * sweep);
            float tipX = rx + sgn * span;
            float tipY = ry - span * .18f - lift * beat;
            /* Trois plumes effilées en éventail : longue, moyenne, courte. */
            for (int f = 0; f < 3; f++) {
                float ff = 1.f - .24f * f;
                float fx = rx + sgn * span * ff;
                float fy = ry - span * .18f * ff - lift * beat * (1.f - .10f * f) + hs * .085f * f;
                float ctlx = rx + sgn * span * ff * .55f;
                float ctly = ry - span * .27f * ff - lift * beat * (1.f - .22f * f) - hs * .02f * f;
                float cr = f == 0 ? fw->r : f == 1 ? (fw->r + fw->dr) * .5f : fw->dr;
                float cg = f == 0 ? fw->g : f == 1 ? (fw->g + fw->dg) * .5f : fw->dg;
                float cb = f == 0 ? fw->b : f == 1 ? (fw->b + fw->db) * .5f : fw->db;
                st_wing_feather(rx, ry + hs * .02f * f, ctlx, ctly, fx, fy,
                                wid * (1.f - .20f * f), 1.2f, cr, cg, cb, .95f);
            }
            /* Nervure claire sur la plume de tête. */
            st_wing_feather(rx, ry, rx + sgn * span * .50f, ry - span * .27f - lift * beat * .86f,
                            tipX, tipY, fmaxf(1.2f, wid * .24f), 1.f,
                            fminf(1.f, fw->r + .18f), fminf(1.f, fw->g + .18f), fminf(1.f, fw->b + .18f), .7f);
        }
    }
    float hw0 = .5f * fabsf(a->divW * sxT), hh0 = fabsf(a->divH * syT);
    float hw = hw0 * fabsf(c) + hh0 * fabsf(s) + 10.f;
    float hh = hw0 * fabsf(s) + hh0 * fabsf(c) + 10.f;
    int i0 = MAX(0, (int)floorf((a->cx - hw) / CW)), i1 = MIN(GW - 1, (int)floorf((a->cx + hw) / CW));
    int j0 = MAX(0, (int)floorf((baseY - hh) / CH));
    int j1 = MIN(GH - 1, (int)floorf((baseY + hw0 * fabsf(s) + 10.f) / CH));
    for (int j = j0; j <= j1; j++) {
        float py = (j + .5f) * CH - baseY;
        for (int i = i0; i <= i1; i++) {
            float px = (i + .5f) * CW - a->cx;
            float lx = c * px + s * py, ly = -s * px + c * py;
            float nx = lx / (sxT * a->divW), ny = ly / (syT * a->divH);
            /* Perspective de rotation (lacet) : le côté proche grandit un peu. */
            float u0 = nx;
            for (int it = 0; it < 2; it++)
                u0 = nx * (1.f - .42f * syw * u0);
            float u = u0 * cyw + .5f;
            float v = ny + 1.f;
            if (d->wing && !st_is_swimming(d) && !fw) {
                /* Battement : les côtés (ailes) montent et descendent, le centre bouge peu. */
                float wv = sinf(st_time * 8.5f + d->dex * .7f);
                float side = MIN(1.f, fabsf(u - .5f) * 2.f);
                float upper = sat((.74f - v) * 2.2f);
                float amp = upper * side;
                u += .045f * wv * (u < .5f ? 1.f : -1.f) * amp;
                v += .050f * wv * amp;
            }
            if (u < 0.f || u >= 1.f || v < 0.f || v >= 1.f)
                continue;
            int col = (int)(u * sw), row = (int)(v * sh);
            uint32_t key = cells[(size_t)row * sw + col];
            if (key)
                st_fb[(size_t)j * GW + i] = key;
        }
    }
    /* Flamme de la queue : halo orange/jaune qui tremble. */
    if (d->flame) {
        float lx = (d->flameU - .5f) * a->divW * cyw;
        float ly = -a->divH * (1.f - d->flameV);
        float X = c * (lx * sxT) - s * (ly * syT) + a->cx;
        float Y = s * (lx * sxT) + c * (ly * syT) + baseY;
        float f = 1.f + (.08f + .07f * sinf(st_time * 11.f + d->dex)) * a->fireBoost;
        float sz = a->divH * .34f * f * a->k;
        float jx = sinf(st_time * 7.3f + 1.3f) * .03f * a->divH * a->fireBoost * a->k;
        st_glow(X + jx, Y, sz * .60f, 1.f, .48f, .125f, .50f);
        st_glow(X, Y, sz * .42f, 1.f, .745f, .25f, .75f);
    }
}

static void st_draw_fx(void) {
    float vh = GH * CH, u = vh / 900.f;
    float curX = tail[0].x * (GW * CW), curY = tail[0].y * vh;

    /* Pollen lumineux et feuilles qui tombent, réservés à la prairie : la
       hauteur est bornée à la zone de marche (y = 0,54 à 0,77 de l'écran,
       soit 583 à 831 px sur 1080 : les pieds vont de 580 à 828). */
    if (st_bg_is("meadow")) {
        for (int k = 0; k < ST_MAX_POLLEN; k++) {
            float x = fmodf(fmodf(st_pollen[k][0] + st_time * .007f * st_pollen[k][3], 1.f) + 1.f, 1.f) * GW * CW;
            float y = (.54f + .23f * fmodf(fmodf(st_pollen[k][1] - st_time * .0045f * st_pollen[k][3] +
                                      sinf(st_time * .5f + st_pollen[k][2]) * .012f, 1.f) + 1.f, 1.f)) * vh;
            float s = .5f + .5f * sinf(st_time * 1.3f + st_pollen[k][2]);
            float a = .14f + .26f * s * s;
            st_fx_glow(x, y, 10.f * st_pollen[k][3] * u, 1.f, .85f, .36f, a);
        }
        for (int k = 0; k < ST_AMBIENT_LEAVES; k++) {
            float x = fmodf(fmodf(st_aleaf[k][0] - st_time * .012f * st_aleaf[k][4], 1.f) + 1.f, 1.f) * GW * CW +
                      sinf(st_time * .7f + st_aleaf[k][3]) * 26.f * u;
            float y = (.54f + .23f * fmodf(fmodf(st_aleaf[k][1] + st_time * .017f * st_aleaf[k][4], 1.f) + 1.f, 1.f)) * vh;
            st_ellipse(x, y, 11.f * st_aleaf[k][2] * u * .58f, 11.f * st_aleaf[k][2] * u * .3f,
                       st_aleaf[k][3] + st_time * st_aleaf[k][5], .55f, .81f, .37f, .95f, 0);
        }
    }

    /* Anneaux d'impact. */
    for (int i = 0; i < st_nrings; i++) {
        StRing *r = &st_rings[i];
        float p = sat(r->t / r->dur);
        float alpha = powf(1.f - p, 1.4f) * .9f;
        float radius = r->r0 + (r->r1 - r->r0) * st_ease_out(p);
        float width = fmaxf(1.f, r->width * (1.f - .55f * p));
        st_ring_light(r->x, r->y, radius, width, r->cr, r->cg, r->cb, alpha);
    }

    /* Lianes : deux courbes de Bézier qui fouettent la cible. */
    {
        const float ext = .22f, hold = .5f, ret = .3f;
        for (int i = 0; i < st_nvines; i++) {
            StVine *v = &st_vines[i];
            float reach;
            if (v->t < ext)
                reach = st_ease_out(v->t / ext);
            else if (v->t < ext + hold)
                reach = 1.f;
            else
                reach = 1.f - st_ease_in_out(sat((v->t - ext - hold) / ret));
            if (reach <= .001f)
                continue;
            float tx = curX + sinf(v->t * 24.f + v->seed) * 22.f * u * reach;
            float ty = curY + cosf(v->t * 19.f + v->seed * 2.f) * 14.f * u * reach;
            float ex = v->x0 + (tx - v->x0) * reach, ey = v->y0 + (ty - v->y0) * reach;
            float dx = ex - v->x0, dy = ey - v->y0;
            float len = hypotf(dx, dy);
            if (len < 1e-4f)
                len = 1e-4f;
            float nx = -dy / len, ny = dx / len;
            float lifeWave = .4f + .6f * sinf(fminf(1.f, v->t / (ext + hold)) * ST_PI);
            for (int vine = 0; vine < 2; vine++) {
                float sgn = vine ? -1.f : 1.f;
                float wave = sinf(v->t * 11.f + v->seed + vine * 2.2f) * (46.f + vine * 14.f) * u * reach * lifeWave;
                float bend = sgn * sinf(v->t * 20.f + v->seed + vine) * (20.f + 12.f * vine) * u * reach;
                float cx1 = (v->x0 + ex) * .5f + nx * (wave + sgn * 26.f * u * reach);
                float cy1 = (v->y0 + ey) * .5f + ny * (wave + sgn * 26.f * u * reach) - 30.f * u * reach;
                float tipx = ex + nx * bend, tipy = ey + ny * bend;
                float ws = (.55f + .45f * reach) * u;
                st_quad(v->x0, v->y0, cx1, cy1, tipx, tipy, 11.f * ws, .12f, .35f, .12f, 1.f);
                st_quad(v->x0, v->y0, cx1, cy1, tipx, tipy, 7.5f * ws, .30f, .68f, .23f, 1.f);
                st_quad(v->x0, v->y0, cx1, cy1, tipx, tipy, 2.6f * ws, .58f, .89f, .43f, 1.f);
                float ang = atan2f(tipy - cy1, tipx - cx1);
                float ls = 20.f * (.55f + .45f * reach) * u;
                st_ellipse(tipx, tipy, ls * .58f, ls * .34f, ang + .3f * sgn + sinf(v->t * 18.f + vine) * .4f,
                           .49f, .84f, .35f, 1.f, 0);
            }
        }
    }

    /* Rayons (Lance-Soleil, Hydrocanon). */
    for (int i = 0; i < st_nbeams; i++) {
        StBeam *b = &st_beams[i];
        if (b->t < b->charge) {
            float c = sat(b->t / b->charge);
            float r = (8.f + 30.f * c + 4.f * sinf(b->t * 30.f)) * u;
            if (b->style == 1) {
                st_fx_glow(b->x0, b->y0, r * 3.4f, 1.f, .85f, .36f, .85f);
                st_fx_glow(b->x0, b->y0, r * 1.3f, 1.f, 1.f, 1.f, .9f);
                st_ring_light(b->x0, b->y0, (48.f - 36.f * c) * u, 3.f * u, 1.f, .93f, .51f, .75f * (1.f - c * .35f));
            } else if (b->style == 2) {
                st_fx_glow(b->x0, b->y0, r * 3.4f, .80f, .48f, 1.f, .85f);
                st_fx_glow(b->x0, b->y0, r * 1.3f, 1.f, .9f, 1.f, .9f);
                st_ring_light(b->x0, b->y0, (54.f - 40.f * c) * u, 3.5f * u, .92f, .70f, 1.f, .8f * (1.f - c * .3f));
                st_ring_light(b->x0, b->y0, (30.f - 20.f * c) * u, 2.5f * u, .55f, .90f, 1.f, .7f * (1.f - c * .3f));
            } else {
                st_fx_glow(b->x0, b->y0, r * 3.4f, .59f, .89f, 1.f, .85f);
                st_fx_glow(b->x0, b->y0, r * 1.3f, 1.f, 1.f, 1.f, .9f);
                st_ring_light(b->x0, b->y0, (48.f - 36.f * c) * u, 3.f * u, .67f, .91f, 1.f, .75f * (1.f - c * .35f));
            }
            continue;
        }
        float f = b->t - b->charge;
        if (f >= b->fire + b->fade)
            continue;
        float grow = st_ease_out(sat(f / .12f));
        float taper = f > b->fire ? 1.f - (f - b->fire) / b->fade : 1.f;
        float pulse = .9f + .1f * sinf(b->t * 46.f);
        float w = (b->style == 1 ? 26.f : 36.f) * u * grow * taper * pulse;
        float x0 = b->x0, y0 = b->y0, x1 = b->tx, y1 = b->ty;
        float dx = x1 - x0, dy = y1 - y0;
        float len = hypotf(dx, dy);
        if (len < 1e-4f)
            len = 1e-4f;
        float nx = -dy / len, ny = dx / len;
        if (b->style == 1) {
            st_line(x0, y0, x1, y1, w * 3.4f, 1.f, .86f, .31f, .26f, 1);
            st_line(x0, y0, x1, y1, w * 1.5f, 1.f, .91f, .30f, .9f, 1);
            st_line(x0, y0, x1, y1, w * .78f, 1.f, .97f, .76f, .95f, 1);
            st_line(x0, y0, x1, y1, w * .36f, 1.f, 1.f, 1.f, 1.f, 1);
            st_fx_glow(x1, y1, w * 4.2f, 1.f, .85f, .36f, .75f * taper);
            st_fx_glow(x1, y1, w * 1.6f, 1.f, 1.f, 1.f, .9f * taper);
        } else if (b->style == 2) {
            static const float widths[4] = {2.3f, 1.4f, .8f, .32f};
            static const float cols[4][3] = {{.48f, .22f, .86f}, {.80f, .48f, 1.f}, {.55f, .90f, 1.f}, {1.f, .96f, 1.f}};
            const float amp = 15.f;
            for (int pass = 0; pass < 4; pass++) {
                float prevx = 0.f, prevy = 0.f;
                for (int sgi = 0; sgi <= 14; sgi++) {
                    float qq = sgi / 14.f;
                    float off = sinf(b->t * 20.f + qq * 13.f + pass * 1.7f + st_time * 3.f) *
                                (4.f + pass * 3.5f) * u * sinf(qq * ST_PI) * taper;
                    float sx2 = x0 + (x1 - x0) * qq + nx * off;
                    float sy2 = y0 + (y1 - y0) * qq + ny * off +
                               cosf(b->t * 14.f + qq * 11.f + pass) * amp * u * sinf(qq * ST_PI) * taper;
                    if (sgi > 0)
                        st_line(prevx, prevy, sx2, sy2, widths[pass] * w * taper, cols[pass][0], cols[pass][1],
                                cols[pass][2], pass == 3 ? .95f : .8f, pass != 0);
                    prevx = sx2, prevy = sy2;
                }
            }
            st_fx_glow(x1, y1, w * 3.2f, .82f, .48f, 1.f, .55f * taper);
            st_fx_glow(x1, y1, w * 1.4f, 1.f, .94f, 1.f, .85f * taper);
            st_ring_light(x1, y1, w * 1.8f * (1.f + .3f * sinf(b->t * 22.f)), w * .22f, .95f, .78f, 1.f, .7f * taper);
        } else {
            static const float widths[4] = {2.1f, 1.35f, .75f, .3f};
            static const float cols[4][3] = {{.118f, .498f, .839f}, {.302f, .722f, .969f}, {.749f, .937f, 1.f}, {1.f, 1.f, 1.f}};
            for (int pass = 0; pass < 4; pass++) {
                float prevx = 0.f, prevy = 0.f;
                for (int sgi = 0; sgi <= 10; sgi++) {
                    float q = sgi / 10.f;
                    float off = sinf(b->t * 26.f + q * 9.f + pass) * (5.f + pass * 2.5f) * u * sinf(q * ST_PI) * taper;
                    float px = x0 + (x1 - x0) * q + nx * off;
                    float py = y0 + (y1 - y0) * q + ny * off - sinf(q * ST_PI) * 8.f * u;
                    if (sgi > 0)
                        st_line(prevx, prevy, px, py, widths[pass] * w * taper, cols[pass][0], cols[pass][1],
                                cols[pass][2], pass == 3 ? .95f : .85f, pass != 0);
                    prevx = px, prevy = py;
                }
            }
            st_fx_glow(x1, y1, w * 2.8f, .59f, .89f, 1.f, .55f * taper);
        }
    }

    /* Jets continus : filet d'eau + halo au départ. */
    for (int i = 0; i < st_nstreams; i++) {
        StStream *st = &st_streams[i];
        if (st->t < st->warm || st->t > st->dur - st->warm)
            continue;
        float k = fminf(1.f, fminf((st->t - st->warm + .01f) * 12.f, (st->dur - st->warm - st->t + .01f) * 12.f));
        if (!st->flame) {
            float env = (.72f + .28f * sinf(st_time * 30.f)) * k;
            st_line(st->x0, st->y0, st->tx, st->ty, 17.f * u * env, .47f, .80f, 1.f, .3f * k, 0);
            st_line(st->x0, st->y0, st->tx, st->ty, 6.5f * u * env, .89f, .98f, 1.f, .42f * k, 0);
            st_fx_glow(st->x0, st->y0, 54.f * u * k, .59f, .89f, 1.f, .5f);
            st_fx_glow(st->x0, st->y0, 26.f * u * k, 1.f, 1.f, 1.f, .65f);
        } else {
            st_fx_glow(st->x0, st->y0, 78.f * u * k, 1.f, .48f, .125f, .55f);
            st_fx_glow(st->x0, st->y0, 36.f * u * k, 1.f, .745f, .25f, .8f);
        }
    }

    /* Projectiles : feuilles, boules de feu, étoile, bulles. */
    for (int i = 0; i < st_nshots; i++) {
        StShot *s = &st_shots[i];
        if (s->t < s->delay)
            continue;
        float p, x, y;
        st_shot_pos(s, &x, &y, &p);
        if (s->kind == ST_SH_LEAF) {
            float r = s->hue == 0 ? .44f : s->hue == 1 ? .56f : .34f;
            float g = s->hue == 0 ? .78f : s->hue == 1 ? .84f : .72f;
            float b = s->hue == 0 ? .31f : s->hue == 1 ? .37f : .25f;
            float sz = s->size * ST_FX_BOOST;
            st_ellipse(x, y, sz * .58f, sz * .32f, s->rot + p * s->vr * 2.4f, r, g, b, 1.f, 0);
        } else if (s->kind == ST_SH_FIREBALL) {
            st_fx_glow(x, y, s->size * 4.2f, 1.f, .48f, .125f, .65f);
            st_fx_glow(x, y, s->size * 2.4f, 1.f, .745f, .25f, .95f);
            st_fx_glow(x, y, s->size * 1.1f, 1.f, 1.f, 1.f, .95f);
        } else if (s->kind == ST_SH_STAR) {
            float rot = s->rot + s->t * s->vr;
            float ss = s->size * ST_FX_BOOST;
            st_fx_glow(x, y, s->size * 5.f, 1.f, .48f, .125f, .5f);
            st_star_fill(x, y, ss, rot, 1.f, .69f, .17f, 1.f);
            st_star_fill(x, y, ss * .64f, rot, 1.f, .89f, .42f, 1.f);
            st_star_fill(x, y, ss * .34f, rot, 1.f, .97f, .82f, 1.f);
        } else if (s->kind == ST_SH_BUBBLE) {
            float wob = sinf(s->t * 7.f + s->wob) * 5.f * u;
            float r = s->size * ST_FX_BOOST * (.85f + .15f * sinf(p * ST_PI));
            st_blend_px(MAX(0, MIN(GW - 1, (int)(x / CW))), MAX(0, MIN(GH - 1, (int)((y + wob) / CH))),
                        .69f, .89f, 1.f, .10f);
            st_ring_light(x, y + wob, r, fmaxf(1.4f, r * .14f), .92f, .98f, 1.f, .92f);
            st_ring_light(x, y + wob, r * .12f, fmaxf(1.2f, r * .24f), 1.f, 1.f, 1.f, .85f);
            st_fx_glow(x - r * .3f, y + wob - r * .32f, r * .24f, 1.f, 1.f, 1.f, .8f);
        } else if (s->kind == ST_SH_ROCK) {
            float rot = s->rot + p * s->vr;
            float sz = s->size * ST_FX_BOOST;
            float sq = .82f + .18f * sinf(s->delay * 31.f + p * 4.f);
            float cr = s->hue ? .64f : .56f, cg = s->hue ? .58f : .48f, cb = s->hue ? .48f : .38f;
            st_ellipse(x, y, sz * 1.05f, sz * .82f * sq, rot, cr * .62f, cg * .62f, cb * .62f, 1.f, 0);
            st_ellipse(x, y, sz * .92f, sz * .7f * sq, rot, cr, cg, cb, 1.f, 0);
            st_ellipse(x - sz * .22f, y - sz * .24f, sz * .36f, sz * .24f, rot, .86f, .82f, .74f, .55f, 0);
        } else if (s->kind == ST_SH_MOON) {
            float pul = 1.f + .08f * sinf(s->t * 16.f);
            float sz = s->size * ST_FX_BOOST * pul;
            st_fx_glow(x, y, s->size * 5.6f, 1.f, .55f, .86f, .6f);
            st_fx_glow(x, y, s->size * 2.8f, 1.f, .82f, .96f, .85f);
            st_ellipse(x, y, sz * 1.0f, sz * 1.0f, 0.f, 1.f, .90f, .98f, .95f, 0);
            st_ring_light(x, y, sz * .86f, fmaxf(1.8f, sz * .18f), 1.f, .58f, .88f, .9f);
            st_ellipse(x + sz * .26f, y - sz * .22f, sz * .38f, sz * .24f, -.6f, 1.f, 1.f, 1.f, .75f, 1);
        } else if (s->kind == ST_SH_SHADOW) {
            float pul = 1.f + .12f * sinf(s->t * 18.f);
            float r = s->size * ST_FX_BOOST * pul;
            st_fx_glow(x, y, r * 3.4f, .45f, .18f, .85f, .55f);
            st_fx_glow(x, y, r * 1.9f, .72f, .40f, 1.f, .8f);
            st_ellipse(x, y, r * 1.05f, r * 1.05f, 0.f, .07f, .03f, .14f, .96f, 0);
            st_ring_light(x, y, r * 1.02f, fmaxf(1.6f, r * .18f), .78f, .52f, 1.f, .85f);
            st_ellipse(x - r * .28f, y - r * .3f, r * .3f, r * .2f, -0.5f, .55f, .34f, .85f, .7f, 1);
        } else if (s->kind == ST_SH_ICE) {
            float sz = s->size * ST_FX_BOOST;
            float ang = atan2f(s->y1 - s->y0, s->x1 - s->x0);
            float tw = .75f + .25f * sinf(s->t * 22.f + s->size);
            st_fx_glow(x, y, sz * 1.8f, .72f, .93f, 1.f, .45f);
            st_ellipse(x, y, sz * 1.25f, sz * .34f * tw, ang, .72f, .93f, 1.f, 1.f, 0);
            st_ellipse(x, y, sz * .95f, sz * .2f * tw, ang, .94f, .99f, 1.f, 1.f, 0);
            st_ellipse(x, y, sz * .34f, sz * .14f, ang, 1.f, 1.f, 1.f, .95f, 1);
        }
    }

    /* Effets chaînés : éclair, vent, morsure, tranchage. */
    for (int i = 0; i < st_narcs; i++) {
        StArc *q = &st_arcs[i];
        if (q->kind == 0) {
            float fade = 1.f - sat((q->t - .12f) / (q->dur - .12f));
            if (fade <= 0.f)
                continue;
            float dx = q->tx - q->x0, dy = q->ty - q->y0;
            float len = fmaxf(hypotf(dx, dy), 1.f);
            float nx = -dy / len, ny = dx / len;
            int flick = (int)(q->t * 36.f);
            float px = q->x0, py = q->y0;
            for (int pass = 0; pass < 3; pass++) {
                px = q->x0, py = q->y0;
                for (int k = 1; k <= 9; k++) {
                    float f = k / 9.f;
                    float rnd = sinf((k * 12.9898f + flick * 7.13f + q->seed + pass * 3.7f) * 1.37f);
                    float off = k == 9 ? 0.f : rnd * 34.f * u * sinf(f * ST_PI);
                    float ex = q->x0 + dx * f + nx * off;
                    float ey = q->y0 + dy * f + ny * off;
                    float w = pass == 0 ? 11.f : pass == 1 ? 5.f : 2.2f;
                    float cr = pass == 0 ? 1.f : pass == 1 ? 1.f : 1.f;
                    float cg = pass == 0 ? .78f : pass == 1 ? .90f : 1.f;
                    float cb = pass == 0 ? .22f : pass == 1 ? .45f : .92f;
                    st_line(px, py, ex, ey, w * u, cr, cg, cb, (pass == 2 ? 1.f : .85f) * fade, pass != 0);
                    px = ex, py = ey;
                }
            }
            st_fx_glow(q->x0, q->y0, 42.f * u, 1.f, .95f, .55f, .8f * fade);
            st_fx_glow(q->tx, q->ty, 46.f * u, 1.f, .95f, .6f, .8f * fade);
        } else if (q->kind == 1) {
            float dx = q->tx - q->x0, dy = q->ty - q->y0;
            float len = fmaxf(hypotf(dx, dy), 1.f);
            float nx = -dy / len, ny = dx / len;
            float env = sat(q->t / .18f) * sat((q->dur - q->t) / .25f);
            if (env <= 0.f)
                continue;
            for (int w = 0; w < 5; w++) {
                float ph = q->t * 7.f - w * .45f + q->seed;
                float amp = (38.f + 10.f * w) * u * env;
                float a0 = q->x0 + (dx * .5f) + nx * sinf(ph) * amp * .5f;
                float a1 = q->y0 + (dy * .5f) + ny * sinf(ph) * amp * .5f - 16.f * u * env;
                float ex = q->x0 + dx * .96f + nx * sinf(ph + 1.4f) * amp;
                float ey = q->y0 + dy * .96f + ny * sinf(ph + 1.4f) * amp - 10.f * u * env;
                float sx0 = q->x0 + dx * .08f + nx * sinf(ph - 1.3f) * amp * .7f;
                float sy0 = q->y0 + dy * .08f + ny * sinf(ph - 1.3f) * amp * .7f;
                float mx = (sx0 + ex) * .5f + nx * sinf(ph + .6f) * amp * .8f;
                float my = (sy0 + ey) * .5f + ny * sinf(ph + .6f) * amp * .8f - 26.f * u * env;
                st_quad(sx0, sy0, mx, my, ex, ey, 4.2f * u, .80f, .95f, 1.f, .38f * env);
                st_quad(sx0, sy0, mx, my, ex, ey, 1.8f * u, 1.f, 1.f, 1.f, .7f * env);
            }
            st_ring_light(q->tx, q->ty, (26.f + 26.f * sat(q->t / q->dur)) * u, 2.5f * u, .86f, .97f, 1.f, .5f * env);
        } else if (q->kind == 2) {
            float snap = sat(q->t / .42f);
            float open = sinf(snap * ST_PI) * .9f;
            if (q->t > .42f)
                open = -.25f * sat(1.f - (q->t - .42f) / .28f);
            float alpha = sat(1.f - (q->t - .42f) / .3f);
            if (alpha <= 0.f)
                continue;
            float r = 66.f * u;
            float cxp = q->tx, cyp = q->ty;
            st_fx_glow(cxp, cyp, r * 1.5f, .32f, .10f, .52f, .55f * alpha);
            for (int jw = 0; jw < 2; jw++) {
                float sgn = jw ? 1.f : -1.f;
                float yb = cyp + sgn * (14.f + open * 46.f) * u;
                float xa = cxp - r, xb = cxp + r;
                float ymid = cyp + sgn * (open * 78.f - 12.f) * u;
                st_quad(xa, ymid + sgn * 12.f * u, cxp, yb - sgn * 40.f * u * (open + .3f), xb, ymid + sgn * 12.f * u,
                        10.f * u, .20f, .06f, .34f, .95f * alpha);
                st_quad(xa, ymid + sgn * 12.f * u, cxp, yb - sgn * 40.f * u * (open + .3f), xb, ymid + sgn * 12.f * u,
                        4.f * u, .66f, .44f, .96f, .85f * alpha);
                for (int tth = 0; tth < 5; tth++) {
                    float tf = (tth + .5f) / 5.f;
                    float tx2 = xa + (xb - xa) * tf;
                    float ty2 = ymid + sgn * 12.f * u - sinf(tf * ST_PI) * (18.f + open * 30.f) * u;
                    st_line(tx2, ty2, tx2 + (tf - .5f) * 8.f * u, ty2 - sgn * 16.f * u * (1.f - .3f * open),
                            4.5f * u, .96f, .92f, 1.f, .95f * alpha, 0);
                }
            }
        } else if (q->kind == 4) {    /* spores */
            float env = sat(q->t / .15f) * sat((q->dur - q->t) / .25f);
            if (env <= 0.f)
                continue;
            float dx = q->tx - q->x0, dy = q->ty - q->y0;
            float len = fmaxf(hypotf(dx, dy), 1.f);
            float nx = -dy / len, ny = dx / len;
            st_fx_glow(q->tx, q->ty, 64.f * u * env, .52f, .90f, .32f, .35f * env);
            for (int k = 0; k < 14; k++) {
                float pr = fmodf(fmodf(q->t / q->dur * 1.25f + k / 14.f, 1.f) + 1.f, 1.f);
                float wob = sinf(q->t * 9.f + k * 2.1f + q->seed) * (26.f + 12.f * (k % 3)) * u * sinf(pr * ST_PI);
                float px = q->x0 + dx * pr + nx * wob;
                float py = q->y0 + dy * pr + ny * wob - sinf(pr * ST_PI) * 22.f * u;
                float sz = (8.f + 5.f * (k % 3)) * u * (.6f + .5f * sinf(pr * ST_PI));
                int c = k % 3;
                st_fx_glow(px, py, sz * 2.4f, c == 0 ? .58f : c == 1 ? .84f : .72f,
                           c == 0 ? .92f : c == 1 ? .96f : .55f, c == 0 ? .30f : c == 1 ? .38f : .95f, .85f * env);
            }
        } else if (q->kind == 5) {    /* dragon */
            float env = sat(q->t / .12f) * sat((q->dur - q->t) / .22f);
            if (env <= 0.f)
                continue;
            float p = sat(q->t / (q->dur * .78f));
            float dx = q->tx - q->x0, dy = q->ty - q->y0;
            float len = fmaxf(hypotf(dx, dy), 1.f);
            float nx = -dy / len, ny = dx / len;
            for (int strand = 0; strand < 3; strand++) {
                float prevx = 0.f, prevy = 0.f;
                for (int k = 0; k <= 16; k++) {
                    float f = k / 16.f;
                    if (f > p)
                        break;
                    float amp = (34.f - strand * 9.f) * u * env;
                    float off = sinf(f * 9.f - q->t * 13.f + strand * 2.1f + q->seed) * amp;
                    float ex = q->x0 + dx * f + nx * off;
                    float ey = q->y0 + dy * f + ny * off + cosf(f * 6.f - q->t * 9.f + strand) * 12.f * u * env;
                    if (k > 0) {
                        float w = (strand == 0 ? 9.f : strand == 1 ? 5.f : 2.2f) * u;
                        st_line(prevx, prevy, ex, ey, w, strand == 0 ? .35f : strand == 1 ? .48f : .90f,
                                strand == 0 ? .34f : strand == 1 ? .80f : .98f,
                                strand == 0 ? .95f : 1.f, (strand == 0 ? .5f : .85f) * env, strand != 0);
                    }
                    prevx = ex, prevy = ey;
                }
            }
            st_fx_glow(q->x0, q->y0, 40.f * u * env, .42f, .42f, 1.f, .7f * env);
            st_fx_glow(q->tx, q->ty, 58.f * u * env, .55f, .72f, 1.f, .7f * env);
        } else if (q->kind == 6) {    /* sable */
            float env = sat(q->t / .15f) * sat((q->dur - q->t) / .25f);
            if (env <= 0.f)
                continue;
            float dx = q->tx - q->x0, dy = q->ty - q->y0;
            float len = fmaxf(hypotf(dx, dy), 1.f);
            float nx = -dy / len, ny = dx / len;
            st_fx_glow(q->tx, q->ty, 78.f * u * env, .82f, .66f, .36f, .36f * env);
            st_fx_glow(q->tx, q->ty, 40.f * u * env, .98f, .86f, .58f, .45f * env);
            for (int band = 0; band < 6; band++) {
                float f = fmodf(q->t * .9f - band * .15f + 2.f, 1.f);
                float rad = (22.f + 40.f * f) * u * env;
                float ang = q->t * 10.f + band * 1.3f + q->seed;
                float wx = q->x0 + dx * f + nx * sinf(ang) * 34.f * u * env;
                float wy = q->y0 + dy * f + ny * sinf(ang) * 20.f * u * env + cosf(ang) * 12.f * u * env;
                float a2 = env * (1.f - f * .65f) * .8f;
                st_ring_light(wx, wy, rad, 4.6f * u, .86f, .70f, .40f, a2);
                st_ring_light(wx, wy, rad * .55f, 3.2f * u, .98f, .86f, .58f, a2 * .9f);
                st_fx_glow(wx, wy, rad * .5f, .72f, .56f, .30f, .22f * a2);
            }
            float prog = sat(q->t / (q->dur * .78f));
            for (int tr = 0; tr < 3; tr++) {
                float ex = q->x0 + dx * prog, ey = q->y0 + dy * prog;
                float amp = (34.f - tr * 9.f) * u * env;
                float wob = sinf(q->t * 8.f + tr * 1.9f + q->seed);
                float mx = (q->x0 + ex) * .5f + nx * amp * wob;
                float my = (q->y0 + ey) * .5f + ny * amp * wob - 18.f * u * env;
                st_quad(q->x0, q->y0, mx, my, ex, ey, (tr == 0 ? 7.f : tr == 1 ? 4.f : 2.f) * u,
                        tr == 0 ? .58f : tr == 1 ? .82f : .98f, tr == 0 ? .44f : tr == 1 ? .66f : .86f,
                        tr == 0 ? .24f : tr == 1 ? .42f : .58f, (tr == 2 ? .9f : .6f) * env);
            }
        } else {
            float p = sat(q->t / .13f);
            float alpha = 1.f - sat((q->t - .1f) / (q->dur - .1f));
            if (alpha <= 0.f)
                continue;
            float dir = q->seed < .5f ? 1.f : -1.f;
            float r = 74.f * u;
            st_fx_glow(q->tx, q->ty, r * .8f, .88f, .96f, 1.f, .35f * alpha);
            for (int k = 0; k < 3; k++) {
                float off = (k - 1) * 22.f * u;
                float x0 = q->tx - r * dir + off * .3f, y0 = q->ty - r + off;
                float x1 = q->tx + r * dir + off * .3f, y1 = q->ty + r + off;
                float ex = x0 + (x1 - x0) * p, ey = y0 + (y1 - y0) * p;
                st_line(x0, y0, ex, ey, 9.f * u, .62f, .90f, 1.f, .35f * alpha, 1);
                st_line(x0, y0, ex, ey, 4.f * u, .90f, .97f, 1.f, .85f * alpha, 1);
                st_line(x0, y0, ex, ey, 1.6f * u, 1.f, 1.f, 1.f, .95f * alpha, 1);
            }
        }
    }

    /* Particules (halos, flammes, gouttes, feuilles). */
    for (int i = 0; i < st_nparts; i++) {
        StPart *p = &st_parts[i];
        float f = sat(p->life / p->max);
        if (p->kind == ST_PT_GLOW) {
            st_fx_glow(p->x, p->y, p->size * 3.2f, p->cr, p->cg, p->cb, f * p->alpha);
        } else if (p->kind == ST_PT_FLAME) {
            float age = 1.f - f;
            float cr = 1.f, cg = .745f, cb = .25f;
            if (age < .22f) {
                cr = 1.f, cg = .745f, cb = .25f;
            } else if (age < .58f) {
                cr = 1.f, cg = .48f, cb = .125f;
            } else {
                cr = .92f, cg = .24f, cb = .12f;
            }
            float grow = fminf(1.f, age * 5.f + .35f);
            float alpha = fminf(1.f, f * 2.2f) * .9f;
            st_fx_glow(p->x, p->y, p->size * 3.1f * grow, cr, cg, cb, alpha);
            if (age < .3f) {
                st_fx_glow(p->x, p->y, p->size * 1.5f * grow, 1.f, 1.f, 1.f, alpha * .8f);
            } else {
                st_fx_glow(p->x, p->y, p->size * 1.5f * grow, 1.f, .745f, .25f, alpha * .8f);
            }
        } else if (p->kind == ST_PT_DROP) {
            float ang = atan2f(p->vy, p->vx);
            float sp = hypotf(p->vx, p->vy);
            if (sp < 1e-4f)
                sp = 1e-4f;
            float stretch = 1.f + fminf(2.2f, sp / (700.f * u));
            float rx = p->size * ST_FX_BOOST * stretch, ry = p->size * ST_FX_BOOST * .68f;
            float alpha = fminf(1.f, f * 1.9f);
            st_ellipse(p->x, p->y, rx, ry, ang, p->cr, p->cg, p->cb, alpha, 0);
            st_ellipse(p->x + rx * .15f, p->y - ry * .12f, rx * .5f, ry * .36f, ang, .94f, .99f, 1.f, alpha * .8f, 0);
        } else if (p->kind == ST_PT_LEAF) {
            float alpha = fminf(1.f, f * 2.5f);
            float sz = p->size * ST_FX_BOOST;
            st_ellipse(p->x, p->y, sz * .58f, sz * .32f, p->rot + st_time * p->vr * .3f,
                       p->cr, p->cg, p->cb, alpha, 0);
        }
    }
}

/* --- ambiance discrète des autres décors : lucioles, brume, braises, neige,
       reflets, scintillement (le décor ocean a sa propre couche st_draw_sea). --- */

static void st_draw_ambient(void) {
    float vw = GW * CW, vh = GH * CH, u = vh / 900.f;
    int night = st_bg_is("night"), ruins = st_bg_is("ruins");
    int forest = st_bg_is("forest"), bamboo = st_bg_is("bamboo"), swamp = st_bg_is("swamp");
    int cave = st_bg_is("cave"), shore = st_bg_is("shore"), volcano = st_bg_is("volcano");
    int snow = st_bg_is("snowpeak"), roof = st_bg_is("rooftop");
    /* Lucioles qui dérivent lentement, avec un battement doux. */
    if (night || ruins || forest || bamboo || swamp) {
        int n = night ? 7 : ruins ? 6 : forest ? 8 : bamboo ? 5 : 7;
        static const float lc[5][3] = {
            {.82f, .88f, .48f}, {.86f, .94f, .78f}, {.80f, .92f, .58f},
            {.82f, .88f, .48f}, {.84f, .94f, .58f},
        };
        int ci = night ? 0 : ruins ? 1 : forest ? 2 : bamboo ? 3 : 4;
        for (int k = 0; k < n; k++) {
            float x = fmodf(fmodf(st_amb[k][0] + st_time * .005f * (st_amb[k][4] + .3f), 1.f) + 1.f, 1.f) * vw +
                      sinf(st_time * .6f + st_amb[k][3]) * 26.f * u;
            /* Au-dessus du sol (y = 0,50 à 0,94), pas dans le ciel. */
            float y = (.50f + .44f * st_amb[k][1] + sinf(st_time * .4f + st_amb[k][3] * 1.7f) * .03f) * vh;
            float pul = .5f + .5f * sinf(st_time * 1.7f + st_amb[k][3] * 2.f);
            st_glow(x, y, (7.f + 5.f * st_amb[k][2]) * u, lc[ci][0], lc[ci][1], lc[ci][2], .10f + .26f * pul);
            st_glow(x, y, 2.4f * u, 1.f, 1.f, .78f, .35f + .35f * pul);
        }
    }
    /* Scintillement de quelques étoiles (nuit, ruines). */
    if (night || ruins) {
        for (int k = 0; k < 9; k++) {
            float x = st_amb[k][0] * vw;
            float y = st_amb[k][1] * .42f * vh;
            float pul = powf(.5f + .5f * sinf(st_time * (.7f + st_amb[k][2]) + st_amb[k][3]), 3.f);
            st_glow(x, y, 4.5f * u, .86f, .92f, 1.f, .45f * pul);
        }
    }
    /* Nappes de brume qui dérivent lentement. */
    if (forest || bamboo || swamp) {
        for (int k = 0; k < 3; k++) {
            float x = fmodf(fmodf(st_amb[10 + k][0] + st_time * .004f * (st_amb[10 + k][4] + .2f), 1.f) + 1.f, 1.f) * vw;
            /* Niveau de brume par décor : sur le sol (forêt), sur l'eau (marais),
               au pied des tiges (bambouseraie, y = 389 à 497 px). */
            float mb = forest ? .56f : swamp ? .42f : .36f;
            float ms = forest ? .05f : swamp ? .04f : .05f;
            float y = (mb + ms * k + sinf(st_time * .25f + k * 1.9f) * .015f) * vh;
            float a = .05f + .025f * sinf(st_time * .3f + k * 1.3f);
            st_glow(x, y, (150.f + 40.f * k) * u, .58f, .82f, .72f, a);
        }
    }
    /* Caverne : halos des cristaux qui respirent + gouttes. */
    if (cave) {
        static const float cs[5][5] = {
            {250.f / 1600.f, 604.f / 900.f, .55f, .95f, 1.f},
            {1160.f / 1600.f, 612.f / 900.f, .45f, .90f, 1.f},
            {1410.f / 1600.f, 584.f / 900.f, .72f, .62f, 1.f},
            {500.f / 1600.f, 622.f / 900.f, .68f, .62f, 1.f},
            {860.f / 1600.f, 640.f / 900.f, 1.f, .76f, .45f},
        };
        for (int k = 0; k < 5; k++) {
            float a = .07f + .05f * sinf(st_time * 1.1f + k * 1.7f);
            st_glow(cs[k][0] * vw, cs[k][1] * vh, 85.f * u, cs[k][2], cs[k][3], cs[k][4], a);
        }
        for (int k = 0; k < 4; k++) {
            float y = fmodf(st_amb[16 + k][1] + st_time * .05f * (st_amb[16 + k][4] + .2f), 1.f) * .62f * vh;
            float x = (.15f + .7f * st_amb[16 + k][0]) * vw;
            st_line(x, y, x, y + 9.f * u, fmaxf(1.2f, 2.2f * u), .66f, .90f, .98f, .3f, 1);
        }
    }
    /* Plage : reflets de lune qui glissent sur l'eau. */
    if (shore) {
        for (int k = 0; k < 10; k++) {
            float x = (.62f + (st_amb[k][0] - .5f) * .16f + sinf(st_time * .55f + st_amb[k][3]) * .018f) * vw;
            float y = (.385f + .021f * k + sinf(st_time * .9f + k * 1.1f) * .006f) * vh;
            float len = (26.f + 40.f * st_amb[k][2]) * u;
            float a = .10f + .28f * (.5f + .5f * sinf(st_time * 1.3f + st_amb[k][3] * 2.f));
            st_line(x - len, y, x + len, y, fmaxf(1.4f, 3.f * u), 1.f, .93f, .80f, a, 1);
        }
    }
    /* Volcan : braises qui montent + lueur du cratère qui pulse. */
    if (volcano) {
        for (int k = 0; k < 16; k++) {
            float pr = fmodf(fmodf(st_amb[k][1] + st_time * .02f * (st_amb[k][4] + .35f), 1.f) + 1.f, 1.f);
            float x = (.30f + .38f * st_amb[k][0] + sinf(st_time * 1.1f + k * 1.9f) * .018f * pr) * vw;
            float y = (.38f - .34f * pr) * vh;
            float fade = sinf(pr * ST_PI);
            st_glow(x, y, (5.f + 5.f * st_amb[k][2]) * u, 1.f, .56f, .20f, .30f * fade);
            st_glow(x, y, 2.2f * u, 1.f, .82f, .42f, .55f * fade);
        }
        st_glow(.475f * vw, .40f * vh, 70.f * u, 1.f, .58f, .22f, .10f + .06f * sinf(st_time * .9f));
    }
    /* Neige : flocons qui tombent + aurore qui ondule. */
    if (snow) {
        for (int k = 0; k < 18; k++) {
            float x = fmodf(fmodf(st_amb[k][0] + st_time * .006f * (st_amb[k][4] + .3f) +
                                  sinf(st_time * .5f + st_amb[k][3]) * .012f, 1.f) + 1.f, 1.f) * vw;
            float y = fmodf(fmodf(st_amb[k][1] + st_time * .018f * (st_amb[k][4] + .35f), 1.f) + 1.f, 1.f) * vh;
            st_glow(x, y, (4.f + 3.f * st_amb[k][2]) * u, .88f, .94f, 1.f, .30f);
        }
        st_glow(.38f * vw + sinf(st_time * .3f) * 60.f * u, .2f * vh, 150.f * u, .35f, .88f, .70f, .045f + .02f * sinf(st_time * .5f));
        st_glow(.68f * vw + sinf(st_time * .25f + 2.f) * 70.f * u, .27f * vh, 140.f * u, .78f, .48f, .88f, .035f + .015f * sinf(st_time * .45f + 1.f));
    }
    /* Toits de ville : nuages bas et fenêtres qui clignotent. */
    if (roof) {
        for (int k = 0; k < 2; k++) {
            float x = fmodf(fmodf(st_amb[k][0] + st_time * .008f * (st_amb[k][4] + .25f), 1.f) + 1.f, 1.f) * vw;
            float y = (.20f + .09f * k) * vh;
            st_glow(x, y, 130.f * u, .62f, .50f, .62f, .04f);
        }
        static const float win[3][2] = {{.17f, .44f}, {.48f, .36f}, {.74f, .48f}};
        for (int k = 0; k < 3; k++) {
            float a = .5f + .5f * sinf(st_time * (.7f + .25f * k) + k * 2.1f);
            a = a > .72f ? (a - .72f) / .28f : 0.f;
            st_glow(win[k][0] * vw, win[k][1] * vh, 10.f * u, 1.f, .86f, .52f, .38f * a);
        }
    }
}

/* --- ambiance sous-marine (décor « ocean ») : algues, poissons, bulles ------- */

static void st_draw_sea(void) {
    float vw = GW * CW, vh = GH * CH, u = vh / 900.f;
    /* Rayons de lumière qui descendent de la surface. */
    for (int s = 0; s < 5; s++) {
        float x0 = vw * (.12f + .19f * s) + sinf(st_time * .22f + s * 1.7f) * 34.f * u;
        float x1 = x0 + 220.f * u + sinf(st_time * .18f + s) * 46.f * u;
        st_line(x0, -10.f, x1, vh, 42.f * u, .55f, .86f, .93f, .035f, 1);
        st_line(x0, -10.f, x1, vh, 16.f * u, .70f, .92f, .97f, .045f, 1);
    }
    /* Algues : lanières qui ondulent depuis le fond marin. */
    for (int k = 0; k < ST_SEA_KELP; k++) {
        float bx = st_kelp[k][0] * vw;
        float h = st_kelp[k][1] * u;
        int blades = (int)st_kelp[k][2];
        float ph = st_kelp[k][3], lean = st_kelp[k][4];
        for (int b = 0; b < blades; b++) {
            float off = (b - (blades - 1) * .5f) * 15.f * u + sinf(ph + b * 2.3f) * 6.f * u;
            float len = h * (.62f + .14f * sinf(ph * 1.3f + b * 1.9f) + .16f * b / fmaxf(1.f, (float)(blades - 1)));
            float sway = sinf(st_time * .85f + ph + b * .7f) * (16.f + len * .17f);
            float x0 = bx + off;
            float mx = x0 + lean * u * .4f + sway * .4f;
            float my = vh + 8.f * u - len * .55f;
            float tx = x0 + lean * u + sway;
            float ty = vh + 8.f * u - len;
            float w = (5.5f + (b & 1) * 1.5f) * u;
            st_quad(x0, vh + 8.f * u, mx, my, tx, ty, w * 2.1f, .06f, .24f, .22f, .85f);
            st_quad(x0, vh + 8.f * u, mx, my, tx, ty, w, .16f, .50f, .42f, .9f);
            st_ellipse(tx, ty, w * 1.5f, w * .7f, atan2f(ty - my, tx - mx) + .4f,
                       .24f, .62f, .50f, .85f, 0);
        }
    }
    /* Poissons : corps ovale, queue qui bat, œil clair. */
    static const float fcol[3][3] = {{.58f, .80f, .88f}, {.26f, .62f, .60f}, {.90f, .60f, .32f}};
    for (int k = 0; k < ST_SEA_FISH; k++) {
        float dir = st_fish[k][3] < 0.f ? -1.f : 1.f;
        float px = fmodf(fmodf(st_fish[k][0] + dir * st_time * st_fish[k][2], 1.f) + 1.f, 1.f) * vw;
        float py = (st_fish[k][1] + sinf(st_time * .55f + st_fish[k][4]) * .030f) * vh;
        float sz = st_fish[k][5] * u;
        float rx = sz * 1.35f, ry = sz * .56f;
        float wig = sinf(st_time * 5.6f + st_fish[k][4]);
        int ci = (int)st_fish[k][6] % 3;
        float cr = fcol[ci][0], cg = fcol[ci][1], cb = fcol[ci][2];
        float qx = px - dir * rx * 1.02f;
        float qy = py + wig * ry * .45f;
        st_ellipse(qx, qy, rx * .52f, ry * .85f, dir * .35f + wig * .25f, cr * .72f, cg * .72f, cb * .72f, .95f, 0);
        st_ellipse(px, py, rx, ry, dir * -.06f, cr * .48f, cg * .52f, cb * .54f, .95f, 0);
        st_ellipse(px, py, rx * .92f, ry * .82f, dir * -.06f, cr, cg, cb, .95f, 0);
        st_ellipse(px - dir * rx * .12f, py - ry * .32f, rx * .58f, ry * .3f, dir * -.06f, 1.f, 1.f, 1.f, .32f, 0);
        st_ellipse(px - dir * rx * .08f, py - ry * .95f, rx * .32f, ry * .42f, dir * .5f,
                   cr * .78f, cg * .78f, cb * .78f, .9f, 0);
        st_glow(px + dir * rx * .55f, py - ry * .12f, fmaxf(2.2f, 3.4f * u), .92f, .98f, 1.f, .85f);
        st_blend_px((int)((px + dir * rx * .55f) / CW), (int)((py - ry * .12f) / CH), .06f, .10f, .14f, .95f);
    }
    /* Bulles qui remontent vers la surface. */
    for (int k = 0; k < ST_SEA_BUBBLES; k++) {
        float by = fmodf(fmodf(st_bub[k][1] - st_time * st_bub[k][2], 1.f) + 1.f, 1.f) * vh;
        float bx = st_bub[k][0] * vw + sinf(st_time * 1.1f + k * 1.9f) * 9.f * u;
        float rr = st_bub[k][3] * u;
        float fade = sat(by / (vh * .18f)) * .55f;
        st_ring_light(bx, by, rr, fmaxf(1.2f, rr * .28f), .66f, .90f, .96f, fade);
    }
}

static void st_draw(void) {
    memcpy(st_fb, st_bgmap, (size_t)GW * GH * sizeof *st_fb);
    if (st_bg_is_ocean())
        st_draw_sea();
    else
        st_draw_ambient();
    for (int ai = 0; ai < ST_N; ai++)
        if (st_def[ai].dex)
            st_geometry(&st_a[ai], ai);
    for (int ai = 0; ai < ST_N; ai++) {
        if (!st_def[ai].dex)
            continue;
        StActor *a = &st_a[ai];
        float lift = sat((a->hopPx + a->hover) / (a->divH * 1.1f));
        float k = a->k;
        float rx = a->divW * .78f * k * (1.f - .24f * lift) * .5f;
        float ry = a->divH * .17f * k * (1.f - .38f * lift) * .5f;
        st_darken(a->cx, a->groundY + a->hover - a->divH * .17f * k * .16f, rx, ry, .82f - .32f * lift);
    }
    int order[ST_N] = {0, 1, 2};
    for (int i = 0; i < ST_N; i++)
        for (int j = i + 1; j < ST_N; j++)
            if (st_a[order[j]].z < st_a[order[i]].z) {
                int tmp = order[i];
                order[i] = order[j];
                order[j] = tmp;
            }
    for (int k = 0; k < ST_N; k++)
        if (st_def[order[k]].dex)
            st_draw_actor(order[k]);
    st_draw_fx();
}

static void st_init(void) {
    float vw = GW * CW, vh = GH * CH;
    float narrow = vw / vh < .9f ? .72f : 1.f;
    st_load_atlas();
    st_bg_sel = st_nbg > 0 ? MAX(0, MIN(st_nbg - 1, st_bg_sel)) : 0;
    for (int ai = 0; ai < ST_N; ai++)
        st_make_def(ai);
    st_time = 0.f;
    st_nextAttackAt = 1.6f;
    st_nshots = st_nstreams = st_nbeams = st_nvines = st_narcs = st_nrings = st_nparts = 0;
    st_seed = 0x51f15e5du;
    for (int ai = 0; ai < ST_N; ai++) {
        StActor *a = &st_a[ai];
        const StDef *d = &st_def[ai];
        memset(a, 0, sizeof *a);
        a->attackKind = -1;
        if (!d->dex)
            continue;
        a->x = d->px, a->z = d->pz, a->targetX = d->px, a->targetZ = d->pz;
        if (st_airborne(d))
            a->y = a->targetY = st_range(.15f, .65f);
        a->walkDir = 1.f, a->face = d->facing, a->gazeIdx = 4, a->fireBoost = 1.f;
        a->attackKind = -1;
        a->moveIndex = (int)(st_rf() * 3.f) % 3;
        a->nextWander = 1.f + st_rf() * 2.6f;
        a->nextAttack = (2.2f + st_rf() * 4.2f) * 100.f / st_attack_pct;
        float base = vh * .00115f * narrow;
        a->divW = d->vbw * base;
        a->divH = d->vbh * base;
        a->hopPhase = st_rf() * 6.f;
        st_geometry(a, ai);
    }
    unsigned keep = st_seed;
    st_seed = 9173u;
    for (int k = 0; k < ST_MAX_POLLEN; k++) {
        st_pollen[k][0] = st_rf();
        st_pollen[k][1] = st_rf();
        st_pollen[k][2] = st_rf() * ST_TAU;
        st_pollen[k][3] = .25f + st_rf() * .5f;
    }
    for (int k = 0; k < ST_AMBIENT_LEAVES; k++) {
        st_aleaf[k][0] = st_rf();
        st_aleaf[k][1] = st_rf();
        st_aleaf[k][2] = .7f + st_rf() * .7f;
        st_aleaf[k][3] = st_rf() * ST_TAU;
        st_aleaf[k][4] = .25f + st_rf() * .35f;
        st_aleaf[k][5] = (st_rf() - .5f) * 2.f;
    }
    for (int k = 0; k < ST_AMB_N; k++) {
        st_amb[k][0] = st_rf();
        st_amb[k][1] = st_rf();
        st_amb[k][2] = st_rf();
        st_amb[k][3] = st_rf() * ST_TAU;
        st_amb[k][4] = st_rf();
    }
    for (int k = 0; k < ST_SEA_FISH; k++) {
        st_fish[k][0] = st_rf();
        st_fish[k][1] = .16f + st_rf() * .64f;
        st_fish[k][2] = .014f + st_rf() * .022f;
        st_fish[k][3] = st_rf() < .5f ? -1.f : 1.f;
        st_fish[k][4] = st_rf() * ST_TAU;
        st_fish[k][5] = 11.f + st_rf() * 8.f;
        st_fish[k][6] = (float)((int)(st_rf() * 3.f) % 3);
    }
    for (int k = 0; k < ST_SEA_KELP; k++) {
        st_kelp[k][0] = (k + .5f) / ST_SEA_KELP + (st_rf() - .5f) * .05f;
        st_kelp[k][1] = 80.f + st_rf() * 140.f;
        st_kelp[k][2] = (float)(2 + (int)(st_rf() * 3.f));
        st_kelp[k][3] = st_rf() * ST_TAU;
        st_kelp[k][4] = (st_rf() - .5f) * 26.f;
    }
    for (int k = 0; k < ST_SEA_BUBBLES; k++) {
        st_bub[k][0] = st_rf();
        st_bub[k][1] = st_rf();
        st_bub[k][2] = .018f + st_rf() * .028f;
        st_bub[k][3] = 2.5f + st_rf() * 3.5f;
    }
    st_seed = keep;
    free(st_fb);
    st_fb = malloc((size_t)GW * GH * sizeof *st_fb);
    if (!st_fb)
        exit(1);
    st_build_bgmap();
}

static void starters_scene(bool first) {
    float dt = lg_clock(first);
    pace = 33000;
    if (first || st_reload || GW != st_bgw || GH != st_bgh || !st_fb) {
        st_reload = 0;
        st_init();
    }
    if (dt > .06f)
        dt = .06f;
    if (dt > 0.f)
        st_simulate(dt);
    st_draw();
    for (int j = 0; j < GH; j++)
        for (int i = 0; i < GW; i++) {
            uint32_t key = st_fb[(size_t)j * GW + i];
            cell(i, j, (char)(key >> 24), ((key >> 16) & 255) / 255.f,
                 ((key >> 8) & 255) / 255.f, (key & 255) / 255.f);
        }
}
