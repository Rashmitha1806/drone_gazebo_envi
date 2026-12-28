# drone_town - realistic small-town Gazebo world

Roads with markings and crossings, 4 house styles, shops/apartments/towers, a park with fountain, 2 warehouses with
yards (containers, trucks), parked cars, street lamps, Blender-grown trees, and a hilly valley with a forest.
Town footprint ~160 x 90 m, terrain 400 x 400 m. For Gazebo Harmonic (gz-sim 8). No ROS needed.

## 1. Install Gazebo Harmonic (Ubuntu 22.04 / 24.04, once)
    sudo apt update && sudo apt install -y curl lsb-release gnupg unzip
    sudo curl https://packages.osrfoundation.org/gazebo.gpg --output /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/gazebo-stable.list > /dev/null
    sudo apt update && sudo apt install -y gz-harmonic
    gz sim --version          # should print 8.x

## 2. WSL + VS Code (Windows 10/11)
1. In VS Code install the **WSL** extension, then `Ctrl+Shift+P` -> **WSL: Connect to WSL**.
2. Download the zip in Windows, then in the VS Code terminal (this is WSL):
       ls /mnt/c/Users/                                   # find your Windows username
       cp /mnt/c/Users/<windows-username>/Downloads/drone_town_fixed.zip ~/
       cd ~ && unzip drone_town_fixed.zip && cd drone_town
       chmod -R u+rwX .                                   # fixes read-only folders if the zip came through Windows
       code .                                             # reopens VS Code inside the project
3. Keep the project in your Linux home (`~/drone_town`), not under `/mnt/c/...` (much faster).
4. WSLg shows the Gazebo window on your Windows desktop. If there is no window: `wsl --update` (PowerShell), `wsl --shutdown`, reopen.

## 3. Launch
    bash check.sh              # optional: checks Gazebo version, display, and that every model/mesh/texture exists
    bash run.sh                # normal launch (first start can take ~1 min)
    bash run.sh --soft         # software rendering: use for a black window or crash (WSL/VM). Slower but works
    bash run.sh --flat         # flat-ground world: use if the heightmap terrain fails to load
In VS Code: `Ctrl+Shift+B` runs the default launch task; `Terminal > Run Task...` lists the others.
Manual equivalent:
    export GZ_SIM_RESOURCE_PATH=$PWD/models
    gz sim -r worlds/drone_town.sdf

## 4. Troubleshooting
| Problem | Fix |
|---|---|
| Black window / crash | `bash run.sh --soft` |
| No window at all (WSL) | `echo $DISPLAY` should print `:0`. Otherwise `wsl --update`, `wsl --shutdown` |
| "unable to find uri" / models missing | run from inside this folder with `bash run.sh` (it sets GZ_SIM_RESOURCE_PATH) |
| Terrain grey or missing | `bash run.sh --flat`; then set absolute `file://` paths in models/terrain/model.sdf |
| Permission denied when editing/adding files | `chmod -R u+rwX .` |
| Very slow | `bash run.sh --soft`, or rebuild trees lighter (section 6) |
| `run.sh: Permission denied` | `bash run.sh` (or `chmod +x run.sh`) |

## 5. Layout (world frame, metres, +x east)
    Roads: x = -60,-20,20,60   y = -40,0,40  (main road y=0, left-hand traffic)
    Blocks (32x32 pads): residential x=-40 | shops+towers x=0 | apartments (y<0) + park (y>0) x=40 | warehouses x=80
    Origin (0,0) = main-road crossing between the shop blocks. Flat ground (z=0) over the town; hills outside.
Spawn a drone above e.g. (0, 0, 2). The GPS origin in the world file is a placeholder: set your lat/lon.

## 6. Regenerate / tweak
    python3 generate_town.py --seed 11       # new terrain / car / hill-forest layout (keeps the Blender trees)
    python3 preview.py                       # quick PNG previews in preview/
    blender -b -P blender_trees.py -- --out models --quality low    # lighter trees (low | med | high)
Trees: `tree_a`, `tree_a_small` (broadleaf), `tree_b`, `tree_b_small` (conifer); `*_far` are lighter copies for the hill forest.
Meshes are OBJ (Z-up, textures beside the mesh); collisions are simple boxes/cylinders so lidar and depth sensors work.
Optional ROS 2: `launch/town.launch.py` (needs ros_gz_sim for Harmonic).
