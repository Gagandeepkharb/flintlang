"""pytest plugin: run rouge-score's own test files with rouge_flint.patch() applied.

rouge-score's wheel ships its tests but not their testdata; testdata.tar.gz is that directory from
google-research/google-research (rouge/testdata at 0b7b841b4d58aac0854fd6daa3f80ea2724d14b3,
Apache-2.0), unpacked here and pointed to through rouge_score.test_util.
"""
import os
import shutil
import tarfile
import tempfile

import flintlang
import rouge_flint
from rouge_score import test_util

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata.tar.gz")


_tmp = []


def pytest_configure(config):
    tmp = tempfile.mkdtemp(prefix="rouge-testdata-")
    _tmp.append(tmp)
    with tarfile.open(_DATA) as tar:
        tar.extractall(tmp, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    test_util._TESTDATA_PREFIX = tmp
    test_util.TARGETS_FILE = os.path.join(tmp, "target.txt")
    test_util.PREDICTIONS_FILE = os.path.join(tmp, "prediction.txt")
    test_util.LARGE_TARGETS_FILE = os.path.join(tmp, "target_large.txt")
    test_util.LARGE_PREDICTIONS_FILE = os.path.join(tmp, "prediction_large.txt")
    test_util.DELIMITED_FILE = os.path.join(tmp, "delimited.txt")
    test_util.PYROUGE_DIR = os.path.join(tmp, "pyrouge_files")
    rouge_flint.patch()


def pytest_sessionfinish(session, exitstatus):
    for tmp in _tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    # The tests must have gone through rouge-flint's kernels, natively, or they tested nothing new.
    ran = {name: how for (mod, name, _), how in flintlang.jit_report().items() if mod == "rouge_flint.kernels"}
    if exitstatus == 0 and not all(ran.get(k, "").startswith("native") for k in ("all_counts", "token_counts")):
        session.exitstatus = 1
        print(f"\nrouge-flint kernels did not run natively: {ran}")
