#!/usr/bin/env node
// Generates the GUI skin background textures, overlay glyphs and the gui_skins bitmap font
// from tools/generate/gui/skins/skins.json (source of truth). Built-ins only. Deterministic/idempotent.
// Usage: node tools/generate/gui/skins/generate.mjs
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { CONTROLS, CHAPTER_ART, artOf } from './icons.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..', '..', '..');
const spec = JSON.parse(fs.readFileSync(path.join(here, 'skins.json'), 'utf8'));
const texDir = path.join(root, spec.texture_dir);
const fontFile = path.join(root, 'assets/sovereignmc/font/gui_skins.json');

// ---------- minimal PNG encoder ----------
const CRC_T = new Uint32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
function crc32(buf) { let c = 0xFFFFFFFF; for (const b of buf) c = CRC_T[(c ^ b) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
function chunk(type, data) {
  const out = Buffer.alloc(12 + data.length);
  out.writeUInt32BE(data.length, 0); out.write(type, 4, 'ascii'); data.copy(out, 8);
  out.writeUInt32BE(crc32(out.subarray(4, 8 + data.length)), 8 + data.length);
  return out;
}
function encodePng(w, h, rgba) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 6;
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) { raw[y * (w * 4 + 1)] = 0; Buffer.from(rgba.buffer, rgba.byteOffset + y * w * 4, w * 4).copy(raw, y * (w * 4 + 1) + 1); }
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw, { level: 9 })), chunk('IEND', Buffer.alloc(0))]);
}

function decodePng(buf) {
  if (!buf.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))) throw new Error('not a PNG');
  let pos = 8, w = 0, h = 0; const idat = [];
  while (pos < buf.length) {
    const len = buf.readUInt32BE(pos), type = buf.toString('ascii', pos + 4, pos + 8), data = buf.subarray(pos + 8, pos + 8 + len);
    if (type === 'IHDR') { w = data.readUInt32BE(0); h = data.readUInt32BE(4); if (data[8] !== 8 || data[9] !== 6 || data[12] !== 0) throw new Error('only 8-bit RGBA non-interlaced PNG supported'); }
    else if (type === 'IDAT') idat.push(data);
    pos += 12 + len;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat)), stride = w * 4, out = Buffer.alloc(stride * h);
  for (let y = 0; y < h; y++) {
    const ft = raw[y * (stride + 1)], line = raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1));
    for (let i = 0; i < stride; i++) {
      const a = i >= 4 ? out[y * stride + i - 4] : 0, b = y ? out[(y - 1) * stride + i] : 0, c = i >= 4 && y ? out[(y - 1) * stride + i - 4] : 0;
      let pr;
      if (ft === 0) pr = 0; else if (ft === 1) pr = a; else if (ft === 2) pr = b; else if (ft === 3) pr = (a + b) >> 1;
      else if (ft === 4) { const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c); pr = pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
      else throw new Error('bad PNG filter ' + ft);
      out[y * stride + i] = (line[i] + pr) & 255;
    }
  }
  return { w, h, data: out };
}

// ---------- tiny software canvas ----------
function rgb(h) { h = h.replace('#', ''); return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]; }
class Canvas {
  constructor(w, h) { this.w = w; this.h = h; this.data = new Uint8ClampedArray(w * h * 4); this.fillStyle = '#000000'; }
  fillRect(x, y, w, h) {
    const [r, g, b] = rgb(this.fillStyle);
    for (let j = Math.max(0, y); j < Math.min(this.h, y + h); j++) for (let i = Math.max(0, x); i < Math.min(this.w, x + w); i++) {
      const k = (j * this.w + i) * 4; this.data[k] = r; this.data[k + 1] = g; this.data[k + 2] = b; this.data[k + 3] = 255;
    }
  }
  clearRect(x, y, w, h) {
    for (let j = Math.max(0, y); j < Math.min(this.h, y + h); j++) for (let i = Math.max(0, x); i < Math.min(this.w, x + w); i++) {
      const k = (j * this.w + i) * 4; this.data[k] = this.data[k + 1] = this.data[k + 2] = this.data[k + 3] = 0;
    }
  }
  png() { return encodePng(this.w, this.h, this.data); }
}

function drawGrid(ctx, g, x, y) { for (let r = 0; r < 16; r++) for (let c = 0; c < 16; c++) if (g[r][c]) { ctx.fillStyle = g[r][c]; ctx.fillRect(x + c, y + r, 1, 1); } }

let RIG_ACTIVE = false;
const SEG7 = { '0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg' };
function seg7(c, ch, x, y, col) {
  if (ch === '/') { for (let i = 0; i < 9; i++) R(c, x + 4 - Math.floor(i * 5 / 9), y + i, 1, 1, col); return; }
  const on = SEG7[ch] || ''; const S7 = { a: [1, 0, 3, 1], g: [1, 4, 3, 1], d: [1, 8, 3, 1], f: [0, 1, 1, 3], b: [4, 1, 1, 3], e: [0, 5, 1, 3], c: [4, 5, 1, 3] };
  for (const k of on) { const [a, b, w, h] = S7[k]; R(c, x + a, y + b, w, h, col); }
}

// ---------- palettes ----------
const ACC = { extraction: '#d99a2b', processing: '#d0693a', power: '#33b6cf', military: '#8f9d3c', crafting: '#b9874b', arcane: '#9b5bd6', admin: '#d4b048', guide: '#a0442c' };
const SKINS = {
  steel: { base: '#b4b8bd', hi: '#eceef0', lo: '#676c73', rim: '#141619', ink: '#3a3f46', bay: '#2a2e34', bayHi: '#474d55', bayLo: '#111316', sock: '#3a3f47', sockHi: '#5d646e', sockLo: '#15171b', dim: '#30343a', lcd: '#0c1712', lcdOn: '#55e394', lcdOff: '#173022', plate: '#c8cbcf', plateHi: '#f2f3f5', plateLo: '#7d838b', bayInk: '#8e98a5', hatch: '#3c4249', title: '#3b3f45' },
  guide: { base: '#e2d2a6', hi: '#f6ecce', lo: '#a3884f', rim: '#2a170a', ink: '#5b3b1d', bay: '#cdb683', bayHi: '#e6d6aa', bayLo: '#977c49', sock: '#bba26c', sockHi: '#ddc995', sockLo: '#7f6537', dim: '#c6af7c', lcd: '#3a2918', lcdOn: '#f2c463', lcdOff: '#58402a', plate: '#d6c28d', plateHi: '#f1e5bf', plateLo: '#9b814d', bayInk: '#6f5228', hatch: '#b59c66', title: '#4a2f14', leather: '#6b3a20', leatherHi: '#8a5230', leatherLo: '#3f1f0f' },
};
SKINS.guide_ind = Object.assign({}, SKINS.steel, { base: '#a9aeb4', hi: '#e3e6e9', lo: '#5d636a', bay: '#262a30', bayHi: '#41474f', bayLo: '#0f1114', sock: '#353a42', sockHi: '#575e68', sockLo: '#121418', lcd: '#1a1206', lcdOn: '#f2b33a', lcdOff: '#3a2a10', plate: '#c3c7cc', plateHi: '#eef0f2', plateLo: '#767c84', bayInk: '#c9a25a', hatch: '#3a3f46', ink: '#2e3238' });
ACC.guide_ind = '#e0a12a';
SKINS.admin = Object.assign({}, SKINS.steel, { base: '#b3b8c2', bay: '#232a3a', bayHi: '#3b4560', bayLo: '#0e121b', sock: '#323b52', sockHi: '#56617f', sockLo: '#121725', dim: '#2a3245', bayInk: '#8f9bb8', hatch: '#344058', plate: '#c6cbd5' });
const RIM = { c: '#33b6cf', f: '#e08a2e', k: '#8a5a2b' };
const PIN = ["..rrr...", ".rrwrr..", ".rrrrr..", "..rrr...", "...d....", "...d....", "...d....", "........"];
const PIN_PAL = { r: '#c0392b', w: '#f4f4f4', d: '#4a4a4a' };

// ---------- 3x5 pixel font ----------
const F = { A: "010101111101101", B: "110101110101110", C: "011100100100011", D: "110101101101110", E: "111100110100111", F: "111100110100100", G: "011100101101011", H: "101101111101101", I: "111010010010111", J: "001001001101010", K: "101101110101101", L: "100100100100111", M: "101111111101101", N: "110101101101101", O: "010101101101010", P: "110101110100100", Q: "010101101110011", R: "110101110101101", S: "011100010001110", T: "111010010010010", U: "101101101101111", V: "101101101101010", W: "101101111111101", X: "101101010101101", Y: "101101010010010", Z: "111001010100111", "0": "111101101101111", "1": "010110010010111", "2": "110001010100111", "3": "110001010001110", "4": "101101111001001", "5": "111100110001110", "6": "011100110101010", "7": "111001010010010", "8": "010101010101010", "9": "010101011001110", "-": "000000111000000", "/": "001001010100100", ".": "000000000000010", ":": "000010000010000", ">": "100010001010100", "<": "001010100010001", "+": "000010111010000", "%": "101001010100101", " ": "000000000000000", x: "000101010101000", "^": "010101000000000", v: "000000101010000" };
const tw = s => s.length * 4 - 1;
function txt(ctx, s, x, y, col) { ctx.fillStyle = col; s = String(s); for (let i = 0; i < s.length; i++) { const ch = s[i]; const g = F[ch] || F[ch.toUpperCase()] || F[' ']; for (let j = 0; j < 15; j++) if (g[j] === '1') ctx.fillRect(x + i * 4 + (j % 3), y + ((j / 3) | 0), 1, 1); } }

