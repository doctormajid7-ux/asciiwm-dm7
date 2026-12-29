// Greedy Diamond Branchless RT - by IOchair (https://www.shadertoy.com/view/scXBzf)
// License: CC BY-NC-SA 4.0 - https://creativecommons.org/licenses/by-nc-sa/4.0/
// Adapted for fullscreen background use: smoothed mouse-follow orbit,
// live dispersion fire / caustics / glow and quality presets.
export default `// =====================================================================
//  Greedy Diamond — Branchless HWSS + Tensor-Fiber + Bimodal SA Caustics
//  Left: Emerald (Step) | Center: Diamond (Round Brilliant) | Right: Ruby (Asscher)
//  Mouse drag to orbit camera.
// =====================================================================

#define PI               3.14159265359
#ifndef K_MAX
#define K_MAX            6      // Unrolled internal bounces (camera gem)
#endif
#ifndef HWSS_BUNDLES
#define HWSS_BUNDLES     2      // 2 × vec4 = 8 stratified wavelengths
#endif
#define ANNEAL_DAMP      0.28   // Fiber annealing gate damping γ_k ∈ [0, 1]
#define DELTA_LB         0.16   // Conservative escape rate lower bound
#define A_MIN            0.92   // Conservative survival lower bound
#define TAIL_SAFETY      0.85   // Tail fusion safety margin (< 1.0)

#define SA_WARP_STEPS    4      // Two-stage quenched SA warp iterations
#define CAUSTIC_R        2.30   // Near-field radial cutoff
#define CAUSTIC_FALLOFF  1.05   // Gaussian radial attenuation
#define CAUSTIC_DISP_K   9.0    // Relative Cauchy dispersion separator
#define CAUSTIC_LAMBDA_Q 0.52   // Bounded fractional soft-tail energy loss ∈ [0, 1]

#define KEY_L0 normalize(vec3( 0.58, 0.66,  0.48))
#define KEY_L1 normalize(vec3(-0.66, 0.52,  0.54))
#define KEY_L2 normalize(vec3( 0.12, 0.88, -0.46))
#define KEY_L3 normalize(vec3(-0.35, 0.26, -0.90))

// ---- Compact NaN-free helpers ----
float pow4f(float x) { float x2 = x * x; return x2 * x2; }
float pow5f(float x) { float x2 = x * x; return x2 * x2 * x; }
vec4  pow5v(vec4  x) { vec4  x2 = x * x; return x2 * x2 * x; }
vec2  trig(float a)  { return vec2(cos(a), sin(a)); }
mat2  rot2(float a)  { vec2 t = trig(a); return mat2(t.x, -t.y, t.y, t.x); } // R_y(+a) on (x,z)
vec2  cMul(vec2 a, vec2 b) { return vec2(a.x * b.x - a.y * b.y, a.x * b.y + a.y * b.x); }
mat3  tr3(mat3 m) { return mat3(m[0].x, m[1].x, m[2].x, m[0].y, m[1].y, m[2].y, m[0].z, m[1].z, m[2].z); }
float tailAlphaSafe() { return clamp(TAIL_SAFETY * (DELTA_LB / (1.0 - (1.0 - DELTA_LB) * A_MIN)), 0.0, 1.0); }

mat3 gemWorldToLocal(float a, float tilt) {
    vec2 ta = trig(a), tt = trig(tilt);
    // mA rotates (x,z) by -a around +Y, i.e., mA|_{xz} == rot2(-a)
    return mat3(ta.x, 0.0, ta.y, 0.0, 1.0, 0.0, -ta.y, 0.0, ta.x)
         * mat3(1.0, 0.0, 0.0, 0.0, tt.x, tt.y, 0.0, -tt.y, tt.x);
}

// ---- Procedural noise (marble veins & micro-grain) ----
float h21(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
float vNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f *= f * (3.0 - 2.0 * f);
    return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
               mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm3(vec2 p) {
    float v = 0.0, a = 0.5; mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 3; ++i) { v += a * vNoise(p); p = m * p * 2.03 + 1.7; a *= 0.5; }
    return v;
}

// ---- Spectral sensitivity & gem optical fits ----
vec3 wavelengthToRGB(float lam) {
    float r1 = (lam - 0.610) / 0.052, r2 = (lam - 0.440) / 0.028;
    float g  = (lam - 0.542) / 0.052, b  = (lam - 0.458) / 0.040;
    return vec3(exp(-r1 * r1) + 0.16 * exp(-r2 * r2), exp(-g * g), exp(-b * b));
}
vec3 causticSpectralRGB(float lam) {
    float r1 = (lam - 0.618) / 0.040, r2 = (lam - 0.425) / 0.024;
    float g  = (lam - 0.536) / 0.038, b  = (lam - 0.455) / 0.035;
    return vec3(exp(-r1 * r1) + 0.24 * exp(-r2 * r2), exp(-g * g), exp(-b * b));
}
void spectralWeights(vec4 lam, bool pure, out vec3 w0, out vec3 w1, out vec3 w2, out vec3 w3) {
    w0 = pure ? causticSpectralRGB(lam.x) : wavelengthToRGB(lam.x);
    w1 = pure ? causticSpectralRGB(lam.y) : wavelengthToRGB(lam.y);
    w2 = pure ? causticSpectralRGB(lam.z) : wavelengthToRGB(lam.z);
    w3 = pure ? causticSpectralRGB(lam.w) : wavelengthToRGB(lam.w);
    vec3 n = 1.0 / max(w0 + w1 + w2 + w3, vec3(1e-4));
    w0 *= n; w1 *= n; w2 *= n; w3 *= n;
}
vec4 gemIOR(int id, vec4 lam) {
    vec3 p = mix(mix(vec3(2.4173, 2.3786, 0.01342), vec3(1.5791, 1.5667, 0.00429), float(id == 1)),
                     vec3(1.7681, 1.7521, 0.00555), float(id == 2));
    return p.x + (p.y + p.z / (lam * lam) - p.x) * uFireBoost;
}
vec4 gemSigmaA(int id, vec4 lam) {
    vec4 dg = (lam - 0.528) / 0.052, db = (lam - 0.440) / 0.040;
    vec4 sEm = 0.10 + 2.35 * (1.0 - exp(-dg * dg));
    vec4 sRb = 0.14 + 2.80 * (1.0 - clamp(smoothstep(0.575, 0.640, lam) + 0.18 * exp(-db * db), 0.0, 1.0));
    return mix(mix(vec4(0.018), sEm, float(id == 1)), sRb, float(id == 2));
}

// ---- Studio HDR environment & seamless cyclorama backdrop ----
vec3 sampleEnv(vec3 dir) {
    vec3 d = normalize(dir);
    float az = atan(d.z, d.x);
    vec3 col = mix(vec3(0.018, 0.020, 0.028), vec3(0.055, 0.062, 0.085), smoothstep(-0.2, 0.9, d.y));
    col += vec3(3.6, 3.55, 3.45) * smoothstep(0.030, 0.004, abs(d.y - 0.72));
    col += vec3(4.5, 4.6, 4.8)   * pow(max(0.0, cos(az * 2.0 + 0.35)), 42.0) * smoothstep(-0.12, 0.05, d.y) * smoothstep(0.86, 0.62, d.y);
    col += vec3(2.8, 2.75, 2.9)  * smoothstep(0.055, 0.008, abs(d.y - 0.25 + 0.35 * sin(az * 3.0)));
    col += vec3(11.0, 10.6, 9.8) * smoothstep(0.968, 0.996, dot(d, KEY_L0))
         + vec3( 8.5,  9.4, 11.5)* smoothstep(0.968, 0.996, dot(d, KEY_L1))
         + vec3(10.0, 10.0, 10.2)* smoothstep(0.972, 0.997, dot(d, KEY_L2))
         + vec3( 5.0,  5.3,  6.2)* smoothstep(0.965, 0.995, dot(d, KEY_L3))
         + vec3(0.32, 0.34, 0.40)* exp(-abs(d.y + 0.03) * 14.0);
    return col;
}
vec3 evalBackdrop(vec3 rd) {
    vec3 d = normalize(rd);
    vec3 col = mix(vec3(0.011, 0.014, 0.023), vec3(0.030, 0.035, 0.052), smoothstep(-0.20, 0.68, d.y));
    col += vec3(0.032, 0.034, 0.048) * exp(-pow((d.y - 0.03) * 5.2, 2.0));        // soft horizon band
    col += vec3(0.055, 0.044, 0.032) * pow4f(clamp(dot(d, KEY_L0), 0.0, 1.0));    // warm key halo
    col += vec3(0.028, 0.042, 0.072) * pow4f(clamp(dot(d, KEY_L1), 0.0, 1.0));    // cool fill halo
    return col;
}
vec3 envAmbientFill(int id) {
    return mix(mix(vec3(0.45, 0.46, 0.50), vec3(0.36, 0.42, 0.38), float(id == 1)), vec3(0.42, 0.35, 0.36), float(id == 2));
}

// ---- Branchless Tensor-Fiber Gemstone Geometry (1 + 8 × 9 = 73 slots) ----
struct PolyState { float tEnter, tExit, missMask; vec3 nEnter, nExit; };
struct StepFiber { vec4 g, cIn, cY, pIn, pY; };
struct GemFiber  { float wStep, wRound; StepFiber st; };

GemFiber makeGemFiber(int id) {
    float wS = float(id != 0), wA = float(id == 2);
    StepFiber st = StepFiber(
        mix(vec4(0.78, 1.08, 1.08, 0.025),    vec4(0.88, 0.88, 1.06, 0.025),    wA),
        mix(vec4(0.08, 0.19, 0.34, 0.0),      vec4(0.09, 0.21, 0.37, 0.0),      wA),
        mix(vec4(0.110, 0.185, 0.240, 0.0),   vec4(0.130, 0.230, 0.300, 0.0),   wA),
        mix(vec4(0.17, 0.42, 0.78, 0.0),      vec4(0.22, 0.52, 0.88, 0.0),      wA),
        mix(vec4(-0.260, -0.520, -0.820, 0.0),vec4(-0.320, -0.620, -0.860, 0.0),wA));
    return GemFiber(wS, 1.0 - wS, st);
}
void pushPlaneMasked(inout PolyState s, vec3 ro, vec3 rd, vec4 pl, float wAct) {
    float denom = dot(pl.xyz, rd), dist = pl.w - dot(pl.xyz, ro);
    float enRaw = float(denom < -1e-6), exRaw = float(denom > 1e-6), parRaw = 1.0 - enRaw - exRaw;
    float t = dist / (denom + parRaw);
    float updEn = wAct * enRaw * float(t > s.tEnter), updEx = wAct * exRaw * float(t < s.tExit);
    s.tEnter = updEn > 0.5 ? t : s.tEnter; s.nEnter = updEn > 0.5 ? pl.xyz : s.nEnter;
    s.tExit  = updEx > 0.5 ? t : s.tExit;  s.nExit  = updEx > 0.5 ? pl.xyz : s.nExit;
    s.missMask = max(s.missMask, wAct * parRaw * float(dist < 0.0));
}
vec4 makeTriPlane(vec3 a, vec3 b, vec3 c) {
    vec3 n = normalize(cross(b - a, c - a)); n *= 1.0 - 2.0 * float(dot(n, a) < 0.0); return vec4(n, dot(n, a));
}
vec4 makeStepPlane(vec2 h, float r0, float y0, float r1, float y1, float cSign) {
    float dr = r0 - r1, dy = cSign * (y1 - y0);
    vec3 n = normalize(vec3(h.x * dy, cSign * dr, h.y * dy)); return vec4(n, dot(n, vec3(h.x * r0, y0, h.y * r0)));
}
vec3 stepSectorFiber(int i, vec4 g) {
    float isDiag = float(i >= 4), isZ = float(i >= 2), sgn = 1.0 - 2.0 * mod(float(i), 2.0), sy = 1.0 - 2.0 * float(i >= 6);
    vec2 h = mix(mix(vec2(sgn, 0.0), vec2(0.0, sgn), isZ), vec2(sgn, sy) * 0.70710678, isDiag);
    return vec3(h, mix(mix(g.x, g.y, isZ), g.z, isDiag));
}
float gemValidMask(PolyState s) { return (1.0 - s.missMask) * float(s.tEnter <= s.tExit) * float(s.tExit > 0.0); }

PolyState intersectGemFiber(GemFiber gf, vec3 ro, vec3 rd) {
    PolyState s = PolyState(-1e4, 1e4, 0.0, vec3(0.0, 1.0, 0.0), vec3(0.0, -1.0, 0.0));
    const float R = 1.00, rg = 0.018, rt = 0.53, ab = 0.60213859, ap = 0.71122167;
    float hc = rg + (R - rt) * tan(ab), hp = rg + R * tan(ap), c225 = cos(PI * 0.125), c1125 = cos(PI * 0.0625);
    float ym = rg + 0.5 * (hc - rg), rm = 0.5 * (R + rt) / c225, yp = -rg - 0.75 * (hp - rg), rp = 0.25 * R / c225;
    float dB = R * sin(ab) + rg * cos(ab), dP = R * sin(ap) + rg * cos(ap), dG = R * c1125, rTop = rt * c225;
    float wS = gf.wStep, wR = gf.wRound; StepFiber st = gf.st;

    pushPlaneMasked(s, ro, rd, vec4(0.0, 1.0, 0.0, mix(hc, st.cY.z, wS)), 1.0);
    for (int i = 0; i < 8; ++i) {
        float phi = float(i) * (PI * 0.25), psi = phi + PI * 0.125;
        vec2 vp = trig(phi), vs = trig(psi), vn = trig(phi + PI * 0.25), t1 = trig(phi + PI * 0.0625), t2 = trig(psi + PI * 0.0625);
        vec3 sec = stepSectorFiber(i, st.g), h = vec3(sec.xy, 0.0); float r0 = sec.z, sg = st.g.w;

        vec3 A1 = vec3(R * vp.x, rg, R * vp.y), B = vec3(R * vs.x, rg, R * vs.y), C = vec3(rm * vs.x, ym, rm * vs.y), A2 = vec3(R * vn.x, rg, R * vn.y);
        vec3 LA1 = vec3(R * vp.x, -rg, R * vp.y), LB = vec3(R * vs.x, -rg, R * vs.y), LC = vec3(rp * vs.x, yp, rp * vs.y), LA2 = vec3(R * vn.x, -rg, R * vn.y);

        pushPlaneMasked(s, ro, rd, mix(vec4(sin(ab) * vp.x,  cos(ab), sin(ab) * vp.y, dB), vec4(h.x, 0.0, h.y, r0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(vec4(sin(ap) * vp.x, -cos(ap), sin(ap) * vp.y, dP), makeStepPlane(h.xy, r0,           sg, r0 - st.cIn.x, st.cY.x,  1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(makeStepPlane(vs, rm, ym, rTop, hc, 1.0),           makeStepPlane(h.xy, r0 - st.cIn.x, st.cY.x, r0 - st.cIn.y, st.cY.y, 1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(vec4(t1.x, 0.0, t1.y, dG),                          makeStepPlane(h.xy, r0 - st.cIn.y, st.cY.y, r0 - st.cIn.z, st.cY.z, 1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(vec4(t2.x, 0.0, t2.y, dG),                          makeStepPlane(h.xy, r0,          -sg, r0 - st.pIn.x, st.pY.x, -1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(makeTriPlane(A1, B, C),                             makeStepPlane(h.xy, r0 - st.pIn.x, st.pY.x, r0 - st.pIn.y, st.pY.y, -1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, mix(makeTriPlane(B, A2, C),                             makeStepPlane(h.xy, r0 - st.pIn.y, st.pY.y, r0 - st.pIn.z, st.pY.z, -1.0), wS), 1.0);
        pushPlaneMasked(s, ro, rd, makeTriPlane(LA1, LB, LC), wR);
        pushPlaneMasked(s, ro, rd, makeTriPlane(LB, LA2, LC), wR);
    }
    return s;
}

// ---- Branchless HWSS + Fiber-Annealed Gem Tracer ----
vec3 exitEnv(vec3 dPerp, vec3 n, vec3 grazing, mat3 l2w, float iorK, float cosTk, float canK) {
    vec3 tk = iorK * dPerp - cosTk * n; tk *= inversesqrt(max(dot(tk, tk), 1e-8));
    return sampleEnv(l2w * normalize(mix(grazing, tk, canK)));
}
vec3 traceGemHWSS(int id, GemFiber gf, mat3 l2w, vec3 ro, vec3 rd, vec3 nEntry, vec4 lam4) {
    vec4 ior = gemIOR(id, lam4), sigmaA = gemSigmaA(id, lam4), f0 = (ior - 1.0) / (ior + 1.0); f0 *= f0;
    vec3 w0, w1, w2, w3; spectralWeights(lam4, false, w0, w1, w2, w3);

    vec4 R_in = f0 + (1.0 - f0) * pow5f(1.0 - clamp(dot(-rd, nEntry), 0.0, 1.0));
    vec3 accum = (w0 * R_in.x + w1 * R_in.y + w2 * R_in.z + w3 * R_in.w) * sampleEnv(l2w * reflect(rd, nEntry));
    vec4 trapped = clamp(1.0 - R_in, 0.0, 1.0);
    vec3 d = refract(rd, nEntry, 1.0 / (0.5 * (ior.y + ior.z))); d *= inversesqrt(max(dot(d, d), 1e-8));
    vec3 p = ro;

    for (int k = 0; k < K_MAX; ++k) {
        PolyState h = intersectGemFiber(gf, p, d);
        float valid = (1.0 - h.missMask) * step(h.tExit, 1e3) * step(1e-5, h.tExit);
        trapped *= exp(-sigmaA * (max(h.tExit, 0.0) * valid));
        p += d * (max(h.tExit, 0.0) * valid);
        vec3 n = faceforward(h.nExit, d, h.nExit);

        float cosI = clamp(dot(-d, n), 0.0, 1.0);
        vec4 sin2t = ior * ior * max(0.0, 1.0 - cosI * cosI), canOut = step(sin2t, vec4(1.0));
        vec4 cosT = sqrt(max(vec4(0.0), 1.0 - sin2t)), R_out = f0 + (1.0 - f0) * pow5v(1.0 - cosT);
        vec4 escape = canOut * clamp(1.0 - R_out, 0.0, 1.0) * valid, emit = trapped * escape;
        vec3 dPerp = d + cosI * n, grazing = dPerp * inversesqrt(max(dot(dPerp, dPerp), 1e-8));

        accum += w0 * emit.x * exitEnv(dPerp, n, grazing, l2w, ior.x, cosT.x, canOut.x)
               + w1 * emit.y * exitEnv(dPerp, n, grazing, l2w, ior.y, cosT.y, canOut.y)
               + w2 * emit.z * exitEnv(dPerp, n, grazing, l2w, ior.z, cosT.z, canOut.z)
               + w3 * emit.w * exitEnv(dPerp, n, grazing, l2w, ior.w, cosT.w, canOut.w);

        float u = float(k) / float(K_MAX);
        trapped *= (1.0 - escape) * clamp(1.0 - u * u * ANNEAL_DAMP, 0.0, 1.0) * valid;
        d = reflect(d, n);
    }
    return accum + (w0 * trapped.x + w1 * trapped.y + w2 * trapped.z + w3 * trapped.w) * (tailAlphaSafe() * envAmbientFill(id));
}

// ---- Scene layout & Prior-Guided Bimodal SA Ribbon Caustics ----
vec3  gemCenter(int id) { return vec3((float(id == 2) - float(id == 1)) * 2.40, 0.05, 0.0); }
float gemBoundR(int id) { return mix(mix(1.15, 1.48, float(id == 1)), 1.38, float(id == 2)); }
bool  hitSphere(vec3 ro, vec3 rd, vec3 c, float r) { vec3 oc = ro - c; float b = dot(oc, rd), h = b * b - (dot(oc, oc) - r * r); return h >= 0.0 && (-b + sqrt(max(h, 0.0))) > 0.0; }

float facetHardPrior(vec2 q, float wStep) {
    float r2 = dot(q, q), r = sqrt(r2 + 1e-4);
    vec2 z = q / r, z2 = cMul(z, z), z4 = cMul(z2, z2), z8 = cMul(z4, z4), q2 = q * q;
    float pRound = pow4f(clamp(0.5 + 0.5 * z8.x, 0.0, 1.0)) * smoothstep(0.16, 0.52, r);
    float m4 = sqrt(sqrt(dot(q2, q2) + 1e-4)), bDiff = (q2.x - q2.y) / (r2 + 0.06);
    float pStep = clamp(0.66 * pow5f(clamp(0.5 + 0.5 * cos((m4 - 0.52) * 18.0), 0.0, 1.0))
                      + 0.54 * exp(-bDiff * bDiff * 14.0) * smoothstep(0.22, 0.60, r), 0.0, 1.0);
    return mix(pRound, pStep, wStep);
}
vec2 lightWaveCurl(vec2 u, vec2 lm, float wL, float freq, float ph, out float e) {
    vec2 p = u - lm * 0.50; float d2 = dot(p, p), r = sqrt(d2 + 0.025);
    vec2 vr = p / r, vc = vec2(-vr.y, vr.x); float a = r * freq + ph; e = wL * exp(-d2 * 0.85);
    return (vc * (0.56 * sin(a)) + vr * (0.44 * cos(a))) * e;
}
vec2 fiberCausticWarp(vec2 q, float wStep, float dDisp, vec2 l0, vec2 l1, vec2 l2, vec2 l3, vec4 lCosW) {
    float pHard = facetHardPrior(q, wStep), r0 = length(q), temp = 1.0;
    vec2 u = q * (1.0 + 0.34 * dDisp);
    for (int s = 0; s < SA_WARP_STEPS; ++s) {
        float fs = float(s), r2 = dot(u, u), r = sqrt(r2 + 0.025), e0, e1, e2, e3, phD = 2.2 * dDisp + fs * 0.45;
        vec2 z = u / r, z2 = cMul(z, z), z4 = cMul(z2, z2), z8 = cMul(z4, z4), u2 = u * u;
        vec2 fL = lightWaveCurl(u, l0, lCosW.x, 4.3, phD, e0)       + lightWaveCurl(u, l1, lCosW.y, 4.6, phD + 1.1, e1)
                + lightWaveCurl(u, l2, lCosW.z, 3.9, phD + 2.3, e2) + lightWaveCurl(u, l3, lCosW.w, 5.0, phD - 0.7, e3);
        vec2 zBend  = rot2(0.45 * dDisp + 0.30 * fs) * mix(z8, z4, wStep);
        vec2 fRound = vec2(-zBend.y, zBend.x) * (0.30 * exp(-r2 * 0.48)) + z * (0.24 * (1.0 - r * r) * exp(-r2 * 0.68));
        vec2 sN     = u * u2; sN *= inversesqrt(max(dot(sN, sN), 1e-4));
        vec2 fStep  = sN * (0.34 * sin(sqrt(sqrt(dot(u2, u2) + 1e-4)) * 9.0 + 1.4 * dDisp) * exp(-r2 * 0.42))
                    + vec2(-zBend.y, zBend.x) * (0.14 * exp(-r2 * 0.55));
        float dE = (e0 + e1 + e2 + e3) * 0.55 + zBend.x * 0.28 + (pHard - 0.35) * 0.50;
        float gate = 1.0 / (1.0 + exp(-clamp(dE / max(temp, 0.065), -14.0, 14.0)));
        u += (fL + mix(fRound, fStep, wStep)) * (0.245 * exp(-r0 * r0 * 0.22) * (0.50 + 0.50 * temp) * (0.40 + 0.85 * gate));
        temp *= mix(0.48, 0.37, step(1.5, fs)); // 1.0 → 0.48 → 0.18 → 0.065
    }
    return u;
}
vec3 evalAreaLightCone(vec2 u, vec2 l0, vec2 l1, vec2 l2, vec2 l3, vec4 w) {
    vec2 p = u * 0.65, d0 = p - l0, d1 = p - l1, d2 = p - l2, d3 = p - l3;
    return vec3(4.8, 3.8, 2.4) * (w.x * exp(-dot(d0, d0) * 0.78)) + vec3(2.2, 4.2, 6.0) * (w.y * exp(-dot(d1, d1) * 0.78))
         + vec3(3.4, 3.5, 3.8) * (w.z * exp(-dot(d2, d2) * 0.70)) + vec3(3.6, 2.2, 4.6) * (w.w * exp(-dot(d3, d3) * 0.90))
         + vec3(0.32, 0.34, 0.40) * exp(-dot(u, u) * 0.35);
}
vec3 evalCausticFoldLam(vec2 q, float wStep, float dDisp, float sig, float pLen, float pHard, vec2 l0, vec2 l1, vec2 l2, vec2 l3, vec4 lW) {
    const float eps = 0.011, invEps = 90.909091;
    vec2 u0 = fiberCausticWarp(q, wStep, dDisp, l0, l1, l2, l3, lW);
    vec2 dx = (fiberCausticWarp(q + vec2(eps, 0.0), wStep, dDisp, l0, l1, l2, l3, lW) - u0) * invEps;
    vec2 dy = (fiberCausticWarp(q + vec2(0.0, eps), wStep, dDisp, l0, l1, l2, l3, lW) - u0) * invEps;
    float detJ = dx.x * dy.y - dx.y * dy.x, j2 = detJ * detJ, g2 = dot(dx, dx) + dot(dy, dy);
    float aniso = g2 / (g2 + 0.14), piGate = clamp(0.18 + 0.82 * pHard * aniso, 0.0, 1.0);
    // Shared-window bimodal split: soft veil (σ_s=0.26) + quenched hard cusp (σ_h=0.026)
    float wSoft = (1.0 - CAUSTIC_LAMBDA_Q * piGate) * 0.24 / (1.0 + j2 / (0.26 * 0.26));
    float wHard = (0.38 + 0.86 * piGate) * (0.76 * exp(-j2 / (0.026 * 0.026)) * aniso
                                          + 0.24 * exp(-j2 / (0.072 * 0.072)) * (0.45 + 0.55 * pHard));
    vec3 rS = evalAreaLightCone(u0, l0, l1, l2, l3, lW);
    float pk = max(rS.r, max(rS.g, rS.b));
    return (rS * wSoft + rS * (0.95 + 0.85 * pk / (1.5 + pk)) * wHard) * exp(-sig * pLen);
}
vec3 traceGemCausticRibbon(int id, GemFiber gf, vec3 pFloor, float spin, out float occOut) {
    vec3 gc = gemCenter(id), toG = gc - pFloor;
    float bR = gemBoundR(id), a = spin + float(id) * 0.7;
    mat2 rA = rot2(-a); // matches gemWorldToLocal mA|_{xz}
    vec2 pRel = pFloor.xz - gc.xz, fp = mix(vec2(1.0), gf.st.g.xy, gf.wStep), q = (rA * pRel) / fp;
    float r = length(q);

    vec2 shP = rA * (pRel + KEY_L0.xz * 0.22), qb = abs(shP) - (mix(vec2(0.72, 1.00), vec2(0.82), float(id == 2)) - 0.22);
    occOut = 0.64 * smoothstep(0.42, -0.32, mix(length(shP) - 0.88, length(max(qb, 0.0)) + min(max(qb.x, qb.y), 0.0) - 0.22, gf.wStep));
    if (r > CAUSTIC_R) return vec3(0.0);

    float dist = length(toG), pHard = facetHardPrior(q, gf.wStep), pathLen = 0.45 + 0.60 * r;
    float solidG = (1.0 - dist * inversesqrt(dist * dist + bR * bR)) * clamp(toG.y / max(dist, 1e-4), 0.0, 1.0);
    float env = exp(-r * r * CAUSTIC_FALLOFF) * smoothstep(CAUSTIC_R, 1.10, r) * solidG * 2.2;
    vec2 l0 = (rA * (-KEY_L0.xz * 0.90)) / fp, l1 = (rA * (-KEY_L1.xz * 0.90)) / fp;
    vec2 l2 = (rA * (-KEY_L2.xz * 0.90)) / fp, l3 = (rA * (-KEY_L3.xz * 0.90)) / fp;
    vec4 lW = vec4(KEY_L0.y, KEY_L1.y, KEY_L2.y, KEY_L3.y), lam4 = vec4(0.435, 0.505, 0.580, 0.655);
    vec4 ior4 = gemIOR(id, lam4), sig4 = gemSigmaA(id, lam4), beer = exp(-sig4 * (pathLen * 0.85));
    float iorH = 0.5 * (ior4.y + ior4.z);
    vec4 dD = clamp(((ior4 - iorH) / max(iorH, 1.0)) * CAUSTIC_DISP_K, vec4(-1.2), vec4(1.2));
    vec3 w0, w1, w2, w3; spectralWeights(lam4, true, w0, w1, w2, w3);

    vec3 rib = w0 * evalCausticFoldLam(q, gf.wStep, dD.x, sig4.x, pathLen, pHard, l0, l1, l2, l3, lW)
             + w1 * evalCausticFoldLam(q, gf.wStep, dD.y, sig4.y, pathLen, pHard, l0, l1, l2, l3, lW)
             + w2 * evalCausticFoldLam(q, gf.wStep, dD.z, sig4.z, pathLen, pHard, l0, l1, l2, l3, lW)
             + w3 * evalCausticFoldLam(q, gf.wStep, dD.w, sig4.w, pathLen, pHard, l0, l1, l2, l3, lW);
    vec3 tail = w0 * beer.x + w1 * beer.y + w2 * beer.z + w3 * beer.w;
    return (rib * (uCausticGain * smoothstep(0.08, 0.42, r)) + tail * (tailAlphaSafe() * uTailGlow)) * env;
}

// ---- Luxury Nero-Marquina Marble Tray & Champagne-Gold Inlay ----
vec3 shadeFloor(vec3 p, vec3 rd, float spin) {
    vec2 q = p.xz, bq = abs(q) - vec2(4.10, 1.70);
    float dTray = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0) - 0.55;
    float inTray = smoothstep(0.028, -0.028, dTray);
    float trayAO = 1.0 - 0.30 * exp(-max(dTray, 0.0) * 5.0) * step(0.0, dTray);

    // Double inlaid champagne-gold border + subtle divider ticks between gems
    float rim1 = smoothstep(0.026, 0.005, abs(dTray));
    float rim2 = smoothstep(0.016, 0.003, abs(dTray + 0.16));
    float tick = smoothstep(0.014, 0.003, abs(abs(q.x) - 1.20)) * smoothstep(2.10, 2.04, abs(q.y)) * smoothstep(1.42, 1.50, abs(q.y));
    float gold = clamp(rim1 + 0.72 * rim2 + 0.65 * tick, 0.0, 1.0);

    // Domain-warped dark marble veins + fine stone micro-grain
    float w = fbm3(q * 0.52 + vec2(1.3, -0.7)), f = fbm3(q * 0.85 + w * 1.45);
    float v1 = smoothstep(0.065, 0.008, abs(sin((q.x * 0.55 + q.y * 0.35 + f * 3.4) * 2.1)));
    float v2 = smoothstep(0.090, 0.012, abs(sin((q.x * -0.35 + q.y * 0.65 + w * 2.8) * 1.7 + 1.2)));
    float vein = clamp(v1 * 0.72 + v2 * 0.34, 0.0, 1.0), grain = vNoise(q * 52.0) - 0.5;

    // Stone base + soft key-light pools + soft-compressed studio Fresnel reflection
    vec3 ref = reflect(rd, vec3(0.0, 1.0, 0.0)), eRef = sampleEnv(ref); eRef /= 1.0 + 0.35 * eRef;
    float fres = 0.026 + 0.14 * pow5f(1.0 - max(ref.y, 0.0));
    float pool = exp(-dot(q * vec2(0.24, 0.44), q * vec2(0.24, 0.44)));
    vec3 stone = mix(vec3(0.010, 0.012, 0.018), vec3(0.021, 0.024, 0.034) + grain * 0.004, inTray);
    stone += vec3(0.068, 0.064, 0.058) * (vein * mix(0.22, 0.85, inTray));
    stone += (vec3(0.024, 0.021, 0.018) * KEY_L0.y + vec3(0.014, 0.018, 0.028) * KEY_L1.y) * pool;
    stone += eRef * fres * (0.76 + 0.45 * vein) * mix(0.55, 1.0, inTray);

    vec3 brass = vec3(0.92, 0.72, 0.36) * (0.20 + 0.90 * eRef + vec3(0.28, 0.24, 0.18) * smoothstep(0.0, 1.0, KEY_L0.y));
    vec3 base  = mix(stone, brass, gold) * trayAO;

    float floorOcc = 1.0; vec3 caustic = vec3(0.0);
    for (int id = 0; id < 3; ++id) {
        float occ = 0.0;
        caustic  += traceGemCausticRibbon(id, makeGemFiber(id), p, spin, occ);
        floorOcc *= 1.0 - occ;
    }
    return mix(base * floorOcc + caustic, evalBackdrop(rd), smoothstep(5.0, 18.0, length(q)));
}

vec3 acesToneMap(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 uv = (fragCoord - 0.5 * iResolution.xy) / iResolution.y;
    float yaw   = iMouse.z > 0.0 ? (iMouse.x / iResolution.x - 0.5) * 4.2 : 0.0;
    float pitch = iMouse.z > 0.0 ? mix(0.20, 1.15, iMouse.y / iResolution.y) : 0.66;

    vec3 ro = vec3(0.0, sin(pitch), cos(pitch)) * 6.9; ro.xz = rot2(yaw) * ro.xz;
    vec3 fwd = normalize(vec3(0.0, -0.10, 0.0) - ro), right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 rd = normalize(fwd + (uv.x * right + uv.y * cross(right, fwd)) * 1.02);

    vec3 col = evalBackdrop(rd);
    float spin = iTime * 0.48, bestT = 1e9, tf = (-0.92 - ro.y) / min(rd.y, -1e-4);
    if (rd.y < -1e-4 && tf > 0.0) { bestT = tf; col = shadeFloor(ro + rd * tf, rd, spin); }

    int hitId = -1; GemFiber hitGf = makeGemFiber(0); mat3 hitL2W = mat3(1.0);
    vec3 localRd = vec3(0.0), localHit = vec3(0.0), localN = vec3(0.0, 1.0, 0.0);
    for (int id = 0; id < 3; ++id) {
        vec3 gc = gemCenter(id);
        if (!hitSphere(ro, rd, gc, gemBoundR(id))) continue;
        mat3 w2l = gemWorldToLocal(spin + float(id) * 0.7, mix(0.16, 0.12, float(id != 0)));
        vec3 lro = w2l * (ro - gc), lrd = w2l * rd;
        GemFiber gf = makeGemFiber(id); PolyState h = intersectGemFiber(gf, lro, lrd);
        if (gemValidMask(h) > 0.5 && h.tEnter > 0.0 && h.tEnter < bestT) {
            bestT = h.tEnter; hitId = id; hitGf = gf; hitL2W = tr3(w2l);
            localRd = lrd; localHit = lro + lrd * h.tEnter; localN = faceforward(h.nEnter, lrd, h.nEnter);
        }
    }
    if (hitId >= 0) {
#if HWSS_BUNDLES == 2
        col = 0.5 * (traceGemHWSS(hitId, hitGf, hitL2W, localHit, localRd, localN, vec4(0.430, 0.500, 0.570, 0.640))
                   + traceGemHWSS(hitId, hitGf, hitL2W, localHit, localRd, localN, vec4(0.465, 0.535, 0.605, 0.675)));
#else
        col = traceGemHWSS(hitId, hitGf, hitL2W, localHit, localRd, localN, vec4(0.445, 0.520, 0.595, 0.670));
#endif
    }
    col = acesToneMap(col * 1.15 * (1.0 - 0.18 * dot(uv, uv)));
    fragColor = vec4(pow(max(col, 0.0), vec3(1.0 / 2.2)), 1.0);
}`;
