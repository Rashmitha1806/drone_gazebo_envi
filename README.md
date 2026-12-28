# drone_gazebo_envi

A realistic small-town simulation world for **Gazebo Harmonic**, built as the environment for a drone project.
It has roads, houses, shops, apartments, a park, two warehouses with yards, vehicles, street lamps, Blender-grown trees and hilly terrain.
No ROS is needed to run it.

![Town overview](preview/oblique.png)

## Contents of the world

| Area | What is in it |
|---|---|
| Roads | Grid of roads with lane markings, zebra crossings, sidewalks and street lamps (left-hand traffic) |
| Residential | 8 houses in 4 styles (plaster and brick, gable roofs, chimneys) |
| Commercial | 2 shops with awnings, 2 towers, 2 apartment blocks (rooftop units, parapets) |
| Park | Four lawns around a fountain, with trees |
| Industrial | 2 warehouses (roll-up doors, ribbon windows), shipping containers, delivery trucks |
| Vehicles | Parked cars along the main road |
| Trees | Oak-like and pine-like trees grown in Blender, plus a forest on the hills |
| Terrain | 400 x 400 m heightmap valley with grass and dirt textures; the town area is flat |

The town footprint is about 160 x 90 m.

![Top view](preview/top.png)

## Requirements

- Ubuntu 22.04 or 24.04 (native, VM, or WSL2 with WSLg)
- Gazebo Harmonic (gz-sim 8)
- Optional: Blender 3.6+ (only to regenerate the trees), Python 3 with `numpy` and `Pillow` (only to regenerate the town)

Install Gazebo Harmonic:

```bash
sudo apt update && sudo apt install -y curl lsb-release gnupg unzip
sudo curl https://packages.osrfoundation.org/gazebo.gpg --output /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/gazebo-stable.list > /dev/null
sudo apt update && sudo apt install -y gz-harmonic
gz sim --version        # should print 8.x
```

## Quick start

```bash
git clone https://github.com/Rashmitha1806/drone_gazebo_envi.git
cd drone_gazebo_envi
bash check.sh           # optional: checks Gazebo, the display and the project files
bash run.sh             # launches the world (the first start can take about a minute)
```

Launch options:

| Command | Use it when |
|---|---|
| `bash run.sh` | Normal launch |
| `bash run.sh --soft` | Black window or crash (software rendering, slower but reliable on WSL and VMs) |
| `bash run.sh --flat` | The heightmap terrain fails to load (flat-ground fallback world) |

Manual equivalent:

```bash
export GZ_SIM_RESOURCE_PATH=$PWD/models
gz sim -r worlds/drone_town.sdf
```

### WSL and VS Code

1. Install the **WSL** extension in VS Code and run **WSL: Connect to WSL**.
2. Keep the project in your Linux home folder (`~/drone_gazebo_envi`), not under `/mnt/c/...`. It is much faster there.
3. Run the commands above in the VS Code terminal. The Gazebo window opens on the Windows desktop through WSLg.
4. If there is no window, run `wsl --update` in PowerShell, then `wsl --shutdown`, and reopen.

With the project folder open in VS Code, `Ctrl+Shift+B` runs the default launch task (`.vscode/tasks.json`).

## Troubleshooting

| Problem | Fix |
|---|---|
| Black window or crash | `bash run.sh --soft` |
| No window at all (WSL) | `echo $DISPLAY` should print `:0`; otherwise `wsl --update`, then `wsl --shutdown` |
| `Unable to find uri [model://...]` | Run from the project folder with `bash run.sh` (it sets `GZ_SIM_RESOURCE_PATH`) |
| Gazebo opens but shows a start dialog or an empty scene | The world was not loaded: run `bash run.sh` and read the terminal output for `[Err]` lines |
| Terrain grey or missing | `bash run.sh --flat`, then use absolute `file://` paths in `models/terrain/model.sdf` |
| Permission denied | `chmod -R u+rwX .` |
| Very slow | `bash run.sh --soft`, or rebuild lighter trees (see below) |

## World layout

World frame in metres, +x east, origin at the main-road crossing between the shop blocks.

```
Roads:   x = -60, -20, 20, 60      y = -40, 0, 40      (main road is y = 0)
Blocks:  residential  x = -40
         shops/towers x = 0
         apartments   x = 40, y < 0
         park         x = 40, y > 0
         warehouses   x = 80
```

The ground is flat (z = 0) over the whole town, with hills outside it. Spawn a drone above, for example, `(0, 0, 2)`.
The GPS origin in `worlds/drone_town.sdf` is a placeholder; set your own latitude and longitude.

## Repository structure

```
worlds/       drone_town.sdf (main world), drone_town_flat.sdf (fallback)
models/       buildings, trees, vehicles, lamps, terrain (OBJ meshes + textures, simple collisions)
launch/       town.launch.py (optional ROS 2 launch, needs ros_gz_sim for Harmonic)
preview/      overview images
run.sh        launcher
check.sh      setup and project check
generate_town.py   procedural generator for the town, terrain and world file
blender_trees.py   Blender script that grows the trees
preview.py         quick preview renderer (no Gazebo needed)
```

## Regenerate or change the world

```bash
python3 generate_town.py --seed 11        # new terrain, car and hill-forest layout (keeps the Blender trees)
python3 preview.py                        # preview images in preview/
```

Trees (needs Blender):

```bash
blender -b -P blender_trees.py -- --out models                  # default quality
blender -b -P blender_trees.py -- --out models --quality low    # lighter trees for weak GPUs
blender -b -P blender_trees.py -- --out models --quality high --seed 11
```

Tree models: `tree_a`, `tree_a_small` (broadleaf), `tree_b`, `tree_b_small` (conifer). The `*_far` copies are lighter versions used for the distant hill forest.

![Trees](preview/trees_sheet.png)

## Notes

- Meshes are OBJ (Z-up) with textures next to the mesh. Collisions are simple boxes and cylinders, so lidar and depth sensors work.
- The preview images are quick renders from the generator, not Gazebo screenshots.

## Roadmap

- [ ] Add the drone (PX4 or ArduPilot SITL)
- [ ] Sensors: camera, lidar, IMU, GPS
- [ ] Autonomous flight and mission scripts
- [ ] Optional: wind, other terrains (mountains, farmland, coast)
