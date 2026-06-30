import hashlib
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import get_settings


class StorageService:
    def __init__(self) -> None:
        settings = get_settings()
        self.root = settings.storage_root
        self.uploads_dir = self.root
        self.parsed_dir = settings.project_root / "data" / "parsed"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.parsed_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def compute_hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def save_upload(self, upload: UploadFile) -> dict[str, str | int]:
        content = upload.file.read()
        file_hash = self.compute_hash(content)
        ext = Path(upload.filename or "upload").suffix
        stored_name = f"{file_hash[:16]}_{uuid4().hex[:8]}{ext}"
        dest = self.uploads_dir / stored_name
        dest.write_bytes(content)
        settings = get_settings()
        rel = dest.relative_to(settings.project_root)
        return {
            "file_path": str(rel).replace("\\", "/"),
            "stored_path": str(dest),
            "original_filename": upload.filename or stored_name,
            "file_hash": file_hash,
            "mime_type": upload.content_type or "application/octet-stream",
            "size_bytes": len(content),
        }

    def save_bytes(
        self,
        data: bytes,
        filename: str,
        subdir: str = "uploads",
    ) -> dict[str, str | int]:
        base = self.root if subdir == "uploads" else self.parsed_dir
        file_hash = self.compute_hash(data)
        ext = Path(filename).suffix
        stored_name = f"{file_hash[:16]}_{uuid4().hex[:8]}{ext}"
        dest = base / stored_name
        dest.write_bytes(data)
        settings = get_settings()
        rel = dest.relative_to(settings.project_root)
        return {
            "file_path": str(rel).replace("\\", "/"),
            "stored_path": str(dest),
            "original_filename": filename,
            "file_hash": file_hash,
            "size_bytes": len(data),
        }

    def delete_file(self, file_path: str) -> None:
        settings = get_settings()
        path = settings.project_root / file_path
        if path.exists() and path.is_file():
            path.unlink()

    def copy_local_path(self, local_path: str) -> dict[str, str | int]:
        src = Path(local_path).expanduser().resolve()
        if not src.exists():
            raise FileNotFoundError(f"Path not found: {local_path}")
        if src.is_dir():
            return {
                "local_path": str(src),
                "is_directory": True,
            }
        data = src.read_bytes()
        info = self.save_bytes(data, src.name)
        info["local_path"] = str(src)
        info["is_directory"] = False
        return info


storage_service = StorageService()
