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

from dataclasses import dataclass
from enum import IntEnum

NINTHS = 9
CORNERS = ((0, 0), (NINTHS, 0), (NINTHS, NINTHS), (0, NINTHS))

BASE_CASES = {
    "a": (
        "0 0, 9 0, 0 9, 9 9, 3 3, 3 6, 6 3, 6 6",
        "4 6 7 5, 3 7 6 1, 2 5 7 3, 0 1 6 4, 2 0 4 5",
    ),
    "b": (
        "0 0, 9 0, 0 9, 9 9, 3 0, 6 0, 6 9, 3 9",
        "5 1 3 6, 0 4 7 2, 4 5 6 7",
    ),
    "c": (
        "0 0, 9 0, 0 9, 9 9, 9 3, 9 6, 6 9, 3 9, 3 3, 6 6",
        "9 5 3 6, 5 9 8 4, 7 2 0 8, 6 7 8 9, 4 8 0 1",
    ),
    "d": (
        "0 0, 9 0, 0 9, 9 9, 0 6, 0 3, 3 0, 6 0, 9 3, 9 6, 6 9, 3 9, 3 3, 3 6, 6 3, 6 6",
        (
            "15 9 3 10, 4 13 11 2, 13 15 10 11, 0 6 12 5, 5 12 13 4, 6 7 14 12, "
            "12 14 15 13, 7 1 8 14, 14 8 9 15"
        ),
    ),
    "e": (
        "0 0, 9 0, 0 9, 9 9, 6 9, 3 9, 3 3, 6 3",
        "6 0 1 7, 2 0 6 5, 6 7 4 5, 4 7 1 3",
    ),
    "f": (
        "0 0, 9 0, 0 9, 9 9, 6 9, 3 9, 3 3, 6 3, 9 3, 9 6, 3 5, 3 7, 6 5, 6 7, 0 6, 0 3",
        (
            "7 1 8 12, 6 0 1 7, 9 13 12 8, 7 12 10 6, 11 10 12 13, 4 5 11 13, "
            "3 4 13 9, 0 6 10 15, 10 11 14 15, 5 2 14 11"
        ),
    ),
}
BASE_MASKS = {
    "a": 0b0000,
    "b": 0b0101,
    "c": 0b0110,
    "d": 0b1111,
    "e": 0b0100,
    "f": 0b1110,
}
MASKS = range(16)


class Kind(IntEnum):
    CORNER = 0
    SIDE = 1
    INTERIOR = 2


@dataclass(frozen=True)
class Vertex:
    u: int
    w: int
    kind: Kind
    k: int = 0
    s: int = 0
    t: int = 0


@dataclass(frozen=True)
class Template:
    mask: int
    base: str
    rotation: int
    vertices: tuple[Vertex, ...]
    faces: tuple[tuple[int, ...], ...]
    edges: tuple[tuple[int, int], ...]
    edge_sides: tuple[int | None, ...]


def _numbers(items: str) -> list[tuple[int, ...]]:
    return [tuple(int(n) for n in item.split()) for item in items.split(",")]


def rotate_left(mask: int, steps: int) -> int:
    return ((mask << steps) | (mask >> (4 - steps))) & 0b1111


def _rotate(uw: tuple[int, int], steps: int) -> tuple[int, int]:
    u, w = uw
    for _ in range(steps):
        u, w = NINTHS - w, u
    return u, w


def sides_of(u: int, w: int) -> list[int]:
    return [s for s, on in enumerate((w == 0, u == NINTHS, w == NINTHS, u == 0)) if on]


def third_along(s: int, u: int, w: int) -> int:
    distance = (u, w, NINTHS - u, NINTHS - w)[s]
    return distance // (NINTHS // 3)


def classify_vertex(u: int, w: int) -> Vertex:
    sides = sides_of(u, w)
    if len(sides) == 2:
        return Vertex(u, w, Kind.CORNER, k=CORNERS.index((u, w)))
    if len(sides) == 1:
        s = sides[0]
        return Vertex(u, w, Kind.SIDE, s=s, t=third_along(s, u, w))
    return Vertex(u, w, Kind.INTERIOR)


def edge_side(a: Vertex, b: Vertex) -> int | None:
    common = set(sides_of(a.u, a.w)) & set(sides_of(b.u, b.w))
    return common.pop() if common else None


def _build(mask: int, base: str, rotation: int) -> Template:
    positions, faces = (_numbers(text) for text in BASE_CASES[base])
    vertices = tuple(classify_vertex(*_rotate(p, rotation)) for p in positions)
    edges = sorted(
        {
            tuple(sorted((face[i], face[(i + 1) % len(face)])))
            for face in faces
            for i in range(len(face))
        }
    )
    return Template(
        mask=mask,
        base=base,
        rotation=rotation,
        vertices=vertices,
        faces=tuple(faces),
        edges=tuple(edges),
        edge_sides=tuple(edge_side(vertices[a], vertices[b]) for a, b in edges),
    )


def _template_for(mask: int) -> Template:
    for base, base_mask in BASE_MASKS.items():
        for rotation in range(4):
            if rotate_left(base_mask, rotation) == mask:
                return _build(mask, base, rotation)
    raise ValueError(f"no base case rotates to mask {mask:04b}")


TEMPLATES = tuple(_template_for(mask) for mask in MASKS)
