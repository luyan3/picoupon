"""Run as a standalone script with gdsfactory==9.51.0 and the bundled docs/ pair."""
import csv
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import gdsfactory as gf
from gdsfactory.gpdk import get_generic_pdk


def labels(cell, layer):
    return Counter((t.string, round(t.x * 1000), round(t.y * 1000))
                   for t in cell.get_labels((layer, 0), recursive=True))


def run(docs, out):
    get_generic_pdk().activate()
    coupon = gf.import_gds(docs / "coupon.gds")
    with (docs / "devices.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    local = {}
    for r in rows:
        y, width = int(r["port_y_nm"]), int(r["width_nm"])
        for side, suffix in (("west", ".W"), ("east", ".E")):
            tag = r["device_id"] + suffix
            x, deg = int(r[side + "_x_nm"]), int(r[side + "_deg"])
            local[tag] = x, y, deg, width
    ids = Counter(r["device_id"] for r in rows)
    assert len(local) == 2 * len(rows) and len(coupon.ports) == 0
    assert Counter(t.string for t in coupon.get_labels((11, 0))) == ids
    assert labels(coupon, 10) == Counter((k, x, y) for k, (x, y, _, _) in local.items())
    print(f"source ports={len(coupon.ports)} port_text={len(local)} id_text={ids.total()}")

    for tag, (x, y, deg, width) in local.items():
        coupon.add_port(name=tag, center=(x / 1000, y / 1000), orientation=deg,
                        width=width / 1000, layer=(1, 0))

    top = gf.Component("TWO_COUPONS")
    expected, text = {}, Counter()
    for key, angle, dx, dy in [("A", 0, 100, 50), ("B", 90, 800, 100)]:
        ref = top.add_ref(coupon, name=key)
        ref.drotate(angle).dmove((dx, dy))
        top.add_ports(ref.ports, prefix=key + "_")
        # Compute world coordinates independently in integer nm for these two rotations.
        for tag, (x, y, deg, width) in local.items():
            if angle == 90:
                x, y = -y, x
            x, y = x + dx * 1000, y + dy * 1000
            expected[key + "_" + tag] = x, y, (deg + angle) % 360, width
            text[tag, x, y] += 1

    files = {}
    for flat in (False, True):
        if flat:
            top.flatten()
        for meta in (False, True):
            path = out / f"flat_{flat}_meta_{meta}.gds"
            files[flat, meta] = top.write_gds(path, with_metadata=meta)

    for (flat, meta), path in files.items():
        gf.clear_cache()  # Standalone process only. Clear previous cells before each import.
        cell = gf.import_gds(path)
        ports = {p.name: (round(p.x * 1000), round(p.y * 1000),
                          p.orientation, round(p.width * 1000)) for p in cell.ports}
        assert len(cell.insts) == (0 if flat else 2)
        assert ports == (expected if meta else {})
        port_text = labels(cell, 10)
        id_text = Counter(t.string for t in cell.get_labels((11, 0)))
        assert port_text == text and id_text == ids + ids
        print(f"{flat=} {meta=} refs={len(cell.insts)} ports={len(ports)} "
              f"port_text={port_text.total()} id_text={id_text.total()}")
        if flat and meta:
            for key in ("A", "B"):
                for suffix in (".W", ".E"):
                    name = key + "_R10000G180" + suffix
                    x, y, deg, width = ports[name]
                    print(f"{name} ({x/1000:g}, {y/1000:g}) um, {deg:g} deg, {width} nm")


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[1] / "docs"
    docs = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    with TemporaryDirectory() as folder:
        run(docs, Path(folder))
