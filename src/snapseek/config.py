from __future__ import annotations
import os
from pathlib import Path; APP_NAME = "SnapSeek"; SUPPORTED_EXTENSIONS = {".bmp", ".jpg", ".png", ".tif", ".avif", ".heic", ".heif", ".jpeg", ".tiff", ".webp"}; IMAGE_FILE_DIALOG_FILTER = "Images (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.heic *.heif *.avif)"
def app_data_dir() -> "Path":
    configured = os.getenv("SNAPSEEK_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SnapSeek"
    
    return Path.home() / ".snapseek"

DATA_DIR = app_data_dir(); DB_PATH = DATA_DIR / "images.db"; INDEX_DIR = DATA_DIR / "indexes"; MODEL_BACKEND = os.getenv("SNAPSEEK_MODEL_BACKEND", "openclip").strip().lower(); OPENCLIP_MODEL = os.getenv("SNAPSEEK_OPENCLIP_MODEL", "ViT-B-32")

OPENCLIP_PRETRAINED = os.getenv("SNAPSEEK_OPENCLIP_PRETRAINED", "laion2b_s34b_b79k"); DEVICE = os.getenv("SNAPSEEK_DEVICE", "auto").strip().lower()
