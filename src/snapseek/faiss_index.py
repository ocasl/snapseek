from __future__ import annotations
import json, re, threading
from pathlib import Path
import numpy as np
from .database import ImageDatabase

def _safe_name(value: "str") -> "str":
    return re.sub("[^A-Za-z0-9_.-]+", "_", value)

class FaissVectorIndex:
    def __init__(self, db: "ImageDatabase", index_dir: "Path"):
        self.db = db; self.index_dir = Path(index_dir); self.index_dir.mkdir(parents=True, exist_ok=True); self._lock = threading.RLock(); self._index = None; self._meta = None
    
    def _paths(self, model_key: "str") -> "tuple[Path, Path]":
        name = _safe_name(model_key)
        return ((self.index_dir) / f"{name}.index", (self.index_dir) / f"{name}.json")
    
    @staticmethod
    def _write_index(index, path: "Path") -> "None":
        import faiss; payload = faiss.serialize_index(index); temporary = path.with_suffix((path.suffix) + ".tmp"); temporary.write_bytes(payload.tobytes()); temporary.replace(path)
    
    @staticmethod
    def _read_index(path: "Path"):
        import faiss; payload = np.frombuffer(path.read_bytes(), dtype=np.uint8)
        return faiss.deserialize_index(payload)
    
    def build(self, model_key: "str") -> "dict[str, int]":
        import faiss
        with self._lock:
            items = list(self.db.iter_vectors(model_key))
            self.db.mark_all_unindexed_for_model(model_key)
        if not items:
            self._index = None
            self._meta = {"model_key": model_key, "dim": 0, "count": 0}
            None(None, None)
            return {"count": 0, "dim": 0}
        for image_id, _ in items:
            pass
        _ = _; image_id = image_id; ids = np.asarray([image_id], dtype=np.int64)
        for _, vector in items:
            pass
        vector = vector; _ = _; vectors = np.vstack([vector]).astype(np.float32)
        
        dim = int(vectors.shape[1]); index = faiss.IndexIDMap2(faiss.IndexFlatIP(dim)); index.add_with_ids(vectors, ids)
        
        index_path, meta_path = self._paths(model_key); self.index_dir.mkdir(parents=True, exist_ok=True); self._write_index(index, index_path); meta = {"model_key": model_key, "dim": dim, "count": int(index.ntotal)}
        
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        
        self.db.mark_indexed(ids.tolist(), indexed=True)
        
        self._index = index
        
        self._meta = meta; None(None, None)
        return {"count": int(index.ntotal), "dim": dim}
        
        _ = None; image_id = None; vector = None; _ = None
    
    def load_or_build(self, model_key: "str"):
        import faiss
        with self._lock:
            pass
        if self._index is None and self._meta and self._meta.get("model_key") == model_key:
            None(None, None)
            return self._index
        index_path, meta_path = self._paths(model_key)
        if index_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("model_key") == model_key:
                self._index = self._read_index(index_path)
                self._meta = meta
                None(None, None)
                return self._index
            while 1:
                self.build(model_key)
                None(None, None)
                return self._index
    
    def search(self, model_key: "str", query_vector: "np.ndarray", limit: "int"=60) -> "list[tuple[int, float]]":
        index = self.load_or_build(model_key)
        if index is None and index.ntotal == 0:
            return []
        vector = np.asarray(query_vector, dtype=np.float32).reshape(1, -1)
        with self._lock:
            scores, ids = index.search(vector, int(limit))
        results = None
        for image_id, score in zip(ids[0], scores[0]):
            if int(image_id) == -1:
                continue
            results.append((int(image_id), float(score)))
        return results
