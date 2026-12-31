"""Revision, quality gate, casting, continuity and failure recovery."""
from contextlib import contextmanager
from io import BytesIO
import json
import re
from types import SimpleNamespace
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest
import requests

from agents import character_agent, continuity_critic, quality_judge, writer
from agents.continuity_review import Coexistence, ContradictionCheck, FitAnswer, find_conflict
from agents.revision_agent import run_revision_agent
from apps.api.main import app
from apps.worker import drain_queue
from config.preferences import Preferences, current_preferences
from exporters.manuscript import language_code, render
from llm.provider import LLMError, MockProvider, OllamaProvider
from memory import jobs, sql_store as db
from models.novel import Character, Finding, NovelSpecification, QualityScore, SceneOutput, ScenePlan, StoryOutline
from models.state import new_state
from tests.test_m5_persistence_and_api import sql_env  # noqa: F401

AXES = ("plot_coherence", "character_consistency", "continuity", "pacing", "dialogue", "style_adherence",
        "factuality", "originality", "overall")


def score(value: float) -> QualityScore:
    return QualityScore(**dict.fromkeys(AXES, value))


def draft(prose: str) -> SceneOutput:
    return SceneOutput(chapter=1, scene=1, prose=prose)


@contextmanager
def preferences(**values):
    token = current_preferences.set(Preferences(**values))
    try:
        yield
    finally:
        current_preferences.reset(token)


@pytest.fixture
def workspace(sql_env, monkeypatch, tmp_path):  # noqa: F811
    from config.settings import CONFIG
    from memory.factory import get_story_bible, get_vector_store
    for section, key, name in (("checkpointing", "sqlite_path", "checkpoints.sqlite"), ("export", "output_dir", "output"),
                               ("story_bible", "storage_dir", "bible"), ("vector_store", "persist_directory", "vectors")):
        monkeypatch.setitem(CONFIG[section], key, str(tmp_path / name))
    monkeypatch.setenv("NOVEL_WORKER_MODE", "external")
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()
    with TestClient(app) as client:
        yield client
    get_story_bible.cache_clear()
    get_vector_store.cache_clear()


def start(client, **values):
    project = client.post("/projects", json={"project_name": "Recovery"}).json()
    return client.post("/novels", json={"project_id": project["project_id"], "prompt": "Two sisters run a lighthouse.",
                                        "chapter_count": 1, "scenes_per_chapter": 1, **values}).json()


class LowScores(MockProvider):
    """Demo provider whose judge returns the scores it is given, in order."""

    def __init__(self, *values):
        self.values, self.prompts = list(values), []

    def generate(self, prompt, system=""):
        if '"title": "SceneOutput"' in system:
            self.prompts.append(prompt)
            result = json.loads(super().generate(prompt, system))
            result["prose"] = f"Draft number {len(self.prompts)} of the lighthouse scene."
            return json.dumps(result)
        if '"title": "QualityScore"' in system:
            return score(self.values.pop(0) if len(self.values) > 1 else self.values[0]).model_dump_json()
        return super().generate(prompt, system)


# ------------------------------------------------------------------ revision and quality gate

def test_revision_edits_the_strongest_draft_and_keeps_the_authors_request(monkeypatch):
    state = new_state({"novel_id": "n", "project_id": "p"})
    state.update(best_draft=draft("Mira lit the lamp."), best_score=score(6), author_changes=["Mention the storm"],
                 best_findings=[Finding(type="dialogue", severity="high", description="No dialogue", suggested_fix="Add dialogue")],
                 draft=draft("A worse second attempt."), revision_count=1)
    revised = run_revision_agent(state)
    assert revised["draft"].prose == "Mira lit the lamp."
    assert revised["revision_plan"].required_changes == ["Mention the storm", "Add dialogue"]

    provider = LowScores(9)
    monkeypatch.setattr(writer, "get_provider", lambda _: provider)
    revised.update(novel_specification=NovelSpecification(title="T", genre="G", raw_prompt="Two sisters run a lighthouse."),
                   story_outline=StoryOutline(premise="P", central_conflict="C", plot_points=[], chapters=[], ending="E"),
                   scene_plan=ScenePlan(chapter=1, scene=1, objective="O", characters=[], location="L", conflict="C",
                                        emotional_arc="A"))
    writer.run_writer(revised)
    assert "Mira lit the lamp." in provider.prompts[0]
    assert "Mention the storm" in provider.prompts[0] and "Add dialogue" in provider.prompts[0]
    assert "Two sisters run a lighthouse." in provider.prompts[0]


def test_critical_finding_blocks_a_generous_score():
    critical = Finding(type="continuity_conflict", severity="critical", description="Contradicts canon")
    assert quality_judge.meets_quality_bar(score(8), [])
    assert not quality_judge.meets_quality_bar(score(8), [critical])
    with preferences():
        assert quality_judge.judge_passes({"best_score": score(8), "best_findings": [critical]}) == "revise"
        assert quality_judge.judge_passes({"best_score": score(8), "best_findings": [critical], "revision_count": 2}) == "review"
    with preferences(quality_gate="flag"):
        assert quality_judge.judge_passes({"best_score": score(3), "revision_count": 2}) == "continue"


def test_weak_scene_waits_for_the_author_then_revises_with_a_note(workspace, monkeypatch):
    provider = LowScores(5, 3, 4, 9)
    monkeypatch.setattr("llm.router._mock", lambda: provider)
    run = start(workspace)
    drain_queue()
    job = workspace.get(f"/jobs/{run['job_id']}").json()
    assert (job["status"], job["detail"]["stage"]) == ("waiting_for_approval", "quality")
    assert job["detail"]["scores"]["overall"] == 5
    novel = f"/novels/{run['novel_id']}"
    scene = workspace.get(f"{novel}/chapters").json()["chapters"][0]["scenes"][0]
    assert (scene["quality_status"], scene["quality_overall"]) == ("needs_attention", 5)
    assert scene["prose"].startswith("Draft number 1 ")  # Two weaker revisions did not replace it.

    decision = {"action": "revise", "approval_id": job["detail"]["approval_id"], "note": "Let the storm break early."}
    assert workspace.post(f"/jobs/{run['job_id']}/control", json=decision).is_success
    drain_queue()
    assert workspace.get(f"/jobs/{run['job_id']}").json()["status"] == "completed"
    assert "Let the storm break early." in provider.prompts[-1] and "Draft number 1 " in provider.prompts[-1]
    scene = workspace.get(f"{novel}/chapters").json()["chapters"][0]["scenes"][0]
    assert (scene["quality_status"], scene["quality_overall"]) == ("passed", 9)


def test_requested_revision_is_shown_even_if_it_scores_lower(workspace, monkeypatch):
    monkeypatch.setattr("llm.router._mock", lambda provider=LowScores(5, 3, 4, 2): provider)
    run = start(workspace)
    drain_queue()
    detail = workspace.get(f"/jobs/{run['job_id']}").json()["detail"]
    workspace.post(f"/jobs/{run['job_id']}/control", json={
        "action": "revise", "approval_id": detail["approval_id"], "note": "Shorter."})
    drain_queue()
    detail = workspace.get(f"/jobs/{run['job_id']}").json()["detail"]
    assert (detail["stage"], detail["scores"]["overall"]) == ("quality", 2)
    novel = f"/novels/{run['novel_id']}"
    scene = workspace.get(f"{novel}/chapters").json()["chapters"][0]["scenes"][0]
    assert scene["prose"].startswith("Draft number 4 ") and scene["quality_status"] == "needs_attention"
    versions = workspace.get(f"{novel}/scenes/{scene['id']}/versions").json()["versions"]
    assert any(version["prose"].startswith("Draft number 1 ") for version in versions)


def test_author_can_accept_a_weak_scene(workspace, monkeypatch):
    monkeypatch.setattr("llm.router._mock", lambda: LowScores(4))
    run = start(workspace)
    drain_queue()
    detail = workspace.get(f"/jobs/{run['job_id']}").json()["detail"]
    workspace.post(f"/jobs/{run['job_id']}/control", json={"action": "approve", "approval_id": detail["approval_id"]})
    drain_queue()
    scene = workspace.get(f"/novels/{run['novel_id']}/chapters").json()["chapters"][0]["scenes"][0]
    assert (scene["quality_status"], scene["version"]) == ("accepted", 1)
    saved = workspace.patch(f"/novels/{run['novel_id']}/scenes/{scene['id']}", json={"version": 1, "prose": "My own words."})
    assert saved.json()["quality_status"] == ""


