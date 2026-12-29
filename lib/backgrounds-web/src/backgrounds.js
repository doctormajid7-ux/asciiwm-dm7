import { bufferA as midnightBuffer, image as midnightImage } from '../shaders/midnightDrive.js';
import saharaSource from '../shaders/sahara.js';
import greedyDiamondSource from '../shaders/greedyDiamond.js';

export const COMMON_OPTIONS = [
  { key: 'speed', label: 'Vitesse', min: 0, max: 2, step: 0.05, value: 1 },
  { key: 'mouseStrength', label: 'Suivi souris', min: 0, max: 1.5, step: 0.05, value: 1 },
  {
    key: 'mouseSmoothing', label: 'Fluidité souris', min: 0, max: 0.6, step: 0.01, value: 0.14,
    format: (v) => (v === 0 ? 'instantané' : `${Math.round(v * 1000)} ms`),
  },
  {
    key: 'resolutionScale', label: "Qualité d'image", min: 0.35, max: 1, step: 0.05, value: 0.7,
    format: (v) => `${Math.round(v * 100)} %`,
  },
  { key: 'brightness', label: 'Luminosité', min: 0.4, max: 2, step: 0.05, value: 1 },
  { key: 'saturation', label: 'Saturation', min: 0, max: 2, step: 0.05, value: 1 },
  {
    key: 'hue', label: 'Teinte', min: -180, max: 180, step: 5, value: 0,
    format: (v) => `${v}°`,
  },
  { key: 'vignette', label: 'Vignette', min: 0, max: 1, step: 0.05, value: 0.25 },
];

export const BACKGROUNDS = {
  midnight: {
    name: 'Midnight Drive',
    author: 'Onicron',
    url: 'https://www.shadertoy.com/view/NcXBzM',
    license: 'CC BY-NC-SA 4.0',
    description: 'Course de nuit sur une route détrempée.',
    passes: [
      {
        id: 'buffer', source: midnightBuffer, buffer: true, mipmap: true,
        defines: (values) => `#define MC_QUALITY ${Math.round(values.sceneQuality)}\n`,
      },
      { id: 'image', source: midnightImage, inputs: { iChannel0: 'buffer' }, final: true },
    ],
    options: [
      {
        key: 'sceneQuality', label: 'Détail de la scène', type: 'select', value: 2, recompile: true,
        choices: [[1, 'Performance'], [2, 'Équilibré'], [3, 'Cinématique']],
      },
      { key: 'rain', label: 'Pluie', min: 0, max: 1, step: 0.05, value: 1 },
    ],
  },
  sahara: {
    name: 'Sahara',
    author: 'Patrice Terrier (objreader)',
    url: 'https://www.shadertoy.com/view/7clBDS',
    license: 'CC BY-NC-SA 4.0',
    description: 'Dunes de sable et caravane au coucher du soleil.',
    startTime: 22,
    passes: [{ id: 'image', source: saharaSource, final: true }],
    options: [
      { key: 'walk', label: 'Marche du dromadaire', min: 0, max: 1, step: 0.05, value: 0.55 },
      { key: 'mist', label: 'Brume de sable', min: 0, max: 2, step: 0.05, value: 1 },
      { key: 'galaxy', label: 'Voie lactée', min: 0, max: 2.5, step: 0.05, value: 1 },
      { key: 'parallax', label: 'Parallaxe souris', min: 0, max: 300, step: 10, value: 120 },
    ],
  },
  diamond: {
    name: 'Greedy Diamond',
    author: 'IOchair',
    url: 'https://www.shadertoy.com/view/scXBzf',
    license: 'CC BY-NC-SA 4.0',
    description: 'Émeraude, diamant et rubis sur un plateau de marbre noir.',
    startTime: 0,
    passes: [{
      id: 'image', source: greedyDiamondSource, final: true,
      defines: (values) => `#define K_MAX ${Math.round(values.gemBounces)}\n` +
        `#define HWSS_BUNDLES ${Math.round(values.gemBundles)}\n`,
    }],
    options: [
      {
        key: 'gemBounces', label: 'Rebonds internes', type: 'select', value: 6, recompile: true,
        choices: [[2, 'Rapide (2)'], [4, 'Moyen (4)'], [6, 'Maximum (6)']],
      },
      {
        key: 'gemBundles', label: 'Qualité spectrale', type: 'select', value: 2, recompile: true,
        choices: [[1, 'Standard'], [2, 'Élevée']],
      },
      {
        key: 'gemFire', label: 'Feu de dispersion', min: 1, max: 6, step: 0.1, value: 3.5,
        format: (v) => v.toFixed(1),
      },
      { key: 'gemCaustics', label: 'Caustiques', min: 0, max: 3, step: 0.05, value: 1.35 },
      {
        key: 'gemGlow', label: 'Lueur résiduelle', min: 0, max: 0.4, step: 0.01, value: 0.1,
        format: (v) => v.toFixed(2),
      },
    ],
  },
};

