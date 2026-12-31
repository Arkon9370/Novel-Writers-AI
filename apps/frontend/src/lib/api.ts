import type { PreferenceResponse, Preferences, ProviderName } from "./preferences";

export interface Project {
  project_id: string;
  name: string;
  novels: { id: string; title: string; status: string; updated_at: number }[];
}

export type JobAction = "pause" | "resume" | "cancel" | "approve" | "reject" | "revise" | "retry";

export interface JobStatus {
  id: string;
  kind: string;
  status: "queued" | "running" | "completed" | "failed" | "waiting_for_approval" | "paused" | "cancelled";
  detail: { approval_id?: string; stage?: string; chapter?: number; scene?: number; agent?: string; error?: string;
    scores?: Record<string, number>; targets?: Record<string, number>; findings?: Finding[] };
}

export interface Finding {
  severity: "low" | "medium" | "high" | "critical";
  description: string;
  suggested_fix?: string;
}

export interface NovelDetail {
  id: string;
  title: string;
  status: string;
  specification: { title?: string; genre?: string; chapter_count?: number; writing_language?: string };
  outline: { premise?: string; chapters?: { number: number; title: string; objective: string }[] };
  agent_activity: Record<string, { status: string; ts: number; duration_ms: number }>;
  active_job: JobStatus | null;
  failed_job: JobStatus | null;
}

export interface Scene {
  id: string;
  number: number;
  prose: string;
  word_count: number;
  quality_overall: number;
  quality_status: "" | "passed" | "needs_attention" | "accepted";
  version: number;
}

export interface Chapter {
  id: string;
  number: number;
  title: string;
  objective: string;
  scenes: Scene[];
}

export interface Reference {
  id: string;
  filename: string;
  chunks: number;
}

export interface Character {
  id: string;
  name: string;
  role: string;
  age: string | null;
  appearance: string;
  personality: string;
  background: string;
  goals: string[];
  motivations: string[];
  fears: string[];
  flaws: string[];
  strengths: string[];
  relationships: Record<string, string>;
  internal_conflict: string;
  external_conflict: string;
  character_arc: string;
  current_state: string;
  current_location: string | null;
  known_facts: string[];
}

export interface World {
  locations: Record<string, string>;
  factions: Record<string, string>;
  rules: Record<string, string>;
  history: string[];
}

export interface StoryBible {
  characters: Record<string, Character>;
  character_profiles: Record<string, Character>;
  continuity: Record<string, { status: "current" | "needs_review" | "conflict";
    version: number | null; findings: { description: string; evidence: string; suggested_fix: string }[] }>;
  world_history?: string[];
  locations: Record<string, string>;
  world_rules: Record<string, string>;
  factions: Record<string, string>;
  timeline: { chapter: number; scene?: number; description: string }[];
  plot_threads: { thread: string; status: string }[];
}

export interface StartRequest {
  title: string;
  prompt: string;
  genre: string;
  chapter_count: number;
  scenes_per_chapter: number;
  target_word_count: number;
  approvals: string[];
  demo_revision: boolean;
}

export type Version = { version: number; prose: string; source: string };

const headers = () => {
  const token = sessionStorage.getItem("novel-access-token");
  return token ? { Authorization: `Bearer ${token}` } : undefined;
};

async function raw(path: string, init?: RequestInit) {
  const requestHeaders = new Headers(headers());
  if (init?.body && typeof init.body === "string") requestHeaders.set("Content-Type", "application/json");
  const res = await fetch(`/api${path}`, { ...init, headers: requestHeaders, cache: "no-store" });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = body?.detail;
    const message = Array.isArray(detail) ? detail.map((issue) => issue.msg).filter(Boolean).join(" ") : detail;
    throw new Error(typeof message === "string" && message ? message : `Request failed (${res.status}).`);
  }
  return res;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await raw(path, init)).json();
}

const post = (data: unknown, method = "POST") => ({ method, body: JSON.stringify(data) });

