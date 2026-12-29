# picoupon

**[Explore the GDSII readback · 在线查看版图](https://luyan3.github.io/picoupon/)**

**Generate a silicon photonics microring test coupon and keep the device IDs with the measurements.** A JSON recipe becomes a hierarchical GDSII layout, a CSV port map and an offline inspector. Each ring gets its own bus. Two straight buses bracket the sweep as references.

硅光微环测试片生成器。按半径和耦合间隙批量生成版图，从导出的 GDSII 回读实际几何尺寸，生成端口清单和离线交互预览。[中文指南](#中文指南)

![Readback of a nine-ring coupon with a 10 µm radius and a 180 nm gap selected](docs/preview.svg)

[Example GDSII](docs/coupon.gds) · [Device CSV](docs/devices.csv) · [Recipe](docs/recipe.json) · [Offline inspector](docs/index.html)

## Try the example

Download the repository and open `docs/index.html` locally. Click any row or press ↑ and ↓ to move through the devices. The mint ring and amber bus share the same physical core layer. In the port map, strokes are enlarged and rows are spaced for readability. Use the detail views and the CSV for dimensions.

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

If you separately install RingTrace and measure that device, save the wavelength and through-port power in columns `wavelength_nm,power_db`. Convert the manifest radius from nm to µm when fitting the scan.

```sh
ringtrace fit R10000G180.csv -o fit-R10000G180 --radius-um 10
```

For a full sweep, put one `<device_id>.csv` per measured ring in a `scans` folder. RingTrace can read the appropriate radius from the manifest for each device.

```sh
ringtrace batch demo/devices.csv scans -o summary.csv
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

下载仓库后，可直接双击 `docs/index.html` 查看示例。点击任意一行，或按 ↑ ↓ 切换器件。右侧的绿色微环和橙色总线在实际版图中都属于 `1/0` 芯层。左侧列表会加粗线条，查看间隙请用右侧局部放大图和 CSV。

1. 在项目根目录运行 `python -m pip install .`，需要 Python 3.10 或以上版本。
2. 编辑 `examples/sweep.json`，所有长度均用整数纳米表示。`radii_nm` 是微环中心线半径，`gaps_nm` 是环和总线的边缘间隙，`pitch_nm` 是相邻总线的中心距。宽度和总线长度须为偶数。
3. 运行 `picoupon build examples/sweep.json --out demo`。每次指定一个新目录，避免覆盖历史版图。打开 `demo/inspect.html` 查看结果。
4. 用 `picoupon check demo` 复核 GDSII 与端口清单。建议将实测光谱文件按 `device_id` 命名，如 `R10000G180.csv`。直通参考波导为 `REF_LO` 和 `REF_HI`。
5. 可选步骤。另行安装 RingTrace，将每个微环的透射谱放进 `scans` 文件夹，列名使用 `wavelength_nm,power_db`。运行 `ringtrace batch demo/devices.csv scans -o summary.csv`，按清单批量匹配半径和光谱。

默认示例包含 9 个微环、2 条参考波导和 22 个端口。读回的最小耦合间隙为 120 nm，相邻通道最小净距为 8,860 nm。这些数值只反映版图几何。端口是用于后续布线的接口，实际流片前还需接入相应工艺库、设计耦合器并完成光学仿真和工艺规则检查。
