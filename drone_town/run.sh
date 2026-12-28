#!/usr/bin/env bash
# Launch the drone_town world in Gazebo Harmonic (no ROS needed).
#   ./run.sh            normal launch
#   ./run.sh --soft     software rendering (use if you see a black window / crash, e.g. WSL or VM)
#   ./run.sh --flat     flat-ground fallback world (use if the terrain fails to load)
# Any other arguments are passed to `gz sim` (e.g. -s for headless).
DIR="$(cd "$(dirname "$0")" && pwd)"
WORLD="drone_town.sdf"
EXTRA=()
for a in "$@"; do
  case "$a" in
    --soft) export LIBGL_ALWAYS_SOFTWARE=1 ;;
    --flat) WORLD="drone_town_flat.sdf" ;;
    *) EXTRA+=("$a") ;;
  esac
done

if ! command -v gz >/dev/null 2>&1; then
  echo "ERROR: 'gz' not found. Install Gazebo Harmonic first (see README.md, section 1)." >&2
  exit 1
fi
VER="$(gz sim --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
if [ -n "$VER" ] && [ "${VER%%.*}" != "8" ]; then
  echo "WARNING: Gazebo Sim $VER found, but this world targets Harmonic (8.x)." >&2
fi
if grep -qi microsoft /proc/version 2>/dev/null && [ -z "$DISPLAY" ] && [ -z "$WAYLAND_DISPLAY" ]; then
  echo "WARNING: running in WSL but no display found. Run 'wsl --update' in Windows PowerShell, then 'wsl --shutdown' and reopen." >&2
fi

export GZ_SIM_RESOURCE_PATH="$DIR/models${GZ_SIM_RESOURCE_PATH:+:$GZ_SIM_RESOURCE_PATH}"
echo "Launching $WORLD (Gazebo ${VER:-unknown}) ..."
exec gz sim -r "$DIR/worlds/$WORLD" "${EXTRA[@]}"
