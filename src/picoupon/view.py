"""Static SVG and interactive offline HTML from the same GDS readback."""

from __future__ import annotations

from math import floor, log10

from .gds import Report

INK, FADED, PAPER = "#10292f", "#526970", "#f3f5ef"
TEAL, MINT, AMBER = "#00776c", "#60e6c7", "#ffb56b"
STYLE = """
text {font-family:Arial,Helvetica,sans-serif}
.mono {font-family:"SFMono-Regular",Consolas,"Liberation Mono",monospace}
.row {outline:none}
.row .bg {fill:transparent}
.row[aria-pressed="true"] .bg {fill:#d8f4eb}
.row:focus-visible .bg {stroke:#00776c;stroke-width:2}
"""


def _text(x, y, s, size=16, fill=INK, weight=400, anchor="start", mono=False):
    # Labels are fixed strings or numbers. No arbitrary config strings go in HTML.
    cls = "mono" if mono else "sans"
    return (
        f'<text class="{cls}" x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{s}</text>'
    )


def _path(polygons):
    return "".join("M" + " ".join(f"{x},{y}" for x, y in p) + "Z" for p in polygons)


def _defs(report):
    rings = "".join(
        f'<path id="r{radius}" d="{_path(parts)}"/>' for radius, parts in report.rings.items()
    )
    return (
        "<defs>"
        f'<path id="bus" d="{_path([report.bus])}"/>{rings}'
        '<pattern id="grid" width="22" height="22" patternUnits="userSpaceOnUse">'
        '<circle cx="11" cy="11" r="1.1" fill="#2b4d53"/></pattern>'
        '<clipPath id="upper"><rect x="0" y="70" width="458" height="332"/></clipPath>'
        '<clipPath id="lower"><rect x="0" y="474" width="710" height="200"/></clipPath>'
        "</defs>"
    )


def _header(report):
    count = len(report.devices)
    return "".join(
        [
            '<circle cx="31" cy="38" r="19" fill="none" stroke="#00776c" stroke-width="6"/>',
            '<path d="M2 68H60" stroke="#00776c" stroke-width="6" stroke-linecap="round"/>',
            _text(82, 62, "picoupon", 44, INK, 700),
            _text(313, 57, "Microring sweep", 24, FADED),
            _text(
                1346,
                57,
                f"{count - 2} RINGS   /   2 REFERENCES   /   {count * 2} PORTS",
                18,
                TEAL,
                700,
                "end",
                True,
            ),
        ]
    )


def _overview(report: Report, height, selected, interactive):
    recipe = report.recipe
    pitch = (height - 118) / len(report.devices)
    # Uniform xy scale. Row labels are spaced separately for long, thin coupons.
    scale = min(0.835 * pitch / recipe.pitch_nm, 290 / recipe.length_nm)
    dx = scale * recipe.length_nm / 2
    parts = [
        f'<rect width="620" height="{height}" rx="18" fill="white"/>',
        _text(28, 43, "Port map", 25, INK, 700),
        _text(
            592,
            42,
            f"{recipe.length_nm / 1000:.9g} µm bus   /   {recipe.pitch_nm / 1000:.9g} µm pitch",
            16,
            FADED,
            400,
            "end",
        ),
        _text(28, 86, "CELL", 15, FADED, 700, mono=True),
        _text(340, 86, "WEST   →   EAST", 15, FADED, 700, "middle", True),
        _text(592, 86, "Y (µm)", 15, FADED, 700, "end", True),
    ]
    max_height = 2 * max(recipe.radii_nm) + recipe.width_nm + max(recipe.gaps_nm)
    for i, d in enumerate(reversed(report.devices)):
        name, radius = d["device_id"], d["radius_nm"]
        y = 100 + i * pitch
        cy = y + pitch / 2
        base = cy + max_height * scale / 2
        focus = 'role="button" tabindex="0"' if interactive else ""
        active = str(name == selected).lower()
        color = INK if radius else TEAL
        parts += [
            f'<g class="row" data-lane="{name}" aria-pressed="{active}" {focus}>',
            f'<rect class="bg" x="12" y="{y}" width="596" height="{pitch}" rx="8"/>',
            _text(28, cy + 6, name, 16, color, 700, mono=True),
            _text(592, cy + 6, f"{d['port_y_nm'] / 1000:.9g}", 16, color, 400, "end", True),
            f'<g fill="{color}" stroke="{color}" stroke-width="{0.9 / scale}">',
            f'<use xlink:href="#bus" transform="translate({340 - dx} {base}) scale({scale} {-scale})"/>',
        ]
        if radius:
            ry = base - (d["center_y_nm"] - d["port_y_nm"]) * scale
            parts.append(
                f'<use xlink:href="#r{radius}" transform="translate(340 {ry}) scale({scale} {-scale})"/>'
            )
        parts.append("</g></g>")
    return "".join(parts)


