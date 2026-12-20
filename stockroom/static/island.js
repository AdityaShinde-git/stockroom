// Stockroom island: a hidden first-person world. Loaded on demand by landing.js.
// The demo login below is shipped to every visitor's browser, so use a throwaway,
// read-only or resettable demo account. Replace the placeholders, or set
// window.STOCKROOM_DEMO = { email, password } before launch.
import * as THREE from 'three';
import { Sky } from 'three/addons/objects/Sky.js';
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const DEMO = {
  email: 'absolute@absolute.com',
  password: 'absolute@1234567',
  url: '/',
};

const DEG = Math.PI / 180;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
let seed = 1337;
const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const rr = (a, b) => a + (b - a) * rand();

/* ---------- Noise and the island's height function ---------- */

function hash(ix, iz) {
  let h = (Math.imul(ix, 374761393) + Math.imul(iz, 668265263)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967295;
}

function vnoise(x, z) {
  const ix = Math.floor(x), iz = Math.floor(z);
  const fx = x - ix, fz = z - iz;
  const u = fx * fx * (3 - 2 * fx), v = fz * fz * (3 - 2 * fz);
  return lerp(lerp(hash(ix, iz), hash(ix + 1, iz), u), lerp(hash(ix, iz + 1), hash(ix + 1, iz + 1), u), v);
}

function fbm(x, z, oct = 4) {
  let a = 0.5, f = 1, s = 0, n = 0;
  for (let i = 0; i < oct; i++) { s += a * vnoise(x * f, z * f); n += a; a *= 0.5; f *= 2.03; }
  return s / n;
}

const ISLET = { x: 150, z: 25 };
const BAR_A = { x: 55, z: 10 };

function segDist(px, pz, ax, az, bx, bz) {
  const dx = bx - ax, dz = bz - az;
  const t = clamp(((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz));
  return Math.hypot(px - (ax + dx * t), pz - (az + dz * t));
}

export function H(x, z) {
  const n1 = fbm(x * 0.009 + 5, z * 0.009 + 9, 3);
  const r = Math.hypot(x, z) / (112 * (0.72 + 0.55 * n1));
  const t = clamp(1 - r);
  let h = -5 + 18 * smooth(0, 0.8, t);
  h += 7 * Math.exp(-(((x + 22) ** 2 + (z + 18) ** 2) / (2 * 22 * 22)));
  h += (fbm(x * 0.045, z * 0.045, 3) - 0.5) * 4 * smooth(0.05, 0.3, t);
  h += (fbm(x * 0.15, z * 0.15, 2) - 0.5) * 0.6 * smooth(0.05, 0.3, t);
  if (h > 0 && h < 2.2) h *= 0.45 + 0.55 * smooth(0, 2.2, h);
  const dI = Math.hypot(x - ISLET.x, z - ISLET.z);
  const isl = -4 + 7.5 * Math.exp(-(dI * dI) / 200) + (fbm(x * 0.2, z * 0.2, 2) - 0.5) * 1.4 * Math.exp(-(dI * dI) / 300);
  h = Math.max(h, isl);
  const ds = segDist(x, z, BAR_A.x, BAR_A.z, ISLET.x, ISLET.z);
  const k = smooth(2.5, 7, ds);
  const bar = lerp(0.6, -3, k) + (fbm(x * 0.1, z * 0.1, 2) - 0.5) * 0.25 * (1 - k);
  return Math.max(h, bar);
}

/* ---------- Moods: the four elements ---------- */

const MOODS = {
  golden: {
    label: 'Golden hour', sunEl: 5, sunAz: 235, lightEl: 5, turb: 6, ray: 2.2, mie: 0.006, mieG: 0.85, exposure: 0.8,
    fog: '#e6b98f', fogD: 0.0016, sunColor: '#ffb470', sunInt: 3.6, hemiSky: '#ffd8b0', hemiGround: '#5a6a48', hemiInt: 1.0,
    deep: '#0b3b4e', shallow: '#3fbab0', cloudOp: 0.5, cloudColor: '#ffc79a', rain: 0, storm: 0, stars: 0, ff: 0.2,
    wind: 1, wave: 1, skyTop: '#5d8fb8', skyHor: '#ffcb94', moon: 0, sound: 0.4,
  },
  storm: {
    label: 'Storm', sunEl: 3, sunAz: 200, lightEl: 18, turb: 16, ray: 0.25, mie: 0.03, mieG: 0.7, exposure: 0.6,
    fog: '#56636b', fogD: 0.0042, sunColor: '#9fb2c0', sunInt: 0.9, hemiSky: '#8fa0ad', hemiGround: '#3a4640', hemiInt: 1.5,
    deep: '#102530', shallow: '#2d5a62', cloudOp: 0.95, cloudColor: '#566573', rain: 1, storm: 1, stars: 0, ff: 0,
    wind: 3, wave: 2.2, skyTop: '#3a454d', skyHor: '#7a8890', moon: 0, sound: 1,
  },
  moon: {
    label: 'Moonlight', sunEl: -9, sunAz: 90, lightEl: 38, turb: 2, ray: 0.1, mie: 0.001, mieG: 0.8, exposure: 0.75,
    fog: '#0c182c', fogD: 0.002, sunColor: '#8fb2ff', sunInt: 2.4, hemiSky: '#2c4270', hemiGround: '#0c1420', hemiInt: 1.2,
    deep: '#020a14', shallow: '#10344a', cloudOp: 0.25, cloudColor: '#26324a', rain: 0, storm: 0, stars: 1, ff: 1,
    wind: 0.6, wave: 0.7, skyTop: '#05091a', skyHor: '#243a63', moon: 1, sound: 0.3,
  },
  mist: {
    label: 'Mist', sunEl: 9, sunAz: 150, lightEl: 9, turb: 3, ray: 1.0, mie: 0.03, mieG: 0.6, exposure: 0.7,
    fog: '#b7c3c6', fogD: 0.0105, sunColor: '#e8f0f0', sunInt: 1.2, hemiSky: '#cfd9db', hemiGround: '#55645f', hemiInt: 1.5,
    deep: '#25454d', shallow: '#6a9a9a', cloudOp: 0.5, cloudColor: '#d5dcdc', rain: 0, storm: 0, stars: 0, ff: 0.6,
    wind: 0.5, wave: 0.5, skyTop: '#aebfc2', skyHor: '#cdd8d8', moon: 0, sound: 0.2,
  },
};
const MOOD_KEYS = ['golden', 'storm', 'moon', 'mist'];
const COLOR_KEYS = ['fog', 'sunColor', 'hemiSky', 'hemiGround', 'deep', 'shallow', 'cloudColor', 'skyTop', 'skyHor'];

function moodState(key) {
  const m = { ...MOODS[key] };
  COLOR_KEYS.forEach((k) => { m[k] = new THREE.Color(m[k]); });
  return m;
}

function lerpMood(cur, tgt, f) {
  for (const k in tgt) {
    if (k === 'label') continue;
    if (COLOR_KEYS.includes(k)) cur[k].lerp(tgt[k], f);
    else cur[k] = lerp(cur[k], tgt[k], f);
  }
}

/* ---------- Geometry helpers ---------- */

function paint(g, color) {
  const c = new THREE.Color(color);
  g = g.index ? g.toNonIndexed() : g;
  g.deleteAttribute('uv');
  const n = g.attributes.position.count;
  const arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { arr[i * 3] = c.r; arr[i * 3 + 1] = c.g; arr[i * 3 + 2] = c.b; }
  g.setAttribute('color', new THREE.BufferAttribute(arr, 3));
  return g;
}

const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _e = new THREE.Euler(), _p = new THREE.Vector3(), _s = new THREE.Vector3();
function put(g, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) {
  _e.set(rx, ry, rz); _q.setFromEuler(_e); _p.set(x, y, z); _s.set(sx, sy, sz);
  g.applyMatrix4(_m.compose(_p, _q, _s));
  return g;
}

function box(w, h, d, color, x = 0, y = 0, z = 0, ry = 0) {
  return put(paint(new THREE.BoxGeometry(w, h, d), color), x, y, z, 0, ry, 0);
}

const merge = (list) => mergeGeometries(list, false);

/* ---------- Procedural surfaces: every texture is drawn once, tiles cleanly, and comes with a bump map ---------- */

function tnoise(x, y, px, py = px) {
  const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy;
  const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
  const X0 = ((ix % px) + px) % px, X1 = (((ix + 1) % px) + px) % px, Y0 = ((iy % py) + py) % py, Y1 = (((iy + 1) % py) + py) % py;
  return lerp(lerp(hash(X0, Y0), hash(X1, Y0), u), lerp(hash(X0, Y1), hash(X1, Y1), u), v);
}
function tfbm(u, v, px, py = px, oct = 4) {
  let a = 0.5, s = 0, n = 0, f = 1;
  for (let i = 0; i < oct; i++) { s += a * tnoise(u * px * f, v * py * f, px * f, py * f); n += a; a *= 0.5; f *= 2; }
  return s / n;
}

function surface(size, fn, anis = 4) {
  const ca = document.createElement('canvas'), cb = document.createElement('canvas');
  ca.width = ca.height = cb.width = cb.height = size;
  const xa = ca.getContext('2d'), xb = cb.getContext('2d');
  const ia = xa.createImageData(size, size), ib = xb.createImageData(size, size);
  const o = [0, 0, 0, 0];
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    fn(x / size, y / size, o);
    const k = (y * size + x) * 4;
    ia.data[k] = clamp(o[0], 0, 255); ia.data[k + 1] = clamp(o[1], 0, 255); ia.data[k + 2] = clamp(o[2], 0, 255); ia.data[k + 3] = 255;
    const h = clamp(o[3], 0, 255);
    ib.data[k] = ib.data[k + 1] = ib.data[k + 2] = h; ib.data[k + 3] = 255;
  }
  xa.putImageData(ia, 0, 0); xb.putImageData(ib, 0, 0);
  const map = new THREE.CanvasTexture(ca), bump = new THREE.CanvasTexture(cb);
  [map, bump].forEach((t) => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = anis; });
  map.colorSpace = THREE.SRGBColorSpace;
  return { map, bump };
}

const mixc = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];

/* Weathered boards. Boards run along v. */
function woodSurface({ n = 8, dark = [78, 56, 38], light = [150, 112, 74], grey = 0.3, joints = 3, size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const id = Math.floor(u * n), fu = u * n - id, bh = hash(id, 7);
    const gap = Math.min(fu, 1 - fu);
    const sv = v * joints + hash(id, 3) * joints, sid = Math.floor(sv), fv = sv - sid;
    const jt = Math.min(fv, 1 - fv) * (1 / joints) * n * 0.5;
    const gx = fu * 2.2 + id * 7.13, gr = tnoise(gx, v * 24, 40, 24) * 0.6 + tnoise(gx * 3, v * 96, 120, 96) * 0.4;
    const ring = 0.5 + 0.5 * Math.sin((fu * 3.5 + gr * 2.6 + bh * 6.283) * 5.5);
    let c = mixc(dark, light, clamp(0.25 + bh * 0.5 + (gr - 0.5) * 0.45 + (ring - 0.5) * 0.25));
    const wth = tfbm(u + id * 0.31, v, 6, 6, 4);
    c = mixc(c, [150, 148, 138], clamp((wth - 0.35) * grey * 2.4));
    const kn = hash(id * 5 + sid, 11) > 0.86 ? 1 - smooth(0.0, 0.05, Math.hypot(fu - 0.5, ((fv * 1.0) - 0.5) * 0.3)) : 0;
    c = mixc(c, [40, 28, 20], kn * 0.7);
    const gm = smooth(0.0, 0.07, gap) * smooth(0.0, 0.012, jt);
    const sh = 0.2 + 0.8 * gm;
    o[0] = c[0] * sh; o[1] = c[1] * sh; o[2] = c[2] * sh;
    o[3] = 255 * (gm * (0.55 + 0.35 * gr - 0.12 * kn) * (0.9 + 0.1 * ring));
  });
}

/* Dry stone masonry */
function stoneSurface({ rows = 7, base = [128, 124, 114], size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const row = Math.floor(v * rows), rv = v * rows - row, B = 3 + (row % 2);
    const bu = u * B + (row % 2) * 0.5 + hash(row, 5) * 0, bid = Math.floor(bu), bf = bu - bid;
    const id = ((bid % B) + B) % B + row * 11, bh = hash(id, 9);
    const e = Math.min(Math.min(bf, 1 - bf) * 0.7, Math.min(rv, 1 - rv) * 1.15);
    const bev = smooth(0.012, 0.07 + 0.05 * hash(id, 2), e);
    const gr = tfbm(u + bh, v + bh * 0.7, 10, 10, 4);
    let c = mixc([base[0] * 0.66, base[1] * 0.66, base[2] * 0.64], [base[0] * 1.2, base[1] * 1.18, base[2] * 1.12], clamp(bh * 1.0 + (gr - 0.5) * 0.7));
    if (bh > 0.78) c = mixc(c, [150, 120, 96], 0.35);
    const moss = smooth(0.58, 0.8, tfbm(u * 1.0, v * 1.0, 5, 5, 4)) * (1 - rv * 0.5);
    c = mixc(c, [74, 98, 52], moss * 0.55);
    const sh = 0.5 + 0.5 * bev;
    o[0] = c[0] * sh; o[1] = c[1] * sh; o[2] = c[2] * sh;
    o[3] = 255 * bev * (0.5 + 0.5 * gr);
  });
}

/* Painted plaster: rain streaks, flaking, brick showing through. Tint it with material.color. */
function plasterSurface({ size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const streak = tnoise(u * 36, v * 4, 36, 4) * 0.7 + tnoise(u * 90, v * 9, 90, 9) * 0.3;
    const g = tfbm(u, v, 8, 8, 5);
    const chip = smooth(0.66, 0.74, tfbm(u + 0.3, v + 0.1, 6, 6, 4)) * (0.5 + 0.5 * smooth(0.4, 1, v));
    const br = Math.floor(v * 24), bf = (u * 12 + (br % 2) * 0.5) % 1, bvf = (v * 24) % 1;
    const mort = Math.min(bf, 1 - bf) < 0.06 || Math.min(bvf, 1 - bvf) < 0.1 ? 0.55 : 1;
    let c = [236 - streak * 46 - g * 24, 234 - streak * 46 - g * 24, 226 - streak * 48 - g * 30];
    c = mixc(c, [136 * mort, 74 * mort, 58 * mort], chip);
    o[0] = c[0]; o[1] = c[1]; o[2] = c[2];
    o[3] = 255 * (0.62 + 0.18 * g - 0.5 * chip * 0.6 + (mort < 1 ? -0.1 * chip : 0));
  });
}

/* Shingles. Tint with material.color. */
function shingleSurface({ rows = 8, size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const row = Math.floor(v * rows), rv = v * rows - row, B = 6;
    const bu = u * B + (row % 2) * 0.5, bid = Math.floor(bu), bf = bu - bid;
    const id = (((bid % B) + B) % B) + row * 13, bh = hash(id, 4);
    const edge = smooth(0.0, 0.04, Math.min(bf, 1 - bf));
    const lip = 0.55 + 0.45 * smooth(0.0, 0.5, rv) * (1 - 0.0);
    const gr = tfbm(u + bh, v, 12, 12, 3);
    const moss = smooth(0.6, 0.85, tfbm(u + 0.5, v, 4, 4, 4)) * 0.5;
    let c = mixc([120, 106, 94], [196, 178, 160], clamp(bh * 0.7 + gr * 0.4));
    c = mixc(c, [80, 100, 58], moss * (1 - rv));
    const sh = (0.3 + 0.7 * edge) * lip;
    o[0] = c[0] * sh; o[1] = c[1] * sh; o[2] = c[2] * sh;
    o[3] = 255 * (edge * (0.25 + 0.75 * rv) * (0.85 + 0.15 * gr));
  });
}

/* Boulders and shoreline stone */
function rockSurface({ size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const a = tfbm(u, v, 5, 5, 5), r = Math.abs(tfbm(u + 0.2, v + 0.6, 7, 7, 4) - 0.5) * 2;
    const crack = 1 - smooth(0.0, 0.06, r);
    let c = mixc([102, 100, 92], [168, 164, 152], a);
    const lich = smooth(0.62, 0.78, tfbm(u + 0.7, v + 0.3, 9, 9, 3));
    c = mixc(c, [150, 160, 90], lich * 0.45);
    c = mixc(c, [38, 36, 34], crack * 0.7);
    o[0] = c[0]; o[1] = c[1]; o[2] = c[2];
    o[3] = 255 * (0.3 + 0.7 * a - 0.5 * crack);
  });
}

/* Ground detail: multiplies the vertex colours, so it is mostly grey */
function groundSurface({ size = 256 } = {}) {
  return surface(size, (u, v, o) => {
    const a = tfbm(u, v, 8, 8, 4), b = tnoise(u * 64, v * 64, 64), c2 = tnoise(u * 128, v * 128, 128);
    const val = 214 + 44 * (a - 0.5) * 1.3 + 18 * (b - 0.5) + 10 * (c2 - 0.5);
    o[0] = val; o[1] = val; o[2] = val * 0.97;
    o[3] = 255 * (0.35 + 0.4 * a + 0.25 * b);
  }, 8);
}

/* Geometry with texture coordinates in metres, so boards stay board-sized whatever the box size */
function boxT(w, h, d, tile = 2.4, topSwap = false) {
  const g = new THREE.BoxGeometry(w, h, d), uv = g.attributes.uv;
  const dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let f = 0; f < 6; f++) for (let i = 0; i < 4; i++) {
    const k = f * 4 + i;
    let uu = uv.getX(k) * dims[f][0] / tile, vv = uv.getY(k) * dims[f][1] / tile;
    if (topSwap && (f === 2 || f === 3)) { const t = uu; uu = vv; vv = t; }
    uv.setXY(k, uu, vv);
  }
  return g;
}
function cylT(rt, rb, h, seg = 20, tile = 3, open = false) {
  const g = new THREE.CylinderGeometry(rt, rb, h, seg, 1, open), uv = g.attributes.uv;
  const circ = Math.PI * (rt + rb), nu = Math.max(1, Math.round(circ / tile));
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * nu, uv.getY(i) * h / tile);
  return g;
}
function smoothed(g) {
  const p = g.attributes.position.count;
  g.deleteAttribute('uv');
  const m = mergeVertices(g, 0.01);
  m.computeVertexNormals();
  return m;
}

/* ---------- UI: styles and markup ---------- */