// ---------- helpers ----------
function shade(h, d) { const c = rgb(h).map(v => Math.max(0, Math.min(255, v + d))); return '#' + c.map(v => v.toString(16).padStart(2, '0')).join(''); }
function rng(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const R = (ctx, x, y, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(x, y, w, h); };
const cx = c => 7 + c * 18, cy = r => 17 + r * 18;
function bevel(ctx, x, y, w, h, f, hi, lo) { R(ctx, x, y, w, h, f); R(ctx, x, y, w, 1, hi); R(ctx, x, y, 1, h, hi); R(ctx, x, y + h - 1, w, 1, lo); R(ctx, x + w - 1, y, 1, h, lo); }
function inset(ctx, x, y, w, h, f, hi, lo) { R(ctx, x, y, w, h, f); R(ctx, x, y, w, 1, lo); R(ctx, x, y, 1, h, lo); R(ctx, x, y + h - 1, w, 1, hi); R(ctx, x + w - 1, y, 1, h, hi); }
function drawPin(ctx, x, y, over) {
  for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) { const ch = PIN[r][c]; if (ch === '.') continue; ctx.fillStyle = over[ch] || PIN_PAL[ch]; ctx.fillRect(x + c * 2, y + r * 2, 2, 2); }
}

function chassis(ctx, W, H, S, acc, seed, skinKey) {
  const rnd = rng(seed); const b = rgb(S.base);
  for (let y = 0; y < H; y++) { const row = (rnd() - .5) * 6; for (let x = 0; x < W; x++) { const n = row + (rnd() - .5) * 5; const i = (y * W + x) * 4; ctx.data[i] = b[0] + n; ctx.data[i + 1] = b[1] + n; ctx.data[i + 2] = b[2] + n; ctx.data[i + 3] = 255; } }
  for (let x = 0; x < W; x++) for (let y = 0; y < H; y++) {
    const corner = (Math.min(x, W - 1 - x) < 3 && Math.min(y, H - 1 - y) < 3) && (Math.min(x, W - 1 - x) + Math.min(y, H - 1 - y) < 3);
    if (corner) ctx.clearRect(x, y, 1, 1);
  }
  R(ctx, 3, 0, W - 6, 1, S.rim); R(ctx, 3, H - 1, W - 6, 1, S.rim); R(ctx, 0, 3, 1, H - 6, S.rim); R(ctx, W - 1, 3, 1, H - 6, S.rim);
  R(ctx, 1, 1, 2, 2, S.rim); R(ctx, W - 3, 1, 2, 2, S.rim); R(ctx, 1, H - 3, 2, 2, S.rim); R(ctx, W - 3, H - 3, 2, 2, S.rim);
  R(ctx, 3, 1, W - 6, 2, S.hi); R(ctx, 1, 3, 2, H - 6, S.hi); R(ctx, 3, H - 3, W - 6, 2, S.lo); R(ctx, W - 3, 3, 2, H - 6, S.lo);
  if (skinKey === 'guide_ind') {
    for (const [bx, by] of (RIG_ACTIVE ? [] : [[3, H - 8], [W - 8, H - 8]])) { R(ctx, bx, by, 5, 5, S.lo); R(ctx, bx, by, 4, 4, S.plate); R(ctx, bx + 1, by + 1, 2, 2, S.plateLo); R(ctx, bx + 1, by + 1, 1, 1, S.plateHi); }
    if (!RIG_ACTIVE) { const hx = W - 48; for (let j = 0; j < 7; j++) for (let i = 0; i < 38; i++) R(ctx, hx + i, 4 + j, 1, 1, (((i + j) >> 2) & 1) ? '#1d1f22' : ACC.guide_ind);
    R(ctx, hx - 1, 3, 40, 1, '#1d1f22'); R(ctx, hx - 1, 11, 40, 1, '#1d1f22'); R(ctx, hx - 1, 3, 1, 9, '#1d1f22'); R(ctx, hx + 38, 3, 1, 9, '#1d1f22'); }
  }
  if (skinKey === 'guide') {
    R(ctx, 3, 3, W - 6, 2, S.leather); R(ctx, 3, H - 5, W - 6, 2, S.leather); R(ctx, 3, 3, 2, H - 6, S.leather); R(ctx, W - 5, 3, 2, H - 6, S.leather);
    for (let x = 6; x < W - 6; x += 3) { R(ctx, x, 4, 1, 1, S.leatherHi); R(ctx, x, H - 4, 1, 1, S.leatherHi); }
    for (let y = 6; y < H - 6; y += 3) { R(ctx, 4, y, 1, 1, S.leatherHi); R(ctx, W - 4, y, 1, 1, S.leatherHi); }
  }
}
function rivets(ctx, x, y, w, h, S) { [[x + 2, y + 2], [x + w - 4, y + 2], [x + 2, y + h - 4], [x + w - 4, y + h - 4]].forEach(([a, b]) => { R(ctx, a, b, 2, 2, S.plateLo); R(ctx, a, b, 1, 1, S.plateHi); }); }
function cellRect(c0, r0, c1, r1) { return [cx(c0), cy(r0), (c1 - c0 + 1) * 18, (r1 - r0 + 1) * 18]; }