def _scale_bar(x, y, scale):
    base = 10 ** floor(log10(75 / scale))
    length = max(m * base for m in (1, 2, 5) if m * base * scale <= 75.001)
    pixels = length * scale
    label = f"{length / 1000:.9g} µm" if length >= 1000 else f"{length:g} nm"
    return f'<path d="M{x},{y}h{pixels}" stroke="white" stroke-width="3"/>' + _text(
        x, y - 10, label, 14, "white", mono=True
    )


def _detail(d):
    radius, width, gap = d["radius_nm"], d["width_nm"], d["gap_nm"]
    length = d["east_x_nm"] - d["west_x_nm"]
    cx, cy = 229, 231
    parts = [
        _text(28, 44, d["device_id"], 24, "white", 700, mono=True),
        _text(682, 43, "GDSII  /  READBACK", 16, MINT, 700, "end", True),
        '<g clip-path="url(#upper)">',
    ]
    if radius:
        scale = 268 / (2 * radius + 2 * width + gap)
        cy = 97 + (radius + width / 2) * scale
        bus_y = cy + (radius + width + gap) * scale
        parts += [
            f'<use xlink:href="#r{radius}" fill="{MINT}" transform="translate({cx} {cy}) scale({scale} {-scale})"/>',
            f'<path d="M{cx - 5},{cy}h{radius * scale + 5} M{cx},{cy - 5}v10" stroke="white" stroke-width="1.5"/>',
            _text(cx + 12, cy - 11, "R", 16, "white", 700, mono=True),
        ]
    else:
        scale, bus_y = 388 / length, cy
    parts += [
        f'<use xlink:href="#bus" fill="{AMBER}" transform="translate({cx - length * scale / 2} {bus_y}) scale({scale} {-scale})"/>',
        _scale_bar(28, 336, scale),
        "</g>",
    ]
    specs = [
        ("Radius", f"{radius / 1000:.9g} µm" if radius else "Straight"),
        ("Edge gap", f"{gap} nm" if radius else "—"),
        ("Core width", f"{width} nm"),
        ("Port y", f"{d['port_y_nm'] / 1000:.9g} µm"),
    ]
    for i, (label, value) in enumerate(specs):
        parts += [
            _text(483, 111 + i * 76, label, 17, "#b5c9cc"),
            _text(483, 143 + i * 76, value, 25, "white", 700),
        ]
    if radius:
        scale = 118 / (2 * width + gap)
        cx, cy = 355, 568
        edge = gap * scale / 2
        ry = cy - edge - (radius + width / 2) * scale
        by = cy + edge + width * scale / 2
        parts += [
            _text(28, 448, "Coupling window", 21, "white", 700),
            _text(682, 447, f"{gap} nm edge gap", 18, MINT, 700, "end", True),
            '<g clip-path="url(#lower)">',
            f'<use xlink:href="#r{radius}" fill="{MINT}" transform="translate({cx} {ry}) scale({scale} {-scale})"/>',
            f'<use xlink:href="#bus" fill="{AMBER}" transform="translate({cx - length * scale / 2} {by}) scale({scale} {-scale})"/>',
            f'<path d="M{cx},{cy - edge}v{2 * edge} M{cx - 8},{cy - edge}h16 M{cx - 8},{cy + edge}h16" stroke="white" stroke-width="2"/>',
            _scale_bar(28, 659, scale),
            "</g>",
        ]
    else:
        parts += [
            _text(28, 448, "Straight reference", 21, "white", 700),
            _text(28, 538, "West     x = 0 µm     /     180°", 19, MINT, mono=True),
            _text(
                28, 580, f"East     x = {length / 1000:.9g} µm     /     0°", 19, AMBER, mono=True
            ),
            _text(28, 638, "Same bus length and width as every ring lane.", 18, "white"),
        ]
    return "".join(parts)


