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

import argparse
import os
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent
ADDON_TESTS_DIR = TESTS_DIR / "addon"


def parse_arguments():
    parser = argparse.ArgumentParser(prog="in_blender.py")
    parser.add_argument("--zip", required=True)
    parser.add_argument("--squishy-volumes-device", required=True)
    parser.add_argument("--video-dir", type=Path)
    parser.add_argument("--video-preset", choices=["preview", "showcase"])
    parser.add_argument("--write-devices", type=Path)
    parser.add_argument("patterns", nargs="*")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])


def discover_tests(patterns: list[str]) -> unittest.TestSuite:
    loader = unittest.TestLoader()
    if patterns:
        loader.testNamePatterns = [f"*{pattern}*" for pattern in patterns]
    return loader.discover(str(ADDON_TESTS_DIR), top_level_dir=str(TESTS_DIR))


def write_devices(devices_file: Path):
    from addon.bootstrap import ensure_extension_installed
    from addon.support import addon

    ensure_extension_installed()
    identifiers = [device[0] for device in addon().bridge.DETECTED_DEVICES]
    devices_file.write_text("\n".join(identifiers), encoding="utf-8")


def main():
    arguments = parse_arguments()
    os.environ["SQUISHY_VOLUMES_ZIP"] = arguments.zip
    sys.path.insert(0, str(TESTS_DIR))
    if arguments.write_devices:
        write_devices(arguments.write_devices)
        return
    from addon.support import RUN_OPTIONS

    RUN_OPTIONS.device = arguments.squishy_volumes_device
    RUN_OPTIONS.video_dir = arguments.video_dir
    if arguments.video_preset:
        RUN_OPTIONS.video_preset = arguments.video_preset.upper()
    result = unittest.TextTestRunner(verbosity=2).run(
        discover_tests(arguments.patterns)
    )
    sys.exit(0 if result.wasSuccessful() else 1)


main()
