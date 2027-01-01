"""CPU retrieval on recent records. No global corpus or cross-account cache."""
from functools import lru_cache
from pathlib import Path
import numpy as np
import re
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy.orm import load_only
from backend.app.models.record import CollectedRecord as Record
from backend.app.services.ml.embeddings import similarity_matrix
from backend.app.core.config import settings


@lru_cache(maxsize=1)
def _cross_encoder(path):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(str(Path(path).resolve()), device="cpu", local_files_only=True,
                        trust_remote_code=False)


def _tokens(text):
    for word in re.findall(r"\w+", text.casefold()):
        if word not in ENGLISH_STOP_WORDS and len(word) > 1:
            yield word


def rank(db, question, limit=6):
    question = question.strip()[:500]
    if not question:
        return []
    records = db.query(Record).options(load_only(
        Record.id, Record.title, Record.description, Record.original_url, Record.source_name,
        Record.source_type, Record.published_at, Record.category
    )).order_by(Record.collected_at.desc(), Record.id.desc()).limit(500).all()
    if not records:
        return []
    docs = [(r.title + " " + (r.description or ""))[:1500] for r in records]
    try:
        tf = TfidfVectorizer(stop_words="english", sublinear_tf=True, max_features=12000)
        vectors = tf.fit_transform(docs)
        lexical = (vectors @ tf.transform([question]).T).toarray().ravel()
    except ValueError:
        return []
    # Prefix evidence is a fallback for inflection differences such as track/tracking.
    roots = {w for w in _tokens(question) if len(w) >= 5}
    prefix = np.asarray([any(w.startswith(root) for w in _tokens(doc) for root in roots)
                         for doc in docs], dtype=float)
    matrix, backend = similarity_matrix([question, *docs], "lsa")
    latent = matrix[0, 1:]
    scores = .4 * lexical + .6 * latent + .09 * prefix
    candidates = [int(i) for i in np.argsort(-scores, kind="stable")[:24]
                  if (lexical[i] > 0 or prefix[i]) and scores[i] >= max(.075, scores.max() * .45)]
    if not candidates:
        return []
    # Refine the shortlist using title matches or an explicitly installed neural model.
    titles = tf.transform([records[i].title for i in candidates])
    title_scores = (titles @ tf.transform([question]).T).toarray().ravel()
    final = .75 * scores[candidates] + .25 * title_scores
    method = backend + "+title"
    if settings.RERANKER_PATH:
        model = _cross_encoder(settings.RERANKER_PATH)
        predictions = np.asarray(model.predict([[question, docs[i]] for i in candidates],
                                batch_size=8, show_progress_bar=False)).reshape(-1)
        if len(predictions) != len(candidates) or not np.isfinite(predictions).all():
            raise ValueError("Expected one finite score per pair")
        final = .8 / (1 + np.exp(-np.clip(predictions, -30, 30))) + .2 * final
        method = backend + "+cross-encoder"
    return [(records[candidates[i]], float(final[i]), method)
            for i in np.argsort(-final, kind="stable")[:max(1, min(limit, 24))]]
