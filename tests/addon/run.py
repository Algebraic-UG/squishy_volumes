# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of the Squishy Volumes extension.
# Copyright (C) 2025-2026  Algebraic UG (haftungsbeschränkt)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

# /// script
# requires-python = ">=3.11"
# dependencies = ["argcomplete==3.9.3"]
# ///

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import argcomplete
from bootstrap import newest_extension_zip

TESTS_DIR = Path(__file__).resolve().parent
BLENDER_BACKENDS = ["opengl", "vulkan"]
BLENDER_DEVICE_LINE = re.compile(r"\s*\d+\s+([0-9a-f]+/[0-9a-f]+/[0-9a-f]+)\s+(.+)")
GUIDE_VIDEO_DIR = TESTS_DIR.parents[1] / "user-guide" / "src" / "simulation_inputs"


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Run the addon tests in headless Blender "
        "against a built extension zip, using a throwaway Blender user directory."
    )
    parser.add_argument(
        "--zip",
        type=Path,
        help="extension zip (default: the newest one scripts/rebuild_zip.sh built)",
    )
    parser.add_argument(
        "--blender",
        default=os.environ.get("BLENDER", "blender"),
        help="Blender executable (default: $BLENDER or blender)",
    )
    parser.add_argument(
        "--squishy-volumes-device",
        default="CPU",
        help="device the baking tests simulate on, see --list-devices (default: CPU)",
    ).completer = complete_squishy_volumes_device
    parser.add_argument(
        "--blender-backend",
        choices=BLENDER_BACKENDS,
        help="GPU backend Blender renders with (default: Blender's own choice)",
    )
    parser.add_argument(
        "--blender-device",
        help="ID of the GPU Blender renders on, see --list-devices; "
        "only used with the vulkan backend (default: Blender's own choice)",
    ).completer = complete_blender_device
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="only print the available values for --blender-backend, "
        "--blender-device and --squishy-volumes-device",
    )
    parser.add_argument(
        "--video-dir",
        type=Path,
        help="also render the video tests into this directory",
    )
    parser.add_argument(
        "--video-preset",
        choices=["preview", "showcase"],
        default="preview",
        help="render preset of the video tests (default: preview)",
    )
    parser.add_argument(
        "--update-user-guide",
        action="store_true",
        help="only render the parameter videos "
        "and copy their side-by-side comparisons into the user guide",
    )
    parser.add_argument(
        "patterns",
        nargs="*",
        help="only run tests whose name contains one of these patterns",
    )
    argcomplete.autocomplete(parser)
    return parser.parse_args()


def video_arguments(video_dir: Path | None, video_preset: str) -> list[str]:
    if video_dir is None:
        return []
    video_dir.mkdir(parents=True, exist_ok=True)
    return ["--video-dir", str(video_dir.resolve()), "--video-preset", video_preset]


def blender_command(blender: str, backend: str | None, device: str | None) -> list[str]:
    command = [os.path.expanduser(blender), "--background", "--factory-startup"]
    if backend:
        command += ["--gpu-backend", backend]
    if device:
        command += ["--gpu-device", device]
    return command


def run_in_blender(arguments, test_arguments: list[str], stdout=None) -> int:
    with tempfile.TemporaryDirectory(prefix="squishy_volumes_user_") as user_dir:
        command = [
            *blender_command(
                arguments.blender, arguments.blender_backend, arguments.blender_device
            ),
            "--python-exit-code",
            "1",
            "--python",
            str(TESTS_DIR / "in_blender.py"),
            "--",
            *test_arguments,
        ]
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith("SQUISHY_VOLUMES_")
            and name != "LP_NATIVE_VECTOR_WIDTH"
        }
        environment["BLENDER_USER_RESOURCES"] = user_dir
        return subprocess.run(
            command, env=environment, stdout=stdout, check=False
        ).returncode


def copy_into_guide(video_dir: Path):
    GUIDE_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    for video in video_dir.glob("*.mp4"):
        parameter, _frames = video.stem.rsplit("_", 1)
        shutil.copyfile(video, GUIDE_VIDEO_DIR / f"{parameter}.mp4")


def test_arguments(arguments, video_dir: Path | None, patterns: list[str]) -> list[str]:
    zip_path = arguments.zip or newest_extension_zip()
    return [
        "--zip",
        str(zip_path.resolve()),
        "--squishy-volumes-device",
        arguments.squishy_volumes_device,
        *video_arguments(video_dir, arguments.video_preset),
        *patterns,
    ]


def update_user_guide(arguments) -> int:
    with tempfile.TemporaryDirectory(prefix="squishy_volumes_videos_") as video_dir:
        exit_code = run_in_blender(
            arguments,
            test_arguments(arguments, Path(video_dir), ["test_parameter_videos"]),
        )
        if exit_code == 0:
            copy_into_guide(Path(video_dir))
        return exit_code


def blender_devices(blender: str) -> dict[str, str]:
    listing = subprocess.run(
        blender_command(blender, "vulkan", "help"),
        stdout=subprocess.PIPE,
        text=True,
        check=True,
    ).stdout
    matches = map(BLENDER_DEVICE_LINE.fullmatch, listing.splitlines())
    return {match[1]: match[2] for match in matches if match}


def squishy_volumes_devices(arguments) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="squishy_volumes_devices_") as directory:
        devices_file = Path(directory) / "devices.txt"
        exit_code = run_in_blender(
            arguments,
            [
                *test_arguments(arguments, None, []),
                "--write-devices",
                str(devices_file),
            ],
            stdout=subprocess.DEVNULL,
        )
        if exit_code != 0:
            sys.exit(exit_code)
        return devices_file.read_text(encoding="utf-8").splitlines()


def complete_blender_device(parsed_args, **_):
    return blender_devices(parsed_args.blender)


def complete_squishy_volumes_device(parsed_args, **_):
    return squishy_volumes_devices(parsed_args)


def list_devices(arguments):
    print("--blender-backend")
    for backend in BLENDER_BACKENDS:
        print(f"  {backend}")
    print("--blender-device (vulkan only)")
    for identifier, name in blender_devices(arguments.blender).items():
        print(f"  {identifier}  {name}")
    print("--squishy-volumes-device")
    for device in squishy_volumes_devices(arguments):
        print(f"  {device}")


if __name__ == "__main__":
    arguments = parse_arguments()
    if arguments.list_devices:
        list_devices(arguments)
        sys.exit()
    if arguments.update_user_guide:
        sys.exit(update_user_guide(arguments))
    sys.exit(
        run_in_blender(
            arguments,
            test_arguments(arguments, arguments.video_dir, arguments.patterns),
        )
    )
