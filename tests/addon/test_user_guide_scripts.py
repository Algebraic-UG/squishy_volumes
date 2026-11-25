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

import runpy
from pathlib import Path

from .support import AddonTestCase, api

USER_GUIDE_SOURCE = Path(__file__).resolve().parents[2] / "user-guide" / "src"


class MinimalScriptTest(AddonTestCase):
    def test_bakes_ten_frames(self):
        runpy.run_path(str(USER_GUIDE_SOURCE / "scripting" / "jelly.py"))

        sim_obj = api().find_simulation_by_name("Jelly")
        self.assertEqual(api().baked_frames(sim_obj), 10)
        self.assertEqual(api().bake_errors(sim_obj), [])
        self.assertEqual(len(api().input_objects(sim_obj)), 2)
