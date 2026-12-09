from dataclasses import asdict
from typing import Any, Dict, List
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from sentence_transformers import SentenceTransformer
from .config import COLLECTION_NAME, EMBED_MODEL_NAME, QDRANT_LOCAL_PATH, TOP_K_VECTOR
from .schemas import ChunkRecord
from .utils import stable_int_id

class VectorStore:
    """Gère l’index vectoriel local utilisé pour stocker et rechercher les passages."""

    def __init__(self, qdrant_path: str=QDRANT_LOCAL_PATH, collection_name: str=COLLECTION_NAME):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.qdrant_path = qdrant_path
        self.collection_name = collection_name
        self.client = QdrantClient(path=qdrant_path)
        self.embedder = SentenceTransformer(EMBED_MODEL_NAME)
        self.vector_size = int(self.embedder.get_sentence_embedding_dimension())

    def collection_exists(self) -> bool:
        """Vérifie si la collection vectorielle existe déjà."""
        try:
            collections = self.client.get_collections().collections
            return any((c.name == self.collection_name for c in collections))
        except Exception:
            return False

    def recreate_collection(self):
        """Recrée la collection vectorielle avec les bons paramètres."""
        if self.collection_exists():
            self.client.delete_collection(self.collection_name)
        self.client.create_collection(collection_name=self.collection_name, vectors_config=VectorParams(size=self.vector_size, distance=Distance.COSINE))

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Transforme des textes en vecteurs numériques."""
        vectors = self.embedder.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
        return [v.tolist() if hasattr(v, 'tolist') else list(v) for v in vectors]

    def index_records(self, records: List[ChunkRecord]):
        """Indexe les blocs de connaissance dans la base vectorielle."""
        if not records:
            return
        texts = [r.text for r in records]
        vectors = self.embed_texts(texts)
        points = [PointStruct(id=stable_int_id(record.chunk_id), vector=vector, payload=asdict(record)) for record, vector in zip(records, vectors)]
        self.client.upsert(collection_name=self.collection_name, points=points)

    def search(self, query: str, limit: int=TOP_K_VECTOR) -> List[Dict[str, Any]]:
        """Recherche les blocs les plus proches d’une requête."""
        query_vec = self.embed_texts([query])[0]
        results = self.client.query_points(collection_name=self.collection_name, query=query_vec, limit=limit, with_payload=True)
        return [{'vector_score': float(p.score), 'payload': p.payload} for p in results.points]
