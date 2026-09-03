"use client";

const PIPELINE_STAGES = [
  { key: "requirement_analyzer", label: "Requirements" },
  { key: "story_architect", label: "Story Architect" },
  { key: "character_protagonist", label: "Protagonist" },
  { key: "character_antagonist", label: "Antagonist" },
  { key: "research_agent", label: "Research" },
  { key: "scene_planner", label: "Scene Planner" },
  { key: "writer", label: "Writer" },
  { key: "continuity_critic", label: "Continuity Critic" },
  { key: "character_critic", label: "Character Critic" },
  { key: "style_critic", label: "Style Critic" },
  { key: "plot_critic", label: "Plot Critic" },
  { key: "fact_checker", label: "Fact Checker" },
  { key: "quality_judge", label: "Quality Judge" },
  { key: "save_scene", label: "Save Scene" },
  { key: "exporter", label: "Exporter" },
];

export function AgentActivity({
  activity,
}: {
  activity: Record<string, { status: string; ts: number }>;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {PIPELINE_STAGES.map((stage) => {
        const entry = activity[stage.key];
        const done = entry?.status === "done";
        return (
          <div
            key={stage.key}
            className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
              done
                ? "border-emerald-400 bg-emerald-950/40 text-emerald-300"
                : "border-neutral-700 bg-neutral-900 text-neutral-500"
            }`}
          >
            {done ? "✓ " : "· "}
            {stage.label}
          </div>
        );
      })}
    </div>
  );
}
