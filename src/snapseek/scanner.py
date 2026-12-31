from __future__ import annotations
from pathlib import Path
from typing import Callable
from .database import ImageDatabase
from .embedding import EmbeddingService
from .faiss_index import FaissVectorIndex
from .utils import image_size, iter_image_files, metadata_fingerprint, normalize_path
ProgressCallback = Callable[([int, int, str, str],
    None)]
class ImageScanner:
    def __init__(self, db: "ImageDatabase", embedder: "EmbeddingService", vector_index: "FaissVectorIndex"):
        self.db = db; self.embedder = embedder; self.vector_index = vector_index
    
    def scan_folder(self, folder: "str | Path", progress: "ProgressCallback | None"=None) -> "dict[str, int]":
        try:
            root = Path(folder).expanduser().resolve()
            files = [path.resolve() for path in iter_image_files(root)]
            path = None
            total = len(files)
            processed = 0
            skipped = 0
            errors = 0
            existing_paths = {normalize_path(path) for path in files}
            path = None
            ready_snapshot = self.db.ready_vector_snapshot(self.embedder.model_key)
            for index, path in enumerate(files, start=1):
                path_str = normalize_path(path)
                stat = path.stat()
                mtime = float(stat.st_mtime)
                size = int(stat.st_size)
                ready = ready_snapshot.get(path_str)
                if ready == (mtime, size):
                    skipped += 1
                    if progress:
                        progress(index, total, path_str, "跳过")
                    continue
                elif progress:
                    progress(index, total, path_str, "提取向量")
                digest = metadata_fingerprint(path, stat)
                width, height = image_size(path)
                vector = self.embedder.encode_image(path)
                self.db.upsert_processed(path=path_str, mtime=mtime, size=size, sha256=digest, width=width, height=height, ai_tags="", ocr_text="", embedding_model=self.embedder.model_key, vector=vector)
                processed += 1
            removed = self.db.remove_missing_under(root, existing_paths)
            if processed or removed:
                index_info = self.vector_index.build(self.embedder.model_key)
                indexed = index_info["count"]
            else:
                index = self.vector_index.load_or_build(self.embedder.model_key)
                indexed = 0
            return {"total": total, "processed": processed, "skipped": skipped, "errors": errors, "removed": removed, "indexed": indexed}
            path = None
            path = None
        except Exception:
            self.db.mark_error(path=path_str, mtime=float(stat.st_mtime), size=int(stat.st_size), sha256=metadata_fingerprint(path, stat), error=str(exc))
        if progress:
            progress(index, total, path_str, f"失败：{exc}")