const PRELUDE = `#version 300 es
precision highp float;
precision highp int;
uniform vec3 iResolution;
uniform float iTime;
uniform float iTimeDelta;
uniform float iFrameRate;
uniform int iFrame;
uniform vec4 iMouse;
uniform vec4 iDate;
uniform sampler2D iChannel0;
uniform sampler2D iChannel1;
uniform sampler2D iChannel2;
uniform sampler2D iChannel3;
uniform float uRain;
uniform vec2 uMouse;
uniform float uParallax;
uniform float uWalk;
uniform float uMist;
uniform float uGalaxy;
uniform float uFireBoost;
uniform float uCausticGain;
uniform float uTailGlow;
out vec4 st_outColor;
#define texture2D texture
`;

const EPILOGUE = `
void main() {
  vec4 color = vec4(0.0, 0.0, 0.0, 1.0);
  mainImage(color, gl_FragCoord.xy);
  st_outColor = color;
}
`;

const VERT_FS = `#version 300 es
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
`;

const POST_FS = `#version 300 es
precision highp float;
uniform sampler2D uTexture;
uniform vec2 uResolution;
uniform float uBrightness;
uniform float uSaturation;
uniform float uHue;
uniform float uVignette;
out vec4 outColor;
vec3 hueRotate(vec3 c, float a) {
  const vec3 k = vec3(0.57735027);
  float ca = cos(a), sa = sin(a);
  return c * ca + cross(k, c) * sa + k * dot(k, c) * (1.0 - ca);
}
void main() {
  vec2 uv = gl_FragCoord.xy / uResolution;
  vec3 c = texture(uTexture, uv).rgb;
  c *= uBrightness;
  float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = mix(vec3(luma), c, uSaturation);
  if (uHue != 0.0) c = hueRotate(c, radians(uHue));
  if (uVignette > 0.0) {
    vec2 q = (uv - 0.5) * vec2(uResolution.x / uResolution.y, 1.0);
    float r = length(q) / 0.72;
    c *= mix(1.0, smoothstep(1.15, 0.25, r), uVignette);
  }
  outColor = vec4(max(c, 0.0), 1.0);
}
`;

function compileShader(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(shader) || 'Erreur de compilation inconnue';
    gl.deleteShader(shader);
    throw new Error(log);
  }
  return shader;
}

function linkProgram(gl, vertexSource, fragmentSource) {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vertexSource);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fragmentSource);
  const program = gl.createProgram();
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const log = gl.getProgramInfoLog(program) || 'Erreur de liaison inconnue';
    gl.deleteProgram(program);
    throw new Error(log);
  }
  return program;
}

/**
 * Moteur de fonds animés WebGL2.
 * Usage :
 *   const fx = new BackgroundFX(canvas, { background: 'midnight' });
 *   fx.setOption('rain', 0.4);
 *   fx.setBackground('sahara');
 */
export class BackgroundFX {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    const gl = canvas.getContext('webgl2', {
      alpha: false,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'high-performance',
    });
    if (!gl) throw new Error('WebGL2 est requis pour afficher les arrière-plans.');
    this.gl = gl;
    this.floatBuffers = !!gl.getExtension('EXT_color_buffer_float');

    this.values = {};
    for (const opt of COMMON_OPTIONS) this.values[opt.key] = opt.value;
    for (const bg of Object.values(BACKGROUNDS)) {
      for (const opt of bg.options) this.values[opt.key] = opt.value;
    }

    this.paused = false;
    this.time = 0;
    this.frame = 0;
    this.lastNow = performance.now();
    this.programs = new Map();
    this.targets = new Map();
    this.triangles = gl.createVertexArray();
    this.blackTexture = this._makeBlackTexture();
    this.postProgram = linkProgram(gl, VERT_FS, POST_FS);
    this.postUniforms = this._uniforms(this.postProgram,
      ['uTexture', 'uResolution', 'uBrightness', 'uSaturation', 'uHue', 'uVignette']);

    this.pointer = { x: 0.5, y: 0.5, targetX: 0.5, targetY: 0.5 };

