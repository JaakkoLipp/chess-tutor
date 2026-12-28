"""Turn raw portrait drawings into the app's three-ink family.

    uv run --with pillow --with numpy tools/portraits.py RAW_DIR

RAW_DIR holds one 1024 px square PNG per name in FACES. Writes web/public/people/<name>.webp and a contact sheet.
"""

from __future__ import annotations

import io
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "public" / "people"
SHEET = ROOT / "references" / "screenshots" / "ours" / "people-sheet.png"

DEEP, AMBER, PAPER = (0x15, 0x32, 0x3B), (0xE3, 0x9A, 0x2D), (0xF3, 0xEF, 0xE4)
SIZE = 512
MAX_BYTES = 60_000
EYE_LINE = 0.42  # height of the eyes in every portrait, as a share of the frame
HEAD_SCALE = 5.0  # frame side divided by face size

# Landmarks measured by hand on a 400 px preview of each drawing: eye midpoint, distance between the eyes,
# eye-to-mouth distance, and how much wider than usual the frame must be to keep the person's prop.
FACES: dict[str, tuple[float, float, float, float, float]] = {
    "maren": (172, 155, 70, 72, 1.0),
    "pekka": (229, 112, 80, 84, 1.0),
    "rosa": (260, 155, 70, 60, 1.12),
    "tomasz": (185, 112, 55, 55, 1.1),
    "ines": (165, 156, 80, 77, 1.0),
    "kwame": (217, 83, 45, 45, 1.35),
    "birgit": (165, 121, 60, 57, 1.1),
    "anton": (221, 134, 70, 76, 1.05),
    "leila": (174, 138, 68, 70, 1.0),
    "sorin": (243, 145, 70, 70, 1.0),
    "mei": (180, 128, 70, 67, 1.0),
    "locksmith": (158, 162, 57, 58, 1.2),
    "magpie": (161, 203, 63, 58, 1.15),
    "juggler": (222, 161, 47, 47, 1.4),
    "tailor": (218, 104, 75, 71, 1.0),
    "fencer": (249, 124, 58, 68, 1.05),
    "whisperer": (173, 158, 60, 70, 1.05),
    "accountant": (239, 142, 58, 73, 1.05),
    "auctioneer": (208, 118, 65, 62, 1.3),
    "gardener": (198, 184, 50, 51, 1.35),
}
# Maren's other faces share the calm drawing's crop so that they can cross-fade.
MOODS = ("listening", "thinking", "amused", "concerned")


