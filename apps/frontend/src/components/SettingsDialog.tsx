"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { approvals, providers, roles, type PreferenceResponse, type Preferences, type ProviderName } from "@/lib/preferences";

const names = { ollama: "Ollama (local)", openai: "OpenAI", anthropic: "Anthropic" };
const providerFields = [
  ["timeout", "Request timeout (seconds)", 5, 600, 1],
  ["context_window", "Ollama context window", 512, 262144, 1],
  ["max_output_tokens", "Maximum output tokens per request", 128, 32768, 1],
  ["temperature", "Temperature", 0, 1, 0.05],
  ["attempts", "Request attempts", 1, 5, 1],
  ["retry_wait_seconds", "Retry delay (seconds)", 0, 30, 0.5],
  ["max_model_requests", "Request budget per job", 1, 100000, 1],
  ["max_model_tokens", "Token budget per job", 1, 100000000, 1],
] as const;
const generationFields = [
  ["max_revision_iterations", "Revision attempts", 0, 8, 1],
  ["overall_threshold", "Overall quality target", 0, 10, 0.1],
  ["continuity_threshold", "Continuity quality target", 0, 10, 0.1],
  ["exact_overlap_words", "Originality match length (words)", 4, 30, 1],
  ["chunk_size", "Reference chunk size (characters)", 100, 5000, 1],
  ["chunk_overlap", "Reference chunk overlap (characters)", 0, 4999, 1],
] as const;

