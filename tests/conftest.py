"""Isolate every test run from the developer's data, model keys and network."""
import atexit
import os
import shutil
import tempfile

# These must be set before any project module reads its configuration.
if "NOVEL_DATA_DIR" not in os.environ:
    os.environ["NOVEL_DATA_DIR"] = _directory = tempfile.mkdtemp(prefix="novel-tests-")
    atexit.register(shutil.rmtree, _directory, ignore_errors=True)
os.environ.setdefault("NOVEL_LLM_MODE", "demo")
os.environ.setdefault("NOVEL_EMBEDDING", "hashing")
