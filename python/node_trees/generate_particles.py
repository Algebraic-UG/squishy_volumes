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

from typing import Any, ClassVar

from bpy.types import GeometryNodeTree
from nodebpy import TreeBuilder
from nodebpy import geometry as g
from nodebpy.builder import CustomGeometryGroup

from ._shared import names
from ._shared.flags import StoreFlag
from ._shared.inputs import DRIVEN_BY_SIMULATION, parameter_socket
from ._shared.inside import is_inside_object

STIFFNESS = "Stiffness of the material in Pascal, i.e. kg/m/s^2"
PASCAL_PER_MEGAPASCAL = 1e6
KG_PER_M3_PER_G_PER_CM3 = 1e3


class GenerateGrid(CustomGeometryGroup):
    _name = names.versioned("Generate Grid")

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        geometry = tree.inputs.geometry()
        sep = geometry >> g.GetGeometryBundle() >> g.SeparateBundle()

        spacing = sep.items.float("Spacing").output
        random = sep.items.float("Random").output

        with g.Frame("Calculate Extents"):
            bb = geometry >> g.BoundingBox()
            extents = bb.o.max - bb.o.min

        with g.Frame("Point Count, Total and Along XYZ"):
            xyz = extents.scale(1 / spacing)
            x, y, z = [c.to_integer("FLOOR").max(1) for c in xyz]
            xyz = g.CombineXYZ(x, y, z)
            total = x * y * z

        with g.Frame("Normalized Position From Index"):
            i = g.Index().o.index
            normalized_position = g.CombineXYZ(
                i // (y * z),
                i % (y * z) // z,
                i % z,
            )
        with g.Frame("Add Radomness"):
            normalized_position = normalized_position.o.vector + g.RandomValue.vector(
                min=-random,
                max=random,
            )

        with g.Frame("Denormalize Position"):
            redivided = extents / xyz
            position = g.VectorMath.multiply_add(
                redivided,
                normalized_position,
                g.VectorMath.multiply_add(redivided, 0.5, bb.o.min),
            )

        with g.Frame("Generate Points"):
            (
                g.Points(total, position)
                >> g.PointsToVertices()
                >> tree.outputs.geometry()
            )


class SampleParticles(CustomGeometryGroup):
    _name = names.versioned("Sample Particles")

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        geometry = tree.inputs.geometry()
        (
            geometry
            >> GenerateGrid()
            >> g.DeleteGeometry(selection=~is_inside_object(geometry, g.Position()))
            >> tree.outputs.geometry()
        )


def store_fluid_parameters(geometry, bulk_modulus, exponent):
    return (
        geometry
        >> g.StoreNamedAttribute.point.float(
            name=names.inputs.PARTICLE_BULK_MODULUS.name,
            value=bulk_modulus,
        )
        >> g.StoreNamedAttribute.point.integer(
            name=names.inputs.PARTICLE_EXPONENT.name,
            value=exponent,
        )
    )