function drawDecor(ctx, v, S, acc, skinKey, topH) {
  for (const d of v.decor || []) {
    if (d.t === 'bay') {
      let [x, y, w, h] = cellRect(d.c0, d.r0, d.c1, d.r1); x -= 1; y -= 1; w += 2; h += 2; x = Math.max(x, 5); w = Math.min(w, 171 - x);
      if (d.sheet) { inset(ctx, x, y, w, h, shade(S.base, 10), S.hi, S.lo); }
      else if (d.blueprint) { inset(ctx, x, y, w, h, '#2d4f7a', '#5b85b8', '#16283f'); ctx.fillStyle = '#3d6694'; for (let gx = x + 1; gx < x + w - 1; gx += 6) ctx.fillRect(gx, y + 1, 1, h - 2); for (let gy = y + 1; gy < y + h - 1; gy += 6) ctx.fillRect(x + 1, gy, w - 2, 1); }
      else { inset(ctx, x, y, w, h, S.bay, S.bayHi, S.bayLo); if (d.trim) { R(ctx, x, y - 1, w, 1, ACC.admin); R(ctx, x, y + h, w, 1, shade(ACC.admin, -60)); } }
    }
    else if (d.t === 'plate') {
      const [x, y, w, h] = cellRect(d.c0, d.r0, d.c1, d.r1); const px = x + 1, py = y + 1, pw = w - 2, ph = h - 2;
      bevel(ctx, px, py, pw, ph, S.plate, S.plateHi, S.plateLo); plateFx(ctx, d, px, py, pw, ph, S, acc, skinKey);
      if (d.text && d.pattern !== 'grid') { const tx = d.align === 'right' ? px + pw - 4 - tw(d.text) : px + 4; txt(ctx, d.text, tx, py + Math.floor((ph - 5) / 2), S.ink); }
    }
    else if (d.t === 'rail') {
      const n = d.text.length; const top = cy(d.r0), hh = (d.r1 - d.r0 + 1) * 18; const y0 = top + Math.floor((hh - (n * 6 - 1)) / 2);
      R(ctx, cx(d.c) + 3, top + 2, 12, hh - 4, shade(S.base, -14)); R(ctx, cx(d.c) + 3, top + 2, 12, 1, S.lo); R(ctx, cx(d.c) + 3, top + hh - 3, 12, 1, S.hi);
      for (let i = 0; i < n; i++) txt(ctx, d.text[i], cx(d.c) + 7, y0 + i * 6, S.ink);
    }
    else if (d.t === 'shutter') {
      const [x, y, w, h] = cellRect(0, d.r0, 8, d.r1); inset(ctx, x - 1, y, w + 2, h, S.bay, S.bayHi, S.bayLo);
      ctx.fillStyle = S.hatch; for (let i = -h; i < w; i += 5) for (let j = 0; j < h - 2; j++) { const xx = x + i + j; if (xx > x && xx < x + w - 1) ctx.fillRect(xx, y + 1 + j, 1, 1); }
      for (let r = d.r0; r <= d.r1; r++) { const yy = cy(r) + 6; const t = 'UPGRADE TO UNLOCK'; R(ctx, x + (w - tw(t)) / 2 - 3 | 0, yy - 2, tw(t) + 6, 9, S.bay); txt(ctx, t, (x + (w - tw(t)) / 2) | 0, yy, S.bayInk); }
    }
    else if (d.t === 'lcd') {
      const x = cx(d.c0) + 1, y = cy(d.r) + 2, w = (d.c1 - d.c0 + 1) * 18 - 2, h = 14; inset(ctx, x, y, w, h, S.lcd, S.bayHi, S.bayLo);
      for (let sx = x + 10; sx < x + w - 3; sx += 4) R(ctx, sx, y + 4, 3, 6, S.lcdOff); R(ctx, x + 3, y + 5, 4, 4, S.lcdOff);
    }
    else if (d.t === 'gap') { const t = d.text; const x = Math.round(8 + d.c * 18 + 8 - tw(t) / 2); txt(ctx, t, x, topH + 2, S.ink); }
    else if (d.t === 'bolt') { const x = cx(d.c), y = cy(d.r); bevel(ctx, x + 1, y + 1, 16, 16, S.plate, S.plateHi, S.plateLo); rivets(ctx, x + 1, y + 1, 16, 16, S); ctx.fillStyle = S.plateLo; for (let i = 0; i < 10; i++) ctx.fillRect(x + 4 + i, y + 4 + i, 1, 1); }
    else if (d.t === 'label') { const [x, y, w] = cellRect(d.c0, d.r, d.c1, d.r); txt(ctx, d.text, x + Math.floor((w - tw(d.text)) / 2), y + 7, (skinKey === 'guide' || d.tone === 'ink') ? S.ink : S.bayInk); }
    else if (d.t === 'emblem' && skinKey === 'guide_ind') {
      const [x, y, w, h] = cellRect(d.c0, d.r0, d.c1, d.r1);
      R(ctx, x, y, w, h, S.rim); bevel(ctx, x + 1, y + 1, w - 2, h - 2, S.plate, S.plateHi, S.lo); inset(ctx, x + 2, y + 2, w - 4, h - 4, S.bay, S.bayHi, S.bayLo);
      for (const [rx, ry] of [[x + 2, y + 2], [x + w - 4, y + 2], [x + 2, y + h - 4], [x + w - 4, y + h - 4]]) { R(ctx, rx, ry, 2, 2, IND.pipeLo); R(ctx, rx, ry, 1, 1, IND.pipeHi); }
    }
    else if (d.t === 'emblem') {
      const [x, y, w, h] = cellRect(d.c0, d.r0, d.c1, d.r1);
      R(ctx, x, y, w, h, S.leather);
      R(ctx, x, y, w, 1, S.leatherLo); R(ctx, x, y + h - 1, w, 1, S.leatherLo); R(ctx, x, y, 1, h, S.leatherLo); R(ctx, x + w - 1, y, 1, h, S.leatherLo);
      R(ctx, x + 1, y + 1, w - 2, 1, S.leatherHi); R(ctx, x + 1, y + 1, 1, h - 2, S.leatherHi);
      R(ctx, x + 1, y + h - 2, w - 2, 1, S.leatherHi); R(ctx, x + w - 2, y + 1, 1, h - 2, S.leatherHi);
      for (const [px, py, dx, dy] of [[x, y, 1, 1], [x + w - 1, y, -1, 1], [x, y + h - 1, 1, -1], [x + w - 1, y + h - 1, -1, -1]]) {
        for (let i = 0; i < 3; i++) { R(ctx, px + dx * i, py, 1, 1, '#a0442c'); R(ctx, px, py + dy * i, 1, 1, '#a0442c'); }
      }
    }
    else if (d.t === 'tabtrack') { const a = d.c0 ?? 0, b = d.c1 ?? 8; if (d.c0 === undefined) R(ctx, 6, cy(d.r) + 15, 164, 3, shade(S.base, -30)); else R(ctx, cx(a) - 1, cy(d.r) + 15, (b - a + 1) * 18 + 2, 3, shade(S.base, -30)); }
    else if (d.t === 'chapters') {
      spec.chapter_tiles.tiles.forEach((t, i) => {
        const c0 = (i % 3) * 3, r0 = 1 + ((i / 3) | 0) * 2, x = cx(c0) + 1, y = cy(r0) + 1, w = 52, h = 34;
        bevel(ctx, x, y, w, h, '#ecdfb9', '#fbf3dc', '#9b814d');
        inset(ctx, x + 16, y + 2, 20, 20, S.leather, S.leatherHi, S.leatherLo);
        drawGrid(ctx, artOf(CHAPTER_ART[t.icon]), x + 18, y + 4);
        txt(ctx, t.label, x + ((w - tw(t.label)) / 2 | 0), y + 25, S.ink);
        R(ctx, x + 3, y + h - 3, w - 6, 1, ACC.guide);
      });
    }
    else if (d.t === 'chapters_ind') {
      const lamp = ['#46c6dd', '#e0a12a', '#4f86e8', '#e2554a', '#d0693a', '#c9ccd1'];
      spec.chapter_tiles.tiles.forEach((t, i) => {
        const c0 = (i % 3) * 3, r0 = 1 + ((i / 3) | 0) * 2, x = cx(c0) + 1, y = cy(r0) + 1, w = 52, h = 34;
        R(ctx, x - 1, y - 1, w + 2, h + 2, S.rim);
        bevel(ctx, x, y, w, h, S.plate, S.plateHi, S.plateLo);
        rivets(ctx, x, y, w, h, S);
        inset(ctx, x + 15, y + 3, 22, 20, S.bay, S.bayHi, S.bayLo);
        drawGrid(ctx, artOf(CHAPTER_ART[t.icon]), x + 18, y + 5);
        R(ctx, x + 40, y + 4, 6, 6, S.rim); R(ctx, x + 41, y + 5, 4, 4, lamp[i]); R(ctx, x + 41, y + 5, 2, 1, '#ffffff');
        R(ctx, x + 2, y + 24, w - 4, 8, '#1d1f22'); txt(ctx, t.label, x + ((w - tw(t.label)) / 2 | 0), y + 26, lamp[i] === '#c9ccd1' ? '#e3e6e9' : lamp[i]);
      });
    }
    else if (d.t === 'plaque') {
      const x = cx(d.c0) + 1, y = cy(d.r) + 2, w = (d.c1 - d.c0 + 1) * 18 - 3, h = 14;
      R(ctx, x - 1, y - 1, w + 2, h + 2, S.lo); bevel(ctx, x, y, w, h, S.plate, S.plateHi, S.lo);
      for (const [rx, ry] of [[x + 1, y + 1], [x + w - 3, y + 1], [x + 1, y + h - 3], [x + w - 3, y + h - 3]]) { R(ctx, rx, ry, 2, 2, IND.pipeLo); R(ctx, rx, ry, 1, 1, IND.pipeHi); }
      const t = d.text, total = tw(t) + (d.arrow === false ? 0 : 5), tx = x + Math.floor((w - total) / 2), ty = y + Math.floor((h - 5) / 2);
      txt(ctx, t, tx, ty + 1, S.plateHi); txt(ctx, t, tx, ty, S.ink);
      if (d.arrow !== false) { const ax = tx + tw(t) + 3; for (const [a, b] of [[0, 0], [0, 1], [1, 1], [0, 2]]) { R(ctx, ax + a, ty + 1 + b + 1, 1, 1, S.plateHi); } for (const [a, b] of [[0, 0], [0, 1], [1, 1], [0, 2]]) R(ctx, ax + a, ty + 1 + b, 1, 1, shade(acc, -50)); }
    }
    else if (d.t === 'tray') {
      const x = cx(d.c) - 2, y = cy(d.r) - 2, w = d.span * 18 + 4, h = 22;
      R(ctx, x, y, w, h, '#16181b'); R(ctx, x, y, w, 1, acc); R(ctx, x, y + 1, w, 1, shade(acc, -60)); R(ctx, x, y + h - 1, w, 1, S.hi); R(ctx, x + w - 1, y, 1, h, S.hi);
    }
    else if (d.t === 'vent') {
      const x = cx(d.c) + 1, y = cy(d.r) + 1, w = d.span * 18 - 2;
      inset(ctx, x, y, w, 16, shade(S.base, -12), S.lo, S.hi);
      for (let i = 0; i < 4; i++) { R(ctx, x + 3, y + 3 + i * 3, w - 6, 1, IND.pipeLo); R(ctx, x + 3, y + 4 + i * 3, w - 6, 1, shade(S.base, 14)); }
    }
    else if (d.t === 'pagelcd') {
      const x = cx(d.c0) + 1, y = cy(d.r) + 2, w = (d.c1 - d.c0 + 1) * 18 - 2, h = 14;
      R(ctx, x - 1, y - 1, w + 2, h + 2, '#16181b'); inset(ctx, x, y, w, h, S.lcd, S.bayHi, S.bayLo);
      for (let yy = y + 1; yy < y + h - 1; yy += 2) R(ctx, x + 1, yy, w - 2, 1, shade(S.lcd, 6));
      const ghost = d.ghost || '88/88', adv = 7, gw = ghost.length * adv - 2, x0 = x + Math.floor((w - gw) / 2);
      for (let i = 0; i < ghost.length; i++) seg7(ctx, ghost[i], x0 + i * adv, y + 2, S.lcdOff);
    }
    else if (d.t === 'console') {
      const x = cx(d.c0) - 3, y = cy(d.r) - 3, w = (d.c1 - d.c0 + 1) * 18 + 6, h = 24;
      R(ctx, x, y, w, h, '#0f1114'); R(ctx, x + 1, y + 1, w - 2, h - 2, '#1d2025');
      R(ctx, x + 1, y + 1, w - 2, 1, acc); R(ctx, x + 1, y + 2, w - 2, 1, shade(acc, -70));
      // riveted steel ledge under the console, with an amber tab beneath the readout
      R(ctx, x, y + h, w, 4, '#0f1114'); R(ctx, x + 1, y + h, w - 2, 3, S.plate); R(ctx, x + 1, y + h, w - 2, 1, S.plateHi); R(ctx, x + 1, y + h + 2, w - 2, 1, S.plateLo);
      for (let cc = d.c0; cc <= d.c1; cc++) { const bx = cx(cc) + 8; R(ctx, bx, y + h + 1, 2, 1, S.plateLo); R(ctx, bx, y + h + 1, 1, 1, '#3a3f46'); }
      if (d.tab !== undefined) { const tx = cx(d.tab[0]) + 2, tw2 = (d.tab[1] - d.tab[0] + 1) * 18 - 4; R(ctx, tx, y + h, tw2, 3, shade(acc, -60)); R(ctx, tx + 1, y + h, tw2 - 2, 2, acc); R(ctx, tx + 1, y + h, tw2 - 2, 1, '#ffd27a'); }
      for (const [rx, ry] of [[x + 2, y + h - 4], [x + w - 4, y + h - 4]]) { R(ctx, rx, ry, 2, 2, '#3a3f46'); R(ctx, rx, ry, 1, 1, '#6b737c'); }
      for (const [a, b, dir] of (d.throats || [])) {
        const tx = cx(a) + 1, tw2 = (b - a + 1) * 18 - 2, ty = cy(d.r) + 4;
        R(ctx, tx, ty, tw2, 10, '#14161a'); R(ctx, tx, ty, tw2, 1, '#0a0b0d'); R(ctx, tx, ty + 9, tw2, 1, '#2a2e34');
        const n = Math.max(2, Math.floor((tw2 - 4) / 5)), sx0 = tx + Math.floor((tw2 - (n * 5 - 2)) / 2);
        for (let i = 0; i < n; i++) { const xx = sx0 + i * 5, col = i === (dir < 0 ? 0 : n - 1) ? acc : shade(acc, -95);
          for (let j = 0; j < 3; j++) { R(ctx, dir < 0 ? xx + 2 - j : xx + j, ty + 2 + j, 1, 1, col); R(ctx, dir < 0 ? xx + 2 - j : xx + j, ty + 7 - j, 1, 1, col); } }
      }
    }
    else if (d.t === 'arrow') { const x = cx(d.c), y = cy(d.r); const len = d.long ? 28 : 14; ctx.fillStyle = S.ink; ctx.fillRect(x + 2, y + 8, len - 4, 2); for (let i = 0; i < 5; i++) ctx.fillRect(x + len - 6 + i, y + 4 + i, 1, 10 - 2 * i); }
    else if (d.t === 'result') { const x = cx(d.c) - 4, y = cy(d.r) - 4; inset(ctx, x, y, 26, 26, S.sock, S.sockHi, S.sockLo); R(ctx, x - 1, y - 1, 28, 1, acc); R(ctx, x - 1, y + 26, 28, 1, acc); R(ctx, x - 1, y - 1, 1, 28, acc); R(ctx, x + 26, y - 1, 1, 28, acc); }
    else throw new Error('unknown decor op ' + d.t);
  }
}
function plateFx(ctx, d, x, y, w, h, S, acc, skinKey) {
  const p = d.pattern;
  if (p === 'chevron') { ctx.fillStyle = acc; const step = 8; for (let i = 4; i < w - 6; i += step) { for (let j = 0; j < 5; j++) { const xx = d.flip ? x + w - i - j - 1 : x + i + j; ctx.fillRect(xx, y + 3 + j, 2, 1); ctx.fillRect(xx, y + h - 4 - j, 2, 1); } } }
  else if (p === 'hazard') { for (let j = 2; j < h - 2; j++) for (let i = 2; i < w - 2; i++) { if (((i + j) >> 2) % 2 === 0) R(ctx, x + i, y + j, 1, 1, acc); else R(ctx, x + i, y + j, 1, 1, '#22241f'); } }
  else if (p === 'vent') { for (let j = 4; j < h - 3; j += 3) R(ctx, x + 5, y + j, w - 10, 1, S.plateLo); }
  else if (p === 'grain') { R(ctx, x + 1, y + 1, w - 2, h - 2, '#a06c3c'); for (let j = 2; j < h - 1; j += 3) R(ctx, x + 1, y + j, w - 2, 1, '#7e5129'); for (let i = 6; i < w; i += 23) R(ctx, x + i, y + 1, 1, h - 2, '#5e3b1c'); }
  else if (p === 'saw') { R(ctx, x + 1, y + 1, w - 2, h - 2, '#a06c3c'); for (let j = 3; j < h; j += 3) R(ctx, x + 1, y + j, w - 2, 1, '#7e5129'); ctx.fillStyle = '#d6d9dc'; for (let i = 2; i < w - 4; i += 6) { for (let k = 0; k < 4; k++) ctx.fillRect(x + i + k, y + h - 2 - k, 1, k + 1); } }
  else if (p === 'rune') { R(ctx, x + 1, y + 1, w - 2, h - 2, '#2b1f3a'); ctx.fillStyle = ACC.arcane; for (let i = 4; i < w - 4; i += 9) { ctx.fillRect(x + i, y + 4, 1, h - 8); ctx.fillRect(x + i - 2, y + 6, 5, 1); ctx.fillRect(x + i + 2, y + h - 7, 2, 1); } if (d.r0 === 0) txt(ctx, 'RITUALS', x + (w - tw('RITUALS')) / 2 | 0, y + 6, '#d9b8ff'); }
  else if (p === 'grid') { R(ctx, x + 1, y + 1, w - 2, h - 2, '#2d4f7a'); ctx.fillStyle = '#3d6694'; for (let i = x + 2; i < x + w - 1; i += 4) ctx.fillRect(i, y + 1, 1, h - 2); for (let j = y + 2; j < y + h - 1; j += 4) ctx.fillRect(x + 1, j, w - 2, 1); if (d.text) { R(ctx, x + 3, y + 4, tw(d.text) + 4, 9, '#2d4f7a'); txt(ctx, d.text, x + 5, y + 6, '#d7e6ff'); } }
  else if (p === 'crest') { R(ctx, x + w - 14, y + 3, 9, 10, ACC.admin); R(ctx, x + w - 13, y + 4, 7, 7, '#2f4a86'); R(ctx, x + w - 11, y + 6, 3, 3, ACC.admin); R(ctx, x + 2, y + h - 3, w - 4, 1, ACC.admin); }
  else if (p === 'seal') { R(ctx, x + 2, y + h / 2 | 0, w - 4, 1, S.plateLo); const m = x + w / 2 | 0; R(ctx, m - 5, y + 3, 10, 10, '#7a1f1f'); R(ctx, m - 4, y + 4, 8, 8, '#a83232'); R(ctx, m - 2, y + 6, 4, 4, ACC.admin); }
  else if (p === 'ribbon') { const m = x + w / 2 | 0; R(ctx, m - 4, y, 8, h + 4, '#a0442c'); R(ctx, m - 4, y, 8, 1, '#c46a4c'); for (let i = 0; i < 4; i++) ctx.clearRect(m - 4 + i, y + h + 3 - i, 8 - 2 * i, 1); }
  else if (p !== undefined) throw new Error('unknown plate pattern ' + p);
  if (skinKey !== 'guide' && !['grain', 'saw', 'rune', 'grid', 'hazard'].includes(p) && w > 30) rivets(ctx, x, y, w, h, S);
}
function socket(ctx, x, y, S, style, acc, rim) {
  inset(ctx, x, y, 18, 18, S.sock, S.sockHi, S.sockLo);
  if (rim) { R(ctx, x, y, 18, 1, rim); R(ctx, x, y, 1, 18, rim); }
  if (style === 'hot') { R(ctx, x, y + 17, 18, 1, acc); R(ctx, x + 17, y, 1, 18, acc); R(ctx, x, y, 18, 1, acc); R(ctx, x, y, 1, 18, acc); }
}
function playerInv(ctx, topH, S) {
  const y0 = topH + 13;
  inset(ctx, 6, y0 - 2, 164, 58, shade(S.base, -8), S.hi, S.lo); inset(ctx, 6, y0 + 56, 164, 22, shade(S.base, -8), S.hi, S.lo);
  for (let r = 0; r < 3; r++) for (let c = 0; c < 9; c++) inset(ctx, 7 + c * 18, y0 + r * 18, 18, 18, shade(S.base, -28), shade(S.base, 18), shade(S.base, -70));
  for (let c = 0; c < 9; c++) inset(ctx, 7 + c * 18, y0 + 58, 18, 18, shade(S.base, -28), shade(S.base, 18), shade(S.base, -70));
}

