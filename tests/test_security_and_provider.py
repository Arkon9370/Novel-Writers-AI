from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from apps.api.auth import issue_token
from apps.api.main import app
from llm import usage
from llm.provider import CloudProvider, LLMError, OllamaProvider
from memory import jobs, sql_store as db
from tests.test_m5_persistence_and_api import sql_env  # noqa: F401


def test_bearer_identity_controls_projects_jobs_and_exports(sql_env, monkeypatch):
    monkeypatch.setenv("NOVEL_AUTH_SECRET", "a-local-test-secret-that-is-not-for-production")
    monkeypatch.setenv("NOVEL_WORKER_MODE", "external")
    owner = {"Authorization": f"Bearer {issue_token('owner@example.test')}"}
    other = {"Authorization": f"Bearer {issue_token('other@example.test')}"}
    with TestClient(app) as client:
        assert client.get("/projects").status_code == 401
        assert client.get("/projects", headers={"Authorization": "Bearer invalid"}).status_code == 401
        project = client.post("/projects", headers=owner,
                              json={"project_name": "Private", "email": "forged@example.test"}).json()
        project_id = project["project_id"]
        assert client.get("/projects", headers=other).json()["projects"] == []
        assert client.get(f"/projects/{project_id}", headers=other).status_code == 404
        assert client.patch(f"/projects/{project_id}", headers=owner, json={"name": "Renamed"}).is_success
        assert client.post("/novels", headers=other, json={"project_id": project_id, "prompt": "private"}).status_code == 404
        started = client.post("/novels", headers=owner, json={"project_id": project_id, "prompt": "private"}).json()
        for route in [f"/novels/{started['novel_id']}", f"/novels/{started['novel_id']}/export/pdf",
                      f"/novels/{started['novel_id']}/documents", f"/novels/{started['novel_id']}/story-bible",
                      f"/jobs/{started['job_id']}", f"/jobs/{started['job_id']}/events",
                      f"/jobs/{started['job_id']}/usage"]:
            assert client.get(route, headers=other).status_code == 404, route
        assert client.post(f"/jobs/{started['job_id']}/control", headers=other,
                           json={"action": "cancel"}).status_code == 404


def test_durable_provider_budget_and_usage(sql_env, monkeypatch):
    user = db.get_or_create_user("model@example.test")
    project = db.create_project(user.id, "Budget")
    job = jobs.create_generation(project.id, "budget-test-thread", {})
    monkeypatch.setenv("NOVEL_MAX_MODEL_REQUESTS", "1")
    calls = []

    def completion(url, **kwargs):
        calls.append((url, kwargs["json"]))
        return SimpleNamespace(status_code=200, json=lambda: {
            "choices": [{"message": {"content": "Ready"}}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 2},
        })

    monkeypatch.setattr("llm.provider.requests.post", completion)
    provider = CloudProvider("openai", "test-model", "test-key", 2, 10, None)
    token = usage.job_context.set(job.id)
    try:
        assert provider.generate("Test.") == "Ready"
        with pytest.raises(usage.BudgetExceeded):
            provider.generate("This request must be blocked before any network activity.")
    finally:
        usage.job_context.reset(token)
    assert len(calls) == 1
    stats = usage.summarize(job.id)
    assert next(iter(stats.values()))["output_tokens"] == 2


