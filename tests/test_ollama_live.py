"""Opt-in end-to-end smoke test against an installed Ollama model."""
import os
import socket
import sqlite3
from time import monotonic, sleep
from urllib.parse import urlparse

import httpx
import pytest

from tests.test_demo_acceptance import service, until


@pytest.mark.skipif(os.environ.get("NOVEL_TEST_OLLAMA") != "1", reason="Live Ollama smoke test is opt-in")
def test_ollama_generation_and_continuity(tmp_path):
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b")
    endpoint = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    assert urlparse(endpoint).hostname in {"localhost", "127.0.0.1", "::1"}, "Use a local Ollama instance."
    inventory = httpx.get(f"{endpoint}/api/tags", timeout=10)
    inventory.raise_for_status()
    assert any(item["name"] == model for item in inventory.json()["models"]), f"Install {model} in Ollama first."

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    data = tmp_path / "data"
    environment = {**os.environ, "NOVEL_DATA_DIR": str(data), "NOVEL_WORKER_MODE": "embedded",
                   "NOVEL_LLM_MODE": "local", "OLLAMA_BASE_URL": endpoint, "OLLAMA_MODEL": model,
                   "NOVEL_WEB_RESEARCH": "0", "NOVEL_AUTH_SECRET": "", "DATABASE_URL": ""}
    app = ["uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", str(port)]
    with service(app, "ollama-api", tmp_path, environment), httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=15,
    ) as client:
        assert until(lambda: client.get("/ready").is_success)

        def call(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            assert response.is_success, (path, response.status_code, response.text)
            return response.json()

        def finished(job_id):
            deadline = monotonic() + 1200
            previous = None
            while monotonic() < deadline:
                job = call("GET", f"/jobs/{job_id}")
                agent = job["detail"].get("agent")
                if agent and agent != previous:
                    print(f"{job['kind']}: {agent}", flush=True)
                    previous = agent
                assert job["status"] != "failed", job
                if job["status"] == "completed":
                    return job
                sleep(1)
            pytest.fail(f"Ollama job {job_id} did not finish within 20 minutes.")

        preferences = call("GET", "/preferences")["values"]
        call("PUT", "/preferences", json={
            **preferences, "mode": "local", "models": {"ollama": model},
            "timeout": 180, "temperature": 0, "max_output_tokens": 1536,
            "context_window": 4096, "max_revision_iterations": 0, "quality_gate": "flag",
        })
        project = call("POST", "/projects", json={"project_name": "Ollama live validation"})
        started = call("POST", "/novels", json={
            "project_id": project["project_id"], "title": "The Harbor Ledger",
            "genre": "quiet mystery", "chapter_count": 1, "scenes_per_chapter": 2,
            "target_word_count": 300, "approvals": [],
            "prompt": "Write a one-chapter mystery in two scenes about archivist Mara at a harbor library. "
                      "Mara examines a ledger for the name of a missing boat. She remains in the library. "
                      "Scene one introduces the ledger and scene two reveals the name. Keep the plot simple.",
        })
        novel_path = f"/novels/{started['novel_id']}"
        finished(started["job_id"])
        chapters = call("GET", novel_path + "/chapters")["chapters"]
        assert len(chapters) == 1 and len(chapters[0]["scenes"]) == 2
        first, later = chapters[0]["scenes"]
        assert first["prose"].strip() and later["prose"].strip()
        assert first["prose"] != later["prose"]
        bible = call("GET", novel_path + "/story-bible")
        assert bible["characters"]
        canon = "The harbor ledger has a red cover."
        call("PUT", novel_path + "/story-bible/world", json={
            "locations": bible["locations"], "factions": bible["factions"],
            "rules": {"ledger cover": canon, **bible["world_rules"]}, "history": bible.get("world_history", []),
        })

        edit = first["prose"] + "\n\nA silver ribbon marked the back of the ledger."
        updated = call("PATCH", f"{novel_path}/scenes/{first['id']}", json={
            "version": first["version"], "prose": edit,
        })
        assert updated["version"] == first["version"] + 1
        pending = call("GET", novel_path + "/story-bible")["continuity"]
        assert [pending[key]["status"] for key in ("1.1", "1.2")] == ["needs_review", "needs_review"]

        queued = call("POST", novel_path + "/continuity/recheck")
        review = finished(queued["job_id"])["detail"]
        rebuilt = call("GET", novel_path + "/story-bible")
        assert rebuilt["continuity"]["1.1"]["version"] == updated["version"]
        assert [entry["status"] for entry in rebuilt["continuity"].values()] == ["current", "current"], review
        assert review["reviewed"] == 2 and review["conflict"] is False
        assert rebuilt["timeline"], "Recheck must reconstruct canonical events from the saved scenes."
        final = call("GET", novel_path + "/chapters")["chapters"][0]["scenes"]
        assert final[0]["prose"] == edit
        assert final[1] == later

        contradiction = "The harbor ledger has a blue cover, not red."
        conflict_prose = edit + "\n\n" + contradiction
        edited = call("PATCH", f"{novel_path}/scenes/{first['id']}", json={
            "version": final[0]["version"], "prose": conflict_prose,
        })
        pending = call("GET", novel_path + "/story-bible")["continuity"]
        assert [pending[key]["status"] for key in ("1.1", "1.2")] == ["needs_review", "needs_review"]
        conflict_job = call("POST", novel_path + "/continuity/recheck")
        blocked = finished(conflict_job["job_id"])["detail"]
        assert blocked["reviewed"] == 1 and blocked["conflict"] is True, blocked
        continuity = call("GET", novel_path + "/story-bible")["continuity"]
        assert continuity["1.1"]["status"] == "conflict"
        assert continuity["1.1"]["version"] == edited["version"]
        evidence = continuity["1.1"]["findings"][0]["evidence"]
        assert canon in evidence and contradiction in evidence
        assert continuity["1.2"] == pending["1.2"]
        final = call("GET", novel_path + "/chapters")["chapters"][0]["scenes"]
        assert final[0]["prose"] == conflict_prose and final[0]["version"] == edited["version"]
        assert final[1] == later

        corrected = call("PATCH", f"{novel_path}/scenes/{first['id']}", json={
            "version": edited["version"], "prose": edit,
        })
        recovery_job = call("POST", novel_path + "/continuity/recheck")
        recovery = finished(recovery_job["job_id"])["detail"]
        assert recovery["reviewed"] == 2 and recovery["conflict"] is False, recovery
        recovered = call("GET", novel_path + "/story-bible")["continuity"]
        assert recovered["1.1"]["status"] == recovered["1.2"]["status"] == "current"
        assert recovered["1.1"]["version"] == corrected["version"]
        assert call("GET", novel_path + "/chapters")["chapters"][0]["scenes"][1] == later

        with sqlite3.connect(data / "novel_writer.db") as db:
            for job_id in (started["job_id"], queued["job_id"], conflict_job["job_id"], recovery_job["job_id"]):
                rows = db.execute(
                    "SELECT provider, model, COUNT(*), SUM(output_tokens) FROM model_requests "
                    "WHERE job_id = ? AND status = 'completed' GROUP BY provider, model",
                    (job_id,),
                ).fetchall()
                assert len(rows) == 1 and rows[0][:2] == ("ollama", model) and rows[0][3] > 0, rows
                print(f"Verified {rows[0][2]} Ollama calls and {rows[0][3]} output tokens.", flush=True)
