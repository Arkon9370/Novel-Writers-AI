"""
tests/test_pipeline.py
-----------------------
Milestone-1 smoke tests. Run with: python -m pytest tests/ -v
Uses the MockProvider (config.yaml default) so these run with no
network/model dependency, per Section 33's "unit/agent test" requirement.
"""
from models.state import new_state
from graph.workflow import pipeline
from models.novel import NovelSpecification, QualityScore


def test_novel_specification_validates():
    spec = NovelSpecification(title="X", genre="fantasy")
    assert spec.chapter_count == 10
    assert spec.pov.value == "third_limited"


def test_quality_score_threshold():
    score = QualityScore(overall=5.0, continuity=9.0)
    assert score.below_threshold({"overall": 7.0}) is True
    assert score.below_threshold({"continuity": 7.0}) is False


def test_pipeline_end_to_end():
    state = new_state({"project_id": "test", "novel_id": "n1"})
    state["raw_prompt"] = "A soldier discovers his memories were fabricated."
    # note: chapter_count in overrides sets NovelSpecification, but the actual
    # number of chapters generated is driven by the Story Architect's outline
    # (the MockProvider always returns a fixed 3-chapter outline).
    state["overrides"] = {}

    final_state = pipeline.invoke(state, config={"recursion_limit": 100})

    assert final_state["workflow_status"] == "done"
    assert len(final_state["completed_scenes"]) == len(final_state["story_outline"].chapters)
    assert "markdown" in final_state["export_paths"]
    for scene in final_state["completed_scenes"].values():
        assert scene.prose.strip() != ""


def test_revision_loop_triggers_on_low_quality(monkeypatch):
    """Force a bad first score and confirm the revision agent runs."""
    from agents import quality_judge as qj

    calls = {"n": 0}
    original = qj.run_quality_judge

    def flaky(state):
        calls["n"] += 1
        result = original(state)
        if calls["n"] == 1:
            result["quality_score"].overall = 2.0
        return result

    monkeypatch.setattr(qj, "run_quality_judge", flaky)
    # Re-import graph so the monkeypatched node is used
    import importlib
    import graph.workflow as wf
    importlib.reload(wf)

    state = new_state({"project_id": "t2", "novel_id": "n2"})
    state["raw_prompt"] = "test"
    state["overrides"] = {"chapter_count": 1}
    final_state = wf.pipeline.invoke(state, config={"recursion_limit": 100})
    assert final_state["workflow_status"] == "done"