# ------------------------------------------------------------------ characters

def test_antagonist_cannot_replace_the_protagonist(monkeypatch):
    names = iter(["Ines", "Ines Varga", "Oskar Venn"])
    monkeypatch.setattr(character_agent, "get_provider", lambda _: SimpleNamespace(
        generate_structured=lambda *_: Character(id="x", name=next(names), role="antagonist")))
    monkeypatch.setattr(character_agent, "get_story_bible", lambda _: SimpleNamespace(upsert_character=lambda _: None))
    heroine = Character(id="ines-varga", name="Ines Varga", role="protagonist", background="A mapmaker.")
    state = {"novel_id": "n", "characters": {"Ines Varga": heroine},
             "novel_specification": NovelSpecification(title="T", genre="G", raw_prompt="P"),
             "story_outline": StoryOutline(premise="P", central_conflict="C", plot_points=[], chapters=[], ending="E")}
    cast = character_agent.run_character_agent(state, "antagonist")["characters"]
    assert cast["Ines Varga"] == heroine
    assert cast["Oskar Venn"].role == "antagonist"

    names = iter(["Ines"] * 3)
    with pytest.raises(LLMError, match="separate antagonist"):
        character_agent.run_character_agent(state, "antagonist")


def test_facts_the_author_states_are_kept_in_the_profile(monkeypatch):
    monkeypatch.setattr(character_agent, "get_provider", lambda _: SimpleNamespace(
        generate_structured=lambda *_: Character(id="x", name="Ines Varga", role="protagonist", background="She likes maps.")))
    monkeypatch.setattr(character_agent, "get_story_bible", lambda _: SimpleNamespace(upsert_character=lambda _: None))
    state = {"novel_id": "n", "characters": {}, "novel_specification": NovelSpecification(
                 title="T", genre="G", raw_prompt="Ines, a deaf keeper, finds a door. Her brother drowned. The tide is late."),
             "story_outline": StoryOutline(premise="P", central_conflict="C", plot_points=[], chapters=[], ending="E")}
    background = character_agent.run_character_agent(state)["characters"]["Ines Varga"].background
    assert background == "Ines, a deaf keeper, finds a door. Her brother drowned. She likes maps."


# ------------------------------------------------------------------ continuity

class Reader:
    """Stand-in model: confirms a conflict only for the marked sentence and records what it was shown."""

    def __init__(self, conflict):
        self.conflict, self.shown = conflict, []

    def generate_structured(self, prompt, system, schema):
        if schema is ContradictionCheck:
            return ContradictionCheck(contradictions=[])
        if schema is Coexistence:
            return Coexistence(fact_means="", scene_means="", both_possible=False)
        self.shown.append(prompt)
        return FitAnswer(answer="C" if f"New sentence: {self.conflict}\n" in prompt else "B")


def story(**profiles):
    return {"characters": profiles, "world_rules": {}, "timeline": [], "plot_threads": []}


@pytest.mark.parametrize("opening, line, resolved", [
    ("Ines Varga reached the mill.", "She clapped both hands over her ears.", "Ines Varga clapped both hands over her ears."),
    ("Ines reached the mill.", "Ines clapped both hands over her ears.", "Ines clapped both hands over her ears."),
    ("Ines met Oskar at the mill. He nodded.", "She clapped both hands over her ears.",
     "Ines Varga clapped both hands over her ears."),
])
def test_pronouns_and_short_names_reach_the_contradiction_check(opening, line, resolved):
    memory = story(**{
        "Ines Varga": {"role": "Protagonist", "background": "She lost her left hand and has not used both hands since."},
        "Oskar Venn": {"role": "Antagonist", "background": "He keeps the keys."}})
    reader = Reader(resolved)
    finding = find_conflict(f"{opening} {line}", memory, reader)
    assert finding and finding.severity == "critical" and line in finding.evidence


def test_singular_fact_is_compared_with_plural_wording():
    memory = story(**{"Ines Varga": {"background": "She lost her left hand in the fire."}})
    reader = Reader("Ines Varga clapped both hands over her eyes.")
    finding = find_conflict("Ines Varga climbed the stairs. She clapped both hands over her eyes.", memory, reader)
    assert finding and "both hands" in finding.evidence