export function SettingsDialog({ settings, onSave, onClose }: {
  settings: PreferenceResponse;
  onSave: (settings: PreferenceResponse) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState(settings.values);
  const [section, setSection] = useState<"Models" | "Generation">("Models");
  const [models, setModels] = useState<Partial<Record<ProviderName, string[]>>>({});
  const [messages, setMessages] = useState<Partial<Record<ProviderName, string>>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [discovering, setDiscovering] = useState<ProviderName | null>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  function change<K extends keyof Preferences>(key: K, value: Preferences[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  const visibleProviders: readonly ProviderName[] = draft.mode === "hybrid" ? providers
    : draft.mode === "local" ? ["ollama"] : draft.mode === "openai" || draft.mode === "anthropic" ? [draft.mode] : [];

  async function discover(provider: ProviderName) {
    setDiscovering(provider);
    setMessages((current) => ({ ...current, [provider]: "" }));
    try {
      const result = await api.providerModels(provider);
      setModels((current) => ({ ...current, [provider]: result.models }));
      setMessages((current) => ({ ...current,
        [provider]: result.error || (result.models.length ? `Found ${result.models.length} model IDs.` : "No models found."),
      }));
    } catch (err) {
      setMessages((current) => ({ ...current, [provider]: String(err) }));
    } finally {
      setDiscovering(null);
    }
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      onSave(await api.savePreferences(draft));
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  function numberFields(fields: readonly (typeof providerFields[number] | typeof generationFields[number])[]) {
    return <div className="settings-fields">{fields.map(([key, label, min, max, step]) =>
      <label key={key}>{label}<input type="number" min={min} max={max} step={step}
        placeholder="Server default" value={draft[key] ?? ""}
        onChange={(event) => change(key, event.target.value === "" ? null : Number(event.target.value))} /></label>
    )}</div>;
  }

  return <dialog className="settings-dialog" ref={dialog} aria-labelledby="settings-title"
    onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <div className="section-heading">
      <h2 id="settings-title">Settings</h2>
      <button type="button" className="quiet" onClick={onClose}>Close settings</button>
    </div>
    <nav className="tabs" aria-label="Settings sections">
      {(["Models", "Generation"] as const).map((item) =>
        <button key={item} aria-current={item === section ? "page" : undefined}
          onClick={() => setSection(item)}>{item}</button>)}
    </nav>
    <form className="form-stack" onSubmit={(event) => { event.preventDefault(); void save(); }}>
      {section === "Models" && <>
        <label>Execution mode
          <select value={draft.mode} onChange={(event) => {
            const mode = event.target.value as Preferences["mode"];
            setDraft((current) => ({
              ...current, mode, routes: mode === "hybrid" && !current.routes.default
                ? { ...current.routes, default: { provider: "ollama", model: "" } } : current.routes,
            }));
          }}>
            <option value="server">Server default</option><option value="demo">Deterministic demo</option>
            <option value="local">Local · Ollama</option><option value="openai">Online · OpenAI</option>
            <option value="anthropic">Online · Anthropic</option><option value="hybrid">Hybrid · per-agent routing</option>
          </select>
        </label>
        {visibleProviders.map((provider) => <div className="form-stack" key={provider}>
          <label>{names[provider]} model<input list={`models-${provider}`} maxLength={200}
            value={draft.models[provider] ?? ""} placeholder={settings.providers[provider].model || "Enter a model ID"}
            onChange={(event) => change("models", { ...draft.models, [provider]: event.target.value })} /></label>
          <datalist id={`models-${provider}`}>{[...new Set([
            ...settings.providers[provider].choices, ...(models[provider] ?? []),
          ])].map((name) => <option value={name} key={name} />)}</datalist>
          {!settings.providers[provider].configured && <p className="muted">Add this provider’s API key on the server before running jobs.</p>}
          {settings.providers[provider].configured && <div className="top-actions">
            <button type="button" disabled={discovering !== null} onClick={() => void discover(provider)}>
              {provider === "ollama" ? "Find installed Ollama models" : `List ${names[provider]} models`}
            </button>
            {messages[provider] && <span role="status">{messages[provider]}</span>}
          </div>}
        </div>)}
        {draft.mode === "hybrid" && <fieldset className="routes"><legend>Agent routing</legend>
          {roles.map((role) => {
            const route = draft.routes[role];
            return <div className="settings-fields" key={role}>
              <label>{role} provider<select value={route?.provider ?? ""} onChange={(event) => {
                const provider = event.target.value as ProviderName | "";
                const routes = { ...draft.routes };
                if (!provider) delete routes[role];
                else routes[role] = { provider, model: "" };
                change("routes", routes);
              }}>
                {role !== "default" && <option value="">Use default route</option>}
                {providers.map((provider) => <option key={provider} value={provider}>{names[provider]}</option>)}
              </select></label>
              {route && <label>{role} model override<input maxLength={200} list={`models-${route.provider}`}
                placeholder="Use provider model" value={route.model}
                onChange={(event) => change("routes", { ...draft.routes, [role]: { ...route, model: event.target.value } })} /></label>}
            </div>;
          })}
        </fieldset>}
        <details><summary>Advanced model options</summary>{numberFields(providerFields)}</details>
      </>}
      {section === "Generation" && <>
        <div className="settings-fields">
          <label>Default chapters<input type="number" required min={1} max={100} value={draft.chapter_count}
            onChange={(event) => change("chapter_count", Number(event.target.value))} /></label>
          <label>Default scenes per chapter<input type="number" required min={1} max={12} value={draft.scenes_per_chapter}
            onChange={(event) => change("scenes_per_chapter", Number(event.target.value))} /></label>
          <label>Default target words<input type="number" required min={1} max={500000} value={draft.target_word_count}
            onChange={(event) => change("target_word_count", Number(event.target.value))} /></label>
        </div>
        <fieldset><legend>Default review checkpoints</legend>
          {approvals.map((stage) => <label className="check" key={stage}>
            <input type="checkbox" checked={draft.approvals.includes(stage)} onChange={(event) =>
              change("approvals", event.target.checked ? [...draft.approvals, stage] : draft.approvals.filter((item) => item !== stage))} />{stage}
          </label>)}
        </fieldset>
        <label className="check"><input type="checkbox" checked={draft.demo_revision}
          onChange={(event) => change("demo_revision", event.target.checked)} />Exercise the demo revision loop</label>
        <label className="check"><input type="checkbox" checked={draft.web_research && settings.web_research_available}
          disabled={!settings.web_research_available} onChange={(event) => change("web_research", event.target.checked)} />Allow external web research</label>
        {!settings.web_research_available && <p className="muted">External research is disabled on the server.</p>}
        <label>When a scene misses its quality target<select value={draft.quality_gate}
          onChange={(event) => change("quality_gate", event.target.value as Preferences["quality_gate"])}>
          <option value="pause">Pause and ask me</option><option value="flag">Keep the best draft and flag it</option>
        </select></label>
        {numberFields(generationFields)}
        <details>
          <summary>Manuscript defaults</summary>
          <div className="form-stack">
            <label>Default export format<select value={draft.export_format}
              onChange={(event) => change("export_format", event.target.value as Preferences["export_format"])}>
              {(["markdown", "txt", "docx", "pdf", "epub"] as const).map((value) => <option key={value} value={value}>{value.toUpperCase()}</option>)}
            </select></label>
            <label className="check"><input type="checkbox" checked={draft.autosave}
              onChange={(event) => change("autosave", event.target.checked)} />Autosave scenes by default</label>
          </div>
        </details>
      </>}
      {error && <p role="alert" className="alert">{error}</p>}
      <footer className="section-heading">
        <small className="muted">Model settings apply to new jobs. Server credentials and infrastructure stay in the deployment configuration.</small>
        <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save settings"}</button>
      </footer>
    </form>
  </dialog>;
}
