import struct, zlib, io, sys, os, zipfile, math
import numpy as np
from PIL import Image, ImageDraw

REG = sys.argv[1]; JAR = sys.argv[2]; OUT = sys.argv[3]

# ---------- NBT ----------
def rnbt(b, p, t):
    if t == 1: return struct.unpack_from('>b', b, p)[0], p+1
    if t == 2: return struct.unpack_from('>h', b, p)[0], p+2
    if t == 3: return struct.unpack_from('>i', b, p)[0], p+4
    if t == 4: return struct.unpack_from('>q', b, p)[0], p+8
    if t == 5: return struct.unpack_from('>f', b, p)[0], p+4
    if t == 6: return struct.unpack_from('>d', b, p)[0], p+8
    if t == 7:
        n = struct.unpack_from('>i', b, p)[0]; return b[p+4:p+4+n], p+4+n
    if t == 8:
        n = struct.unpack_from('>H', b, p)[0]; return b[p+2:p+2+n].decode('utf8', 'replace'), p+2+n
    if t == 9:
        et = b[p]; n = struct.unpack_from('>i', b, p+1)[0]; p += 5; out = []
        for _ in range(n):
            v, p = rnbt(b, p, et); out.append(v)
        return out, p
    if t == 10:
        d = {}
        while True:
            tt = b[p]; p += 1
            if tt == 0: return d, p
            n = struct.unpack_from('>H', b, p)[0]; k = b[p+2:p+2+n].decode('utf8', 'replace'); p += 2+n
            d[k], p = rnbt(b, p, tt)
    if t == 11:
        n = struct.unpack_from('>i', b, p)[0]; return np.frombuffer(b, '>i4', n, p+4), p+4+4*n
    if t == 12:
        n = struct.unpack_from('>i', b, p)[0]; return np.frombuffer(b, '>i8', n, p+4), p+4+8*n
    raise ValueError(t)

def chunk(rx, rz, cx, cz):
    f = f'{REG}/r.{rx}.{rz}.mca'
    if not os.path.exists(f): return None
    with open(f, 'rb') as fh:
        i = (cx & 31) + (cz & 31) * 32
        fh.seek(i*4); e = fh.read(4); off = int.from_bytes(e[:3], 'big')
        if off == 0: return None
        fh.seek(off*4096); ln, ct = struct.unpack('>iB', fh.read(5)); data = fh.read(ln-1)
    data = zlib.decompress(data)
    return rnbt(data, 3 + struct.unpack_from('>H', data, 1)[0], 10)[0]

def section_blocks(sec):
    bs = sec.get('block_states')
    if not bs: return None
    pal = [p['Name'].split(':')[1] for p in bs['palette']]
    if 'data' not in bs: return np.full(4096, 0, np.int32), pal
    bits = max(4, (len(pal)-1).bit_length()); per = 64 // bits
    d = bs['data'].astype(np.uint64); mask = np.uint64((1 << bits) - 1)
    idx = np.zeros(len(d)*per, np.uint64)
    for j in range(per):
        idx[j::per] = (d >> np.uint64(j*bits)) & mask
    return idx[:4096].astype(np.int32), pal

def load_box(x0, x1, y0, y1, z0, z1):
    W, H, D = x1-x0+1, y1-y0+1, z1-z0+1
    vol = np.empty((H, D, W), object); vol[:] = 'air'
    for cx in range(x0 >> 4, (x1 >> 4)+1):
        for cz in range(z0 >> 4, (z1 >> 4)+1):
            c = chunk(cx >> 5, cz >> 5, cx, cz)
            if not c: continue
            for sec in c.get('sections', []):
                sy = sec['Y']
                if sy*16 > y1 or sy*16+15 < y0: continue
                r = section_blocks(sec)
                if r is None: continue
                idx, pal = r; arr = np.array(pal, object)[idx].reshape(16, 16, 16)  # y z x
                for ly in range(16):
                    y = sy*16+ly
                    if not (y0 <= y <= y1): continue
                    for lz in range(16):
                        z = cz*16+lz
                        if not (z0 <= z <= z1): continue
                        xs = cx*16; a = max(x0, xs); b = min(x1, xs+15)
                        if a > b: continue
                        vol[y-y0, z-z0, a-x0:b-x0+1] = arr[ly, lz, a-xs:b-xs+1]
    return vol

# ---------- colours ----------
jar = zipfile.ZipFile(JAR); names = set(jar.namelist())
cache = {}
def tex(n):
    p = f'assets/minecraft/textures/block/{n}.png'
    if p not in names: return None
    im = Image.open(io.BytesIO(jar.read(p))).convert('RGBA'); a = np.asarray(im, float)[:16]
    m = a[..., 3] > 30
    if not m.any(): return None
    return a[..., :3][m].mean(0)
