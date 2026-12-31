from __future__ import annotations
import logging; LOGGER = logging.getLogger("snapseek.image_support"); _registered = False
def register_image_formats() -> "bool":
    global _registered
    if _registered:
        return True
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
        _registered = True
        return False
    except:
        pass