def _panels(report, interactive):
    height = max(680, 118 + 51 * len(report.devices))
    selected = report.devices[len(report.devices) // 2]["device_id"]
    overview = _overview(report, height, selected, interactive)
    detail = [
        f'<rect width="710" height="680" rx="18" fill="{INK}"/>',
        '<rect y="70" width="458" height="332" fill="url(#grid)"/>',
        '<rect y="474" width="710" height="192" fill="url(#grid)"/>',
        '<path d="M0 402H710M0 70H710M0 474H710" stroke="#406169"/>',
    ]
    for d in report.devices:
        name = d["device_id"]
        if name == selected or interactive:
            show = "inline" if name == selected else "none"
            detail.append(f'<g data-detail="{name}" display="{show}">{_detail(d)}</g>')
    return height, overview, "".join(detail)


NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def svg(report: Report) -> str:
    height, overview, detail = _panels(report, False)
    return "".join(
        [
            f'<svg {NS} width="1440" height="{height + 182}" viewBox="0 0 1440 {height + 182}">',
            "<title>picoupon | Microring test coupon and coupling gap</title>",
            f"<style>{STYLE}</style>",
            _defs(report),
            f'<rect width="100%" height="100%" fill="{PAPER}"/>',
            f'<g transform="translate(42 5)">{_header(report)}</g>',
            f'<g transform="translate(42 108)">{overview}</g>',
            f'<g transform="translate(688 108)">{detail}</g>',
            _text(
                44,
                height + 152,
                "1 nm grid   /   Core 1:0   /   Ports 10:0   /   IDs 11:0",
                16,
                FADED,
                mono=True,
            ),
            _text(
                1396,
                height + 152,
                "Overview strokes enlarged for visibility",
                16,
                FADED,
                400,
                "end",
            ),
            "</svg>",
        ]
    )


_INTERACTION = """
const rows = Array.from(document.querySelectorAll('.row'));
function select(index) {
  const name = rows[index].dataset.lane;
  rows.forEach((row, i) => row.setAttribute('aria-pressed', String(i === index)));
  document.querySelectorAll('[data-detail]').forEach(panel => {
    panel.setAttribute('display', panel.dataset.detail === name ? 'inline' : 'none');
  });
  document.getElementById('active').textContent = name;
}
rows.forEach((row, i) => {
  row.onclick = () => select(i);
  row.onkeydown = event => {
    const delta = { ArrowDown: 1, ArrowUp: -1, Enter: 0, ' ': 0 }[event.key];
    if (delta === undefined) return;
    event.preventDefault();
    const next = (i + delta + rows.length) % rows.length;
    rows[next].focus();
    select(next);
  };
});
document.addEventListener('keydown', event => {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
  const selected = rows.find(row => row.getAttribute('aria-pressed') === 'true');
  selected.onkeydown(event);
});
"""


def html(report: Report) -> str:
    height, overview, detail = _panels(report, True)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cg fill='none' stroke='%2300776c' stroke-width='4'%3E%3Ccircle cx='16' cy='12' r='9'/%3E%3Cpath d='M1 28H31'/%3E%3C/g%3E%3C/svg%3E">
<title>picoupon · Port inspector</title>
<style>{STYLE}
body {{max-width:1340px;margin:1rem auto;padding:0 3%;background:{PAPER};font:17px Arial,sans-serif;color:{INK}}}
main {{display:grid;grid-template-columns:620fr 710fr;align-items:start;gap:2%}}
svg {{display:block;width:100%}}
.row {{cursor:pointer}}
.row:hover .bg {{stroke:{TEAL}}}
.sticky {{position:sticky;top:10px}}
footer {{margin:1rem 0;color:{FADED};font-size:15px}}
nav {{display:flex;align-items:center;justify-content:space-between;gap:0.4rem 1rem;flex-wrap:wrap;margin:0.5rem 0 1rem}}
nav a {{color:{TEAL};text-underline-offset:4px;font-weight:600;margin-right:1rem}}
nav a:hover {{color:{INK}}}
@media(max-width:800px) {{
  main {{display:flex;flex-direction:column;gap:12px}}
  .sticky {{order:-1;position:static}}
  .map {{max-height:45vh;overflow:auto;width:100%}}
}}
</style>
<svg {NS} viewBox="0 0 1350 88">{_defs(report)}{_header(report)}</svg>
<nav>
<span>Select a row or use ↑ ↓ &nbsp; <b aria-live="polite" id="active">{report.devices[len(report.devices) // 2]["device_id"]}</b></span>
<span>
  <a href="coupon.gds" download>GDSII</a>
  <a href="devices.csv" download>CSV</a>
  <a href="recipe.json" download target="_blank" rel="noopener">Recipe</a>
  <a href="preview.svg" download target="_blank" rel="noopener">SVG</a>
</span>
</nav>
<main>
<div class="map"><svg {NS} viewBox="0 0 620 {height}">{overview}</svg></div>
<svg class="sticky" {NS} viewBox="0 0 710 680">{detail}</svg>
</main>
<footer>1 nm grid · Core 1:0 · Ports 10:0 · IDs 11:0 · Overview strokes enlarged for visibility · Generic layers, no foundry sign-off</footer>
<script>{_INTERACTION}</script>
</html>"""
