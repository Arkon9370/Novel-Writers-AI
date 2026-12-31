"""Offline HTTP acceptance scenario with real API and worker process restarts."""
from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, sleep
from zipfile import ZipFile

import httpx
from docx import Document
from pypdf import PdfReader

TITLE = "The City of Forgotten Memories"
PREMISE = ("A young archivist working in a futuristic city discovers that its citizens' memories "
           "have been systematically altered. She starts to question whether her own memories are authentic.")
ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def service(args, prefix, directory, environment):
    with (directory / f"{prefix}.log").open("w+") as output:
        process = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=environment,
                                   stdout=output, stderr=subprocess.STDOUT)
        try:
            yield process
        except Exception as exc:
            output.flush()
            output.seek(0)
            exc.add_note(f"{prefix} output:\n{output.read()[-5000:]}")
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def until(action, timeout=90):  # Leaves room for a busy machine starting the MCP servers.
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        try:
            if result := action():
                return result
        except httpx.ConnectError:
            pass
        sleep(0.075)
    raise AssertionError("Timed out waiting for service or job state")


def test_archivist_end_to_end(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    environment = {**os.environ, "NOVEL_DATA_DIR": str(tmp_path / "data"), "NOVEL_WORKER_MODE": "external",
                   "NOVEL_LLM_MODE": "demo", "NOVEL_AUTH_SECRET": ""}
    if os.environ.get("NOVEL_TEST_POSTGRES") != "1":
        environment["DATABASE_URL"] = ""
    else:
        environment["NOVEL_BIBLE_STORE"] = "sql"
    for name in list(environment):
        if name.startswith("MCP_") and name.endswith("_URL"):
            environment.pop(name)
    api = ["uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", str(port)]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20) as client:
        def call(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            assert response.is_success, (path, response.status_code, response.text)
            return response.json()

        with service(api, "api-first", tmp_path, environment), service(["apps.worker"], "worker-first", tmp_path, environment) as worker:
            assert until(lambda: client.get("/health").is_success)
            project = call("POST", "/projects", json={"project_name": TITLE})
            start = call("POST", "/novels", json={
                "project_id": project["project_id"], "title": TITLE, "prompt": PREMISE,
                "genre": "Psychological Mystery / Science Fiction", "chapter_count": 3,
                "scenes_per_chapter": 2, "target_word_count": 900,
                "approvals": ["requirements", "planning", "chapter"], "demo_revision": True,
            })
            novel = f"/novels/{start['novel_id']}"
            job = f"/jobs/{start['job_id']}"

            def wait_status(status, stage=None, path=job):
                def read():
                    state = call("GET", path)
                    assert state["status"] != "failed", state
                    return state if state["status"] == status and (not stage or state["detail"].get("stage") == stage) else None

                return until(read)

            def control(action, approval=None):
                return call("POST", job + "/control", json={"action": action, "approval_id": approval})

            requirements = wait_status("waiting_for_approval", "requirements")
            call("PATCH", novel + "/specification", json={
                "approval_id": requirements["detail"]["approval_id"], "values": {"tone": "reflective"},
            })
            assert call("GET", novel + "/specification")["tone"] == "reflective"
            control("approve", requirements["detail"]["approval_id"])
            planned = wait_status("waiting_for_approval", "planning")
            assert call("GET", novel)["specification"]["scenes_per_chapter"] == 2
            outline = call("GET", novel)["outline"]
            assert len(outline["chapters"]) == 3 and "archivist" in outline["premise"]
            bible = call("GET", novel + "/story-bible")
            assert len(bible["characters"]) > 1 and bible["world_rules"]
            profile = next(iter(bible["character_profiles"].values()))
            profile["background"] = "Preserved the original registry during the archive fire."
            bible = call("PUT", f"{novel}/story-bible/characters/{profile['id']}", json=profile)
            assert bible["character_profiles"][profile["name"]]["background"] == profile["background"]
            world = {"rules": {**bible["world_rules"], "Archive rule": "Every edit leaves a receipt."},
                     "locations": bible["locations"], "factions": bible["factions"], "history": bible["world_history"]}
            call("PUT", novel + "/story-bible/world", json=world)
            revised_premise = outline["premise"] + " The ledger holds the original records."
            call("PATCH", novel + "/outline", json={
                "approval_id": planned["detail"]["approval_id"], "values": {"premise": revised_premise},
            })
            assert call("GET", novel + "/outline")["premise"] == revised_premise
            assert client.post(job + "/control", json={"action": "approve", "approval_id": "stale"}).status_code == 409

            reference = call("POST", novel + "/documents", files={
                "file": ("archive notes.txt", b"Archivist archive records show the citizens' memories were deliberately altered."),
            })
            hits = call("GET", novel + "/documents/search", params={"q": "archive memories altered"})["results"]
            assert hits[0]["doc_id"] == reference["id"]
            assert hits[0]["filename"] == "archive notes.txt"
            control("approve", planned["detail"]["approval_id"])
            first = wait_status("waiting_for_approval", "chapter")
            chapters = call("GET", novel + "/chapters")["chapters"]
            assert len(chapters) == 1 and len(chapters[0]["scenes"]) == 2
            assert "revision_agent" in call("GET", novel)["agent_activity"]
            assert first["detail"]["chapter"] == 1
            with client.stream("GET", job + "/events") as stream:
                assert stream.is_success
                assert "waiting_for_approval" in next(stream.iter_lines())

            # Approve chapter one and queue a pause while the worker is stopped.
            worker.terminate()
            assert worker.wait(timeout=10) == 0
            control("approve", first["detail"]["approval_id"])
            control("pause")

        with service(api, "api-second", tmp_path, environment), service(["apps.worker"], "worker-second", tmp_path, environment):
            assert until(lambda: client.get("/health").is_success)
            wait_status("paused")
            control("resume")
            for chapter in (2, 3):
                review = wait_status("waiting_for_approval", "chapter")
                assert review["detail"]["chapter"] == chapter
                control("approve", review["detail"]["approval_id"])
            wait_status("completed")
            results = call("GET", novel + "/chapters")["chapters"]
            assert [len(item["scenes"]) for item in results] == [2, 2, 2]

            target, sibling = results[0]["scenes"]
            manual = "Élodie checks the ledger before she opens the sealed archive."
            edited = call("PATCH", f"{novel}/scenes/{target['id']}", json={"version": target["version"], "prose": manual})
            assert edited["version"] == target["version"] + 1
            changed_bible = call("GET", novel + "/story-bible")
            assert len(changed_bible["continuity"]) == 6
            assert all(entry["status"] == "needs_review" for entry in changed_bible["continuity"].values())
            assert changed_bible["timeline"] == []
            recheck = call("POST", novel + "/continuity/recheck")
            checked = wait_status("completed", path=f"/jobs/{recheck['job_id']}")
            assert checked["detail"]["reviewed"] == 6
            rebuilt = call("GET", novel + "/story-bible")
            assert all(entry["status"] == "current" for entry in rebuilt["continuity"].values())
            assert rebuilt["timeline"][0]["description"] == manual
            assert rebuilt["timeline"][0]["source_version"] == edited["version"]
            assert call("GET", novel + "/chapters")["chapters"][1:] == results[1:]
            history = call("GET", f"{novel}/scenes/{target['id']}/versions")["versions"]
            assert [item["prose"] for item in history] == [manual, target["prose"]]

            revision = call("POST", f"{novel}/scenes/{sibling['id']}/regenerate", json={"text": "Slow the revelation."})
            wait_status("completed", path=f"/jobs/{revision['job_id']}")
            after = call("GET", novel + "/chapters")["chapters"]
            assert after[0]["scenes"][0] == edited
            assert after[0]["scenes"][1]["version"] == sibling["version"] + 1
            assert after[1:] == results[1:]
            revised_bible = call("GET", novel + "/story-bible")
            assert revised_bible["timeline"] and revised_bible["continuity"]["1.1"]["status"] == "current"
            assert revised_bible["continuity"]["1.2"]["status"] == "current"
            assert revised_bible["continuity"]["2.1"]["status"] == "needs_review"

            for fmt in ("markdown", "txt", "docx", "pdf", "epub"):
                response = client.get(novel + "/export/" + fmt)
                assert response.is_success and response.headers["content-disposition"].startswith("attachment")
                data = response.content
                if fmt in {"markdown", "txt"}:
                    assert manual in data.decode()
                elif fmt == "docx":
                    assert manual in [para.text for para in Document(BytesIO(data)).paragraphs]
                elif fmt == "pdf":
                    assert manual in "\n".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)
                else:
                    with ZipFile(BytesIO(data)) as epub:
                        assert epub.namelist()[0] == "mimetype"
                        assert epub.read("mimetype") == b"application/epub+zip"
                        assert manual in epub.read("chapter-1.xhtml").decode()

        with service(api, "api-final", tmp_path, environment):
            assert until(lambda: client.get("/health").is_success)
            assert call("GET", novel)["status"] == "done"
            assert call("GET", novel + "/outline")["premise"] == revised_premise
            persisted_bible = call("GET", novel + "/story-bible")
            assert persisted_bible["world_rules"]["Archive rule"] == "Every edit leaves a receipt."
            assert persisted_bible["character_profiles"][profile["name"]]["background"] == profile["background"]
            assert persisted_bible["continuity"]["2.1"]["status"] == "needs_review"
            assert call("GET", novel + "/specification")["tone"] == "reflective"
            assert call("GET", novel + "/chapters")["chapters"] == after
            assert call("GET", novel + "/documents")["documents"] == [reference]
            assert call("POST", f"{novel}/documents/{reference['id']}/reindex")["chunks"] > 0
            assert client.delete(f"{novel}/documents/{reference['id']}").status_code == 204
            assert call("GET", novel + "/documents")["documents"] == []
            assert call("GET", novel + "/documents/search", params={"q": "archive memories altered"})["results"] == []
            assert client.delete(f"/projects/{project['project_id']}").status_code == 204
            assert client.get(novel).status_code == 404
            assert client.get(job).status_code == 404