function renderChest(v, seed) {
  const skinKey = v.skin, S = SKINS[skinKey], acc = ACC[v.accent];
  if (!S || !acc) throw new Error('bad skin/accent for ' + v.id);
  const topH = 17 + v.rows * 18, W = 176, H = topH + 97;
  if (v.size[0] !== W || v.size[1] !== H) throw new Error('size mismatch for ' + v.id);
  const ctx = new Canvas(W, H);
  chassis(ctx, W, H, S, acc, seed, skinKey);
  R(ctx, 7, 14, 162, 1, acc); R(ctx, 7, 15, 162, 1, shade(acc, -50));
  drawDecor(ctx, v, S, acc, skinKey, topH);
  v.grid.forEach((row, r) => {
    for (let c = 0; c < 9; c++) {
      const ch = row[c], x = cx(c), y = cy(r);
      if (ch === '.') continue;
      if (ch === 'S') socket(ctx, x, y, S, 'norm', acc);
      else if (ch === 'H') socket(ctx, x, y, S, 'hot', acc);
      else if (RIM[ch]) socket(ctx, x, y, S, 'norm', acc, RIM[ch]);
      else if (ch === 'P') {
        socket(ctx, x, y, S, 'norm', acc);
        ctx.fillStyle = ACC.admin; for (let i = 0; i < 14; i += 2) { ctx.fillRect(x + 2 + i, y + 2, 1, 1); ctx.fillRect(x + 2 + i, y + 15, 1, 1); ctx.fillRect(x + 2, y + 2 + i, 1, 1); ctx.fillRect(x + 15, y + 2 + i, 1, 1); }
        drawPin(ctx, x + 1, y + 1, { r: shade(S.sock, 22), w: shade(S.sock, 30), d: shade(S.sock, 15) });
      } else throw new Error(`bad grid char '${ch}' in ${v.id}`);
    }
  });
  // tabtrack accent notches: drawn after sockets so they stay visible on the strip
  for (const d of v.decor) if (d.t === 'tabtrack') for (let c = d.c0 ?? 0; c <= (d.c1 ?? 8); c++) if (v.grid[d.r][c] !== '.') R(ctx, cx(c) + 6, cy(d.r) + 16, 6, 2, acc);
  playerInv(ctx, topH, S);
  return ctx;
}
function renderAnvil(v, seed) {
  const skinKey = v.skin, S = SKINS[skinKey], acc = ACC[v.accent];
  const W = 176, H = 166; const ctx = new Canvas(W, H);
  chassis(ctx, W, H, S, acc, seed, skinKey); R(ctx, 7, 14, 162, 1, acc); R(ctx, 7, 15, 162, 1, shade(acc, -50));
  const badge = skinKey === 'guide' ? 'INDEX' : 'TOWN';
  bevel(ctx, 10, 18, 42, 22, S.plate, S.plateHi, S.plateLo); txt(ctx, badge, 10 + (42 - tw(badge)) / 2 | 0, 22, S.ink);
  R(ctx, 14, 30, 34, 6, acc); R(ctx, 15, 31, 32, 4, shade(acc, -40));
  inset(ctx, 57, 18, 114, 20, S.bay, S.bayHi, S.bayLo); R(ctx, 58, 37, 112, 1, acc);
  // Transparent window over the vanilla rename field (sprite at 59,20, 110x16): the title glyph
  // is drawn after the EditBox, so anything opaque here would cover the text being typed.
  ctx.clearRect(59, 20, 110, 16);
  inset(ctx, 22, 42, 140, 26, S.bay, S.bayHi, S.bayLo);
  for (const [x, y] of [[26, 46], [75, 46], [133, 46]]) socket(ctx, x, y, S, 'norm', acc);
  ctx.fillStyle = S.bayInk; ctx.fillRect(52, 54, 10, 2); ctx.fillRect(56, 50, 2, 10);
  ctx.fillRect(100, 54, 22, 2); for (let i = 0; i < 5; i++) ctx.fillRect(122 + i, 50 + i, 1, 10 - 2 * i);
  txt(ctx, 'CONFIRM', 142 - tw('CONFIRM') / 2 | 0, 70, S.ink);
  inset(ctx, 6, 81, 164, 58, shade(S.base, -8), S.hi, S.lo); inset(ctx, 6, 139, 164, 22, shade(S.base, -8), S.hi, S.lo);
  for (let r = 0; r < 3; r++) for (let c = 0; c < 9; c++) inset(ctx, 7 + c * 18, 82 + r * 18, 18, 18, shade(S.base, -28), shade(S.base, 18), shade(S.base, -70));
  for (let c = 0; c < 9; c++) inset(ctx, 7 + c * 18, 140, 18, 18, shade(S.base, -28), shade(S.base, 18), shade(S.base, -70));
  return ctx;
}

