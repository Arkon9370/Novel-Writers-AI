"use client";

import { useState } from "react";
import type { Character, StoryBible, World } from "@/lib/api";

type Entry = { id: number; name: string; description: string };

function Entries({ label, entries, onChange }: {
  label: string;
  entries: Entry[];
  onChange: (rows: Entry[]) => void;
}) {
  return <fieldset className="bible-entries">
    <legend>{label}</legend>
    {entries.map((entry) => <div key={entry.id} className="bible-entry">
      <label>Name<input value={entry.name} required maxLength={200} onChange={(event) =>
        onChange(entries.map((row) => row.id === entry.id ? { ...row, name: event.target.value } : row))} /></label>
      <label>Description<textarea value={entry.description} required rows={2} onChange={(event) =>
        onChange(entries.map((row) => row.id === entry.id ? { ...row, description: event.target.value } : row))} /></label>
      <button type="button" className="quiet" onClick={() => onChange(entries.filter((row) => row.id !== entry.id))}
        aria-label={entry.name ? `Remove ${entry.name}` : "Remove entry"}>Remove</button>
    </div>)}
    <button type="button" onClick={() => onChange([...entries, {
      id: Math.max(0, ...entries.map((row) => row.id)) + 1, name: "", description: "",
    }])}>Add entry</button>
  </fieldset>;
}

const rows = (entries: Record<string, string>): Entry[] =>
  Object.entries(entries).map(([name, description], id) => ({ id, name, description }));
const lines = (value: string) => value.split("\n").map((item) => item.trim()).filter(Boolean);

function values(entries: Entry[]) {
  const keys = entries.map((item) => item.name.trim());
  if (keys.some((key) => !key) || new Set(keys).size !== keys.length) {
    throw new Error("Every entry in a list needs a distinct name.");
  }
  return Object.fromEntries(entries.map((entry) => [entry.name.trim(), entry.description.trim()]));
}

function WorldEditor({ bible, save, cancel, busy }: {
  bible: StoryBible; save: (world: World) => void; cancel: () => void; busy: boolean;
}) {
  const [rules, setRules] = useState(() => rows(bible.world_rules));
  const [locations, setLocations] = useState(() => rows(bible.locations));
  const [factions, setFactions] = useState(() => rows(bible.factions));
  const [history, setHistory] = useState(() => (bible.world_history ?? []).join("\n"));
  const [error, setError] = useState("");

  return <form className="form-stack bible-edit" onSubmit={(event) => {
    event.preventDefault();
    try {
      save({ rules: values(rules), locations: values(locations), factions: values(factions), history: lines(history) });
    } catch (err) {
      setError(String(err));
    }
  }}>
    <h3>Edit world</h3>
    <Entries label="World rules" entries={rules} onChange={setRules} />
    <Entries label="Locations" entries={locations} onChange={setLocations} />
    <Entries label="Factions" entries={factions} onChange={setFactions} />
    <label>History (one event per line)<textarea value={history} rows={4} onChange={(event) => setHistory(event.target.value)} /></label>
    {error && <p className="alert" role="alert">{error}</p>}
    <div className="top-actions"><button className="primary" disabled={busy}>Save world</button>
      <button type="button" className="quiet" onClick={cancel}>Cancel</button></div>
  </form>;
}

const details = [
  ["appearance", "Appearance"], ["personality", "Personality"], ["background", "Background"],
  ["character_arc", "Character arc"], ["internal_conflict", "Internal conflict"], ["external_conflict", "External conflict"],
  ["current_state", "Starting state"], ["current_location", "Starting location"],
] as const;
const lists = [
  ["goals", "Goals"], ["motivations", "Motivations"], ["fears", "Fears"], ["flaws", "Flaws"],
  ["strengths", "Strengths"], ["known_facts", "Known facts"],
] as const;

