"""A blueprint and a single-file inspector generated from the same GDS readback."""

from __future__ import annotations

from math import floor, log10
from pathlib import Path
from string import Template

from .gds import Report
from .model import Recipe

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
BLUE, LINE, WHITE = "#123f89", "#adcff1", "#f9fdff"
YELLOW, PAPER, INK = "#ffe278", "#edf2f6", "#12325a"
FONT = 'Bahnschrift, "Avenir Next", "Segoe UI", "Microsoft YaHei", sans-serif'
ASSETS = Path(__file__).parent / "inspector"


def _um(nm):
    return f"{nm / 1000:.9g}"


def _text(x, y, s, size=20, fill=WHITE, anchor="start", weight=400):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{s}</text>'
    )


def _path(polygons):
    return "".join("M" + " ".join(f"{x},{y}" for x, y in p) + "Z" for p in polygons)


def _defs(report):
    """Keep all polygon vertices. Both detail views reuse the same master paths."""
    rings = "".join(
        f'<path id="r{radius}" d="{_path(parts)}"/>' for radius, parts in report.rings.items()
    )
    return f"""<defs>
<path id="bus" d="{_path([report.bus])}"/>{rings}
<clipPath id="detailBox"><rect x="17" y="22" width="507" height="478"/></clipPath>
<clipPath id="loupe"><circle cx="758" cy="264" r="193"/></clipPath>
<pattern id="etch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
<path d="M0 0V7" stroke="{BLUE}" stroke-width="2.5"/></pattern>
<pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
<path d="M20 0H0V20" stroke="#4776b3" stroke-width=".85" fill="none"/></pattern>
<pattern id="major" width="100" height="100" patternUnits="userSpaceOnUse">
<rect width="100" height="100" fill="url(#grid)"/>
<path d="M100 0H0V100" fill="none" stroke="#6590cb" stroke-width="1"/>
<path d="M0 5V0H5 M100 95V100H95 M95 0H100V5 M5 100H0V95" fill="none" stroke="{LINE}"/></pattern>
</defs>"""


def _use(master, x, y, scale):
    return (
        f'<use xlink:href="#{master}" '
        f'transform="translate({x:.5f} {y:.5f}) scale({scale:.11g} {-scale:.11g})"/>'
    )


def _scale(x, y, scale):
    """An exact physical bar with end stops. The background is drafting paper."""
    decade = 10 ** floor(log10(110 / scale))
    nm = max(n * decade for n in (1, 2, 5) if n * decade * scale <= 110.0001)
    width = nm * scale
    label = f"{_um(nm)} µm" if nm >= 1000 else f"{nm:.9g} nm"
    return (
        f'<path d="M{x} {y}h{width}m0 -5v10m{-width} 0v-10" stroke="{WHITE}" '
        'stroke-width="2.5" fill="none"/>' + _text(x + width + 12, y + 6, label, 21)
    )


def _profile(d):
    """The map keeps the same magnification across all devices in a sweep."""
    name = d["radius_nm"]
    bar = _use("bus", d["west_x_nm"], 0, 1)
    if name:
        bar += _use(f"r{name}", d["center_x_nm"], d["port_y_nm"] - d["center_y_nm"], 1)
    return bar


def _geometry(d, x, cy, scale):
    """Move the ring and bus as one object, with SVG y increasing downwards."""
    bus_y = cy + scale * (d["center_y_nm"] - d["port_y_nm"])
    return _use(f"r{d['radius_nm']}", x, cy, scale) + _use(
        "bus", x - d["center_x_nm"] * scale, bus_y, scale
    )


def _straight(d):
    length, w = d["east_x_nm"], d["width_nm"]
    scale = 810 / length
    y = 254
    # Thin buses have an additional centreline for visibility in the full-length view.
    return f"""
<g fill="{WHITE}">{_use("bus", 95, y, scale)}</g>
<g stroke="{WHITE}" fill="none" stroke-width="1.5">
<path d="M95 {y}H905M95 177V370M905 177V370M95 353H905"/>
</g>
<path d="M95 353l16 -5v10zM905 353l-16 -5v10z" fill="{WHITE}"/>
{_text(95, 145, "W   180°", 24, YELLOW)}{_text(905, 145, "E   0°", 24, YELLOW, "end")}
{_text(500, 332, _um(length) + " µm", 34, WHITE, "middle")}
{_text(95, 410, "x = 0 µm", 21, LINE)}{_text(905, 410, "x = " + _um(length) + " µm", 21, LINE, "end")}
{_text(500, 223, "w = " + str(w) + " nm", 22, YELLOW, "middle")}
{_scale(70, 515, scale)}"""