TINT = {'grass_block': (0.55, 0.74, 0.36), 'leaves': (0.38, 0.62, 0.25), 'water': (0.25, 0.45, 0.85), 'vine': (0.4, 0.6, 0.25), 'short_grass': (0.5, 0.72, 0.33), 'fern': (0.5, 0.72, 0.33), 'lily_pad': (0.3, 0.6, 0.25)}
def color(n, top):
    k = (n, top)
    if k in cache: return cache[k]
    base = n
    for suf in ['_stairs', '_slab', '_wall', '_fence_gate', '_fence', '_pressure_plate', '_button', '_trapdoor', '_door', '_pane', '_carpet', '_wall_hanging_sign', '_hanging_sign', '_wall_sign', '_sign', '_wall_fan', '_fan', '_wall_banner', '_banner']:
        if base.endswith(suf): base = base[:-len(suf)]; break
    cands = []
    if top: cands += [base+'_top', base+'_block_top']
    cands += [base, base+'_side', base+'_block', base+'s', base+'_planks', base.replace('_wood', '_log'), base.replace('_brick', '_bricks'), base.replace('_tile', '_tiles'), base+'_front', base+'_still']
    if base.endswith('_carpet') or n.endswith('_carpet'): cands.insert(0, n.replace('_carpet', '_wool'))
    if base in ('smooth_stone',): cands.insert(0, 'smooth_stone')
    if base.startswith('smooth_') : cands += [base[7:] + '_top', base[7:]]
    c = None
    for cc in cands:
        c = tex(cc)
        if c is not None: break
    if c is None: c = np.array([128, 128, 128.])
    for t, m in TINT.items():
        if t in n: c = c * np.array(m) * 1.6; break
    if 'water' in n: c = np.array([52, 92, 190.])
    c = np.clip(c, 0, 255); cache[k] = c; return c

SKIP = {'air', 'cave_air', 'void_air', 'barrier', 'light', 'structure_void'}
THIN = ('torch', 'button', 'sign', 'banner', 'flower_pot', 'rail', 'redstone_wire', 'tripwire', 'lever', 'ladder', 'short_grass', 'fern', 'dead_bush', 'head', 'skull')

def render(name, x0, x1, y0, y1, z0, z1, rot, S=6):
    vol = load_box(x0, x1, y0, y1, z0, z1)
    # rotate around y so the view is pleasing: rot quarter turns over (z,x)
    vol = np.rot90(vol, rot, axes=(1, 2))
    H, D, W = vol.shape
    solid = np.vectorize(lambda s: s not in SKIP and not any(t in s for t in THIN))(vol)
    print(name, 'solid blocks', solid.sum(), vol.shape)
    # iso projection: screen x = (x - z)*S, screen y = (x + z)*S/2 - y*S
    w = (W + D) * S + 4; h = (W + D) * S // 2 + H * S + 4
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); dr = ImageDraw.Draw(img)
    ox = D * S + 2; oy = H * S + 2
    def P(x, y, z): return (ox + (x - z) * S, oy + (x + z) * S / 2 - y * S)
    for y in range(H):
        for s in range(W + D - 1):
            for x in range(max(0, s - D + 1), min(W, s + 1)):
                z = s - x
                if not solid[y, z, x]: continue
                n = vol[y, z, x]
                up = y+1 >= H or not solid[y+1, z, x]
                ex = x+1 >= W or not solid[y, z, x+1]
                ez = z+1 >= D or not solid[y, z+1, x]
                if not (up or ex or ez): continue
                ct = color(n, True); cs = color(n, False)
                fog = 0.82 + 0.18 * (y / max(1, H-1))
                if up:
                    dr.polygon([P(x, y+1, z), P(x+1, y+1, z), P(x+1, y+1, z+1), P(x, y+1, z+1)], fill=tuple(int(v) for v in np.clip(ct * fog * 1.06, 0, 255)) + (255,))
                if ex:
                    dr.polygon([P(x+1, y+1, z), P(x+1, y+1, z+1), P(x+1, y, z+1), P(x+1, y, z)], fill=tuple(int(v) for v in cs * fog * 0.80) + (255,))
                if ez:
                    dr.polygon([P(x, y+1, z+1), P(x+1, y+1, z+1), P(x+1, y, z+1), P(x, y, z+1)], fill=tuple(int(v) for v in cs * fog * 0.62) + (255,))
    bb = img.getbbox(); img = img.crop(bb)
    img.save(f'{OUT}/{name}.png')
    # top-down too
    top = np.zeros((D, W, 3)); hm = np.zeros((D, W))
    for z in range(D):
        for x in range(W):
            col = np.nonzero(solid[:, z, x])[0]
            if len(col):
                y = col[-1]; top[z, x] = color(vol[y, z, x], True); hm[z, x] = y
    gz, gx = np.gradient(hm); shade = np.clip(1 + (gx + gz) * -0.08, 0.6, 1.3)[..., None]
    t = Image.fromarray(np.clip(top * shade * (0.75 + 0.25 * hm[..., None] / max(1, hm.max())), 0, 255).astype(np.uint8))
    t.resize((W*4, D*4), Image.NEAREST).save(f'{OUT}/{name}_top.png')

A = {
 'corals': (-249, -149, 116, 170, -13, 87),
 'siege': (-370, -327, 96, 125, 303, 367),
 'fort_vengeance': (-95, 9, 214, 277, 406, 497),
 'town': (404, 703, 224, 263, 225, 324),
 'trench': (404, 503, 224, 239, 400, 499),
}
for n in sys.argv[4:]:
    x0, x1, y0, y1, z0, z1 = A[n]
    render(n, x0, x1, y0, y1, z0, z1, rot=1)