export const api = {
  settings: () => request<{ mode: string; authenticated: boolean }>("/settings"),
  preferences: () => request<PreferenceResponse>("/preferences"),
  savePreferences: (values: Preferences) => request<PreferenceResponse>("/preferences", post(values, "PUT")),
  providerModels: (provider: ProviderName) => request<{ models: string[]; error?: string }>(`/preferences/models/${provider}`),
  projects: () => request<{ projects: Project[] }>("/projects"),
  createProject: (name: string) => request<Project>("/projects", post({ project_name: name })),
  async deleteProject(id: string) {
    await raw(`/projects/${id}`, { method: "DELETE" });
  },
  renameProject: (id: string, name: string) => request<Project>(`/projects/${id}`, post({ name }, "PATCH")),
  startNovel: (id: string, data: StartRequest) => request<{ novel_id: string; job_id: string }>(
    "/novels", post({ project_id: id, ...data }),
  ),
  novel: (id: string) => request<NovelDetail>(`/novels/${id}`),
  chapters: (id: string) => request<{ chapters: Chapter[] }>(`/novels/${id}/chapters`),
  storyBible: (id: string) => request<StoryBible>(`/novels/${id}/story-bible`),
  saveWorld: (id: string, world: World) =>
    request<StoryBible>(`/novels/${id}/story-bible/world`, post(world, "PUT")),
  saveCharacter: (id: string, character: Character) =>
    request<StoryBible>(`/novels/${id}/story-bible/characters/${encodeURIComponent(character.id)}`, post(character, "PUT")),
  recheckContinuity: (id: string) =>
    request<{ job_id: string }>(`/novels/${id}/continuity/recheck`, { method: "POST" }),
  documents: (id: string) => request<{ documents: Reference[] }>(`/novels/${id}/documents`),
  upload: (id: string, file: File) => {
    const data = new FormData();
    data.append("file", file);
    return request<Reference>(`/novels/${id}/documents`, { method: "POST", body: data });
  },
  reindex: (id: string, document: Reference) =>
    request<Reference>(`/novels/${id}/documents/${document.id}/reindex`, { method: "POST" }),
  async deleteDocument(id: string, document: Reference) {
    await raw(`/novels/${id}/documents/${document.id}`, { method: "DELETE" });
  },
  search: (id: string, query: string) => request<{ results: { excerpt: string; filename: string }[] }>(
    `/novels/${id}/documents/search?q=${encodeURIComponent(query)}`,
  ),
  saveReview: (id: string, stage: "specification" | "outline", approval_id: string,
    values: Record<string, string | number>) =>
    request(`/novels/${id}/${stage}`, post({ approval_id, values }, "PATCH")),
  control: (id: string, action: JobAction, approval_id?: string, note = "") =>
    request<JobStatus>(`/jobs/${id}/control`, post({ action, approval_id, note })),
  events: (id: string, signal: AbortSignal) => raw(`/jobs/${id}/events`, { signal }),
  save: (id: string, scene: Scene, prose: string) =>
    request<Scene>(`/novels/${id}/scenes/${scene.id}`, post({ version: scene.version, prose }, "PATCH")),
  versions: (id: string, scene: Scene) =>
    request<{ versions: Version[] }>(`/novels/${id}/scenes/${scene.id}/versions`),
  restore: (id: string, scene: Scene, restore_version: number) =>
    request<Scene>(`/novels/${id}/scenes/${scene.id}/restore`, post({ version: scene.version, restore_version })),
  feedback: (id: string, text: string, scene?: Scene) =>
    request<{ job_id: string }>(`/novels/${id}/${scene ? `scenes/${scene.id}/regenerate` : "feedback"}`, post({ text })),
  async download(id: string, format: string) {
    const res = await raw(`/novels/${id}/export/${format}`);
    const url = URL.createObjectURL(await res.blob());
    const link = document.createElement("a");
    link.href = url;
    const filename = res.headers.get("Content-Disposition")?.split("UTF-8''")[1];
    link.download = filename ? decodeURIComponent(filename) : `manuscript.${format}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
