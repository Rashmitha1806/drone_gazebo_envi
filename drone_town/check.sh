#!/usr/bin/env bash
# Quick health check of the project and your setup. Run:  bash check.sh
DIR="$(cd "$(dirname "$0")" && pwd)"
ok(){ echo "  [ok]   $*"; }; bad(){ echo "  [FAIL] $*"; FAIL=1; }; warn(){ echo "  [warn] $*"; }
FAIL=0
echo "Environment"
if command -v gz >/dev/null 2>&1; then
  V="$(gz sim --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
  [ "${V%%.*}" = "8" ] && ok "Gazebo Sim $V (Harmonic)" || warn "Gazebo Sim ${V:-unknown} (Harmonic 8.x expected)"
else bad "gz not found - install Gazebo Harmonic"; fi
if grep -qi microsoft /proc/version 2>/dev/null; then
  ok "WSL detected"
  [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && ok "display available (WSLg): DISPLAY=$DISPLAY" || bad "no display - run 'wsl --update' in PowerShell, then 'wsl --shutdown'"
fi
echo "Project files"
for f in worlds/drone_town.sdf worlds/drone_town_flat.sdf run.sh models/terrain/heightmap.png models/town_base/model.sdf; do
  [ -e "$DIR/$f" ] && ok "$f" || bad "missing $f"; done
[ -w "$DIR/models" ] && ok "models/ is writable" || warn "models/ is read-only - run: chmod -R u+rwX \"$DIR\""
if command -v python3 >/dev/null 2>&1; then
python3 - "$DIR" <<'PY' && ok "world references: all models, meshes and textures found" || FAIL=1
import os, re, sys, glob
d = sys.argv[1]; bad = []
w = open(os.path.join(d, "worlds/drone_town.sdf")).read()
for u in sorted(set(re.findall(r"model://(\w+)</uri>", w))):
    if not os.path.exists(os.path.join(d, "models", u, "model.sdf")): bad.append("model " + u)
for s in glob.glob(os.path.join(d, "models/*/model.sdf")):
    for m, p in re.findall(r"model://(\w+)/([^<]+)<", open(s).read()):
        if not os.path.exists(os.path.join(d, "models", m, p)): bad.append(m + "/" + p)
for t in glob.glob(os.path.join(d, "models/*/meshes/*.mtl")):
    for f in re.findall(r"map_Kd\s+(\S+)", open(t).read()):
        if not os.path.exists(os.path.join(os.path.dirname(t), f)): bad.append(t + " -> " + f)
for b in bad[:15]: print("  [FAIL] missing:", b)
sys.exit(1 if bad else 0)
PY
fi
command -v gz >/dev/null 2>&1 && gz sdf -k "$DIR/worlds/drone_town.sdf" 2>&1 | tail -2 | sed 's/^/  gz sdf: /'
[ "$FAIL" = 0 ] && echo "All checks passed. Launch with: ./run.sh" || echo "Some checks failed - see above."
