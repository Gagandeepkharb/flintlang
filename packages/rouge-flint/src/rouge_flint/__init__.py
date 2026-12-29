"""rouge-flint: Google's rouge-score with its hot loops compiled to native code by Flint.

    import rouge_flint
    rouge_flint.patch()        # every rouge_score.rouge_scorer.RougeScorer, including HF evaluate's

    scorer = rouge_flint.RougeScorer(["rouge1", "rougeL"], use_stemmer=True)   # or just this one

Scores are identical to rouge-score's: the same values, compared with ==, and the same types.
"""
import re
import weakref

from nltk.stem import porter
from rouge_score import rouge_scorer, scoring, tokenizers, tokenize as _tokenize_mod

from rouge_flint import kernels

__all__ = ["RougeScorer", "patch", "unpatch", "score", "tokenize"]

_ORIGINAL_SCORE = rouge_scorer.RougeScorer.score
_ORIGINAL_TOKENIZE = _tokenize_mod.tokenize
_WORD = re.compile(r"[a-z0-9]+")
_NGRAM_TYPE = re.compile(r"rouge[0-9]$")
_stems = weakref.WeakKeyDictionary()  # stemmer -> {word: stem}
_MAX_STEMS = 1 << 20


def tokenize(text, stemmer):
    """rouge_score.tokenize.tokenize, with the same tokens.

    Lowercasing, replacing every run of characters outside [a-z0-9] with a space and splitting on
    whitespace leaves exactly the maximal [a-z0-9] runs of the lowercased text, which one findall
    finds. Porter stems are remembered per stemmer: NLTK's PorterStemmer.stem is a pure function of
    the word, so a remembered stem is the stem it would compute again.
    """
    if type(text) is not str:
        return _ORIGINAL_TOKENIZE(text, stemmer)
    tokens = _WORD.findall(text.lower())
    if stemmer:
        if type(stemmer) is porter.PorterStemmer:
            memo = _stems.get(stemmer)
            if memo is None or len(memo) > _MAX_STEMS:
                memo = _stems[stemmer] = {}
            out = []
            for x in tokens:
                if len(x) > 3:
                    s = memo.get(x)
                    if s is None:
                        s = memo[x] = stemmer.stem(x)
                    x = s
                out.append(x)
            tokens = out
        else:
            tokens = [stemmer.stem(x) if len(x) > 3 else x for x in tokens]
        tokens = [x for x in tokens if _tokenize_mod.VALID_TOKEN_RE.match(x)]
    return tokens


def _zero():
    return scoring.Score(precision=0, recall=0, fmeasure=0)


def _score(hits, n_pred, n_target):
    precision = hits / n_pred
    recall = hits / n_target
    return scoring.Score(precision=precision, recall=recall, fmeasure=scoring.fmeasure(precision, recall))


def _all_str(tokens):
    for x in tokens:
        if type(x) is not str:
            return False
    return True


def _offsets(sents):
    offs = [0]
    for s in sents:
        offs.append(offs[-1] + len(s))
    return offs


def _summary_level_lcs(ref_sent, can_sent, trusted, hits=None):
    # rouge_scorer._summary_level_lcs, with the hits counted natively (or already counted).
    if not ref_sent or not can_sent:
        return _zero()
    m = sum(map(len, ref_sent))
    n = sum(map(len, can_sent))
    if not n or not m:
        return _zero()
    if hits is None:
        ref = [x for s in ref_sent for x in s]
        can = [x for s in can_sent for x in s]
        if not trusted and not (_all_str(ref) and _all_str(can)):
            return rouge_scorer._summary_level_lcs(ref_sent, can_sent)
        hits = kernels.summary_lcs_hits(ref, _offsets(ref_sent), can, _offsets(can_sent))
    recall = hits / m
    precision = hits / n
    return scoring.Score(precision=precision, recall=recall, fmeasure=scoring.fmeasure(precision, recall))


def _ngram_mask(rouge_types):
    mask = 0
    for rouge_type in rouge_types:
        if rouge_type not in ("rougeL", "rougeLsum") and _NGRAM_TYPE.match(rouge_scorer.six.ensure_str(rouge_type)):
            n = int(rouge_type[5:])
            if n > 0:
                mask |= 1 << n
    return mask


def _unpack(got, mask, lcs, lsum):
    """kernels.token_counts / all_counts output as {n: n-gram overlap, "L": LCS, "Lsum": hits}."""
    out = {}
    k = 0
    for n in range(1, 10):
        if mask >> n & 1:
            out[n] = got[k]
            k += 1
    if lcs:
        out["L"] = got[k]
        k += 1
    if lsum:
        out["Lsum"] = got[k]
    return out


