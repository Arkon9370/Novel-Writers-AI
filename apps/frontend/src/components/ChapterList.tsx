"use client";

import type { Chapter } from "@/lib/api";

export function ChapterList({ chapters }: { chapters: Chapter[] }) {
  if (chapters.length === 0) {
    return <p className="text-sm text-neutral-500">No chapters generated yet.</p>;
  }

  return (
    <div className="space-y-6">
      {chapters.map((chapter) => (
        <article key={chapter.number} className="rounded-lg border border-neutral-800 bg-neutral-950 p-5">
          <header className="mb-3 flex items-baseline justify-between gap-4">
            <h3 className="text-lg font-semibold text-neutral-100">
              Chapter {chapter.number}: {chapter.title || "Untitled"}
            </h3>
          </header>
          {chapter.objective && (
            <p className="mb-3 text-sm italic text-neutral-500">{chapter.objective}</p>
          )}
          {chapter.scenes.map((scene) => (
            <div key={scene.number} className="space-y-2">
              <div className="flex items-center gap-3 text-xs text-neutral-500">
                <span>{scene.word_count} words</span>
                <span>·</span>
                <span>v{scene.version}</span>
                {scene.quality_overall > 0 && (
                  <>
                    <span>·</span>
                    <span
                      className={
                        scene.quality_overall >= 7
                          ? "text-emerald-400"
                          : scene.quality_overall >= 5
                            ? "text-amber-400"
                            : "text-rose-400"
                      }
                    >
                      Quality {scene.quality_overall.toFixed(1)}/10
                    </span>
                  </>
                )}
              </div>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-300">
                {scene.prose}
              </p>
            </div>
          ))}
        </article>
      ))}
    </div>
  );
}
