from __future__ import annotations
import hashlib, os, subprocess, sys, ctypes
from pathlib import Path
from PIL import Image
from .config import SUPPORTED_EXTENSIONS
from .image_support import register_image_formats; register_image_formats()
def is_supported_image(path: "Path") -> "bool":
    if path.is_file():
        path.is_file()
    return path.suffix.lower() in SUPPORTED_EXTENSIONS

def iter_image_files(root: "Path"):
    try:
        for dirpath, _, filenames in os.walk(root):
            for filename in filenames:
                path = Path(dirpath) / filename
                if not path.suffix.lower() in SUPPORTED_EXTENSIONS:
                    continue
                    try:
                        yield path
                        return None
                    except:
                        pass
    except:
        pass

def sha256_file(path: "Path", chunk_size: "int"=1_048_576) -> "str":
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while 1:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    None(None, None)
    return digest.hexdigest()

def metadata_fingerprint(path: "Path", stat_result: "os.stat_result | None"=None) -> "str":
    if not stat_result:
        stat_result
    stat_result = path.stat(); value = f"{path.resolve()}|{stat_result.st_mtime_ns}|{stat_result.st_size}"
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()

def image_size(path: "Path") -> "tuple[int, int]":
    with Image.open(path) as image:
        pass
    None(None, None)
    return image.size

def open_in_explorer(path: "Path") -> "bool":
    try:
        target = path.resolve()
        folder = Path.home()
        if sys.platform == "win32":
            if target.exists() and target.is_file():
                try:
                    shell_execute = ctypes.windll.shell32.ShellExecuteW
                    shell_execute.restype = ctypes.c_void_p
                    result = shell_execute(None, "open", "explorer.exe", _windows_explorer_select_parameters(target), None, 1)
                    if result and int(result) > 32:
                        return True
                    while 1:
                        os.startfile(str(folder))
                        return True
                        subprocess.Popen(["xdg-open",
    
    str(folder)])
                except:
                    pass
    except OSError:
        pass
    return False

def _windows_explorer_select_parameters(target: "Path") -> "str":
    return f"/select,\"{target}\""

def format_score(score: "float") -> "str":
    if score <= 1.0:
        return f"{score * 100:.1f}%"
    
    return f"{score:.3f}"

def normalize_path(path: "Path | str") -> "str":
    return str(Path(path).expanduser().resolve())

def resource_path(relative_path: "str") -> "Path":
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative_path
