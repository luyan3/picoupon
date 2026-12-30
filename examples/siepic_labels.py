"""Check SiEPIC measurement-label parsing on the sample GDS, without a PDK or a GUI."""
import csv
import sys
from pathlib import Path
from unittest.mock import patch

import pya

# SiEPIC 0.5.33 normally checks PyPI on import. Keep this example offline.
with patch("requests.get"):
    from SiEPIC.utils import find_automated_measurement_labels


def inspect_labels(layout, layer):
    top = layout.top_cell()
    index = layout.layer(layer, 0)
    it = top.begin_shapes_rec(index)
    count = 0
    while not it.at_end():
        count += it.shape().is_text()
        it.next()
    _, records = find_automated_measurement_labels(
        topcell=top, LayerTextN=index, TECHNOLOGY={"dbu": layout.dbu}, GUI=False
    )
    print(f"{layer}/0 TEXT={count}, records={len(records)}")
    return count, records


def run(docs):
    with (docs / "devices.csv").open(encoding="utf-8", newline="") as f:
        row = next(r for r in csv.DictReader(f) if r["device_id"] == "R10000G180")
    device = row["device_id"]
    x, y = int(row["west_x_nm"]), int(row["port_y_nm"])
    labels = (None, f"opt_TE_1550_{device}", f"opt_TE_1550_ring_{device}",
              f"opt_in_TE_1550_ring_{device}_demo")
    for label in labels:
        layout = pya.Layout()
        layout.read(str(docs / "coupon.gds"))
        assert layout.dbu == 0.001  # nm per database unit = 1
        print(label or "unmodified")
        if label:
            # In-memory syntax test at the bus endpoint. No physical coupler is present.
            text = pya.Text(label, pya.Trans(x, y))
            layout.top_cell().shapes(layout.layer(10, 0)).insert(text)
        count, records = inspect_labels(layout, 10)
        if not label:
            id_count, ids = inspect_labels(layout, 11)
            assert (count, id_count) == (22, 11) and not records and not ids
            continue
        assert count == 23
        (record,) = records
        fields = record["type"], record["deviceID"]
        xy = record["x"], record["y"]
        print(f"type={fields[0]} deviceID={fields[1]} params={record['params']} xy_um={xy}")
        assert xy == (x / 1000, y / 1000)
        assert (record["pol"], record["wavelength"]) == ("TE", "1550")
        expected = ("ring", device) if "_ring_" in label else (device, "comment")
        assert fields == expected
        assert record["params"] == (["demo"] if label.endswith("_demo") else ["comment"])


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[1] / "docs"
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else default)
