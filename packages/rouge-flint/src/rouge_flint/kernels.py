"""ROUGE kernels, compiled natively by Flint on first call.

Each kernel takes the token lists rouge-score's tokenizer produced and returns the integer counts
rouge-score derives its scores from (overlapping n-grams, LCS length, summary-level hits). The
divisions that turn counts into precision, recall and F-measure stay in Python, written as
rouge-score writes them, so the floats are the same floats.

Tokens are first numbered: equal tokens get equal ids, so every `==` between two tokens that
rouge-score makes is the same `==` between their ids.
"""
from flintlang import jit


def number(tokens: list[str], vocab: dict[str, int]) -> list[int]:
    out = [0] * len(tokens)
    for i in range(len(tokens)):
        x = tokens[i]
        k = vocab.get(x, -1)
        if k < 0:
            k = len(vocab)
            vocab[x] = k
        out[i] = k
    return out


def ngram_overlap(t: list[int], p: list[int], n: int, size: int) -> int:
    # rouge_scorer._score_ngrams on _create_ngrams(t, n) and _create_ngrams(p, n): the sum over the
    # target's n-grams of min(count in target, count in prediction). Every n-gram gets a dense id,
    # a token at a time: a k-gram's id is looked up from (its (k-1)-gram prefix's id, its last
    # token), so two n-grams share an id exactly when their tokens are equal.
    lt = len(t) - n + 1
    lp = len(p) - n + 1
    if lt <= 0 or lp <= 0:
        return 0
    vocab = size
    gt = t[:]
    gp = p[:]
    for k in range(1, n):
        ids: dict[int, int] = {}
        for i in range(len(t) - k):
            key = gt[i] * vocab + t[i + k]
            g = ids.get(key, -1)
            if g < 0:
                g = len(ids)
                ids[key] = g
            gt[i] = g
        for i in range(len(p) - k):
            key = gp[i] * vocab + p[i + k]
            g = ids.get(key, -1)
            if g < 0:
                g = len(ids)
                ids[key] = g
            gp[i] = g
        size = len(ids)
    ct = [0] * size
    cp = [0] * size
    for i in range(lt):
        ct[gt[i]] += 1
    for i in range(lp):
        cp[gp[i]] += 1
    hits = 0
    for g in range(size):
        hits += min(ct[g], cp[g])
    return hits


def lcs_length(ref: list[int], can: list[int]) -> int:
    # rouge_scorer._lcs_table(ref, can)[-1][-1], keeping one row of the table at a time.
    cols = len(can)
    prev = [0] * (cols + 1)
    cur = [0] * (cols + 1)
    for i in range(1, len(ref) + 1):
        r = ref[i - 1]
        for j in range(1, cols + 1):
            if r == can[j - 1]:
                cur[j] = prev[j - 1] + 1
            else:
                cur[j] = max(prev[j], cur[j - 1])
        prev, cur = cur, prev
    return prev[cols]


@jit
def token_counts(target: list[str], prediction: list[str], ngrams: int, lcs: bool) -> list[int]:
    """[n-gram overlap for each n in 1..9 whose bit is set in ngrams, then the LCS length if lcs].

    Both token lists are non-empty."""
    vocab: dict[str, int] = {}
    t = number(target, vocab)
    p = number(prediction, vocab)
    out: list[int] = []
    for n in range(1, 10):
        if ngrams >> n & 1:
            out.append(ngram_overlap(t, p, n, len(vocab)))
    if lcs:
        out.append(lcs_length(t, p))
    return out


def summary_hits(rt: list[int], roff: list[int], ct: list[int], coff: list[int], size: int) -> int:
    # rouge_scorer._summary_level_lcs: hits, before dividing by the token counts. Sentence s of the
    # reference is rt[roff[s]:roff[s + 1]], of the candidate ct[coff[s]:coff[s + 1]].
    cnt_r = [0] * size
    cnt_c = [0] * size
    for x in rt:
        cnt_r[x] += 1
    for x in ct:
        cnt_c[x] += 1
    hits = 0
    for s in range(len(roff) - 1):
        r0 = roff[s]
        rows = roff[s + 1] - r0
        in_union = [False] * rows
        for c in range(len(coff) - 1):
            c0 = coff[c]
            cols = coff[c + 1] - c0
            # _lcs_table(ref, can), flattened: row i, column j is table[i * w + j].
            w = cols + 1
            table = [0] * ((rows + 1) * w)
            for i in range(1, rows + 1):
                x = rt[r0 + i - 1]
                for j in range(1, cols + 1):
                    if x == ct[c0 + j - 1]:
                        table[i * w + j] = table[(i - 1) * w + j - 1] + 1
                    else:
                        table[i * w + j] = max(table[(i - 1) * w + j], table[i * w + j - 1])
            # _backtrack_norec: the same path through ties, so the same LCS is read out.
            i = rows
            j = cols
            while i > 0 and j > 0:
                if rt[r0 + i - 1] == ct[c0 + j - 1]:
                    in_union[i - 1] = True
                    i -= 1
                    j -= 1
                elif table[i * w + j - 1] > table[(i - 1) * w + j]:
                    j -= 1
                else:
                    i -= 1
        # _union_lcs is the sorted union of those indexes; each token counts at most as often as
        # it occurs in both summaries.
        for i in range(rows):
            if in_union[i]:
                x = rt[r0 + i]
                if cnt_c[x] > 0 and cnt_r[x] > 0:
                    hits += 1
                    cnt_c[x] -= 1
                    cnt_r[x] -= 1
    return hits


@jit
def summary_lcs_hits(ref: list[str], roff: list[int], can: list[str], coff: list[int]) -> int:
    """_summary_level_lcs's hits for sentences flattened into ref and can (both non-empty)."""
    vocab: dict[str, int] = {}
    rt = number(ref, vocab)
    ct = number(can, vocab)
    return summary_hits(rt, roff, ct, coff, len(vocab))


@jit
def all_counts(ref: list[str], roff: list[int], can: list[str], coff: list[int], ngrams: int, lcs: bool,
               lsum: bool) -> list[int]:
    """token_counts on the whole summaries, then summary_lcs_hits if lsum, in one call.

    The whole summaries are the sentences joined (both non-empty), as rouge-score's default
    tokenizer gives the same tokens for a text as for its lines one after another."""
    vocab: dict[str, int] = {}
    t = number(ref, vocab)
    p = number(can, vocab)
    out: list[int] = []
    for n in range(1, 10):
        if ngrams >> n & 1:
            out.append(ngram_overlap(t, p, n, len(vocab)))
    if lcs:
        out.append(lcs_length(t, p))
    if lsum:
        out.append(summary_hits(t, roff, p, coff, len(vocab)))
    return out
