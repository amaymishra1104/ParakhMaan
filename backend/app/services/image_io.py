import io
import logging
import os
import uuid
from typing import Optional, Union

import cv2
import numpy as np
from PIL import Image as PILImage, ImageOps

logger = logging.getLogger(__name__)

_HEIF_BRANDS = (
    b"ftypheic",
    b"ftypheix",
    b"ftyphevc",
    b"ftyphevx",
    b"ftypheim",
    b"ftypheis",
    b"ftypmif1",
    b"ftypmsf1",
)


def is_heif_data(filename: Optional[str] = None, header: bytes = b"") -> bool:
    """Return True when filename extension or ISO-BMFF header indicates HEIC/HEIF."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in (".heic", ".heif"):
        return True
    head = header[:32]
    return any(brand in head for brand in _HEIF_BRANDS)


def decode_heif_to_pil(source: Union[bytes, str]) -> PILImage.Image:
    """Decode a HEIC/HEIF buffer or path into an upright RGB PIL Image.

    Uses pillow_heif.read_heif() directly instead of Pillow's plugin hook to avoid
    Pillow 10.x / pillow_heif 1.x '_im' AttributeError incompatibilities.
    libheif already applies the container irot/imir transform during read_heif(),
    so applying ImageOps.exif_transpose() using stale iPhone EXIF tag 6 would
    double-rotate upright HEIC photos sideways.
    """
    import pillow_heif

    heif_file = pillow_heif.read_heif(source)
    pil_im = PILImage.frombytes(heif_file.mode, heif_file.size, heif_file.data, "raw")
    return pil_im.convert("RGB")


def convert_heif_bytes_to_jpeg(content: bytes, target_dir: str, quality: int = 92) -> str:
    """Convert raw HEIC/HEIF bytes into a JPEG inside target_dir and return its path."""
    pil_im = decode_heif_to_pil(content)
    jpeg_path = os.path.join(target_dir, f"{uuid.uuid4()}.jpg")
    pil_im.save(jpeg_path, "JPEG", quality=quality)
    return jpeg_path


def convert_file_to_jpeg_if_heif(image_path: str, quality: int = 92) -> str:
    """If an existing file on disk is HEIC/HEIF, convert it to an adjacent .jpg."""
    if not image_path or not os.path.exists(image_path):
        return image_path
    with open(image_path, "rb") as fh:
        head = fh.read(32)
    if not is_heif_data(image_path, head):
        return image_path
    pil_im = decode_heif_to_pil(image_path)
    stem = os.path.splitext(image_path)[0]
    jpeg_path = f"{stem}.jpg"
    pil_im.save(jpeg_path, "JPEG", quality=quality)
    return jpeg_path


def load_image_bgr(image_path: str) -> Optional[np.ndarray]:
    """Decode any supported image file (including HEIC/HEIF) to a BGR numpy array."""
    if not image_path or not os.path.exists(image_path):
        return None

    try:
        with open(image_path, "rb") as fh:
            head = fh.read(32)
    except OSError:
        head = b""

    if is_heif_data(image_path, head):
        try:
            pil_im = decode_heif_to_pil(image_path)
            return cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)
        except Exception:
            logger.exception("Failed to decode HEIC/HEIF image: %s", image_path)

    # Check EXIF orientation before cv2.imread so portrait JPEG/TIFF photos never
    # load sideways across OpenCV versions (e.g. headless 4.x vs 5.0).
    try:
        with PILImage.open(image_path) as raw_im:
            exif_orient = raw_im.getexif().get(0x0112, 1)
            if exif_orient not in (1, None):
                pil_im = ImageOps.exif_transpose(raw_im).convert("RGB")
                return cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)
    except Exception:
        pass

    img = cv2.imread(image_path)
    if img is not None:
        return img

    try:
        with PILImage.open(image_path) as raw_im:
            pil_im = ImageOps.exif_transpose(raw_im).convert("RGB")
            return cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)
    except Exception:
        logger.exception("Unable to decode image file: %s", image_path)
        return None
