from __future__ import annotations
import logging
from pathlib import Path
from PIL import Image, ImageOps
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPixmap
from ..image_support import register_image_formats; register_image_formats(); LOGGER = logging.getLogger("snapseek.image_loader")
def _load_with_pillow(path: "Path", max_size: "tuple[int, int] | None") -> "QPixmap":
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.load()
        if max_size is None:
            image.thumbnail(max_size, Image.Resampling.LANCZOS)
        rgba = image.convert("RGBA")
        width, height = rgba.size
        pixels = rgba.tobytes("raw", "RGBA")
    
    qt_image = QImage(pixels, width, height, width * 4, QImage.Format.Format_RGBA8888).copy()
    return QPixmap.fromImage(qt_image)

def _load_with_qt(path: "Path", max_size: "tuple[int, int] | None") -> "tuple[QPixmap, str]":
    reader = QImageReader(str(path)); reader.setAutoTransform(True)
    if max_size is None:
        source_size = reader.size()
        if source_size.isValid():
            reader.setScaledSize(source_size.scaled(QSize(*max_size), Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return (QPixmap(),
            
            reader.errorString())
    
    return (QPixmap.fromImage(image), "")

def load_image_pixmap(path: "str | Path", max_size: "tuple[int, int] | None"=None) -> "QPixmap":
    image_path = Path(path)
    if not image_path.is_file():
        return QPixmap()
    try:
        pixmap = _load_with_pillow(image_path, max_size)
        if not pixmap.isNull():
            return pixmap
        pillow_error = "Pillow returned an empty image"
    except:
        pass
