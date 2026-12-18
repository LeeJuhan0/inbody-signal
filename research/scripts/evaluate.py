"""기사 5청크 가중 유사도 평가. 실행: python3 research/scripts/evaluate.py [tfidf | amazon.titan-embed-text-v2:0 | sentence-transformers 모델명]
기사 = 청크 5칸(사업비 문장, 예산단계 문장, 수요 문장, 시기 문장, 2문장 요약).
sim(A,B) = Σ_i w_i · max_j cos(a_i, b_j)   (i,j ∈ 5칸 → 최대 25번 내적)
A에 없는 칸은 0점(가중치 재분배 안 함), B에 없는 칸은 max 후보에서 빠짐.
ponytail: 53건이라 전수 비교. 수천 건이 되면 벡터 DB의 ANN 검색으로 교체.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research" / "data"
import json, math, random, sqlite3, sys
from collections import Counter, defaultdict

SLOTS = ["budget_amount", "budget_stage", "need", "timeline", "summary", "topic"]
W_UNIFORM = [0.2] * 5 + [0]            # 주제 칸 없이(기존 5칸)
W_TOPIC = [1 / 6] * 6                  # 주제 칸 포함 6칸 균등
W_BUDGET = [0.25, 0.25, 0.15, 0.15, 0.20, 0]   # 사업비·예산단계를 조금 더
LABELS = ["양성", "음성", "무관"]
K = 3


def load():
    con = sqlite3.connect(":memory:")
    con.executescript(open(DATA / "schema.sql", encoding="utf-8").read())
    label = dict(con.execute("select id, label from signal_eval"))
    chunks = {i: [None] * len(SLOTS) for i in label}
    for i, slot, text in con.execute("select signal_eval_id, slot, text from signal_chunk"):
        chunks[i][SLOTS.index(slot)] = text
    missing = sorted(set(label) - {i for i, c in chunks.items() if c[4]})
    assert not missing, f"요약 없는 기사 id: {missing}"
    return label, chunks


def embed_tfidf(texts):
    """글자 2~3그램 TF-IDF. 의미가 아니라 표현 겹침만 잰다(모델 없을 때의 기준선)."""
    grams = [Counter(t[i:i + n] for n in (2, 3) for i in range(len(t) - n + 1)) for t in texts]
    df = Counter(g for c in grams for g in c)
    out = []
    for c in grams:
        v = {g: tf * math.log(len(texts) / df[g] + 1) for g, tf in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        out.append({g: x / norm for g, x in v.items()})
    return out


def embed_model(texts, name):
    from sentence_transformers import SentenceTransformer
    prefix = "passage: " if "e5" in name else ""   # e5 계열은 접두어 필요, 서비스에서도 동일하게
    vecs = SentenceTransformer(name).encode([prefix + t for t in texts], normalize_embeddings=True)
    return [v.tolist() for v in vecs]


def embed_bedrock(texts, name, profile="inbody-signal", region="ap-northeast-2"):
    """Bedrock Titan 임베딩(AWS CLI 호출, boto3 불필요). 결과는 파일에 캐시해 재호출을 피한다.
    ponytail: 건당 CLI 프로세스 1개. 수천 건이 되면 boto3 + 배치로 교체."""
    import os, subprocess, tempfile, time
    path = DATA / f"embeddings_{name.replace(':', '_')}.json"
    cache = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}

    def one(t):
        with tempfile.NamedTemporaryFile(suffix=".json") as f:
            for wait in (5, 15, 30, 60, 60, None):     # 스로틀링 대비 재시도
                r = subprocess.run(["aws", "bedrock-runtime", "invoke-model", "--profile", profile, "--region", region,
                                    "--model-id", name, "--cli-binary-format", "raw-in-base64-out", "--body",
                                    json.dumps({"inputText": t, "dimensions": 1024, "normalize": True}), f.name],
                                   capture_output=True, text=True)
                if r.returncode == 0:
                    return json.load(open(f.name))["embedding"]
                if wait is None:
                    raise RuntimeError(r.stderr.strip()[-300:])
                time.sleep(wait)

    try:                                     # 순차 호출: 계정 한도가 낮아 병렬이면 스로틀링됨
        for t in sorted({t for t in texts if t not in cache}):
            cache[t] = one(t)
    finally:                                 # 중간에 실패해도 받은 만큼은 저장
        json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return [cache[t] for t in texts]


def cos(a, b):
    if isinstance(a, dict):
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(g, 0.0) for g, x in a.items())
    return sum(x * y for x, y in zip(a, b))


def pair_matrix(vec, ids):
    """M[a][b][i] = max_j cos(a_i, b_j). 가중치와 무관하므로 한 번만 계산."""
    M = defaultdict(dict)
    for a in ids:
        for b in ids:
            if a != b:
                M[a][b] = [max((cos(x, y) for y in vec[b] if y is not None), default=0.0) if x is not None else 0.0
                           for x in vec[a]]
    return M


def split(label, seed):
    rng = random.Random(seed); train, test = [], []
    for lab in LABELS:
        ids = sorted(i for i, l in label.items() if l == lab); rng.shuffle(ids)
        n = round(len(ids) * 0.3)
        test += ids[:n]; train += ids[n:]
    return train, test


def score(q, t, M, w):
    return sum(wi * s for wi, s in zip(w, M[q][t]))


def fit_tau(train, M, w, label):
    """무관 규칙의 기준치: 학습 기사끼리만 보고 정한다(평가 기사는 안 봄).
    각 학습 기사의 '자기 제외 최고 유사도'가 tau 미만이면 무관이라 할 때 가장 잘 맞는 tau."""
    best = {q: max(score(q, t, M, w) for t in train if t != q) for q in train}
    cands = sorted(set(best.values()))
    cands = [0.0] + [(x + y) / 2 for x, y in zip(cands, cands[1:])]
    return max(cands, key=lambda tau: sum((best[q] < tau) == (label[q] == "무관") for q in train))


def predict(q, train, M, w, label, tau=0.0):
    top = sorted(train, key=lambda t: -score(q, t, M, w))[:K]
    if score(q, top[0], M, w) < tau:          # 무관 규칙: 가장 비슷한 사례조차 기준치 미만
        return "무관", top
    vote = Counter()
    for t in top:
        if label[t] != "무관" or tau == 0.0:   # 규칙을 쓰면 무관은 규칙이 맡고, 투표는 양성/음성만
            vote[label[t]] += score(q, t, M, w)
    return (vote.most_common(1)[0][0] if vote else "무관"), top


def run(label, M, w, seed, rule=False):
    train, test = split(label, seed)
    tau = fit_tau(train, M, w, label) if rule else 0.0
    pred = {q: predict(q, train, M, w, label, tau) for q in test}
    conf = Counter((label[q], p) for q, (p, _) in pred.items())
    tp = conf["양성", "양성"]
    return {
        "acc": sum(conf[l, l] for l in LABELS) / len(test),
        "prec": tp / max(1, sum(conf[l, "양성"] for l in LABELS)),
        "rec": tp / max(1, sum(conf["양성", l] for l in LABELS)),
        "irr": conf["무관", "무관"] / max(1, sum(conf["무관", l] for l in LABELS)),
        "top1": sum(label[t[0]] == label[q] for q, (_, t) in pred.items()) / len(test),
        "conf": conf, "pred": pred, "n": (len(train), len(test)), "tau": tau,
    }


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "tfidf"
    label, chunks = load()
    ids = sorted(label)
    flat = [(i, k, t) for i in ids for k, t in enumerate(chunks[i]) if t]
    texts = [t for *_, t in flat]
    vs = (embed_tfidf(texts) if name == "tfidf" else
          embed_bedrock(texts, name) if name.startswith(("amazon.", "cohere.")) else embed_model(texts, name))
    vec = {i: [None] * len(SLOTS) for i in ids}
    for (i, k, _), v in zip(flat, vs):
        vec[i][k] = v
    assert abs(sum(W_BUDGET) - 1) < 1e-9 and abs(cos(vs[0], vs[0]) - 1) < 1e-6
    M6 = pair_matrix(vec, ids)
    M5 = pair_matrix({i: v[:5] + [None] for i, v in vec.items()}, ids)   # 주제 칸을 뺀 기존 비교

    print(f"모델: {name} / 기사 {len(ids)}건, 청크 {len(flat)}개")
    print("칸별 채움:", {s: sum(1 for i in ids if chunks[i][k]) for k, s in enumerate(SLOTS)})
    for wname, w, M in [("균등 1/5", W_UNIFORM, M5), ("예산 가중", W_BUDGET, M5), ("주제 포함 1/6", W_TOPIC, M6)]:
        for rule in (False, True):
            r = run(label, M, w, seed=0, rule=rule)
            print(f"\n== {wname} {w} / 무관 규칙 {'켬 (tau=%.3f)' % r['tau'] if rule else '끔'} ==")
            print(f"고정 분할(seed 0) 학습 {r['n'][0]} / 평가 {r['n'][1]}: 정확도 {r['acc']:.2f}, 양성 정밀도 {r['prec']:.2f}, "
                  f"양성 재현율 {r['rec']:.2f}, 무관 재현율 {r['irr']:.2f}")
            print("혼동행렬(정답→예측):", {f"{a}→{b}": n for (a, b), n in sorted(r["conf"].items())})
            for q, (p, top) in sorted(r["pred"].items()):
                if p != label[q]:
                    print(f"  오답 id {q}: 정답 {label[q]}, 예측 {p}, 이웃 {[(t, label[t]) for t in top]}")
            rs = [run(label, M, w, s, rule) for s in range(200)]
            print("200회 분할 평균: " + ", ".join(f"{k} {sum(x[k] for x in rs) / 200:.3f}" for k in ("acc", "prec", "rec", "irr", "tau")))