    this._onPointerMove = (event) => {
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;
      const x = (event.clientX - rect.left) / rect.width;
      const y = 1 - (event.clientY - rect.top) / rect.height;
      this.pointer.targetX = Math.min(1, Math.max(0, x));
      this.pointer.targetY = Math.min(1, Math.max(0, y));
    };
    window.addEventListener('pointermove', this._onPointerMove, { passive: true });

    this.setBackground(options.background || Object.keys(BACKGROUNDS)[0]);
    if (options.options) {
      for (const [key, value] of Object.entries(options.options)) this.setOption(key, value);
    }
    this._resize();
    this._raf = requestAnimationFrame((now) => this._tick(now));
  }

  get backgroundId() {
    return this.backgroundIdState;
  }

  setBackground(id) {
    if (!BACKGROUNDS[id]) throw new Error(`Arrière-plan inconnu : ${id}`);
    this.backgroundIdState = id;
    this.time = BACKGROUNDS[id].startTime || 0;
    this.frame = 0;
    this.lastNow = performance.now();
    this._ensurePasses();
  }

  setOption(key, value) {
    if (this.values[key] === value) return;
    this.values[key] = value;
    let recompile = false;
    for (const bg of Object.values(BACKGROUNDS)) {
      for (const opt of bg.options) {
        if (opt.key === key && opt.recompile) recompile = true;
      }
    }
    if (recompile) {
      for (const [cacheKey, entry] of this.programs) {
        this.gl.deleteProgram(entry.program);
        this.programs.delete(cacheKey);
      }
    }
  }

  getOption(key) {
    return this.values[key];
  }

  /** Pointer position in normalized canvas space: (0,0) bottom-left, (1,1) top-right. */
  setPointer(x, y) {
    this.pointer.targetX = Math.min(1, Math.max(0, Number(x) || 0));
    this.pointer.targetY = Math.min(1, Math.max(0, Number(y) || 0));
  }

  pause(paused = true) {
    this.paused = !!paused;
  }

  togglePause() {
    this.paused = !this.paused;
    return this.paused;
  }

  destroy() {
    cancelAnimationFrame(this._raf);
    window.removeEventListener('pointermove', this._onPointerMove);
    const gl = this.gl;
    for (const entry of this.programs.values()) gl.deleteProgram(entry.program);
    for (const target of this.targets.values()) {
      gl.deleteFramebuffer(target.fbo);
      gl.deleteTexture(target.tex);
    }
    gl.deleteProgram(this.postProgram);
    gl.deleteTexture(this.blackTexture);
    gl.deleteVertexArray(this.triangles);
  }

  // --- interne -------------------------------------------------------------

  _makeBlackTexture() {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 255]));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  _uniforms(program, names) {
    const map = {};
    for (const name of names) map[name] = this.gl.getUniformLocation(program, name);
    return map;
  }

  _ensurePasses() {
    const bg = BACKGROUNDS[this.backgroundIdState];
    for (const pass of bg.passes) {
      if (this.targets.has(pass.id)) continue;
      this.targets.set(pass.id, { fbo: null, tex: null, w: 0, h: 0, mipmap: !!pass.mipmap });
    }
    // Supprime les cibles des autres fonds (inutiles).
    const ids = new Set(bg.passes.map((p) => p.id));
    for (const [id, target] of this.targets) {
      if (!ids.has(id)) {
        if (target.fbo) this.gl.deleteFramebuffer(target.fbo);
        if (target.tex) this.gl.deleteTexture(target.tex);
        this.targets.delete(id);
      }
    }
  }

  _getProgram(backgroundId, pass) {
    const bg = BACKGROUNDS[backgroundId];
    const defs = pass.defines ? pass.defines(this.values) : '';
    const cacheKey = `${backgroundId}:${pass.id}:${defs}`;
    let entry = this.programs.get(cacheKey);
    if (!entry) {
      const fragment = PRELUDE + defs + pass.source + EPILOGUE;
      const program = linkProgram(this.gl, VERT_FS, fragment);
      const names = ['iResolution', 'iTime', 'iTimeDelta', 'iFrameRate', 'iFrame', 'iMouse',
        'iDate', 'iChannel0', 'iChannel1', 'iChannel2', 'iChannel3',
        'uRain', 'uMouse', 'uParallax', 'uWalk', 'uMist', 'uGalaxy',
        'uFireBoost', 'uCausticGain', 'uTailGlow'];
      entry = { program, uniforms: this._uniforms(program, names) };
      this.programs.set(cacheKey, entry);
    }
    return entry;
  }

  _resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = this.canvas.getBoundingClientRect();
    const cssW = rect.width || window.innerWidth;
    const cssH = rect.height || window.innerHeight;
    const scale = this.values.resolutionScale;
    const w = Math.max(2, Math.round(cssW * dpr * scale));
    const h = Math.max(2, Math.round(cssH * dpr * scale));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
    for (const target of this.targets.values()) {
      if (target.w === w && target.h === h) continue;
      this._createTarget(target, w, h);
    }
  }

  _createTarget(target, w, h) {
    const gl = this.gl;
    if (!target.tex) target.tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, target.tex);
    const internalFormat = this.floatBuffers ? gl.RGBA16F : gl.RGBA8;
    const type = this.floatBuffers ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE;
    gl.texImage2D(gl.TEXTURE_2D, 0, internalFormat, w, h, 0, gl.RGBA, type, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER,
      target.mipmap ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    if (!target.fbo) target.fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, target.fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, target.tex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    target.w = w;
    target.h = h;
    target.mipmapDirty = true;
  }

  _tick(now) {
    this._raf = requestAnimationFrame((t) => this._tick(t));
    const dt = Math.min(0.1, Math.max(0, (now - this.lastNow) / 1000));
    this.lastNow = now;

    const smoothing = this.values.mouseSmoothing;
    const follow = smoothing <= 0.001 ? 1 : 1 - Math.exp(-dt / smoothing);
    const pointer = this.pointer;
    pointer.x += (pointer.targetX - pointer.x) * follow;
    pointer.y += (pointer.targetY - pointer.y) * follow;

    if (!this.paused) {
      this.time += dt * this.values.speed;
      this.frame += 1;
    }
    this._resize();
    this._render(dt);
  }

  _render(dt) {
    const gl = this.gl;
    const bg = BACKGROUNDS[this.backgroundIdState];
    const w = this.canvas.width;
    const h = this.canvas.height;
    const strength = this.values.mouseStrength;
    const offX = (this.pointer.x - 0.5) * strength;
    const offY = (this.pointer.y - 0.5) * strength;

    gl.bindVertexArray(this.triangles);
    gl.viewport(0, 0, w, h);
    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);

    let finalTarget = null;
    for (const pass of bg.passes) {
      const entry = this._getProgram(this.backgroundIdState, pass);
      const target = this.targets.get(pass.id);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target.fbo);
      gl.viewport(0, 0, w, h);
      gl.useProgram(entry.program);
      const u = entry.uniforms;
      gl.uniform3f(u.iResolution, w, h, 1);
      gl.uniform1f(u.iTime, this.time);
      gl.uniform1f(u.iTimeDelta, this.paused ? 0 : dt);
      gl.uniform1f(u.iFrameRate, this.paused ? 0 : 1 / Math.max(dt, 1e-4));
      gl.uniform1i(u.iFrame, this.frame);
      gl.uniform4f(u.iMouse, (0.5 + offX) * w, (0.5 + offY) * h, 1, 1);
      gl.uniform4f(u.iDate, 2026, 11, 28, 0);
      gl.uniform1f(u.uRain, this.values.rain);
      gl.uniform2f(u.uMouse, offX, offY);
      gl.uniform1f(u.uParallax, this.values.parallax);
      gl.uniform1f(u.uWalk, this.values.walk);
      gl.uniform1f(u.uMist, this.values.mist);
      gl.uniform1f(u.uGalaxy, this.values.galaxy);
      gl.uniform1f(u.uFireBoost, this.values.gemFire);
      gl.uniform1f(u.uCausticGain, this.values.gemCaustics);
      gl.uniform1f(u.uTailGlow, this.values.gemGlow);

      for (let i = 0; i < 4; i += 1) {
        const inputId = pass.inputs && pass.inputs[`iChannel${i}`];
        const texture = inputId ? this.targets.get(inputId).tex : this.blackTexture;
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.uniform1i(u[`iChannel${i}`], i);
      }

      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (target.mipmap) {
        gl.bindTexture(gl.TEXTURE_2D, target.tex);
        gl.generateMipmap(gl.TEXTURE_2D);
      }
      if (pass.final) finalTarget = target;
    }

    // Post-traitement (luminosité, saturation, teinte, vignette).
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, w, h);
    gl.useProgram(this.postProgram);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, finalTarget.tex);
    const pu = this.postUniforms;
    gl.uniform1i(pu.uTexture, 0);
    gl.uniform2f(pu.uResolution, w, h);
    gl.uniform1f(pu.uBrightness, this.values.brightness);
    gl.uniform1f(pu.uSaturation, this.values.saturation);
    gl.uniform1f(pu.uHue, this.values.hue);
    gl.uniform1f(pu.uVignette, this.values.vignette);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
