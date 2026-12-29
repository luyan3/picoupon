"""One horizontal bus per measurement. All design arithmetic uses integer nm."""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from itertools import product
from pathlib import Path


@dataclass(frozen=True)
class Lane:
    """The origin of each device cell is its west port."""

    device_id: str
    y_nm: int
    radius_nm: int | None = None
    gap_nm: int | None = None


@dataclass(frozen=True)
class Recipe:
    """Sweep order follows the input lists, from low y to high y."""

    radii_nm: tuple[int, ...] = (6000, 10000, 14000)
    gaps_nm: tuple[int, ...] = (120, 180, 240)
    width_nm: int = 450
    length_nm: int = 220000
    pitch_nm: int = 38000
    clearance_nm: int = 4000
    min_gap_nm: int = 100
    min_radius_nm: int = 4000

    def __post_init__(self) -> None:
        def dimension(name: str, value: int) -> None:
            if type(value) is not int or not 1 <= value <= 5_000_000:
                raise ValueError(f"{name} must be an integer in [1, 5000000] nm")

        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in {"radii_nm", "gaps_nm"}:
                if not isinstance(value, (list, tuple)) or not value:
                    raise ValueError(f"{field.name} must be a nonempty array")
                for item in value:
                    dimension(field.name, item)
                if len(set(value)) != len(value):
                    raise ValueError(f"duplicate value in {field.name}")
                object.__setattr__(self, field.name, tuple(value))
            else:
                dimension(field.name, value)

        if len(self.radii_nm) * len(self.gaps_nm) > 128:
            raise ValueError("select at most 128 rings per coupon")
        if self.width_nm % 2 or self.length_nm % 2:
            raise ValueError("width_nm and length_nm must be even for a 1 nm grid")
        if self.width_nm < 10 or min(self.radii_nm) < self.width_nm:
            raise ValueError("require radius >= width >= 10 nm")
        if min(self.radii_nm) < self.min_radius_nm:
            raise ValueError("centerline radius below min_radius_nm")
        if min(self.gaps_nm) < self.min_gap_nm:
            raise ValueError("coupling gap below min_gap_nm")
        diameter = 2 * max(self.radii_nm) + self.width_nm
        required_length = diameter + 2 * self.clearance_nm
        required_pitch = diameter + self.width_nm + max(self.gaps_nm) + self.clearance_nm
        if self.length_nm < required_length:
            raise ValueError(f"length_nm must be at least {required_length} for end clearance")
        if self.pitch_nm < required_pitch:
            raise ValueError(f"pitch_nm must be at least {required_pitch} for lane clearance")

    @classmethod
    def load(cls, path: Path | str) -> Recipe:
        def unique(pairs):
            data = {}
            for key, value in pairs:
                if key in data:
                    raise ValueError(f"duplicate recipe key {key!r}")
                data[key] = value
            return data

        data = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        if not isinstance(data, dict):
            raise TypeError("recipe must be a JSON object")
        unknown = set(data) - {field.name for field in fields(cls)}
        if unknown:
            raise ValueError("unknown recipe keys: " + ", ".join(sorted(unknown)))
        return cls(**data)

    def lanes(self) -> list[Lane]:
        rows = [Lane("REF_LO", 0)]
        for r, g in product(self.radii_nm, self.gaps_nm):
            rows.append(Lane(f"R{r}G{g}", len(rows) * self.pitch_nm, r, g))
        rows.append(Lane("REF_HI", len(rows) * self.pitch_nm))
        return rows
