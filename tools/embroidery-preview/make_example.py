#!/usr/bin/env python3
"""Create wholly synthetic sample PES/DST designs for testing the preview."""

from pathlib import Path
import sys

from pyembroidery import EmbPattern, EmbThread, write_dst, write_pes


def sample_pattern():
    # Coordinates are tenths of a millimeter and steps are under DST's limit.
    pattern = EmbPattern()
    for color in ("#155e75", "#ba4127"):
        t = EmbThread()
        t.set(color)
        pattern.add_thread(t)
    for x, y in [(0, 130), (55, 75), (110, 125), (170, 45), (255, 130), (170, 130),
                 (85, 130), (0, 130)]:
        pattern.stitch_abs(x, y)
    pattern.color_change()
    pattern.move_abs(65, 36)
    for x, y in [(65, 36), (77, 12), (101, 0), (125, 12), (137, 36), (125, 60),
                 (101, 72), (77, 60), (65, 36)]:
        pattern.stitch_abs(x, y)
    pattern.end()
    return pattern


def create_examples(directory):
    directory.mkdir(parents=True, exist_ok=True)
    pattern = sample_pattern()
    for suffix, writer in ((".pes", write_pes), (".dst", write_dst)):
        path = directory / ("mountain" + suffix)
        with path.open("xb") as file:
            writer(pattern, file)


if __name__ == "__main__":
    create_examples(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("examples"))
