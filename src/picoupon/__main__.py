"""Command-line interface for picoupon."""

import argparse
from pathlib import Path

from . import Recipe, build, check


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="picoupon", description="Make and inspect microring test coupons."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("build", help="build GDSII, CSV and offline views")
    create.add_argument("recipe", nargs="?", type=Path, help="optional JSON sweep recipe")
    create.add_argument("--out", type=Path, required=True, help="new output directory")
    verify = commands.add_parser("check", help="recheck saved GDSII and device CSV")
    verify.add_argument("folder", type=Path, help="existing build directory")
    args = parser.parse_args()
    try:
        if args.command == "build":
            recipe = Recipe.load(args.recipe) if args.recipe else Recipe()
            report = build(recipe, args.out)
            print(f"Wrote {args.out} (open inspect.html in your browser)")
        else:
            report = check(args.folder)
        n = len(report.devices)
        min_gap = min(row["gap_nm"] for row in report.devices if row["kind"] == "ring")
        clearance = min(row["clearance_below_nm"] for row in report.devices[1:])
        print(
            f"Checked {n - 2} rings, 2 references, {n * 2} ports. "
            f"Min gap {min_gap} nm. Min lane clearance {clearance} nm."
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
