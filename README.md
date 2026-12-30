# picoupon

[Inspect the layout](https://luyan3.github.io/picoupon/?lang=en) · [在线查看版图](https://luyan3.github.io/picoupon/?lang=zh) · [中文指南](#中文指南) · [8 photonics labs · 硅光实验手册](https://luyan3.github.io/mzi-studio/labs/#picoupon)

Select **R10000G180** in the port map. Its name encodes a 10 µm centreline radius and a 180 nm coupling gap. The drawing shows the polygon edges that define the gap. The CSV gives the coordinates of both ports under that same ID.

picoupon builds a silicon photonics test coupon from a JSON recipe. Each microring has its own bus, with one straight reference at each end of the sweep. The program reads back the GDSII file to create the CSV and both drawings.

[![The port map, dimensioned microring and a magnified 180 nm gap between the ring and bus](docs/inspector.png)](https://luyan3.github.io/picoupon/)

[Example GDSII](docs/coupon.gds) · [Device CSV](docs/devices.csv) · [Recipe](docs/recipe.json) · [Vector drawing](docs/preview.svg) · [Offline inspector](docs/index.html)

[How do you keep scans from different coupons apart?](https://github.com/luyan3/picoupon/issues/1) · 不同测试片有同名微环，光谱文件怎么存？

## Try the example

Open `docs/index.html` locally. Click a row or use ↑ and ↓ to change devices. The port map runs from high to low y. Its strokes are enlarged and rows spaced for readability. With the map focused, Home and End select the straight references.

Select **Gap** and step through the three 10 µm rings. The magnifier holds its scale as the gap changes from 240 to 180 to 120 nm. **Ring** fits each device separately. **Both** links the two views, and **Dimensions** toggles the construction lines. Use the white scale bars to read distances. The blue grid is a drawing aid. The ring and bus both belong to core layer 1/0.

To generate a new coupon, run these commands from the repository root in a Python 3.10+ environment.

```sh
python -m pip install .
picoupon build examples/sweep.json --out demo
picoupon check demo
```

Open `demo/inspect.html` in a browser. No server or internet connection is needed. Each build takes a **new** output directory. Omit the JSON path to use the defaults, or try `examples/single.json` for one ring and two references.

The example has **9 rings, 2 references and 22 ports**. The closest bus-to-ring gap is 120 nm. The smallest clearance between adjacent lanes is 8,860 nm. These are dimensions of the exported polygons.

## Design a sweep

All inputs are **integer nanometers**. Omitted keys use the defaults below. Keep array values unique. The list order determines placement from low to high y, with the gap changing fastest.

| JSON field | Default | Meaning |
| --- | --- | --- |
| `radii_nm` | `[6000, 10000, 14000]` | Ring centerline radii |
| `gaps_nm` | `[120, 180, 240]` | Edge-to-edge coupling gaps |
| `width_nm` | `450` | Common ring and bus width |
| `length_nm` | `220000` | Distance from west to east port |
| `pitch_nm` | `38000` | Vertical spacing between bus centerlines |
| `clearance_nm` | `4000` | Minimum spacing between lanes and setback from each ring to the bus end planes |
| `min_gap_nm` | `100` | User-defined minimum coupling gap |
| `min_radius_nm` | `4000` | User-defined minimum centerline radius |

Width and length must be even to keep centerlines and edges on the 1 nm grid. Each dimension must be positive and at most 5,000,000 nm. The tool accepts up to 128 rings and requires radius ≥ width ≥ 10 nm. These limits protect the geometry generator. Choose a physical design range for your process separately.

For radius `R`, width `w`, gap `g` and clearance `c`, the ring center lies `R + w + g` above the bus centerline. The two placement constraints are

```text
length ≥ 2R + w + 2c
pitch  ≥ 2R + 2w + g + c
```

The generator checks the largest requested combination before writing anything. For example, a pitch of 33,000 nm fails the default sweep, which requires at least 33,140 nm.

## Follow a device through the files

The GDS hierarchy starts at `COUPON`. Each device cell references the common `BUS` and, where present, one ring master per radius. All coordinates in `devices.csv` use the top cell's origin at the west port of `REF_LO`. North is +y. A port faces outward, with east at 0° and west at 180°.

| GDS layer / type | Contents |
| --- | --- |
| `1/0` | Core polygons for rings and buses |
| `10/0` | Port text labels such as `R10000G180.W` and `R10000G180.E` |
| `11/0` | Device ID text label |

Use `device_id` to join spectra to the manifest. For example, `R10000G180` has a 10 µm centerline radius and a 180 nm gap. Its west and east ports are at (0, 190) µm and (220, 190) µm. Its ring center is at (110, 200.630) µm. Blank CSV fields mark inapplicable dimensions. `clearance_below_nm` measures from the lowest edge of this lane to the highest edge of its neighbor below.

**Two placements in gdsfactory.** The [round-trip example](examples/gdsfactory_roundtrip.py) reads the bundled GDS and CSV, rebuilds the 22 ports, then places two copies in a parent cell and rotates the second by 90°. It promotes both sets of ports with distinct prefixes and checks all coordinates, orientations and widths on reimport. Run it as a standalone process from the repository root. It clears the gdsfactory cell cache between imports.

```sh
uv run --no-project --python 3.12 --with gdsfactory==9.51.0 python examples/gdsfactory_roundtrip.py
```

With this version, both hierarchical and flattened exports retain all 44 promoted ports when `with_metadata=True`. Turning metadata off leaves the 44 port texts but zero native ports on reimport. The repeated labels still identify local ports. For example, `B_R10000G180.W` now faces 270° at (610, 100) µm. The example uses the generic PDK and checks layout bookkeeping only.

**Reading measurement labels with SiEPIC.** The [label example](examples/siepic_labels.py) checks the original GDS, then tries three texts in separate in-memory copies. Run from the repository root.

```sh
uv run --no-project --python 3.12 --with siepic==0.5.33 --with klayout==0.30.14 python examples/siepic_labels.py
```

The original port and device labels produce zero measurement records. In SiEPIC 0.5.33, `opt_TE_1550_R10000G180` puts the ID in the type field. Inserting `ring_` before the ID yields `type=ring` and `deviceID=R10000G180`. This checks the [parser](https://github.com/SiEPIC/SiEPIC-Tools/blob/v0.5.33/klayout_dot_config/python/SiEPIC/utils/__init__.py#L1329-L1356) at the west bus endpoint only. The sample has no grating couplers or foundry-specific measurement recipe.

**Keep each coupon's scans with its own manifest.** Two coupons with different waveguide widths can both have a ring called `R10000G180`. If they share a scan directory, [the same spectrum can be fitted twice](https://github.com/luyan3/picoupon/issues/1).

For the coupon built above, create `demo/scans/` beside `demo/devices.csv`. Save each measured ring as `<device_id>.csv` with columns `wavelength_nm,power_db`. To fit a single scan with [RingTrace](https://github.com/luyan3/ringtrace), convert the manifest radius from nm to µm.

```sh
ringtrace fit demo/scans/R10000G180.csv -o demo/fit-R10000G180 --radius-um 10
```

For a full sweep, RingTrace reads the radius from the manifest. A ring with no matching CSV in this coupon's folder gets a `missing` row.

```sh
ringtrace batch demo/devices.csv demo/scans -o demo/summary.csv
```

The layout package supplies geometry. A spectrum must come from a measurement or a separate simulation.

## Python API

```python
from picoupon import Recipe, build, check

recipe = Recipe(radii_nm=(7000, 9000), gaps_nm=(130, 180), pitch_nm=26000)
report = build(recipe, "experiment-a")
for row in report.devices:
    if row["kind"] == "ring":
        print(row["device_id"], row["gap_nm"], row["port_y_nm"])

verified = check("experiment-a")
assert len(verified.devices) == 6
```

For geometry alone, use `write_gds(path, recipe)` followed by `inspect_gds(path, recipe)`. The high-level `build()` stages the entire bundle and publishes it only after successful readback.

## What the checks cover

- The [GDSII writer](https://heitzmann.github.io/gdstk/library/gdstk.Library.html) uses µm as its user unit, with a 1 nm database grid and a fixed timestamp. The ring consists of abutting sectors, each with at most 182 vertices. The chord sagitta is at most 0.5 nm **before** coordinate rounding. Cardinal vertices preserve the nominal minimum gap.
- After [reading the GDSII back](https://heitzmann.github.io/gdstk/library/gdstk.read_gds.html), the checker validates cell names, reference placement, layers, labels, grid coordinates and polygon vertices. It measures clearances and gaps on placed polygons. The same readback drives both previews.
- `picoupon check demo` compares the saved GDSII geometry and CSV to the saved recipe. This is a strict check for this generator's own hierarchy. Reordering polygon vertices or flattening the GDS in another editor can fail it even if the mask looks identical. HTML and SVG are snapshots.
- The optional [KLayout Region](https://www.klayout.de/doc/code/class_Region.html) test independently merges the example's core polygons and checks for 11 buses and 9 closed rings. Run all tests with `python -m pip install ".[test,crosscheck]"` and `python -m pytest -q`. The lighter `.[test]` install skips KLayout.

**Scope.** These generic layers and example dimensions are for design exploration. There are no foundry-specific couplers, tapers, alignment marks, process stack, optical simulation or sign-off checks. Treat the bus ends as routing interfaces. Integrate a suitable PDK and run the appropriate optical and fabrication checks before considering fabrication. For the physical context of a bus-coupled silicon ring, see [Bogaerts et al., *Silicon microring resonators*, Laser & Photonics Reviews 6, 47–73 (2012)](https://doi.org/10.1002/lpor.201100017).

## 中文指南

点开[中文版图](https://luyan3.github.io/picoupon/?lang=zh)，选中 `R10000G180`。这只微环的中心线半径是 10 µm，环与总线之间留了 180 nm。按 ↑ 看 240 nm 的间隙，再按两次 ↓ 看 120 nm。点“间隙”可以单独查看放大图，切换器件时放大倍数保持不变。

端口表按 y 坐标从高到低排列，示意图的线条经过加粗。点“微环”时，每只环会按画面大小单独缩放。点“全图”可同时查看微环和耦合区。读数时请用白色比例尺，背景网格仅供对齐。微环和总线都在 `1/0` 芯层。下载仓库后，双击 `docs/index.html` 可离线查看。

1. 在项目根目录运行 `python -m pip install .`，需要 Python 3.10 或以上版本。
2. 编辑 `examples/sweep.json`，所有长度均用整数纳米表示。`radii_nm` 是微环中心线半径，`gaps_nm` 是环和总线的边缘间隙，`pitch_nm` 是相邻总线的中心距。宽度和总线长度须为偶数。
3. 运行 `picoupon build examples/sweep.json --out demo`。每次指定一个新目录，避免覆盖历史版图。打开 `demo/inspect.html` 查看结果。
4. 用 `picoupon check demo` 复核 GDSII 与端口清单。建议将实测光谱文件按 `device_id` 命名，如 `R10000G180.csv`。直通参考波导为 `REF_LO` 和 `REF_HI`。
5. 如需用 RingTrace 批量拟合，在这张测试片的目录里新建 `demo/scans/`，将光谱存为 `demo/scans/R10000G180.csv` 等文件，列名使用 `wavelength_nm,power_db`。运行 `ringtrace batch demo/devices.csv demo/scans -o demo/summary.csv`。每张片单独建目录，避免同名微环读到别片的光谱。本片目录里缺谱的微环会标为 `missing`。

默认示例包含 9 个微环、2 条参考波导和 22 个端口。读回的最小耦合间隙为 120 nm，相邻通道最小净距为 8,860 nm。这些数值只反映版图几何。端口是用于后续布线的接口，实际流片前还需接入相应工艺库、设计耦合器并完成光学仿真和工艺规则检查。

## License

[MIT](LICENSE) © 2026 luyan3.