const CSS = `
.is-root{position:fixed;inset:0;z-index:200;background:#000;color:#e3ece7;font-family:"Hanken Grotesk","Segoe UI",Arial,sans-serif;overflow:hidden;touch-action:none;user-select:none;-webkit-user-select:none}
.is-root *{box-sizing:border-box}
.is-root canvas{position:absolute;inset:0;width:100%;height:100%;display:block;outline:none}
.is-root [hidden]{display:none!important}
.is-root button{font:inherit;color:inherit;cursor:pointer}
.is-root button:focus-visible,.is-root a:focus-visible{outline:2px solid #f4cf2f;outline-offset:3px}
.is-vig{position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse at 50% 50%,transparent 70%,#0004 100%)}
.is-bar{position:absolute;left:0;right:0;z-index:2;height:var(--bar,0px);background:#000;pointer-events:none;transition:height 2.2s cubic-bezier(.5,0,.15,1)}
.is-bar.t{top:0}.is-bar.b{bottom:0}
.is-title{position:absolute;inset:0;z-index:5;display:grid;place-content:center;gap:14px;text-align:center;pointer-events:none;opacity:0;transition:opacity 2.2s ease}
.is-title.on{opacity:1}
.is-title b{font:700 clamp(30px,6.4vw,96px)/1 "Big Shoulders Display","Arial Narrow",Impact,sans-serif;letter-spacing:.42em;margin-right:-.42em;color:#eef1ee;text-shadow:0 0 40px #0009}
.is-title span{font-size:clamp(11px,1.2vw,15px);letter-spacing:.5em;margin-right:-.5em;color:#aab6b0}
.is-flash{position:absolute;inset:0;background:#fff;opacity:0;pointer-events:none;transition:opacity 1.4s ease}
.is-flash.on{opacity:1;transition:opacity .15s ease}
.is-load{position:absolute;inset:0;z-index:9;display:grid;place-items:center;background:#050807;transition:opacity .9s ease}
.is-load.done{opacity:0;pointer-events:none}
.is-load div.w{width:min(320px,70vw)}
.is-load-t{margin:0 0 14px;font-size:14px;color:#8a9a93}
.is-load-bar{height:2px;background:#e3ece72e}
.is-load-bar i{display:block;height:100%;width:0;background:#f4cf2f;transition:width .3s ease}
.is-lock{position:absolute;inset:0;z-index:4;display:flex;flex-direction:column;justify-content:space-between;padding:clamp(18px,3vh,34px) clamp(18px,4vw,56px);background:linear-gradient(180deg,#000a 0%,#0000 38%,#0000 55%,#000b 100%);transition:opacity .9s ease}
.is-lock.out{opacity:0;pointer-events:none}
.is-lock-top{display:flex;justify-content:space-between;font-size:12px;color:#c4d0ca}
.is-lock-mid{display:grid;justify-items:center;gap:6px;text-align:center}
.is-date{margin:0;font-size:clamp(14px,1.6vw,18px);font-weight:600}
.is-clock{margin:0;font-family:"Big Shoulders Display","Arial Narrow",Impact,sans-serif;font-weight:800;font-size:clamp(72px,min(22vh,29vw),230px);max-width:100%;white-space:nowrap;line-height:.85;letter-spacing:.01em;text-shadow:0 6px 60px #0008}
.is-notif{position:absolute;left:clamp(18px,4vw,56px);bottom:clamp(64px,12vh,110px);width:min(380px,40vw);padding:13px 16px;border-radius:16px;background:#101816b8;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border:1px solid #e3ece71c;text-align:left;display:grid;gap:3px}
.is-notif b{font-size:11px;font-weight:600;color:#8a9a93}
.is-notif strong{font-size:15px}
.is-notif span{font-size:13px;line-height:1.45;color:#c4d0ca}
.is-lock-bot{display:grid;justify-items:center;gap:16px}
.is-chips{display:flex;flex-wrap:wrap;justify-content:center;gap:8px}
.is-chip{padding:9px 16px;border:1px solid #e3ece733;border-radius:999px;background:#0b1210a0;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);font-size:13px;font-weight:500;transition:background-color .25s,color .25s,border-color .25s}
.is-chip[aria-pressed=true]{background:#f4cf2f;border-color:#f4cf2f;color:#0b0d0c;font-weight:700}
.is-hold{position:relative;display:grid;place-items:center;width:104px;height:104px;border:0;border-radius:50%;background:#0b1210b0;backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);font-size:12px;font-weight:700;touch-action:none}
.is-hold span{position:relative;z-index:1;width:60px;text-align:center;line-height:1.2}
.is-ring{position:absolute;inset:0;border-radius:50%;background:conic-gradient(#f4cf2f calc(var(--p,0)*1turn),#e3ece733 0);-webkit-mask:radial-gradient(circle,transparent 46px,#000 47px);mask:radial-gradient(circle,transparent 46px,#000 47px)}
.is-tip{margin:0;font-size:12px;color:#8a9a93;text-align:center}
.is-leave{position:absolute;right:clamp(18px,4vw,56px);bottom:clamp(18px,3vh,34px);padding:8px 14px;border:1px solid #e3ece733;border-radius:999px;background:#0b121080;font-size:12px}
.is-hud{position:absolute;inset:0;z-index:3;pointer-events:none}
.is-hud button{pointer-events:auto}
.is-obj{position:absolute;top:clamp(14px,3vh,28px);left:clamp(14px,3vw,36px);display:flex;align-items:center;gap:12px;max-width:min(380px,70vw);padding:10px 14px;border-radius:12px;background:#0b1210a8;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border:1px solid #e3ece71a}
.is-arrow{flex:none;width:26px;height:26px;display:grid;place-items:center}
.is-arrow::before{content:"";width:0;height:0;border:7px solid transparent;border-bottom:16px solid #f4cf2f;border-top:0;transform:translateY(-1px)}
.is-obj p{margin:0}
.is-obj-t{font-size:13px;line-height:1.4}
.is-obj-d{margin-top:2px!important;font-size:11px;color:#8a9a93}
.is-top-r{position:absolute;top:clamp(14px,3vh,28px);right:clamp(14px,3vw,36px);display:flex;gap:8px}
.is-top-r button{padding:8px 13px;border:1px solid #e3ece72e;border-radius:999px;background:#0b1210a8;font-size:12px}
.is-prompt{position:absolute;left:50%;bottom:clamp(86px,14vh,120px);margin:0;transform:translateX(-50%);padding:9px 16px;border-radius:999px;background:#f1f2ee;color:#0b0d0c;font-size:14px;font-weight:700;white-space:nowrap}
.is-prompt kbd{display:inline-block;min-width:22px;margin-right:8px;padding:1px 6px;border-radius:5px;background:#0b0d0c;color:#f4cf2f;font:700 12px inherit;text-align:center}
.is-moods{position:absolute;left:50%;bottom:clamp(16px,3vh,30px);display:flex;gap:6px;transform:translateX(-50%);padding:6px;border-radius:999px;background:#0b1210a8;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border:1px solid #e3ece71a;pointer-events:auto}
.is-moods button{padding:8px 14px;border:0;border-radius:999px;background:none;font-size:12px;font-weight:500;color:#c4d0ca}
.is-moods button[aria-pressed=true]{background:#f4cf2f;color:#0b0d0c;font-weight:700}
.is-touch{position:absolute;inset:0;z-index:3;pointer-events:none}
.is-stick{position:absolute;left:clamp(18px,5vw,48px);bottom:clamp(76px,16vh,120px);width:120px;height:120px;border-radius:50%;border:1px solid #e3ece733;background:#0b121060}
.is-stick i{position:absolute;left:50%;top:50%;width:48px;height:48px;margin:-24px;border-radius:50%;background:#e3ece744}
.is-tbtn{position:absolute;pointer-events:auto;width:64px;height:64px;border-radius:50%;border:1px solid #e3ece744;background:#0b1210a0;font-size:12px;font-weight:700}
.is-pause,.is-modal{position:absolute;inset:0;z-index:8;display:grid;place-items:center;background:#050807c0;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);padding:18px}
.is-box{display:grid;gap:14px;justify-items:center;text-align:center}
.is-box h2{margin:0;font-family:"Big Shoulders Display","Arial Narrow",Impact,sans-serif;font-size:clamp(44px,8vw,80px);font-weight:800;line-height:.9;text-transform:uppercase}
.is-root .is-btn{color:#0b0d0c}.is-root .is-btn.g{color:#e3ece7}.is-btn{display:inline-flex;align-items:center;justify-content:center;min-height:46px;padding:0 22px;border:0;background:#f1f2ee;color:#0b0d0c;font-size:14px;font-weight:700;text-decoration:none}
.is-btn.y{background:#f4cf2f}
.is-btn.g{background:none;color:#e3ece7;border:1px solid #e3ece744}
.is-note{width:min(430px,100%);padding:30px 30px 34px;background:#efe4c8;color:#3a2f1c;transform:rotate(-1.4deg);box-shadow:0 30px 90px #000a;font-family:"Segoe Print","Bradley Hand","Chalkboard SE","Comic Sans MS",cursive;font-size:clamp(15px,2.2vw,18px);line-height:1.6;text-align:left}
.is-note p{margin:0 0 .8em}
.is-cloth{background:#e4dcc4 radial-gradient(ellipse at 30% 20%,#efe8d2,#d5cbb0);transform:rotate(.8deg);color:#2a2118}
.is-cloth .ct{font:800 clamp(22px,3.4vw,30px)/1.1 "Big Shoulders Display","Arial Narrow",Impact,sans-serif;letter-spacing:.2em;color:#8c241a;margin:0 0 .5em}
.is-cloth ol{margin:.4em 0 .9em;padding-left:1.3em}.is-cloth li{margin:0 0 .55em}
.is-cloth .sg{font-size:.88em;opacity:.8}.is-cloth .row{display:flex;justify-content:flex-end;margin-top:6px}
.is-label{width:min(480px,100%);padding:26px 28px;background:#f1f2ee;color:#0b0d0c;text-align:left;box-shadow:0 0 0 1px #fff5,0 0 120px #dfe9e440,0 40px 120px #000b}
.is-label .hd{display:flex;justify-content:space-between;gap:16px;padding-bottom:10px;border-bottom:2px solid #0b0d0c;font-size:13px;font-weight:700}
.is-label .hd span:last-child{font-weight:500}
.is-label h2{margin:16px 0 4px;color:#0b0d0c}
.is-label p{margin:0 0 14px;font-size:14px;line-height:1.5;color:#343b38}
.is-field{display:grid;grid-template-columns:1fr auto;align-items:center;gap:10px;padding:10px 0;border-top:1px solid #0b0d0c40}
.is-field small{display:block;font-size:11px;color:#5b635f}
.is-field code{display:block;font:600 15px/1.3 ui-monospace,Menlo,Consolas,monospace;word-break:break-all;user-select:text;-webkit-user-select:text}
.is-field button{padding:7px 12px;border:1px solid #0b0d0c;background:none;font-size:12px;font-weight:700;color:#0b0d0c}
.is-acts{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.is-code{height:34px;margin-top:18px;background:repeating-linear-gradient(90deg,#0b0d0c 0 2px,transparent 2px 5px,#0b0d0c 5px 6px,transparent 6px 9px,#0b0d0c 9px 12px,transparent 12px 14px,#0b0d0c 14px 15px,transparent 15px 19px)}
@media (max-width:640px){.is-moods button{padding:8px 10px;font-size:11px}.is-tip{display:none}.is-notif{display:none}}
@media (prefers-reduced-motion:reduce){.is-lock,.is-load,.is-flash{transition-duration:.01ms}}
`;

const HTML = `
<canvas aria-label="Stockroom island, a 3D world" tabindex="-1"></canvas>
<div class="is-vig"></div>
<div class="is-bar t"></div><div class="is-bar b"></div>
<div class="is-title" aria-hidden="true"><b>THE MISSING ONE</b><span>BREW-001</span></div>
<section class="is-lock" hidden aria-label="Lock screen">
  <div class="is-lock-top"><span>Stockroom</span><span aria-hidden="true">BREW-001</span></div>
  <div class="is-lock-mid">
    <p class="is-date"></p>
    <p class="is-clock" aria-live="off"></p>
    <div class="is-notif"><b>Stockroom · now</b><strong>BREW-001: 1 unaccounted for</strong><span>The record says four. The shelf says three. The last one was seen on an island.</span></div>
  </div>
  <div class="is-lock-bot">
    <div class="is-chips" role="group" aria-label="Weather"></div>
    <button class="is-hold" type="button" aria-label="Hold to enter the island"><i class="is-ring"></i><span>Hold to enter</span></button>
    <p class="is-tip">WASD to move · mouse to look · E to interact · 1 to 4 to change the weather · C for cinema bars</p>
  </div>
  <button class="is-leave is-quit" type="button">Leave</button>
</section>
<div class="is-hud" hidden>
  <div class="is-obj"><i class="is-arrow"></i><div><p class="is-obj-t"></p><p class="is-obj-d"></p></div></div>
  <div class="is-top-r"><button class="is-snd" type="button" aria-pressed="true">Sound on</button><button class="is-quit" type="button">Leave island</button></div>
  <p class="is-prompt" hidden></p>
  <div class="is-moods" role="group" aria-label="Weather"></div>
</div>
<div class="is-touch" hidden><div class="is-stick"><i></i></div><button class="is-tbtn" data-act="use" style="right:clamp(18px,5vw,48px);bottom:clamp(76px,16vh,120px)" type="button">Use</button><button class="is-tbtn" data-act="jump" style="right:clamp(96px,22vw,130px);bottom:clamp(44px,10vh,80px)" type="button">Jump</button></div>
<div class="is-pause" hidden><div class="is-box"><h2>Paused</h2><button class="is-btn y is-resume" type="button">Resume</button><button class="is-btn g is-quit" type="button">Leave island</button></div></div>
<div class="is-modal" hidden></div>
<div class="is-flash"></div>
<div class="is-load"><div class="w"><p class="is-load-t">Building the island</p><div class="is-load-bar"><i></i></div></div></div>
`;

/* ---------- Launch: renderer, sky, land, sea ---------- */

