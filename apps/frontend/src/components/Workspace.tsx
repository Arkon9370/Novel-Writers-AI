"use client";

import { useCallback, useEffect, useState } from "react";
import { StoryBibleEditor } from "./StoryBibleEditor";
import type { Preferences } from "@/lib/preferences";
import { AgentActivity } from "./AgentActivity";
import { ChapterList } from "./ChapterList";
import { api, type Chapter, type JobAction, type JobStatus, type NovelDetail, type Reference,
  type Scene, type StoryBible, type Version } from "@/lib/api";

type Tab = "Manuscript" | "Outline" | "Story Bible" | "References" | "Agent activity";
const tabs: Tab[] = ["Manuscript", "Outline", "Story Bible", "References", "Agent activity"];

function VersionDifference({ previous, current }: { previous: string; current: string }) {
  const before = previous.split("\n");
  const after = current.split("\n");
  let start = 0;
  while (start < Math.min(before.length, after.length) && before[start] === after[start]) start++;
  let tail = 0;
  while (tail < Math.min(before.length, after.length) - start
    && before[before.length - 1 - tail] === after[after.length - 1 - tail]) tail++;
  return <div className="version-diff" aria-label="Changes from this version to the current scene">
    <del>{before.slice(start, before.length - tail).join("\n")}</del>
    <ins>{after.slice(start, after.length - tail).join("\n")}</ins>
  </div>;
}

const readable = (value: string) => value.replaceAll("_", " ");

function QualityReview({ job, busy, onDecide }: {
  job: JobStatus;
  busy: boolean;
  onDecide: (action: "approve" | "revise" | "reject", note?: string) => void;
}) {
  const [note, setNote] = useState("");
  const { scores = {}, targets = {}, findings = [] } = job.detail;
  return <div className="quality-review">
    <p>Chapter {job.detail.chapter}, scene {job.detail.scene} still misses its target after the last revision.
      The strongest draft is saved in the manuscript.</p>
    <p className="top-actions">{Object.entries(targets).map(([name, target]) =>
      <span key={name} className={(scores[name] ?? 0) < target ? "flag" : "muted"}>
        {readable(name)} {scores[name]}/10, target {target}</span>)}</p>
    {findings.length > 0 && <ul>{findings.map((finding, index) => <li key={index}>
      <strong>{finding.severity}</strong> · {finding.description}
      {finding.suggested_fix && <span className="muted"> {finding.suggested_fix}</span>}
    </li>)}</ul>}
    <label>Instructions for another revision (optional)<textarea rows={2} maxLength={2000} value={note}
      onChange={(event) => setNote(event.target.value)} /></label>
    <div className="top-actions">
      <button disabled={busy} onClick={() => onDecide("approve")}>Accept this draft</button>
      <button disabled={busy} onClick={() => onDecide("revise", note.trim())}>Revise again</button>
      <button className="quiet" disabled={busy} onClick={() => onDecide("reject")}>End job</button>
    </div>
  </div>;
}