function CharacterEditor({ character, save, cancel, busy }: {
  character: Character; save: (character: Character) => void; cancel: () => void; busy: boolean;
}) {
  const [relationships, setRelationships] = useState(() => rows(character.relationships));
  const [error, setError] = useState("");
  return <form className="form-stack bible-edit" onSubmit={(event) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    try {
      const updated = { ...character, relationships: values(relationships) };
      for (const key of ["name", "role", "age"] as const) updated[key] = String(fields.get(key) ?? "").trim();
      for (const [key] of details) updated[key] = String(fields.get(key) ?? "").trim();
      for (const [key] of lists) updated[key] = lines(String(fields.get(key) ?? ""));
      save(updated);
    } catch (err) {
      setError(String(err));
    }
  }}>
    <h3>Edit {character.name}</h3>
    <div className="settings-fields">
      <label>Name<input name="name" defaultValue={character.name} maxLength={200} required /></label>
      <label>Role<input name="role" defaultValue={character.role} maxLength={200} required /></label>
      <label>Age<input name="age" defaultValue={character.age ?? ""} maxLength={100} /></label>
    </div>
    <div className="settings-fields">
      {details.map(([key, label]) => <label key={key}>{label}
        <textarea name={key} defaultValue={character[key] ?? ""} rows={2} /></label>)}
      {lists.map(([key, label]) => <label key={key}>{label} (one per line)
        <textarea name={key} defaultValue={character[key].join("\n")} rows={2} /></label>)}
    </div>
    <Entries label="Relationships" entries={relationships} onChange={setRelationships} />
    {error && <p className="alert" role="alert">{error}</p>}
    <div className="top-actions"><button className="primary" disabled={busy}>Save character</button>
      <button type="button" className="quiet" onClick={cancel}>Cancel</button></div>
  </form>;
}

export function StoryBibleEditor({ bible, editable, canReview, busy, saveWorld, saveCharacter, review }: {
  bible: StoryBible; editable: boolean; canReview: boolean; busy: boolean;
  saveWorld: (world: World) => Promise<boolean>; saveCharacter: (character: Character) => Promise<boolean>;
  review: () => void;
}) {
  const [editingWorld, setEditingWorld] = useState(false);
  const [characterId, setCharacterId] = useState<string | null>(null);
  const character = Object.values(bible.character_profiles).find((item) => item.id === characterId);
  const pending = Object.entries(bible.continuity).filter(([, item]) => item.status !== "current");
  return <div className="form-stack">
    <h2>Story Bible</h2>
    {pending.length > 0 && <section className="continuity-review">
      <div className="section-heading"><h3>Continuity review</h3>
        <button disabled={!canReview || busy} onClick={review}>Recheck continuity</button></div>
      <p>{pending.length} {pending.length === 1 ? "scene needs" : "scenes need"} review. Rechecking rebuilds story facts from saved prose.</p>
      <ul>{pending.map(([position, entry]) => <li key={position}>
        Scene {position} · {entry.status === "conflict" ? "Conflict found" : "Needs review"}
        {entry.findings.map((finding, index) => <p key={index}>{finding.description} {finding.evidence} {finding.suggested_fix}</p>)}
      </li>)}</ul>
    </section>}
    <h3>Characters</h3>
    {Object.values(bible.characters).map((item) => <article key={item.id}>
      <div className="section-heading"><span><strong>{item.name}</strong> · {item.role}</span>
        {editable && <button className="quiet" onClick={() => setCharacterId(item.id)}>Edit {item.name}</button>}</div>
      <p>{item.personality} {item.background}</p>
      {item.current_state && <p className="muted">Current state · {item.current_state}</p>}
    </article>)}
    {editable && character && <CharacterEditor key={character.id} character={character} busy={busy}
      cancel={() => setCharacterId(null)} save={(updated) => {
        void saveCharacter(updated).then((ok) => { if (ok) setCharacterId(null); });
      }} />}
    <div className="section-heading"><h3>World</h3>
      {editable && !editingWorld && <button onClick={() => setEditingWorld(true)}>Edit world</button>}</div>
    {editable && editingWorld ? <WorldEditor bible={bible} busy={busy} cancel={() => setEditingWorld(false)}
      save={(world) => { void saveWorld(world).then((ok) => { if (ok) setEditingWorld(false); }); }} />
      : <>
        {([["Locations", bible.locations], ["World rules", bible.world_rules], ["Factions", bible.factions]] as const)
          .map(([label, entries]) => <div key={label}><h4>{label}</h4>
            {Object.entries(entries).map(([name, value]) => <p key={name}><strong>{name}</strong> · {value}</p>)}
          </div>)}
        {(bible.world_history?.length ?? 0) > 0 && <div><h4>History</h4>
          {bible.world_history?.map((item, index) => <p key={index}>{item}</p>)}</div>}
      </>}
    <h3>Timeline</h3>
    {bible.timeline.map((item, index) => <p key={index}>Chapter {item.chapter} · {item.description}</p>)}
    <h3>Plot threads</h3>
    {bible.plot_threads.map((item) => <p key={item.thread}>{item.thread} · {item.status}</p>)}
  </div>;
}
