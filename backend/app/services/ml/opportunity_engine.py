"""Read-only, bounded discovery of recurring problem statements.

Ranking describes evidence within the scanned corpus, NOT market size, revenue,
competitive scarcity, independent customers, or probability of startup success.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from math import log1p
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import numpy as np
from sklearn.cluster import AgglomerativeClustering

from .embeddings import similarity_matrix

MAX_RECORDS = 1000
MAX_TEXT = 2000
DEFAULT_THRESHOLD = 0.36
MAX_EVIDENCE = 10
# Transparent English-language candidate gate, not a learned pain classifier.
# There are no fixed topic labels; the clusterer learns groups from the corpus.
PROBLEM_PATTERN = re.compile(
    r"\b(?:need(?:ed|s)?|wish|struggl\w*|pain point|frustrat\w*|"
    r"unable|cannot|can['’]t|couldn['’]t|missing|lack(?:s|ing)?|"
    r"doesn['’]t|don['’]t have|not working|fails?|failed|failure|"
    r"too (?:expensive|slow|hard|difficult|complex)|"
    r"takes? (?:too long|hours|days)|time[- ]consuming|"
    r"manual(?:ly)?|workaround|looking for|alternative to|"
    r"anyone know|how (?:can|do|to|should)|problem(?:s)? with)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Signal:
    record_id: int
    title: str
    text: str
    url: str
    source_name: str | None = None
    source_type: str | None = None
    published_at: datetime | None = None
    collected_at: datetime | None = None


def _clean(text: str) -> str:
    return " ".join(text.split())


def _normalized(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _canonical_url(url: str) -> tuple[str, str]:
    """Remove common tracking parameters; host diversity is only a proxy."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower().removeprefix("www.")
        if parts.scheme.lower() not in {"http", "https"} or not host:
            return "", ""
        filtered = [
            (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
        ]
        canonical = urlunsplit((
            parts.scheme.lower(), parts.netloc.lower().removeprefix("www."),
            parts.path.rstrip("/") or "/", urlencode(sorted(filtered)), parts.fragment,
        ))
        return canonical, host
    except ValueError:
        return "", ""


def _problem_text(signal: Signal) -> str:
    title = _clean(signal.title or "")[:512]
    body = (signal.text or "")[:2 * MAX_TEXT]
    # Use only the title + relevant sentence snippets to reduce topic drift.
    pieces = [title] if title else []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        sentence = _clean(sentence)
        if PROBLEM_PATTERN.search(sentence) and sentence not in pieces and _normalized(sentence) != _normalized(title):
            pieces.append(sentence)
    combined = ". ".join(pieces)[:MAX_TEXT]
    if len(_normalized(combined).split()) < 3 or not PROBLEM_PATTERN.search(combined):
        return ""
    return combined


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = _normalized(text).split()
    return set(zip(words, words[1:], words[2:]))


def _deduplicate(candidates: list[tuple[Signal, str]]) -> tuple[list[tuple[Signal, str]], int]:
    kept = []
    texts: set[str] = set()
    urls: set[str] = set()
    ids: set[int] = set()
    shingle_sets: list[set[tuple[str, ...]]] = []
    for signal, problem in candidates:
        key = _normalized(problem)
        url, _ = _canonical_url(signal.url)
        shingles = _shingles(problem)
        if signal.record_id in ids or key in texts or (url and url in urls):
            continue
        # Near-identical reposts should not boost support across different URLs.
        near_duplicate = False
        if len(shingles) >= 5:
            for previous in shingle_sets:
                if len(previous) < 5:
                    continue
                if min(len(previous), len(shingles)) < 0.85 * max(len(previous), len(shingles)):
                    continue
                if len(previous & shingles) / len(previous | shingles) >= 0.85:
                    near_duplicate = True
                    break
        if near_duplicate:
            continue
        kept.append((signal, problem))
        ids.add(signal.record_id)
        texts.add(key)
        if url:
            urls.add(url)
        shingle_sets.append(shingles)
    return kept, len(candidates) - len(kept)


def _iso(timestamp: datetime | None) -> str | None:
    return timestamp.isoformat() if timestamp else None


def _evidence(signal: Signal, problem: str, similarity: float) -> dict:
    return {
        "record_id": signal.record_id,
        "title": signal.title,
        "problem_excerpt": problem[:500],
        "url": signal.url,
        "source_name": signal.source_name,
        "source_type": signal.source_type,
        "source_host": _canonical_url(signal.url)[1] or None,
        "published_at": _iso(signal.published_at),
        "collected_at": _iso(signal.collected_at),
        "similarity_to_representative": round(float(similarity), 4),
    }


def discover_opportunities(
    signals: list[Signal],
    *,
    method: str = "lsa",
    similarity_threshold: float = DEFAULT_THRESHOLD,
    min_cluster_size: int = 2,
    top_k: int = 20,
) -> dict:
    """Find and rank problem clusters deterministically; never write to storage."""
    if len(signals) > MAX_RECORDS:
        raise ValueError(f"At most {MAX_RECORDS} records per scan")
    if method not in {"lsa", "sentence-transformer"}:
        raise ValueError("Unknown similarity method")
    if not 0.05 <= similarity_threshold <= 0.99:
        raise ValueError("similarity_threshold must be between 0.05 and 0.99")
    if not 2 <= min_cluster_size <= MAX_RECORDS or not 1 <= top_k <= 100:
        raise ValueError("Invalid cluster size or result limit")

    # Stable ordering makes deduplication, clustering and IDs reproducible.
    ordered = sorted(signals, key=lambda signal: signal.record_id)
    candidates = [(signal, _problem_text(signal)) for signal in ordered]
    candidates = [(signal, problem) for signal, problem in candidates if problem]
    unique, duplicates = _deduplicate(candidates)
    result = {
        "requested_backend": method,
        "embedding_backend": "not-run",
        "records_scanned": len(signals),
        "candidate_count": len(candidates),
        "duplicate_count": duplicates,
        "unique_candidate_count": len(unique),
        "unclustered_count": len(unique),
        "cluster_count": 0,
        "similarity_threshold": similarity_threshold,
        "opportunities": [],
        "limitations": [
            "English heuristic candidate gate; not a trained problem classifier.",
            "Evidence scores are heuristic corpus-support indicators, not market demand or success probabilities.",
            "Different hosts do not establish independent customers or independent sources.",
            "No competitor or willingness-to-pay validation is performed.",
        ],
    }
    if len(unique) < min_cluster_size:
        return result

    similarities, actual = similarity_matrix([text for _, text in unique], method)
    result["embedding_backend"] = actual
    distances = np.clip(1 - similarities, 0, 2)
    np.fill_diagonal(distances, 0)
    labels = AgglomerativeClustering(
        n_clusters=None, distance_threshold=1 - similarity_threshold,
        linkage="complete", metric="precomputed", compute_full_tree=True,
    ).fit_predict(distances)

    opportunities = []
    clustered_count = 0
    for label in sorted(set(labels)):
        indices = np.flatnonzero(labels == label)
        if len(indices) < min_cluster_size:
            continue
        clustered_count += len(indices)
        members = [unique[i][0] for i in indices]
        block = similarities[np.ix_(indices, indices)]
        representative = int(indices[np.argmax(block.mean(axis=1))])
        pair_scores = block[np.triu_indices(len(indices), k=1)]
        coherence = max(0.0, float(pair_scores.mean()))
        hosts = sorted({_canonical_url(signal.url)[1] for signal in members} - {""})
        # Log saturation keeps a single noisy topic from dominating the ranking.
        components = {
            "support": min(1.0, log1p(len(members)) / log1p(20)),
            "host_diversity": min(1.0, len(hosts) / 5),
            "coherence": coherence,
        }
        score = 100 * (
            0.45 * components["support"]
            + 0.30 * components["host_diversity"]
            + 0.25 * components["coherence"]
        )
        member_ids = sorted(signal.record_id for signal in members)
        # Membership-based ID identifies this snapshot, not a persistent topic.
        cluster_id = sha256(",".join(map(str, member_ids)).encode()).hexdigest()[:16]
        ranked = sorted(indices, key=lambda i: (-float(similarities[representative, i]), unique[i][0].record_id))
        leader, leader_text = unique[representative]
        opportunities.append({
            "cluster_id": cluster_id,
            "title": (leader.title or leader_text)[:160],
            "representative_record_id": leader.record_id,
            "status": "unvalidated_hypothesis",
            "evidence_score": round(score, 2),
            "score_components": {k: round(v, 4) for k, v in components.items()},
            "support_count": len(members),
            "source_host_count": len(hosts),
            "source_hosts": hosts,
            "evidence_record_ids": member_ids,
            "evidence": [
                _evidence(*unique[i], similarities[representative, i])
                for i in ranked[:MAX_EVIDENCE]
            ],
            "suggested_next_step": "Review source excerpts, check existing solutions, and interview target customers.",
        })
    opportunities.sort(key=lambda item: (-item["evidence_score"], item["cluster_id"]))
    result["unclustered_count"] = len(unique) - clustered_count
    result["cluster_count"] = len(opportunities)
    result["opportunities"] = opportunities[:top_k]
    return result