// ---------- industrial bleed (out-of-bounds decor, crates) ----------
// style 'industrial_crate'; v.bleed = [left, top, right, bottom] px drawn outside the 176-wide window. The glyph is
// (176+l+r) x (H+t+b); ascent = 13 + t; title code shifts by -(origin + l) instead of -origin.
const IND = { pipe: '#5d636b', pipeHi: '#a3aab2', pipeLo: '#2b2f35', pipeMid: '#7b828b', flange: '#474c53', haz: '#e0a12a', hazDk: '#1d1f22', valve: '#b8352b', valveHi: '#e0584b', gaugeFace: '#e9e4d6', gaugeRim: '#2b2f35', needle: '#c0392b', skid: '#3a3f46', lampOff: '#3a2c14' };
function vpipe(c, x, y0, y1, w = 8) {
  R(c, x, y0, w, y1 - y0, IND.pipe); R(c, x, y0, 1, y1 - y0, IND.pipeLo); R(c, x + w - 1, y0, 1, y1 - y0, IND.pipeLo);
  R(c, x + 2, y0, 2, y1 - y0, IND.pipeHi); R(c, x + 4, y0, 1, y1 - y0, IND.pipeMid);
}
function hpipe(c, x0, x1, y, h = 8) {
  R(c, x0, y, x1 - x0, h, IND.pipe); R(c, x0, y, x1 - x0, 1, IND.pipeLo); R(c, x0, y + h - 1, x1 - x0, 1, IND.pipeLo);
  R(c, x0, y + 2, x1 - x0, 2, IND.pipeHi); R(c, x0, y + 4, x1 - x0, 1, IND.pipeMid);
}
function flangeV(c, x, y, w = 8) { R(c, x - 2, y, w + 4, 4, IND.flange); R(c, x - 2, y, w + 4, 1, IND.pipeHi); R(c, x - 2, y + 3, w + 4, 1, IND.pipeLo); R(c, x - 1, y + 1, 1, 1, IND.pipeHi); R(c, x + w, y + 1, 1, 1, IND.pipeHi); }
function flangeH(c, x, y, h = 8) { R(c, x, y - 2, 4, h + 4, IND.flange); R(c, x, y - 2, 1, h + 4, IND.pipeHi); R(c, x + 3, y - 2, 1, h + 4, IND.pipeLo); R(c, x + 1, y - 1, 1, 1, IND.pipeHi); R(c, x + 1, y + h, 1, 1, IND.pipeHi); }
function elbow(c, x, y) { // vertical pipe at x coming down, turning right at y (8x8 joint)
  R(c, x, y, 8, 8, IND.pipe); R(c, x, y, 1, 8, IND.pipeLo); R(c, x, y + 7, 8, 1, IND.pipeLo); R(c, x + 2, y, 2, 4, IND.pipeHi); R(c, x + 2, y + 2, 6, 2, IND.pipeHi);
}
function disc(c, cxp, cyp, r, col) { for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) if (i * i + j * j <= r * r + r) R(c, cxp + i, cyp + j, 1, 1, col); }
function ring(c, cxp, cyp, r, col) { for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) { const d = i * i + j * j; if (d <= r * r + r && d > (r - 1) * (r - 1) + (r - 1)) R(c, cxp + i, cyp + j, 1, 1, col); } }
function valve(c, cxp, cyp) { ring(c, cxp, cyp, 6, IND.valve); ring(c, cxp, cyp, 5, IND.valveHi); R(c, cxp - 5, cyp, 11, 1, IND.valve); R(c, cxp, cyp - 5, 1, 11, IND.valve); disc(c, cxp, cyp, 1, IND.pipeLo); }
function gauge(c, cxp, cyp, frac) {
  disc(c, cxp, cyp, 8, IND.gaugeRim); disc(c, cxp, cyp, 6, IND.gaugeFace);
  for (let k = 0; k <= 4; k++) { const a = Math.PI * (0.75 + k * 0.375); R(c, Math.round(cxp + Math.cos(a) * 5), Math.round(cyp + Math.sin(a) * 5), 1, 1, IND.gaugeRim); }
  R(c, cxp + 3, cyp + 3, 2, 2, IND.needle); // red zone
  const a = Math.PI * (0.75 + frac * 1.5); for (let i = 0; i <= 4; i++) R(c, Math.round(cxp + Math.cos(a) * i), Math.round(cyp + Math.sin(a) * i), 1, 1, IND.needle);
  R(c, cxp, cyp, 1, 1, IND.gaugeRim);
}
function hazard(c, x, y, w, h) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) R(c, x + i, y + j, 1, 1, (((i + j) >> 2) & 1) ? IND.hazDk : IND.haz); }
function blit(dst, src, ox, oy) {
  for (let y = 0; y < src.h; y++) for (let x = 0; x < src.w; x++) {
    const s = (y * src.w + x) * 4; if (src.data[s + 3] === 0) continue; const d = ((y + oy) * dst.w + x + ox) * 4;
    dst.data[d] = src.data[s]; dst.data[d + 1] = src.data[s + 1]; dst.data[d + 2] = src.data[s + 2]; dst.data[d + 3] = 255;
  }
}
function industrialCrate(v, win) {
  const S = SKINS[v.skin], acc = ACC[v.accent], tier = v.tier, rows = v.rows;
  const [L, T, Rr, B] = v.bleed, W = win.w + L + Rr, H = win.h + T + B;
  const topH = 17 + rows * 18;
  // --- in-window additions (window coords) ---
  // heavy riveted frame around the crate bay
  const bx = 5, by = 15, bw = 166, bh = rows * 18 + 4;
  R(win, bx, by, bw, 1, IND.hazDk); R(win, bx, by + bh - 1, bw, 1, IND.hazDk); R(win, bx, by, 1, bh, IND.hazDk); R(win, bx + bw - 1, by, 1, bh, IND.hazDk);
  // tier lamps in the header, right side (title text stays on the left)
  const lx = 168 - 6 * 6;
  for (let i = 0; i < 6; i++) { const x = lx + i * 6; R(win, x - 1, 4, 6, 7, IND.hazDk); R(win, x, 5, 4, 5, i < tier ? acc : IND.lampOff); if (i < tier) R(win, x, 5, 2, 1, '#ffe3a1'); }
  txt(win, 'T' + tier, lx - 12, 5, S.ink);
  // discharge chute in the "Inventory" gap, right of the label
  const gy = topH + 1; hazard(win, 62, gy + 2, 30, 7);
  R(win, 61, gy + 1, 32, 1, IND.hazDk); R(win, 61, gy + 9, 32, 1, IND.hazDk); R(win, 61, gy + 1, 1, 9, IND.hazDk); R(win, 92, gy + 1, 1, 9, IND.hazDk);
  txt(win, 'DISCHARGE', 98, gy + 3, S.ink); ctx_chev(win, 136, gy + 2, acc); ctx_chev(win, 146, gy + 2, acc); ctx_chev(win, 156, gy + 2, acc);
  // --- bleed canvas ---
  const out = new Canvas(W, H);
  // skids under the window
  for (const sx of [L + 14, L + win.w - 44]) { R(out, sx, T + win.h - 6, 30, 6 + B, IND.skid); R(out, sx, T + win.h - 6, 30, 1, IND.pipeHi); R(out, sx, T + win.h + B - 1, 30, 1, IND.pipeLo); for (let i = 3; i < 30; i += 8) R(out, sx + i, T + win.h + 1, 2, 2, IND.pipeLo); }
  // left feed pipe: from the top edge down to the bay mid-row, elbow into the window
  const midY = T + 17 + Math.floor(rows * 18 / 2) - 4;
  vpipe(out, 6, 0, midY); elbow(out, 6, midY); hpipe(out, 14, L + 4, midY); flangeH(out, L - 4, midY);
  for (let y = 10; y < midY - 10; y += 34) flangeV(out, 6, y);
  valve(out, 10, Math.min(midY - 14, T + 10));
  // right conduit + pressure gauge (needle tracks tier fill)
  vpipe(out, W - 13, T + 18, T + win.h - 12, 6); flangeV(out, W - 13, T + 18, 6); flangeV(out, W - 13, T + win.h - 16, 6);
  hpipe(out, L + win.w - 4, W - 13, T + 22, 5);
  R(out, W - 18, T + 34, 12, 3, IND.flange); gauge(out, W - 12, T + 46, (tier - 1) / 5);
  // hazard header bar above the window with a stencil tag
  const hx = L + 18, hw = win.w - 36; R(out, hx - 1, 0, hw + 2, T + 3, IND.hazDk); hazard(out, hx, 2, hw, T - 4);
  const tag = 'CRATE T' + tier + ' - ' + tier * 9 + ' SLOTS'; const tgw = tw(tag) + 10, tgx = L + Math.floor((win.w - tgw) / 2);
  R(out, tgx - 1, 1, tgw + 2, T - 2, IND.hazDk); bevel(out, tgx, 2, tgw, T - 4, S.plate, S.plateHi, S.plateLo); txt(out, tag, tgx + 5, 2 + Math.floor((T - 4 - 5) / 2), S.ink);
  // brackets bolting the header to the window
  for (const bxp of [hx + 6, hx + hw - 12]) { R(out, bxp, T - 2, 6, 6, IND.flange); R(out, bxp + 2, T, 2, 2, IND.pipeHi); }
  blit(out, win, L, T);
  // corner girder brackets overlapping the window corners
  for (const [x, y, fx, fy] of [[L - 4, T - 2, 1, 1], [L + win.w - 10, T - 2, -1, 1], [L - 4, T + win.h - 12, 1, -1], [L + win.w - 10, T + win.h - 12, -1, -1]]) {
    R(out, x, y, 14, 14, IND.skid); R(out, x + 1, y + 1, 12, 12, IND.flange);
    R(out, x + 1, y + 1, 12, 1, IND.pipeHi); R(out, x + 1, y + 1, 1, 12, IND.pipeHi);
    R(out, x + 3, y + 3, 2, 2, IND.pipeLo); R(out, x + 9, y + 9, 2, 2, IND.pipeLo); R(out, x + 3, y + 3, 1, 1, IND.pipeHi); R(out, x + 9, y + 9, 1, 1, IND.pipeHi);
  }
  return out;
}
function ctx_chev(c, x, y, col) { for (let j = 0; j < 4; j++) { R(c, x + j, y + j, 1, 2, col); R(c, x + 6 - j, y + j, 1, 2, col); } }


