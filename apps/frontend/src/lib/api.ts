/**
 * lib/api.ts
 * -----------
 * Thin typed client over the FastAPI backend (apps/api/main.py). Every
 * function here maps 1:1 to a real endpoint -- no client-side business
 * logic, per Rule 3 ("do not put business logic inside the frontend").
 */

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export interface Project {
  project_id: string;
  user_id: string;
  name: string;
}

export interface StartNovelResponse {
  novel_id: string;
  thread_id: string;
  job_id: string;
}

export interface JobStatus {
  status: "queued" | "running" | "completed" | "failed";
  detail: Record<string, unknown>;
  updated_at: number;
}

export interface NovelDetail {
  id: string;
  title: string;
  status: string;
  thread_id: string;
  specification: Record<string, unknown> | null;
  agent_activity: Record<string, { status: string; ts: number }>;
}

export interface Scene {
  number: number;
  prose: string;
  word_count: number;
  quality_overall: number;
  version: number;
}

export interface Chapter {
  number: number;
  title: string;
  objective: string;
  scenes: Scene[];
}

export interface ChaptersResponse {
  chapters: Chapter[];
}

export interface FeedbackResponse {
  job_id: string;
  novel_id: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API error ${res.status} on ${path}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health"),

  createProject: (email: string, projectName: string) =>
    request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify({ email, project_name: projectName }),
    }),

  startNovel: (projectId: string, prompt: string, chapterCount?: number) =>
    request<StartNovelResponse>("/novels", {
      method: "POST",
      body: JSON.stringify({
        project_id: projectId,
        prompt,
        chapter_count: chapterCount ?? null,
      }),
    }),

  getJob: (jobId: string) => request<JobStatus>(`/jobs/${jobId}`),

  getNovel: (novelId: string) => request<NovelDetail>(`/novels/${novelId}`),

  getChapters: (novelId: string) => request<ChaptersResponse>(`/novels/${novelId}/chapters`),

  submitFeedback: (novelId: string, text: string) =>
    request<FeedbackResponse>(`/novels/${novelId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  exportMarkdownUrl: (novelId: string) => `${API_BASE}/novels/${novelId}/export/markdown`,
};
