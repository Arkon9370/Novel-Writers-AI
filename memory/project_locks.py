"""Cross-process project and manuscript mutation locks on the shared data volume."""
from contextlib import contextmanager
import hashlib

from graph.checkpoints import checkpoint_path
from utils.file_locks import exclusive_file_lock


@contextmanager
def mutation_lock(identifier: str):
    folder = checkpoint_path().parent / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(identifier.encode()).hexdigest()
    with exclusive_file_lock(folder / name):
        yield
