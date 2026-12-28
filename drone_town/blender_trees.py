#!/usr/bin/env python3
"""
blender_trees.py - grows realistic trees in Blender and exports them as Gazebo models.

Run (headless, no GUI needed):
    blender -b -P blender_trees.py -- --out models                 # writes tree_a, tree_a_small, tree_b, tree_b_small
    blender -b -P blender_trees.py -- --out models --quality high  # denser leaves/branches (heavier for the GPU)
    blender -b -P blender_trees.py -- --out models --seed 11 --preview preview_trees   # also renders PNGs (Cycles CPU)

Or open Blender > Scripting tab > open this file > edit ARGV below > Run Script.

What it makes
  tree_a / tree_a_small : broadleaf (oak-like): forked trunk, 3 generations of branches, thousands of real leaves
  tree_b / tree_b_small : conifer (pine-like): straight leader, whorls of drooping branches with needle sprays
The *_far variants are low-detail copies for distant trees (the hill forest), which keeps the frame rate up.
Bark and leaf textures are generated here (no downloads). Leaves are real geometry (not alpha cards), so the
result loads in Gazebo without any transparency settings. Export is OBJ, Z-up, textures copied next to the mesh.
The model names match the ones the town world already uses, so the world picks the new trees up automatically.
"""
import bpy, math, os, sys, random, argparse, tempfile
import numpy as np
from mathutils import Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True, help="models/ directory of the drone_town project")
ap.add_argument("--seed", type=int, default=3)
ap.add_argument("--quality", choices=["low", "med", "high"], default="med")
ap.add_argument("--preview", default="", help="directory for preview PNGs (Cycles, CPU)")
ap.add_argument("--only", default="", help="build just one model name")
A = ap.parse_args(ARGV)
QUAL = {"low": 0.5, "med": 1.0, "high": 1.8}[A.quality]
R = random.Random(A.seed)
NR = np.random.default_rng(A.seed)

bpy.ops.wm.read_factory_settings(use_empty=True)
TMP = tempfile.mkdtemp(prefix="trees_")


# ------------------------------------------------------------------ textures
def smooth_noise(h, w, cy, cx):
    g = NR.random((cy + 1, cx + 1))
    g[-1, :], g[:, -1] = g[0, :], g[:, 0]                       # tileable
    ys, xs = np.linspace(0, cy, h, endpoint=False), np.linspace(0, cx, w, endpoint=False)
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a, b, c, d = g[y0][:, x0], g[y0][:, x0 + 1], g[y0 + 1][:, x0], g[y0 + 1][:, x0 + 1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def fbm(h, w, cells):
    out, amp, tot = 0, 1.0, 0.0
    for cy, cx in cells:
        out = out + amp * smooth_noise(h, w, cy, cx)
        tot += amp
        amp *= 0.55
    return out / tot


def save_img(name, arr):
    h, w, _ = arr.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.dstack([np.clip(arr, 0, 1), np.ones((h, w))]).astype(np.float32)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = os.path.join(TMP, name + ".jpg")
    img.file_format = "JPEG"
    img.save()
    return img


def bark_tex():
    h = w = 512
    n = fbm(h, w, [(4, 16), (8, 32), (16, 64), (32, 128)])
    ridge = np.abs(n - 0.5) * 2
    col = np.array([0.30, 0.22, 0.16])[None, None, :] * (0.45 + 0.9 * n)[..., None]
    col *= (1 - 0.55 * (ridge < 0.07))[..., None]
    col += NR.normal(0, 0.012, (h, w, 1))
    return col


def leaf_tex(base):
    h = w = 256
    y, x = np.mgrid[0:h, 0:w]
    u, v = x / (w - 1), y / (h - 1)
    n = fbm(h, w, [(4, 4), (8, 8), (16, 16)])
    col = np.array(base)[None, None, :] * (0.72 + 0.55 * n)[..., None]
    du = np.abs(u - 0.5)
    mid = np.exp(-(du / 0.014) ** 2)
    side = np.exp(-((((v * 7 - du * 6) % 1.0) - 0.5) / 0.07) ** 2) * (du < 0.45)
    col += (mid * 0.14 + side * 0.05)[..., None]
    col *= (0.82 + 0.18 * (1 - du / 0.5))[..., None]
    return col


def needle_tex(base):
    h = w = 256
    y, x = np.mgrid[0:h, 0:w]
    u, v = x / (w - 1), y / (h - 1)
    n = fbm(h, w, [(4, 4), (8, 8), (32, 32)])
    stripes = 0.5 + 0.5 * np.sin(2 * np.pi * u * 36 + n * 7)
    col = np.array(base)[None, None, :] * (0.55 + 0.55 * stripes + 0.25 * n)[..., None]
    col *= (0.65 + 0.35 * v)[..., None]
    return col


def make_mat(name, img, rough=0.85):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    return m


MAT = {
    "bark": make_mat("bark", save_img("bark", bark_tex()), 0.95),
    "oak_a": make_mat("oak_a", save_img("leaf_oak_a", leaf_tex((0.24, 0.45, 0.12))), 0.7),
    "oak_b": make_mat("oak_b", save_img("leaf_oak_b", leaf_tex((0.34, 0.52, 0.14))), 0.7),
    "pine": make_mat("pine", save_img("needles_pine", needle_tex((0.07, 0.22, 0.12))), 0.8),
}


# ------------------------------------------------------------------ branch skeleton
def rot_to(dparent, ang, az):
    a = dparent.cross(Vector((0, 0, 1)))
    if a.length < 1e-3:
        a = Vector((1, 0, 0))
    a.normalize()
    b = dparent.cross(a)
    perp = a * math.cos(az) + b * math.sin(az)
    return (dparent * math.cos(ang) + perp * math.sin(ang)).normalized()


def grow(branches, p0, d0, length, r0, gen, spec):
    n = max(3, int(length / 0.6))
    seg = length / n
    d, p = d0.normalized(), p0.copy()
    pts = [p0.copy()]
    for _ in range(n):
        w = spec["wob"][min(gen, len(spec["wob"]) - 1)]
        d = (d + Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-0.5, 1))) * w
             + Vector((0, 0, spec["up"][min(gen, len(spec["up"]) - 1)]))).normalized()
        p = p + d * seg
        pts.append(p.copy())
    radii = [max(r0 * (1 - 0.88 * i / n), 0.012) for i in range(n + 1)]
    branches.append((pts, radii, gen))
    if gen < spec["maxgen"]:
        nch, off = spec["children"][gen], R.uniform(0, 1)
        for k in range(nch):
            i = min(int(R.uniform(spec["start"][gen], 1.0) * n), n - 1)
            dp = (pts[i + 1] - pts[i]).normalized()
            ang = math.radians(R.uniform(*spec["angle"][gen]))
            cd = rot_to(dp, ang, ((k + off) / nch + R.uniform(-0.12, 0.12)) * 2 * math.pi)
            grow(branches, pts[i], cd, length * spec["lenr"][gen] * R.uniform(0.75, 1.1),
                 radii[i] * spec["radr"][gen], gen + 1, spec)


