from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from .database import ImageDatabase, ImageRecord
from .embedding import EmbeddingService
from .faiss_index import FaissVectorIndex

@dataclass
class SearchResult:
    id: "int"
    path: "str"
    file_name: "str"
    score: "float"

class ImageSearchService:
    def __init__(self, db: "ImageDatabase", embedder: "EmbeddingService", vector_index: "FaissVectorIndex"):
        self.db = db; self.embedder = embedder; self.vector_index = vector_index
    
    def _record_to_result(self, record: "ImageRecord", score: "float") -> "SearchResult":
        return SearchResult(id=record.id, path=record.path, file_name=Path(record.path).name, score=float(score))
    
    def search_by_image(self, image_path: "str | Path", limit: "int"=20) -> "list[SearchResult]":
        vector = self.embedder.encode_image(image_path); vector_hits = self.vector_index.search(self.embedder.model_key, vector, limit=limit); records = self.db.get_many_by_ids((image_id for image_id, _ in vector_hits)); results = []
        for image_id, score in vector_hits:
            record = records.get(image_id)
            if not record:
                continue
            results.append(self._record_to_result(record, score))
        return results
