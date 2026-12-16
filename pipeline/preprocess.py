"""Image loading. Keeps the original size so boxes can be mapped back to pixels."""
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps


@dataclass
class Prepared:
    jpeg_bytes: bytes
    width: int          # size after EXIF rotation, before resizing
    height: int
    ink_score: float    # share of dark pixels in the page centre, used to spot blank pages


def ink_score(img: Image.Image) -> float:
    gray = ImageOps.grayscale(img)
    w = 600
    h = max(1, int(gray.height * w / gray.width))
    arr = np.asarray(gray.resize((w, h)), dtype=np.float32)
    mx, my = int(w * 0.12), int(h * 0.12)          # cut the dark book edge and borders
    core = arr[my:h - my, mx:w - mx]
    if core.size == 0:
        return 0.0
    threshold = np.median(core) - 40
    return float((core < threshold).mean())


def prepare_image(path, max_side: int = 2000, quality: int = 90) -> Prepared:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    width, height = img.size
    score = ink_score(img)
    scale = max_side / max(width, height)
    if scale < 1:
        img = img.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return Prepared(buf.getvalue(), width, height, score)
