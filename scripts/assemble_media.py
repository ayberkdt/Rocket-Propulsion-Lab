"""Assemble README media captured by scripts/capture_media.mjs (needs Pillow).

- docs/media/_frames/<name>/NNN.png  → docs/media/<name>.webp (lossy animated WebP, looping);
  the frame folder is removed afterwards.
- scene-plume-{0km,10km,vacuum}.png → docs/media/scene-plume-altitudes.png, one strip with the
  three stills side by side (each still keeps its own readout with ε, Mₑ, pₑ/pₐ and regime).

    python scripts/assemble_media.py [--media docs/media] [--fps 18]
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PLUMES = ("scene-plume-0km", "scene-plume-10km", "scene-plume-vacuum")


def animations(media: Path, fps: int) -> None:
    frames_root = media / "_frames"
    if not frames_root.is_dir():
        return
    for folder in sorted(path for path in frames_root.iterdir() if path.is_dir()):
        files = sorted(folder.glob("*.png"))
        if not files:
            continue
        frames = [Image.open(path).convert("RGB") for path in files]
        target = media / f"{folder.name}.webp"
        frames[0].save(
            target,
            save_all=True,
            append_images=frames[1:],
            duration=round(1000 / fps),
            loop=0,
            quality=72,
            method=6,
        )
        print(
            f"wrote {target.relative_to(ROOT)}: {len(frames)} frames, {target.stat().st_size // 1024} KiB"
        )
    shutil.rmtree(frames_root)


def plume_strip(media: Path, width: int = 640, gap: int = 8) -> None:
    paths = [media / f"{name}.png" for name in PLUMES]
    if not all(path.exists() for path in paths):
        return
    images = [Image.open(path).convert("RGB") for path in paths]
    scaled = [
        image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
        for image in images
    ]
    height = max(image.height for image in scaled)
    strip = Image.new("RGB", (len(scaled) * width + (len(scaled) - 1) * gap, height), (7, 9, 14))
    for index, image in enumerate(scaled):
        strip.paste(image, (index * (width + gap), 0))
    target = media / "scene-plume-altitudes.png"
    strip.save(target, optimize=True)
    for path in paths:
        path.unlink()
    print(
        f"wrote {target.relative_to(ROOT)}: {strip.width}×{strip.height}, {target.stat().st_size // 1024} KiB"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--media", type=Path, default=ROOT / "docs" / "media")
    parser.add_argument("--fps", type=int, default=18)
    args = parser.parse_args()
    animations(args.media, args.fps)
    plume_strip(args.media)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
