"""rouge-flint returns exactly what rouge-score returns (==, and the same types), and runs natively."""
import random

import pytest
from nltk.stem import porter
from rouge_score import rouge_scorer, tokenize as rs_tokenize, tokenizers

import flintlang
import rouge_flint

WORDS = ("the a of to and in is was for on that with as by at he it from his said has have be are "
         "running runs ran runner quickly quick connection connected connecting generously "
         "2024 3 100 covid-19 u.s. it's").split()


def text(rnd, n_words, lines=1, vocab=WORDS):
    out = []
    for _ in range(lines):
        out.append(" ".join(rnd.choice(vocab) for _ in range(n_words)).capitalize() + rnd.choice([".", "!", "?", ""]))
    return "\n".join(out)


rnd = random.Random(7)
TEXTS = [
    "", " ", "\n", "\n\n\n", "/", "!!! ???", "a", "A", "the", "the the the", "1 2 3", "x\ny", "x\n\ny\n",
    "The quick brown fox jumps over the lazy dog.",
    "The quick brown dog jumps on the log.",
    "First sentence.\nSecond Sentence.", "Second sentence.\nFirst Sentence.",
    "Café naïve résumé – “quoted” ‘text’ … £10 €5",          # non-ASCII inside and between words
    "日本語のテキスト 中文 한국어", "emoji 🎉 party 🚀 launch",
    "ΣΊΣΥΦΟΣ ΟΔΟΣ σοφός", "İstanbul KELVIN Kelvin ﬁne ß straße", # lower() turns some into ASCII
    "tabs\tand\r\nwindows\r\nline\rendings\x0bvt\x0cff",
    "don't won't it's U.S.A. e-mail co-op 3.14 1,000,000",
    "connection connections connected connecting connective",  # one Porter stem
    text(rnd, 400, 1), text(rnd, 30, 12), text(rnd, 900, 3), text(rnd, 5, 40),
    text(rnd, 60, 4, ["a", "b", "c"]), text(rnd, 120, 5, ["a", "b"]),  # ties everywhere in the LCS tables
]
PAIRS = [(TEXTS[i], TEXTS[j]) for i in range(len(TEXTS)) for j in range(len(TEXTS)) if (i * 7 + j) % 5 == 0]
PAIRS += [(t, t) for t in TEXTS]

TYPE_SETS = [
    ["rouge1", "rouge2", "rougeL", "rougeLsum"],
    ["rouge1"], ["rouge2"], ["rougeL"], ["rougeLsum"],
    ["rougeLsum", "rouge3", "rougeL"],
    ["rouge%d" % n for n in range(1, 10)],
    ["rougeL", "rougeL", "rouge1"],
]


def exact(result):
    """A score dict with every value tagged by its type, so 0 and 0.0 differ."""
    return [(k, [(type(x), x) for x in v]) for k, v in result.items()]


def outcome(fn):
    try:
        return exact(fn())
    except Exception as e:  # noqa: BLE001 - the same error is the same outcome
        return (type(e), str(e))


