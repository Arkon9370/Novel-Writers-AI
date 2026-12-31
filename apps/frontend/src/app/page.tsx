"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Project } from "@/lib/api";
import { Workspace } from "@/components/Workspace";
import { SettingsDialog } from "@/components/SettingsDialog";
import type { PreferenceResponse } from "@/lib/preferences";

export default function Home() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [novelId, setNovelId] = useState<string | null>(null);
  const [mode, setMode] = useState("");
  const [auth, setAuth] = useState(false);
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");
  const [preferences, setPreferences] = useState<PreferenceResponse | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [themeSaving, setThemeSaving] = useState(false);
  const settingsButton = useRef<HTMLButtonElement>(null);
  const unsavedEdits = useRef(false);

  const applyPreferences = useCallback((response: PreferenceResponse) => {
    setPreferences(response);
    setMode(response.effective_mode);
    document.documentElement.classList.toggle("dark", response.values.theme === "dark");
  }, []);

  function closeSettings() {
    setSettingsOpen(false);
    requestAnimationFrame(() => settingsButton.current?.focus());
  }

  async function toggleTheme() {
    if (!preferences || themeSaving) return;
    const previous = preferences;
    const theme = previous.values.theme === "dark" ? "light" : "dark";
    const next: PreferenceResponse = { ...previous, values: { ...previous.values, theme } };
    setThemeSaving(true);
    applyPreferences(next);
    try {
      applyPreferences(await api.savePreferences(next.values));
    } catch (err) {
      applyPreferences(previous);
      setError(String(err));
    } finally {
      setThemeSaving(false);
    }
  }

  const reload = useCallback(async () => {
    const [result, settings] = await Promise.all([api.projects(), api.preferences()]);
    setProjects(result.projects);
    applyPreferences(settings);
  }, [applyPreferences]);

  useEffect(() => {
    async function open() {
      try {
        const settings = await api.settings();
        setMode(settings.mode);
        setAuth(settings.authenticated);
        if (!settings.authenticated || sessionStorage.getItem("novel-access-token")) {
          await reload();
          setNovelId(new URL(location.href).searchParams.get("novel"));
        }
      } catch (err) {
        setError(String(err));
      }
    }
    void open();
  }, [reload]);

  const trackEdits = useCallback((unsaved: boolean) => { unsavedEdits.current = unsaved; }, []);
  const mayLeave = () => !unsavedEdits.current || window.confirm("Discard your unsaved edits?");

  function select(id: string | null) {
    setNovelId(id);
    const url = new URL(location.href);
    if (id) url.searchParams.set("novel", id);
    else url.searchParams.delete("novel");
    history.replaceState(null, "", url);
  }

  async function create(form: FormData) {
    setError("");
    setBusy(true);
    try {
      const name = String(form.get("title")).trim();
      const project = await api.createProject(name);
      const result = await api.startNovel(project.project_id, {
        title: name, prompt: String(form.get("prompt")), genre: String(form.get("genre")),
        chapter_count: Number(form.get("chapters")), scenes_per_chapter: Number(form.get("scenes")),
        target_word_count: Number(form.get("words")), approvals: form.getAll("approval").map(String),
        demo_revision: form.get("demo_revision") === "on",
      });
      setCreating(false);
      select(result.novel_id);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const dark = preferences?.values.theme === "dark";
  const themeAction = dark ? "Switch to light theme" : "Switch to dark theme";

  return (
    <>
      <header className="topbar">
        <button className="wordmark" onClick={() => {
          if (!mayLeave()) return;
          select(null);
          setCreating(false);
          void reload().catch((err) => setError(String(err)));
        }}>Novel Writers</button>
        <div className="top-actions">
          {mode && <span className="mode">{mode === "demo" ? "Deterministic demo" : mode}</span>}
          {preferences && <>
            <button className="quiet" ref={settingsButton} aria-haspopup="dialog" disabled={themeSaving}
              onClick={() => setSettingsOpen(true)}>Settings</button>
            <button className="quiet theme-toggle" type="button" title={themeAction} aria-label={themeAction}
              disabled={themeSaving} onClick={() => void toggleTheme()}>
              <span aria-hidden="true">{dark ? "☀" : "☾"}</span>
            </button>
          </>}
          {auth && projects && <button className="quiet" onClick={() => {
            if (!mayLeave()) return;
            sessionStorage.removeItem("novel-access-token");
            select(null);
            setProjects(null);
            setPreferences(null);
            setSettingsOpen(false);
          }}>Sign out</button>}
        </div>
      </header>
      {settingsOpen && preferences && <SettingsDialog settings={preferences} onClose={closeSettings}
        onSave={(settings) => { applyPreferences(settings); closeSettings(); }} />}
      {error && <p className="alert" role="alert">{error}</p>}
      {auth && projects === null ? (
        <main className="library narrow">
          <h1>Open your workspace</h1>
          <form className="form-stack" onSubmit={(event) => {
            event.preventDefault();
            sessionStorage.setItem("novel-access-token", token.trim());
            setError("");
            void reload().catch((err) => setError(String(err)));
          }}>
            <label>Workspace access token<input type="password" value={token} required
              onChange={(event) => setToken(event.target.value)} /></label>
            <button className="primary">Sign in</button>
          </form>
        </main>
      ) : novelId ? (
        <Workspace key={novelId} id={novelId} preferences={preferences?.values} onUnsavedChange={trackEdits} />
      ) : (
        <main className="library">
          <div className="section-heading">
            <h1>{creating ? "Start a novel" : "Your manuscripts"}</h1>
            <button className={creating ? "quiet" : "primary"} onClick={() => setCreating(!creating)}>
              {creating ? "Back to projects" : "New novel"}
            </button>
          </div>
          {creating ? (
            <form className="form-stack creation" onSubmit={(event) => {
              event.preventDefault();
              void create(new FormData(event.currentTarget));
            }}>
              <label>Title<input name="title" required maxLength={200} placeholder="The City of Forgotten Memories" /></label>
              <label>Genre<input name="genre" required maxLength={200} defaultValue="Mystery / Science Fiction" /></label>
              <label>Premise<textarea name="prompt" rows={5} required maxLength={20000}
                placeholder="A young archivist discovers that an entire city’s memories have been altered." /></label>
              <div className="three-fields">
                <label>Chapters<input name="chapters" type="number" min={1} max={100} defaultValue={preferences?.values.chapter_count ?? 3} required /></label>
                <label>Scenes per chapter<input name="scenes" type="number" min={1} max={12} defaultValue={preferences?.values.scenes_per_chapter ?? 2} required /></label>
                <label>Target words<input name="words" type="number" min={1} max={500000} defaultValue={preferences?.values.target_word_count ?? 1200} required /></label>
              </div>
              <fieldset><legend>Review checkpoints</legend>
                {["requirements", "planning", "chapter", "final"].map((stage) => (
                  <label className="check" key={stage}><input type="checkbox" name="approval" value={stage}
                    defaultChecked={(preferences?.values.approvals ?? ["planning", "chapter"]).includes(stage)} />{stage}</label>
                ))}
              </fieldset>
              {mode === "demo" && <label className="check">
                <input type="checkbox" name="demo_revision" defaultChecked={preferences?.values.demo_revision ?? true} /> Exercise the demo revision loop
              </label>}
              <button className="primary" disabled={busy}>{busy ? "Creating…" : "Generate plan"}</button>
            </form>
          ) : (
            <>
              <label className="search-label">Find a project<input type="search" placeholder="Search by title or status"
                value={query} onChange={(event) => setQuery(event.target.value)} /></label>
              {projects === null && <p>Loading projects…</p>}
              {projects?.length === 0 && <p className="muted empty">Create a novel to build its outline and manuscript.</p>}
              <div className="project-grid">
                {projects?.filter((project) => [project.name, ...project.novels.flatMap((n) => [n.title, n.status])]
                  .some((value) => value.toLowerCase().includes(query.toLowerCase()))).map((project) => (
                  <article key={project.project_id} className="project">
                    <h2>{project.name}</h2>
                    {project.novels.map((novel) => (
                      <button className="project-link" key={novel.id} onClick={() => select(novel.id)}>
                        <span>{novel.title || "Open novel"}</span><small>{novel.status.replaceAll("_", " ")}</small>
                      </button>
                    ))}
                    <button className="quiet" onClick={() => {
                      const name = window.prompt("Project name", project.name)?.trim();
                      if (name) void api.renameProject(project.project_id, name).then(reload).catch((err) => setError(String(err)));
                    }}>Rename project</button>
                    <button className="quiet" onClick={() => {
                      if (window.confirm(`Permanently delete ${project.name} and its manuscripts?`)) {
                        void api.deleteProject(project.project_id).then(reload).catch((err) => setError(String(err)));
                      }
                    }}>Delete project</button>
                  </article>
                ))}
              </div>
            </>
          )}
        </main>
      )}
    </>
  );
}
