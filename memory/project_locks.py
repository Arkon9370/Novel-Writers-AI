"""Cross-process project and manuscript mutation locks on the shared data volume."""
from contextlib import contextmanager
import fcntl
import hashlib

from graph.checkpoints import checkpoint_path


@contextmanager
def mutation_lock(identifier: str):
    folder = checkpoint_path().parent / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(identifier.encode()).hexdigest()
    with (folder / name).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield
