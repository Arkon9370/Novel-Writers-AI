import type { Chapter, Scene } from "@/lib/api";

export function ChapterList({ chapters, active, onSelect }: {
  chapters: Chapter[];
  active: string | undefined;
  onSelect: (scene: Scene) => void;
}) {
  if (!chapters.length) return <p className="muted">Scenes will appear as generation progresses.</p>;
  return chapters.map((chapter) => (
    <section key={chapter.id} className="chapter-group">
      <h3>{chapter.number}. {chapter.title}</h3>
      {chapter.scenes.map((scene) => (
        <button key={scene.id} className="scene-link" aria-pressed={active === scene.id} onClick={() => onSelect(scene)}>
          Scene {scene.number}<span>{scene.word_count} words</span>
          {scene.quality_status === "needs_attention" && <span className="flag">Needs attention</span>}
        </button>
      ))}
    </section>
  ));
}
