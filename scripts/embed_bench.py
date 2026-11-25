"""Benchmark multilingual-e5-small via fastembed/ONNX on the Pi. No external APIs."""
import json, os, time, math, re

def rss_mb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    return None

def cpu_ticks():
    with open("/proc/self/stat") as f:
        parts = f.read().split()
    return int(parts[13]) + int(parts[14])

DOCS = [
    ("pl", "HYDRA działa na Raspberry Pi 5 i używa wyłącznie darmowych modeli."),
    ("pl", "Postanowiliśmy użyć PostgreSQL zamiast SQLite, bo potrzebujemy współbieżności."),
    ("pl", "Interfejs ma być monochromatyczny, bez neonów i bez fioletu."),
    ("pl", "Termin oddania MVP to koniec grudnia; blokadą jest brak konta n8n."),
    ("en", "The project uses Groq and Gemini free tiers with a strict zero-cost policy."),
    ("en", "We rejected a cyberpunk visual style because it felt generic."),
    ("en", "Embeddings must run locally on the Pi, never through an external API."),
]

QUERIES = [
    ("pl", "Jaka baza danych została wybrana i dlaczego?", [1]),
    ("pl", "Kiedy ma być gotowe MVP i co blokuje prace?", [3]),
    ("pl", "Jaki styl wizualny odrzucono?", [2, 5]),
    ("en", "Which providers supply the free inference?", [4]),
    ("pl", "Czy embeddingi mogą iść do chmury?", [6]),
    ("en", "What deadline and blockers exist?", [3]),
]

def cos(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0

def main():
    t0 = time.time()
    from fastembed import TextEmbedding
    model = TextEmbedding(model_name=os.environ.get("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"))
    first = next(iter(model.embed(["rozgrzewka"])))
    load_s = round(time.time() - t0, 2)

    docs_text = [d for _, d in DOCS]
    t1 = time.time()
    doc_vecs = list(model.embed(docs_text))
    doc_ms = round((time.time() - t1) * 1000 / len(docs_text), 1)

    q_text = [q for _, q, _ in QUERIES]
    t2 = time.time()
    q_vecs = list(model.embed(q_text))
    q_ms = round((time.time() - t2) * 1000 / len(q_text), 1)

    hits = {1: 0, 3: 0, 5: 0}
    details = []
    for (lang, q, expected), qv in zip(QUERIES, q_vecs):
        ranked = sorted(range(len(doc_vecs)), key=lambda i: cos(qv, doc_vecs[i]), reverse=True)
        top1 = ranked[:1]; top3 = ranked[:3]
        ok1 = any(i in expected for i in top1); ok3 = any(i in expected for i in top3)
        hits[1] += ok1; hits[3] += ok3
        details.append({"lang": lang, "query": q, "expected": expected, "top3": ranked[:3],
                        "hit@1": ok1, "hit@3": ok3})

    # FTS-only baseline for comparison (same fixtures, simple overlap of stems)
    def toks(s): return set(re.findall(r"\w{4,}", s.lower()))
    fts_hits = 0
    for (lang, q, expected), _ in zip(QUERIES, q_vecs):
        scores = [(len(toks(q) & toks(d)), i) for i, d in enumerate(docs_text)]
        best = max(scores)[1]
        fts_hits += best in expected

    n = len(QUERIES)
    print(json.dumps({
        "model": os.environ.get("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "dims": len(first),
        "load_seconds": load_s,
        "embed_ms_per_doc": doc_ms,
        "embed_ms_per_query": q_ms,
        "rss_mb_after_load": rss_mb(),
        "cpu_ticks_used": cpu_ticks(),
        "hit_at_1": f"{hits[1]}/{n}",
        "hit_at_3": f"{hits[3]}/{n}",
        "fts_overlap_baseline_hit_at_1": f"{fts_hits}/{n}",
        "details": details,
    }, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