# ------------------------------------------------------------------ mesh builders
def make_obj(name, verts, faces, uvs, mats, mat_idx=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [c for f in uvs for p in f for c in p])
    for m in mats:
        me.materials.append(m)
    if mat_idx:
        me.polygons.foreach_set("material_index", mat_idx)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    return obj


def tubes(branches, sides):
    verts, faces, uvs = [], [], []
    for pts, radii, gen in branches:
        S = sides[min(gen, len(sides) - 1)]
        base, n = len(verts), len(pts)
        cum = [0.0]
        for i in range(1, n):
            cum.append(cum[-1] + (pts[i] - pts[i - 1]).length)
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            a = t.cross(ref).normalized()
            b = t.cross(a)
            for s in range(S):
                th = 2 * math.pi * s / S
                verts.append(p + (a * math.cos(th) + b * math.sin(th)) * radii[i])
        for i in range(n - 1):
            v0, v1 = cum[i] / 1.5, cum[i + 1] / 1.5
            for s in range(S):
                s1 = (s + 1) % S
                faces.append((base + i * S + s, base + i * S + s1, base + (i + 1) * S + s1, base + (i + 1) * S + s))
                uvs.append([(s / S * 2, v0), ((s + 1) / S * 2, v0), ((s + 1) / S * 2, v1), (s / S * 2, v1)])
    return verts, faces, uvs


class Leaves:
    def __init__(self):
        self.v, self.f, self.uv, self.mi = [], [], [], []
        self.pts = []

    def add(self, base, ld, L, aspect, mat_index):
        sv = ld.cross(Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(0.2, 1)))).normalized()
        a = R.uniform(0, math.pi)
        sv = sv * math.cos(a) + ld.cross(sv) * math.sin(a)
        w = L * aspect
        q = [base, base + ld * 0.45 * L + sv * w / 2, base + ld * L, base + ld * 0.45 * L - sv * w / 2]
        k = len(self.v)
        self.v += q
        self.f.append((k, k + 1, k + 2, k + 3))
        self.uv.append([(0.5, 0), (1, 0.45), (0.5, 1), (0, 0.45)])
        self.v += q[::-1]                                                # back face
        self.f.append((k + 4, k + 5, k + 6, k + 7))
        self.uv.append([(0.5, 1), (1, 0.45), (0.5, 0), (0, 0.45)])
        self.mi += [mat_index, mat_index]
        self.pts.append(q[2])


