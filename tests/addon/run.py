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
# dependencies = []
# ///

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from bootstrap import newest_extension_zip

TESTS_DIR = Path(__file__).resolve().parent
GUIDE_VIDEO_DIR = TESTS_DIR.parents[1] / "user-guide" / "src" / "simulation_inputs"
GUIDE_PARAMETERS = ("youngs_modulus", "poissons_ratio")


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
        "--device",
        default="CPU",
        help="compute device identifier the baking tests simulate on (default: CPU)",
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
    return parser.parse_args()


def video_arguments(video_dir: Path | None, video_preset: str) -> list[str]:
    if video_dir is None:
        return []
    video_dir.mkdir(parents=True, exist_ok=True)
    return ["--video-dir", str(video_dir.resolve()), "--video-preset", video_preset]


def run_in_blender(blender: str, test_arguments: list[str]) -> int:
    with tempfile.TemporaryDirectory(prefix="squishy_volumes_user_") as user_dir:
        command = [
            blender,
            "--background",
            "--factory-startup",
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
        return subprocess.run(command, env=environment, check=False).returncode


def copy_into_guide(video_dir: Path):
    GUIDE_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    for parameter in GUIDE_PARAMETERS:
        [video] = (video_dir / "parameters").glob(f"{parameter}_*.mp4")
        shutil.copyfile(video, GUIDE_VIDEO_DIR / f"{parameter}.mp4")


def test_arguments(arguments, video_dir: Path | None, patterns: list[str]) -> list[str]:
    zip_path = arguments.zip or newest_extension_zip()
    return [
        "--zip",
        str(zip_path.resolve()),
        "--device",
        arguments.device,
        *video_arguments(video_dir, arguments.video_preset),
        *patterns,
    ]


def update_user_guide(arguments) -> int:
    with tempfile.TemporaryDirectory(prefix="squishy_volumes_videos_") as video_dir:
        exit_code = run_in_blender(
            arguments.blender,
            test_arguments(arguments, Path(video_dir), ["test_parameter_videos"]),
        )
        if exit_code == 0:
            copy_into_guide(Path(video_dir))
        return exit_code


if __name__ == "__main__":
    arguments = parse_arguments()
    if arguments.update_user_guide:
        sys.exit(update_user_guide(arguments))
    sys.exit(
        run_in_blender(
            arguments.blender,
            test_arguments(arguments, arguments.video_dir, arguments.patterns),
        )
    )