def _ring(d, max_gap):
    r, w, gap = d["radius_nm"], d["width_nm"], d["gap_nm"]
    scale = 424 / (2 * r + 2 * w + gap)
    px = r * scale
    cx, cy = 270, 53 + (r + w / 2) * scale
    target = cy + (r + w / 2 + gap / 2) * scale
    # Unlike the fitted ring, the loupe uses one physical scale across the sweep.
    zoom = 250 / (2 * w + max_gap)
    # In the loupe, the midpoint of the minimum edge gap sits exactly at (758,264).
    top = 264 - gap * zoom / 2
    bottom = 264 + gap * zoom / 2
    zoom_y = top - (r + w / 2) * zoom
    rx = cx + px
    radius_label = _text(cx + px / 2, cy - 14, "R " + _um(r) + " µm", 24, YELLOW, "middle")
    if px < 155:
        radius_label = _text(270, 35, "R " + _um(r) + " µm", 22, YELLOW, "middle")
    # Target the outer edge in the NW quadrant. Its precise location follows the sweep.
    edge = (r + w / 2) * scale * 2**-0.5
    wx, wy = cx - edge, cy - edge
    width_note = (
        (
            f'<path d="M{wx},{wy}L{wx - 35},{wy - 35}H27" stroke="{YELLOW}" fill="none" stroke-width="1.5"/>'
            f'<circle cx="{wx}" cy="{wy}" r="3.5" fill="{YELLOW}"/>'
            + _text(27, wy - 46, f"w  {w} nm", 21, YELLOW)
        )
        if px >= 115
        else ""
    )
    return f"""
<g class="primary">
<g clip-path="url(#detailBox)" fill="{WHITE}">
{_geometry(d, cx, cy, scale)}
</g>
<g class="annotations">
<path d="M20 {cy}H525M270 14V501" fill="none" stroke="{LINE}" stroke-width="1.35" stroke-dasharray="17 6 2 6"/>
<path d="M261 {cy}H{rx}M270 {cy - 9}v18" stroke="{YELLOW}" stroke-width="2" fill="none"/>
<path d="M{rx} {cy}l-14 -4v8z" fill="{YELLOW}"/>
{radius_label}{width_note}
<circle cx="{cx}" cy="{target}" r="23" stroke="{YELLOW}" stroke-width="2.5" fill="none"/>
<path class="leader" d="M293 {target}H549L627 408" fill="none" stroke="{YELLOW}" stroke-width="1.75"/>
</g>
{_scale(25, 536, scale)}
</g>
<g class="lens">
<g clip-path="url(#loupe)">
<rect x="564" y="70" width="388" height="388" fill="{BLUE}"/>
<g fill="{WHITE}">{_geometry(d, 758, zoom_y, zoom)}</g>
<circle cx="758" cy="264" r="192" fill="url(#etch)" opacity=".43"/>
<g class="annotations" stroke="{BLUE}" fill="{BLUE}" stroke-width="2">
<path d="M758 {top}v-55M758 {bottom}v55"/>
<path d="M758 {top}l-6 -15h12zM758 {bottom}l-6 15h12z"/>
</g>
<path class="annotations" d="M758 {top}V{bottom}" stroke="{YELLOW}" stroke-width="2.5"/>
</g>
<circle cx="758" cy="264" r="193" fill="none" stroke="{YELLOW}" stroke-width="2.5"/>
<circle cx="758" cy="264" r="201" fill="none" stroke="{LINE}" stroke-width="1.25" stroke-dasharray="2 6"/>
{_text(758, 38, f"{gap} nm", 31, YELLOW, "middle", 600)}
{_scale(656, 527, zoom)}
</g>"""


def _drawing(d, recipe):
    if d["radius_nm"]:
        return _ring(d, max(recipe.gaps_nm))
    return '<g class="reference">' + _straight(d) + "</g>"


def _mini_scale(report):
    recipe = report.recipe
    tallest = 2 * max(recipe.radii_nm) + 2 * recipe.width_nm + max(recipe.gaps_nm)
    return min(150 / recipe.length_nm, 28 / tallest), tallest


def _mini(d, scale, tallest, cx, cy):
    shift = cx - d["east_x_nm"] * scale / 2
    base = cy + (tallest - d["width_nm"]) * scale / 2
    return (
        f'<g transform="translate({shift} {base}) scale({scale})" '
        f'stroke="currentColor" fill="currentColor" stroke-width="{1.2 / scale}">'
        f"{_profile(d)}</g>"
    )