def _get_sents(self, text):
    # The get_sents of RougeScorer.score.
    if self._split_summaries:
        sents = rouge_scorer.nltk.sent_tokenize(text)
    else:
        sents = rouge_scorer.six.ensure_str(text).split("\n")
    return [x for x in sents if len(x)]


def score(self, target, prediction):
    """RougeScorer.score, step for step, with the loops over tokens running natively.

    With the default tokenizer the tokens of a text are the tokens of its lines one after another,
    so when rougeLsum is asked for each line is tokenized once, and every count comes from one
    native call."""
    rouge_types = self.rouge_types
    trusted = type(self._tokenizer) in _DEFAULT_TOKENIZERS  # its tokens are always strs
    lcs = "rougeL" in rouge_types
    sents = None
    if trusted and "rougeLsum" in rouge_types and not self._split_summaries \
            and type(target) is str and type(prediction) is str:
        tok = self._tokenizer.tokenize
        sents = ([tok(s) for s in _get_sents(self, target)], [tok(s) for s in _get_sents(self, prediction)])
        target_tokens = [x for s in sents[0] for x in s]
        prediction_tokens = [x for s in sents[1] for x in s]
    elif len(rouge_types) == 1 and rouge_types[0] == "rougeLsum":
        target_tokens = None
        prediction_tokens = None
    else:
        target_tokens = self._tokenizer.tokenize(target)
        prediction_tokens = self._tokenizer.tokenize(prediction)
        if not trusted and not (_all_str(target_tokens) and _all_str(prediction_tokens)):
            return _ORIGINAL_SCORE(self, target, prediction)
    counts = {}
    if target_tokens and prediction_tokens:
        mask = _ngram_mask(rouge_types)
        if sents is not None:
            got = kernels.all_counts(target_tokens, _offsets(sents[0]), prediction_tokens, _offsets(sents[1]),
                                     mask, lcs, True)
            counts = _unpack(got, mask, lcs, True)
        elif mask or lcs:
            counts = _unpack(kernels.token_counts(target_tokens, prediction_tokens, mask, lcs), mask, lcs, False)
    result = {}
    for rouge_type in rouge_types:
        if rouge_type == "rougeL":
            # rouge_scorer._score_lcs.
            if not target_tokens or not prediction_tokens:
                scores = _zero()
            else:
                scores = _score(counts["L"], len(prediction_tokens), len(target_tokens))
        elif rouge_type == "rougeLsum":
            if sents is not None:
                scores = _summary_level_lcs(sents[0], sents[1], trusted, counts.get("Lsum", 0))
            else:
                target_tokens_list = [self._tokenizer.tokenize(s) for s in _get_sents(self, target)]
                prediction_tokens_list = [self._tokenizer.tokenize(s) for s in _get_sents(self, prediction)]
                scores = _summary_level_lcs(target_tokens_list, prediction_tokens_list, trusted)
        elif _NGRAM_TYPE.match(rouge_scorer.six.ensure_str(rouge_type)):
            n = int(rouge_type[5:])
            if n <= 0:
                raise ValueError("rougen requires positive n: %s" % rouge_type)
            # rouge_scorer._score_ngrams: the Counter totals are max(len - n + 1, 0).
            hits = counts.get(n, 0)
            precision = hits / max(len(prediction_tokens) - n + 1, 1)
            recall = hits / max(len(target_tokens) - n + 1, 1)
            scores = scoring.Score(precision=precision, recall=recall, fmeasure=scoring.fmeasure(precision, recall))
        else:
            raise ValueError("Invalid rouge type: %s" % rouge_type)
        result[rouge_type] = scores
    return result


class DefaultTokenizer(tokenizers.DefaultTokenizer):
    """rouge_score's DefaultTokenizer, tokenizing with rouge_flint.tokenize."""

    def tokenize(self, text):
        return tokenize(text, self._stemmer)


_DEFAULT_TOKENIZERS = (tokenizers.DefaultTokenizer, DefaultTokenizer)


class RougeScorer(rouge_scorer.RougeScorer):
    """rouge_score.rouge_scorer.RougeScorer with the same constructor and results, natively."""

    score = score

    def __init__(self, rouge_types, use_stemmer=False, split_summaries=False, tokenizer=None):
        super().__init__(rouge_types, use_stemmer=use_stemmer, split_summaries=split_summaries,
                         tokenizer=tokenizer or DefaultTokenizer(use_stemmer))


def patch():
    """Make every rouge_score RougeScorer (and the default tokenizer) use rouge-flint."""
    rouge_scorer.RougeScorer.score = score
    _tokenize_mod.tokenize = tokenize


def unpatch():
    """Undo patch()."""
    rouge_scorer.RougeScorer.score = _ORIGINAL_SCORE
    _tokenize_mod.tokenize = _ORIGINAL_TOKENIZE