// ---------- guide rig (PlaneChase-style bleed in the guide's steel palette) ----------
const RIGC = { out: '#141619', metal: '#5d636b', hi: '#a3aab2', mid: '#7b828b', dk: '#2b2f35', dial: '#e9e4d6', smoke: '#a9adb2', smokeHi: '#ced1d4', smokeLo: '#7d8186' };
function rigPipe(c, pts) {
  const seg = pts.slice(1).map((p, i) => [pts[i], p]);
  for (const [[x0, y0], [x1, y1]] of seg) R(c, Math.min(x0, x1) - 3, Math.min(y0, y1) - 3, Math.abs(x1 - x0) + 6, Math.abs(y1 - y0) + 6, RIGC.out);
  for (const [[x0, y0], [x1, y1]] of seg) { const sh = [RIGC.hi, RIGC.mid, RIGC.metal, RIGC.dk]; sh.forEach((col, i) => { if (x0 === x1) R(c, x0 - 2 + i, Math.min(y0, y1) - 2, 1, Math.abs(y1 - y0) + 4, col); else R(c, Math.min(x0, x1) - 2, y0 - 2 + i, Math.abs(x1 - x0) + 4, 1, col); }); }
  for (const [x, y] of pts.slice(1, -1)) { R(c, x - 2, y - 2, 4, 4, RIGC.metal); R(c, x - 2, y - 2, 1, 1, RIGC.hi); R(c, x + 1, y + 1, 1, 1, RIGC.dk); }
}
function rigFlange(c, x, y) { R(c, x - 2, y - 5, 5, 10, RIGC.out); R(c, x - 1, y - 4, 3, 8, RIGC.mid); R(c, x - 1, y - 4, 1, 8, RIGC.hi); R(c, x, y - 3, 1, 1, RIGC.dk); R(c, x, y + 2, 1, 1, RIGC.dk); }
function rigCollar(c, cxp, y) { R(c, cxp - 4, y - 1, 8, 3, RIGC.out); R(c, cxp - 3, y, 6, 1, RIGC.hi); }
function rigRivet(c, x, y) { R(c, x, y, 1, 1, RIGC.hi); R(c, x + 1, y, 1, 1, RIGC.metal); R(c, x, y + 1, 1, 1, RIGC.metal); R(c, x + 1, y + 1, 1, 1, RIGC.dk); }
function rigBracket(c, x, y, fx, fy) {
  for (let py = 0; py < 11; py++) for (let px = 0; px < 11; px++) { if (!(px < 4 || py < 4)) continue; const gx = x + (fx ? 10 - px : px), gy = y + (fy ? 10 - py : py); const edge = px === 0 || py === 0 || (px === 3 && py >= 3) || (py === 3 && px >= 3) || px === 10 || py === 10; R(c, gx, gy, 1, 1, edge ? RIGC.out : ((px === 1 || py === 1) ? RIGC.hi : RIGC.metal)); }
  rigRivet(c, x + (fx ? 8 : 1), y + (fy ? 8 : 1));
}
function rigDisc(c, cxp, cyp, r, col) { for (let py = cyp - r - 1; py <= cyp + r + 1; py++) for (let px = cxp - r - 1; px <= cxp + r + 1; px++) if ((px - cxp) ** 2 + (py - cyp) ** 2 <= r * r + r * 0.6) R(c, px, py, 1, 1, col); }
function cDisc(c, cxf, cyf, r, col) { for (let py = Math.floor(cyf - r - 1); py <= cyf + r + 1; py++) for (let px = Math.floor(cxf - r - 1); px <= cxf + r + 1; px++) if ((px + 0.5 - cxf) ** 2 + (py + 0.5 - cyf) ** 2 <= r * r) R(c, px, py, 1, 1, col); }
function cRay(c, cxf, cyf, ang, len, col) { const a = (ang - 90) * Math.PI / 180; for (let t = 0; t <= len; t += 0.5) R(c, Math.floor(cxf + Math.cos(a) * t), Math.floor(cyf + Math.sin(a) * t), 1, 1, col); }
function gaugeRound(c, cxf, cyf, r, ang) { // steel bezel, cream dial, tick ring, red needle
  cDisc(c, cxf, cyf, r + 1, RIGC.out); cDisc(c, cxf, cyf, r, RIGC.mid); cDisc(c, cxf, cyf, r - 1.2, RIGC.dial);
  for (let t = -120; t <= 120; t += 40) { const a = (t - 90) * Math.PI / 180; R(c, Math.floor(cxf + Math.cos(a) * (r - 2.2)), Math.floor(cyf + Math.sin(a) * (r - 2.2)), 1, 1, RIGC.dk); }
  cRay(c, cxf, cyf, ang, r - 2.4, '#c0392b'); R(c, Math.floor(cxf - 0.5), Math.floor(cyf - 0.5), 2, 2, RIGC.out); R(c, Math.floor(cxf - r + 1), Math.floor(cyf - 2), 1, 1, RIGC.hi);
}
function gaugeZones(c, cxf, cyf, r, ang) { // annulus-based: dark outline, steel bezel, gapless green/amber/red arc, white needle, steel hub
  const ring = (r0, r1, colOf) => { for (let py = Math.floor(cyf - r1 - 1); py <= cyf + r1 + 1; py++) for (let px = Math.floor(cxf - r1 - 1); px <= cxf + r1 + 1; px++) { const dx = px + 0.5 - cxf, dy = py + 0.5 - cyf, d = Math.hypot(dx, dy); if (d > r0 && d <= r1) { const col = colOf(Math.atan2(dx, -dy) * 180 / Math.PI, dy); if (col) R(c, px, py, 1, 1, col); } } };
  ring(-1, r + 1, () => RIGC.out);
  ring(r - 1, r, (t, dy) => dy < 0 ? RIGC.hi : RIGC.mid);
  ring(-1, r - 1, () => '#1d2025');
  ring(r - 2.6, r - 1.4, t => t < -120 || t > 120 ? null : t < 20 ? '#4fcf72' : t < 75 ? '#e0a12a' : '#e2554a');
  const a = (ang - 90) * Math.PI / 180; for (let t = 0.5; t <= r - 2.8; t += 0.25) R(c, Math.floor(cxf + Math.cos(a) * t), Math.floor(cyf + Math.sin(a) * t), 1, 1, '#eef1f4');
  R(c, Math.floor(cxf) - 1, Math.floor(cyf) - 1, 2, 2, RIGC.hi); R(c, Math.floor(cxf) - 1, Math.floor(cyf) - 1, 1, 1, '#ffffff');
}
function rigGateValve(c, px, py) {
  // body straddles the vertical pipe (axis between px-1 and px); bolted flanges above/below; stem out left to a red T-handle
  R(c, px - 6, py - 5, 12, 11, RIGC.out); R(c, px - 5, py - 4, 10, 9, RIGC.mid); R(c, px - 5, py - 4, 10, 1, RIGC.hi); R(c, px - 5, py - 4, 1, 9, RIGC.hi); R(c, px + 4, py - 3, 1, 8, RIGC.dk); R(c, px - 4, py + 4, 9, 1, RIGC.dk);
  for (const [a, b] of [[-4, -3], [3, -3], [-4, 3], [3, 3]]) R(c, px + a, py + b, 1, 1, RIGC.dk);
  for (const yy of [py - 7, py + 6]) { R(c, px - 5, yy - 1, 10, 3, RIGC.out); R(c, px - 4, yy, 8, 1, RIGC.hi); }
  R(c, px - 10, py - 1, 4, 3, RIGC.out); R(c, px - 9, py, 3, 1, RIGC.hi);
  R(c, px - 13, py - 7, 4, 15, RIGC.out); R(c, px - 12, py - 6, 2, 13, '#c43b34'); R(c, px - 12, py - 6, 1, 13, '#e87a72'); R(c, px - 11, py + 5, 1, 2, '#7e221e'); R(c, px - 12, py - 1, 2, 3, '#7e221e');
}
function guideRig(v, win) {
  const S = SKINS[v.skin], acc = ACC[v.accent], [L, T, Rr, B] = v.bleed, W = win.w + L + Rr, H = win.h + T + B, topH = 17 + v.rows * 18;
  // LED strip, top-right inside the window
  const leds = v.leds ?? 4, n = 6, lx = 170 - n * 5;
  R(win, lx - 2, 4, n * 5 + 3, 7, RIGC.out); R(win, lx - 1, 5, n * 5 + 1, 5, RIGC.dk);
  for (let i = 0; i < n; i++) { R(win, lx + i * 5, 6, 4, 3, i < leds ? acc : shade(acc, -110)); if (i < leds) R(win, lx + i * 5, 6, 1, 1, '#ffe3a1'); }
  // inventory chute: hazard + chevrons right of the vanilla "Inventory" label
  if (!(v.decor || []).some(d => d.t === 'console')) { const iy = topH + 2; R(win, 103, iy, 20, 9, RIGC.out); hazard(win, 104, iy + 1, 18, 7);
  for (let i = 0; i < 3; i++) for (let d = 0; d < 3; d++) { R(win, 128 + i * 7 + d, iy + 2 + d, 1, 1, acc); R(win, 132 + i * 7 - d, iy + 2 + d, 1, 1, acc); } }
  const out = new Canvas(W, H);
  // skids
  for (const fx of [4, 150]) { R(out, L + fx, T + win.h, 22, 5, RIGC.out); R(out, L + fx + 1, T + win.h, 20, 4, RIGC.dk); for (let i = 0; i < 3; i++) R(out, L + fx + 4 + i * 5, T + win.h + 1, 1, 1, RIGC.hi); }
  // Guide rig plumbing (window coords). Left riser: bottom elbow into the wall, gate valve, tee into the wall, up to a
  // round dial capping the standpipe. Right: exhaust stack, and a zoned dial on a stub low on the wall.
  // Round parts are centred on the pipe axis (a 4px pipe at x spans x-2..x+1, axis at x).
  const X = x => L + x, Y = y => T + y;
  const px0 = -10, tee = 58, bot = win.h - 14, gTop = 14;
  rigPipe(out, [[X(-3), Y(bot)], [X(px0), Y(bot)], [X(px0), Y(gTop + 6)]]); rigFlange(out, X(-1), Y(bot));
  rigPipe(out, [[X(px0), Y(tee)], [X(-3), Y(tee)]]); rigFlange(out, X(-1), Y(tee));
  R(out, X(px0) - 4, Y(tee) - 4, 8, 8, RIGC.out); R(out, X(px0) - 3, Y(tee) - 3, 6, 6, RIGC.mid); R(out, X(px0) - 3, Y(tee) - 3, 6, 1, RIGC.hi);
  rigCollar(out, X(px0), Y(110)); rigCollar(out, X(px0), Y(190)); rigCollar(out, X(px0), Y(34));
  rigGateValve(out, X(px0), Y(152));
  gaugeRound(out, X(px0), Y(gTop), 7, v.needle ?? 50);
  const rxp = 189, ewall = 150, etop = -4;
  rigPipe(out, [[X(178), Y(ewall)], [X(rxp), Y(ewall)], [X(rxp), Y(etop)]]); rigFlange(out, X(176), Y(ewall));
  R(out, X(rxp) - 5, Y(etop) - 4, 10, 5, RIGC.out); R(out, X(rxp) - 4, Y(etop) - 3, 8, 1, RIGC.hi); R(out, X(rxp) - 4, Y(etop) - 2, 8, 2, RIGC.metal);
  rigCollar(out, X(rxp), Y(40)); rigCollar(out, X(rxp), Y(100));
  const puffs = [[rxp - 1, etop - 8, 3], [rxp - 4, etop - 14, 4], [rxp + 1, etop - 19, 3]];
  for (const [a, b, r] of puffs) rigDisc(out, X(a), Y(b), r + 1, RIGC.smokeLo);
  for (const [a, b, r] of puffs) rigDisc(out, X(a), Y(b), r, RIGC.smoke);
  for (const [a, b, r] of puffs) rigDisc(out, X(a) - 1, Y(b) - 1, Math.max(r - 2, 1), RIGC.smokeHi);
  const zy = 196; rigFlange(out, X(176), Y(zy)); gaugeZones(out, X(192), Y(zy), 7, 35);
  rigPipe(out, [[X(178), Y(zy)], [X(184), Y(zy)]]);
  // name plaque with hazard wings
  const name = v.plaque || 'GUIDE', tabW = tw(name) + 18, tabX = L + Math.floor((win.w - tabW) / 2);
  const pt = T - 16; R(out, tabX - 27, pt + 1, tabW + 54, 14, RIGC.out); hazard(out, tabX - 26, pt + 2, 24, 12); hazard(out, tabX + tabW + 2, pt + 2, 24, 12);
  R(out, tabX - 1, pt, tabW + 2, 17, RIGC.out); bevel(out, tabX, pt + 1, tabW, 15, S.plate, S.plateHi, S.lo); rigRivet(out, tabX + 2, pt + 3); rigRivet(out, tabX + tabW - 4, pt + 3);
  txt(out, name, tabX + 9, pt + 7, S.plateHi); txt(out, name, tabX + 9, pt + 6, S.ink);
  blit(out, win, L, T);
  for (const [bx, by, fx, fy] of [[-4, -4, false, false], [169, -4, true, false], [-4, win.h - 7, false, true], [169, win.h - 7, true, true]]) rigBracket(out, L + bx, T + by, fx, fy);
  return out;
}

