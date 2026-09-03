from __future__ import annotations
import re
from pathlib import Path
from config.settings import CONFIG
from models.state import NovelState

OUTPUT_DIR = Path(CONFIG.get("export", {}).get("output_dir", "output"))


def _safe_filename(title: str) -> str:
    return re.sub(r"[^\w\s-]", "", title).strip().replace(" ", "_").lower()


def export_markdown(state: NovelState) -> str:
    spec = state["novel_specification"]
    outline = state["story_outline"]
    scenes = state.get("completed_scenes", {})

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    lines = [f"# {spec.title}\n", f"*{outline.premise}*\n"]

    for chapter in outline.chapters:
        lines.append(f"\n## Chapter {chapter.number}: {chapter.title}\n")
        chapter_scenes = sorted(
            (k for k in scenes if k.startswith(f"{chapter.number}.")),
            key=lambda k: int(k.split(".")[1]),
        )
        for key in chapter_scenes:
            lines.append(scenes[key].prose + "\n")

    fname = OUTPUT_DIR / f"{_safe_filename(spec.title)}.md"
    fname.write_text("\n".join(lines), encoding="utf-8")
    return str(fname)