def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB 0-255 to CIE Lab, where distances follow what the eye sees."""
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz /= np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def separate(image: Image.Image) -> np.ndarray:
    """Split a drawing into (deep, amber, paper) plates, each pixel going to exactly one.

    The references are read from the drawing itself, so a yellowish or a dull source maps the same way as any other.
    """
    px = lab(np.asarray(image, dtype=np.float64))
    light, chroma = px[..., 0], np.hypot(px[..., 1], px[..., 2])
    deep = np.median(px[light <= np.percentile(light, 10)], axis=0)
    paper = np.median(px[light >= np.percentile(light, 85)], axis=0)
    warm = (chroma > np.percentile(chroma, 80)) & (light > 35) & (light < 80)
    amber = np.median(px[warm], axis=0)
    distance = np.stack([((px - ink) ** 2).sum(axis=-1) for ink in (deep, amber, paper)])
    return distance.argmin(axis=0)


def crop_box(face: tuple[float, float, float, float, float]) -> tuple[int, int, int]:
    """Left, top and side of the frame in raw pixels."""
    x, y, apart, mouth, wide = (v * 2.56 if i < 4 else v for i, v in enumerate(face))
    side = HEAD_SCALE * (apart + mouth) / 2 * wide
    # Three-quarter faces sit off the middle of their head, so lean the frame towards the drawing's centre.
    centre = 0.65 * x + 0.35 * 512
    return round(centre - side / 2), round(y - EYE_LINE * side), round(side)


def grain(seed: int) -> np.ndarray:
    noise = np.random.default_rng(seed).normal(128, 48, (SIZE, SIZE)).clip(0, 255).astype(np.uint8)
    soft = np.asarray(Image.fromarray(noise).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float64)
    return (soft - soft.mean()) / soft.std()


def print_portrait(raw: Image.Image, face: tuple[float, float, float, float, float], seed: int) -> Image.Image:
    plates = separate(raw)
    left, top, side = crop_box(face)
    # Anything outside the drawing is bare paper (index 2).
    framed = np.full((side, side), 2, dtype=np.uint8)
    x0, y0 = max(left, 0), max(top, 0)
    x1, y1 = min(left + side, plates.shape[1]), min(top + side, plates.shape[0])
    framed[y0 - top : y1 - top, x0 - left : x1 - left] = plates[y0:y1, x0:x1]
    # Scaling each plate as coverage gives clean edges between flat inks.
    cover = np.stack(
        [
            np.asarray(Image.fromarray((framed == i).astype(np.float32)).resize((SIZE, SIZE), Image.Resampling.BOX))
            for i in range(3)
        ]
    )
    inks = np.array([DEEP, AMBER, PAPER], dtype=np.float64)
    colour = np.tensordot(cover, inks, axes=([0], [0]))
    # Print grain: paper shows through the ink in specks, and a little amber dust lands on the paper.
    speck = grain(seed)
    through = (np.clip(speck - 0.9, 0, 2) * 0.22 * (1 - cover[2]))[..., None]
    colour += through * (np.array(PAPER) - colour)
    dust = (np.clip(-speck - 2.0, 0, 1) * 0.3 * cover[2])[..., None]
    colour += dust * (np.array(AMBER) - colour)
    return Image.fromarray(colour.round().astype(np.uint8))


def save_webp(image: Image.Image, path: Path) -> int:
    for quality in range(90, 20, -5):
        buffer = io.BytesIO()
        image.save(buffer, "WEBP", quality=quality, method=6)
        if buffer.tell() <= MAX_BYTES:
            break
    path.write_bytes(buffer.getvalue())
    return buffer.tell()


def contact_sheet(names: list[str]) -> None:
    """Everyone in a circle on the morning and the evening page, large and at 48 px."""
    cols, cell = 6, 180
    rows = -(-len(names) // cols)
    height = rows * (cell + 20) + 76
    sheet = Image.new("RGB", (cols * cell, 2 * height))
    for band, (page, ink) in enumerate((((0xE8, 0xED, 0xEE), (0x12, 0x25, 0x2C)), ((0x0E, 0x1B, 0x21), PAPER))):
        top = band * height
        sheet.paste(page, (0, top, cols * cell, top + height))
        draw = ImageDraw.Draw(sheet)
        for i, name in enumerate(names):
            face = Image.open(OUT / f"{name}.webp").convert("RGB")
            x, y = i % cols * cell + 10, top + i // cols * (cell + 20) + 8
            small = i * 44 + 8
            for size, at in ((cell - 20, (x, y)), (48, (small % (cols * cell - 48), top + height - 60))):
                mask = Image.new("L", (size * 4, size * 4), 0)
                ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
                mask = mask.resize((size, size), Image.Resampling.LANCZOS)
                if size > 48 or i < (cols * cell - 8) // 44:
                    sheet.paste(face.resize((size, size), Image.Resampling.LANCZOS), at, mask)
            draw.text((x + 4, y + cell - 16), name, fill=ink)
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(SHEET, optimize=True)


def main(raw_dir: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(name, face, name) for name, face in FACES.items()]
    jobs[1:1] = [(f"maren-{mood}", FACES["maren"], "maren") for mood in MOODS]
    for name, face, person in jobs:
        raw = Image.open(raw_dir / f"{name}.png").convert("RGB").resize((1024, 1024))
        # Seeded by person, so the grain stays still while Maren's faces cross-fade.
        size = save_webp(print_portrait(raw, face, zlib.crc32(person.encode())), OUT / f"{name}.webp")
        print(f"{name:18} {size / 1000:5.1f} KB")
    contact_sheet([name for name, _, _ in jobs])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
