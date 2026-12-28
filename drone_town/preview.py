#!/usr/bin/env python3
"""preview.py - reads worlds/drone_town.sdf + the OBJ meshes back and renders quick previews
(painter's algorithm, flat shading, average texture colours). No Gazebo needed; useful to sanity-check layout."""
import os, re, math
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(ROOT, "models")
cache = {}


def load_obj(name):
    if name in cache:
        return cache[name]
    d = os.path.join(MODELS, name, "meshes")
    mats, cur = {}, None
    for l in open(os.path.join(d, name + ".mtl")):
        p = l.split()
        if not p:
            continue
        if p[0] == "newmtl":
            cur = p[1]; mats[cur] = [0.8, 0.8, 0.8]
        elif p[0] == "Kd":
            mats[cur] = [float(x) for x in p[1:4]]
        elif p[0] == "map_Kd":
            im = Image.open(os.path.join(d, p[1])).convert("RGB").resize((16, 16))
            mats[cur] = list(np.array(im).reshape(-1, 3).mean(0) / 255.0)
    V, tris, cm = [], [], None
    for l in open(os.path.join(d, name + ".obj")):
        p = l.split()
        if not p:
            continue
        if p[0] == "v":
            V.append([float(x) for x in p[1:4]])
        elif p[0] == "usemtl":
            cm = p[1]
        elif p[0] == "f":
            tris.append(([int(t.split("/")[0]) - 1 for t in p[1:4]], np.array(mats[cm]) * 255))
    cache[name] = (np.array(V), tris)
    return cache[name]


def parse_world():
    s = open(os.path.join(ROOT, "worlds", "drone_town.sdf")).read()
    out = []
    for m in re.finditer(r"<include><uri>model://(\w+)</uri><name>(\w+)</name>(?:<pose>([^<]*)</pose>)?", s):
        pose = [float(x) for x in m.group(3).split()] if m.group(3) else [0] * 6
        out.append((m.group(1), pose))
    return out


def render(path, az, el, extent=135, size=(2000, 1200), terrain_extent=170):
    az, el = math.radians(az), math.radians(el)
    c = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    f = -c
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    L = np.array([0.35, -0.45, 0.82]); L /= np.linalg.norm(L)

    def proj(P):
        return np.stack([P @ r, P @ u], -1), P @ c

    polys = {0: [], 1: [], 2: []}

    # terrain (layer 0)
    hq = np.array(Image.open(os.path.join(MODELS, "terrain", "heightmap.png")), float) / 255 * 20
    N = hq.shape[0]
    xs = np.linspace(-200, 200, N)
    step = 4
    idx = [i for i in range(0, N, step) if abs(xs[i]) <= terrain_extent]
    for a in range(len(idx) - 1):
        for b in range(len(idx) - 1):
            i0, i1, j0, j1 = idx[a], idx[a + 1], idx[b], idx[b + 1]
            P = np.array([[xs[j0], xs[i0], hq[i0, j0]], [xs[j1], xs[i0], hq[i0, j1]],
                          [xs[j1], xs[i1], hq[i1, j1]], [xs[j0], xs[i1], hq[i1, j0]]])
            n = np.cross(P[1] - P[0], P[2] - P[0]); n /= (np.linalg.norm(n) + 1e-9)
            h = P[:, 2].mean()
            t = np.clip((h - 7) / 6, 0, 1)
            col = (1 - t) * np.array([72, 110, 46]) + t * np.array([112, 94, 70])
            col = col * (0.5 + 0.5 * max(0, n @ L))
            polys[0].append((P, col))

    # models
    for name, pose in parse_world():
        if name in ("terrain",):
            continue
        V, tris = load_obj(name)
        x, y, z, _, _, yaw = pose
        cy, sy = math.cos(yaw), math.sin(yaw)
        R = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
        W = V @ R.T + np.array([x, y, z])
        layer = 1 if name == "town_base" else 2
        stepn = max(1, len(tris) // 2500) if name.startswith('tree_') else 1
        for ids, col in tris[::stepn]:
            P = W[ids]
            n = np.cross(P[1] - P[0], P[2] - P[0])
            ln = np.linalg.norm(n)
            if ln < 1e-9:
                continue
            n /= ln
            if layer == 2 and n @ c <= -0.02:
                continue
            polys[layer].append((P, col * (0.45 + 0.55 * max(0, n @ L))))

    # fit view to town extent
    box = np.array([[x, y, z] for x in (-extent, extent) for y in (-extent * 0.6, extent * 0.6) for z in (0, 10)])
    bp, _ = proj(box)
    lo, hi = bp.min(0), bp.max(0)
    sc = min((size[0] - 40) / (hi[0] - lo[0]), (size[1] - 40) / (hi[1] - lo[1]))
    off = np.array([size[0] / 2, size[1] / 2]) - sc * (lo + hi) / 2

    im = Image.new("RGB", size, (170, 205, 235))
    d = ImageDraw.Draw(im)
    for layer in (0, 1, 2):
        items = []
        for P, col in polys[layer]:
            p2, dep = proj(P)
            items.append(((round(float(P[:, 2].mean()), 2), dep.mean()) if layer == 1 else (0, dep.mean()), p2, col))
        items.sort(key=lambda t: t[0])
        for _, p2, col in items:
            q = [(float(a * sc + off[0]), float(size[1] - (b * sc + off[1]))) for a, b in p2]
            d.polygon(q, fill=tuple(int(np.clip(v, 0, 255)) for v in col))
    im.save(path)


if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "preview"), exist_ok=True)
    render(os.path.join(ROOT, "preview", "oblique.png"), az=-125, el=32, extent=115)
    render(os.path.join(ROOT, "preview", "top.png"), az=-90, el=89, extent=110, size=(2000, 1100), terrain_extent=120)
    print("done")
