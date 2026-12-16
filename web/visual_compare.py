"""Pair original Render and Cloudflare DEV screenshots at their captured widths."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def combine(reference, candidate, output):
    output.mkdir(parents=True, exist_ok=True)
    for path in sorted(reference.glob("*.png")):
        with Image.open(path) as left, Image.open(candidate / path.name) as right:
            if left.size != right.size:
                raise ValueError(f"Different capture dimensions for {path.name}")
            width, height = left.size
            gap, header = 12, 30
            image = Image.new("RGB", (width * 2 + gap, height + header), "#1d1917")
            image.paste(left, (0, header))
            image.paste(right, (width + gap, header))
            labels = ImageDraw.Draw(image)
            labels.text((10, 8), "Render - original", fill="#f6eee8")
            labels.text((width + gap + 10, 8), "Cloudflare DEV - Phase 6A", fill="#f6eee8")
            image.save(output / path.with_suffix(".webp").name, lossless=True, method=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    combine(args.reference, args.candidate, args.output)
