import logging
import os
import uuid
import shutil
from fastapi import HTTPException, UploadFile
from app.core.config import settings
from app.services.image_io import convert_heif_bytes_to_jpeg, is_heif_data

logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024

class StorageService:
    """
    Local storage service with abstraction for MinIO/S3.
    """

    def __init__(self):
        self.upload_dir = os.path.join(settings.STORAGE_DIR, "uploads")
        os.makedirs(self.upload_dir, exist_ok=True)

    async def save_upload(self, file: UploadFile, inspection_id: str) -> str:
        insp_dir = os.path.join(self.upload_dir, inspection_id)
        os.makedirs(insp_dir, exist_ok=True)

        ext = os.path.splitext(file.filename or "")[1]
        if not ext:
            ext = ".jpg"
        
        unique_filename = f"{uuid.uuid4()}{ext}"
        target_path = os.path.join(insp_dir, unique_filename)

        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
        if len(content) > MAX_UPLOAD_BYTES:
            max_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {max_mb} MB.",
            )

        # Auto-convert iPhone HEIC/HEIF to JPEG so browser preview, OpenCV, OCR, and PDF render natively
        if is_heif_data(file.filename, content):
            try:
                return convert_heif_bytes_to_jpeg(content, insp_dir, quality=92)
            except Exception as exc:
                logger.exception("Failed to convert HEIC/HEIF upload %s to JPEG", file.filename)
                raise HTTPException(
                    status_code=400,
                    detail=f"RETAKE_PHOTO: Unable to decode HEIC/HEIF image ({exc}).",
                )

        with open(target_path, "wb") as out_file:
            out_file.write(content)

        return target_path

    def save_bytes(self, image_bytes: bytes, inspection_id: str, filename: str = "capture.jpg") -> str:
        insp_dir = os.path.join(self.upload_dir, inspection_id)
        os.makedirs(insp_dir, exist_ok=True)

        unique_filename = f"{uuid.uuid4()}_{filename}"
        target_path = os.path.join(insp_dir, unique_filename)

        with open(target_path, "wb") as out_file:
            out_file.write(image_bytes)

        return target_path

    def get_relative_url(self, file_path: str) -> str:
        # Converts local absolute path to static served URL
        normalized = file_path.replace("\\", "/")
        if "storage" in normalized:
            idx = normalized.find("storage")
            return "/" + normalized[idx:]
        return file_path

storage_service = StorageService()
