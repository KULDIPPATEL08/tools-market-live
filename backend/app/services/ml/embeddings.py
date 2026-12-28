"""Local similarity backends. No provider calls or automatic model downloads."""
from functools import lru_cache
from pathlib import Path
import os

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from threadpoolctl import threadpool_limits


class EmbeddingUnavailable(RuntimeError):
    """The explicitly selected optional local embedding model is unavailable."""


@lru_cache(maxsize=1)
def _local_model(path: str):
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(
            path, device="cpu", local_files_only=True, trust_remote_code=False
        )
    except Exception as exc:
        raise EmbeddingUnavailable(
            "Install backend/requirements-semantic.txt and configure a valid local "
            "SCOUTBOARD_EMBEDDING_MODEL_PATH."
        ) from exc


def similarity_matrix(texts: list[str], method: str) -> tuple[np.ndarray, str]:
    """Return a bounded cosine matrix plus the actual backend used.

    LSA blends lexical similarity with low-rank latent similarity. Tiny corpora
    use lexical similarity only rather than pretending to learn latent topics.
    """
    with threadpool_limits(limits=2):
        if method == "sentence-transformer":
            path = os.environ.get("SCOUTBOARD_EMBEDDING_MODEL_PATH", "")
            if not path or not Path(path).is_dir():
                raise EmbeddingUnavailable(
                    "Set SCOUTBOARD_EMBEDDING_MODEL_PATH to a local model directory."
                )
            model = _local_model(str(Path(path).resolve()))
            try:
                vectors = model.encode(
                    texts, batch_size=16, show_progress_bar=False,
                    normalize_embeddings=True, convert_to_numpy=True,
                )
                vectors = np.asarray(vectors, dtype=np.float32)
                if (vectors.ndim != 2 or vectors.shape[0] != len(texts)
                        or not np.isfinite(vectors).all()
                        or np.any(np.linalg.norm(vectors, axis=1) == 0)):
                    raise ValueError("Invalid model embeddings")
                similarity = cosine_similarity(vectors)
            except Exception as exc:
                raise EmbeddingUnavailable("Local embedding inference failed.") from exc
            actual = "sentence-transformer"
        elif method == "lsa":
            vectorizer = TfidfVectorizer(
                stop_words="english", ngram_range=(1, 2),
                max_features=12000, sublinear_tf=True, dtype=np.float32,
            )
            try:
                lexical = vectorizer.fit_transform(texts)
            except ValueError as exc:
                if "empty vocabulary" not in str(exc):
                    raise
                return np.eye(len(texts), dtype=np.float32), "empty-vocabulary"
            similarity = cosine_similarity(lexical)
            actual = "tfidf-cosine"
            dimensions = min(64, len(texts) // 2, lexical.shape[1] - 1)
            if len(texts) >= 8 and dimensions >= 2:
                latent = TruncatedSVD(
                    n_components=dimensions, random_state=42
                ).fit_transform(lexical)
                similarity = 0.65 * similarity + 0.35 * cosine_similarity(latent)
                actual = "tfidf-lsa-hybrid"
        else:
            raise ValueError("Unknown similarity method")
    # Numerical roundoff must not yield negative distances in clustering.
    similarity = np.clip((similarity + similarity.T) / 2, -1, 1)
    np.fill_diagonal(similarity, 1.0)
    return similarity, actual
