#!/usr/bin/env python3
"""
generate_town.py - procedurally builds the `drone_town` Gazebo (Harmonic) world.

Outputs (relative to this file):
  models/<name>/{model.sdf, model.config, meshes/*.obj|mtl|jpg}   buildings, trees, cars, ...
  models/terrain/{heightmap.png, grass.jpg, dirt.jpg, *_normal.png}
  worlds/drone_town.sdf
  preview/*.png   (quick painter's-algorithm previews, no Gazebo needed)

Everything is Z-up, metres. OBJ is used on purpose: it is Z-up by convention,
so there is no Y-up/Z-up ambiguity when Gazebo loads it.

Re-run with a different --seed for a different tree/terrain/vehicle layout.
"""
import os, math, random, argparse, shutil, tempfile
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(ROOT, "models")
WORLDS = os.path.join(ROOT, "worlds")
PREVIEW = os.path.join(ROOT, "preview")

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=7)
ARGS = ap.parse_args()
rng = np.random.default_rng(ARGS.seed)
random.seed(ARGS.seed)

PAD_H = 0.15      # sidewalk / yard height above road level
FH = 3.2          # storey height
GH = 4.0          # shop-front ground storey height
TW = 4.0          # facade texture tile width (m)

# =====================================================================
# Textures (procedural, tileable-ish, saved as JPEG next to each mesh)
# =====================================================================
TEX = {}


def tile_noise(w, h, scale, amp):
    assert w % scale == 0 and h % scale == 0, (w, h, scale)
    cw, ch = w // scale, h // scale
    g = rng.normal(0, 1, (ch, cw)).astype(np.float32)
    p = np.pad(g, 2, mode="wrap")
    big = np.array(Image.fromarray(p, "F").resize((p.shape[1] * scale, p.shape[0] * scale), Image.BICUBIC))
    return big[2 * scale:2 * scale + h, 2 * scale:2 * scale + w] * amp


def mk(w, h, color, grain=6, blots=((64, 7), (16, 5))):
    a = np.zeros((h, w, 3), np.float32) + np.array(color, np.float32)
    a += rng.normal(0, grain, (h, w, 1)).astype(np.float32)
    for sc, am in blots:
        a += tile_noise(w, h, sc, am)[..., None]
    return a


def img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def darker(c, f=0.8):
    return tuple(int(v * f) for v in c)


def jitter(c, j):
    return tuple(int(np.clip(v + j, 0, 255)) for v in c)


def plaster(w, h, color):
    return img(mk(w, h, color, grain=4, blots=((32, 5), (16, 3))))


