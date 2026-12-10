import type { NovelDetail } from "@/lib/api";

export function AgentActivity({ activity }: { activity: NovelDetail["agent_activity"] }) {
  if (!Object.keys(activity).length) return <p className="muted">Agent activity will appear here.</p>;
  return (
    <ul className="activity">
      {Object.entries(activity).sort(([, a], [, b]) => b.ts - a.ts).map(([name, entry]) => (
        <li key={name}><span>{name.replaceAll("_", " ")}</span><small>{Math.round(entry.duration_ms)} ms</small></li>
      ))}
    </ul>
  );
}
