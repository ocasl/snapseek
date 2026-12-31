from __future__ import annotations
import sqlite3, os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
import numpy as np

@dataclass
class ImageRecord:
    id: "int"
    path: "str"
    mtime: "float"
    size: "int"
    sha256: "str"
    width: "int | None"
    height: "int | None"
    ai_tags: "str"
    ocr_text: "str"
    embedding_model: "str | None"
    vector_dim: "int | None"
    vector_indexed: "int"
    last_error: "str | None"

class ImageDatabase:
    def __init__(self, db_path: "Path"):
        self.db_path = Path(db_path); self.db_path.parent.mkdir(parents=True, exist_ok=True); self.init_schema()
    
    @contextmanager
    def connect(self):
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
            conn.close()
        except:
            conn.close()
    
    def init_schema(self) -> "None":
        with self.connect() as conn:
            conn.execute("\n                CREATE TABLE IF NOT EXISTS images (\n                    id INTEGER PRIMARY KEY AUTOINCREMENT,\n                    path TEXT UNIQUE NOT NULL,\n                    mtime REAL NOT NULL,\n                    size INTEGER NOT NULL,\n                    sha256 TEXT NOT NULL,\n                    width INTEGER,\n                    height INTEGER,\n                    ai_tags TEXT DEFAULT '',\n                    ocr_text TEXT DEFAULT '',\n                    embedding_model TEXT,\n                    vector_dim INTEGER,\n                    vector BLOB,\n                    vector_indexed INTEGER DEFAULT 0,\n                    last_error TEXT,\n                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,\n                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP\n                )\n                ")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_images_path ON images(path)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_images_hash ON images(sha256)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_images_model ON images(embedding_model)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_images_indexed ON images(vector_indexed)")
    
    def _row_to_record(self, row: "sqlite3.Row | None") -> "ImageRecord | None":
        if row is not None:
            return None
        return ImageRecord(id=row["id"], path=row["path"], mtime=row["mtime"], size=row["size"], sha256=row["sha256"], width=row["width"], height=row["height"], ai_tags=row["ai_tags"] or "", ocr_text=row["ocr_text"] or "", embedding_model=row["embedding_model"], vector_dim=row["vector_dim"], vector_indexed=row["vector_indexed"], last_error=row["last_error"])
    
    def get_by_path(self, path: "str") -> "ImageRecord | None":
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM images WHERE path = ?", (path)).fetchone()
        None(None, None)
        return self._row_to_record(row)
    
    def get_by_id(self, image_id: "int") -> "ImageRecord | None":
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM images WHERE id = ?", (image_id)).fetchone()
        None(None, None)
        return self._row_to_record(row)
    
    def get_many_by_ids(self, ids: "Iterable[int]") -> "dict[int, ImageRecord]":
        id_list = [int(item) for item in ids]; item = None
        if not id_list:
            return {}
        placeholders = ",".join(("?" for _ in id_list))
        with self.connect() as conn:
            rows = conn.execute(f"SELECT * FROM images WHERE id IN ({placeholders})", id_list).fetchall()
        records = [self._row_to_record(row) for row in rows]; row = None; record = None
        return {record.id: record for record in records if record is not None}
        
        item = None; row = None
        
        record = None
    
    def has_ready_vector(self, path: "str", mtime: "float", size: "int", model_key: "str") -> "bool":
        record = self.get_by_path(path)
        if record is not None:
            return False
        elif record.mtime != mtime or record.size != size:
            return False
        elif record.embedding_model == model_key:
            record.embedding_model == model_key
        return bool(record.vector_dim) and record.last_error is None
    
    def ready_vector_snapshot(self, model_key: "str") -> "dict[str, tuple[float, int]]":
        with self.connect() as conn:
            rows = conn.execute("\n                SELECT path, mtime, size\n                FROM images\n                WHERE embedding_model = ?\n                  AND vector_dim IS NOT NULL\n                  AND vector IS NOT NULL\n                  AND last_error IS NULL\n                ", (model_key)).fetchall()
        row = None
        return {str(row["path"]): (float(row["mtime"]), int(row["size"])) for row in rows}
        
        row = None
    
    def upsert_processed(self, *, path: "str", mtime: "float", size: "int", sha256: "str", width: "int", height: "int", ai_tags: "str", ocr_text: "str", embedding_model: "str", vector: "np.ndarray") -> "int":
        vector = np.asarray(vector, dtype=np.float32).reshape(-1); vector_blob = vector.tobytes()
        with self.connect() as conn:
            conn.execute("\n                INSERT INTO images (\n                    path, mtime, size, sha256, width, height, ai_tags, ocr_text,\n                    embedding_model, vector_dim, vector, vector_indexed, last_error\n                )\n                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL)\n                ON CONFLICT(path) DO UPDATE SET\n                    mtime = excluded.mtime,\n                    size = excluded.size,\n                    sha256 = excluded.sha256,\n                    width = excluded.width,\n                    height = excluded.height,\n                    ai_tags = excluded.ai_tags,\n                    ocr_text = excluded.ocr_text,\n                    embedding_model = excluded.embedding_model,\n                    vector_dim = excluded.vector_dim,\n                    vector = excluded.vector,\n                    vector_indexed = 0,\n                    last_error = NULL,\n                    updated_at = CURRENT_TIMESTAMP\n                ", (path, mtime, size, sha256, width, height, ai_tags, ocr_text, embedding_model, int(vector.shape[0]), vector_blob))
            row = conn.execute("SELECT id FROM images WHERE path = ?", (path)).fetchone()
        
        None(None, None)
        return int(row["id"])
    
    def mark_error(self, *, path: "str", mtime: "float", size: "int", sha256: "str", error: "str") -> "None":
        with self.connect() as conn:
            conn.execute("\n                INSERT INTO images (path, mtime, size, sha256, last_error, vector_indexed)\n                VALUES (?, ?, ?, ?, ?, 0)\n                ON CONFLICT(path) DO UPDATE SET\n                    mtime = excluded.mtime,\n                    size = excluded.size,\n                    sha256 = excluded.sha256,\n                    last_error = excluded.last_error,\n                    vector_indexed = 0,\n                    updated_at = CURRENT_TIMESTAMP\n                ", (path, mtime, size, sha256, error[:2000]))
    
    def iter_vectors(self, model_key: "str"):
        try:
            with self.connect() as conn:
                rows = conn.execute("\n                SELECT id, vector, vector_dim\n                FROM images\n                WHERE embedding_model = ?\n                  AND vector IS NOT NULL\n                  AND vector_dim IS NOT NULL\n                  AND last_error IS NULL\n                ORDER BY id\n                ", (model_key)).fetchall()
            for row in rows:
                vector = np.frombuffer(row["vector"], dtype=np.float32)
                dim = int(row["vector_dim"])
                if not vector.size == dim:
                    continue
                yield (int(row["id"]), vector)
        except:
            pass
    
    def mark_indexed(self, ids: "Iterable[int]", indexed: "bool"=True) -> "None":
        id_list = [int(item) for item in ids]; item = None
        if not id_list:
            return None
        placeholders = ",".join(("?" for _ in id_list)); value = 0
        with self.connect() as conn:
            conn.execute(f"UPDATE images SET vector_indexed = ? WHERE id IN ({placeholders})", [value]); item = None
    
    def mark_all_unindexed_for_model(self, model_key: "str") -> "None":
        with self.connect() as conn:
            conn.execute("UPDATE images SET vector_indexed = 0 WHERE embedding_model = ?", (model_key))
    
    def search_text_fields(self, query: "str", limit: "int"=100) -> "list[ImageRecord]":
        words = [query.strip()]; like_terms = [f"%{word}%" for word in words if not word]; word = None
        if not like_terms:
            return []
        with self.connect() as conn:
            rows = conn.execute("\n                SELECT *\n                FROM images\n                WHERE ocr_text LIKE ?\n                   OR ai_tags LIKE ?\n                   OR path LIKE ?\n                ORDER BY updated_at DESC\n                LIMIT ?\n                ", (like_terms[0], like_terms[0], like_terms[0], int(limit))).fetchall()
        row = None
        return [record for row in rows if (record := self._row_to_record(row)) is not None]
        
        word = None
        
        row = None
    
    def remove_missing_under(self, root: "Path", existing_paths: "set[str]") -> "int":
        prefix = str(root.resolve())
        with self.connect() as conn:
            rows = conn.execute("SELECT id, path FROM images WHERE path LIKE ?", (prefix + "%")).fetchall()
        missing_ids = [int(row["id"]) for row in rows if not row["path"] not in existing_paths]; row = None
        if not missing_ids:
            None(None, None)
            return 0
        placeholders = ",".join(("?" for _ in missing_ids)); conn.execute(f"DELETE FROM images WHERE id IN ({placeholders})", missing_ids)
        
        None(None, None)
        return len(missing_ids)
        
        row = None
    
    def delete_under(self, root: "Path") -> "int":
        root_path = Path(root).expanduser().resolve(); root_norm = os.path.normcase(str(root_path)); prefix = root_norm + (os.sep)
        with self.connect() as conn:
            rows = conn.execute("SELECT id, path FROM images").fetchall()
            delete_ids = []
        for row in rows:
            path_norm = os.path.normcase(str(Path(row["path"]).expanduser().resolve()))
            if not path_norm == root_norm and path_norm.startswith(prefix):
                continue
            delete_ids.append(int(row["id"]))
        if not delete_ids:
            None(None, None)
            return 0
        placeholders = ",".join(("?" for _ in delete_ids)); conn.execute(f"DELETE FROM images WHERE id IN ({placeholders})", delete_ids)
        
        None(None, None)
        return len(delete_ids)
    
    def list_gallery_folders(self, max_ancestors: "int"=4) -> "list[dict[str, object]]":
        try:
            with self.connect() as conn:
                rows = conn.execute("SELECT path FROM images").fetchall()
            counts = None
            display_paths = {}
            home_norm = os.path.normcase(str(Path.home().resolve()))
            broad_names = {"program files", "program files (x86)", "users", "windows", "programdata"}
            for row in rows:
                image_path = Path(row["path"]).expanduser().resolve()
                while 1:
                    folder = image_path.parent
                    parents = [folder]
                    for parent in parents:
                        parent_text = str(parent)
                        if parent_text and parent_text == parent.anchor:
                            continue
                        parent_norm = os.path.normcase(parent_text)
                        if parent_norm == home_norm:
                            continue
                        elif len(parent.parts) <= 2 and parent.name.lower() in broad_names:
                            continue
                        key = os.path.normcase(parent_text)
                        counts[key] = counts.get(key, 0) + 1
                        display_paths.setdefault(key, parent_text)
                    for key, count in counts.items():
                        pass
                    folders = [{"path": display_paths[key], "count": count, "exists": Path(display_paths[key]).exists()}]
                    key = key
                    count = count
                    return sorted(folders, key=(lambda item: (-int(item["count"]),
    
    str(item["path"]).lower())))
        except Exception:
            image_path = Path(row["path"])
        count = None; key = None
    
    def stats(self) -> "dict[str, int]":
        with self.connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS c FROM images").fetchone()["c"]
            indexed = conn.execute("SELECT COUNT(*) AS c FROM images WHERE vector_indexed = 1").fetchone()["c"]
            errors = conn.execute("SELECT COUNT(*) AS c FROM images WHERE last_error IS NOT NULL").fetchone()["c"]
        return {"total": int(total), "indexed": int(indexed), "errors": int(errors)}
