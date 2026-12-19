#!/usr/bin/env python3
"""Read a standard embroidery design locally and render its stitch paths to SVG."""

import argparse
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from pyembroidery import (
    COLOR_CHANGE, COMMAND_MASK, END, JUMP, NEEDLE_SET, STITCH, STOP, TRIM,
    read_dst, read_pes,
)

SVG = "http://www.w3.org/2000/svg"
MAX_FILE_BYTES = 8_000_000
MAX_EVENTS = 350_000
# DST usually carries no thread colors; these are preview-only identifiers.
PALETTE = ("#155e75", "#ba4127", "#6741a5", "#227546", "#875311", "#2a4ead")


@dataclass(frozen=True)
class Design:
    runs: list[tuple[int, list[tuple[float, float]]]]
    bounds: tuple[float, float, float, float]
    stitches: int
    groups: int

    @property
    def size_mm(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.bounds
        return (x1 - x0) / 10, (y1 - y0) / 10


def design_from_pattern(pattern) -> Design:
    if pattern is None or len(pattern.stitches) > MAX_EVENTS:
        raise ValueError("the file has too many commands or could not be read")
    runs = []
    points = []
    group = 0
    count = 0
    xmin = ymin = float("inf")
    xmax = ymax = -float("inf")

    def end_run():
        nonlocal points
        if points:
            runs.append((group, points))
        points = []

    for x, y, encoded in pattern.stitches:
        command = encoded & COMMAND_MASK
        if command == STITCH:
            if not all(isfinite(v) and abs(v) <= 1_000_000 for v in (x, y)):
                raise ValueError("unsupported stitch coordinates")
            points.append((x, y))
            count += 1
            xmin, ymin = min(xmin, x), min(ymin, y)
            xmax, ymax = max(xmax, x), max(ymax, y)
        elif command in (COLOR_CHANGE, NEEDLE_SET):
            end_run()
            group += 1
        elif command in (JUMP, TRIM, STOP):
            end_run()
        elif command == END:
            break
        else:
            # Unknown or special operations (e.g. sequins) are not shown as stitches.
            end_run()
    end_run()
    if not count:
        raise ValueError("the design contains no normal stitches")
    return Design(runs, (xmin, ymin, xmax, ymax), count, len({g for g, _ in runs}))


def load_design(path: Path):
    suffix = path.suffix.lower()
    if suffix not in (".pes", ".dst"):
        raise ValueError("expected a standard .PES or .DST design")
    size = path.stat().st_size
    if not 0 < size <= MAX_FILE_BYTES:
        raise ValueError(f"design file must be between 1 and {MAX_FILE_BYTES:,} bytes")
    with path.open("rb") as source:
        lead = source.read(8)
        if suffix == ".pes" and not lead.startswith(b"#PES"):
            raise ValueError("missing standard PES signature")
        if suffix == ".dst" and (size < 515 or not lead.startswith(b"LA:")):
            raise ValueError("missing standard DST header")
        source.seek(0)
        try:
            pattern = (read_pes if suffix == ".pes" else read_dst)(source)
        except Exception as exc:
            # Reject parser failures without rendering any partial output.
            raise ValueError(f"could not read {suffix.upper()} design ({type(exc).__name__})") from exc
    return suffix, pattern, design_from_pattern(pattern)


def number(n: float) -> str:
    return f"{n:.3f}".rstrip("0").rstrip(".") or "0"


def svg_preview(name: str, suffix: str, pattern, design: Design) -> str:
    x0, y0, x1, y1 = design.bounds
    # A thin 1.5 mm margin plus outline keeps strokes visible, including a one-point design.
    pad = 15
    w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    tag = ET.Element("svg", {
        "xmlns": SVG, "width": f"{number(w / 10)}mm", "height": f"{number(h / 10)}mm",
        "viewBox": " ".join(map(number, (x0 - pad, y0 - pad, w, h))),
        "role": "img", "aria-labelledby": "design-title design-desc",
    })
    ET.SubElement(tag, "title", id="design-title").text = name
    body_w, body_h = design.size_mm
    ET.SubElement(tag, "desc", id="design-desc").text = (
        f"Stitch area {number(body_w)} × {number(body_h)} mm; "
        f"{design.stitches} needle strikes; {design.groups} color blocks. "
        + ("Thread colors are preview placeholders." if suffix == ".dst" else "")
    )
    group_tag = ET.SubElement(tag, "g", {
        "stroke-width": "2.2", "stroke-linecap": "round", "stroke-linejoin": "round",
    })
    for block, points in design.runs:
        color = PALETTE[block % len(PALETTE)]
        if suffix == ".pes" and block < len(pattern.threadlist):
            rgb = int(pattern.threadlist[block].color) & 0xFFFFFF
            color = f"#{rgb:06x}"
        if len(set(points)) == 1:
            x, y = points[0]
            ET.SubElement(group_tag, "circle", cx=number(x), cy=number(y), r="1.1", fill=color)
        else:
            ET.SubElement(group_tag, "polyline", {
                "points": " ".join(f"{number(x)},{number(y)}" for x, y in points),
                "fill": "none", "stroke": color,
            })
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tag, encoding="unicode") + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path, help="an original or authorized .PES/.DST file")
    parser.add_argument("-o", "--output", type=Path, help="new SVG file (default: NAME.preview.svg)")
    args = parser.parse_args(argv)
    output = args.output or args.design.with_suffix(".preview.svg")
    if output.suffix.lower() != ".svg":
        parser.error("output must end with .svg")
    try:
        suffix, pattern, design = load_design(args.design)
        body = svg_preview(args.design.name, suffix, pattern, design)
        with output.open("x", encoding="utf-8") as file:
            file.write(body)
    except (OSError, ValueError) as exc:
        print(f"preview: {exc}", file=sys.stderr)
        return 2
    width, height = design.size_mm
    print(f"{number(width)} × {number(height)} mm | {design.stitches} stitches | "
          f"{design.groups} color blocks")
    if suffix == ".dst":
        print("DST: preview colors are placeholders, not actual thread colors.")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