// ---------- overlays ----------
function solid(w, h, col) { const c = new Canvas(w, h); R(c, 0, 0, w, h, col); return c; }
function digit(ch, col) { const c = new Canvas(3, 10); c.fillStyle = col; const g = F[ch]; for (let j = 0; j < 15; j++) if (g[j] === '1') c.fillRect(j % 3, ((j / 3) | 0) * 2, 1, 2); return c; }

// ---------- main ----------
const cp = s => parseInt(s.replace(/^U\+/, ''), 16);
const esc = n => '\\u' + n.toString(16).toUpperCase().padStart(4, '0');
const providers = []; const used = new Map(); const files = new Set();
function emit(file, canvas, codepoint, ascent, height) {
  if (used.has(codepoint)) throw new Error(`duplicate codepoint ${esc(codepoint)}: ${used.get(codepoint)} / ${file}`);
  used.set(codepoint, file);
  if (files.has(file)) throw new Error('duplicate file ' + file); files.add(file);
  fs.writeFileSync(path.join(texDir, file + '.png'), canvas.png());
  providers.push(`    {"type":"bitmap","file":"sovereignmc:gui/skins/${file}.png","ascent":${ascent},"height":${height},"chars":["${esc(codepoint)}"]}`);
}
fs.mkdirSync(texDir, { recursive: true });
fs.mkdirSync(path.dirname(fontFile), { recursive: true });

