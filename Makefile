# One entry point for the whole repo. `make setup` once, then `make test`.
PY ?= .venv/bin/python
ROUGE_TESTS = $(shell $(PY) -c "import rouge_score, os; print(os.path.dirname(rouge_score.__file__))" 2>/dev/null)
NX_TESTS = $(shell $(PY) -c "import networkx, os; print(os.path.dirname(networkx.__file__))" 2>/dev/null)/algorithms

.PHONY: setup test test-flint test-nx-flint test-nx-upstream test-rouge test-rouge-upstream bench-nx bench-rouge fuzz scoreboard

setup:
	uv venv --allow-existing --python $${PYTHON_VERSION:-3.13} .venv
	uv pip install --python $(PY) -e packages/flint -e packages/nx-flint -e packages/rouge-flint pytest numpy scipy
	$(PY) -c "import nltk; nltk.download('punkt_tab', download_dir='.venv/nltk_data', quiet=True)"  # for split_summaries

test: test-flint test-nx-flint test-nx-upstream test-rouge test-rouge-upstream

test-flint:
	$(PY) -m pytest -q packages/flint/tests

test-nx-flint:
	$(PY) -m pytest -q packages/nx-flint/tests

# NetworkX's own tests for every function nx-flint implements, with graphs routed to the flint backend.
test-nx-upstream:
	cd $(NX_TESTS)/.. && $(abspath $(PY)) -m pytest -q -p no:cacheprovider -W ignore --backend flint --fallback-to-nx \
		algorithms/centrality/tests/test_betweenness_centrality.py algorithms/centrality/tests/test_closeness_centrality.py \
		algorithms/tests/test_cluster.py algorithms/tests/test_core.py algorithms/components/tests/test_connected.py \
		algorithms/shortest_paths/tests/test_unweighted.py

# rouge-flint against rouge-score itself, with == on every score.
test-rouge:
	$(PY) -m pytest -q packages/rouge-flint/tests

# rouge-score's own test files, with rouge_flint.patch() applied (and its testdata, which the wheel leaves out).
test-rouge-upstream:
	cd $(ROUGE_TESTS)/.. && PYTHONPATH=$(abspath packages/rouge-flint/tests/upstream) $(abspath $(PY)) -m pytest -q \
		-p no:cacheprovider -p rouge_flint_upstream rouge_score/rouge_scorer_test.py rouge_score/scoring_test.py \
		rouge_score/tokenize_test.py rouge_score/tokenizers_test.py rouge_score/io_test.py

# Random programs in the typed subset, run under flint run and python3; any difference is saved,
# minimized, under packages/flint/tests/fuzz/found/. FUZZ_SECONDS=3600 make fuzz for a longer run.
fuzz:
	cd packages/flint/tests/fuzz && $(abspath $(PY)) fuzz.py --seconds $${FUZZ_SECONDS:-600}

bench-nx:
	$(PY) -W ignore packages/nx-flint/bench/bench.py all

bench-rouge:
	$(PY) -W ignore packages/rouge-flint/bench/bench.py all

# Re-measure the scoreboard corpus (adoption/corpus, no model calls) with this checkout's flintlang, and
# rewrite the tables in adoption/SCOREBOARD.md. Takes about fifteen minutes; TASKS=a,b for a few.
scoreboard:
	$(PY) adoption/corpus.py measure --python $(abspath $(PY)) --write $(if $(TASKS),--tasks $(TASKS))
