# rouge-flint

Google's [rouge-score](https://pypi.org/project/rouge-score/) with its LCS and n-gram loops compiled to
native code by Flint. Scores are identical to rouge-score's: the same values, compared with `==`, and
the same types.

```python
import rouge_flint
rouge_flint.patch()     # every rouge_score RougeScorer from here on, including Hugging Face evaluate's

# or use the scorer directly, with rouge-score's constructor and methods
scorer = rouge_flint.RougeScorer(["rouge1", "rouge2", "rougeL", "rougeLsum"], use_stemmer=True)
scorer.score(target, prediction)
```

A custom tokenizer whose tokens are not all `str` is scored by rouge-score's own code, and bytes
input is tokenized by rouge-score's own tokenizer. Custom tokenizers with non-ASCII tokens keep
working, through the kernels' plain-Python form.

## Speed

Apple M-series, real test sets, one fresh scorer over the whole set as an evaluation script runs it,
every score checked `==` (value and type) against rouge-score's (`make bench-rouge`):

| | CNN/DailyMail test, 11,490 pairs (66 words) | | | arXiv test, 2,000 pairs (193 words) | | |
|---|---:|---:|---:|---:|---:|---:|
| | rouge-score | rouge-flint | | rouge-score | rouge-flint | |
| rouge1/2/L/Lsum (HF `evaluate` default) | 7.06s | 0.491s | **14x** | 6.72s | 0.275s | **24x** |
| rouge1/2/L/Lsum, `use_stemmer=True` | 14.23s | 0.890s | **16x** | 10.21s | 0.463s | **22x** |
| rougeL | 3.02s | 0.239s | **13x** | 3.01s | 0.119s | **25x** |
| rougeLsum, `use_stemmer=True` | 7.19s | 0.760s | 9x | 5.14s | 0.393s | **13x** |
| rouge1/2 | 0.97s | 0.250s | 4x | 0.42s | 0.094s | 4x |

References are the CNN/DailyMail highlights and the arXiv abstracts; predictions are the lead-3
baseline and the article's leading sentences up to 200 words. The longer the summaries, the more the
LCS tables dominate and the bigger the win. rouge1/2 alone is mostly tokenizing, which stays in Python.

Where the time goes, CNN/DailyMail with `use_stemmer=True`: the faster tokenizer alone (one regex,
remembered Porter stems) takes rouge-score from 14.23s to 7.08s; the native kernels take it the rest
of the way, to 0.89s. Without the stemmer the tokenizer alone gives 7.06s to 6.33s.

## How

`kernels.py` is plain Python marked `@flintlang.jit`. Tokens are numbered (equal strings, equal ids)
and each kernel follows rouge-score step for step: `_create_ngrams` and `_score_ngrams` as n-gram
counts, `_lcs_table` for rougeL, and `_summary_level_lcs` for rougeLsum, including the full LCS table
per sentence pair and `_backtrack_norec`'s tie-breaking, so the same union LCS is read out. Kernels
return integer counts; the divisions into precision, recall and F-measure stay in Python, written
as rouge-score writes them and using its own `scoring.fmeasure`, so the floats are the same floats.

With rouge-score's default tokenizer the tokens of a text are the tokens of its lines one after
another, so when rougeLsum is asked for each line is tokenized once and every score comes from one
native call.

## Tests

`make test-rouge` compares every score with rouge-score's, with `==` on values and types: every rouge
type alone and together, with and without the stemmer and `split_summaries`, on empty and
punctuation-only texts, non-ASCII text, long texts, random token soup with many tied LCS paths,
`score_multi`, invalid rouge types (same errors), custom tokenizers, bytes, and `patch()`/`unpatch()`.

`make test-rouge-upstream` runs rouge-score's own test files (`rouge_scorer_test`, `scoring_test`,
`tokenize_test`, `tokenizers_test`, `io_test`: 45 tests, including the comparisons with ROUGE-1.5.5)
with `rouge_flint.patch()` applied; their testdata, which rouge-score's wheel leaves out, is vendored
from google-research (Apache-2.0) in `tests/upstream/testdata.tar.gz`.