for (const v of spec.skins) {
  const seed = cp(v.codepoint);
  RIG_ACTIVE = v.style === 'guide_rig';
  const ctx = v.kind === 'anvil' ? renderAnvil(v, seed) : renderChest(v, seed);
  if (ctx.w !== v.size[0] || ctx.h !== v.size[1]) throw new Error('size mismatch ' + v.id);
  if (v.bleed && v.style !== 'industrial_crate' && v.style !== 'guide_rig') throw new Error('bleed needs style industrial_crate: ' + v.id);
  if (v.bleed && (176 + v.bleed[0] + v.bleed[2] > 256 || v.size[1] + v.bleed[1] + v.bleed[3] > 256)) throw new Error('glyph over the 256x256 font atlas cell: ' + v.id);
  const out = v.style === 'industrial_crate' ? industrialCrate(v, ctx) : v.style === 'guide_rig' ? guideRig(v, ctx) : ctx;
  emit(v.id, out, seed, 13 + (v.bleed ? v.bleed[1] : 0), out.h);
}
const ov = Object.fromEntries(spec.overlays.map(o => [o.id, o]));
const steelOn = SKINS.steel.lcdOn, guideOn = SKINS.guide.lcdOn;
emit('ov_seg_on', solid(3, 6, steelOn), cp(ov.seg_on.codepoint), ov.seg_on.ascent, 6);
emit('ov_lamp_on', solid(4, 4, steelOn), cp(ov.lamp_on.codepoint), ov.lamp_on.ascent, 4);
emit('ov_lamp_off', solid(4, 4, ov.lamp_off.colour), cp(ov.lamp_off.codepoint), ov.lamp_off.ascent, 4);
const DIG = ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '/', '%'], DIGN = ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'slash', 'percent'];
// industrial guide: 5x9 seven-segment page digits (0-9, '/'), a 1px blank spacer (advance 1) so each digit
// advances 7, and the lit-tab frame drawn over the active chapter tab
{
  const o = ov.digits_seg7_guide, base = cp(o.codepoints.split('..')[0]);
  ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '/'].forEach((ch, i) => { const c = new Canvas(5, 9); seg7(c, ch, 0, 0, SKINS.guide_ind.lcdOn); emit(`ov_seg7_${DIGN[i]}_guide`, c, base + i, o.ascent, 9); });
  emit('ov_seg7_gap_guide', new Canvas(1, 1), cp(ov.seg7_gap.codepoint), ov.seg7_gap.ascent, 1);
  const t = ov.tab_lit, f = new Canvas(18, 19), A = ACC.guide_ind;
  R(f, 0, 1, 18, 1, A); R(f, 0, 18, 18, 1, A); R(f, 0, 1, 1, 18, A); R(f, 17, 1, 1, 18, A); R(f, 6, 0, 6, 1, '#ffe3a1');
  emit('ov_tab_lit_guide', f, cp(t.codepoint), t.ascent, 19);
}
const bases = { row5: 0xE6D0, row3: 0xE6E0, row0: 0xE6F0, row5_guide: 0xE720 };
for (const set of ['row5', 'row3', 'row0', 'row5_guide']) {
  const o = ov['digits_' + set];
  if (cp(o.codepoints.split('..')[0]) !== bases[set]) throw new Error('digit base mismatch ' + set);
  DIG.forEach((ch, i) => emit(`ov_digit_${DIGN[i]}_${set}`, digit(ch, set === 'row0' || set === 'row5_guide' ? guideOn : steelOn), bases[set] + i, o.ascent, 10));
}

// ---------- emblems (copied from SovereignPlates logos) + guide item icons ----------
const plateDir = path.join(root, 'assets/sovereignmc/textures/font/plate');
const logos = {};
for (const g of spec.emblems.glyphs) {
  const src = decodePng(fs.readFileSync(path.join(plateDir, `struct_${g.family}.png`)));
  if (src.w !== 32 || src.h !== 48) throw new Error('unexpected plate size ' + g.family);
  const c = new Canvas(32, 32); c.data.set(src.data.subarray(0, 32 * 32 * 4)); logos[g.family] = c;
  emit(g.file, c, cp(g.codepoint), spec.emblems.ascent, spec.emblems.height);
}
const itemTex = path.join(root, 'assets/sovereignmc/textures/item/guide');
const itemMdl = path.join(root, 'assets/sovereignmc/models/item/guide');
const itemDef = path.join(root, 'assets/sovereignmc/items/guide');
for (const d of [itemTex, itemMdl, itemDef]) fs.mkdirSync(d, { recursive: true });
for (const fam of spec.item_icons.families) {
  const big = logos[fam]; if (!big) throw new Error('no emblem for ' + fam);
  const ic = new Canvas(16, 16);
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) { const k = (y * 2 * 32 + x * 2) * 4; ic.data.set(big.data.subarray(k, k + 4), (y * 16 + x) * 4); }
  fs.writeFileSync(path.join(itemTex, `struct_${fam}.png`), ic.png());
  fs.writeFileSync(path.join(itemMdl, `struct_${fam}.json`), JSON.stringify({ parent: 'minecraft:item/generated', textures: { layer0: `sovereignmc:item/guide/struct_${fam}` } }, null, 2) + '\n');
  fs.writeFileSync(path.join(itemDef, `struct_${fam}.json`), JSON.stringify({ model: { type: 'minecraft:model', model: `sovereignmc:item/guide/struct_${fam}` } }, null, 2) + '\n');
}

// ---------- control icons ----------
const uiTex = path.join(root, 'assets/sovereignmc/textures/item/ui');
const uiMdl = path.join(root, 'assets/sovereignmc/models/item/ui');
const uiDef = path.join(root, 'assets/sovereignmc/items/ui');
for (const d of [uiTex, uiMdl, uiDef]) fs.mkdirSync(d, { recursive: true });
const jw = (f, o) => fs.writeFileSync(f, JSON.stringify(o, null, 2) + '\n');
const modelRef = n => ({ type: 'minecraft:model', model: `sovereignmc:item/ui/${n}` });
function icon16(artSpec) { const c = new Canvas(16, 16); drawGrid(c, artOf(artSpec), 0, 0); return c; }
for (const [id, art, states] of CONTROLS) {
  const names = states ? states.map((_, i) => `${id}_${i}`) : [id];
  (states || [art]).forEach((a, i) => {
    fs.writeFileSync(path.join(uiTex, names[i] + '.png'), icon16(a).png());
    jw(path.join(uiMdl, names[i] + '.json'), { parent: 'minecraft:item/generated', textures: { layer0: `sovereignmc:item/ui/${names[i]}` } });
  });
  if (!states) jw(path.join(uiDef, id + '.json'), { model: modelRef(id) });
  else jw(path.join(uiDef, id + '.json'), { model: { type: 'minecraft:range_dispatch', property: 'minecraft:custom_model_data', index: 0, entries: names.slice(1).map((n, i) => ({ threshold: i + 1, model: modelRef(n) })), fallback: modelRef(names[0]) } });
}
fs.writeFileSync(fontFile, '{\n  "providers": [\n' + providers.join(',\n') + '\n  ]\n}\n');
console.log(`wrote ${files.size} textures and ${path.relative(root, fontFile)}`);
