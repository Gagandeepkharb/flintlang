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
