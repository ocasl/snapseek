from __future__ import annotations
from . import config
from .database import ImageDatabase
from .embedding import EmbeddingService
from .faiss_index import FaissVectorIndex
from .scanner import ImageScanner
from .search import ImageSearchService

class AppServices:
    def __init__(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True); config.INDEX_DIR.mkdir(parents=True, exist_ok=True); self.db = ImageDatabase(config.DB_PATH); self.embedder = EmbeddingService(); self.vector_index = FaissVectorIndex(self.db, config.INDEX_DIR)
        
        self.scanner = ImageScanner(self.db, self.embedder, self.vector_index)
        
        self.search = ImageSearchService(self.db, self.embedder, self.vector_index)