class ParticleParameters(CustomGeometryGroup):
    _name = names.versioned("Particle Parameters")

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        geometry = tree.inputs.geometry()

        items = (geometry >> g.GetGeometryBundle() >> g.SeparateBundle()).items
        velocity_linear = items.vector("Velocity Linear").output
        velocity_angular = items.vector("Velocity Angular").output
        density = items.float("Density").output
        viscosity_dynamic = items.float("Viscosity Dynamic").output
        viscosity_bulk = items.float("Viscosity Bulk").output
        youngs_modulus = items.float("Young's Modulus").output
        poissons_ratio = items.float("Poissons's Ratio").output
        sand_alpha_value = items.float("Sand Alpha Value").output
        bulk_modulus = items.float("Bulk Modulus").output
        exponent = items.integer("Exponent").output
        material_type = items.integer("Type").output
        viscosity = items.boolean("Viscosity").output
        sand_alpha = items.boolean("Sand Alpha").output
        size = items.float("Size").output
        damage = items.boolean("Damage").output
        failure_strain = items.float("Failure Strain").output
        permanent = items.boolean("Permanent").output
        breaks_into = items.integer("Breaks Into").output
        becomes_fluid = items.boolean("Becomes Fluid").output
        broken_bulk_modulus = items.float("Broken Bulk Modulus").output
        broken_exponent = items.integer("Broken Exponent").output

        trans = g.SelfObject().o.self_object.matrix()
        pos = g.Position().o.position

        with g.Frame("Object Transform"):
            geometry = geometry >> g.StoreNamedAttribute.point.matrix(
                name=names.inputs.PARTICLE_TRANSFORM.name,
                value=trans @ g.CombineTransform(translation=pos),
            )

        with g.Frame("Velocity"):
            geometry = geometry >> g.StoreNamedAttribute.point.vector(
                name=names.inputs.PARTICLE_VELOCITY.name,
                value=velocity_linear
                + velocity_angular.cross(pos.transform_direction(trans)),
            )

        with g.Frame("Common Parameters"):
            geometry = (
                geometry
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_SIZE.name, value=size
                )
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_DENSITY.name,
                    value=density * KG_PER_M3_PER_G_PER_CM3,
                )
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_VISCOSITY_DYNAMIC.name,
                    value=viscosity_dynamic,
                )
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_VISCOSITY_BULK.name, value=viscosity_bulk
                )
            )

        with g.Frame("Solid Parameters"):
            solid = (
                geometry
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_YOUNGS_MODULUS.name,
                    value=youngs_modulus * PASCAL_PER_MEGAPASCAL,
                )
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_POISSONS_RATIO.name,
                    value=poissons_ratio,
                )
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_SAND_ALPHA.name,
                    value=sand_alpha_value,
                )
            )

        with g.Frame("Damage Parameters"):
            solid = damage.switch.geometry(
                false=solid,
                true=solid
                >> g.StoreNamedAttribute.point.float(
                    name=names.inputs.PARTICLE_FAILURE_STRAIN.name,
                    value=failure_strain,
                ),
            )
            solid = becomes_fluid.switch.geometry(
                false=solid,
                true=store_fluid_parameters(
                    solid, broken_bulk_modulus, broken_exponent
                ),
            )

        with g.Frame("Fluid Parameters"):
            fluid = store_fluid_parameters(geometry, bulk_modulus, exponent)

        geometry = g.IndexSwitch.geometry(material_type, [solid, fluid])

        with g.Frame("Flags"):
            geometry = (
                geometry
                >> StoreFlag(flag="IS_SOLID", value=material_type == 0)
                >> StoreFlag(flag="IS_FLUID", value=material_type == 1)
                >> StoreFlag(flag="USE_VISCOSITY", value=viscosity)
                >> StoreFlag(flag="USE_SAND_ALPHA", value=sand_alpha)
                >> StoreFlag(flag="USE_DAMAGE", value=damage)
                >> StoreFlag(flag="DAMAGE_IS_PERMANENT", value=permanent)
                >> StoreFlag(flag="DAMAGE_TO_LIQUID", value=breaks_into == 1)
            )

        geometry >> tree.outputs.geometry()


