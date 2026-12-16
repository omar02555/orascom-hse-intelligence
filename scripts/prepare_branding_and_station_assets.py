"""Extract transparent Orascom logos and Ahmed Omar Hashem Station P&ID PNGs."""

from __future__ import annotations

from pathlib import Path
import shutil

import numpy as np
from PIL import Image, ImageDraw
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = Path(
    "/home/omarradwan/.gemini/antigravity/brain/7791720b-d64b-4a64-a454-43819ed9696d/.user_uploaded"
)

LOGO_SRC = UPLOAD_DIR / "media_1797324339419_dbbde561.png"
NORTH_PDF_SRC = UPLOAD_DIR / "media_1797326086226_a07e01d1.pdf"
SOUTH_PDF_SRC = UPLOAD_DIR / "media_1797326088930_2253b20f.pdf"

STATIC_IMG_DIR = BASE_DIR / "static" / "img"
STATION_DOCS_DIR = BASE_DIR / "source_documents" / "station_diagrams"


def build_logos() -> None:
    STATIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.open(LOGO_SRC).convert("RGBA")
    arr = np.array(img)

    # Clear near-white backdrop while keeping subtle anti-aliasing edges clean
    near_white = (arr[:, :, 0] > 242) & (arr[:, :, 1] > 242) & (arr[:, :, 2] > 242)
    arr[near_white, 3] = 0
    transparent_img = Image.fromarray(arr, mode="RGBA")

    bbox = transparent_img.getbbox()
    if bbox is None:
        raise RuntimeError("Logo cropping produced an empty bounding box.")
    pad = 16
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(transparent_img.width, bbox[2] + pad)
    y1 = min(transparent_img.height, bbox[3] + pad)

    cropped = transparent_img.crop((x0, y0, x1, y1))
    cropped.save(STATIC_IMG_DIR / "orascom-logo.png", format="PNG")

    # Build white/silver inverted variant for dark Apple glass navbar & dark hero surfaces
    c_arr = np.array(cropped)
    alpha = c_arr[:, :, 3]
    r = c_arr[:, :, 0].astype(np.int16)
    g = c_arr[:, :, 1].astype(np.int16)
    b = c_arr[:, :, 2].astype(np.int16)

    navy_mask = (alpha > 0) & (b > r + 25) & (r < 60)
    other_fg_mask = (alpha > 0) & (~navy_mask)

    white_arr = np.zeros_like(c_arr)
    white_arr[navy_mask, 0] = 255
    white_arr[navy_mask, 1] = 255
    white_arr[navy_mask, 2] = 255
    white_arr[navy_mask, 3] = alpha[navy_mask]

    white_arr[other_fg_mask, 0] = 210
    white_arr[other_fg_mask, 1] = 214
    white_arr[other_fg_mask, 2] = 220
    white_arr[other_fg_mask, 3] = alpha[other_fg_mask]

    white_logo = Image.fromarray(white_arr, mode="RGBA")
    white_logo.save(STATIC_IMG_DIR / "orascom-logo-white.png", format="PNG")

    # Build 64x64 rounded navy favicon featuring the emblem silhouette from the right edge of white_logo
    w_w, w_h = white_logo.size
    emblem = white_logo.crop((int(w_w * 0.77), 0, w_w, w_h))
    e_bbox = emblem.getbbox()
    if e_bbox:
        emblem = emblem.crop(e_bbox)
    emblem.thumbnail((44, 44), Image.Resampling.LANCZOS)

    favicon = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(favicon)
    draw.rounded_rectangle([(0, 0), (63, 63)], radius=14, fill=(1, 61, 125, 255))
    paste_x = (64 - emblem.width) // 2
    paste_y = (64 - emblem.height) // 2
    favicon.paste(emblem, (paste_x, paste_y), emblem)
    favicon.save(STATIC_IMG_DIR / "favicon.png", format="PNG")
    print(f"Logos saved: {STATIC_IMG_DIR} ({cropped.size})")


def extract_station_diagrams() -> None:
    STATION_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    north_pdf_dst = STATION_DOCS_DIR / "ahmed_omar_hashem_north_sector.pdf"
    south_pdf_dst = STATION_DOCS_DIR / "ahmed_omar_hashem_south_sector.pdf"
    shutil.copy2(NORTH_PDF_SRC, north_pdf_dst)
    shutil.copy2(SOUTH_PDF_SRC, south_pdf_dst)

    page_specs = [
        (north_pdf_dst, 0, "ground-floor-north.png", 0),
        (north_pdf_dst, 1, "first-floor-north.png", 0),
        (north_pdf_dst, 2, "mezzanine-floor-north.png", 0),
        (south_pdf_dst, 0, "first-floor-south.png", 0),
        (south_pdf_dst, 1, "ground-floor-south.png", 0),
        (south_pdf_dst, 2, "mezzanine-floor-south.png", 180),
    ]

    readers: dict[Path, PdfReader] = {}
    for pdf_path, page_idx, out_name, rotate_deg in page_specs:
        reader = readers.setdefault(pdf_path, PdfReader(str(pdf_path)))
        page = reader.pages[page_idx]
        imgs = [im for im in page.images if im.image is not None]
        if not imgs:
            raise RuntimeError(f"No embedded images on {pdf_path.name} page {page_idx + 1}")
        largest = max(imgs, key=lambda im: im.image.size[0] * im.image.size[1])
        out_img = largest.image.convert("RGB")
        if rotate_deg:
            out_img = out_img.rotate(rotate_deg, expand=True)
        out_file = STATION_DOCS_DIR / out_name
        out_img.save(out_file, format="PNG")
        print(f"Extracted {out_name}: {out_img.size}")


if __name__ == "__main__":
    build_logos()
    extract_station_diagrams()