def tree_objects(name, branches, leaves, sides, mats_leaf):
    tv, tf, tu = tubes(branches, sides)
    trunk = make_obj(name + "_trunk", tv, tf, tu, [MAT["bark"]])
    leaf = make_obj(name + "_leaves", leaves.v, leaves.f, leaves.uv, mats_leaf, leaves.mi, smooth=False)
    return trunk, leaf


def build_oak(name, h):
    s = h / 9.0
    spec = dict(maxgen=3, children=[6, 4, 5], start=[0.55, 0.25, 0.20], angle=[(40, 68), (28, 55), (28, 58)],
                lenr=[1.15, 0.62, 0.55], radr=[0.55, 0.5, 0.45], wob=[0.04, 0.14, 0.20], up=[0.05, 0.05, 0.03])
    br = []
    grow(br, Vector((0, 0, -0.4)), Vector((R.uniform(-.04, .04), R.uniform(-.04, .04), 1)), 4.0 * s, 0.36 * s, 0, spec)
    lv = Leaves()
    k = QUAL * (0.6 + 0.4 * s)
    per = {1: max(1, int(3 * k)), 2: int(5 * k) + 1, 3: int(7 * k) + 1}
    for pts, radii, gen in br:
        if gen < 1:
            continue
        for i in range(1, len(pts)):
            if gen == 1 and i < len(pts) * 0.5:
                continue
            td = (pts[i] - pts[i - 1]).normalized()
            for _ in range(per[gen]):
                base = pts[i - 1].lerp(pts[i], R.random())
                ld = (td * 0.4 + Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-0.5, 1)))).normalized()
                lv.add(base, ld, 0.46 * R.uniform(0.8, 1.2) * (0.8 + 0.2 * s), 0.75, R.randint(0, 1))
    trunk, leaf = tree_objects(name, br, lv, [8, 6, 5, 4], [MAT["oak_a"], MAT["oak_b"]])
    rr = max(math.hypot(p.x, p.y) for p in lv.pts)
    zs = [p.z for p in lv.pts]
    return [trunk, leaf], dict(trunk_r=0.36 * s, trunk_h=3.6 * s, canopy_r=rr * 0.75, canopy_z=(min(zs) + max(zs)) / 2 * 0.95,
                               height=max(zs), tris=(len(trunk.data.polygons) + len(leaf.data.polygons)) * 2)


def build_pine(name, h):
    s = h / 11.0
    br, lv = [], Leaves()
    n = int(h / 0.7)
    pts = [Vector((R.uniform(-.04, .04) * i * 0.2, R.uniform(-.04, .04) * i * 0.2, -0.4 + (h + 0.4) * i / n)) for i in range(n + 1)]
    radii = [max(0.22 * s * (1 - 0.9 * i / n), 0.02) for i in range(n + 1)]
    br.append((pts, radii, 0))
    spec = dict(maxgen=1, children=[0, 0], start=[0, 0], angle=[(0, 0)], lenr=[1], radr=[1],
                wob=[0.03, 0.12], up=[0.0, -0.04])
    levels = max(8, int(15 * (0.7 + 0.3 * QUAL)))
    for k in range(levels):
        t = 0.17 + 0.80 * k / (levels - 1)
        i = min(int(t * n), n - 1)
        base = pts[i].lerp(pts[i + 1], 0.5)
        for j in range(5):
            az = (j / 5 + R.uniform(-0.08, 0.08) + k * 0.37) * 2 * math.pi
            length = 0.34 * h * (1 - t) ** 0.85 + 0.5 * s
            d = Vector((math.cos(az), math.sin(az), -0.20 + 0.45 * t))
            start = len(br)
            grow(br, base, d, length, radii[i] * 0.35, 1, spec)
            bp, _, _ = br[start]
            for q in range(1, len(bp)):
                td = (bp[q] - bp[q - 1]).normalized()
                for _ in range(int(6 * QUAL) + 2):
                    b0 = bp[q - 1].lerp(bp[q], R.random())
                    ld = (td * 0.9 + Vector((R.uniform(-.7, .7), R.uniform(-.7, .7), R.uniform(-.75, 0.1)))).normalized()
                    lv.add(b0, ld, 0.85 * s * R.uniform(0.8, 1.2), 0.34, 0)
    for _ in range(int(14 * QUAL) + 4):                                 # leader tip
        ld = Vector((R.uniform(-.5, .5), R.uniform(-.5, .5), 1)).normalized()
        lv.add(pts[-1] - Vector((0, 0, R.uniform(0, 0.8 * s))), ld, 0.7 * s, 0.35, 0)
    trunk, leaf = tree_objects(name, br, lv, [6, 4], [MAT["pine"]])
    rr = max(math.hypot(p.x, p.y) for p in lv.pts)
    return [trunk, leaf], dict(trunk_r=0.22 * s, trunk_h=h * 0.4, canopy_r=rr * 0.7, canopy_z=h * 0.5,
                               height=h, tris=(len(trunk.data.polygons) + len(leaf.data.polygons)) * 2)