def test_directly_related_pair_gets_the_second_question_when_the_first_says_unrelated():
    memory = story(**{"Ines Varga": {"background": "She lost her left hand in the fire."}})
    reader = Reader("no sentence matches, so the first answer is always B")
    assert find_conflict("Ines Varga raised both hands.", memory, reader)


def test_demo_provider_answers_every_continuity_question():
    from llm.provider import MockProvider
    memory = story(**{"Ines Varga": {"background": "She lost her left hand in the fire."}})
    assert find_conflict("Ines Varga raised both hands.", memory, MockProvider()) is None


def test_listed_facts_are_checked_one_at_a_time():
    class Lister(Reader):
        def generate_structured(self, prompt, system, schema):
            if schema is ContradictionCheck:
                self.canon = prompt.split("\n\n")[0]
            return super().generate_structured(prompt, system, schema)

    reader = Lister("none")
    find_conflict("Rain fell.", story(Ines={"known_facts": ["The door opens at low tide", "Tomas drowned"],
                                            "relationships": {"Tomas": "brother"}}), reader)
    assert reader.canon.splitlines()[1:] == [
        "C1: Ines — relationships: Tomas: brother", "C2: Ines — known_facts: The door opens at low tide",
        "C3: Ines — known_facts: Tomas drowned"]


def test_pronoun_is_not_assigned_to_a_character_with_other_pronouns():
    memory = story(**{"Oskar Venn": {"role": "Antagonist", "background": "He lost both hands in the mill fire."}})
    reader = Reader("She raised both hands.")
    assert find_conflict("Oskar Venn waited. She raised both hands.", memory, reader) is None
    assert reader.shown == []


def test_draft_critic_blocks_only_on_verified_conflicts(monkeypatch):
    class Alarmist(MockProvider):
        def generate(self, prompt, system=""):
            if '"title": "CriticResult"' in system:
                return json.dumps({"agent": "continuity_critic", "chapter": 1, "scene": 1, "findings": [
                    {"type": "tone", "severity": "critical", "description": "Not evidence"}]})
            return super().generate(prompt, system)

    monkeypatch.setattr(continuity_critic, "get_provider", lambda _: Alarmist())
    monkeypatch.setattr(continuity_critic, "get_story_bible", lambda _: SimpleNamespace(
        snapshot=lambda **_: story()))
    state = new_state({"novel_id": "n", "project_id": "p"})
    state.update(draft=draft("Rain fell."), scene_plan=ScenePlan(
        chapter=1, scene=1, objective="O", characters=[], location="L", conflict="C", emotional_arc="A"),
                 novel_specification=NovelSpecification(title="T", genre="G", raw_prompt="P"))
    findings = [f for r in continuity_critic.run_continuity_critic(state)["critic_results"] for f in r.findings]
    assert [finding.severity for finding in findings] == ["high"]


# ------------------------------------------------------------------ failure recovery

def test_failed_generation_reports_its_cause_and_resumes_on_retry(workspace, monkeypatch):
    class Flaky(MockProvider):
        broken, planned = True, 0

        def generate(self, prompt, system=""):
            if '"title": "StoryOutline"' in system:
                Flaky.planned += 1
            if '"title": "SceneOutput"' in system and Flaky.broken:
                raise LLMError("The model did not answer within 120 seconds.")
            return super().generate(prompt, system)

    monkeypatch.setattr("llm.router._mock", Flaky)
    run = start(workspace)
    drain_queue()
    novel = workspace.get(f"/novels/{run['novel_id']}").json()
    assert novel["active_job"] is None
    assert novel["failed_job"]["detail"]["error"] == "The model did not answer within 120 seconds."

    Flaky.broken = False
    assert workspace.post(f"/jobs/{run['job_id']}/control", json={"action": "retry"}).is_success
    drain_queue()
    novel = workspace.get(f"/novels/{run['novel_id']}").json()
    assert (novel["status"], novel["failed_job"], Flaky.planned) == ("done", None, 1)
    assert workspace.post(f"/jobs/{run['job_id']}/control", json={"action": "retry"}).status_code == 409


