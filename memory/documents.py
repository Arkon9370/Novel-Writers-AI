from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from sqlalchemy import func, select

from graph.checkpoints import checkpoint_path
from ingestion.loaders import LOADERS
from ingestion.pipeline import ingest_file
from memory.factory import get_story_bible
from memory.sql_models import ReferenceDocument
from memory.sql_store import session_scope

MAX_UPLOAD_SIZE = 10 * 1024 * 1024


def _describe(document: ReferenceDocument) -> dict:
    return {"id": document.id, "filename": document.filename, "chunks": document.chunks,
            "created_at": document.created_at}


def list_documents(novel_id: str) -> list[dict]:
    with session_scope() as session:
        return [_describe(document) for document in session.scalars(
            select(ReferenceDocument).filter_by(novel_id=novel_id).order_by(ReferenceDocument.created_at)
        )]


def document_directory(thread_id: str) -> Path:
    return checkpoint_path().parent / "references" / thread_id


@contextmanager
def _document_lock(thread_id: str):
    directory = document_directory(thread_id)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield directory


def _check_filename(filename: str) -> str:
    clean = re.sub(r"[\x00-\x1f\x7f]", "", Path(filename.replace("\\", "/")).name)
    suffix = Path(clean).suffix.lower()
    if suffix not in LOADERS:
        raise ValueError("Supported formats are TXT, Markdown, PDF, DOCX and EPUB.")
    return f"{Path(clean).stem[:220]}{suffix}"


def _lookup(novel_id: str, document_id: str) -> ReferenceDocument:
    with session_scope() as session:
        document = session.get(ReferenceDocument, (novel_id, document_id))
        if document is None:
            raise LookupError("Reference document not found.")
        return document


def store_document(novel_id: str, thread_id: str, filename: str, content: bytes) -> dict:
    filename = _check_filename(filename)
    if not content:
        raise ValueError("The uploaded document is empty.")
    content_hash = hashlib.sha256(content).hexdigest()
    document_id = f"{thread_id}_{content_hash}"
    bible = get_story_bible(thread_id)
    with _document_lock(thread_id) as directory, session_scope() as session:
        document = session.get(ReferenceDocument, (novel_id, document_id))
        if document is not None:
            return _describe(document)
        existing = session.scalar(select(func.count()).select_from(ReferenceDocument).filter_by(novel_id=novel_id))
        if existing >= int(os.environ.get("NOVEL_MAX_REFERENCES", "50")):
            raise ValueError("The reference limit for this novel has been reached.")
        destination = directory / (content_hash + Path(filename).suffix)
        with TemporaryDirectory(prefix="upload-", dir=directory) as temporary:
            source = Path(temporary) / destination.name
            source.write_bytes(content)
            result = ingest_file(source, bible, source_label=filename)
            if result["status"] != "success":
                if destination.suffix == ".pdf":
                    raise ValueError("Unable to extract text from the PDF. Scanned PDFs require OCR.")
                raise ValueError("Unable to extract text from the document.")
            os.replace(source, destination)
        document = ReferenceDocument(novel_id=novel_id, id=result["document_id"], filename=filename,
                                     content_hash=result["content_hash"], chunks=result["chunks_added"])
        session.add(document)
        session.flush()
        return _describe(document)


def reindex_document(novel_id: str, thread_id: str, document_id: str) -> dict:
    with _document_lock(thread_id) as directory:
        document = _lookup(novel_id, document_id)
        path = directory / (document.content_hash + Path(document.filename).suffix)
        if not path.is_file():
            raise LookupError("Original reference is unavailable.")
        result = ingest_file(path, get_story_bible(thread_id), source_label=document.filename, replace=True)
        if result["status"] != "success":
            raise ValueError("Unable to reindex the reference.")
        with session_scope() as session:
            current = session.get(ReferenceDocument, (novel_id, document_id))
            current.chunks = result["chunks_added"]
            return _describe(current)


def delete_document(novel_id: str, thread_id: str, document_id: str) -> None:
    with _document_lock(thread_id) as directory, session_scope() as session:
        document = session.get(ReferenceDocument, (novel_id, document_id))
        if document is None:
            raise LookupError("Reference document not found.")
        vector_store = get_story_bible(thread_id).vector_store
        vector_store.delete_matching({"$and": [{"novel_id": thread_id}, {"doc_id": document_id}]})
        (directory / (document.content_hash + Path(document.filename).suffix)).unlink(missing_ok=True)
        session.delete(document)


def search_documents(thread_id: str, query: str, limit: int) -> list[dict]:
    hits = get_story_bible(thread_id).retrieve_relevant(query, k=limit, kind="reference_document")
    return [{"excerpt": hit.text, "score": hit.score, **hit.metadata} for hit in hits]
