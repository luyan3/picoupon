import csv
import subprocess
import sys
import xml.etree.ElementTree as ET
from math import pi
from pathlib import Path

import gdstk
import numpy as np
import pytest

from picoupon import Recipe, build, check, inspect_gds, view, write_gds

ROOT = Path(__file__).resolve().parents[1]


def test_checked_in_example():
    folder = ROOT / "docs"
    report = check(folder)
    assert report.recipe == Recipe.load(ROOT / "examples" / "sweep.json")
    html = (folder / "index.html").read_text(encoding="utf-8")
    assert 'href="coupon.gds" download' in html
    assert html.count("data-lane=") == len(report.devices)
    assert html == view.html(report)
    assert (folder / "preview.svg").read_text(encoding="utf-8") == view.svg(report)


def test_loupe_same_scale_and_gap_matches_readback():
    """The measured white edges must be the indicated distance apart."""
    report = check(ROOT / "docs")
    scales = set()
    for d in report.devices[1:-1]:
        detail = ET.fromstring(
            f'<svg xmlns:xlink="http://www.w3.org/1999/xlink">'
            f"{view._drawing(d, report.recipe)}</svg>"
        )
        lens = detail.find(".//*[@class='lens']")
        ring, bus = lens.findall(".//use")

        def scale_and_y(node):
            parts = node.attrib["transform"].replace(")", "").split()
            return float(parts[2].split("(")[1]), float(parts[1])

        scale, ring_y = scale_and_y(ring)
        bus_scale, bus_y = scale_and_y(bus)
        assert scale == bus_scale
        scales.add(scale)
        bottom_edge = ring_y + scale * (d["radius_nm"] + d["width_nm"] / 2)
        top_edge = bus_y - scale * d["width_nm"] / 2
        assert (top_edge - bottom_edge) / scale == pytest.approx(d["gap_nm"], abs=0.001)
        assert (top_edge + bottom_edge) / 2 == pytest.approx(264)
    assert len(scales) == 1