def svg(report: Report) -> str:
    """Standalone vector export with all lane IDs and the median lane enlarged."""
    devices = report.devices
    selected = devices[len(devices) // 2]
    scale, tallest = _mini_scale(report)
    height = max(790, 195 + len(devices) * 49)
    dy = min(64, (height - 195) / len(devices))
    lines = []
    for i, d in enumerate(reversed(devices)):
        y = 155 + i * dy
        color = INK if d["radius_nm"] else "#41607e"
        if d == selected:
            lines.append(
                f'<rect x="0" y="{y - dy / 2}" width="425" height="{dy}" fill="{YELLOW}"/>'
            )
        lines.extend(
            [
                _text(26, y + 6, d["device_id"], 17, color, weight=600),
                f'<g color="{color}">{_mini(d, scale, tallest, 227, y)}</g>',
                _text(397, y + 6, _um(d["port_y_nm"]), 17, color, "end"),
            ]
        )
    columns = [
        ("Bus length", _um(report.recipe.length_nm) + " µm"),
        ("Port y", _um(selected["port_y_nm"]) + " µm"),
        ("Width", str(selected["width_nm"]) + " nm"),
        ("Gap", str(selected["gap_nm"]) + " nm"),
    ]
    caption = "".join(
        _text(478 + i * 246, 716, k, 19, LINE) + _text(478 + i * 246, 749, v, 22)
        for i, (k, v) in enumerate(columns)
    )
    return f"""<svg {NS} width="1480" height="{height}" viewBox="0 0 1480 {height}">
<title>picoupon. {selected["device_id"]} and the coupling gap</title>
<style>text{{font-family:{FONT}}}</style>
{_defs(report)}
<rect width="1480" height="{height}" fill="{BLUE}"/>
<rect x="425" width="1055" height="672" fill="url(#major)"/>
<rect width="425" height="{height}" fill="{PAPER}"/>
{_text(26, 57, "picoupon", 37, INK, weight=700)}
{_text(26, 103, "Cell", 17, INK)}{_text(397, 103, "Port y (µm)", 17, INK, "end")}
{"".join(lines)}
{_text(27, height - 23, "Locator strokes enlarged", 16, INK)}
{_text(477, 63, selected["device_id"], 30)}
{_text(1430, 63, "GDSII readback", 21, LINE, "end")}
<g transform="translate(453 88)">{_drawing(selected, recipe=report.recipe)}</g>
{caption}
</svg>
"""


def _rows(report, selected):
    scale, tallest = _mini_scale(report)
    for d in reversed(report.devices):
        name = d["device_id"]
        pressed = str(d == selected).lower()
        # Only validated generator IDs and integer measurements enter the template.
        yield f"""<button class="row" data-lane="{name}" aria-pressed="{pressed}">
<span>{name}</span>
<svg viewBox="0 0 162 37" aria-hidden="true">{_mini(d, scale, tallest, 81, 18.5)}</svg>
<span>{_um(d["port_y_nm"])}</span>
</button>"""


def _panels(report, selected):
    for d in reversed(report.devices):
        mode = "inline" if d == selected else "none"
        by = _um(d["port_y_nm"])
        center = f"({_um(d['center_x_nm'])}, {_um(d['center_y_nm'])}) µm" if d["radius_nm"] else "—"
        r = _um(d["radius_nm"]) + " µm" if d["radius_nm"] else "—"
        gap = f"{d['gap_nm']} nm" if d["radius_nm"] else "—"
        yield f"""<g data-detail="{d["device_id"]}" display="{mode}"
 data-west="(0, {by}) µm" data-east="({_um(d["east_x_nm"])}, {by}) µm"
 data-center="{center}" data-radius="{r}" data-gap="{gap}">
{_drawing(d, report.recipe)}</g>"""


# The hosted screenshot and canonical URL describe only the default sweep.
_DEMO_META = """<link rel="canonical" href="https://luyan3.github.io/picoupon/">
<meta property="og:type" content="website">
<meta property="og:url" content="https://luyan3.github.io/picoupon/">
<meta property="og:title" content="picoupon | Microring layout and port map">
<meta property="og:description" content="Select a microring to inspect the gap between its bus and ring. Match its device ID to the port coordinates read back from the GDSII file.">
<meta property="og:image" content="https://luyan3.github.io/picoupon/inspector.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1440">
<meta property="og:image:height" content="920">
<meta property="og:image:alt" content="A microring layout, its port map and a magnified view of the 180 nm coupling gap.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="picoupon | Microring layout and port map">
<meta name="twitter:description" content="Select a microring to inspect the gap between its bus and ring. Match its device ID to the port coordinates read back from the GDSII file.">
<meta name="twitter:image" content="https://luyan3.github.io/picoupon/inspector.png">
<meta name="twitter:image:alt" content="A microring layout, its port map and a magnified view of the 180 nm coupling gap.">
"""


def html(report: Report) -> str:
    """Inline styles, paths and controls so the result also works over file://."""
    selected = report.devices[len(report.devices) // 2]
    template = Template((ASSETS / "page.html").read_text(encoding="utf-8"))
    page = template.substitute(
        style=(ASSETS / "sheet.css").read_text(encoding="utf-8"),
        script=(ASSETS / "controls.js").read_text(encoding="utf-8"),
        namespace=NS,
        masters=_defs(report),
        rows="\n".join(_rows(report, selected)),
        panels="\n".join(_panels(report, selected)),
        name=selected["device_id"],
        radius=_um(selected["radius_nm"]),
        gap=selected["gap_nm"],
        width=selected["width_nm"],
        length=_um(report.recipe.length_nm),
        pitch=_um(report.recipe.pitch_nm),
        rings=len(report.devices) - 2,
        ring_label="ring" if len(report.devices) == 3 else "rings",
        nports=len(report.devices) * 2,
        port_y=_um(selected["port_y_nm"]),
        center=f"({_um(selected['center_x_nm'])}, {_um(selected['center_y_nm'])})",
    )
    if report.recipe == Recipe():
        page = page.replace("<title>", _DEMO_META + "<title>", 1)
    return page
