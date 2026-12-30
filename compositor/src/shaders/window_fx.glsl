//_DEFINES_
#if defined(EXTERNAL)
#extension GL_OES_EGL_image_external : require
#endif
precision highp float;
#if defined(EXTERNAL)
uniform samplerExternalOES tex;
#else
uniform sampler2D tex;
#endif
uniform float alpha;
varying vec2 v_coords;
#if defined(DEBUG_FLAGS)
uniform float tint;
#endif
uniform float u_progress;
uniform float u_style;
uniform vec4 u_clip;

float fx_hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

vec2 fx_hash2(vec2 p) {
    return vec2(fx_hash(p), fx_hash(p + vec2(37.1, 17.3)));
}

float fx_noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = fx_hash(i), b = fx_hash(i + vec2(1.0, 0.0));
    float c = fx_hash(i + vec2(0.0, 1.0)), d = fx_hash(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// A sheet folded in four vertical panels, pressing itself shut.
vec4 paper_fold(vec2 uv, float t) {
    float panels = 4.0;
    float squeeze = 1.0 - 0.93 * pow(t, 1.5);
    float x = (uv.x - 0.5) / max(squeeze, 0.04) + 0.5;
    float inside = step(0.0, x) * step(x, 1.0);
    float cx = clamp(x, 0.0, 1.0);
    vec2 suv = vec2(cx, uv.y + 0.018 * sin(cx * 34.0 + t * 8.0) * t);
    vec4 c = texture2D(tex, suv);
    float panel = floor(cx * panels);
    float cell = fract(cx * panels);
    float crease = abs(cell * 2.0 - 1.0);
    float shade = 0.58 + 0.42 * smoothstep(0.0, 0.8, crease);
    shade *= mod(panel, 2.0) < 0.5 ? 1.0 : 0.82;
    float amount = min(1.0, t * 3.0);
    c.rgb *= mix(1.0, shade, amount);
    float edge = 1.0 - smoothstep(0.0, 0.16, 1.0 - crease);
    c.rgb += vec3(0.10, 0.10, 0.12) * c.a * edge * amount * 0.7;
    float fade = 1.0 - smoothstep(0.86, 1.0, t);
    return c * inside * fade;
}

// The window catches fire along a noisy front and burns away behind it.
// `clip` is the window body in uv space: flames stay off the shadow and the
// transparent margin around the baked picture.
vec4 fire_burn(vec2 uv, float t, vec4 clip) {
    float coarse = fx_noise(uv * vec2(9.0, 6.0));
    float fine = fx_noise(uv * vec2(31.0, 21.0) + vec2(0.0, t * 6.0));
    float n = coarse * 0.65 + fine * 0.35;
    float front = 1.18 - t * 1.38 + (n - 0.5) * 0.26;
    float d = uv.y - front;
    if (d > 0.0) {
        return vec4(0.0);
    }
    vec4 c = texture2D(tex, uv);
    float inwin = step(clip.x, uv.x) * step(uv.x, clip.z)
        * step(clip.y, uv.y) * step(uv.y, clip.w) * step(0.02, c.a);
    float depth = -d;
    float band = 0.045 + 0.035 * fine;
    float heat = 1.0 - smoothstep(0.0, band, depth);
    float charred = 1.0 - smoothstep(0.0, band * 3.2, depth);
    c.rgb *= mix(1.0, 0.22, charred * 0.75);
    vec3 fire = mix(vec3(0.62, 0.07, 0.01), vec3(1.0, 0.42, 0.05), smoothstep(0.25, 0.62, heat));
    fire = mix(fire, vec3(1.0, 0.84, 0.32), smoothstep(0.62, 0.86, heat));
    fire = mix(fire, vec3(1.0, 0.97, 0.82), smoothstep(0.88, 1.0, heat));
    float flicker = 0.82 + 0.18 * fx_noise(vec2(uv.x * 48.0, uv.y * 16.0 + t * 40.0));
    float k = smoothstep(0.0, 0.8, heat) * inwin;
    c.rgb = mix(c.rgb, fire * flicker, k);
    c.a = mix(c.a, 1.0, k);
    float spark = step(0.985, fx_hash(floor(uv * vec2(90.0, 60.0)) + floor(t * 12.0)))
        * (1.0 - smoothstep(0.0, 0.16, depth)) * inwin;
    c.rgb += vec3(1.0, 0.62, 0.2) * spark * 0.9 * c.a;
    return c;
}

// The window pours down into a thin wavy stream, like a genie into a lamp.
vec4 genie(vec2 uv, float t) {
    float k = smoothstep(0.0, 1.0, t);
    float h = mix(1.0, 0.05, k);
    float top = 1.0 - h;
    float inside = step(top, uv.y);
    float r = clamp((uv.y - top) / h, 0.0, 1.0);
    float taper = mix(1.0, 1.0 - 0.78 * smoothstep(0.15, 1.0, r), k);
    float width = mix(1.0, 0.12, k) * max(taper, 0.05);
    float cx = 0.5 + 0.035 * sin(r * 9.0 + k * 5.0) * k * r;
    float x = (uv.x - cx) / max(width, 0.02) + 0.5;
    float side = smoothstep(0.0, 0.03, x) * (1.0 - smoothstep(0.97, 1.0, x));
    vec4 c = texture2D(tex, vec2(clamp(x, 0.0, 1.0), r));
    c.rgb *= mix(1.0, 0.78 + 0.22 * smoothstep(0.25, 1.0, r), k);
    float fade = 1.0 - smoothstep(0.90, 1.0, t);
    return c * inside * side * fade;
}

// The window gathers into a wobbling drop and falls away.
vec4 water_drop(vec2 uv, float t) {
    float k = smoothstep(0.0, 1.0, t);
    vec2 c = vec2(0.5, 0.5 + 0.40 * k * k);
    float R = mix(0.5, 0.09, k);
    vec2 rel = uv - c;
    vec2 n = rel / R;
    float pinch = mix(1.25, 0.82, smoothstep(-0.7, 0.6, n.y));
    float m = length(vec2(n.x * pinch, n.y));
    vec2 q = rel / (2.0 * R) + 0.5;
    float dist = length(rel) / max(R, 0.02);
    float wave = sin(dist * 14.0 - t * 18.0) * 0.05 * t * (1.0 - t * 0.5);
    q += normalize(rel + vec2(1e-4)) * wave;
    float box = step(0.0, q.x) * step(q.x, 1.0) * step(0.0, q.y) * step(q.y, 1.0);
    vec4 c4 = texture2D(tex, clamp(q, 0.0, 1.0));
    float shape = 1.0 - smoothstep(0.86, 1.0, m);
    float show = smoothstep(0.0, 0.18, t);
    float alpha = mix(1.0, shape, show) * box;
    float rim = smoothstep(0.70, 0.98, m) * shape * show;
    c4.rgb += vec3(0.35, 0.42, 0.5) * rim * 0.45 * c4.a;
    alpha *= 1.0 - smoothstep(0.88, 1.0, t);
    return c4 * alpha;
}

// The picture breaks into glass shards that spin, fall and fade.
vec4 shattered_glass(vec2 uv, float t) {
    vec2 grid = vec2(7.0, 5.0);
    vec2 g = uv * grid;
    vec2 base = floor(g);
    vec2 f = g - base;
    float d1 = 8.0;
    float d2 = 8.0;
    vec2 site = base;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 o = vec2(float(i), float(j));
            vec2 cell = base + o;
            vec2 r = fx_hash2(cell) * 0.7 + 0.15;
            vec2 diff = o + r - f;
            float d = dot(diff, diff);
            if (d < d1) {
                d2 = d1;
                d1 = d;
                site = cell;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    vec2 rnd = fx_hash2(site + vec2(5.1, 9.2));
    vec2 rnd2 = fx_hash2(site + vec2(41.3, 13.9));
    vec2 center = site + fx_hash2(site) * 0.7 + 0.15;
    vec2 local = g - center;
    vec2 move = (rnd - 0.5) * vec2(1.5, 1.1) * t
        + vec2(0.0, 1.3 * t * t)
        + (rnd2 - 0.5) * 0.3 * t;
    float angle = (rnd2.x - 0.5) * 3.2 * t;
    float cs = cos(angle);
    float sn = sin(angle);
    vec2 moved = local - move;
    vec2 spun = vec2(cs * moved.x + sn * moved.y, -sn * moved.x + cs * moved.y);
    vec2 suv = (center + spun) / grid;
    float inside = step(0.0, suv.x) * step(suv.x, 1.0) * step(0.0, suv.y) * step(suv.y, 1.0);
    float edge = sqrt(d2) - sqrt(d1);
    float gap = smoothstep(0.0, 0.10 + 0.20 * t, edge);
    float show = smoothstep(0.0, 0.12, t);
    float mask = mix(1.0, gap, show);
    vec4 c = texture2D(tex, clamp(suv, 0.0, 1.0));
    float crack = 1.0 - smoothstep(0.0, 0.06 + 0.08 * t, edge);
    c.rgb += vec3(0.85, 0.93, 1.0) * crack * 0.35 * show * (1.0 - t) * c.a;
    float fade = 1.0 - smoothstep(0.62, 1.0, t);
    return c * mask * fade * inside;
}

void main() {
    float t = clamp(u_progress, 0.0, 1.0);
    vec4 color;
    if (u_style < 0.5) {
        color = paper_fold(v_coords, t);
    } else if (u_style < 1.5) {
        color = fire_burn(v_coords, t, u_clip);
    } else if (u_style < 2.5) {
        color = genie(v_coords, t);
    } else if (u_style < 3.5) {
        color = water_drop(v_coords, t);
    } else {
        color = shattered_glass(v_coords, t);
    }
    gl_FragColor = color * alpha;
}