export function Workspace({ id, preferences, onUnsavedChange }: {
  id: string;
  preferences?: Preferences;
  onUnsavedChange: (unsaved: boolean) => void;
}) {
  const [novel, setNovel] = useState<NovelDetail | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [tab, setTab] = useState<Tab>("Manuscript");
  const [scene, setScene] = useState<Scene | null>(null);
  const [draft, setDraft] = useState("");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [versions, setVersions] = useState<Version[]>([]);
  const [reference, setReference] = useState<Reference[]>([]);
  const [bible, setBible] = useState<StoryBible | null>(null);
  const [hits, setHits] = useState<{ filename: string; excerpt: string }[] | null>(null);
  const [autosaveOverride, setAutosave] = useState<boolean | null>(null);
  const autosave = autosaveOverride ?? preferences?.autosave ?? true;
  const [saving, setSaving] = useState(false);
  const [failedDraft, setFailedDraft] = useState("");
  const [formatOverride, setFormat] = useState<string | null>(null);
  const format = formatOverride ?? preferences?.export_format ?? "markdown";
  const isDirty = scene !== null && draft !== scene.prose;
  const editable = novel?.status === "done" && !novel.active_job;
  const running = job?.status === "queued" || job?.status === "running";

  useEffect(() => {
    onUnsavedChange(isDirty);
    if (!isDirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      onUnsavedChange(false);
    };
  }, [isDirty, onUnsavedChange]);

  const refresh = useCallback(async () => {
    const [detail, content] = await Promise.all([api.novel(id), api.chapters(id)]);
    setNovel(detail);
    setChapters(content.chapters);
    return detail;
  }, [id]);

  useEffect(() => {
    void Promise.resolve().then(refresh).then((detail) => setJob(detail.active_job ?? detail.failed_job)).catch((err) => setError(String(err)));
  }, [refresh]);

  const runningJob = running ? job.id : undefined;
  useEffect(() => {
    if (!runningJob) return;
    const controller = new AbortController();
    async function read() {
      const response = await api.events(runningJob!, controller.signal);
      const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader();
      if (!reader) throw new Error("Live activity is unavailable.");
      let buffer = "";
      while (!controller.signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        const messages = buffer.split("\n\n");
        buffer = messages.pop() ?? "";
        const event = messages.filter((message) => message.startsWith("data: ")).pop();
        if (event && !controller.signal.aborted) {
          const update = JSON.parse(event.slice(6)) as JobStatus;
          setJob(update);
          const state = await refresh();
          if (!state.active_job && update.status === "completed") {
            if (update.kind === "continuity") {
              setBible(await api.storyBible(id));
              setNotice("Continuity review completed.");
            } else setNotice("Generation saved.");
          }
        }
      }
    }
    void read().catch((err) => {
      if (!controller.signal.aborted) setError(String(err));
    });
    return () => controller.abort();
  }, [runningJob, refresh, id]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      return true;
    } catch (err) {
      setError(String(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  const save = useCallback(async (current: Scene, prose: string) => {
    setSaving(true);
    setError("");
    try {
      const updated = await api.save(id, current, prose);
      setScene(updated);
      setVersions([]);
      setChapters((items) => items.map((item) => ({
        ...item, scenes: item.scenes.map((entry) => entry.id === updated.id ? updated : entry),
      })));
      setFailedDraft("");
      setNotice("Scene saved.");
    } catch (err) {
      setFailedDraft(prose);
      setError(String(err));
    } finally {
      setSaving(false);
    }
  }, [id]);

  useEffect(() => {
    if (!autosave || !editable || !scene || !isDirty || busy || saving || !draft.trim() || draft === failedDraft) return;
    const timer = setTimeout(() => void save(scene, draft), 1600);
    return () => clearTimeout(timer);
  }, [autosave, editable, scene, isDirty, busy, saving, draft, failedDraft, save]);

  function select(next: Scene) {
    if (saving) return;
    if (isDirty && !window.confirm("Discard your unsaved edits?")) return;
    setScene(next);
    setDraft(next.prose);
    setVersions([]);
    setNotice("");
  }

  function openTab(next: Tab) {
    setTab(next);
    if (next === "Story Bible") void run(async () => setBible(await api.storyBible(id)));
    if (next === "References") void run(async () => setReference((await api.documents(id)).documents));
  }

  function control(action: JobAction, note?: string) {
    if (!job) return;
    if ((action === "cancel" || action === "reject") && !window.confirm("End this generation job?")) return;
    void run(async () => {
      setJob(await api.control(job.id, action, job.detail.approval_id, note));
      await refresh();
    });
  }

  if (!novel) return <main className="library">{error ? <p role="alert">{error}</p> : "Opening manuscript…"}</main>;
  const chapter = chapters.find((item) => item.scenes.some((entry) => entry.id === scene?.id));
  const qualityReview = job?.status === "waiting_for_approval" && job.detail.stage === "quality";
  const emptyManuscript = job?.status === "failed" ? "Generation failed before the first scene was saved."
    : novel.status === "cancelled" ? "Generation was cancelled before the first scene was saved."
      : "Waiting for the first scene.";
  const chapterReview = job?.detail.stage === "chapter";
  const requirementsReview = job?.status === "waiting_for_approval" && job.detail.stage === "requirements";
  const planReview = job?.status === "waiting_for_approval" && job.detail.stage === "planning";

  function saveReview(stage: "specification" | "outline", values: Record<string, string | number>) {
    const approvalId = job?.detail.approval_id;
    if (approvalId) void run(async () => {
      await api.saveReview(id, stage, approvalId, values);
      await refresh();
      setNotice("Review edits saved.");
    });
  }
  return (
    <main className="workspace">
      <header className="novel-heading">
        <div><p className="muted">{novel.specification?.genre || "Novel project"}</p><h1>{novel.title || "Untitled novel"}</h1></div>
        <div className="top-actions">
          <select aria-label="Export format" value={format} onChange={(event) => setFormat(event.target.value)}>
            {["markdown", "txt", "docx", "pdf", "epub"].map((item) => <option key={item} value={item}>{item.toUpperCase()}</option>)}
          </select>
          <button className="primary" disabled={!chapters.length || busy}
            onClick={() => void run(() => api.download(id, format))}>Export</button>
        </div>
      </header>
      {error && <p role="alert" className="alert">{error}</p>}
      {notice && <p role="status" className="notice">{notice}</p>}
      {job && <section className={job.status === "failed" ? "job failed" : "job"} aria-live="polite">
        <div>
          <strong>{job.status.replaceAll("_", " ")}</strong>
          {job.detail.agent && <span> · {job.detail.agent.replaceAll("_", " ")}</span>}
          {job.detail.stage && <span> · {job.detail.stage}{job.detail.chapter && !qualityReview ? ` ${job.detail.chapter}` : ""}</span>}
          {job.detail.error && <span> · {job.detail.error}</span>}
          {qualityReview && <QualityReview key={job.detail.approval_id} job={job} busy={busy} onDecide={control} />}
          {job.status === "failed" && job.kind === "generation" &&
            <p>Retry continues from the last saved step and uses your current model settings.</p>}
          {job.status === "waiting_for_approval" && !qualityReview && <p>
            {chapterReview ? "Review the latest chapter in the manuscript." : novel.outline.premise || "Review the generated requirements in Outline."}
          </p>}
        </div>
        <div className="top-actions">
          {job.status === "failed" && job.kind === "generation" &&
            <button className="primary" disabled={busy} onClick={() => control("retry")}>Retry</button>}
          {job.status === "waiting_for_approval" && !qualityReview && <>
            <button disabled={busy} onClick={() => control("approve")}>Approve</button>
            <button className="quiet" disabled={busy} onClick={() => control("reject")}>Reject</button>
          </>}
          {running && job.kind === "generation" && <button disabled={busy} onClick={() => control("pause")}>Pause</button>}
          {job.status === "paused" && <button disabled={busy} onClick={() => control("resume")}>Resume</button>}
          {(job.status === "paused" || (running && job.kind === "generation")) &&
            <button className="quiet" disabled={busy} onClick={() => control("cancel")}>Cancel</button>}
        </div>
      </section>}
      <nav aria-label="Workspace" className="tabs">
        {tabs.map((item) => <button key={item} aria-current={tab === item ? "page" : undefined}
          onClick={() => openTab(item)}>{item}</button>)}
      </nav>
      <div className="desk">
        <aside className="chapter-nav">
          <h2>Chapters</h2>
          <ChapterList chapters={chapters} active={scene?.id} onSelect={(entry) => {
            select(entry);
            setTab("Manuscript");
          }} />
        </aside>
        <section className="desk-document">
          {tab === "Manuscript" && (scene ? (
            <div className="form-stack">
              <div className="section-heading">
                <div><p className="muted">Chapter {chapter?.number} · Scene {scene.number}</p><h2>{chapter?.title}</h2></div>
                {editable && <div className="top-actions">
                  <label className="check"><input type="checkbox" checked={autosave}
                    onChange={(event) => setAutosave(event.target.checked)} /> Autosave</label>
                  <button className="primary" disabled={!isDirty || !draft.trim() || busy || saving}
                    onClick={() => void save(scene, draft)}>{saving ? "Saving…" : "Save scene"}</button>
                </div>}
              </div>
              <textarea className="prose-editor" aria-label="Scene prose" value={draft}
                readOnly={!editable} onChange={(event) => setDraft(event.target.value)} />
              <p className="muted">{draft.trim().split(/\s+/).filter(Boolean).length} words · Version {scene.version}
                {isDirty ? " · Unsaved changes" : ""}
                {scene.quality_overall > 0 ? ` · AI quality estimate ${scene.quality_overall}/10` : ""}
                {scene.quality_status === "needs_attention" && <span className="flag">Below the quality target</span>}
                {scene.quality_status === "accepted" && " · Accepted below the target"}</p>
              <button className="quiet" onClick={() => void run(async () => setVersions((await api.versions(id, scene)).versions))}>Version history</button>
              {versions.map((version) => (
                <details key={version.version}><summary>Version {version.version} · {version.source}</summary>
                  {version.version === scene.version ? <p className="prose-preview">{version.prose}</p>
                    : <VersionDifference previous={version.prose} current={scene.prose} />}
                  {editable && version.version !== scene.version && <button disabled={busy || isDirty || saving}
                    onClick={() => void run(async () => {
                      const restored = await api.restore(id, scene, version.version);
                      setScene(restored);
                      setDraft(restored.prose);
                      setVersions([]);
                      await refresh();
                      setNotice("Version restored.");
                    })}>Restore as a new version</button>}
                </details>
              ))}
              {editable && <form className="form-stack" onSubmit={(event) => {
                event.preventDefault();
                void run(async () => {
                  const result = await api.feedback(id, feedback, scene);
                  setFeedback("");
                  setJob({ id: result.job_id, kind: "feedback", status: "queued", detail: {} });
                  setScene(null);
                  await refresh();
                });
              }}>
                <label>Scene revision request<textarea rows={3} value={feedback} required maxLength={20000}
                  onChange={(event) => setFeedback(event.target.value)} /></label>
                <button disabled={busy || isDirty || saving || !feedback.trim()}>Regenerate this scene</button>
              </form>}
            </div>
          ) : <p className="muted empty">{chapters.length ? "Choose a scene to read or edit." : emptyManuscript}</p>)}
          {tab === "Outline" && <div className="form-stack">
            <h2>Outline</h2>
            {requirementsReview && <form className="form-stack" onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              saveReview("specification", { title: String(data.get("title")), genre: String(data.get("genre")),
                chapter_count: Number(data.get("chapters")), writing_language: String(data.get("language")) });
            }}>
              <label>Title<input name="title" defaultValue={novel.specification.title} required maxLength={200} /></label>
              <label>Genre<input name="genre" defaultValue={novel.specification.genre} required maxLength={200} /></label>
              <label>Chapters<input name="chapters" defaultValue={novel.specification.chapter_count} type="number"
                min={1} max={100} required /></label>
              <label>Writing language<input name="language" defaultValue={novel.specification.writing_language}
                required maxLength={200} /></label>
              <button disabled={busy}>Save requirements</button>
            </form>}
            {planReview ? <form className="form-stack" onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              saveReview("outline", { premise: String(data.get("premise")) });
            }}>
              <label>Premise<textarea name="premise" defaultValue={novel.outline.premise} required maxLength={20000} /></label>
              <button disabled={busy}>Save outline edits</button>
            </form> : <p>{novel.outline.premise || "The outline has not been generated."}</p>}
            {novel.outline.chapters?.map((item) => <article key={item.number}>
              <h3>{item.number}. {item.title}</h3><p>{item.objective}</p>
            </article>)}
          </div>}
          {tab === "Story Bible" && (bible ? <StoryBibleEditor bible={bible} editable={Boolean(editable || planReview)}
            canReview={Boolean(editable)} busy={busy}
            saveWorld={(world) => run(async () => {
              setBible(await api.saveWorld(id, world));
              setNotice("World saved.");
            })}
            saveCharacter={(character) => run(async () => {
              setBible(await api.saveCharacter(id, character));
              setNotice("Character saved.");
            })}
            review={() => void run(async () => {
              const queued = await api.recheckContinuity(id);
              setJob({ id: queued.job_id, kind: "continuity", status: "queued", detail: {} });
              await refresh();
            })} /> : <p>Loading story records…</p>)}
          {tab === "References" && <div className="form-stack">
            <h2>Reference library</h2>
            <form className="form-stack" onSubmit={(event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const file = new FormData(form).get("file");
              if (!(file instanceof File) || !file.size) return;
              void run(async () => {
                await api.upload(id, file);
                setReference((await api.documents(id)).documents);
                form.reset();
                setNotice("Reference indexed.");
              });
            }}>
              <label>Upload TXT, Markdown, PDF, DOCX or EPUB<input name="file" type="file"
                accept=".txt,.md,.pdf,.docx,.epub" required /></label>
              <button disabled={busy}>Upload reference</button>
            </form>
            {reference.map((item) => <div className="section-heading" key={item.id}>
              <p>{item.filename} · {item.chunks} indexed chunks</p>
              <div className="top-actions">
                <button disabled={busy} onClick={() => void run(async () => {
                  await api.reindex(id, item);
                  setReference((await api.documents(id)).documents);
                  setNotice("Reference reindexed.");
                })}>Reindex</button>
                <button disabled={busy} onClick={() => {
                  if (window.confirm(`Delete ${item.filename} and its indexed chunks?`)) void run(async () => {
                    await api.deleteDocument(id, item);
                    setReference((await api.documents(id)).documents);
                    setHits(null);
                  });
                }}>Delete reference</button>
              </div>
            </div>)}
            <form className="form-stack" onSubmit={(event) => {
              event.preventDefault();
              const query = String(new FormData(event.currentTarget).get("query"));
              void run(async () => setHits((await api.search(id, query)).results));
            }}>
              <label>Search references<input name="query" required maxLength={1000} /></label>
              <button disabled={busy}>Search</button>
            </form>
            {hits?.length === 0 && <p>Nothing matched this search.</p>}
            {hits?.map((item, index) => <article key={index}><strong>{item.filename}</strong><p>{item.excerpt}</p></article>)}
          </div>}
          {tab === "Agent activity" && <><h2>Agent activity</h2><AgentActivity activity={novel.agent_activity} /></>}
        </section>
      </div>
    </main>
  );
}