def test_unexpected_failures_do_not_expose_private_text(workspace, monkeypatch):
    class Broken(MockProvider):
        def generate(self, prompt, system=""):
            raise ValueError("private manuscript text")

    monkeypatch.setattr("llm.router._mock", Broken)
    run = start(workspace)
    drain_queue()
    failed = workspace.get(f"/novels/{run['novel_id']}").json()["failed_job"]
    assert failed["detail"]["error"] == "Job failed (ValueError)."


def test_model_timeout_is_retried(monkeypatch):
    outcomes = iter([requests.ReadTimeout(), SimpleNamespace(status_code=200, json=lambda: {"response": "Ready"},
                                                            raise_for_status=lambda: None)])

    def post(*_, **__):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr("llm.provider.requests.post", post)
    monkeypatch.setattr(OllamaProvider, "_ensure_loaded", lambda self: None)
    monkeypatch.setattr("llm.provider.sleep", lambda _: None)
    with preferences(retry_wait_seconds=0):
        assert OllamaProvider("http://127.0.0.1:1", "test", 1).generate("Hello") == "Ready"


def test_cut_off_reply_is_requested_again_without_the_broken_text():
    prompts = []

    class Rambling(MockProvider):
        def generate(self, prompt, system=""):
            prompts.append(prompt)
            return '{"answer": "A' if len(prompts) < limit else '{"answer": "A"}'

    limit = 3
    assert Rambling().generate_structured("Original task.", "", FitAnswer).answer == "A"
    assert all(prompt.startswith("Original task.") and '{"answer"' not in prompt for prompt in prompts)
    prompts.clear()
    limit = 9
    with pytest.raises(LLMError, match="fit answer was cut off at the output limit 3 times"):
        Rambling().generate_structured("Original task.", "", FitAnswer)


# ------------------------------------------------------------------ exports

def manuscript(prose, title="Title"):
    return title, [{"number": 1, "title": "One", "scenes": [{"prose": prose}]}], "id"


@pytest.mark.parametrize("format_name", ["docx", "pdf", "epub", "markdown", "txt"])
def test_control_characters_do_not_break_an_export(format_name):
    payload = render(format_name, *manuscript("Before\x00\x0b after.", "Ti\x00tle"))
    if format_name in {"docx", "epub"}:
        with ZipFile(BytesIO(payload)) as archive:
            assert not any(b"\x00" in archive.read(name) for name in archive.namelist() if name.endswith(("xml", "xhtml")))
    else:
        assert payload


def test_pdf_reports_characters_no_font_covers(monkeypatch):
    monkeypatch.setattr("exporters.manuscript._candidate_fonts", lambda _: [])
    with pytest.raises(RuntimeError, match="日"):
        render("pdf", *manuscript("日本"))
    assert render("pdf", *manuscript("Élodie read “Война и мир”.")).startswith(b"%PDF-")


def test_epub_declares_the_writing_language():
    assert [language_code(name) for name in ("English", "Hindi", "pt-BR", "Brazilian Portuguese", None)] == [
        "en", "hi", "pt-BR", "und", "en"]
    with ZipFile(BytesIO(render("epub", *manuscript("नमस्ते"), "hi"))) as archive:
        assert b"<dc:language>hi</dc:language>" in archive.read("book.opf")


# ------------------------------------------------------------------ job state

def test_only_failed_generations_can_be_retried(workspace):
    run = start(workspace)
    with pytest.raises(RuntimeError, match="Only a failed generation"):
        jobs.retry(run["job_id"])
    assert db.get_novel(run["novel_id"])


def test_upgrade_keeps_scenes_written_before_quality_status(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from utils.resources import resource_path

    url = f"sqlite:///{tmp_path / 'old.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(resource_path("alembic.ini")))
    config.set_main_option("script_location", str(resource_path("migrations")))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "c14ef981bd20")
    engine = create_engine(url)
    with engine.begin() as connection:
        columns = [row[1] for row in connection.execute(text("PRAGMA table_info(scenes)"))]
        assert "quality_status" not in columns
        values = {name: 0 for name in columns} | {"id": "s1", "chapter_id": "c1", "number": 1, "prose": "Old prose."}
        connection.execute(text(f"INSERT INTO scenes ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})"), values)
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert tuple(connection.execute(text("SELECT prose, quality_status FROM scenes")).one()) == ("Old prose.", "")
    command.check(config)
    engine.dispose()