class GenerateParticles(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Generate Particles")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        with tree.inputs.panel("Sampling"):
            spacing = g.Math.divide(
                value=tree.inputs.float(
                    "Grid Node Size",
                    default_value=0.5,
                    min_value=0.0,
                    subtype="DISTANCE",
                    description=DRIVEN_BY_SIMULATION,
                ),
                value_001=tree.inputs.float(
                    "Sampling Factor",
                    default_value=2.0,
                    min_value=1.0,
                    max_value=10.0,
                    subtype="FACTOR",
                    description="Creates more particles but doesn't change the "
                    "simulation resolution.",
                ),
            )
            sampling_bundle = g.CombineBundle(
                {
                    "Spacing": spacing,
                    "Random": tree.inputs.float(
                        "Random",
                        default_value=0.5,
                        min_value=0.0,
                        max_value=1.0,
                        subtype="FACTOR",
                        description="Control the magnitude of random offsets, "
                        "relative to the particle spacing.",
                    ),
                }
            )

        points = (
            tree.inputs.geometry()
            >> g.SetGeometryBundle(bundle=sampling_bundle)
            >> SampleParticles()
        )

        parameters = {}
        parameters["Size"] = spacing

        with tree.inputs.panel("Initial Parameters"):
            start_frame = tree.inputs.integer(
                "Start Frame", default_value=1, description=DRIVEN_BY_SIMULATION
            )

            parameters["Density"] = parameter_socket(tree, names.parameters.DENSITY)
            type_switch = (
                tree.inputs.menu(
                    name="Type",
                    default_value="Solid",
                    description="Depending on the type, different parameters are "
                    "available.",
                )
                >> g.MenuSwitch.integer()
            )
            is_solid = type_switch.items.new(0, "Solid").output
            is_fluid = type_switch.items.new(1, "Fluid").output

            parameters["Type"] = type_switch.o.output
            parameters["Young's Modulus"] = is_solid.switch.float(
                true=parameter_socket(tree, names.parameters.YOUNGS_MODULUS)
            )
            parameters["Poissons's Ratio"] = is_solid.switch.float(
                true=parameter_socket(
                    tree, names.parameters.POISSONS_RATIO, subtype="FACTOR"
                )
            )
            parameters["Bulk Modulus"] = is_fluid.switch.float(
                true=tree.inputs.float(
                    "Bulk Modulus",
                    default_value=1000.0,
                    min_value=0.0,
                    description=STIFFNESS,
                )
            )
            parameters["Exponent"] = is_fluid.switch.integer(
                true=tree.inputs.integer(
                    "Exponent",
                    default_value=2,
                    min_value=2,
                    description="How sharp resistance to compression ramps up.",
                )
            )

            with tree.inputs.panel(name="Viscosity"):
                viscosity = tree.inputs.boolean(name="Viscosity", is_panel_toggle=True)
                parameters["Viscosity"] = viscosity
                parameters["Viscosity Dynamic"] = viscosity.switch.float(
                    true=tree.inputs.float(
                        "Viscosity Dynamic",
                        default_value=3.0,
                        min_value=0.0,
                        max_value=10.0,
                        description="Shearing resistance in Pascal per second, "
                        "i.e., kg/m/s",
                    )
                )
                parameters["Viscosity Bulk"] = viscosity.switch.float(
                    true=tree.inputs.float(
                        "Viscosity Bulk",
                        default_value=3.0,
                        min_value=0.0,
                        max_value=10.0,
                        description="Volume change resistance in Pascal per "
                        "second, i.e., kg/m/s",
                    )
                )

            with tree.inputs.panel(name="Sand Alpha"):
                sand_alpha = tree.inputs.boolean(
                    name="Sand Alpha", is_panel_toggle=True
                )
                parameters["Sand Alpha"] = sand_alpha
                sand_alpha_value = tree.inputs.float(
                    "Sand Alpha Value",
                    default_value=0.3,
                    min_value=0.0,
                    max_value=1.0,
                    subtype="FACTOR",
                    description="Shear limit before material gives way.",
                )

            with tree.inputs.panel(name="Damage"):
                damage = tree.inputs.boolean(name="Damage", is_panel_toggle=True)
                parameters["Damage"] = damage
                parameters["Failure Strain"] = damage.switch.float(
                    true=tree.inputs.float(
                        "Failure Strain",
                        default_value=1.0,
                        min_value=0.01,
                        description="How much shear the material takes before it "
                        "breaks, independent of its stiffness. "
                        "Pure compression never breaks it.",
                    )
                )
                permanent = tree.inputs.boolean(
                    "Permanent",
                    True,
                    description="Broken particles stay sand or fluid. "
                    "Otherwise they only lose their current deformation.",
                )
                parameters["Permanent"] = damage.switch.boolean(true=permanent)
                breaks_into = (
                    tree.inputs.menu(
                        name="Breaks Into",
                        default_value="Sand",
                        description="Depending on the choice, different parameters "
                        "are available.",
                    )
                    >> g.MenuSwitch.integer()
                )
                into_sand = breaks_into.items.new(0, "Sand").output
                into_fluid = breaks_into.items.new(1, "Fluid").output
                parameters["Breaks Into"] = damage.switch.integer(
                    true=breaks_into.o.output
                )
                broken_sand_alpha = damage.switch.float(
                    true=into_sand.switch.float(
                        true=tree.inputs.float(
                            "Broken Sand Alpha",
                            default_value=0.3,
                            min_value=0.0,
                            max_value=1.0,
                            subtype="FACTOR",
                            description="Shear limit of the broken material. "
                            "Sand Alpha replaces this if it's enabled.",
                        )
                    )
                )
                becomes_fluid = damage.switch.boolean(
                    true=permanent.switch.boolean(true=into_fluid)
                )
                parameters["Becomes Fluid"] = becomes_fluid
                parameters["Broken Bulk Modulus"] = damage.switch.float(
                    true=permanent.switch.float(
                        true=into_fluid.switch.float(
                            true=tree.inputs.float(
                                "Broken Bulk Modulus",
                                default_value=1000.0,
                                min_value=0.0,
                                description=STIFFNESS,
                            )
                        )
                    )
                )
                parameters["Broken Exponent"] = damage.switch.integer(
                    true=permanent.switch.integer(
                        true=into_fluid.switch.integer(
                            true=tree.inputs.integer(
                                "Broken Exponent",
                                default_value=2,
                                min_value=2,
                                description="How sharp resistance to compression "
                                "ramps up.",
                            )
                        )
                    )
                )
                parameters["Sand Alpha Value"] = sand_alpha.switch.float(
                    false=broken_sand_alpha, true=sand_alpha_value
                )

            with tree.inputs.panel(name="Velocity"):
                velocity = tree.inputs.boolean(name="Velocity", is_panel_toggle=True)
                parameters["Velocity"] = velocity
                parameters["Velocity Linear"] = velocity.switch.vector(
                    true=tree.inputs.vector(
                        "Velocity Linear",
                        subtype="VELOCITY",
                        description="Initial linear velocity in world space.",
                    )
                )
                parameters["Velocity Angular"] = velocity.switch.vector(
                    true=tree.inputs.vector(
                        "Velocity Angular",
                        min_value=-10_000.0,
                        max_value=10_000.0,
                        description="Initial angular velocity (wrt. object "
                        "position) in world space.",
                    )
                )

        (
            (
                g.SceneTime().o.frame >> g.Compare.integer.equal(b=start_frame)
            ).o.result.switch.geometry(
                false=points,
                true=points
                >> g.SetGeometryBundle(bundle=g.CombineBundle(parameters))
                >> ParticleParameters(),
            )
            >> tree.outputs.geometry()
        )


ASSET = GenerateParticles
