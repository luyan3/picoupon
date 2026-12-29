"""Build and recheck a silicon photonics test coupon."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from . import view
from .gds import Report, inspect_gds, write_gds
from .model import Recipe

__all__ = ["Recipe", "Report", "build", "check", "inspect_gds", "write_gds"]


def _manifest(report: Report) -> str:
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=report.devices[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(report.devices)
    return stream.getvalue()


def build(recipe: Recipe, output: Path | str) -> Report:
    """Publish a complete bundle to a new directory after GDS readback."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"{output} already exists. Choose a new output path.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        folder = Path(staging) / "coupon"
        folder.mkdir()
        write_gds(folder / "coupon.gds", recipe)
        report = inspect_gds(folder / "coupon.gds", recipe)
        files = {
            "recipe.json": json.dumps(asdict(recipe), indent=2) + "\n",
            "devices.csv": _manifest(report),
            "preview.svg": view.svg(report),
            "inspect.html": view.html(report),
        }
        for name, body in files.items():
            (folder / name).write_text(body, encoding="utf-8", newline="\n")
        folder.rename(output)
    return report


def check(folder: Path | str) -> Report:
    """Recheck the exported geometry and join keys against the saved recipe."""
    folder = Path(folder)
    recipe = Recipe.load(folder / "recipe.json")
    report = inspect_gds(folder / "coupon.gds", recipe)
    if (folder / "devices.csv").read_text(encoding="utf-8-sig") != _manifest(report):
        raise ValueError("devices.csv differs from GDS readback")
    return report
