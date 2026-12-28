import os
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