# ------------------------------------------------------------------ export
def export(name, objs, info):
    d = os.path.join(A.out, name)
    mdir = os.path.join(d, "meshes")
    os.makedirs(mdir, exist_ok=True)
    for f in os.listdir(mdir):
        os.remove(os.path.join(mdir, f))
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.wm.obj_export(filepath=os.path.join(mdir, name + ".obj"), export_selected_objects=True,
                          export_triangulated_mesh=True, export_materials=True, path_mode="COPY",
                          forward_axis="NEGATIVE_Y", up_axis="Z", export_uv=True, export_normals=True)
    mtl = os.path.join(mdir, name + ".mtl")
    txt = open(mtl).read().replace("Ks 0.500000 0.500000 0.500000", "Ks 0.040000 0.040000 0.040000")
    txt = txt.replace("Ns 90.000000", "Ns 8.000000").replace("Ns 2.500001", "Ns 4.000000")
    txt = txt.replace("Ka 1.000000 1.000000 1.000000", "Ka 1.000000 1.000000 1.000000\nKd 1.000000 1.000000 1.000000")
    open(mtl, "w").write(txt)
    tr, th, cr, cz = info["trunk_r"], info["trunk_h"], info["canopy_r"], info["canopy_z"]
    sdf = f'''<?xml version="1.0"?>
<sdf version="1.9">
  <model name="{name}">
    <static>true</static>
    <link name="link">
      <visual name="visual">
        <geometry><mesh><uri>model://{name}/meshes/{name}.obj</uri></mesh></geometry>
      </visual>
      <collision name="trunk">
        <pose>0 0 {th / 2:.3f} 0 0 0</pose>
        <geometry><cylinder><radius>{tr * 1.1:.3f}</radius><length>{th:.3f}</length></cylinder></geometry>
      </collision>
      <collision name="canopy">
        <pose>0 0 {cz:.3f} 0 0 0</pose>
        <geometry><sphere><radius>{cr:.3f}</radius></sphere></geometry>
      </collision>
    </link>
  </model>
</sdf>
'''
    open(os.path.join(d, "model.sdf"), "w").write(sdf)
    open(os.path.join(d, "model.config"), "w").write(
        f'<?xml version="1.0"?>\n<model>\n  <name>{name}</name>\n  <version>1.0</version>\n'
        f'  <sdf version="1.9">model.sdf</sdf>\n  <description>Blender-grown tree ({name})</description>\n</model>\n')
    open(os.path.join(d, ".from_blender"), "w").write("generated by blender_trees.py\n")


def render_preview(name, objs, height):
    os.makedirs(A.preview, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 14
    sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 560, 700
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.72, 0.92, 1)
    sc.world = world
    cam_d = bpy.data.cameras.new("c")
    cam = bpy.data.objects.new("c", cam_d)
    bpy.context.collection.objects.link(cam)
    cam.location = (height * 1.5, -height * 1.9, height * 0.55)
    tgt = Vector((0, 0, height * 0.48))
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sun_d = bpy.data.lights.new("s", "SUN")
    sun_d.energy = 4.0
    sun = bpy.data.objects.new("s", sun_d)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(48), math.radians(8), math.radians(35))
    bpy.ops.mesh.primitive_plane_add(size=60)
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("g")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.32, 0.12, 1)
    gnd.data.materials.append(gm)
    sc.render.filepath = os.path.join(A.preview, name + ".png")
    bpy.ops.render.render(write_still=True)
    for o in (cam, sun, gnd):
        bpy.data.objects.remove(o)


# (name, builder, height, quality override). *_far models are lighter copies used for the distant hill forest.
SPECS = [("tree_a", build_oak, 9.0, None), ("tree_a_small", build_oak, 6.0, None),
         ("tree_b", build_pine, 11.0, None), ("tree_b_small", build_pine, 7.0, None),
         ("tree_a_far", build_oak, 9.0, 0.35), ("tree_a_small_far", build_oak, 6.0, 0.35),
         ("tree_b_far", build_pine, 11.0, 0.35), ("tree_b_small_far", build_pine, 7.0, 0.35)]
BASE_QUAL = QUAL

for name, fn, h, q in SPECS:
    if A.only and A.only != name:
        continue
    QUAL = BASE_QUAL if q is None else q
    objs, info = fn(name, h)
    export(name, objs, info)
    print(f"[trees] {name}: height~{info['height']:.1f} m, ~{info['tris']} tris, canopy r={info['canopy_r']:.1f} m")
    if A.preview and not name.endswith("_far") and not name.endswith("_far"):
        render_preview(name, objs, h)
    for o in objs:
        me = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
print("[trees] done ->", A.out)