@pytest.mark.parametrize("types", TYPE_SETS, ids=["-".join(t) for t in TYPE_SETS])
@pytest.mark.parametrize("stem", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_score_matches(types, stem, split):
    ref = rouge_scorer.RougeScorer(types, use_stemmer=stem, split_summaries=split)
    got = rouge_flint.RougeScorer(types, use_stemmer=stem, split_summaries=split)
    for target, prediction in PAIRS:
        assert outcome(lambda: got.score(target, prediction)) == outcome(lambda: ref.score(target, prediction)), \
            (target[:60], prediction[:60])


def test_random_token_soup():
    # Small vocabularies make many equal LCS paths, so backtracking must break ties as rouge-score does.
    r = random.Random(11)
    types = ["rouge1", "rouge2", "rouge4", "rougeL", "rougeLsum"]
    ref = rouge_scorer.RougeScorer(types)
    got = rouge_flint.RougeScorer(types)
    for _ in range(400):
        vocab = ["w%d" % i for i in range(r.randint(1, 6))]
        a = text(r, r.randint(0, 25), r.randint(1, 5), vocab)
        b = text(r, r.randint(0, 25), r.randint(1, 5), vocab)
        assert exact(got.score(a, b)) == exact(ref.score(a, b)), (a, b)


def test_score_multi():
    types = ["rouge1", "rouge2", "rougeL", "rougeLsum"]
    ref = rouge_scorer.RougeScorer(types, use_stemmer=True)
    got = rouge_flint.RougeScorer(types, use_stemmer=True)
    for i in range(0, len(TEXTS) - 3, 3):
        targets, prediction = TEXTS[i:i + 3], TEXTS[i + 3]
        assert exact(got.score_multi(targets, prediction)) == exact(ref.score_multi(targets, prediction))


@pytest.mark.parametrize("rouge_type", ["rougen", "rouge0", "rouge10", "Rouge1", "rougel", "", "rouge1\n"])
def test_rouge_type_errors(rouge_type):
    for types in ([rouge_type], ["rouge1", rouge_type, "rougeL"], ["rougeLsum", rouge_type]):
        ref = rouge_scorer.RougeScorer(types)
        got = rouge_flint.RougeScorer(types)
        assert outcome(lambda: got.score("testing one two", "testing")) == \
            outcome(lambda: ref.score("testing one two", "testing"))


class CharTokenizer(tokenizers.Tokenizer):
    """Every non-space character is a token: non-ASCII tokens, which stay in CPython."""

    def tokenize(self, text):
        return [c for c in text if not c.isspace()]


class IntTokenizer(tokenizers.Tokenizer):
    """Tokens that are not strs: rouge-score itself scores them."""

    def tokenize(self, text):
        return [len(w) for w in text.split()]


class StrSubclassTokenizer(tokenizers.Tokenizer):
    def tokenize(self, text):
        return [w for w in text.lower().split()]


@pytest.mark.parametrize("tokenizer", [CharTokenizer(), IntTokenizer(), StrSubclassTokenizer(),
                                       tokenizers.DefaultTokenizer(use_stemmer=True)])
def test_custom_tokenizers(tokenizer):
    types = ["rouge1", "rouge2", "rougeL", "rougeLsum"]
    ref = rouge_scorer.RougeScorer(types, tokenizer=tokenizer)
    got = rouge_flint.RougeScorer(types, tokenizer=tokenizer)
    for target, prediction in PAIRS[:80]:
        assert exact(got.score(target, prediction)) == exact(ref.score(target, prediction))


def test_bytes_input():
    types = ["rouge1", "rougeL", "rougeLsum"]
    ref = rouge_scorer.RougeScorer(types)
    got = rouge_flint.RougeScorer(types)
    for a, b in [(b"the cat sat\non the mat", b"the cat\nsat"), (b"", b"x"), ("caf\xe9".encode(), b"cafe")]:
        assert outcome(lambda: got.score(a, b)) == outcome(lambda: ref.score(a, b))


@pytest.mark.parametrize("stem", [False, True])
def test_tokenize_matches(stem):
    stemmer = porter.PorterStemmer() if stem else None
    for t in TEXTS + [w for t in TEXTS for w in t.split()]:
        assert rouge_flint.tokenize(t, stemmer) == rs_tokenize.tokenize(t, stemmer)
        assert rouge_flint.tokenize(t, stemmer) == rs_tokenize.tokenize(t, stemmer)  # remembered stems


def test_patch_and_unpatch():
    types = ["rouge1", "rouge2", "rougeL", "rougeLsum"]
    expected = [exact(rouge_scorer.RougeScorer(types, use_stemmer=True).score(a, b)) for a, b in PAIRS]
    rouge_flint.patch()
    try:
        assert rouge_scorer.RougeScorer.score is rouge_flint.score
        assert [exact(rouge_scorer.RougeScorer(types, use_stemmer=True).score(a, b)) for a, b in PAIRS] == expected
    finally:
        rouge_flint.unpatch()
    assert rouge_scorer.RougeScorer.score is not rouge_flint.score
    assert rs_tokenize.tokenize is not rouge_flint.tokenize


def test_kernels_run_natively():
    s = rouge_flint.RougeScorer(["rouge1", "rouge2", "rougeL", "rougeLsum"])
    s.score("the cat sat\non the mat", "the cat\nsat on a mat")
    rouge_flint.RougeScorer(["rougeLsum"], split_summaries=True).score("the cat. it sat.", "a cat sat.")
    rouge_flint.RougeScorer(["rouge1", "rougeL"]).score("the cat", "a cat")
    report = {name: how for (mod, name, sig), how in flintlang.jit_report().items() if mod == "rouge_flint.kernels"}
    for name in ("all_counts", "token_counts", "summary_lcs_hits"):
        assert report.get(name, "").startswith("native"), (name, report)  # custom tokenizers above fall back