export async function launch(opts = {}) {
  const demo = { ...DEMO, ...(window.STOCKROOM_DEMO || {}) };
  const coarse = matchMedia('(pointer: coarse)').matches;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const disposers = [];
  const on = (t, e, f, o) => { t.addEventListener(e, f, o); disposers.push(() => t.removeEventListener(e, f, o)); };

  const style = document.createElement('style');
  style.textContent = CSS;
  document.head.appendChild(style);
  const root = document.createElement('div');
  root.className = 'is-root';
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-label', 'The island');
  root.innerHTML = HTML;
  document.body.appendChild(root);
  const prevOverflow = document.body.style.overflow;
  document.body.style.overflow = 'hidden';
  const $ = (s) => root.querySelector(s);
  const $$ = (s) => [...root.querySelectorAll(s)];

  let closed = false;
  let raf = 0;
  const api = { root, close() {
    if (closed) return;
    closed = true;
    cancelAnimationFrame(raf);
    if (document.pointerLockElement) document.exitPointerLock();
    disposers.forEach((d) => { try { d(); } catch (e) { /* ignore */ } });
    try { audio && audio.ctx.close(); } catch (e) { /* ignore */ }
    try { renderer.dispose(); } catch (e) { /* ignore */ }
    root.remove();
    style.remove();
    document.body.style.overflow = prevOverflow;
    if (opts.onClose) opts.onClose();
  } };
  let audio = null;
  let renderer;

  const loadBar = $('.is-load-bar i');
  const loadTxt = $('.is-load-t');
  const step = async (p, t) => {
    loadBar.style.width = `${p * 100}%`;
    if (t) loadTxt.textContent = t;
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
  };

  try {
    renderer = new THREE.WebGLRenderer({ canvas: $('canvas'), antialias: !coarse, powerPreference: 'high-performance' });
  } catch (e) {
    loadTxt.textContent = "This device can't run the 3D island.";
    setTimeout(() => api.close(), 2600);
    return api;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, coarse ? 1.5 : 1.75));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = !coarse;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2('#e6b98f', 0.0016);
  const camera = new THREE.PerspectiveCamera(60, 1, 0.12, 9000);
  camera.rotation.order = 'YXZ';
  const resize = () => {
    renderer.setSize(root.clientWidth, root.clientHeight, false);
    camera.aspect = root.clientWidth / Math.max(1, root.clientHeight);
    camera.updateProjectionMatrix();
  };
  resize();
  on(window, 'resize', resize);

  const cur = moodState('golden');
  let moodKey = 'golden';
  const target = moodState('golden');
  const windU = { uTime: { value: 0 }, uWind: { value: 1 } };

  /* Sky, sun, moon light */
  await step(0.05, 'Painting the sky');
  const sky = new Sky();
  sky.scale.setScalar(4500);
  scene.add(sky);
  const sun = new THREE.DirectionalLight('#ffb470', 3);
  sun.castShadow = !coarse;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -70, right: 70, top: 70, bottom: -70, near: 1, far: 420 });
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.5;
  scene.add(sun, sun.target);
  const hemi = new THREE.HemisphereLight('#ffcf9f', '#3b4a3a', 0.55);
  scene.add(hemi);
  const sunDir = new THREE.Vector3();
  const skyDir = new THREE.Vector3();

  /* Terrain */
  await step(0.15, 'Raising the land');
  const TS = 440, TC = { x: 25, z: 0 }, TSEG = 220;
  const tg = new THREE.PlaneGeometry(TS, TS, TSEG, TSEG);
  tg.rotateX(-Math.PI / 2);
  const tp = tg.attributes.position;
  for (let i = 0; i < tp.count; i++) {
    const x = tp.getX(i) + TC.x, z = tp.getZ(i) + TC.z;
    tp.setX(i, x); tp.setZ(i, z); tp.setY(i, H(x, z));
  }
  tg.computeVertexNormals();
  const tcol = new Float32Array(tp.count * 3);
  const tn = tg.attributes.normal;
  const cs = {
    wet: new THREE.Color('#9b9170'), bed: new THREE.Color('#5d7f82'), sand: new THREE.Color('#e6d6a4'), sand2: new THREE.Color('#d6c18a'),
    g1: new THREE.Color('#78a345'), g2: new THREE.Color('#3f7030'), r1: new THREE.Color('#85837b'), r2: new THREE.Color('#6a6962'),
  };
  const tmp = new THREE.Color(), tmp2 = new THREE.Color();
  const row = TSEG + 1;
  for (let i = 0; i < tp.count; i++) {
    const x = tp.getX(i), z = tp.getZ(i), h = tp.getY(i), ny = tn.getY(i);
    const n = fbm(x * 0.08, z * 0.08, 3);
    if (h < -0.2) tmp.copy(cs.wet).lerp(cs.bed, smooth(-0.2, -3, h));
    else {
      tmp.copy(cs.sand).lerp(cs.sand2, n);
      tmp.lerp(cs.wet, 1 - smooth(0, 0.7, h));
      const g = smooth(1.5, 3.0, h + (n - 0.5) * 1.2);
      if (g > 0) { tmp2.copy(cs.g1).lerp(cs.g2, fbm(x * 0.03 + 3, z * 0.03, 2)); tmp.lerp(tmp2, g); }
      const rk = Math.max(smooth(0.3, 0.55, 1 - ny) * smooth(1.8, 3, h), smooth(14, 18, h + (n - 0.5) * 3));
      const dI = Math.hypot(x - ISLET.x, z - ISLET.z);
      const ik = dI < 13 ? smooth(1.2, 2.2, h) * (1 - smooth(11, 13, dI)) : 0;
      const k = Math.max(rk, ik);
      if (k > 0) { tmp2.copy(cs.r1).lerp(cs.r2, n); tmp.lerp(tmp2, k); }
    }
    if (h > 0) {
      const nb = [i - 1, i + 1, i - row, i + row].filter((q) => q >= 0 && q < tp.count);
      let av = 0; nb.forEach((q) => { av += tp.getY(q); }); av /= nb.length;
      const ao = 1 - clamp((av - h) * 0.32, 0, 0.42) + clamp((h - av) * 0.1, 0, 0.1);
      const patch = 0.86 + 0.28 * fbm(x * 0.33 + 11, z * 0.33, 2);
      tmp.multiplyScalar(ao * patch);
    }
    tcol[i * 3] = tmp.r; tcol[i * 3 + 1] = tmp.g; tcol[i * 3 + 2] = tmp.b;
  }
  tg.setAttribute('color', new THREE.BufferAttribute(tcol, 3));
  const gS = groundSurface();
  const dtex = gS.map;
  dtex.repeat.set(110, 110);
  gS.bump.repeat.set(110, 110);
  const terrain = new THREE.Mesh(tg, new THREE.MeshStandardMaterial({ vertexColors: true, map: dtex, bumpMap: gS.bump, bumpScale: 1.6, roughness: 1, metalness: 0 }));
  terrain.receiveShadow = true;
  scene.add(terrain);

  /* Water: waves, foam where the sea meets sand, one big plane that follows you */
  await step(0.3, 'Filling the sea');
  const HN = 512;
  const hd = new Uint8Array(HN * HN * 4);
  for (let j = 0; j < HN; j++) for (let i = 0; i < HN; i++) {
    const x = TC.x - TS / 2 + ((i + 0.5) / HN) * TS, z = TC.z - TS / 2 + ((j + 0.5) / HN) * TS;
    const o = (j * HN + i) * 4;
    hd[o] = clamp((H(x, z) + 12) / 48) * 255; hd[o + 3] = 255;
  }
  const htex = new THREE.DataTexture(hd, HN, HN, THREE.RGBAFormat);
  htex.magFilter = htex.minFilter = THREE.LinearFilter;
  htex.needsUpdate = true;
  const waveGLSL = `
    float waveH(vec2 p, float t, float fade){
      float h = 0.;
      h += sin(dot(p, vec2(.8,.6))*.35 + t*1.1)*.9;
      h += sin(dot(p, vec2(-.5,.86))*.52 + t*1.4)*.5;
      h += sin(dot(p, vec2(.2,-.98))*.9 + t*1.9)*.25*fade;
      h += sin(dot(p, vec2(-.9,-.4))*1.5 + t*2.4)*.12*fade;
      return h*uAmp*.5;
    }
    float terr(vec2 p){
      vec2 uv = (p - uTexRect.xy)/uTexRect.z + .5;
      if (uv.x<0.||uv.y<0.||uv.x>1.||uv.y>1.) return -12.;
      return texture2D(uHeightTex, uv).r*48. - 12.;
    }`;
  const waterU = {
    uTime: { value: 0 }, uAmp: { value: 1 }, uHeightTex: { value: htex }, uTexRect: { value: new THREE.Vector3(TC.x, TC.z, TS) },
    uSunDir: { value: sunDir }, uSunColor: { value: new THREE.Color() }, uSunInt: { value: 1 },
    uDeep: { value: new THREE.Color() }, uShallow: { value: new THREE.Color() },
    uSkyTop: { value: new THREE.Color() }, uSkyHor: { value: new THREE.Color() },
    uFogColor: { value: new THREE.Color() }, uFogD: { value: 0.002 }, uStorm: { value: 0 },
  };
  const water = new THREE.Mesh(
    new THREE.PlaneGeometry(1200, 1200, 400, 400).rotateX(-Math.PI / 2),
    new THREE.ShaderMaterial({
      uniforms: waterU, transparent: true, depthWrite: false,
      vertexShader: `uniform float uTime,uAmp; uniform sampler2D uHeightTex; uniform vec3 uTexRect;
        varying vec3 vWorld; varying vec3 vN; varying float vWave;
        ${waveGLSL}
        void main(){
          vec4 wp = modelMatrix*vec4(position,1.);
          float depth = -terr(wp.xz);
          float k = mix(.2,1.,smoothstep(0.,4.,depth));
          float e = .7;
          float fade = 1. - smoothstep(50., 220., length(cameraPosition - wp.xyz));
          float h = waveH(wp.xz,uTime,fade)*k;
          float hx = waveH(wp.xz+vec2(e,0.),uTime,fade)*k;
          float hz = waveH(wp.xz+vec2(0.,e),uTime,fade)*k;
          wp.y += h;
          vN = normalize(vec3(-(hx-h)/e,1.,-(hz-h)/e));
          vWave = h; vWorld = wp.xyz;
          gl_Position = projectionMatrix*viewMatrix*wp;
        }`,
      fragmentShader: `uniform float uTime,uAmp,uSunInt,uFogD,uStorm; uniform sampler2D uHeightTex; uniform vec3 uTexRect;
        uniform vec3 uSunDir,uSunColor,uDeep,uShallow,uSkyTop,uSkyHor,uFogColor;
        varying vec3 vWorld; varying vec3 vN; varying float vWave;
        ${waveGLSL}
        void main(){
          vec2 p = vWorld.xz; float t = uTime;
          vec2 q = mat2(.8,-.6,.6,.8)*p;
          vec3 d = vec3(sin(p.x*1.7+t*1.3)+sin(q.y*2.3-t*1.1)+sin(q.x*1.1+q.y*.7+t*.7), 0., sin(p.y*1.5+t*1.2)+sin(q.x*2.9-t*.9)+sin(q.y*1.3-q.x*.8-t*.6))*.017;
          vec3 V = normalize(cameraPosition - vWorld);
          float cd = length(cameraPosition - vWorld);
          vec3 N = normalize(vN + d*(1.-smoothstep(15.,90.,cd)));
          N = normalize(mix(N, vec3(0.,1.,0.), smoothstep(120.,520.,cd)));
          float th = terr(p);
          float depth = -th;
          float fres = pow(1.-max(dot(N,V),0.),4.)*.9+.04;
          vec3 R = reflect(-V,N);
          vec3 skyc = mix(uSkyHor,uSkyTop,clamp(pow(max(R.y,0.),.6),0.,1.));
          float spec = pow(max(dot(R,uSunDir),0.),220.)*uSunInt + pow(max(dot(R,uSunDir),0.),18.)*.12*uSunInt;
          vec3 body = mix(uShallow,uDeep,smoothstep(.2,5.,depth));
          body += uSunColor*uSunInt*.04*smoothstep(0.,2.,depth)*(1.-smoothstep(2.,6.,depth));
          vec3 col = mix(body,skyc,fres) + uSunColor*spec;
          float band = smoothstep(.55,0.,abs(th+.05+.22*sin(t*.9+p.x*.05+p.y*.04)));
          float n = (sin(p.x*.9+t)+sin(p.y*1.1-t*.8)+sin((p.x+p.y)*.6+t*.5))/3.*.5+.5;
          float foam = band*smoothstep(.25,.7,n+.25) + smoothstep(.15,-.25,th)*smoothstep(.05,.0,abs(th))*.0;
          foam += uStorm*smoothstep(.55,.95,vWave/(uAmp*.5+.001)*.5+.5+(n-.5)*.4*(1.-smoothstep(30.,110.,cd)))*.55*(1.-smoothstep(70.,260.,cd));
          col = mix(col, vec3(.95), clamp(foam,0.,1.)*.85);
          float dist = length(cameraPosition - vWorld);
          float f = 1. - exp(-uFogD*uFogD*dist*dist);
          col = mix(col, uFogColor, f);
          float alpha = mix(.4,1.,smoothstep(0.,3.,depth));
          gl_FragColor = vec4(col, clamp(alpha+foam*.5,0.,1.));
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    }),
  );
  water.frustumCulled = false;
  scene.add(water);

  const waveJS = (x, z, t, amp) => {
    let h = 0;
    h += Math.sin((x * 0.8 + z * 0.6) * 0.35 + t * 1.1) * 0.9;
    h += Math.sin((x * -0.5 + z * 0.86) * 0.52 + t * 1.4) * 0.5;
    h += Math.sin((x * 0.2 - z * 0.98) * 0.9 + t * 1.9) * 0.25;
    h += Math.sin((x * -0.9 - z * 0.4) * 1.5 + t * 2.4) * 0.12;
    return h * amp * 0.5;
  };

  /* ---------- Sky dressing and distant islands ---------- */
  await step(0.42, 'Hanging the clouds');
  const cc = document.createElement('canvas');
  cc.width = cc.height = 256;
  const cg = cc.getContext('2d');
  for (let i = 0; i < 18; i++) {
    const x = rr(70, 186), y = rr(90, 166), r = rr(40, 80);
    const gr = cg.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, 'rgba(255,255,255,.26)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    cg.fillStyle = gr; cg.fillRect(0, 0, 256, 256);
  }
  const cloudMat = new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cc), transparent: true, depthWrite: false, fog: false, opacity: 0.6 });
  const clouds = [];
  for (let i = 0; i < 46; i++) {
    const s = new THREE.Sprite(cloudMat);
    const a = rand() * Math.PI * 2, d = rr(500, 2200);
    s.position.set(Math.cos(a) * d, rr(140, 420), Math.sin(a) * d);
    s.scale.set(rr(500, 1100), rr(200, 380), 1);
    s.userData = { a, d, sp: rr(0.002, 0.006), y: s.position.y };
    clouds.push(s); scene.add(s);
  }
  const starGeo = new THREE.BufferGeometry();
  const sp = new Float32Array(1600 * 3);
  for (let i = 0; i < 1600; i++) {
    const u = rand() * Math.PI * 2, v = Math.acos(rr(0.02, 1));
    sp[i * 3] = Math.sin(v) * Math.cos(u) * 3600; sp[i * 3 + 1] = Math.cos(v) * 3600; sp[i * 3 + 2] = Math.sin(v) * Math.sin(u) * 3600;
  }
  starGeo.setAttribute('position', new THREE.BufferAttribute(sp, 3));
  const starMat = new THREE.PointsMaterial({ size: 2.2, sizeAttenuation: false, color: '#ffffff', transparent: true, opacity: 0, depthWrite: false, fog: false });
  const stars = new THREE.Points(starGeo, starMat);
  scene.add(stars);
  const mc = document.createElement('canvas');
  mc.width = mc.height = 256;
  const mg = mc.getContext('2d');
  const mgr = mg.createRadialGradient(128, 128, 20, 128, 128, 128);
  mgr.addColorStop(0, 'rgba(210,225,255,.55)'); mgr.addColorStop(1, 'rgba(210,225,255,0)');
  mg.fillStyle = mgr; mg.fillRect(0, 0, 256, 256);
  mg.fillStyle = '#eef3ff'; mg.beginPath(); mg.arc(128, 128, 30, 0, 7); mg.fill();
  const moonMat = new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(mc), transparent: true, depthWrite: false, fog: false, opacity: 0 });
  const moon = new THREE.Sprite(moonMat);
  moon.scale.set(560, 560, 1);
  scene.add(moon);

  const farMat = new THREE.MeshLambertMaterial({ vertexColors: true });
  for (let k = 0; k < 6; k++) {
    const g = new THREE.IcosahedronGeometry(1, 4);
    const pa = g.attributes.position, col = new Float32Array(pa.count * 3);
    for (let i = 0; i < pa.count; i++) {
      const x = pa.getX(i), y = pa.getY(i), z = pa.getZ(i);
      const nz = fbm(x * 2 + k * 7, z * 2 + k, 3);
      const rad = 1 + (nz - 0.5) * 0.5;
      pa.setXYZ(i, x * rad, y < 0 ? y * 0.3 : y * (0.35 + nz * 0.5), z * rad);
      const hh = pa.getY(i);
      tmp.set('#cdbf8a').lerp(tmp2.set('#2f5a2c'), smooth(0.02, 0.1, hh)).lerp(tmp2.set('#6f6e66'), smooth(0.4, 0.75, hh));
      col[i * 3] = tmp.r; col[i * 3 + 1] = tmp.g; col[i * 3 + 2] = tmp.b;
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    g.computeVertexNormals();
    const m = new THREE.Mesh(g, farMat);
    const a = (k / 6) * Math.PI * 2 + rr(-0.3, 0.3), d = rr(680, 1050), sc = rr(130, 260);
    m.position.set(Math.cos(a) * d, -2, Math.sin(a) * d);
    m.scale.set(sc, sc * rr(0.4, 0.6), sc * rr(0.7, 1.1));
    scene.add(m);
  }

  /* ---------- Where things go ---------- */
  await step(0.52, 'Planting the forest');
  const colliders = [];
  const boxes = [];
  const excl = [];
  const shoreR = (a) => { let r = 0; const c = Math.cos(a * DEG), s = Math.sin(a * DEG); while (r < 260 && H(c * r, s * r) > 1.0) r++; return r; };
  const dirOf = (a) => ({ x: Math.cos(a * DEG), z: Math.sin(a * DEG) });
  const P = {};
  { const d = dirOf(200), r = shoreR(200); P.spawn = { x: d.x * (r - 3), z: d.z * (r - 3) }; P.shore200 = r;
    P.fire = { x: d.x * (r - 8) - d.z * 5, z: d.z * (r - 8) + d.x * 5 }; }
  { const d = dirOf(150), r = shoreR(150); P.dock = { d, r }; }
  { const d = dirOf(75), r = shoreR(75); P.light = { x: d.x * (r - 9), z: d.z * (r - 9) }; }
  { const d = dirOf(250); let r = shoreR(250) - 5; while (r > 10 && H(d.x * r, d.z * r) < 5.5) r--; P.shed = { x: d.x * r, z: d.z * r, d }; }
  P.cup = { x: ISLET.x + 0.8, z: ISLET.z + 0.6 };
  excl.push({ ...P.fire, r: 4 }, { ...P.spawn, r: 5 }, { ...P.light, r: 7 }, { x: P.shed.x, z: P.shed.z, r: 10 }, { x: P.cup.x, z: P.cup.z, r: 5 });
  const free = (x, z, pad = 0) => !excl.some((e) => Math.hypot(x - e.x, z - e.z) < e.r + pad);
  const dockPts = [];
  for (let s = -4; s <= 16; s += 1) dockPts.push({ x: P.dock.d.x * (P.dock.r + s), z: P.dock.d.z * (P.dock.r + s) });
  excl.push({ ...dockPts[2], r: 5 });

  /* ---------- Trees, grass, flowers, rocks ---------- */
  const swayMat = (m, amt = 1) => {
    m.onBeforeCompile = (sh) => {
      sh.uniforms.uTime = windU.uTime; sh.uniforms.uWind = windU.uWind;
      sh.vertexShader = `uniform float uTime; uniform float uWind;\n${sh.vertexShader.replace('#include <begin_vertex>', `
        #include <begin_vertex>
        float hh = max(position.y, 0.0);
        #ifdef USE_INSTANCING
          float ph = instanceMatrix[3].x*0.21 + instanceMatrix[3].z*0.17;
        #else
          float ph = 0.0;
        #endif
        transformed.x += (sin(uTime*1.25+ph) + 0.5*sin(uTime*2.7+ph*1.7)) * hh*hh * ${(0.0035 * amt).toFixed(5)} * uWind;
        transformed.z += cos(uTime*1.05+ph) * hh*hh * ${(0.0028 * amt).toFixed(5)} * uWind;`)}`;
    };
    return m;
  };
  const frond = (len = 3.6, wid = 0.75, droop = 1.4, cA = '#3f6e26', cB = '#76a93e') => {
    const pos = [], idx = [], col = [], segs = 10, A = new THREE.Color(cA), B = new THREE.Color(cB), t = new THREE.Color();
    for (let i = 0; i <= segs; i++) {
      const u = i / segs, x = u * len, y = u * 0.9 - droop * u * u * 1.1;
      const leaflet = i % 2 ? 0.62 : 1;
      const w = wid * Math.pow(Math.sin(Math.PI * Math.min(1, u * 1.05 + 0.05)), 0.8) * (1 - u * 0.35) * leaflet;
      const dz = 0.1 * u * (i % 2 ? -1 : 1);
      pos.push(x, y - 0.05 * leaflet, -w, x, y - 0.05 * leaflet, w, x, y + 0.02, dz);
      t.copy(A).lerp(B, clamp(u * 1.1 + (i % 2) * 0.12));
      col.push(t.r * 0.8, t.g * 0.8, t.b * 0.8, t.r * 0.8, t.g * 0.8, t.b * 0.8, t.r, t.g, t.b);
    }
    for (let i = 0; i < segs; i++) { const a = i * 3; idx.push(a, a + 3, a + 2, a + 2, a + 3, a + 5, a + 2, a + 5, a + 4, a + 2, a + 4, a + 1); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
    g.setIndex(idx); g.computeVertexNormals();
    return g.toNonIndexed();
  };
  const paintFn = (g, fn) => {
    g.deleteAttribute('uv'); g = g.index ? g.toNonIndexed() : g;
    const p = g.attributes.position, c = new Float32Array(p.count * 3), t = new THREE.Color();
    for (let i = 0; i < p.count; i++) { fn(p.getX(i), p.getY(i), p.getZ(i), t); c[i * 3] = t.r; c[i * 3 + 1] = t.g; c[i * 3 + 2] = t.b; }
    g.setAttribute('color', new THREE.BufferAttribute(c, 3));
    return g;
  };
  // an organic blob: welded, noise-displaced, smooth-shaded, darker underneath (baked occlusion)
  const leafBlob = (r, detail, cx, cy, cz, k, low, high, squash = 0.85) => {
    let g = new THREE.IcosahedronGeometry(r, detail);
    g.deleteAttribute('uv'); g.deleteAttribute('normal');
    g = mergeVertices(g, 0.001);
    const p = g.attributes.position, col = new Float32Array(p.count * 3), A = new THREE.Color(low), B = new THREE.Color(high), t = new THREE.Color();
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
      const n = fbm(x * 1.5 + k * 7, z * 1.5 + y * 1.2 + k, 3), n2 = vnoise(x * 5 + k, z * 5 + y * 5);
      const s = 1 + (n - 0.5) * 0.7 + (n2 - 0.5) * 0.22;
      p.setXYZ(i, x * s, y * s * squash, z * s);
      const hf = clamp((y / r) * 0.5 + 0.5);
      t.copy(A).lerp(B, clamp(hf * 0.85 + (n2 - 0.5) * 0.35));
      col[i * 3] = t.r; col[i * 3 + 1] = t.g; col[i * 3 + 2] = t.b;
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    g.computeVertexNormals();
    return put(g.toNonIndexed(), cx, cy, cz);
  };
  const barkCol = (c1, c2) => (x, y, z, t) => { const rr2 = vnoise(Math.atan2(z, x) * 3.2, y * 1.6); t.set(c1).lerp(new THREE.Color(c2), rr2); };
  const palmParts = [];
  { const crv = new THREE.CatmullRomCurve3([new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.4, 2.6, 0), new THREE.Vector3(1.0, 5, 0), new THREE.Vector3(1.9, 7.2, 0)]);
    palmParts.push(paintFn(new THREE.TubeGeometry(crv, 18, 0.27, 8), (x, y, z, t) => { const ring = 0.5 + 0.5 * Math.sin(y * 9); t.set('#8a6a47').lerp(new THREE.Color('#5a4128'), ring * 0.55 + vnoise(x * 4, z * 4 + y) * 0.2); })); }
  for (let i = 0; i < 11; i++) {
    const f = frond(3.7 + (i % 3) * 0.3, 0.8, 1.2 + (i % 4) * 0.25);
    put(f, 0, 0, 0, 0, 0, 0.2 + (i % 4) * 0.13);
    put(f, 0, 0, 0, 0, (i / 11) * Math.PI * 2 + rr(-0.15, 0.15), 0);
    put(f, 1.9, 7.2, 0);
    palmParts.push(f);
  }
  for (let i = 0; i < 4; i++) palmParts.push(paint(new THREE.IcosahedronGeometry(0.24, 1), '#5a3d22').translate(1.9 + rr(-0.25, 0.25), 6.95, rr(-0.25, 0.25)));
  const broadParts = [paintFn(new THREE.CylinderGeometry(0.2, 0.4, 3.6, 9, 3), barkCol('#6b4a2e', '#4a3220')), paintFn(put(new THREE.CylinderGeometry(0.07, 0.12, 1.5, 6), 0.5, 3.3, 0, 0, 0, -0.8), barkCol('#6b4a2e', '#4a3220')), paintFn(put(new THREE.CylinderGeometry(0.06, 0.1, 1.3, 6), -0.4, 3.2, 0.2, 0.3, 0, 0.7), barkCol('#6b4a2e', '#4a3220'))];
  [[0, 4.7, 0, 1.9, 1], [1.4, 3.9, 0.6, 1.4, 2], [-1.3, 4.1, -0.7, 1.5, 3], [0.3, 5.7, 0.2, 1.2, 4], [-0.2, 3.7, 1.3, 1.1, 5], [0.8, 4.2, -1.3, 1.2, 6]].forEach(([x, y, z, r, k]) => broadParts.push(leafBlob(r, (k < 4 && !coarse) ? 2 : 1, x, y, z, k, '#1f4a22', k % 2 ? '#6fa23c' : '#5c9a36')));
  const pineParts = [paintFn(new THREE.CylinderGeometry(0.2, 0.36, 2.6, 8, 2), barkCol('#5d4129', '#3e2b1b'))];
  [[2.7, 2.6, 2.9, 1], [2.3, 2.5, 4.3, 2], [1.9, 2.4, 5.7, 3], [1.5, 2.2, 7.0, 4], [1.1, 2.0, 8.2, 5], [0.65, 1.8, 9.2, 6]].forEach(([r, h, y, k]) => {
    let g = new THREE.ConeGeometry(r, h, 14, 3); g.deleteAttribute('uv'); g.deleteAttribute('normal'); g = mergeVertices(g, 0.001);
    const p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), yy = p.getY(i), z = p.getZ(i), ang = Math.atan2(z, x), rad = Math.hypot(x, z);
      const tooth = 1 + 0.13 * Math.sin(ang * 7 + k) + (vnoise(ang * 3 + k, yy * 2) - 0.5) * 0.28;
      const droop = rad > 0.01 ? -0.2 * (rad / r) * (rad / r) * h * 0.5 : 0;
      p.setXYZ(i, x * tooth, yy + droop, z * tooth);
    }
    g.computeVertexNormals();
    const shade = (x, yy, z, t) => { const hf = clamp((yy + h / 2) / h), rad = Math.hypot(x, z) / r; t.set('#143a26').lerp(new THREE.Color(k % 2 ? '#3d7440' : '#356a3c'), clamp(0.2 + hf * 0.5 + (1 - rad) * 0.5 + (vnoise(x * 4 + k, z * 4) - 0.5) * 0.3)); };
    const pg = paintFn(g, shade);
    pineParts.push(put(pg, 0, y, 0, 0, k * 0.9, 0));
  });
  // instanced meshes are split into ~48 m cells so the camera and the sun's shadow can skip what they can't see
  const CELL = 48;
  const chunk = (list, fn) => {
    const cells = new Map();
    list.forEach((t) => { const k = `${Math.floor(t.x / CELL)},${Math.floor(t.z / CELL)}`; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(t); });
    cells.forEach(fn);
  };
  const mkTrees = (parts, list, amt, tint) => {
    if (!list.length) return null;
    const mat = swayMat(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, side: THREE.DoubleSide }), amt);
    const geom = merge(parts);
    chunk(list, (arr) => {
      const im = new THREE.InstancedMesh(geom, mat, arr.length);
      const d = new THREE.Object3D(), c = new THREE.Color();
      arr.forEach((t, i) => {
        d.position.set(t.x, t.y - 0.15, t.z); d.rotation.set(0, rand() * 6.28, 0); d.scale.setScalar(t.s); d.updateMatrix();
        im.setMatrixAt(i, d.matrix);
        im.setColorAt(i, c.setScalar(tint[0] + rand() * tint[1]));
      });
      im.castShadow = true; im.receiveShadow = true;
      im.computeBoundingSphere();
      scene.add(im);
    });
  };
  const palms = [], broads = [], pines = [];
  for (let n = 0; n < 9000 && (palms.length < 90 || broads.length < 230 || pines.length < 150); n++) {
    const a = rand() * 6.283, r = Math.sqrt(rand()) * 135;
    const x = Math.cos(a) * r, z = Math.sin(a) * r, h = H(x, z);
    if (h < 0.9 || h > 14.5 || !free(x, z, 1.5) || Math.abs(H(x + 1, z) - h) > 1.1 || Math.abs(H(x, z + 1) - h) > 1.1) continue;
    if (segDist(x, z, BAR_A.x, BAR_A.z, ISLET.x, ISLET.z) < 8) continue;
    const f = fbm(x * 0.03 + 40, z * 0.03 + 7, 3);
    if (h < 3.4) { if (palms.length < 90 && rand() < 0.35) { palms.push({ x, y: h, z, s: rr(0.85, 1.3) }); colliders.push({ x, z, r: 0.4 }); } }
    else if (f > 0.46) {
      if (h > 9 && pines.length < 150) { pines.push({ x, y: h, z, s: rr(0.8, 1.5) }); colliders.push({ x, z, r: 0.6 }); }
      else if (h <= 9 && broads.length < 230) { broads.push({ x, y: h, z, s: rr(0.8, 1.4) }); colliders.push({ x, z, r: 0.65 }); }
    }
  }
  [[ISLET.x - 3, ISLET.z + 4], [ISLET.x + 4, ISLET.z - 3]].forEach(([x, z]) => { const h = H(x, z); if (h > 1.2) { palms.push({ x, y: h, z, s: 0.9 }); colliders.push({ x, z, r: 0.4 }); } });
  mkTrees(palmParts, palms, 3, [0.8, 0.3]);
  mkTrees(broadParts, broads, 1, [0.75, 0.4]);
  mkTrees(pineParts, pines, 1.2, [0.8, 0.35]);

  await step(0.66, 'Growing the meadow');
  const blade = [], bcol = [], bnrm = [];
  { const cB = new THREE.Color('#1c3a10'), cM = new THREE.Color('#3f6a1f'), cT = new THREE.Color('#8fb04a');
    const tri = (p, c) => { p.forEach((v, i) => { blade.push(v[0], v[1], v[2]); bcol.push(c[i].r, c[i].g, c[i].b); bnrm.push(0, 1, 0); }); };
    for (let b = 0; b < 5; b++) {
      const ang = rand() * 6.283, c = Math.cos(ang), sn = Math.sin(ang), off = rr(0.02, 0.16), ox = Math.cos(ang * 1.7) * off, oz = Math.sin(ang * 1.7) * off;
      const h = rr(0.5, 1), lean = rr(0.06, 0.34), la = rand() * 6.283, lx = Math.cos(la), lz = Math.sin(la), w = 0.022;
      const P0 = [ox - w * c, 0, oz - w * sn], P1 = [ox + w * c, 0, oz + w * sn];
      const M0 = [ox - w * 0.7 * c + lx * lean * 0.35, h * 0.55, oz - w * 0.7 * sn + lz * lean * 0.35], M1 = [ox + w * 0.7 * c + lx * lean * 0.35, h * 0.55, oz + w * 0.7 * sn + lz * lean * 0.35];
      const T = [ox + lx * lean, h * (1 - lean * 0.25), oz + lz * lean];
      tri([P0, P1, M1], [cB, cB, cM]); tri([P0, M1, M0], [cB, cM, cM]); tri([M0, M1, T], [cM, cM, cT]);
    }
  }
  const bg = new THREE.BufferGeometry();
  bg.setAttribute('position', new THREE.Float32BufferAttribute(blade, 3));
  bg.setAttribute('color', new THREE.Float32BufferAttribute(bcol, 3));
  bg.setAttribute('normal', new THREE.Float32BufferAttribute(bnrm, 3));
  const grassPts = [];
  for (let n = 0; n < 140000 && grassPts.length < (coarse ? 9000 : 18000); n++) {
    const a = rand() * 6.283, r = Math.sqrt(rand()) * 120;
    const x = Math.cos(a) * r, z = Math.sin(a) * r, h = H(x, z);
    if (h < 2.1 || h > 11 || !free(x, z, -2) || Math.abs(H(x + 1, z) - h) > 1.3) continue;
    grassPts.push({ x, y: h, z });
  }
  const grassMat = swayMat(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), 70);
  chunk(grassPts, (arr) => {
    const grass = new THREE.InstancedMesh(bg, grassMat, arr.length);
    const d = new THREE.Object3D(), c = new THREE.Color();
    arr.forEach((g, i) => { d.position.set(g.x, g.y - 0.05, g.z); d.rotation.set(0, rand() * 6.28, 0); d.scale.set(rr(0.8, 1.3), rr(0.45, 0.95), rr(0.8, 1.3)); d.updateMatrix(); grass.setMatrixAt(i, d.matrix); grass.setColorAt(i, c.setScalar(rr(0.75, 1.2))); });
    grass.receiveShadow = true;
    grass.computeBoundingSphere();
    scene.add(grass);
  });

  const flowerPts = grassPts.filter((g) => g.y < 7 && fbm(g.x * 0.03 + 40, g.z * 0.03 + 7, 3) < 0.5).filter(() => rand() < 0.07);
  const flowers = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.05, 1), new THREE.MeshLambertMaterial(), flowerPts.length);
  { const pal = ['#ffd23f', '#ff6b6b', '#ffffff', '#b28dff', '#ff9f43'].map((c) => new THREE.Color(c)), d = new THREE.Object3D();
    flowerPts.forEach((g, i) => { d.position.set(g.x, g.y + rr(0.18, 0.36), g.z); d.rotation.set(0, 0, 0); d.scale.setScalar(rr(0.8, 1.5)); d.updateMatrix(); flowers.setMatrixAt(i, d.matrix); flowers.setColorAt(i, pal[i % pal.length]); }); }
  flowers.frustumCulled = false;
  scene.add(flowers);

  const rockR = rockSurface();
  const rockMat = new THREE.MeshStandardMaterial({ map: rockR.map, bumpMap: rockR.bump, bumpScale: 5, color: '#c4c0b4', roughness: 1 });
  const rockUV = (g, k = 0) => {
    g.deleteAttribute('uv'); g.deleteAttribute('normal');
    g = mergeVertices(g, 0.001);
    const p = g.attributes.position, uv = new Float32Array(p.count * 2);
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
      const n = fbm(x * 1.7 + k, z * 1.7 + y * 1.3 + k * 0.3, 3), n2 = vnoise(x * 6 + k, y * 6 + z * 6);
      const s2 = 0.72 + n * 0.62 + (n2 - 0.5) * 0.1;
      const yy = y < 0 ? y * 0.7 : y;
      p.setXYZ(i, x * s2, yy * s2, z * s2);
      uv[i * 2] = x * 0.42 + z * 0.23 + 0.5; uv[i * 2 + 1] = yy * 0.42 - z * 0.2 + 0.5;
    }
    g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    g.computeVertexNormals();
    return g;
  };
  const rockG = rockUV(new THREE.IcosahedronGeometry(1, 3), 2);
  const rockPts = [];
  for (let n = 0; n < 4000 && rockPts.length < 80; n++) {
    const a = rand() * 6.283, r = Math.sqrt(rand()) * 135, x = Math.cos(a) * r, z = Math.sin(a) * r, h = H(x, z);
    if (h < 0.2 || !free(x, z, 1)) continue;
    if (h < 2.5 && rand() < 0.6) continue;
    rockPts.push({ x, y: h, z, s: rr(0.5, 2.2) });
  }
  const rocks = new THREE.InstancedMesh(rockG, rockMat, rockPts.length);
  { const d = new THREE.Object3D(); rockPts.forEach((rk, i) => { d.position.set(rk.x, rk.y - rk.s * 0.2, rk.z); d.rotation.set(rand() * 3, rand() * 6, rand() * 3); d.scale.set(rk.s, rk.s * rr(0.6, 1), rk.s * rr(0.8, 1.2)); d.updateMatrix(); rocks.setMatrixAt(i, d.matrix); if (rk.s > 0.55) colliders.push({ x: rk.x, z: rk.z, r: rk.s * 0.85 }); }); }
  rocks.castShadow = rocks.receiveShadow = true; rocks.frustumCulled = false;
  scene.add(rocks);

  /* ---------- Props: lighthouse, shed, dock, boat, campfire, the cup ---------- */
  await step(0.78, 'Building the lighthouse');
  const matV = (opts = {}) => new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85, ...opts });
  const groundMax = (x, z, w) => Math.max(H(x, z), H(x + w, z), H(x - w, z), H(x, z + w), H(x, z - w));
  const pbr = (s, o = {}) => new THREE.MeshStandardMaterial({ map: s.map, bumpMap: s.bump, bumpScale: 2.2, roughness: 0.92, metalness: 0, ...o });
  const S = {
    wall: woodSurface({ n: 8, dark: [96, 68, 46], light: [160, 122, 82], grey: 0.35 }),
    deck: woodSurface({ n: 5, dark: [88, 66, 46], light: [144, 112, 78], grey: 0.5, joints: 2 }),
    dark: woodSurface({ n: 6, dark: [50, 36, 26], light: [92, 66, 44], grey: 0.15 }),
    stone: stoneSurface({ base: [134, 129, 118] }),
    plaster: plasterSurface(),
    shingle: shingleSurface(),
  };
  const M = {
    wall: pbr(S.wall), deck: pbr(S.deck), dark: pbr(S.dark), stone: pbr(S.stone, { bumpScale: 3.2, roughness: 1 }),
    white: pbr(S.plaster, { color: '#f6f3ea', bumpScale: 1.1, roughness: 0.78 }), red: pbr(S.plaster, { color: '#c7382d', bumpScale: 1.1, roughness: 0.74 }),
    roof: pbr(S.shingle, { color: '#8a6a56', bumpScale: 3, roughness: 0.95 }),
    metal: new THREE.MeshStandardMaterial({ color: '#23282a', metalness: 0.5, roughness: 0.55 }),
    brass: new THREE.MeshStandardMaterial({ color: '#b08a3e', metalness: 0.8, roughness: 0.35 }),
    paper: new THREE.MeshStandardMaterial({ color: '#efe4c8', roughness: 1 }),
  };
  const winMat = new THREE.MeshStandardMaterial({ color: '#2a2f31', emissive: '#ffcf86', emissiveIntensity: 0.15, roughness: 0.2, metalness: 0.1 });
  const lanternMat = new THREE.MeshStandardMaterial({ color: '#ffe3a6', emissive: '#ffbf62', emissiveIntensity: 0.3, roughness: 0.4 });
  const shad = (m) => { m.castShadow = m.receiveShadow = true; return m; };
  const mesh = (g, m, parent) => { const o = shad(new THREE.Mesh(g, m)); if (parent) parent.add(o); return o; };
  const at = (o, x, y, z, ry = 0, rx = 0, rz = 0) => { o.position.set(x, y, z); o.rotation.set(rx, ry, rz); return o; };

  // Lighthouse
  const LH = new THREE.Group();
  const lhBase = groundMax(P.light.x, P.light.z, 3.4) + 0.2;
  {
    mesh(put(boxT(8.4, 7, 8.4, 3), 0, -3, 0), M.stone, LH);
    const wh = [], rd = [];
    for (let i = 0; i < 5; i++) {
      const r0 = 3.2 - i * 0.24, r1 = 3.2 - (i + 1) * 0.24;
      (i % 2 ? rd : wh).push(put(cylT(r1, r0, 4.4, 30, 3), 0, 2.2 + i * 4.4, 0));
    }
    mesh(mergeGeometries(wh), M.white, LH); mesh(mergeGeometries(rd), M.red, LH);
    const rail = [];
    rail.push(put(new THREE.CylinderGeometry(3.5, 3.5, 0.3, 30), 0, 22.15, 0));
    rail.push(put(new THREE.CylinderGeometry(2.1, 2.5, 0.5, 30), 0, 21.75, 0));
    for (let i = 0; i < 24; i++) { const a = (i / 24) * 6.283; rail.push(put(new THREE.CylinderGeometry(0.04, 0.04, 1.1, 5), Math.cos(a) * 3.38, 22.8, Math.sin(a) * 3.38)); }
    rail.push(put(new THREE.TorusGeometry(3.38, 0.05, 6, 40), 0, 23.35, 0, Math.PI / 2, 0, 0));
    rail.push(put(new THREE.TorusGeometry(3.38, 0.04, 6, 40), 0, 22.6, 0, Math.PI / 2, 0, 0));
    mesh(mergeGeometries(rail.map((g) => (g.index ? g : g))), M.metal, LH);
    const mul = [];
    for (let i = 0; i < 8; i++) { const a = (i / 8) * 6.283; mul.push(put(new THREE.BoxGeometry(0.1, 2.7, 0.1), Math.cos(a) * 1.44, 24.4, Math.sin(a) * 1.44)); }
    mul.push(put(new THREE.CylinderGeometry(1.7, 1.7, 0.2, 20), 0, 23.1, 0), put(new THREE.CylinderGeometry(1.55, 1.7, 0.18, 20), 0, 25.8, 0));
    mesh(mergeGeometries(mul), M.metal, LH);
    mesh(put(new THREE.ConeGeometry(2.05, 1.9, 24), 0, 26.8, 0), M.red, LH);
    mesh(put(new THREE.SphereGeometry(0.2, 10, 8), 0, 27.9, 0), M.brass, LH);
    mesh(put(new THREE.CylinderGeometry(0.02, 0.02, 1.6, 4), 0, 28.6, 0), M.metal, LH);
    mesh(put(boxT(1.75, 2.9, 0.5, 2), 0, 1.95, 3.0), M.stone, LH);
    mesh(put(boxT(1.2, 2.55, 0.2, 1.5), 0, 1.78, 3.18), M.dark, LH);
    mesh(put(new THREE.SphereGeometry(0.07, 8, 6), 0.4, 1.7, 3.32), M.brass, LH);
    for (let i = 0; i < 4; i++) {
      const y = 6.5 + i * 3.9, a = 0.9 + i * 1.55, r = 3.2 - 1.2 * (y / 22) + 0.02;
      mesh(put(new THREE.BoxGeometry(0.55, 1.0, 0.3), Math.sin(a) * r, y, Math.cos(a) * r, 0, a, 0), winMat, LH);
    }
  }
  const lampMat = new THREE.MeshStandardMaterial({ color: '#ffe9b0', emissive: '#ffd98a', emissiveIntensity: 0.2, transparent: true, opacity: 0.85 });
  const lamp = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.5, 2.6, 20), lampMat);
  lamp.position.y = 24.4;
  LH.add(lamp);
  LH.position.set(P.light.x, lhBase, P.light.z);
  scene.add(LH);
  boxes.push({ x: P.light.x, z: P.light.z, hx: 4.2, hz: 4.2, a: 0 });
  const beam = new THREE.Group();
  beam.position.set(P.light.x, lhBase + 24.4, P.light.z);
  const beamSpot = new THREE.SpotLight('#ffe2a0', 0, 320, 0.28, 0.6, 1);
  beamSpot.target.position.set(0, -4, 70);
  beam.add(beamSpot, beamSpot.target);
  const cone = new THREE.Mesh(put(new THREE.CylinderGeometry(0.4, 10, 90, 16, 1, true), 0, 0, 45, Math.PI / 2, 0, 0),
    new THREE.MeshBasicMaterial({ color: '#ffe6a8', transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
  beam.add(cone);
  scene.add(beam);

  // Shed
  await step(0.8, 'Hammering the shed together');
  const SH = new THREE.Group();
  const shFloor = groundMax(P.shed.x, P.shed.z, 2.6) + 0.3;
  {
    mesh(put(boxT(6, 8, 5, 3), 0, -3.95, 0), M.stone, SH);
    mesh(put(boxT(5.2, 3.2, 4.2, 2.4), 0, 1.7, 0), M.wall, SH);
    const gs = new THREE.Shape(); gs.moveTo(-2.6, 3.3); gs.lineTo(2.6, 3.3); gs.lineTo(0, 4.72); gs.closePath();
    [2.1, -2.22].forEach((z) => { const g = new THREE.ExtrudeGeometry(gs, { depth: 0.12, bevelEnabled: false }); const uv = g.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) / 2.4, uv.getY(i) / 2.4); mesh(put(g, 0, 0, z), M.wall, SH); });
    mesh(put(boxT(3.3, 0.16, 5.5, 1.6), -1.35, 3.9, 0, 0, 0, 0.55), M.roof, SH);
    mesh(put(boxT(3.3, 0.16, 5.5, 1.6), 1.35, 3.9, 0, 0, 0, -0.55), M.roof, SH);
    mesh(put(new THREE.BoxGeometry(0.5, 0.16, 5.6), 0, 4.84, 0), M.dark, SH);
    const trim = [];
    [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => trim.push(put(new THREE.BoxGeometry(0.2, 3.35, 0.2), sx * 2.62, 1.72, sz * 2.12)));
    trim.push(put(new THREE.BoxGeometry(5.5, 0.14, 0.14), 0, 0.12, 2.16), put(new THREE.BoxGeometry(5.5, 0.14, 0.14), 0, 3.32, 2.16));
    mesh(mergeGeometries(trim), M.dark, SH);
    mesh(put(boxT(1.4, 2.5, 0.12, 1.5), -0.8, 1.35, 2.13), M.dark, SH);
    mesh(put(boxT(1.0, 2.25, 0.1, 1.2), -0.8, 1.27, 2.2), M.wall, SH);
    mesh(put(new THREE.SphereGeometry(0.05, 8, 6), -0.4, 1.2, 2.27), M.brass, SH);
    [0.55, 1.95].forEach((y) => mesh(put(new THREE.BoxGeometry(0.9, 0.07, 0.05), -0.8, y, 2.27), M.metal, SH));
    mesh(put(new THREE.BoxGeometry(1.2, 1.0, 0.1), 1.5, 2.0, 2.14), M.dark, SH);
    mesh(put(new THREE.BoxGeometry(0.98, 0.78, 0.06), 1.5, 2.0, 2.2), winMat, SH);
    mesh(put(new THREE.BoxGeometry(0.04, 0.78, 0.07), 1.5, 2.0, 2.22), M.dark, SH);
    mesh(put(new THREE.BoxGeometry(0.98, 0.04, 0.07), 1.5, 2.0, 2.22), M.dark, SH);
    mesh(put(boxT(0.52, 0.98, 0.05, 1.2), 0.64, 2.0, 2.2), M.wall, SH);
    mesh(put(boxT(0.52, 0.98, 0.05, 1.2), 2.25, 2.0, 2.41, 0, -0.95, 0), M.wall, SH);
    mesh(put(new THREE.BoxGeometry(0.42, 0.52, 0.015), -0.8, 1.78, 2.265, 0, 0, 0.05), M.paper, SH);
    mesh(put(new THREE.SphereGeometry(0.03, 6, 5), -0.8, 2.02, 2.28), M.metal, SH);
    mesh(put(boxT(0.75, 2.4, 0.75, 1.5), 1.5, 4.3, -1.0), M.stone, SH);
    mesh(put(new THREE.BoxGeometry(0.95, 0.12, 0.95), 1.5, 5.55, -1.0), M.stone, SH);
    mesh(put(new THREE.BoxGeometry(0.06, 0.6, 0.06), -1.9, 2.85, 2.28), M.metal, SH);
    mesh(put(new THREE.CylinderGeometry(0.13, 0.11, 0.3, 8), -1.9, 2.5, 2.28), lanternMat, SH);
    mesh(put(new THREE.BoxGeometry(0.34, 0.04, 0.34), -1.9, 2.67, 2.28), M.metal, SH);
  }
  SH.position.set(P.shed.x, shFloor, P.shed.z);
  SH.rotation.y = Math.atan2(P.shed.d.x, P.shed.d.z);
  scene.add(SH);
  const shLocal = (lx, lz) => { const c = Math.cos(SH.rotation.y), s = Math.sin(SH.rotation.y); return { x: P.shed.x + lx * c + lz * s, z: P.shed.z - lx * s + lz * c }; };
  boxes.push({ x: P.shed.x, z: P.shed.z, hx: 3.0, hz: 2.7, a: SH.rotation.y });
  P.noteSpot = shLocal(0.55, 3.3);
  const shedLight = new THREE.PointLight('#ffbf62', 0, 16, 1.6);
  { const q = shLocal(-1.9, 3.0); shedLight.position.set(q.x, shFloor + 2.6, q.z); scene.add(shedLight); }
  // yard props, placed on the real ground
  {
    const ry = SH.rotation.y;
    const prop = (lx, lz, build, r) => { const q = shLocal(lx, lz), g = new THREE.Group(); g.position.set(q.x, H(q.x, q.z), q.z); g.rotation.y = ry + rr(-0.5, 0.5); build(g); scene.add(g); if (r) colliders.push({ x: q.x, z: q.z, r }); };
    prop(3.7, 3.2, (g) => {
      mesh(put(cylT(0.4, 0.46, 1.0, 14, 1.2), 0, 0.5, 0), M.dark, g);
      [0.2, 0.8].forEach((y) => mesh(put(new THREE.TorusGeometry(0.44 + (y > 0.5 ? 0 : 0.02), 0.025, 5, 20), 0, y, 0, Math.PI / 2, 0, 0), M.metal, g));
    }, 0.45);
    prop(-3.8, 3.0, (g) => {
      mesh(put(boxT(0.9, 0.8, 0.9, 1), 0, 0.4, 0), M.wall, g);
      mesh(put(boxT(0.7, 0.6, 0.7, 1), 0.05, 1.1, 0.02, 0.5), M.wall, g);
    }, 0.8);
    prop(-4.3, -0.5, (g) => {
      const logs = [];
      for (let r = 0; r < 3; r++) for (let i = 0; i < 6 - r; i++) logs.push(put(new THREE.CylinderGeometry(0.11, 0.11, 1.3, 7), -0.7 + i * 0.26 + r * 0.13, 0.12 + r * 0.22, 0, Math.PI / 2, 0, 0));
      mesh(mergeGeometries(logs), M.dark, g);
    }, 0.9);
  }

  // Dock and boat
  const dockParts = [];
  const dd = P.dock.d, dry = Math.atan2(dd.x, dd.z), perp = { x: -dd.z, z: dd.x };
  dockPts.forEach((p, i) => {
    if (i % 3 === 0) [-1.5, 1.5].forEach((o) => dockParts.push(put(cylT(0.14, 0.17, 4.2, 9, 1), p.x + perp.x * o, -1.1, p.z + perp.z * o)));
  });
  {
    const dg = new THREE.Group(); dg.position.set(dd.x * (P.dock.r + 6), 0, dd.z * (P.dock.r + 6)); dg.rotation.y = dry;
    mesh(put(boxT(3.2, 0.14, 21, 2.4, true), 0, 0.62, 0), M.deck, dg);
    [-1.2, 0, 1.2].forEach((x) => mesh(put(new THREE.BoxGeometry(0.16, 0.2, 21), x, 0.45, 0), M.dark, dg));
    [-1.62, 1.62].forEach((x) => mesh(put(new THREE.BoxGeometry(0.1, 0.1, 21), x, 0.74, 0), M.dark, dg));
    scene.add(dg);
  }
  mesh(mergeGeometries(dockParts), M.dark, scene);
  const dockEnd = dockPts[dockPts.length - 1];
  const dockLight = new THREE.PointLight('#ffcf8a', 0, 26, 1.6);
  dockLight.position.set(dockEnd.x, 2.4, dockEnd.z);
  scene.add(dockLight);
  const lampBulb = new THREE.Mesh(new THREE.SphereGeometry(0.18, 10, 8), new THREE.MeshBasicMaterial({ color: '#ffd98a' }));
  lampBulb.position.copy(dockLight.position);
  const lampPost = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.07, 2, 6), M.metal);
  lampPost.position.set(dockEnd.x, 1.5, dockEnd.z);
  scene.add(lampBulb, lampPost);

  const boat = new THREE.Group();
  {
    const hullG = new THREE.SphereGeometry(1, 28, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2);
    { const uv = hullG.attributes.uv; for (let i = 0; i < uv.count; i++) { const u = uv.getX(i), v = uv.getY(i); uv.setXY(i, v * 3, u * 6); } }
    const hull = shad(new THREE.Mesh(hullG, pbr(S.wall, { color: '#d9d2c4', side: THREE.DoubleSide, roughness: 0.6 })));
    hull.scale.set(1.1, 0.7, 2.8); hull.position.y = 0.45;
    boat.add(hull);
    const rim = shad(new THREE.Mesh(new THREE.TorusGeometry(1, 0.035, 6, 36), M.dark)); rim.scale.set(1.1, 2.8, 1); rim.rotation.x = Math.PI / 2; rim.position.y = 0.46; boat.add(rim);
    [-0.9, 0.5].forEach((z) => boat.add(at(shad(new THREE.Mesh(boxT(1.9, 0.07, 0.3, 1), M.wall)), 0, 0.5, z)));
    const mast = shad(new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 4.2, 8), M.dark)); mast.position.y = 2.5;
    const sail = shad(new THREE.Mesh(new THREE.PlaneGeometry(1.8, 3, 6, 6), new THREE.MeshStandardMaterial({ color: '#e9e3d2', side: THREE.DoubleSide, roughness: 1 })));
    { const sp = sail.geometry.attributes.position; for (let i = 0; i < sp.count; i++) sp.setZ(i, Math.sin((sp.getX(i) / 1.8 + 0.5) * Math.PI) * 0.22 * (1 - Math.abs(sp.getY(i)) / 3)); sail.geometry.computeVertexNormals(); }
    sail.position.set(0, 2.5, 0.2); sail.rotation.y = Math.PI / 2;
    boat.add(mast, sail);
    boat.add(at(shad(new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 2.2, 5), M.dark)), 0.8, 0.6, -0.2, 0, Math.PI / 2 - 0.25, 0.3));
  }
  const boatBase = { x: dockEnd.x + perp.x * 3.4 - dd.x * 4, z: dockEnd.z + perp.z * 3.4 - dd.z * 4 };
  boat.rotation.y = dry;
  scene.add(boat);
  colliders.push({ x: boatBase.x, z: boatBase.z, r: 1.9 });
  const DECK = 0.69;
  const dockAt = (x, z) => { const along = x * dd.x + z * dd.z - P.dock.r, across = x * perp.x + z * perp.z; return along > -4.4 && along < 16.3 && Math.abs(across) < 1.45 ? DECK : -99; };


  // Campfire
  const fireY = H(P.fire.x, P.fire.z);
  const fire = new THREE.Group();
  fire.position.set(P.fire.x, fireY, P.fire.z);
  {
    const st = [], lg = [];
    for (let i = 0; i < 8; i++) { const a = (i / 8) * 6.283; st.push(put(rockUV(new THREE.IcosahedronGeometry(0.3, 1), i * 3.1), Math.cos(a) * 0.88, 0.12, Math.sin(a) * 0.88, rand(), rand() * 6, 0, 1, 0.75, 1)); }
    for (let i = 0; i < 4; i++) lg.push(put(new THREE.CylinderGeometry(0.1, 0.12, 1.3, 8), 0, 0.28, 0, Math.PI / 2 - 0.25, (i / 4) * Math.PI, 0));
    lg.push(put(new THREE.CylinderGeometry(0.62, 0.7, 0.04, 16), 0, 0.02, 0));
    const fm = mesh(mergeGeometries(lg), M.dark, fire);
    mesh(mergeGeometries(st), rockMat, fire);
  }
  const flameMat = new THREE.MeshBasicMaterial({ color: '#ff9a3c', transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false });
  const flames = [0, 1, 2].map((i) => { const f = new THREE.Mesh(new THREE.ConeGeometry(0.28 - i * 0.05, 1.1 + i * 0.2, 7, 1, true), flameMat); f.position.set(Math.cos(i * 2.1) * 0.12, 0.7, Math.sin(i * 2.1) * 0.12); fire.add(f); return f; });
  const fireLight = new THREE.PointLight('#ff9a4a', 3, 30, 1.6);
  fireLight.position.y = 1.1;
  fire.add(fireLight);
  const sparkG = new THREE.BufferGeometry();
  const sparkP = new Float32Array(48 * 3);
  sparkG.setAttribute('position', new THREE.BufferAttribute(sparkP, 3));
  const sparks = new THREE.Points(sparkG, new THREE.PointsMaterial({ color: '#ffb060', size: 3, sizeAttenuation: false, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  sparks.frustumCulled = false;
  fire.add(sparks);
  scene.add(fire);
  colliders.push({ x: P.fire.x, z: P.fire.z, r: 1.0 });

  // The missing pour-over
  const cupY = H(P.cup.x, P.cup.z);
  const cupG = new THREE.Group();
  cupG.position.set(P.cup.x, cupY + 0.35, P.cup.z);
  {
    const pts = [[0, 0], [0.2, 0], [0.24, 0.04], [0.32, 0.34], [0.35, 0.44], [0.31, 0.44], [0.27, 0.12], [0, 0.1]].map((v) => new THREE.Vector2(v[0], v[1]));
    const cm = new THREE.MeshStandardMaterial({ color: '#efe7d6', roughness: 0.3, side: THREE.DoubleSide, emissive: '#ffd98a', emissiveIntensity: 0.25 });
    const cup = new THREE.Mesh(new THREE.LatheGeometry(pts, 24), cm);
    const handle = new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.03, 8, 16, Math.PI), cm);
    handle.position.set(0.34, 0.26, 0); handle.rotation.z = -Math.PI / 2;
    cupG.add(cup, handle);
    cupG.scale.setScalar(1.5);
  }
  scene.add(cupG);
  const cupRock = new THREE.Mesh(rockG, rockMat);
  cupRock.position.set(P.cup.x, cupY - 0.1, P.cup.z); cupRock.scale.set(1.1, 0.55, 1.1);
  scene.add(cupRock);
  colliders.push({ x: P.cup.x, z: P.cup.z, r: 0.7 });
  const cupLight = new THREE.PointLight('#ffd98a', 4, 16, 1.5);
  cupLight.position.set(P.cup.x, cupY + 1.4, P.cup.z);
  scene.add(cupLight);
  const glowMat = new THREE.SpriteMaterial({ map: moonMat.map, color: '#ffd98a', transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending, depthWrite: false });
  const glow = new THREE.Sprite(glowMat);
  glow.scale.set(5, 5, 1);
  glow.position.copy(cupG.position); glow.position.y += 0.4;
  scene.add(glow);
  let cupTaken = false;

  // Fireflies
  const ffN = 150;
  const ffPos = new Float32Array(ffN * 3), ffPh = new Float32Array(ffN);
  for (let i = 0; i < ffN; i++) {
    const g = grassPts[Math.floor(rand() * grassPts.length)] || { x: P.spawn.x, y: 2, z: P.spawn.z };
    ffPos[i * 3] = g.x; ffPos[i * 3 + 1] = g.y + rr(0.6, 2.8); ffPos[i * 3 + 2] = g.z; ffPh[i] = rand() * 6.28;
  }
  const ffGeo = new THREE.BufferGeometry();
  ffGeo.setAttribute('position', new THREE.BufferAttribute(ffPos, 3));
  ffGeo.setAttribute('aPh', new THREE.BufferAttribute(ffPh, 1));
  const ffU = { uTime: { value: 0 }, uOp: { value: 0 }, uPR: { value: renderer.getPixelRatio() } };
  const fireflies = new THREE.Points(ffGeo, new THREE.ShaderMaterial({
    uniforms: ffU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `uniform float uTime,uPR; attribute float aPh; varying float vA;
      void main(){ vec3 p = position + vec3(sin(uTime*.6+aPh)*.9, sin(uTime*.9+aPh*2.)*.5, cos(uTime*.7+aPh)*.9);
        vec4 mv = modelViewMatrix*vec4(p,1.); vA = .5+.5*sin(uTime*2.+aPh*5.); gl_PointSize = 150.*uPR/max(1.,-mv.z); gl_Position = projectionMatrix*mv; }`,
    fragmentShader: `uniform float uOp; varying float vA;
      void main(){ float d = length(gl_PointCoord-.5); float a = smoothstep(.5,.0,d); gl_FragColor = vec4(.85,1.,.48,a*a*vA*uOp); }`,
  }));
  fireflies.frustumCulled = false;
  scene.add(fireflies);

  /* ---------- Wildlife ---------- */
  await step(0.88, 'Waking the wildlife');
  const white = new THREE.MeshStandardMaterial({ color: '#f4f4f0', roughness: 0.8, side: THREE.DoubleSide });
  const wingGeo = (() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0.18, 0, 0, -0.22, 1.15, 0, -0.1, 0, 0, 0.18, 1.15, 0, -0.1, 0.9, 0, 0.06], 3));
    const c = [1, 1, 1, 1, 1, 1, 0.25, 0.25, 0.28, 1, 1, 1, 0.25, 0.25, 0.28, 0.8, 0.8, 0.8];
    g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3));
    g.computeVertexNormals();
    return g;
  })();
  const wingMat = new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.9 });
  const gulls = [];
  const makeGull = (cx, cz, r, h, sp, ph) => {
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.SphereGeometry(1, 8, 6), white);
    body.scale.set(0.16, 0.13, 0.42);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.1, 8, 6), white);
    head.position.set(0, 0.04, 0.42);
    const beak = new THREE.Mesh(new THREE.ConeGeometry(0.03, 0.14, 5), new THREE.MeshStandardMaterial({ color: '#f2a33a' }));
    beak.rotation.x = Math.PI / 2; beak.position.set(0, 0.02, 0.54);
    const wl = new THREE.Group(), wr = new THREE.Group();
    wl.add(new THREE.Mesh(wingGeo, wingMat)); wr.add(new THREE.Mesh(wingGeo, wingMat));
    wl.position.x = 0.08; wr.position.x = -0.08; wr.scale.x = -1;
    g.add(body, head, beak, wl, wr);
    g.scale.setScalar(1.6);
    scene.add(g);
    gulls.push({ g, wl, wr, cx, cz, r, h, sp, ph });
  };
  for (let i = 0; i < 7; i++) makeGull(ISLET.x, ISLET.z, rr(9, 20), rr(18, 30), (rand() < 0.5 ? -1 : 1) * rr(0.25, 0.45), rand() * 6.28);
  for (let i = 0; i < 5; i++) makeGull(P.light.x, P.light.z, rr(25, 45), rr(26, 42), rr(0.15, 0.3), rand() * 6.28);
  for (let i = 0; i < 4; i++) makeGull(0, 0, rr(150, 230), rr(40, 70), rr(0.08, 0.14), rand() * 6.28);

  const bfMats = ['#ffd23f', '#ff8a5b', '#8ec5ff', '#ffffff'].map((c) => new THREE.MeshBasicMaterial({ color: c, side: THREE.DoubleSide }));
  const bfGeo = (() => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0.06, 0, 0, -0.06, 0.2, 0, -0.05, 0, 0, 0.06, 0.2, 0, -0.05, 0.16, 0, 0.1], 3)); return g; })();
  const butterflies = [];
  const homes = flowerPts.length ? flowerPts : grassPts;
  for (let i = 0; i < 34 && homes.length; i++) {
    const h = homes[Math.floor(rand() * homes.length)];
    const g = new THREE.Group(), wl = new THREE.Group(), wr = new THREE.Group();
    const m = bfMats[i % bfMats.length];
    wl.add(new THREE.Mesh(bfGeo, m)); wr.add(new THREE.Mesh(bfGeo, m)); wr.scale.x = -1;
    g.add(wl, wr); scene.add(g);
    butterflies.push({ g, wl, wr, hx: h.x, hy: h.y, hz: h.z, ph: rand() * 6.28 });
  }

  const crabs = [];
  const crabMat = new THREE.MeshStandardMaterial({ color: '#d4553a', roughness: 0.7 });
  for (let i = 0; i < 9; i++) {
    let x, z, tries = 0;
    do { const a = rand() * 6.283, r = rr(4, 26); x = P.spawn.x + Math.cos(a) * r; z = P.spawn.z + Math.sin(a) * r; tries++; } while ((H(x, z) < 0.7 || H(x, z) > 1.6) && tries < 60);
    if (tries >= 60) continue;
    const g = new THREE.Group();
    const b = new THREE.Mesh(new THREE.SphereGeometry(1, 8, 6), crabMat);
    b.scale.set(0.24, 0.1, 0.17);
    [-1, 1].forEach((s) => { const cl = new THREE.Mesh(new THREE.SphereGeometry(0.08, 6, 5), crabMat); cl.position.set(s * 0.22, 0.04, 0.16); const ey = new THREE.Mesh(new THREE.SphereGeometry(0.03, 5, 4), new THREE.MeshBasicMaterial({ color: '#111' })); ey.position.set(s * 0.07, 0.11, 0.1); g.add(cl, ey); });
    g.add(b); scene.add(g);
    crabs.push({ g, x, z, vx: 0, vz: 0, ph: rand() * 6.28, home: { x, z } });
  }

  const fishes = [];
  const fishMat = new THREE.MeshStandardMaterial({ color: '#cfe3ea', metalness: 0.6, roughness: 0.3 });
  const ringGeo = new THREE.RingGeometry(0.3, 0.55, 24).rotateX(-Math.PI / 2);
  for (let i = 0; i < 5; i++) {
    const f = new THREE.Mesh(new THREE.SphereGeometry(1, 8, 6), fishMat);
    f.scale.set(0.09, 0.11, 0.34); f.visible = false;
    const ring = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0, depthWrite: false }));
    scene.add(f, ring);
    fishes.push({ f, ring, t: rr(0, 6), state: 0, x: 0, z: 0, dx: 0, dz: 0, rt: 0 });
  }

  const player = { x: 0, z: 0 };
  function updateWildlife(t, dt) {
    gulls.forEach((o) => {
      const a = o.ph + t * o.sp, sgn = Math.sign(o.sp);
      const x = o.cx + Math.cos(a) * o.r, z = o.cz + Math.sin(a) * o.r;
      o.g.position.set(x, o.h + Math.sin(t * 0.7 + o.ph) * 2, z);
      o.g.rotation.set(0, Math.atan2(-Math.sin(a) * sgn, Math.cos(a) * sgn), -sgn * 0.35, 'YXZ');
      const fl = Math.sin(t * (5 + (o.ph % 2)) + o.ph) * 0.45;
      o.wl.rotation.z = fl; o.wr.rotation.z = fl;
    });
    butterflies.forEach((b) => {
      const p = b.ph, x = b.hx + Math.sin(t * 0.4 + p) * 3, z = b.hz + Math.cos(t * 0.33 + p) * 3;
      b.g.position.set(x, Math.max(H(x, z), b.hy) + 1 + Math.sin(t * 1.1 + p) * 0.5, z);
      b.g.rotation.y = Math.atan2(Math.cos(t * 0.4 + p) * 0.4, -Math.sin(t * 0.33 + p) * 0.33);
      const fl = Math.sin(t * 16 + p) * 0.9;
      b.wl.rotation.z = fl; b.wr.rotation.z = fl;
    });
    crabs.forEach((c) => {
      const dx = c.x - player.x, dz = c.z - player.z, d = Math.hypot(dx, dz);
      if (d < 6) { c.vx = (dx / d) * 2.6; c.vz = (dz / d) * 2.6; }
      else { c.vx *= 0.9; c.vz *= 0.9; if (Math.sin(t * 0.7 + c.ph) > 0.85) { c.vx = Math.cos(c.ph + t) * 0.5; c.vz = Math.sin(c.ph + t) * 0.5; } }
      const nx = c.x + c.vx * dt, nz = c.z + c.vz * dt, nh = H(nx, nz);
      if (nh > 0.5 && nh < 2.2) { c.x = nx; c.z = nz; } else { c.vx = -c.vx; c.vz = -c.vz; }
      c.g.position.set(c.x, H(c.x, c.z) + 0.08, c.z);
      if (Math.hypot(c.vx, c.vz) > 0.05) c.g.rotation.y = Math.atan2(c.vz, c.vx) + Math.PI / 2 - Math.PI / 2 + Math.PI / 2;
    });
    fishes.forEach((o) => {
      if (o.state === 0) {
        o.t -= dt;
        if (o.t <= 0) {
          for (let k = 0; k < 20; k++) { const a = rand() * 6.283, r = rr(14, 48), x = camera.position.x + Math.cos(a) * r, z = camera.position.z + Math.sin(a) * r; if (H(x, z) < -2) { o.x = x; o.z = z; o.dx = Math.cos(a + 1.2) * 3; o.dz = Math.sin(a + 1.2) * 3; o.state = 1; o.rt = 0; break; } }
          if (o.state === 0) o.t = 1;
        }
      } else if (o.state === 1) {
        o.rt += dt / 1.1;
        const u = o.rt, y = 1.9 * 4 * u * (1 - u), x = o.x + o.dx * u, z = o.z + o.dz * u;
        o.f.visible = true;
        o.f.position.set(x, waveJS(x, z, t, cur.wave) + y, z);
        o.f.rotation.set(-(1 - 2 * u) * 0.9, Math.atan2(o.dx, o.dz), 0, 'YXZ');
        if (u >= 1) { o.f.visible = false; o.state = 2; o.rt = 0; o.ring.position.set(x, waveJS(x, z, t, cur.wave) + 0.05, z); }
      } else {
        o.rt += dt / 0.9;
        o.ring.scale.setScalar(1 + o.rt * 4);
        o.ring.material.opacity = (1 - o.rt) * 0.6;
        if (o.rt >= 1) { o.ring.material.opacity = 0; o.state = 0; o.t = rr(3, 9); }
      }
    });
  }

  /* ---------- The survivors' camp: a cloth staked beside the path, close to where you land ---------- */
  await step(0.9, 'Leaving a message');
  const CLOTH_LINES = [
    ['THE MISSING ONE', 'title'],
    ["1.  The keeper's shed, inland. Read the door.", ''],
    ['2.  Follow the gulls east, over the sandbar.', ''],
    ['3.  The rock holds what the record lost.', ''],
    ['those who came before', 'sig'],
  ];
  const clothTexture = () => {
    const W = 1024, Hh = 720, c = document.createElement('canvas'); c.width = W; c.height = Hh;
    const x = c.getContext('2d');
    const img = x.createImageData(W, Hh);
    for (let j = 0; j < Hh; j++) for (let i = 0; i < W; i++) {
      const k = (j * W + i) * 4, u = i / W, v = j / Hh;
      const weave = 0.93 + 0.07 * Math.sin(i * 1.9) * Math.sin(j * 1.9) + (hash(i, j) - 0.5) * 0.06;
      const stain = tfbm(u, v, 6, 5, 4), dirt = smooth(0.5, 1, v) * 0.35 + smooth(0.55, 0.8, stain) * 0.3;
      const edge = Math.min(u, 1 - u, v * 0.7);
      const tone = weave * (1 - dirt) * (0.9 + 0.1 * smooth(0, 0.08, edge));
      const torn = v > 0.9 + (tnoise(u * 18, 1.3, 18) - 0.5) * 0.12 - (Math.sin(u * 40) > 0.4 ? 0.02 : 0) || u < 0.012 + tnoise(v * 12, 5, 12) * 0.02 || u > 0.988 - tnoise(v * 12, 9, 12) * 0.02;
      img.data[k] = 224 * tone; img.data[k + 1] = 214 * tone; img.data[k + 2] = 188 * tone; img.data[k + 3] = torn ? 0 : 255;
    }
    x.putImageData(img, 0, 0);
    x.textAlign = 'center'; x.textBaseline = 'middle';
    const fam = '"Segoe Print","Bradley Hand","Chalkboard SE","Marker Felt","Comic Sans MS",cursive';
    let y = 120;
    CLOTH_LINES.forEach(([t, kind], i) => {
      const size = kind === 'title' ? 88 : kind === 'sig' ? 40 : 45;
      x.font = `${kind === 'title' ? '800' : '600'} ${size}px ${fam}`;
      x.save(); x.translate(W / 2 + (i % 2 ? 6 : -6), y); x.rotate((i % 2 ? 0.006 : -0.008));
      x.shadowColor = kind === 'title' ? 'rgba(120,20,14,.55)' : 'rgba(30,20,10,.5)'; x.shadowBlur = 5;
      x.fillStyle = kind === 'title' ? '#8c241a' : '#2a2118';
      if (kind !== 'title' && t.length > 36) x.scale(0.93, 1);
      x.fillText(t, 0, 0, W - 110);
      x.restore();
      y += kind === 'title' ? 135 : kind === 'sig' ? 70 : 105;
    });
    // soot thumbprint and a ring stain, because someone put a cup down on it
    x.globalAlpha = 0.18; x.strokeStyle = '#4b3420'; x.lineWidth = 7; x.beginPath(); x.arc(W * 0.83, Hh * 0.72, 46, 0, 6.283); x.stroke();
    x.globalAlpha = 1;
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    return t;
  };
  const camp = { x: 0, z: 0 };
  let clothMesh = null, clothBase = null;
  {
    const syaw = Math.atan2(P.spawn.x, P.spawn.z) + 0.7;
    const fwd = { x: -Math.sin(syaw), z: -Math.cos(syaw) }, rgt = { x: Math.cos(syaw), z: -Math.sin(syaw) };
    let best = null;
    for (const [f, s] of [[6.2, 2.6], [6.8, 3.4], [5.8, -2.8], [7.4, 2.0], [6.4, 4.2], [8, -1.5], [5.4, 3.6], [7.2, -3.6]]) {
      const x = P.spawn.x + fwd.x * f + rgt.x * s, z = P.spawn.z + fwd.z * f + rgt.z * s, h = H(x, z);
      if (h < 1.4 || h > 9) continue;
      if (colliders.some((c) => Math.hypot(c.x - x, c.z - z) < c.r + 2.6)) continue;
      if (Math.abs(H(x + 1.4, z) - h) > 0.5 || Math.abs(H(x - 1.4, z) - h) > 0.5 || Math.abs(H(x, z + 1.4) - h) > 0.5 || Math.abs(H(x, z - 1.4) - h) > 0.5) continue;
      best = { x, z }; break;
    }
    if (!best) best = { x: P.spawn.x + fwd.x * 6.5 + rgt.x * 2.6, z: P.spawn.z + fwd.z * 6.5 + rgt.z * 2.6 };
    camp.x = best.x; camp.z = best.z;
    const G = new THREE.Group();
    const gy = H(camp.x, camp.z);
    G.position.set(camp.x, gy, camp.z);
    const face = Math.atan2(P.spawn.x - camp.x, P.spawn.z - camp.z);
    G.rotation.y = face;
    // two driftwood poles with a rope between them
    [-1.3, 1.3].forEach((px, i) => {
      const q = new THREE.Vector3(px, 0, 0).applyAxisAngle(new THREE.Vector3(0, 1, 0), face);
      const y0 = H(camp.x + q.x, camp.z + q.z) - gy;
      mesh(put(cylT(0.06, 0.1, 2.8, 8, 1), px, 1.25 + y0, 0, 0.05, 0, -px * 0.03), M.dark, G);
      colliders.push({ x: camp.x + q.x, z: camp.z + q.z, r: 0.2 });
    });
    mesh(put(new THREE.CylinderGeometry(0.018, 0.018, 2.7, 5), 0, 2.5, 0.02, 0, 0, Math.PI / 2), M.dark, G);
    // the cloth
    const cg = new THREE.PlaneGeometry(2.45, 1.72, 26, 18);
    clothBase = Float32Array.from(cg.attributes.position.array);
    clothMesh = new THREE.Mesh(cg, new THREE.MeshStandardMaterial({ map: clothTexture(), alphaTest: 0.5, side: THREE.DoubleSide, roughness: 1 }));
    clothMesh.position.set(0, 2.3 - 0.86, 0.03); clothMesh.castShadow = clothMesh.receiveShadow = true;
    G.add(clothMesh);
    [-1, -0.35, 0.35, 1].forEach((tx) => mesh(put(new THREE.CylinderGeometry(0.012, 0.012, 0.12, 4), tx, 2.43, 0.03), M.dark, G));
    // a cairn, a rolled blanket, a tin cup, a dead lantern
    const cx = 1.9, cz = 0.5;
    [[0.42, 0.18, 0], [0.34, 0.5, 0.05], [0.26, 0.76, -0.02], [0.18, 0.96, 0.02]].forEach(([r, y, o], i) => {
      mesh(put(rockUV(new THREE.IcosahedronGeometry(r, 2), i * 5), cx + o, y - 0.02, cz, 0, i, 0, 1, 0.62, 1), rockMat, G);
    });
    colliders.push({ x: camp.x + Math.sin(face) * cz + Math.cos(face) * cx, z: camp.z + Math.cos(face) * cz - Math.sin(face) * cx, r: 0.45 });
    mesh(put(new THREE.CylinderGeometry(0.19, 0.19, 1.1, 12), -1.9, 0.19, 0.55, 0.05, 0.6, Math.PI / 2), new THREE.MeshStandardMaterial({ color: '#6b5a40', roughness: 1 }), G);
    mesh(put(new THREE.TorusGeometry(0.19, 0.018, 5, 14), -1.9 + 0.3, 0.19, 0.55 + 0.16, 0, 0.6 + Math.PI / 2, 0), M.dark, G);
    mesh(put(new THREE.CylinderGeometry(0.09, 0.07, 0.12, 10, 1, true), -1.2, 0.07, 0.7), new THREE.MeshStandardMaterial({ color: '#9aa0a3', metalness: 0.7, roughness: 0.4, side: THREE.DoubleSide }), G);
    mesh(put(new THREE.CylinderGeometry(0.07, 0.08, 0.24, 8), 1.1, 0.12, 0.8, 0.1, 0, 0.2), lanternMat, G);
    scene.add(G);
    P.camp = camp;
  }
  const updateCloth = (t) => {
    if (!clothMesh) return;
    const p = clothMesh.geometry.attributes.position, wind = windU.uWind.value;
    for (let i = 0; i < p.count; i++) {
      const x = clothBase[i * 3], y = clothBase[i * 3 + 1];
      const hang = (0.86 - y) / 1.72;
      p.setZ(i, Math.sin(x * 2.4 + t * 1.7 + y * 1.3) * 0.045 * hang * wind + Math.sin(x * 5.1 - t * 2.6) * 0.012 * hang * wind + Math.sin(t * 0.9) * 0.02 * hang);
    }
    p.needsUpdate = true;
    clothMesh.geometry.computeVertexNormals();
  };

  /* ---------- Weather, mood transitions, sound, small UI helpers ---------- */
  await step(0.94, 'Calling the weather');
  const RN = 2500;
  const rp = new Float32Array(RN * 2 * 3), re = new Float32Array(RN * 2);
  for (let i = 0; i < RN; i++) {
    const x = rr(-30, 30), y = rr(-20, 20), z = rr(-30, 30);
    rp.set([x, y, z, x, y, z], i * 6); re[i * 2] = 0; re[i * 2 + 1] = 1;
  }
  const rg = new THREE.BufferGeometry();
  rg.setAttribute('position', new THREE.BufferAttribute(rp, 3));
  rg.setAttribute('aEnd', new THREE.BufferAttribute(re, 1));
  const rainU = { uCam: { value: new THREE.Vector3() }, uTime: { value: 0 }, uOp: { value: 0 } };
  const rain = new THREE.LineSegments(rg, new THREE.ShaderMaterial({
    uniforms: rainU, transparent: true, depthWrite: false,
    vertexShader: `uniform vec3 uCam; uniform float uTime; attribute float aEnd; varying float vA;
      void main(){ vec3 p = position;
        p.xz = mod(p.xz - uCam.xz + 30., 60.) - 30. + uCam.xz;
        p.y = mod(p.y - uTime*30. - uCam.y + 20., 40.) - 20. + uCam.y;
        p += vec3(aEnd*.14, aEnd*.95, aEnd*.05); vA = mix(.4,1.,aEnd);
        gl_Position = projectionMatrix*viewMatrix*vec4(p,1.); }`,
    fragmentShader: `uniform float uOp; varying float vA; void main(){ gl_FragColor = vec4(.78,.84,.9,uOp*.38*vA); }`,
  }));
  rain.frustumCulled = false;
  scene.add(rain);

  let flash = 0, flashTimer = 4, flashQueue = 0;
  const flashEl = $('.is-flash');

  const refreshMoodUI = () => $$('.is-chip,.is-moods button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mood === moodKey)));
  function setMood(key) {
    if (!MOODS[key]) return;
    moodKey = key;
    const n = moodState(key);
    for (const k in n) { if (COLOR_KEYS.includes(k)) target[k].copy(n[k]); else target[k] = n[k]; }
    refreshMoodUI();
  }
  MOOD_KEYS.forEach((k, i) => {
    [[$('.is-chips'), 'is-chip'], [$('.is-moods'), '']].forEach(([host, cls]) => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = cls; b.dataset.mood = k; b.textContent = MOODS[k].label;
      b.setAttribute('aria-pressed', String(k === moodKey));
      b.addEventListener('click', () => setMood(k));
      host.appendChild(b);
    });
  });

  const nightOf = () => clamp(cur.stars + cur.storm * 0.7 + smooth(0.006, 0.011, cur.fogD) * 0.4);
  const lightPos = new THREE.Vector3();
  function applyMood(dt, t) {
    lerpMood(cur, target, 1 - Math.exp(-dt * 1.6));
    const u = sky.material.uniforms;
    u.turbidity.value = cur.turb; u.rayleigh.value = cur.ray; u.mieCoefficient.value = cur.mie; u.mieDirectionalG.value = cur.mieG;
    skyDir.setFromSphericalCoords(1, (90 - cur.sunEl) * DEG, cur.sunAz * DEG);
    u.sunPosition.value.copy(skyDir);
    sunDir.setFromSphericalCoords(1, (90 - cur.lightEl) * DEG, cur.sunAz * DEG);
    // lightning
    if (cur.storm > 0.5) {
      flashTimer -= dt;
      if (flashTimer <= 0) { flash = 1; flashTimer = rand() < 0.5 ? 0.16 : rr(4, 11); }
    }
    flash *= Math.exp(-dt * 9);
    sun.color.copy(cur.sunColor);
    sun.intensity = cur.sunInt + flash * 3;
    sun.target.position.set(Math.round(camera.position.x / 2) * 2, 0, Math.round(camera.position.z / 2) * 2);
    sun.position.copy(sun.target.position).addScaledVector(sunDir, 200);
    hemi.color.copy(cur.hemiSky); hemi.groundColor.copy(cur.hemiGround); hemi.intensity = cur.hemiInt + flash * 1.6;
    renderer.toneMappingExposure = cur.exposure + flash * 0.5;
    scene.fog.color.copy(cur.fog); scene.fog.density = cur.fogD;
    scene.background = null;
    const w = waterU;
    w.uSunColor.value.copy(cur.sunColor); w.uSunInt.value = cur.sunInt * 0.5;
    w.uDeep.value.copy(cur.deep); w.uShallow.value.copy(cur.shallow);
    w.uSkyTop.value.copy(cur.skyTop); w.uSkyHor.value.copy(cur.skyHor);
    w.uFogColor.value.copy(cur.fog); w.uFogD.value = cur.fogD; w.uAmp.value = cur.wave; w.uStorm.value = cur.storm; w.uTime.value = t;
    cloudMat.color.copy(cur.cloudColor); cloudMat.opacity = cur.cloudOp;
    starMat.opacity = cur.stars;
    moonMat.opacity = cur.moon; moon.position.copy(camera.position).addScaledVector(sunDir, 3800);
    windU.uWind.value = cur.wind; windU.uTime.value = t;
    ffU.uTime.value = t; ffU.uOp.value = cur.ff;
    rainU.uTime.value = t; rainU.uOp.value = cur.rain; rainU.uCam.value.copy(camera.position);
    const night = nightOf();
    lampMat.emissiveIntensity = 0.2 + night * 2.6;
    winMat.emissiveIntensity = 0.12 + night * 2.2; lanternMat.emissiveIntensity = 0.25 + night * 2.4; shedLight.intensity = night * 22;
    beamSpot.intensity = night * 900;
    cone.material.opacity = night * 0.14 + smooth(0.006, 0.011, cur.fogD) * 0.06;
    dockLight.intensity = night * 40; lampBulb.material.color.set(night > 0.2 ? '#ffd98a' : '#8a7a58');
    cupLight.intensity = 14 + night * 20;
    if (flash > 0.4) flashEl.style.opacity = String(flash * 0.25); else flashEl.style.opacity = '0';
    sky.position.copy(camera.position); stars.position.copy(camera.position);
    const nearW = cur.rain > 0.5;
    if (nearW !== applyMood.rainOn) applyMood.rainOn = nearW;
  }

  function initAudio() {
    if (audio) { if (audio.ctx.state === 'suspended') audio.ctx.resume(); return; }
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const len = ctx.sampleRate * 3, buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
    let last = 0;
    for (let i = 0; i < len; i++) { last = (last + 0.02 * (Math.random() * 2 - 1)) / 1.02; d[i] = last * 3.5; }
    const master = ctx.createGain();
    master.gain.value = soundOn ? 0.7 : 0; master.connect(ctx.destination);
    const mk = (type, freq, q) => {
      const s = ctx.createBufferSource(); s.buffer = buf; s.loop = true;
      const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q;
      const g = ctx.createGain(); g.gain.value = 0;
      s.connect(f); f.connect(g); g.connect(master); s.start();
      return { g, f };
    };
    // the score: a slow, low organ drone, a title hit, and a ticking watch near the goal
    const padG = ctx.createGain(); padG.gain.value = 0;
    const padF = ctx.createBiquadFilter(); padF.type = 'lowpass'; padF.frequency.value = 300; padF.Q.value = 0.9;
    [[36.7, 0, 0.55], [55, -6, 0.5], [73.4, 5, 0.38], [110, -5, 0.22], [146.8, 7, 0.14], [174.6, -3, 0.1], [220, 4, 0.07]].forEach(([f, det, gv]) => {
      const o = ctx.createOscillator(); o.type = 'sawtooth'; o.frequency.value = f; o.detune.value = det;
      const og = ctx.createGain(); og.gain.value = gv; o.connect(og); og.connect(padF); o.start();
    });
    padF.connect(padG); padG.connect(master);
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.055;
    const lfoG = ctx.createGain(); lfoG.gain.value = 170; lfo.connect(lfoG); lfoG.connect(padF.frequency); lfo.start();
    const braam = () => {
      const t0 = ctx.currentTime, g = ctx.createGain(), f = ctx.createBiquadFilter();
      f.type = 'lowpass'; f.Q.value = 3; f.frequency.setValueAtTime(2400, t0); f.frequency.exponentialRampToValueAtTime(90, t0 + 5);
      g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(0.55, t0 + 0.08); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 6.5);
      [[55, -9], [55, 9], [82.4, 0], [110, -14], [27.5, 0]].forEach(([fr, det]) => {
        const o = ctx.createOscillator(); o.type = 'sawtooth'; o.frequency.value = fr; o.detune.value = det; o.connect(f); o.start(t0); o.stop(t0 + 7);
      });
      f.connect(g); g.connect(master);
    };
    const tick = (vol) => {
      const s = ctx.createBufferSource(); s.buffer = buf; s.playbackRate.value = 3;
      const f = ctx.createBiquadFilter(); f.type = 'bandpass'; f.frequency.value = 3100; f.Q.value = 6;
      const g = ctx.createGain(); const t0 = ctx.currentTime;
      g.gain.setValueAtTime(vol, t0); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.045);
      s.connect(f); f.connect(g); g.connect(master); s.start(t0, Math.random() * 2, 0.06);
    };
    audio = { ctx, master, padG, braam, tick, nextTick: 0, waves: mk('lowpass', 500, 0.7), wind: mk('bandpass', 420, 0.6), rain: mk('highpass', 1800, 0.5), fire: mk('bandpass', 2600, 1.2) };
  }
  let soundOn = true;
  function updateAudio(t) {
    if (!audio) return;
    const c = audio.ctx.currentTime, set = (n, v) => n.g.gain.setTargetAtTime(v, c, 0.2);
    audio.padG.gain.setTargetAtTime((state === 'fly' ? 0.2 : 0.09) + 0.03 * Math.sin(t * 0.13) + cur.storm * 0.06 + nightOf() * 0.03, c, 1.2);
    if (state === 'play' && quest.note && !cupTaken) {
      const dist = Math.hypot(camera.position.x - P.cup.x, camera.position.z - P.cup.z);
      const gap = clamp(dist / 140, 0.28, 1.1);
      if (c >= audio.nextTick) { audio.tick(0.05 + (1 - clamp(dist / 160)) * 0.08); audio.nextTick = c + gap; }
    }
    set(audio.waves, 0.1 + 0.05 * Math.sin(t * 0.5) + cur.wave * 0.04);
    set(audio.wind, 0.03 * cur.wind * (1 + 0.5 * Math.sin(t * 0.31)));
    audio.wind.f.frequency.setTargetAtTime(300 + 150 * cur.wind, c, 0.3);
    set(audio.rain, cur.rain * 0.12);
    const fd = Math.hypot(camera.position.x - P.fire.x, camera.position.z - P.fire.z);
    set(audio.fire, fd < 14 ? (1 - fd / 14) * 0.05 * (0.5 + Math.random()) : 0);
  }

  const toastEl = document.createElement('p');
  toastEl.className = 'is-prompt';
  toastEl.hidden = true;
  toastEl.style.bottom = 'clamp(140px,22vh,190px)';
  toastEl.style.background = '#0b1210e6'; toastEl.style.color = '#e3ece7'; toastEl.style.fontWeight = '500';
  $('.is-hud').appendChild(toastEl);
  let toastTimer = 0;
  const toast = (msg, ms = 3200) => { toastEl.textContent = msg; toastEl.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { toastEl.hidden = true; }, ms); };

  /* ---------- The film look: bloom, grade, rays, streaks, grain, letterbox ---------- */
  await step(0.97, 'Loading the film stock');
  const barT = $('.is-bar.t'), barB = $('.is-bar.b'), titleEl = $('.is-title');
  let cinema = !coarse;
  const sunScr = new THREE.Vector3();
  const rtype = THREE.HalfFloatType;
  const composerRT = new THREE.WebGLRenderTarget(4, 4, { type: rtype, samples: coarse ? 0 : 4 });
  const composer = new EffectComposer(renderer, composerRT);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), 0.5, 0.65, 1.0);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
  const gradeU = {
    tDiffuse: { value: null }, uTime: { value: 0 }, uRes: { value: new THREE.Vector2(1, 1) }, uSun: { value: new THREE.Vector2(0.5, 0.8) },
    uRay: { value: 0 }, uStreak: { value: 1 }, uCool: { value: 0 }, uGrain: { value: 0.055 }, uAb: { value: 0.0014 }, uSat: { value: 0.86 }, uBars: { value: 0 },
  };
  const gradePass = new ShaderPass(new THREE.ShaderMaterial({
    uniforms: gradeU,
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform sampler2D tDiffuse; uniform float uTime,uRay,uStreak,uCool,uGrain,uAb,uSat; uniform vec2 uRes,uSun; varying vec2 vUv;
      float hs(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453); }
      vec3 S(vec2 u){ return texture2D(tDiffuse,u).rgb; }
      float L(vec3 c){ return dot(c,vec3(.2126,.7152,.0722)); }
      void main(){
        vec2 uv = vUv, c = uv-.5; float asp = uRes.x/uRes.y;
        vec2 ca = vec2(c.x*asp, c.y); float r2 = dot(ca,ca);
        vec2 ab = c*(uAb*(.35+r2*3.));
        vec3 col = vec3(S(uv+ab).r, S(uv).g, S(uv-ab).b);
        if(uRay>.002){
          vec2 d = (uSun-uv)/26.; vec2 p = uv; float w = 1.; vec3 acc = vec3(0.);
          for(int i=0;i<26;i++){ p += d; vec3 s = S(p); acc += smoothstep(.7,1.,L(s))*s*w; w *= .95; }
          float near = 1.-smoothstep(0.,1.2,length((uSun-uv)*vec2(asp,1.)));
          col += acc/26.*uRay*vec3(1.,.8,.55)*(.35+near);
        }
        if(uStreak>.002){
          vec3 acc = vec3(0.);
          for(int i=-14;i<=14;i++){ float f = float(i); vec3 s = S(uv+vec2(f*.012/asp*1.6,0.)); acc += s*smoothstep(.9,1.,L(s))*exp(-abs(f)*.2); }
          col += acc*uStreak*vec3(.42,.62,1.)*.05;
        }
        float l = L(col);
        col = mix(vec3(l), col, uSat);
        col = mix(col, col*col*(3.-2.*col), .38);
        vec3 shT = mix(vec3(.006,.026,.035), vec3(.004,.016,.05), uCool);
        vec3 hiT = mix(vec3(1.06,.97,.84), vec3(.9,.97,1.07), uCool);
        col = col*mix(vec3(1.), hiT, smoothstep(.3,.95,l)) + shT*(1.-smoothstep(0.,.4,l));
        col *= mix(.5,1.,smoothstep(1.05,.18,sqrt(r2)*1.12));
        float g = hs(uv*uRes+fract(uTime*1.3)*91.7)-.5, g2 = hs(uv*uRes*.5+fract(uTime*.9)*37.1)-.5;
        col += (g+g2)*uGrain*(1.-.55*smoothstep(0.,.9,l));
        gl_FragColor = vec4(col,1.);
      }`,
  }));
  composer.addPass(gradePass);
  const fitFilm = (noBars) => {
    const w = root.clientWidth, h = Math.max(1, root.clientHeight), pr = renderer.getPixelRatio();
    composer.setPixelRatio(pr); composer.setSize(w, h);
    bloom.setSize(w * pr * (coarse ? 0.4 : 0.6), h * pr * (coarse ? 0.4 : 0.6));
    gradeU.uRes.value.set(w * pr, h * pr);
    if (!noBars) setBars();
  };
  function setBars() {
    const w = root.clientWidth, h = Math.max(1, root.clientHeight);
    const want = cinema && state !== 'lock' && state !== 'loading' && w / h > 1.7;
    const px = want ? Math.max(0, (h - w / 2.39) / 2) : 0;
    root.style.setProperty('--bar', `${px.toFixed(1)}px`);
  }
  on(window, 'resize', fitFilm);
  const dirNow = new THREE.Vector3();
  function updateFilm(t) {
    const night = nightOf();
    const moonLit = cur.moon > 0.4;
    dirNow.copy(moonLit ? sunDir : skyDir);
    sunScr.copy(camera.position).addScaledVector(dirNow, 1000).project(camera);
    const inFront = sunScr.z < 1 && dirNow.dot(camera.getWorldDirection(_fwd)) > 0.02;
    const up = smooth(-0.04, 0.12, dirNow.y);
    gradeU.uSun.value.set(sunScr.x * 0.5 + 0.5, sunScr.y * 0.5 + 0.5);
    const rayBase = moonLit ? 0.22 : (cur.storm > 0.5 ? 0.05 : 0.55 + (cur.fogD > 0.006 ? 0.25 : 0));
    gradeU.uRay.value = inFront ? rayBase * up : 0;
    gradeU.uCool.value = clamp(night * 0.9 + cur.storm * 0.4);
    gradeU.uTime.value = t;
    gradeU.uSat.value = 0.86 - cur.storm * 0.12 + (cur.fogD > 0.006 ? -0.06 : 0);
    gradeU.uStreak.value = 1 + night * 1.5;
    bloom.strength = 0.38 + night * 0.55 + flash * 0.6;
    bloom.threshold = 0.95 - night * 0.2;
  }
  const _fwd = new THREE.Vector3();
  fitFilm(true);

  /* ---------- Player, interactions, the quest, and the loop ---------- */
  const canvas = $('canvas');
  const hud = $('.is-hud'), lockEl = $('.is-lock'), touchEl = $('.is-touch'), pauseEl = $('.is-pause'), modalEl = $('.is-modal');
  const promptEl = $('.is-prompt'), arrowEl = $('.is-arrow'), objT = $('.is-obj-t'), objD = $('.is-obj-d');
  const ringEl = $('.is-ring');
  let state = 'loading';
  const keys = new Set();
  const EYE = 1.7;
  let yaw = 0, pitch = 0, py = 0, vy = 0, onGround = true, velx = 0, velz = 0, bob = 0, jumpReq = false;
  let locked = false, dragging = false, modalOpen = false;
  const joy = { x: 0, y: 0 };
  const touches = new Map();
  const quest = { note: false, cloth: false };
  let titleShown = false;
  let holdStart = 0, holdAuto = false, orbitA = 3.6, flyT = 0, flyFrom = null;
  const flyDur = reduce ? 1.2 : 10;

  const spawnYaw = (() => { const dx = -P.spawn.x, dz = -P.spawn.z; return Math.atan2(-dx, -dz) + 0.7; })();
  const wantLock = () => { if (coarse || locked) return; try { const r = canvas.requestPointerLock(); if (r && r.catch) r.catch(() => {}); } catch (e) { /* ignore */ } };

  function showModal(inner) {
    modalOpen = true;
    modalEl.innerHTML = `<div class="is-box">${inner}</div>`;
    modalEl.hidden = false;
    keys.clear();
    if (document.pointerLockElement) document.exitPointerLock();
    const c = modalEl.querySelector('.close');
    if (c) c.focus({ preventScroll: true });
    modalEl.querySelectorAll('.close').forEach((b) => b.addEventListener('click', closeModal));
  }
  function closeModal() {
    modalEl.hidden = true; modalOpen = false;
    if (state === 'play') wantLock();
  }

  function readNote() {
    quest.note = true;
    showModal(`<div class="is-note"><p>Opening shift, 06:42.</p><p>The record said four. The shelf said three. I didn't lose it. The gulls took it.</p><p>They circle wherever it's resting. Cross the sandbar, east of the lighthouse, and follow them out to the rock.</p><p>Bring it back. Someone will want to count it.</p><p>— the keeper</p></div><button class="is-btn y close" type="button">Put it back</button>`);
  }

  function readCloth() {
    quest.cloth = true;
    showModal(`<div class="is-note is-cloth"><p class="ct">The Missing One</p><p>Sailcloth, staked beside the path. Someone wrote it in soot and ink:</p><ol><li><b>The keeper's shed</b>, inland through the trees. Read the note on the door.</li><li><b>Follow the gulls</b> east, over the sandbar.</li><li><b>The rock</b> out there holds what the record lost.</li></ol><p class="sg">We washed up here too. Whatever it opens, take it back. Those who came before.</p><div class="row"><button class="is-btn y close">Go find it</button></div></div>`);
  }

  function takeCup() {
    if (cupTaken) return;
    cupTaken = true;
    flashEl.classList.add('on');
    setTimeout(() => {
      cupG.visible = glow.visible = cupLight.visible = false;
      flashEl.classList.remove('on');
      showModal(`<div class="is-label"><div class="hd"><span>BREW-001</span><span>Ceramic pour-over</span></div><h2>Found it.</h2><p>Four on the record, four on the shelf. And a key to the stockroom: a demo workspace filled with staged data.</p><div class="is-field"><div><small>Email</small><code class="v-email"></code></div><button type="button" data-copy="email">Copy</button></div><div class="is-field"><div><small>Password</small><code class="v-pass"></code></div><button type="button" data-copy="password">Copy</button></div><div class="is-acts"><a class="is-btn y" href="" target="_blank" rel="noopener">Open Stockroom</a><button class="is-btn close" type="button" style="border:1px solid #0b0d0c;background:none;color:#0b0d0c">Keep exploring</button></div><div class="is-code"></div></div>`);
      modalEl.querySelector('.v-email').textContent = demo.email;
      modalEl.querySelector('.v-pass').textContent = demo.password;
      modalEl.querySelector('a.is-btn').href = demo.url;
      modalEl.querySelectorAll('[data-copy]').forEach((b) => b.addEventListener('click', async () => {
        const v = demo[b.dataset.copy];
        try { await navigator.clipboard.writeText(v); } catch (e) {
          const ta = document.createElement('textarea'); ta.value = v; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (e2) { /* ignore */ } ta.remove();
        }
        b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1600);
      }));
    }, 900);
  }

  const items = [
    { x: camp.x, z: camp.z, r: 4.6, label: 'Read the cloth', act: readCloth },
    { x: P.noteSpot.x, z: P.noteSpot.z, r: 3.4, label: 'Read the note on the door', act: readNote },
    { x: P.cup.x, z: P.cup.z, r: 3.4, label: 'Pick up the pour-over', act: takeCup, off: () => cupTaken },
    { x: P.fire.x, z: P.fire.z, r: 3.6, label: 'Warm your hands', act: () => toast('The fire is warm. Someone was here recently.') },
    { x: P.light.x, z: P.light.z, r: 6.8, label: 'Knock on the lighthouse door', act: () => toast('No answer. The lamp is lit, though. Someone keeps this place.') },
    { x: boatBase.x, z: boatBase.z, r: 4.6, label: 'Look at the boat', act: () => toast('A small boat, tied up for the night. The sea has no far shore.') },
  ];
  let nearest = null;
  const interact = () => { if (state === 'play' && !modalOpen && nearest) nearest.act(); };

  function objective() {
    let tx = null, text;
    if (cupTaken) { text = 'You found it. Keep exploring, or take the key back to Stockroom.'; }
    else if (!quest.cloth && !quest.note) { tx = camp; text = 'Someone left a message on a cloth, just ahead.'; }
    else if (!quest.note) { tx = P.shed; text = "Find the keeper's shed, inland through the trees."; }
    else { tx = P.cup; text = 'Follow the gulls east, across the sandbar to the rock.'; }
    objT.textContent = text;
    if (!tx) { objD.textContent = ''; arrowEl.style.visibility = 'hidden'; return; }
    arrowEl.style.visibility = 'visible';
    const dx = tx.x - camera.position.x, dz = tx.z - camera.position.z;
    let rel = Math.atan2(-dx, -dz) - yaw;
    rel = Math.atan2(Math.sin(rel), Math.cos(rel));
    arrowEl.style.transform = `rotate(${(-rel * 180) / Math.PI}deg)`;
    objD.textContent = `${Math.round(Math.hypot(dx, dz))} m away`;
  }

  /* Input */
  on(window, 'keydown', (e) => {
    if (closed) return;
    if (e.code === 'Escape') {
      if (modalOpen) closeModal();
      else if (state === 'lock') api.close();
      else if (state === 'play' && !locked) setPause(true);
      return;
    }
    if (e.code === 'Enter' || e.code === 'Space') {
      if (state === 'lock' && document.activeElement === $('.is-hold') && !e.repeat) { holdAuto = true; holdStart = performance.now(); initAudio(); e.preventDefault(); return; }
    }
    if (state === 'lock' || modalOpen) { if (/^Digit[1-4]$/.test(e.code)) setMood(MOOD_KEYS[+e.code.slice(5) - 1]); return; }
    if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.code)) e.preventDefault();
    keys.add(e.code);
    if (e.code === 'KeyE') interact();
    if (e.code === 'Space') jumpReq = true;
    if (e.code === 'KeyM') toggleSound();
    if (e.code === 'KeyC') { cinema = !cinema; setBars(); toast(cinema ? 'Cinema bars on' : 'Cinema bars off', 1400); }
    if (/^Digit[1-4]$/.test(e.code)) setMood(MOOD_KEYS[+e.code.slice(5) - 1]);
  });
  on(window, 'keyup', (e) => keys.delete(e.code));
  on(window, 'blur', () => keys.clear());
  on(document, 'pointerlockchange', () => {
    locked = document.pointerLockElement === canvas;
    if (!locked && state === 'play' && !modalOpen && !closed) setPause(true);
  });
  on(canvas, 'pointerdown', (e) => {
    if (state !== 'play' || modalOpen) return;
    if (e.pointerType === 'touch') {
      canvas.setPointerCapture(e.pointerId);
      const left = e.clientX < root.clientWidth * 0.45;
      touches.set(e.pointerId, { left, x: e.clientX, y: e.clientY, ox: e.clientX, oy: e.clientY });
      return;
    }
    dragging = true; wantLock();
  });
  on(canvas, 'pointermove', (e) => {
    if (state !== 'play') return;
    if (e.pointerType === 'touch') {
      const tc = touches.get(e.pointerId);
      if (!tc) return;
      if (tc.left) { joy.x = clamp((e.clientX - tc.ox) / 50, -1, 1); joy.y = clamp((e.clientY - tc.oy) / 50, -1, 1); }
      else { yaw -= (e.clientX - tc.x) * 0.005; pitch = clamp(pitch - (e.clientY - tc.y) * 0.005, -1.45, 1.45); tc.x = e.clientX; tc.y = e.clientY; }
      return;
    }
    if (locked || dragging) { yaw -= e.movementX * 0.0022; pitch = clamp(pitch - e.movementY * 0.0022, -1.45, 1.45); }
  });
  const endPtr = (e) => {
    const tc = touches.get(e.pointerId);
    if (tc && tc.left) { joy.x = joy.y = 0; }
    touches.delete(e.pointerId); dragging = false;
  };
  on(window, 'pointerup', endPtr);
  on(window, 'pointercancel', endPtr);
  $$('.is-tbtn').forEach((b) => b.addEventListener('click', () => { if (b.dataset.act === 'use') interact(); else jumpReq = true; }));

  function setPause(v) {
    if (v) { if (state !== 'play') return; state = 'pause'; pauseEl.hidden = false; keys.clear(); joy.x = joy.y = 0; }
    else { pauseEl.hidden = true; state = 'play'; wantLock(); }
  }
  $('.is-resume').addEventListener('click', () => setPause(false));
  $$('.is-quit').forEach((b) => b.addEventListener('click', () => api.close()));
  const sndBtn = $('.is-snd');
  function toggleSound() {
    soundOn = !soundOn;
    sndBtn.textContent = soundOn ? 'Sound on' : 'Sound off';
    sndBtn.setAttribute('aria-pressed', String(soundOn));
    if (audio) audio.master.gain.setTargetAtTime(soundOn ? 0.7 : 0, audio.ctx.currentTime, 0.1);
  }
  sndBtn.addEventListener('click', toggleSound);

  /* Lock screen */
  const holdBtn = $('.is-hold');
  holdBtn.addEventListener('pointerdown', (e) => { e.preventDefault(); holdStart = performance.now(); holdAuto = false; initAudio(); });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => holdBtn.addEventListener(ev, () => { if (!holdAuto) holdStart = 0; }));
  const dateEl = $('.is-date'), clockEl = $('.is-clock');
  const tickClock = () => {
    const d = new Date();
    dateEl.textContent = d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    clockEl.textContent = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
  };
  tickClock();
  const clockTimer = setInterval(tickClock, 5000);
  disposers.push(() => clearInterval(clockTimer));

  function startFly() {
    holdStart = 0; holdAuto = false; ringEl.style.setProperty('--p', 0);
    state = 'fly'; flyT = 0; setBars(); titleShown = false;
    if (audio && audio.braam) audio.braam();
    flyFrom = { p: camera.position.clone(), look: new THREE.Vector3(10, 10, 0) };
    lockEl.classList.add('out');
    setTimeout(() => { lockEl.hidden = true; }, 1000);
  }

  function enterPlay(x, z, yw) {
    pos.x = x; pos.z = z; yaw = yw; pitch = -0.05;
    py = H(x, z) + EYE; vy = 0; onGround = true;
    camera.position.set(x, py, z);
    state = 'play'; setBars(); titleEl.classList.remove('on');
    lockEl.hidden = true; hud.hidden = false; touchEl.hidden = !coarse;
    objective();
    if (!coarse) toast('Click to look around. Move with WASD, run with Shift.', 5000); else toast('Left side to move, right side to look.', 5000);
  }
  const pos = { x: 0, z: 0 };
  const groundAt = (x, z) => Math.max(H(x, z), dockAt(x, z));

  function moveStep(dt) {
    let fwd = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0) - joy.y;
    let str = (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0) - (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0) + joy.x;
    const len = Math.hypot(fwd, str);
    if (len > 1) { fwd /= len; str /= len; }
    const gh = groundAt(pos.x, pos.z);
    let speed = keys.has('ShiftLeft') || keys.has('ShiftRight') || len > 0.95 && coarse ? 8.2 : 4.4;
    if (gh < 0.3) speed *= 0.6;
    const sy = Math.sin(yaw), cy = Math.cos(yaw);
    const tx = (-sy * fwd + cy * str) * speed, tz = (-cy * fwd - sy * str) * speed;
    const k = 1 - Math.exp(-dt * 10);
    velx += (tx - velx) * k; velz += (tz - velz) * k;
    let nx = pos.x + velx * dt, nz = pos.z + velz * dt;
    const stepLen = Math.hypot(nx - pos.x, nz - pos.z);
    const okAt = (x, z) => {
      if (!(H(x, z) >= -0.9 || dockAt(x, z) > 0)) return false;
      const d = Math.hypot(x - pos.x, z - pos.z);
      return !(d > 1e-4 && onGround && (groundAt(x, z) - groundAt(pos.x, pos.z)) / d > 1.05);
    };
    if (stepLen > 1e-5 && !okAt(nx, nz)) {
      if (okAt(nx, pos.z)) nz = pos.z; else if (okAt(pos.x, nz)) nx = pos.x; else { nx = pos.x; nz = pos.z; velx = velz = 0; }
    }
    const M = 0.5;
    for (let it = 0; it < 3; it++) {
      for (const c of colliders) {
        const dx = nx - c.x, dz = nz - c.z, d = Math.hypot(dx, dz), m = c.r + M;
        if (d < m) { if (d > 0.0001) { nx = c.x + (dx / d) * m; nz = c.z + (dz / d) * m; } else nx += m; }
      }
      for (const bx of boxes) {
        const cs = Math.cos(bx.a), sn = Math.sin(bx.a);
        const dx = nx - bx.x, dz = nz - bx.z;
        const lx = dx * cs - dz * sn, lz = dx * sn + dz * cs;
        const ex = bx.hx + M, ez = bx.hz + M;
        if (Math.abs(lx) < ex && Math.abs(lz) < ez) {
          let px = lx, pz = lz;
          if (ex - Math.abs(lx) < ez - Math.abs(lz)) px = Math.sign(lx || 1) * ex; else pz = Math.sign(lz || 1) * ez;
          nx = bx.x + px * cs + pz * sn; nz = bx.z - px * sn + pz * cs;
        }
      }
    }
    pos.x = nx; pos.z = nz;
    const groundY = groundAt(nx, nz) + EYE;
    if (jumpReq && onGround) { vy = 6.2; onGround = false; }
    jumpReq = false;
    if (onGround) {
      py += (groundY - py) * (1 - Math.exp(-dt * 20));
      if (py - groundY > 0.7) onGround = false;
    } else {
      vy -= 18 * dt; py += vy * dt;
      if (py <= groundY) { py = groundY; vy = 0; onGround = true; }
    }
    const moving = Math.hypot(velx, velz);
    bob += dt * moving * 1.5;
    camera.position.set(nx, py + (onGround ? Math.sin(bob) * 0.045 * Math.min(1, moving / 4) : 0), nz);
    camera.rotation.set(pitch + Math.sin(tt * 0.53) * 0.0016 + Math.sin(bob * 2) * 0.0014 * Math.min(1, moving / 4), yaw + Math.sin(tt * 0.37) * 0.0022, Math.sin(tt * 0.29) * 0.0025, 'YXZ');
    player.x = nx; player.z = nz;
  }

  function updateProps(t, dt) {
    fireLight.intensity = 40 + Math.sin(t * 23) * 6 + Math.sin(t * 37) * 4;
    flames.forEach((f, i) => { f.scale.set(1 + Math.sin(t * 9 + i) * 0.12, 1 + Math.sin(t * 13 + i * 2) * 0.2, 1 + Math.cos(t * 11 + i) * 0.12); f.rotation.y = t * (2 + i); });
    for (let i = 0; i < 48; i++) {
      const y = (t * 1.2 + i * 0.37) % 2.6;
      sparkP[i * 3] = Math.sin(i * 12.9 + t * 0.5) * y * 0.3; sparkP[i * 3 + 1] = 0.8 + y; sparkP[i * 3 + 2] = Math.cos(i * 7.1 + t * 0.6) * y * 0.3;
    }
    sparkG.attributes.position.needsUpdate = true;
    updateCloth(t);
    cupG.rotation.y = t * 0.8;
    cupG.position.y = cupY + 0.6 + Math.sin(t * 1.6) * 0.08;
    glowMat.opacity = 0.42 + Math.sin(t * 2.2) * 0.12;
    beam.rotation.y = t * 0.5;
    boat.position.set(boatBase.x, waveJS(boatBase.x, boatBase.z, t, cur.wave) * 0.8 + 0.05, boatBase.z);
    boat.rotation.z = Math.sin(t * 1.3) * 0.04; boat.rotation.x = Math.sin(t * 1.1) * 0.03;
    clouds.forEach((s) => { const u = s.userData; u.a += u.sp * dt * 0.1; s.position.set(Math.cos(u.a) * u.d, u.y, Math.sin(u.a) * u.d); });
  }

  /* Loop */
  const clock = new THREE.Clock();
  let tt = 0, objTimer = 0;
  const perf = { ema: 0.016, t: 0, max: renderer.getPixelRatio() };
  const _look = new THREE.Vector3(), _l2 = new THREE.Vector3(), _e = new THREE.Vector3(), _p1 = new THREE.Vector3(), _p2 = new THREE.Vector3();
  function frame() {
    if (closed) return;
    raf = requestAnimationFrame(frame);
    const raw = clock.getDelta(), dt = Math.min(raw, 0.05);
    tt += dt;
    if (raw < 0.25 && state !== 'loading') {
      perf.ema = perf.ema * 0.96 + raw * 0.04; perf.t += raw;
      if (perf.t > 2.5) {
        perf.t = 0;
        const pr = renderer.getPixelRatio();
        if (perf.ema > 0.03 && pr > 0.7) { renderer.setPixelRatio(Math.max(0.7, pr * 0.85)); fitFilm(true); ffU.uPR.value = renderer.getPixelRatio(); }
        else if (perf.ema < 0.0175 && pr < perf.max) { renderer.setPixelRatio(Math.min(perf.max, pr * 1.12)); fitFilm(true); ffU.uPR.value = renderer.getPixelRatio(); }
      }
    }
    applyMood(dt, tt);
    updateWildlife(tt, dt);
    updateProps(tt, dt);
    if (state === 'lock') {
      orbitA += dt * 0.05;
      camera.position.set(10 + Math.cos(orbitA) * 160, 40 + Math.sin(orbitA * 2) * 7, Math.sin(orbitA) * 160);
      camera.lookAt(10, 13, 0);
      if (holdStart) {
        const p = Math.min(1, (performance.now() - holdStart) / (holdAuto ? 900 : 1100));
        ringEl.style.setProperty('--p', p.toFixed(3));
        if (p >= 1) startFly();
      } else ringEl.style.setProperty('--p', 0);
    } else if (state === 'fly') {
      flyT = Math.min(1, flyT + dt / flyDur);
      const e = flyT * flyT * flyT * (flyT * (flyT * 6 - 15) + 10);
      const end = _e.set(P.spawn.x, H(P.spawn.x, P.spawn.z) + EYE, P.spawn.z);
      const ox = P.spawn.x - 10, oz = P.spawn.z, ol = Math.hypot(ox, oz) || 1;
      const p2 = _p2.set(end.x + (ox / ol) * 52, 5.2, end.z + (oz / ol) * 52);
      const p1 = _p1.set(lerp(flyFrom.p.x, p2.x, 0.5), 24, lerp(flyFrom.p.z, p2.z, 0.5));
      const u = 1 - e;
      camera.position.set(
        u * u * u * flyFrom.p.x + 3 * u * u * e * p1.x + 3 * u * e * e * p2.x + e * e * e * end.x,
        u * u * u * flyFrom.p.y + 3 * u * u * e * p1.y + 3 * u * e * e * p2.y + e * e * e * end.y,
        u * u * u * flyFrom.p.z + 3 * u * u * e * p1.z + 3 * u * e * e * p2.z + e * e * e * end.z);
      const endLook = _look.set(end.x - Math.sin(spawnYaw) * 30, end.y - 1, end.z - Math.cos(spawnYaw) * 30);
      camera.lookAt(_l2.copy(flyFrom.look).lerp(endLook, smooth(0.55, 1, flyT)));
      if (!titleShown && flyT > 0.08) { titleShown = true; titleEl.classList.add('on'); }
      if (titleShown && flyT > 0.62 && titleEl.classList.contains('on')) titleEl.classList.remove('on');
      if (flyT >= 1) enterPlay(P.spawn.x, P.spawn.z, spawnYaw);
    } else if (state === 'play') {
      if (!modalOpen) moveStep(dt);
      let best = null, bd = 1e9;
      for (const it of items) {
        if (it.off && it.off()) continue;
        const d = Math.hypot(pos.x - it.x, pos.z - it.z);
        if (d < it.r && d < bd) { best = it; bd = d; }
      }
      if (best !== nearest) {
        nearest = best;
        if (best) { promptEl.innerHTML = `<kbd>${coarse ? 'Use' : 'E'}</kbd>`; promptEl.append(best.label); promptEl.hidden = false; } else promptEl.hidden = true;
      }
      objTimer -= dt;
      if (objTimer <= 0) { objective(); objTimer = 0.15; }
      updateAudio(tt);
    } else if (state === 'pause') updateAudio(tt);
    updateFilm(tt);
    composer.render(dt);
  }

  /* Go */
  await step(1, 'Ready');
  setMood('golden');
  state = 'lock';
  $('.is-load').classList.add('done');
  lockEl.hidden = false;
  holdBtn.focus({ preventScroll: true });
  frame();

  api.debug = {
    setMood, enter: (x, z, yw) => { if (state === 'lock' || state === 'fly') { lockEl.hidden = true; } enterPlay(x ?? P.spawn.x, z ?? P.spawn.z, yw ?? spawnYaw); },
    P, H, colliders, boxes, scene, get state() { return state; }, look: (y, p) => { yaw = y; pitch = p; }, quest, readNote, takeCup, camera, renderer,
  };
  return api;
}