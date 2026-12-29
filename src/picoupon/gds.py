"""Generate hierarchical GDSII and check the serialized, snapped geometry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import acos, ceil, isclose, pi
from pathlib import Path

import gdstk
import numpy as np

from .model import Lane, Recipe

CORE, PORT, ID = 1, 10, 11


def _sectors(radius: int, width: int):
    """Simple closed sectors. Exact cardinal points fix the coupling gap."""
    outer, inner = radius + width // 2, radius - width // 2
    # Max sagitta 0.5 nm before rounding. Make four identical quadrants
    # with <= 90 arc segments per sector (<= 182 polygon vertices).
    quarter = ceil((pi / 4) / acos(1 - 0.5 / outer))
    divisions = ceil(quarter / 90)
    points = ceil(quarter / divisions)
    angles = np.linspace(0, 2 * pi, 4 * divisions * points + 1)
    xy = np.column_stack((np.cos(angles), np.sin(angles)))
    for start in range(0, len(xy) - 1, points):
        arc = xy[start : start + points + 1]
        # Suppress trig roundoff at half-grid ties before nearest-even snapping.
        vertices = np.vstack((outer * arc, inner * arc[::-1]))
        yield np.rint(np.round(vertices, decimals=7)).astype(np.int64)


def _bus(recipe: Recipe) -> np.ndarray:
    h, length = recipe.width_nm // 2, recipe.length_nm
    return np.array([[0, -h], [length, -h], [length, h], [0, h]])


def _origin(recipe: Recipe, lane: Lane) -> tuple[int, int]:
    return recipe.length_nm // 2, lane.radius_nm + recipe.width_nm + lane.gap_nm


def _labels(recipe: Recipe, lane: Lane):
    return [
        (lane.device_id + ".W", PORT, (0, 0)),
        (lane.device_id + ".E", PORT, (recipe.length_nm, 0)),
        (lane.device_id, ID, (recipe.length_nm // 4, recipe.width_nm // 2 + 1000)),
    ]


def write_gds(path: Path | str, recipe: Recipe) -> None:
    """Write the geometry only. Use build() for a checked package."""
    lib = gdstk.Library(name="PICOUPON", unit=1e-6, precision=1e-9)
    top = lib.new_cell("COUPON")
    bus = lib.new_cell("BUS")
    bus.add(gdstk.Polygon(_bus(recipe) / 1000, layer=CORE))
    rings = {}
    for radius in recipe.radii_nm:
        master = lib.new_cell(f"R{radius}")
        for sector in _sectors(radius, recipe.width_nm):
            master.add(gdstk.Polygon(sector / 1000, layer=CORE))
        rings[radius] = master
    for lane in recipe.lanes():
        device = lib.new_cell(lane.device_id)
        device.add(gdstk.Reference(bus))
        if lane.radius_nm is not None:
            x, y = _origin(recipe, lane)
            device.add(gdstk.Reference(rings[lane.radius_nm], (x / 1000, y / 1000)))
        for text, layer, (x, y) in _labels(recipe, lane):
            device.add(gdstk.Label(text, (x / 1000, y / 1000), layer=layer))
        top.add(gdstk.Reference(device, (0, lane.y_nm / 1000)))
    lib.write_gds(path, timestamp=datetime(2000, 1, 1))


@dataclass
class Report:
    """Readback geometry is in local cell coordinates, in integer nm."""

    recipe: Recipe
    bus: np.ndarray
    rings: dict[int, list[np.ndarray]]
    devices: list[dict]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(f"GDS check failed: {message}")


def _nm(values) -> np.ndarray:
    raw = np.asarray(values) * 1000
    rounded = np.rint(raw)
    _require(np.allclose(raw, rounded, atol=1e-5, rtol=0), "off-grid coordinate")
    return rounded.astype(np.int64)


def _verify_cell(cell, references, labels, polygons) -> list[np.ndarray]:
    name = cell.name
    _require(not cell.paths, f"{name} unexpected path")
    found = {}
    for ref in cell.references:
        _require(
            ref.magnification == 1
            and ref.rotation == 0
            and not ref.x_reflection
            and not ref.repetition.size,
            f"{name} reference transform",
        )
        found[ref.cell_name] = tuple(_nm(ref.origin))
    _require(len(found) == len(cell.references) and found == references, f"{name} placement")
    read_labels = [(l.text, l.layer, tuple(_nm(l.origin))) for l in cell.labels]
    _require(
        sorted(read_labels) == sorted(labels)
        and all(
            label.texttype == 0
            and label.anchor == "o"
            and label.magnification == 1
            and label.rotation == 0
            and not label.x_reflection
            and not label.repetition.size
            for label in cell.labels
        ),
        f"{name} labels",
    )
    _require(len(cell.polygons) == len(polygons), f"{name} polygon count")
    actual = []
    for polygon, expected in zip(cell.polygons, polygons):
        _require((polygon.layer, polygon.datatype) == (CORE, 0), f"{name} core layer")
        points = _nm(polygon.points)
        _require(np.array_equal(points, expected), f"{name} polygon vertices")
        actual.append(points)
    return actual


def inspect_gds(path: Path | str, recipe: Recipe) -> Report:
    """Check our generator's hierarchy, then measure the placed device extents."""
    lib = gdstk.read_gds(path)
    _require(isclose(lib.unit, 1e-6) and isclose(lib.precision, 1e-9), "units")
    lanes = recipe.lanes()
    cells = {c.name: c for c in lib.cells}
    expected = {"COUPON", "BUS", *(f"R{r}" for r in recipe.radii_nm)}
    expected.update(lane.device_id for lane in lanes)
    _require(set(cells) == expected and len(lib.cells) == len(expected), "cell names")
    placements = {lane.device_id: (0, lane.y_nm) for lane in lanes}
    _verify_cell(cells["COUPON"], placements, [], [])
    (bus,) = _verify_cell(cells["BUS"], {}, [], [_bus(recipe)])
    rings = {
        r: _verify_cell(cells[f"R{r}"], {}, [], list(_sectors(r, recipe.width_nm)))
        for r in recipe.radii_nm
    }
    refs = {ref.cell_name: ref for ref in cells["COUPON"].references}
    devices = []
    last_top = None
    for lane in lanes:
        radius = lane.radius_nm
        subcells = {"BUS": (0, 0)}
        if radius is not None:
            subcells[f"R{radius}"] = _origin(recipe, lane)
        name = lane.device_id
        _verify_cell(cells[name], subcells, _labels(recipe, lane), [])
        # Measure the flattened top-level reference, rather than copying nominal
        # dimensions into the manifest. Only the bus spans both end faces.
        shapes = [_nm(p.points) for p in refs[name].get_polygons()]
        buses = [p for p in shapes if p[:, 0].min() == 0]
        _require(len(buses) == 1, f"{name} bus count")
        west, bottom = buses[0].min(axis=0).tolist()
        east, top = buses[0].max(axis=0).tolist()
        ring = [p for p in shapes if p[:, 0].min() > 0]
        gap = cx = cy = end_clearance = None
        lane_top = top
        if radius is not None:
            vertices = np.vstack(ring)
            x0, y0 = vertices.min(axis=0).tolist()
            x1, lane_top = vertices.max(axis=0).tolist()
            cx, cy = (x0 + x1) // 2, (y0 + lane_top) // 2
            end_clearance = min(x0 - west, east - x1)
            gap = y0 - top
            _require(gap == lane.gap_nm and gap >= recipe.min_gap_nm, f"{name} gap")
            _require(end_clearance >= recipe.clearance_nm, f"{name} end clearance")
            diameter = 2 * radius + recipe.width_nm
            _require(x1 - x0 == lane_top - y0 == diameter, f"{name} outer diameter")
        below = None if last_top is None else bottom - last_top
        _require(below is None or below >= recipe.clearance_nm, f"{name} lane clearance")
        last_top = lane_top
        devices.append(
            {
                "device_id": name,
                "kind": "ring" if radius else "reference",
                "radius_nm": radius,
                "gap_nm": gap,
                "width_nm": top - bottom,
                "center_x_nm": cx,
                "center_y_nm": cy,
                "west_x_nm": west,
                "east_x_nm": east,
                "port_y_nm": (bottom + top) // 2,
                "west_deg": 180,
                "east_deg": 0,
                "clearance_below_nm": below,
                "end_clearance_nm": end_clearance,
            }
        )
    return Report(recipe, bus, rings, devices)