def brick_bg(w, h, color):
    im = Image.new("RGB", (w, h), (186, 181, 170))
    d = ImageDraw.Draw(im)
    bh, bw = 16, 64
    for r in range(h // bh):
        off = 32 if r % 2 else 0
        for c in range(-1, w // bw + 1):
            x = c * bw + off
            d.rectangle([x + 1, r * bh + 1, x + bw - 2, r * bh + bh - 2], fill=jitter(color, random.randint(-14, 14)))
    return im


def draw_window(d, cx, y0, ww=190, wh=200, frame=(236, 236, 232), sill=(205, 203, 195)):
    x0, x1, y1 = cx - ww // 2, cx + ww // 2, y0 + wh
    d.rectangle([x0 - 16, y1 + 2, x1 + 16, y1 + 16], fill=sill)
    d.rectangle([x0 - 9, y0 - 9, x1 + 9, y1 + 9], fill=frame)
    for yy in range(y0, y1):
        t = (yy - y0) / wh
        d.line([(x0, yy), (x1, yy)], fill=(int(135 - 90 * t), int(165 - 100 * t), int(190 - 100 * t)))
    d.polygon([(x0 + 12, y0 + 2), (x0 + 50, y0 + 2), (x0 + 14, y0 + wh // 2), (x0 + 2, y0 + wh // 2)], fill=(165, 195, 218))
    d.rectangle([x0 + ww // 2 - 3, y0, x0 + ww // 2 + 3, y1], fill=frame)
    d.rectangle([x0, y0 + wh // 2 - 3, x1, y0 + wh // 2 + 3], fill=frame)


def facade_tile(name, wall, brick=False, w=512, h=416):
    im = brick_bg(w, h, wall) if brick else plaster(w, h, wall)
    d = ImageDraw.Draw(im)
    draw_window(d, w // 2, 70)
    d.rectangle([0, h - 5, w, h], fill=darker(wall, 0.85))
    TEX[name] = im


def plain_tile(name, wall, brick=False, w=512, h=512):
    TEX[name] = brick_bg(w, h, wall) if brick else plaster(w, h, wall)


def house_front(name, wall, door, brick=False, w=1024, h=416):
    im = brick_bg(w, h, wall) if brick else plaster(w, h, wall)
    d = ImageDraw.Draw(im)
    draw_window(d, 256, 70)
    draw_window(d, 768, 70)
    dx0, dx1, dy0 = 448, 576, h - 280
    d.rectangle([dx0 - 10, dy0 - 10, dx1 + 10, h], fill=(236, 236, 232))
    d.rectangle([dx0, dy0, dx1, h], fill=door)
    d.rectangle([dx0 + 14, dy0 + 14, dx1 - 14, dy0 + 120], fill=darker(door, 0.82))
    d.rectangle([dx0 + 14, dy0 + 140, dx1 - 14, h - 14], fill=darker(door, 0.82))
    d.ellipse([dx1 - 30, dy0 + 130, dx1 - 18, dy0 + 142], fill=(200, 175, 80))
    d.rectangle([dx0 - 26, h - 10, dx1 + 26, h], fill=(160, 158, 152))
    TEX[name] = im


def shopfront(name, a1, a2, wall=(192, 182, 166), w=512, h=512):
    im = plaster(w, h, wall)
    d = ImageDraw.Draw(im)
    for i in range(w // 32):
        col = a1 if i % 2 == 0 else a2
        d.rectangle([i * 32, 24, i * 32 + 31, 100], fill=col)
        d.pieslice([i * 32, 76, i * 32 + 31, 124], 0, 180, fill=col)
    d.rectangle([0, 18, w, 26], fill=(60, 60, 60))
    gx0, gx1, gy0, gy1 = 40, 472, 140, 420
    d.rectangle([gx0 - 10, gy0 - 10, gx1 + 10, gy1 + 10], fill=(55, 55, 60))
    for yy in range(gy0, gy1):
        t = (yy - gy0) / (gy1 - gy0)
        d.line([(gx0, yy), (gx1, yy)], fill=(int(155 - 95 * t), int(180 - 100 * t), int(200 - 100 * t)))
    d.rectangle([gx0, 330, gx1, 372], fill=(88, 72, 60))          # shelves hint
    for k in (1, 2):
        xx = gx0 + (gx1 - gx0) * k // 3
        d.rectangle([xx - 4, gy0, xx + 4, gy1], fill=(55, 55, 60))
    d.rectangle([0, 432, w, h], fill=darker(wall, 0.7))
    TEX[name] = im


def roof_tile(name, color):
    im = Image.new("RGB", (512, 512), darker(color, 0.5))
    d = ImageDraw.Draw(im)
    for r in range(16):
        off = 32 if r % 2 else 0
        for c in range(-1, 9):
            x = c * 64 + off
            col = jitter(color, random.randint(-12, 12))
            d.rectangle([x + 1, r * 32, x + 62, r * 32 + 29], fill=col)
            d.rectangle([x + 1, r * 32 + 24, x + 62, r * 32 + 29], fill=darker(col, 0.78))
    TEX[name] = im


def corrugated(name, color, period=16, w=512, h=512):
    a = mk(w, h, color, grain=3, blots=((64, 5), (16, 3)))
    x = np.arange(w)[None, :, None]
    a *= (1 + 0.10 * np.sin(2 * np.pi * x / period)).astype(np.float32)
    a *= (1 + rng.normal(0, 0.02, (1, w, 1))).astype(np.float32)
    TEX[name] = img(a)


def rollup(name, color, w=512, h=576):
    a = mk(w, h, color, grain=3, blots=((64, 4), (32, 3)))
    im = img(a)
    d = ImageDraw.Draw(im)
    for y in range(0, h, 24):
        d.rectangle([0, y, w, y + 3], fill=darker(color, 0.65))
        d.rectangle([0, y + 4, w, y + 7], fill=jitter(color, 14))
    d.rectangle([0, 0, w - 1, h - 1], outline=(60, 60, 64), width=10)
    d.rectangle([w // 2 - 30, h - 70, w // 2 + 30, h - 58], fill=(40, 40, 40))
    TEX[name] = im


def ribbon(name, w=512, h=192):
    im = Image.new("RGB", (w, h), (50, 55, 60))
    d = ImageDraw.Draw(im)
    for yy in range(12, h - 12):
        t = (yy - 12) / (h - 24)
        d.line([(0, yy), (w, yy)], fill=(int(140 - 80 * t), int(170 - 90 * t), int(195 - 90 * t)))
    for x in range(0, w, 128):
        d.rectangle([x, 0, x + 6, h], fill=(50, 55, 60))
    d.rectangle([0, 0, w, 12], fill=(50, 55, 60))
    d.rectangle([0, h - 12, w, h], fill=(50, 55, 60))
    TEX[name] = im


def container_side(name, color, w=512, h=256):
    a = mk(w, h, color, grain=4, blots=((32, 7), (16, 5)))
    x = np.arange(w)[None, :, None]
    a *= (1 + 0.16 * np.sin(2 * np.pi * x / 17.0)).astype(np.float32)
    im = img(a)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, 10], fill=darker(color, 0.7))
    d.rectangle([0, h - 10, w, h], fill=darker(color, 0.7))
    TEX[name] = im


def container_end(name, color, w=256, h=256):
    a = mk(w, h, color, grain=4, blots=((32, 6), (16, 4)))
    x = np.arange(w)[None, :, None]
    a *= (1 + 0.12 * np.sin(2 * np.pi * x / 14.0)).astype(np.float32)
    im = img(a)
    d = ImageDraw.Draw(im)
    for xx in (w // 2 - 2, w // 2 + 2):
        d.rectangle([xx - 1, 12, xx + 1, h - 12], fill=darker(color, 0.6))
    for xx in (w // 4, 3 * w // 4):
        d.rectangle([xx - 3, 16, xx + 3, h - 16], fill=(120, 120, 120))
    d.rectangle([0, 0, w - 1, h - 1], outline=darker(color, 0.6), width=8)
    TEX[name] = im


def build_common_textures():
    a = mk(512, 512, (52, 52, 56), grain=8, blots=((64, 6), (16, 4)))
    sp = rng.random((512, 512)) > 0.996
    a[sp] += 55
    TEX["asphalt"] = img(a)
    c = mk(512, 512, (152, 150, 144), grain=6, blots=((64, 6), (16, 4)))
    c[254:258, :, :] *= 0.8
    c[:, 254:258, :] *= 0.8
    TEX["concrete"] = img(c)
    c2 = mk(512, 512, (120, 120, 117), grain=6, blots=((64, 6), (16, 4)))
    c2[254:258, :, :] *= 0.8
    c2[:, 254:258, :] *= 0.8
    TEX["concrete_dark"] = img(c2)
    TEX["grass"] = img(mk(512, 512, (70, 108, 44), grain=16, blots=((128, 14), (32, 10), (8, 6))))
    TEX["gravel_roof"] = img(mk(512, 512, (108, 106, 102), grain=16, blots=((64, 8), (16, 6))))
    TEX["bark"] = img(mk(256, 256, (84, 64, 48), grain=12, blots=((32, 8), (8, 6))) * (1 + 0.12 * np.sin(np.arange(256)[None, :, None] / 3.0)))
    TEX["leaf_a"] = img(mk(512, 512, (56, 104, 36), grain=18, blots=((64, 14), (16, 10), (4, 6))))
    TEX["leaf_b"] = img(mk(512, 512, (82, 120, 40), grain=18, blots=((64, 14), (16, 10), (4, 6))))
    TEX["leaf_pine"] = img(mk(512, 512, (28, 64, 38), grain=14, blots=((64, 10), (16, 8), (4, 5))))
    TEX["brick_plain"] = brick_bg(512, 512, (150, 70, 52))


# =====================================================================
# Tiny OBJ mesh writer
# =====================================================================
class Mesh:
    def __init__(self, name):
        self.name = name
        self.v, self.vt, self.vn = [], [], []
        self.f = {}
        self.mats = {}

    def mat(self, name, tex=None, kd=(0.8, 0.8, 0.8)):
        self.mats[name] = dict(tex=tex, kd=kd)
        return name

    def poly(self, mat, pts, uvs, nrm=None):
        pts = [np.array(p, float) for p in pts]
        if nrm is None:
            n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
            L = np.linalg.norm(n)
            n = n / L if L > 1e-9 else np.array([0, 0, 1.0])
            nrm = [n] * len(pts)
        idx = []
        for p, uv, n in zip(pts, uvs, nrm):
            self.v.append(p)
            self.vt.append(uv)
            self.vn.append(np.array(n, float))
            idx.append(len(self.v))
        self.f.setdefault(mat, []).append(idx)

    def tris(self):
        for mat, faces in self.f.items():
            for idx in faces:
                for k in range(1, len(idx) - 1):
                    yield mat, self.v[idx[0] - 1], self.v[idx[k] - 1], self.v[idx[k + 1] - 1]

    def write(self, outdir):
        os.makedirs(outdir, exist_ok=True)
        L = [f"mtllib {self.name}.mtl", f"o {self.name}"]
        L += ["v %.4f %.4f %.4f" % tuple(p) for p in self.v]
        L += ["vt %.4f %.4f" % tuple(t) for t in self.vt]
        L += ["vn %.4f %.4f %.4f" % tuple(n) for n in self.vn]
        for mat, faces in self.f.items():
            L.append(f"usemtl {mat}")
            for idx in faces:
                for k in range(1, len(idx) - 1):
                    tri = [idx[0], idx[k], idx[k + 1]]
                    L.append("f " + " ".join(f"{i}/{i}/{i}" for i in tri))
        with open(os.path.join(outdir, self.name + ".obj"), "w") as fh:
            fh.write("\n".join(L) + "\n")
        M = []
        for mat in self.f:
            info = self.mats[mat]
            kd = (1, 1, 1) if info["tex"] else info["kd"]
            M += [f"newmtl {mat}", "Ka %.3f %.3f %.3f" % tuple(kd), "Kd %.3f %.3f %.3f" % tuple(kd),
                  "Ks 0.040 0.040 0.040", "Ns 8", "d 1", "illum 2"]
            if info["tex"]:
                M.append(f"map_Kd {info['tex']}.jpg")
                TEX[info["tex"]].convert("RGB").save(os.path.join(outdir, info["tex"] + ".jpg"), quality=88)
            M.append("")
        with open(os.path.join(outdir, self.name + ".mtl"), "w") as fh:
            fh.write("\n".join(M))


# ---------------- geometry helpers ----------------
def fp(w, d):
    """Footprint corners, CCW from above. Edges: 0=-Y(back) 1=+X 2=+Y(front) 3=-X"""
    return [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]


def wall(m, A, B, z0, z1, mat, tw, th, v0=0.0):
    A, B = np.array(A, float), np.array(B, float)
    L = float(np.linalg.norm(B - A))
    u1, v1 = L / tw, v0 + (z1 - z0) / th
    m.poly(mat, [(A[0], A[1], z0), (B[0], B[1], z0), (B[0], B[1], z1), (A[0], A[1], z1)],
           [(0, v0), (u1, v0), (u1, v1), (0, v1)])


def top_quad(m, mat, x0, y0, x1, y1, z, tile):
    m.poly(mat, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)],
           [(x0 / tile, y0 / tile), (x1 / tile, y0 / tile), (x1 / tile, y1 / tile), (x0 / tile, y1 / tile)])


def add_box(m, cx, cy, z0, sx, sy, sz, mat, tile=2.0, top=None):
    x0, x1, y0, y1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        wall(m, c[i], c[(i + 1) % 4], z0, z0 + sz, mat, tile, tile)
    top_quad(m, top or mat, x0, y0, x1, y1, z0 + sz, tile)


def add_cyl(m, center, r0, h, mat, r1=None, n=12, R=None, cap_top=True, cap_bot=False, tile=1.0):
    r1 = r0 if r1 is None else r1
    R = np.eye(3) if R is None else np.array(R, float)
    c = np.array(center, float)
    T = lambda p: c + R @ np.array(p, float)
    N = lambda v: R @ np.array(v, float)
    slope = (r0 - r1) / h
    for i in range(n):
        a0, a1 = 2 * np.pi * i / n, 2 * np.pi * (i + 1) / n
        p = [(r0 * np.cos(a0), r0 * np.sin(a0), 0), (r0 * np.cos(a1), r0 * np.sin(a1), 0),
             (r1 * np.cos(a1), r1 * np.sin(a1), h), (r1 * np.cos(a0), r1 * np.sin(a0), h)]
        nrm = []
        for a in (a0, a1, a1, a0):
            v = np.array([np.cos(a), np.sin(a), slope])
            nrm.append(N(v / np.linalg.norm(v)))
        u0, u1 = i / n * 2 * np.pi * r0 / tile, (i + 1) / n * 2 * np.pi * r0 / tile
        m.poly(mat, [T(q) for q in p], [(u0, 0), (u1, 0), (u1, h / tile), (u0, h / tile)], nrm)
    ang = [2 * np.pi * i / n for i in range(n)]
    uv = [(0.5 + 0.5 * np.cos(a), 0.5 + 0.5 * np.sin(a)) for a in ang]
    if cap_top and r1 > 0:
        m.poly(mat, [T((r1 * np.cos(a), r1 * np.sin(a), h)) for a in ang], uv, [N((0, 0, 1))] * n)
    if cap_bot:
        m.poly(mat, [T((r0 * np.cos(a), r0 * np.sin(a), 0)) for a in ang[::-1]], uv[::-1], [N((0, 0, -1))] * n)


def icosphere(sub):
    t = (1 + 5 ** 0.5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    V = [np.array(v, float) / np.linalg.norm(v) for v in V]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    for _ in range(sub):
        cache, NF = {}, []

        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                p = (V[a] + V[b]) / 2
                V.append(p / np.linalg.norm(p))
                cache[k] = len(V) - 1
            return cache[k]
        for a, b, c in F:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            NF += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = NF
    return np.array(V), F


def add_blob(m, center, radii, mat, sub=2, noise=0.2, uvscale=0.3):
    V, F = icosphere(sub)
    V = V * (1 + noise * rng.uniform(-1, 1, len(V))[:, None])
    V = V * np.array(radii) + np.array(center)
    N = np.zeros_like(V)
    for f in F:
        n = np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])
        N[list(f)] += n
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    for f in F:
        m.poly(mat, [V[i] for i in f], [(V[i][0] * uvscale, V[i][2] * uvscale) for i in f], [N[i] for i in f])


def gable_roof(m, span, length, H, slope, ov, mat, tile, axis):
    hs = span / 2
    rise = hs * slope
    xe, yy = hs + ov, length / 2 + ov
    ze, zr = H - ov * slope, H + rise
    sw = axis == "x"

    def quad(pts, uv):
        P = [((y, x, z) if sw else (x, y, z)) for x, y, z in pts]
        if sw:
            P, uv = P[::-1], uv[::-1]
        m.poly(mat, P, uv)
    sl = math.hypot(xe, zr - ze)
    Ly = 2 * yy
    uv = [(0, 0), (Ly / tile, 0), (Ly / tile, sl / tile), (0, sl / tile)]
    quad([(xe, -yy, ze), (xe, yy, ze), (0, yy, zr), (0, -yy, zr)], uv)
    quad([(-xe, yy, ze), (-xe, -yy, ze), (0, -yy, zr), (0, yy, zr)], uv)
    return rise


def gable_ends(m, span, length, H, rise, mat, tile, axis):
    hs, hl = span / 2, length / 2
    sw = axis == "x"
    uv = [(0, 0), (span / tile, 0), (span / (2 * tile), rise / tile)]
    for pts in ([(hs, hl, H), (-hs, hl, H), (0, hl, H + rise)], [(-hs, -hl, H), (hs, -hl, H), (0, -hl, H + rise)]):
        P = [((y, x, z) if sw else (x, y, z)) for x, y, z in pts]
        u = uv
        if sw:
            P, u = P[::-1], uv[::-1]
        m.poly(mat, P, u)


# =====================================================================
# Model registry + SDF writer
# =====================================================================
REG = {}


def write_model(name, mesh, cols):
    d = os.path.join(MODELS, name)
    os.makedirs(os.path.join(d, "meshes"), exist_ok=True)
    mesh.write(os.path.join(d, "meshes"))
    col = ""
    for i, (kind, pos, size) in enumerate(cols):
        if kind == "box":
            g = f"<box><size>{size[0]:.3f} {size[1]:.3f} {size[2]:.3f}</size></box>"
        elif kind == "cyl":
            g = f"<cylinder><radius>{size[0]:.3f}</radius><length>{size[1]:.3f}</length></cylinder>"
        else:
            g = f"<sphere><radius>{size[0]:.3f}</radius></sphere>"
        col += (f'      <collision name="c{i}">\n        <pose>{pos[0]:.3f} {pos[1]:.3f} {pos[2]:.3f} 0 0 0</pose>\n'
                f'        <geometry>{g}</geometry>\n      </collision>\n')
    sdf = f'''<?xml version="1.0"?>
<sdf version="1.9">
  <model name="{name}">
    <static>true</static>
    <link name="link">
      <visual name="visual">
        <geometry><mesh><uri>model://{name}/meshes/{name}.obj</uri></mesh></geometry>
      </visual>
{col}    </link>
  </model>
</sdf>
'''
    with open(os.path.join(d, "model.sdf"), "w") as fh:
        fh.write(sdf)
    with open(os.path.join(d, "model.config"), "w") as fh:
        fh.write(f'<?xml version="1.0"?>\n<model>\n  <name>{name}</name>\n  <version>1.0</version>\n'
                 f'  <sdf version="1.9">model.sdf</sdf>\n  <description>drone_town: {name}</description>\n</model>\n')
    REG[name] = mesh


# =====================================================================
# Model builders
# =====================================================================
def build_house(name, floors, wall_c, roof_c, door_c, brick=False, chimney=False):
    w, d = 8.0, 12.0
    H = FH * floors
    m = Mesh(name)
    ft, pl, fr, rf = f"{name}_facade", f"{name}_plain", f"{name}_front", f"{name}_roof"
    facade_tile(ft, wall_c, brick)
    plain_tile(pl, wall_c, brick)
    house_front(fr, wall_c, door_c, brick)
    roof_tile(rf, roof_c)
    for t in (ft, pl, fr, rf):
        m.mat(t, tex=t)
    m.mat("brick_plain", tex="brick_plain")
    c = fp(w, d)
    for i in range(4):
        A, B = c[i], c[(i + 1) % 4]
        if i == 2:
            wall(m, A, B, 0, FH, fr, w, FH)
            if floors > 1:
                wall(m, A, B, FH, H, ft, TW, FH)
        else:
            wall(m, A, B, 0, H, ft, TW, FH)
    rise = gable_roof(m, w, d, H, 0.577, 0.5, rf, 2.0, "y")
    gable_ends(m, w, d, H, rise, pl, TW, "y")
    if chimney:
        add_box(m, 1.8, -2.5, H + 0.2, 0.7, 0.7, rise + 1.0, "brick_plain", tile=1.0)
    write_model(name, m, [("box", (0, 0, H / 2), (w, d, H)), ("box", (0, 0, H + rise * 0.35), (w * 0.7, d, rise * 0.7))])


def build_block(name, w, d, floors, wall_c, awn=None, brick=False):
    m = Mesh(name)
    ft = f"{name}_facade"
    facade_tile(ft, wall_c, brick)
    m.mat(ft, tex=ft)
    sf = None
    if awn:
        sf = f"{name}_shop"
        shopfront(sf, awn[0], awn[1], wall=jitter(wall_c, 18))
        m.mat(sf, tex=sf)
        H = GH + FH * (floors - 1)
    else:
        H = FH * floors
    m.mat("gravel_roof", tex="gravel_roof")
    m.mat("concrete", tex="concrete")
    m.mat("hvac", kd=(0.62, 0.63, 0.65))
    c = fp(w, d)
    for i in range(4):
        A, B = c[i], c[(i + 1) % 4]
        if sf:
            wall(m, A, B, 0, GH, sf, TW, GH)
            if floors > 1:
                wall(m, A, B, GH, H, ft, TW, FH)
        else:
            wall(m, A, B, 0, H, ft, TW, FH)
    top_quad(m, "gravel_roof", -w / 2, -d / 2, w / 2, d / 2, H, 4.0)
    t, hp = 0.3, 0.7
    add_box(m, 0, d / 2 - t / 2, H, w, t, hp, "concrete")
    add_box(m, 0, -d / 2 + t / 2, H, w, t, hp, "concrete")
    add_box(m, -w / 2 + t / 2, 0, H, t, d - 2 * t, hp, "concrete")
    add_box(m, w / 2 - t / 2, 0, H, t, d - 2 * t, hp, "concrete")
    add_box(m, -w / 4, 0.5, H, 2.2, 1.6, 1.1, "hvac", top="hvac")
    add_box(m, w / 4, -0.5, H, 1.8, 1.4, 1.0, "hvac", top="hvac")
    add_box(m, w / 2 - 3, -d / 2 + 3, H, 3.0, 3.0, 2.6, "concrete")
    write_model(name, m, [("box", (0, 0, (H + hp) / 2), (w, d, H + hp))])


def build_warehouse(name, w, d, H, wall_c, roof_c, door_c, ndoors=3):
    m = Mesh(name)
    corr, rfm, dr, rib = f"{name}_metal", f"{name}_roof", f"{name}_door", f"{name}_ribbon"
    corrugated(corr, wall_c)
    corrugated(rfm, roof_c, period=24)
    rollup(dr, door_c)
    ribbon(rib)
    for t in (corr, rfm, dr, rib):
        m.mat(t, tex=t)
    m.mat("concrete", tex="concrete")
    m.mat("pdoor", kd=(0.30, 0.32, 0.36))
    m.mat("vent", kd=(0.55, 0.57, 0.6))
    c = fp(w, d)
    for i in range(4):
        A, B = c[i], c[(i + 1) % 4]
        wall(m, A, B, 0, 1.2, "concrete", TW, TW)
        wall(m, A, B, 1.2, H, corr, TW, TW)
    rise = gable_roof(m, d, w, H, 0.22, 0.4, rfm, 4.0, "x")
    gable_ends(m, d, w, H, rise, corr, TW, "x")
    yf, yb = d / 2 + 0.03, -d / 2 - 0.03
    for k in range(ndoors):
        cx = (k - (ndoors - 1) / 2) * 7.0
        m.poly(dr, [(cx + 2, yf, 0), (cx - 2, yf, 0), (cx - 2, yf, 4.5), (cx + 2, yf, 4.5)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    xa = w / 2 - 2
    u = (2 * xa) / 4.0
    m.poly(rib, [(xa, yf, 5.6), (-xa, yf, 5.6), (-xa, yf, 7.1), (xa, yf, 7.1)], [(0, 0), (u, 0), (u, 1), (0, 1)])
    m.poly(rib, [(-xa, yb, 5.6), (xa, yb, 5.6), (xa, yb, 7.1), (-xa, yb, 7.1)], [(0, 0), (u, 0), (u, 1), (0, 1)])
    px = w / 2 - 2.5
    m.poly("pdoor", [(px + 0.55, yf, 0), (px - 0.55, yf, 0), (px - 0.55, yf, 2.1), (px + 0.55, yf, 2.1)], [(0, 0)] * 4)
    m.poly("pdoor", [(-px - 0.55, yb, 0), (-px + 0.55, yb, 0), (-px + 0.55, yb, 2.1), (-px - 0.55, yb, 2.1)], [(0, 0)] * 4)
    for vx in (-w / 4, w / 4):
        add_cyl(m, (vx, 0, H + rise - 0.15), 0.5, 0.9, "vent", n=10)
    write_model(name, m, [("box", (0, 0, H / 2), (w, d, H)), ("box", (0, 0, H + rise * 0.4), (w, d * 0.6, rise * 0.8))])


def build_container(name, color):
    m = Mesh(name)
    s, e = f"{name}_side", f"{name}_end"
    container_side(s, color)
    container_end(e, color)
    m.mat(s, tex=s)
    m.mat(e, tex=e)
    c = fp(6.1, 2.44)
    for i in range(4):
        if i in (0, 2):
            wall(m, c[i], c[(i + 1) % 4], 0, 2.6, s, 6.1, 2.6)
        else:
            wall(m, c[i], c[(i + 1) % 4], 0, 2.6, e, 2.44, 2.6)
    top_quad(m, s, -3.05, -1.22, 3.05, 1.22, 2.6, 2.6)
    write_model(name, m, [("box", (0, 0, 1.3), (6.1, 2.44, 2.6))])


WHEEL_R = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)   # cylinder axis Z -> Y


def wheels(m, pts, r=0.33, wdt=0.24):
    # cylinder axis is mapped to -Y: base at y, extends inward by wdt
    for x, y in pts:
        add_cyl(m, (x, y, r), r, wdt, "tire", n=14, R=WHEEL_R, cap_bot=True)


def build_car(name, color):
    m = Mesh(name)
    m.mat("body", kd=color)
    m.mat("glass", kd=(0.09, 0.12, 0.16))
    m.mat("tire", kd=(0.05, 0.05, 0.05))
    add_box(m, 0, 0, 0.30, 4.4, 1.8, 0.75, "body", tile=1.0)
    add_box(m, -0.2, 0, 1.05, 2.4, 1.6, 0.62, "glass", tile=1.0, top="body")
    wheels(m, [(1.4, 0.9), (1.4, -0.9 + 0.24), (-1.4, 0.9), (-1.4, -0.9 + 0.24)])
    write_model(name, m, [("box", (0, 0, 0.95), (4.4, 1.8, 1.4))])


def build_truck(name, cab):
    m = Mesh(name)
    m.mat("cargo", kd=(0.92, 0.92, 0.9))
    m.mat("cab", kd=cab)
    m.mat("glass", kd=(0.09, 0.12, 0.16))
    m.mat("tire", kd=(0.05, 0.05, 0.05))
    add_box(m, -1.0, 0, 0.6, 6.0, 2.4, 2.6, "cargo", tile=2.0)
    add_box(m, 3.1, 0, 0.6, 2.0, 2.3, 1.2, "cab", tile=1.0)
    add_box(m, 3.2, 0, 1.8, 1.7, 2.2, 0.8, "glass", tile=1.0, top="cab")
    wheels(m, [(3.0, 1.1), (3.0, -1.1 + 0.24), (-2.0, 1.1), (-2.0, -1.1 + 0.24), (-0.6, 1.1), (-0.6, -1.1 + 0.24)], r=0.45, wdt=0.28)
    write_model(name, m, [("box", (-0.0, 0, 1.9), (8.1, 2.4, 3.2))])


def build_tree_a(name, h, crown):
    m = Mesh(name)
    m.mat("bark", tex="bark")
    m.mat("leaf_a", tex="leaf_a")
    m.mat("leaf_b", tex="leaf_b")
    add_cyl(m, (0, 0, -1.5), 0.28, h * 0.5 + 1.5, "bark", r1=0.17, n=8)
    zc = h * 0.62
    for i in range(6):
        a = rng.uniform(0, 2 * np.pi)
        rr = crown * rng.uniform(0.0, 0.55)
        r = crown * rng.uniform(0.55, 0.8)
        add_blob(m, (rr * np.cos(a), rr * np.sin(a), zc + rng.uniform(-0.15, 0.35) * crown), (r, r, r * 0.85),
                 "leaf_a" if i % 2 == 0 else "leaf_b", sub=2)
    write_model(name, m, [("cyl", (0, 0, h * 0.25), (0.3, h * 0.5)), ("sphere", (0, 0, zc), (crown * 1.0,))])


def build_tree_b(name, h, crown):
    m = Mesh(name)
    m.mat("bark", tex="bark")
    m.mat("leaf_pine", tex="leaf_pine")
    add_cyl(m, (0, 0, -1.5), 0.22, h * 0.3 + 1.5, "bark", r1=0.15, n=8)
    for i in range(4):
        z0 = h * (0.18 + 0.19 * i)
        add_cyl(m, (0, 0, z0), crown * (1 - 0.2 * i), h * 0.3, "leaf_pine", r1=0.05, n=12, cap_bot=True, tile=2.0)
    write_model(name, m, [("cyl", (0, 0, h * 0.2), (0.25, h * 0.4)), ("sphere", (0, 0, h * 0.5), (crown * 0.75,))])


def build_lamp(name):
    m = Mesh(name)
    m.mat("pole", kd=(0.22, 0.23, 0.25))
    m.mat("lamp", kd=(0.96, 0.92, 0.78))
    add_cyl(m, (0, 0, 0), 0.15, 0.6, "pole", n=8)
    add_cyl(m, (0, 0, 0), 0.07, 7.0, "pole", n=8)
    add_box(m, 0, 1.0, 6.85, 0.10, 2.1, 0.10, "pole", tile=1.0)
    add_box(m, 0, 2.0, 6.70, 0.45, 0.95, 0.12, "lamp", tile=1.0)
    write_model(name, m, [("cyl", (0, 0, 3.5), (0.12, 7.0))])


# ---------------- base: roads, sidewalks, pads, fountain ----------------
VX = [-60, -20, 20, 60]
HY = [-40, 0, 40]
X0, X1 = -64, 100
BLOCKS = [(-40, -20, "res"), (-40, 20, "res"), (0, -20, "com"), (0, 20, "com"),
          (40, -20, "apt"), (40, 20, "park"), (80, -20, "ind"), (80, 20, "ind")]


def free(a, b, cuts):
    out, cur = [], a
    for c0, c1 in sorted(cuts):
        if c0 > cur:
            out.append((cur, min(c0, b)))
        cur = max(cur, c1)
    if cur < b:
        out.append((cur, b))
    return out


def build_base():
    m = Mesh("town_base")
    for t in ("asphalt", "concrete", "concrete_dark", "grass"):
        m.mat(t, tex=t)
    m.mat("paint_w", kd=(0.88, 0.88, 0.86))
    m.mat("paint_y", kd=(0.90, 0.72, 0.10))
    m.mat("water", kd=(0.22, 0.42, 0.52))
    zr, zp = 0.03, 0.06
    for yr in HY:
        top_quad(m, "asphalt", X0, yr - 4, X1, yr + 4, zr, 8.0)
    for xr in VX:
        for ya, yb in ((-36, -4), (4, 36)):
            top_quad(m, "asphalt", xr - 4, ya, xr + 4, yb, zr, 8.0)

    def paint(mat, x0, y0, x1, y1):
        top_quad(m, mat, x0, y0, x1, y1, zp, 64.0)
    vcuts = [(xr - 4, xr + 4) for xr in VX]
    hcuts = [(yr - 4, yr + 4) for yr in HY]
    for yr in HY:                                   # horizontal road markings
        for a, b in free(X0, X1, vcuts):
            paint("paint_w", a + 0.4, yr - 3.62, b - 0.4, yr - 3.48)
            paint("paint_w", a + 0.4, yr + 3.48, b - 0.4, yr + 3.62)
            if yr == 0:
                paint("paint_y", a + 0.4, yr - 0.20, b - 0.4, yr - 0.08)
                paint("paint_y", a + 0.4, yr + 0.08, b - 0.4, yr + 0.20)
            else:
                x = a + 1.0
                while x + 3.0 < b - 0.5:
                    paint("paint_w", x, yr - 0.08, x + 3.0, yr + 0.08)
                    x += 6.0
    for xr in VX:                                   # vertical road markings
        for a, b in free(-44, 44, hcuts):
            paint("paint_w", xr - 3.62, a + 0.4, xr - 3.48, b - 0.4)
            paint("paint_w", xr + 3.48, a + 0.4, xr + 3.62, b - 0.4)
            y = a + 1.0
            while y + 3.0 < b - 0.5:
                paint("paint_w", xr - 0.08, y, xr + 0.08, y + 3.0)
                y += 6.0
    for xr in VX:                                   # zebra crossings on every road arm
        for yr in HY:
            for s in (1, -1):
                if (s == 1 and yr == 40) or (s == -1 and yr == -40):
                    pass                            # no vertical arm there
                else:
                    cy = yr + s * 5.5
                    for i in range(7):
                        paint("paint_w", xr - 3.5 + i, cy - 1.5, xr - 3.0 + i, cy + 1.5)
                if (s == -1 and xr == VX[0]):
                    pass                            # horizontal road ends at x=-64
                else:
                    cx = xr + s * 5.5
                    for i in range(7):
                        paint("paint_w", cx - 1.5, yr - 3.5 + i, cx + 1.5, yr - 3.0 + i)
    cols = []
    for cx, cy, kind in BLOCKS:                     # sidewalk pads
        mat = "concrete_dark" if kind == "ind" else "concrete"
        x0, x1, y0, y1 = cx - 16, cx + 16, cy - 16, cy + 16
        top_quad(m, mat, x0, y0, x1, y1, PAD_H, 4.0)
        c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            wall(m, c[i], c[(i + 1) % 4], 0, PAD_H, "concrete", 4.0, 4.0)
        cols.append(("box", (cx, cy, PAD_H / 2), (32, 32, PAD_H)))
        if kind == "park":
            for sx in (-1, 1):
                for sy in (-1, 1):
                    qx, qy = cx + sx * 7.5, cy + sy * 7.5
                    top_quad(m, "grass", qx - 6.5, qy - 6.5, qx + 6.5, qy + 6.5, PAD_H + 0.03, 6.0)
            add_cyl(m, (cx, cy, PAD_H), 3.0, 0.4, "concrete", n=28, tile=2.0)
            add_cyl(m, (cx, cy, PAD_H + 0.41), 2.6, 0.01, "water", n=28)
            add_cyl(m, (cx, cy, PAD_H), 0.35, 1.8, "concrete", n=10)
            cols.append(("cyl", (cx, cy, PAD_H + 0.9), (3.0, 1.8)))
    return m, cols


# =====================================================================
# Terrain
# =====================================================================
NPX, WORLD, HMAX = 513, 400.0, 20.0
HQ = None


def build_terrain():
    global HQ
    d = os.path.join(MODELS, "terrain")
    os.makedirs(d, exist_ok=True)
    xs = np.linspace(-WORLD / 2, WORLD / 2, NPX)
    X, Y = np.meshgrid(xs, xs)
    acc, amp, tot = np.zeros((NPX, NPX), np.float32), 1.0, 0.0
    for cells in (3, 6, 12, 24, 48):
        g = rng.random((cells + 1, cells + 1)).astype(np.float32)
        acc += amp * np.array(Image.fromarray(g, "F").resize((NPX, NPX), Image.BICUBIC))
        tot += amp
        amp *= 0.5
    f = acc / tot
    f = (f + f[::-1, :]) / 2                       # y-symmetric -> no image-orientation ambiguity
    f = (f - f.min()) / (f.max() - f.min())
    r = np.sqrt(((X - 18) / 120) ** 2 + (Y / 70) ** 2)
    t = np.clip((r - 1.0) / 0.8, 0, 1)
    mask = t * t * (3 - 2 * t)                     # exactly 0 over the whole town -> flat
    e = np.clip(np.minimum(WORLD / 2 - np.abs(X), WORLD / 2 - np.abs(Y)) / 50.0, 0, 1)
    e = e * e * (3 - 2 * e)
    H = np.clip(mask * e * (3 + 17 * f), 0, HMAX)
    hq = np.round(H / HMAX * 255).astype(np.uint8)
    Image.fromarray(hq, "L").save(os.path.join(d, "heightmap.png"))
    HQ = hq
    # textures
    g = mk(512, 512, (72, 110, 46), grain=16, blots=((128, 14), (32, 10), (8, 6)))
    dirt = mk(512, 512, (112, 94, 70), grain=14, blots=((128, 12), (32, 10), (8, 6)))
    for nm, arr in (("grass", g), ("dirt", dirt)):
        img(arr).save(os.path.join(d, nm + ".jpg"), quality=90)
        hgt = arr.mean(axis=2)
        gx = np.roll(hgt, -1, 1) - np.roll(hgt, 1, 1)
        gy = np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)
        n = np.dstack([-gx * 0.08, -gy * 0.08, np.ones_like(gx)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save(os.path.join(d, nm + "_normal.png"))
    hm = f"<uri>model://terrain/heightmap.png</uri><size>{WORLD:.0f} {WORLD:.0f} {HMAX:.0f}</size><pos>0 0 0</pos>"
    sdf = f'''<?xml version="1.0"?>
<sdf version="1.9">
  <model name="terrain">
    <static>true</static>
    <link name="link">
      <collision name="collision">
        <geometry><heightmap>{hm}</heightmap></geometry>
      </collision>
      <visual name="visual">
        <geometry>
          <heightmap>
            <use_terrain_paging>false</use_terrain_paging>
            <texture><diffuse>model://terrain/grass.jpg</diffuse><normal>model://terrain/grass_normal.png</normal><size>8</size></texture>
            <texture><diffuse>model://terrain/dirt.jpg</diffuse><normal>model://terrain/dirt_normal.png</normal><size>10</size></texture>
            <blend><min_height>7</min_height><fade_dist>5</fade_dist></blend>
            {hm}
          </heightmap>
        </geometry>
      </visual>
    </link>
  </model>
</sdf>
'''
    open(os.path.join(d, "model.sdf"), "w").write(sdf)
    open(os.path.join(d, "model.config"), "w").write(
        '<?xml version="1.0"?>\n<model>\n  <name>terrain</name>\n  <version>1.0</version>\n'
        '  <sdf version="1.9">model.sdf</sdf>\n</model>\n')


def h_at(x, y):
    c = (x + WORLD / 2) / WORLD * (NPX - 1)
    r = (y + WORLD / 2) / WORLD * (NPX - 1)
    c, r = int(np.clip(round(c), 0, NPX - 1)), int(np.clip(round(r), 0, NPX - 1))
    return HQ[r, c] / 255.0 * HMAX


# =====================================================================
# Build everything + town layout
# =====================================================================
PL = []   # (model, instance, x, y, z, yaw)


def place(model, x, y, z=0.0, yaw=0.0):
    PL.append((model, f"{model}_{len(PL):03d}", x, y, z, yaw))


TREES = ["tree_a", "tree_a_small", "tree_b", "tree_b_small",
         "tree_a_far", "tree_a_small_far", "tree_b_far", "tree_b_small_far"]


def main():
    # Trees made by blender_trees.py carry a .from_blender marker: keep them across regenerations.
    keep = {n for n in TREES if os.path.exists(os.path.join(MODELS, n, ".from_blender"))}
    stash = tempfile.mkdtemp()
    for n in keep:
        shutil.move(os.path.join(MODELS, n), os.path.join(stash, n))
    for d in (MODELS, WORLDS, PREVIEW):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    for n in keep:
        shutil.move(os.path.join(stash, n), os.path.join(MODELS, n))
    build_common_textures()
    build_terrain()
    base, base_cols = build_base()
    write_model("town_base", base, base_cols)

    # ---- houses ----
    build_house("house_a", 2, (222, 205, 170), (168, 78, 52), (92, 58, 40), chimney=True)
    build_house("house_b", 1, (170, 200, 218), (96, 98, 104), (50, 90, 70))
    build_house("house_c", 2, (150, 70, 52), (58, 58, 64), (230, 225, 215), brick=True, chimney=True)
    build_house("house_d", 2, (232, 226, 210), (110, 70, 58), (40, 60, 100))
    # ---- shops / apartments ----
    build_block("shop_a", 24, 12, 4, (212, 190, 150), awn=((190, 50, 45), (235, 232, 225)))
    build_block("shop_b", 20, 12, 5, (196, 205, 210), awn=((40, 100, 150), (235, 232, 225)))
    build_block("tower_a", 16, 12, 7, (186, 182, 176))
    build_block("tower_b", 20, 12, 6, (150, 70, 52), brick=True)
    build_block("apt_a", 20, 12, 5, (230, 222, 205))
    build_block("apt_b", 16, 12, 4, (200, 215, 205))
    # ---- industrial ----
    build_warehouse("warehouse_a", 26, 16, 8.0, (176, 186, 196), (120, 128, 138), (70, 100, 150))
    build_warehouse("warehouse_b", 28, 16, 9.0, (208, 198, 172), (128, 120, 104), (58, 120, 80))
    build_container("container_red", (150, 45, 38))
    build_container("container_blue", (40, 80, 140))
    build_container("container_green", (50, 110, 70))
    # ---- vehicles, trees, lamp ----
    build_car("car_red", (0.65, 0.10, 0.10))
    build_car("car_white", (0.90, 0.90, 0.88))
    build_car("car_blue", (0.12, 0.25, 0.55))
    build_car("car_grey", (0.45, 0.46, 0.48))
    build_truck("truck_a", (0.15, 0.30, 0.55))
    # simple procedural fallback trees (replaced by the Blender trees when blender_trees.py has been run)
    for n, fn, h, cr in (("tree_a", build_tree_a, 9.0, 3.2), ("tree_a_small", build_tree_a, 6.0, 2.2),
                         ("tree_b", build_tree_b, 11.0, 2.4), ("tree_b_small", build_tree_b, 7.0, 1.7),
                         ("tree_a_far", build_tree_a, 9.0, 3.2), ("tree_a_small_far", build_tree_a, 6.0, 2.2),
                         ("tree_b_far", build_tree_b, 11.0, 2.4), ("tree_b_small_far", build_tree_b, 7.0, 1.7)):
        if n not in keep:
            fn(n, h, cr)
    build_lamp("street_lamp")

    Z = PAD_H
    # residential blocks: 4 houses each facing the N-S roads
    hs = ["house_a", "house_b", "house_c", "house_d", "house_c", "house_a", "house_d", "house_b"]
    k = 0
    for cx, cy in ((-40, -20), (-40, 20)):
        for sx in (-1, 1):
            for sy in (-1, 1):
                place(hs[k % len(hs)], cx + sx * 8, cy + sy * 8, Z, math.pi / 2 if sx < 0 else -math.pi / 2)
                k += 1
        for sx in (-1, 1):
            place("tree_a_small", cx + sx * 8, cy, Z)
        for sy in (-1, 1):
            place("tree_b_small", cx, cy + sy * 8, Z)
    # commercial blocks
    place("shop_a", 0, 11, Z, math.pi)
    place("tower_a", 0, 29, Z, 0)
    place("shop_b", 0, -11, Z, 0)
    place("tower_b", 0, -29, Z, math.pi)
    # apartments
    place("apt_a", 40, -11, Z, 0)
    place("apt_b", 40, -29, Z, math.pi)
    place("tree_a_small", 28, -20, Z)
    place("tree_a_small", 52, -20, Z)
    # park trees
    for sx in (-1, 1):
        for sy in (-1, 1):
            qx, qy = 40 + sx * 7.5, 20 + sy * 7.5
            for _ in range(3):
                place(random.choice(["tree_a", "tree_a", "tree_b_small"]), qx + random.uniform(-4, 4), qy + random.uniform(-4, 4), Z + 0.03, random.uniform(0, 6.28))
    # industrial
    place("warehouse_a", 82, -20, Z, math.pi / 2)
    place("warehouse_b", 82, 20, Z, math.pi / 2)
    place("container_red", 69, -32.5, Z)
    place("container_blue", 76.5, -32.5, Z)
    place("container_green", 69, -32.5, Z + 2.6)
    for i, c in enumerate(("container_blue", "container_red", "container_green")):
        place(c, 93, -14 - i * 6.5, Z, math.pi / 2)
    place("truck_a", 69.5, 13, Z, math.pi)
    place("truck_a", 69.5, 27, Z, math.pi)
    # street lamps along the main road
    x = -48
    while x <= 90:
        if all(abs(x - xr) > 5.5 for xr in VX) and (x < 62 or x > 66):
            place("street_lamp", x, 4.5, Z, math.pi)
            place("street_lamp", x + 6, -4.5, Z, 0)
        x += 12
    # parked cars on the main road (left-hand traffic)
    taken = {1: [], -1: []}
    for side in (1, -1):
        tries = 0
        while len(taken[side]) < 6 and tries < 400:
            tries += 1
            cx = random.uniform(-52, 92)
            if any(abs(cx - xr) < 9.5 for xr in VX) or any(abs(cx - t) < 8 for t in taken[side]):
                continue
            taken[side].append(cx)
            place(random.choice(["car_red", "car_white", "car_blue", "car_grey"]), cx, side * 2.9, 0.03, 0 if side > 0 else math.pi)
    # hill forest
    pts = []
    tries = 0
    while len(pts) < 90 and tries < 6000:
        tries += 1
        x, y = random.uniform(-188, 188), random.uniform(-188, 188)
        z = h_at(x, y)
        if z < 2.0 or abs(h_at(x + 3, y) - z) > 2.0 or abs(h_at(x, y + 3) - z) > 2.0:
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < 49 for a, b in pts):
            continue
        pts.append((x, y))
        place(random.choice(["tree_b_far", "tree_b_far", "tree_b_small_far", "tree_a_far", "tree_a_small_far"]), x, y, z, random.uniform(0, 6.28))

    write_world()
    write_extras()
    print(f"models: {len(REG)}  placements: {len(PL)}")


def write_world():
    inc = ['    <include><uri>model://terrain</uri><name>terrain</name></include>',
           '    <include><uri>model://town_base</uri><name>town_base</name></include>']
    for mdl, inst, x, y, z, yaw in PL:
        inc.append(f"    <include><uri>model://{mdl}</uri><name>{inst}</name><pose>{x:.3f} {y:.3f} {z:.3f} 0 0 {yaw:.4f}</pose></include>")
    sdf = f'''<?xml version="1.0"?>
<!-- drone_town: small realistic town (roads, houses, shops, apartments, park, 2 warehouses) in a hilly valley.
     Town footprint ~160 x 90 m, terrain 400 x 400 m. Generated by generate_town.py -->
<sdf version="1.9">
  <world name="drone_town">
    <physics name="1ms" type="ignored">
      <max_step_size>0.004</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>

    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
    <plugin filename="gz-sim-air-pressure-system" name="gz::sim::systems::AirPressure"/>
    <plugin filename="gz-sim-magnetometer-system" name="gz::sim::systems::Magnetometer"/>
    <plugin filename="gz-sim-navsat-system" name="gz::sim::systems::NavSat"/>
    <plugin filename="gz-sim-contact-system" name="gz::sim::systems::Contact"/>

    <gravity>0 0 -9.8</gravity>
    <magnetic_field>6.0e-06 2.3e-05 -4.2e-05</magnetic_field>
    <atmosphere type="adiabatic"/>
    <!-- GPS origin: placeholder (PX4 default). Change to your site. -->
    <spherical_coordinates>
      <surface_model>EARTH_WGS84</surface_model>
      <world_frame_orientation>ENU</world_frame_orientation>
      <latitude_deg>47.397971</latitude_deg>
      <longitude_deg>8.546164</longitude_deg>
      <elevation>0</elevation>
      <heading_deg>0</heading_deg>
    </spherical_coordinates>

    <scene>
      <ambient>0.50 0.50 0.52 1</ambient>
      <background>0.62 0.78 0.95 1</background>
      <shadows>true</shadows>
      <grid>false</grid>
    </scene>

    <light type="directional" name="sun">
      <cast_shadows>true</cast_shadows>
      <pose>0 0 100 0 0 0</pose>
      <diffuse>1.0 0.96 0.88 1</diffuse>
      <specular>0.35 0.35 0.35 1</specular>
      <direction>-0.5 0.35 -0.85</direction>
      <attenuation><range>2000</range><constant>0.9</constant><linear>0.01</linear><quadratic>0.001</quadratic></attenuation>
    </light>

    <!-- Far ground so there is never a void behind the terrain edge -->
    <model name="far_ground">
      <static>true</static>
      <pose>0 0 -0.3 0 0 0</pose>
      <link name="link">
        <visual name="v">
          <geometry><plane><normal>0 0 1</normal><size>3000 3000</size></plane></geometry>
          <material><ambient>0.27 0.40 0.20 1</ambient><diffuse>0.27 0.40 0.20 1</diffuse></material>
        </visual>
      </link>
    </model>

    <!-- Optional wind (uncomment when the drone is in):
    <wind><linear_velocity>2 0.5 0</linear_velocity></wind>
    <plugin filename="gz-sim-wind-effects-system" name="gz::sim::systems::WindEffects">
      <force_approximation_scaling_factor>1</force_approximation_scaling_factor>
      <horizontal><magnitude><time_for_rise>10</time_for_rise><sin><amplitude_percent>0.2</amplitude_percent><period>60</period></sin></magnitude></horizontal>
    </plugin> -->

{chr(10).join(inc)}
  </world>
</sdf>
'''
    open(os.path.join(WORLDS, "drone_town.sdf"), "w").write(sdf)


def write_extras():
    os.makedirs(os.path.join(ROOT, "launch"), exist_ok=True)
    open(os.path.join(ROOT, "launch", "town.launch.py"), "w").write('''import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource


def generate_launch_description():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    world = os.path.join(root, "worlds", "drone_town.sdf")
    models = os.path.join(root, "models")
    ros_gz = get_package_share_directory("ros_gz_sim")
    return LaunchDescription([
        SetEnvironmentVariable("GZ_SIM_RESOURCE_PATH", models + ":" + os.environ.get("GZ_SIM_RESOURCE_PATH", "")),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(ros_gz, "launch", "gz_sim.launch.py")),
            launch_arguments={"gz_args": f"-r {world}"}.items()),
    ])
''')
    open(os.path.join(ROOT, "run.sh"), "w").write('''#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
export GZ_SIM_RESOURCE_PATH="$DIR/models:${GZ_SIM_RESOURCE_PATH}"
gz sim -r "$DIR/worlds/drone_town.sdf" "$@"
''')
    os.chmod(os.path.join(ROOT, "run.sh"), 0o755)


if __name__ == "__main__":
    main()
