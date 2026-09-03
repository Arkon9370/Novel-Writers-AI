"use client";

import { useEffect, useRef, useState } from "react";
import { api, type Chapter, type NovelDetail } from "@/lib/api";
import { AgentActivity } from "@/components/AgentActivity";
import { ChapterList } from "@/components/ChapterList";

type Phase = "form" | "generating" | "workspace";

export default function Home() {
  const [phase, setPhase] = useState<Phase>("form");
  const [error, setError] = useState<string | null>(null);

  // form state
  const [email, setEmail] = useState("demo@example.com");
  const [prompt, setPrompt] = useState(
    "A soldier discovers his memories have been artificially created"
  );
  const [chapterCount, setChapterCount] = useState(3);

  // generation state
  const [novelId, setNovelId] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [novel, setNovel] = useState<NovelDetail | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [feedbackText, setFeedbackText] = useState("");
  const [feedbackJobId, setFeedbackJobId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  async function handleStart() {
    setError(null);
    try {
      const project = await api.createProject(email, `Project for "${prompt.slice(0, 40)}"`);
      const started = await api.startNovel(project.project_id, prompt, chapterCount);
      setNovelId(started.novel_id);
      setJobId(started.job_id);
      setPhase("generating");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleFeedback() {
    if (!novelId || !feedbackText.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await api.submitFeedback(novelId, feedbackText.trim());
      setFeedbackJobId(result.job_id);
      setFeedbackText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  // poll job status while generating
  useEffect(() => {
    if (phase !== "generating" || !jobId || !novelId) return;

    const tick = async () => {
      try {
        const job = await api.getJob(jobId);
        const detail = await api.getNovel(novelId);
        setNovel(detail);

        if (job.status === "completed") {
          const ch = await api.getChapters(novelId);
          setChapters(ch.chapters);
          setPhase("workspace");
        } else if (job.status === "failed") {
          setError(`Generation failed: ${JSON.stringify(job.detail)}`);
          setPhase("workspace");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    };

    tick();
    pollRef.current = setInterval(tick, 1500);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [phase, jobId, novelId]);

  // poll feedback job, then refresh chapters
  useEffect(() => {
    if (!feedbackJobId || !novelId) return;
    const interval = setInterval(async () => {
      try {
        const job = await api.getJob(feedbackJobId);
        if (job.status === "completed") {
          const ch = await api.getChapters(novelId);
          setChapters(ch.chapters);
          setFeedbackJobId(null);
          setSubmitting(false);
          clearInterval(interval);
        } else if (job.status === "failed") {
          setError(`Feedback processing failed: ${JSON.stringify(job.detail)}`);
          setFeedbackJobId(null);
          setSubmitting(false);
          clearInterval(interval);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        setSubmitting(false);
        clearInterval(interval);
      }
    }, 1500);
    return () => clearInterval(interval);
  }, [feedbackJobId, novelId]);

  return (
    <main className="mx-auto min-h-screen max-w-3xl px-6 py-12 text-neutral-100">
      <header className="mb-10">
        <h1 className="text-2xl font-bold tracking-tight">Multi-Agent Novel Writer</h1>
        <p className="mt-1 text-sm text-neutral-500">
          LangGraph orchestration · MCP tool servers · RAG · quality-gated revision
        </p>
      </header>

      {error && (
        <div className="mb-6 rounded-lg border border-rose-800 bg-rose-950/40 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {phase === "form" && (
        <section className="space-y-5 rounded-xl border border-neutral-800 bg-neutral-950 p-6">
          <div>
            <label className="mb-1 block text-sm font-medium text-neutral-300">Your email</label>
            <input
              className="w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm outline-none focus:border-neutral-500"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-neutral-300">
              Novel idea
            </label>
            <textarea
              className="h-24 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm outline-none focus:border-neutral-500"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-neutral-300">
              Chapter count
            </label>
            <input
              type="number"
              min={1}
              max={20}
              className="w-24 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm outline-none focus:border-neutral-500"
              value={chapterCount}
              onChange={(e) => setChapterCount(Number(e.target.value))}
            />
          </div>
          <button
            onClick={handleStart}
            disabled={!prompt.trim() || !email.trim()}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Generate novel
          </button>
        </section>
      )}

      {phase === "generating" && (
        <section className="space-y-6 rounded-xl border border-neutral-800 bg-neutral-950 p-6">
          <div className="flex items-center gap-3">
            <div className="h-2 w-2 animate-pulse rounded-full bg-indigo-400" />
            <p className="text-sm text-neutral-300">
              Generating {novel?.title ? `"${novel.title}"` : "your novel"}…
            </p>
          </div>
          {novel && <AgentActivity activity={novel.agent_activity} />}
        </section>
      )}

      {phase === "workspace" && (
        <section className="space-y-8">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-semibold">{novel?.title || "Untitled Novel"}</h2>
            {novelId && (
              <a
                href={api.exportMarkdownUrl(novelId)}
                className="rounded-md border border-neutral-700 px-3 py-1.5 text-sm text-neutral-300 hover:border-neutral-500"
              >
                Download Markdown
              </a>
            )}
          </div>

          <ChapterList chapters={chapters} />

          <div className="rounded-xl border border-neutral-800 bg-neutral-950 p-5">
            <h3 className="mb-2 text-sm font-semibold text-neutral-300">
              Feedback (selective regeneration)
            </h3>
            <p className="mb-3 text-xs text-neutral-500">
              e.g. &ldquo;Chapter 2 feels flat, make the antagonist more menacing.&rdquo; Only
              the affected chapter(s) are regenerated.
            </p>
            <div className="flex gap-2">
              <input
                className="flex-1 rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm outline-none focus:border-neutral-500"
                value={feedbackText}
                onChange={(e) => setFeedbackText(e.target.value)}
                placeholder="What would you like to change?"
                disabled={submitting}
              />
              <button
                onClick={handleFeedback}
                disabled={submitting || !feedbackText.trim()}
                className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? "Applying…" : "Submit"}
              </button>
            </div>
          </div>
        </section>
      )}
    </main>
  );
}