def test_full_bundle(tmp_path):
    out = tmp_path / "demo"
    recipe = Recipe.load(ROOT / "examples" / "sweep.json")
    assert recipe == Recipe()
    built = build(recipe, out)
    assert check(out).devices == built.devices
    assert Recipe.load(out / "recipe.json") == recipe
    with (out / "devices.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 11
    assert [r["device_id"] for r in rows if not r["gap_nm"]] == ["REF_LO", "REF_HI"]
    assert rows[5]["device_id"] == "R10000G180"
    assert rows[5]["port_y_nm"] == "190000"
    assert rows[5]["center_y_nm"] == "200630"
    assert rows[-1]["clearance_below_nm"] == "8860"
    assert all(r["east_x_nm"] == "220000" and r["west_x_nm"] == "0" for r in rows)
    with pytest.raises(FileExistsError, match="already exists"):
        build(Recipe(), out)


def test_serialized_hierarchy_grid_and_boundaries(tmp_path):
    path = tmp_path / "layout.gds"
    recipe = Recipe(radii_nm=(11213, 5237), gaps_nm=(175, 131), width_nm=492)
    write_gds(path, recipe)
    lib = gdstk.read_gds(path)
    assert len(lib.top_level()) == 1
    top = lib.top_level()[0]
    assert top.name == "COUPON"
    assert lib.unit == pytest.approx(1e-6)
    assert lib.precision == pytest.approx(1e-9)
    assert len(top.references) == 6
    ports = [l for l in top.get_labels() if l.layer == 10]
    assert len(ports) == 12
    assert len({l.text for l in ports}) == len(ports)
    for i, ref in enumerate(top.references):
        y = i * 38
        assert ref.origin == pytest.approx((0, y))
        labels = {l.text: l.origin for l in ports}
        assert labels[ref.cell_name + ".W"] == pytest.approx((0, y))
        assert labels[ref.cell_name + ".E"] == pytest.approx((220, y))
        polygons = ref.get_polygons()
        assert all((p.layer, p.datatype) == (1, 0) for p in polygons)
        for p in polygons:
            assert len(p.points) <= 182
            np.testing.assert_allclose(p.points * 1000, np.rint(p.points * 1000), atol=1e-7)
        if i in (0, 5):
            assert len(polygons) == 1
            continue
        radius = (11213, 5237)[(i - 1) // 2]
        gap = (175, 131)[(i - 1) % 2]
        ring = [p for p in polygons if p.bounding_box()[0][0] > 0]
        # Independently use minimum ring y, known bus y and width to recover the gap.
        assert min(p.bounding_box()[0][1] for p in ring) == pytest.approx(y + 0.246 + gap / 1000)
        assert sum(p.area() for p in ring) == pytest.approx(2 * pi * radius * 492e-6, rel=0.001)
        center = np.array([110000, y * 1000 + 492 + radius + gap])
        for p in ring:
            distances = np.linalg.norm(p.points * 1000 - center, axis=1)
            np.testing.assert_allclose(abs(distances - radius), 246, atol=0.71)


def test_rule_boundary_exactly_accepted(tmp_path):
    config = Recipe(radii_nm=(5000,), gaps_nm=(101,), width_nm=500, length_nm=18500, pitch_nm=15101)
    report = build(config, tmp_path / "tight")
    assert report.devices[1]["end_clearance_nm"] == config.clearance_nm
    assert report.devices[2]["clearance_below_nm"] == config.clearance_nm


@pytest.mark.parametrize(
    "kwargs,reason",
    [
        ({"width_nm": 451}, "even"),
        ({"length_nm": 230001}, "even"),
        ({"width_nm": True}, "integer"),
        ({"radii_nm": [6.5]}, "integer"),
        ({"radii_nm": [3999]}, "min_radius_nm"),
        ({"radii_nm": []}, "nonempty"),
        ({"gaps_nm": [101, 101]}, "duplicate"),
        ({"gaps_nm": [99]}, "min_gap_nm"),
        ({"pitch_nm": 33139}, "pitch_nm must be at least 33140"),
        ({"length_nm": 36448}, "length_nm must be at least 36450"),
        ({"clearance_nm": -1}, "integer"),
        ({"gaps_nm": list(range(100, 150))}, "128 rings"),
        ({"width_nm": 14000}, "radius >= width"),
    ],
)
def test_reject_invalid_recipe(kwargs, reason):
    with pytest.raises(ValueError, match=reason):
        Recipe(**kwargs)


@pytest.mark.parametrize("data", ['{"gap_nm": [199]}', '{"pitch_nm": 3, "pitch_nm": 4}', "[]"])
def test_reject_json_errors(tmp_path, data):
    path = tmp_path / "recipe.json"
    path.write_text(data)
    with pytest.raises((TypeError, ValueError)):
        Recipe.load(path)


@pytest.mark.parametrize(
    "corruption,reason",
    [
        ("placement", "placement"),
        ("width", "vertices"),
        ("label", "labels"),
        ("rotated_label", "labels"),
        ("scaled_label", "labels"),
        ("shifted_anchor", "labels"),
        ("mirror", "transform"),
        ("layer", "core layer"),
        ("extra", "cell names"),
    ],
)
def test_reject_gds_changes(tmp_path, corruption, reason):
    path = tmp_path / "altered.gds"
    write_gds(path, Recipe())
    lib = gdstk.read_gds(path)
    if corruption == "placement":
        lib["R6000G120"].references[1].origin = (110, 6.571)
    elif corruption == "width":
        lib["BUS"].polygons[0].scale(1, 1.1)
    elif corruption == "label":
        lib["R6000G120"].labels[0].text = "wrong"
    elif corruption == "rotated_label":
        lib["R6000G120"].labels[0].rotation = 0.1
    elif corruption == "scaled_label":
        lib["R6000G120"].labels[1].magnification = 2
    elif corruption == "shifted_anchor":
        lib["R6000G120"].labels[0].anchor = "ne"
    elif corruption == "mirror":
        lib["COUPON"].references[1].x_reflection = True
    elif corruption == "layer":
        lib["R6000"].polygons[0].layer = 17
    else:
        lib.new_cell("EXTRA")
    lib.write_gds(path)
    with pytest.raises(ValueError, match=reason):
        inspect_gds(path, Recipe())


def test_reject_stale_csv(tmp_path):
    folder = tmp_path / "coupon"
    build(Recipe(), folder)
    csv_path = folder / "devices.csv"
    csv_path.write_text(csv_path.read_text().replace("R6000G120", "wrong"))
    with pytest.raises(ValueError, match="devices.csv"):
        check(folder)


def test_preview_matches_polygon_and_contains_offline_controls(tmp_path):
    folder = tmp_path / "preview"
    report = build(Recipe.load(ROOT / "examples" / "single.json"), folder)
    root = ET.parse(folder / "preview.svg")
    ring = root.find(".//*[@id='r8000']")
    assert ring is not None
    assert ring.get("d").count("M") == len(report.rings[8000])
    assert ring.get("d").startswith("M8225,0 ")
    controls = (folder / "inspect.html").read_text(encoding="utf-8")
    assert "<script src" not in controls
    for row in report.devices:
        assert f'data-lane="{row["device_id"]}"' in controls
        assert f'data-detail="{row["device_id"]}"' in controls


def test_repeated_builds_match_bytes(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    build(Recipe(), a)
    build(Recipe(), b)
    for path in a.iterdir():
        assert path.read_bytes() == (b / path.name).read_bytes()


def test_cli(tmp_path):
    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "picoupon", *args], check=False, capture_output=True, text=True
        )

    out = tmp_path / "out"
    result = run("build", "--out", out)
    assert result.returncode == 0, result.stderr
    assert "Min gap 120 nm" in run("check", out).stdout
    rejected = run("build", "--out", out)
    assert rejected.returncode != 0 and "already exists" in rejected.stderr


def test_independent_klayout_topology(tmp_path):
    db = pytest.importorskip("klayout.db")
    path = tmp_path / "layout.gds"
    write_gds(path, Recipe())
    layout = db.Layout()
    layout.read(str(path))
    assert layout.dbu == pytest.approx(0.001)
    merged = db.Region(layout.top_cell().begin_shapes_rec(layout.layer(1, 0))).merged()
    # One connected silicon shape per bus or ring. Each ring encloses one hole.
    assert merged.size() == 20
    assert sorted(p.holes() for p in merged.each()) == [0] * 11 + [1] * 9
    device = db.Region(layout.cell("R10000G180").begin_shapes_rec(layout.layer(1, 0))).merged()
    bus, ring = sorted(device.each(), key=lambda p: p.holes())
    assert ring.bbox().bottom - bus.bbox().top == 180
