import hashlib
import io
import logging
import os
import uuid
from fastapi import HTTPException, UploadFile
from PIL import Image as PILImage, ImageOps

from app.core.config import settings
from app.services.image_io import decode_heif_to_pil, is_heif_data

logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = int(os.getenv("MAX_VIDEO_UPLOAD_MB", "100")) * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


class StorageService:
    """
    Local storage service with upload type/size validation, EXIF-before-strip
    sanitization, and SHA-256 content addressing.
    """

    def __init__(self):
        self.upload_dir = os.path.join(settings.STORAGE_DIR, "uploads")
        os.makedirs(self.upload_dir, exist_ok=True)
        self.last_sha256: str = ""

    def _validate_and_sanitize_image_bytes(
        self,
        content: bytes,
        filename: str,
        apply_exif_strip: bool = True,
    ) -> tuple[bytes, str]:
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
        if len(content) > MAX_UPLOAD_BYTES:
            max_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {max_mb} MB.",
            )

        ext = os.path.splitext(filename or "")[1].lower() or ".jpg"
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{ext}'. Allowed image types: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.",
            )

        if is_heif_data(filename, content):
            try:
                # decode_heif_to_pil applies libheif container irot; saving without exif= strips PII
                pil_im = decode_heif_to_pil(content)
                buf = io.BytesIO()
                pil_im.save(buf, format="JPEG", quality=92)
                return buf.getvalue(), ".jpg"
            except Exception as exc:
                logger.exception("Failed to decode HEIC/HEIF upload %s", filename)
                raise HTTPException(
                    status_code=400,
                    detail=f"RETAKE_PHOTO: Unable to decode HEIC/HEIF image ({exc}).",
                )

        try:
            with PILImage.open(io.BytesIO(content)) as raw_im:
                raw_im.load()
                fmt = (raw_im.format or "").upper()
                if fmt not in ("JPEG", "PNG", "WEBP"):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid or unsupported image content format '{fmt}'.",
                    )
                if not apply_exif_strip:
                    return content, (".png" if fmt == "PNG" else ".jpg")

                # Apply EXIF orientation FIRST so upright rotation is preserved, then strip all EXIF/GPS metadata
                transposed = ImageOps.exif_transpose(raw_im)
                out_fmt = "PNG" if fmt == "PNG" else "JPEG"
                if out_fmt == "JPEG" and transposed.mode != "RGB":
                    transposed = transposed.convert("RGB")
                buf = io.BytesIO()
                if out_fmt == "PNG":
                    transposed.save(buf, format="PNG")
                    return buf.getvalue(), ".png"
                transposed.save(buf, format="JPEG", quality=92)
                return buf.getvalue(), ".jpg"
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}")

    async def save_upload(self, file: UploadFile, inspection_id: str) -> str:
        insp_dir = os.path.join(self.upload_dir, inspection_id)
        os.makedirs(insp_dir, exist_ok=True)

        raw_content = await file.read()
        sanitized_bytes, out_ext = self._validate_and_sanitize_image_bytes(
            raw_content, file.filename or "upload.jpg", apply_exif_strip=True
        )

        target_path = os.path.join(insp_dir, f"{uuid.uuid4()}{out_ext}")
        with open(target_path, "wb") as out_file:
            out_file.write(sanitized_bytes)

        self.last_sha256 = hashlib.sha256(sanitized_bytes).hexdigest()
        return target_path

    async def save_video_upload(self, file: UploadFile, inspection_id: str) -> str:
        """Validate extension/size and store a temporary inspection video for frame sampling."""
        ext = os.path.splitext(file.filename or "")[1].lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported video type '{ext}'. Allowed video types: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.",
            )
        raw_content = await file.read()
        if not raw_content:
            raise HTTPException(status_code=400, detail="Uploaded video file is empty.")
        if len(raw_content) > MAX_VIDEO_UPLOAD_BYTES:
            max_mb = MAX_VIDEO_UPLOAD_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded video exceeds maximum allowed size of {max_mb} MB.",
            )
        insp_dir = os.path.join(self.upload_dir, inspection_id)
        os.makedirs(insp_dir, exist_ok=True)
        target_path = os.path.join(insp_dir, f"{uuid.uuid4()}{ext}")
        with open(target_path, "wb") as out_file:
            out_file.write(raw_content)
        self.last_sha256 = hashlib.sha256(raw_content).hexdigest()
        return target_path

    def save_bytes(self, image_bytes: bytes, inspection_id: str, filename: str = "capture.jpg") -> str:
        insp_dir = os.path.join(self.upload_dir, inspection_id)
        os.makedirs(insp_dir, exist_ok=True)

        sanitized_bytes, out_ext = self._validate_and_sanitize_image_bytes(
            image_bytes, filename, apply_exif_strip=True
        )
        stem = os.path.splitext(filename)[0]
        target_path = os.path.join(insp_dir, f"{uuid.uuid4()}_{stem}{out_ext}")
        with open(target_path, "wb") as out_file:
            out_file.write(sanitized_bytes)

        self.last_sha256 = hashlib.sha256(sanitized_bytes).hexdigest()
        return target_path

    def get_relative_url(self, file_path: str) -> str:
        normalized = file_path.replace("\\", "/")
        if "storage" in normalized:
            idx = normalized.find("storage")
            return "/" + normalized[idx:]
        return file_path


storage_service = StorageService()