def test_transient_provider_failure_retries_and_schema_errors_are_sanitized(monkeypatch):
    responses = iter([SimpleNamespace(status_code=429), SimpleNamespace(status_code=200, json=lambda: {"response": "Working"})])
    monkeypatch.setattr("llm.provider.requests.post", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr("llm.provider.sleep", lambda _: None)
    assert OllamaProvider("http://localhost:11434", "test-model").generate("Prompt") == "Working"
    monkeypatch.setattr("llm.provider.requests.post", lambda *a, **kw: SimpleNamespace(status_code=401))
    with pytest.raises(LLMError, match="HTTP 401"):
        CloudProvider("anthropic", "test-model", "test-key", 2, 10, None).generate("Prompt")


def test_reference_overlap_reports_evidence_with_no_similarity_score():
    from evaluation.originality import originality_findings
    from models.novel import ResearchItem

    quote = "The ledger contained a duplicate for every citizen"
    source = ResearchItem(claim=quote, source="private notes")
    findings = originality_findings(f"{quote}. {quote}.", [source], 6)
    assert [item.type for item in findings] == ["reference_overlap", "repeated_passage"]
    assert findings[0].severity == "high"
    assert originality_findings("The town slept quietly.", [source], 6) == []


def test_existing_manuscript_can_edit_export_ingest_and_purge(sql_env, monkeypatch, tmp_path):
    from config.settings import CONFIG
    from memory.factory import get_story_bible, get_vector_store

    monkeypatch.setenv("NOVEL_WORKER_MODE", "external")
    monkeypatch.delenv("NOVEL_AUTH_SECRET", raising=False)
    monkeypatch.setitem(CONFIG["checkpointing"], "sqlite_path", str(tmp_path / "checkpoints.sqlite"))
    monkeypatch.setitem(CONFIG["story_bible"], "storage_dir", str(tmp_path / "bibles"))
    monkeypatch.setitem(CONFIG["vector_store"], "persist_directory", str(tmp_path / "vectors"))
    monkeypatch.setitem(CONFIG["export"], "output_dir", str(tmp_path / "exports"))
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()

    try:
        user = db.get_or_create_user("legacy@example.test")
        project = db.create_project(user.id, "Imported archive")
        novel = db.create_novel(project.id, "imported-thread", "Élodie’s Archive")
        scene = db.upsert_chapter_scene(novel.id, 1, "Record", "", 1, "The archive predates the city.", 6)
        scene_url = f"/novels/{novel.id}/scenes/{scene.id}"
        db.update_novel_status(novel.id, "done")
        with TestClient(app) as client:
            assert client.get("/api/v1/projects").json()["projects"][0]["name"] == project.name
            updated = client.patch(scene_url, json={"version": 1, "prose": "Élodie opened the archive."})
            assert updated.status_code == 200
            assert client.patch(scene_url, json={"version": 1, "prose": "Stale text."}).status_code == 409
            restore = client.post(scene_url + "/restore", json={"version": 2, "restore_version": 1})
            assert restore.json()["version"] == 3
            assert restore.json()["prose"] == "The archive predates the city."
            assert len(client.get(scene_url + "/versions").json()["versions"]) == 3

            documents = f"/novels/{novel.id}/documents"
            assert client.post(documents, files={"file": ("unsupported.exe", b"sample")}).status_code == 422
            for extension in ("docx", "pdf", "epub"):
                exported = client.get(f"/novels/{novel.id}/export/{extension}", params={"chapter": 1})
                assert exported.is_success, exported.text if not exported.is_success else None
                response = client.post(documents, files={"file": (f"archive.{extension}", exported.content)})
                assert response.is_success, response.text
                reference = response.json()
                assert client.post(f"{documents}/{reference['id']}/reindex").is_success
                assert client.delete(f"{documents}/{reference['id']}").status_code == 204
            assert client.get(documents + "/search", params={"q": "archive"}).json()["results"] == []

            assert client.delete(f"/projects/{project.id}").status_code == 204
            assert client.get(f"/projects/{project.id}").status_code == 404
            assert db.get_novel(novel.id) is None
    finally:
        get_story_bible.cache_clear()
        get_vector_store.cache_clear()


def test_preferences_are_scoped_and_snapshotted_at_queue_time(sql_env, monkeypatch):
    from config.preferences import Preferences, current_preferences
    from llm.router import get_provider

    monkeypatch.setenv("NOVEL_WORKER_MODE", "external")
    monkeypatch.setenv("NOVEL_AUTH_SECRET", "a-local-test-secret-that-is-not-for-production")
    monkeypatch.setenv("OPENAI_API_KEY", "only-for-local-tests")
    owner = {"Authorization": f"Bearer {issue_token('settings-owner@example.test')}"}
    other = {"Authorization": f"Bearer {issue_token('settings-other@example.test')}"}
    with TestClient(app) as client:
        assert client.get("/preferences").status_code == 401
        defaults = client.get("/preferences", headers=owner).json()
        values = {**defaults["values"], "mode": "hybrid",
                  "models": {"ollama": "local-test"},
                  "routes": {"default": {"provider": "ollama"}, "writing": {"provider": "openai", "model": "cloud-test"}},
                  "max_output_tokens": 512, "max_revision_iterations": 0}
        saved = client.put("/preferences", headers=owner, json=values)
        assert saved.json()["effective_mode"] == "hybrid"
        assert "only-for-local-tests" not in saved.text
        assert client.get("/preferences", headers=other).json()["values"]["mode"] == "server"
        project_id = client.post("/projects", headers=owner, json={"project_name": "Settings"}).json()["project_id"]
        start = client.post("/novels", headers=owner, json={"project_id": project_id, "prompt": "Test."}).json()
        assert client.put("/preferences", headers=owner, json={**values, "mode": "demo"}).is_success
        snapshot = jobs.get_job(start["job_id"]).payload["preferences"]
        token = current_preferences.set(Preferences.model_validate(snapshot))
        try:
            assert get_provider("planning").model == "local-test"
            assert get_provider("writing").model == "cloud-test"
            assert get_provider("planning").max_output_tokens == 512
        finally:
            current_preferences.reset(token)


def test_ollama_uses_native_json_schema_and_preserves_original_context_when_repairing(monkeypatch):
    from pydantic import BaseModel

    class Review(BaseModel):
        approved: bool

    payloads = []
    responses = iter(("{\"unexpected\": true}", "{\"approved\": true}"))

    def completion(_url, **kwargs):
        payloads.append(kwargs["json"])
        return SimpleNamespace(status_code=200, json=lambda: {"response": next(responses)})

    monkeypatch.setattr("llm.provider.requests.post", completion)
    result = OllamaProvider("http://127.0.0.1:11434", "test-model").generate_structured(
        "Review this saved scene.", "Return the review.", Review,
    )
    assert result.approved
    assert [payload["format"] for payload in payloads] == [Review.model_json_schema()] * 2
    assert "Review this saved scene." in payloads[1]["prompt"]


@pytest.mark.parametrize(
    ("prose", "scene_position", "choice", "confirmed"),
    [
        ("Mara opens the ledger.", "The ledger can leave the archive", "A", False),
        ("Mara opens the ledger.", "Mara opens the ledger", "A", False),
        ("The ledger can leave the archive.", "The ledger can leave the archive", "B", False),
        ("The ledger can leave the archive.", "can leave", "A", True),
    ],
)
def test_continuity_recheck_verifies_conflicts_against_saved_evidence(monkeypatch, prose, scene_position, choice, confirmed):
    from agents.continuity_review import ContradictionCheck, ConflictVerification, review_scene

    checked = []

    class Reviewer:
        def generate_structured(self, prompt, _system, schema):
            if schema is ContradictionCheck:
                return schema.model_validate({"contradictions": [
                    {"canon_line": "C99", "scene_line": "S1", "explanation": "Invalid reference."},
                    {"canon_line": "C98", "scene_line": "S1", "explanation": "C1 and S1 both mention the ledger."},
                ]})
            if schema is ConflictVerification:
                checked.append(prompt)
                return schema(canon_position="The ledger cannot leave the archive",
                              scene_position=scene_position, choice=choice)
            return schema(events=["Mara opens the ledger."])

    monkeypatch.setattr("agents.continuity_review.get_provider", lambda _: Reviewer())
    review = review_scene(prose, {
        "characters": {}, "world_rules": {"Ledger": "The ledger cannot leave the archive"},
        "timeline": [], "plot_threads": [],
    })
    assert checked == ([f"CANON: The ledger cannot leave the archive\nSCENE: {prose}"] if "can leave" in prose else [])
    if confirmed:
        assert review.findings[0].evidence == f"Established: The ledger cannot leave the archive\nScene: {prose}"
        assert not review.events
    else:
        assert not review.findings
        assert review.events == ["Mara opens the ledger."]


@pytest.mark.parametrize("choice", ["A", "B"])
def test_continuity_checks_relevant_background_before_general_candidates(monkeypatch, choice):
    from agents.continuity_review import ContradictionCheck, ConflictVerification, review_scene

    claim = (
        "Imani never worked as a naturalist." if choice == "A"
        else "Imani worked as a builder before becoming a naturalist."
    )
    scene = "Naturalist Imani inspected the specimens."
    checked = []

    class Reviewer:
        def generate_structured(self, prompt, _system, schema):
            if schema is ConflictVerification:
                checked.append(prompt)
                return schema(canon_position=f"CANON: {claim}", scene_position=f"SCENE: {scene}", choice=choice)
            if schema is ContradictionCheck:
                return schema(contradictions=[])
            return schema(events=["Imani inspected the specimens."])

    monkeypatch.setattr("agents.continuity_review.get_provider", lambda _: Reviewer())
    result = review_scene(scene, {
        "characters": {"Imani": {"background": f"Imani grew up near the harbor. {claim}"}},
        "world_rules": {}, "timeline": [], "plot_threads": [],
    })
    assert checked == [f"CANON: Imani — background: {claim}\nSCENE: {scene}"]
    if choice == "A":
        assert result.findings[0].evidence == f"Established: Imani — background: {claim}\nScene: {scene}"
    else:
        assert not result.findings
        assert result.events == ["Imani inspected the specimens."]
