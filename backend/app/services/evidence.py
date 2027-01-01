"""Small deterministic checks, independent of inference providers."""
import re


def terms(question):
    ignored = set("is to of in on do it as an or at by be what when where which who how why does with the for and are can you tell about".split())
    tokens = re.sub(r"[%_]", " ", question.lower()).split()
    tokens = [t.strip("?!.,:;()[]") for t in tokens]
    return list(dict.fromkeys(t for t in tokens if len(t) >= 2 and any(c.isalnum() for c in t) and t not in ignored))[:8]


def cited_sources(answer, citations):
    """Check record IDs only. Semantic support still needs human review."""
    if not isinstance(answer, str):
        return []
    ids = {int(i) for i in re.findall(r"\[([0-9]{1,18})\]", answer)}
    available = {c["record_id"] for c in citations}
    if not ids or not ids.issubset(available):
        return []
    return [c for c in citations if c["record_id"] in ids]


def excerpts(records, citations):
    lines = [f"[{r.id}] {r.title} — {(r.description or '')[:220]}" for r in records]
    return {
        "provider": "local_engine",
        "model": "record-excerpts",
        "answer": ("Source excerpts for review:\n\n" + "\n\n".join(lines)
                   if lines else "No matching records. Try another term or add sources."),
        "citations": citations,
        "is_ai_generated": False,
    }
