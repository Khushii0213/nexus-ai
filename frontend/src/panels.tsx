import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  Copy,
  Cpu,
  Database,
  Download,
  FileText,
  Folder,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "./api";
import type { Model, Preferences, Row } from "./types";
export type Notice = (s: string) => void;
export const message = (err: unknown) =>
  err instanceof Error ? err.message : String(err);
export const scoped = (project: string | null) =>
  project ? "?project=" + encodeURIComponent(project) : "";
export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Knowledge({
  project,
  notify,
  ask,
}: {
  project: string | null;
  notify: Notice;
  ask: (id: string, name: string) => void;
}) {
  const [docs, setDocs] = useState<Row[]>([]),
    [chunks, setChunks] = useState<Row[]>([]),
    [choice, setChoice] = useState(""),
    [query, setQuery] = useState(""),
    [hits, setHits] = useState<Row[] | null>(null),
    [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const refresh = () =>
    api("/documents" + scoped(project))
      .then(setDocs)
      .catch((e) => notify(message(e)));
  useEffect(() => {
    setChoice("");
    setHits(null);
    refresh();
  }, [project]);
  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setBusy(true);
    try {
      for (const f of Array.from(files)) {
        const form = new FormData();
        form.append("file", f);
        await api("/documents" + scoped(project), "POST", form);
      }
      await refresh();
      notify("Document indexed.");
    } catch (e) {
      notify(message(e));
    } finally {
      setBusy(false);
      if (file.current) file.current.value = "";
    }
  }
  async function inspect(id: string) {
    try {
      setChunks(await api("/documents/" + id + "/chunks"));
      setChoice(id);
    } catch (e) {
      notify(message(e));
    }
  }
  return (
    <>
      <input
        ref={file}
        type="file"
        hidden
        multiple
        accept=".txt,.md,.pdf,.csv,.xlsx,.docx"
        onChange={(e) => upload(e.target.files)}
      />
      <button
        className="dropzone"
        disabled={busy}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          upload(e.dataTransfer.files);
        }}
        onClick={() => file.current?.click()}
      >
        <Upload />
        <strong>
          {busy ? "Indexing documents…" : "Drop documents or browse files"}
        </strong>
        <small>PDF, DOCX, TXT, Markdown, CSV or XLSX · 5 MiB per file</small>
      </button>
      <form
        className="searchline"
        onSubmit={(e) => {
          e.preventDefault();
          api("/rag/search", "POST", { query, project })
            .then(setHits)
            .catch((e) => notify(message(e)));
        }}
      >
        <Search size={17} />
        <input
          placeholder="Search document contents"
          aria-label="Search document contents"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button disabled={!query.trim()}>Search</button>
      </form>
      {hits !== null && (
        <section className="panel">
          <h3>
            Search results{" "}
            <button className="text" onClick={() => setHits(null)}>
              Clear
            </button>
          </h3>
          {hits.length ? (
            hits.map((h) => (
              <p key={h.id}>
                <b>
                  {h.name} · p. {h.page}
                </b>
                <br />
                {h.text}
              </p>
            ))
          ) : (
            <p>No matching passages.</p>
          )}
        </section>
      )}
      <div className="panel">
        <h3>
          Documents <span className="count">{docs.length}</span>
        </h3>
        {docs.length ? (
          docs.map((d) => (
            <div className="listrow" key={d.id}>
              <FileText />
              <div className="grow">
                <strong>{d.name}</strong>
                <small>
                  {d.kind.toUpperCase()} · {(d.size / 1024).toFixed(1)} KiB
                </small>
              </div>
              <button onClick={() => inspect(d.id)}>Inspect</button>
              <button
                aria-label={"Ask about " + d.name}
                onClick={() => ask(d.id, d.name)}
              >
                <ArrowRight size={15} />
              </button>
              <button
                aria-label={"Delete " + d.name}
                onClick={async () => {
                  if (confirm("Delete this document and its indexed chunks?"))
                    try {
                      await api("/documents/" + d.id, "DELETE");
                      setChoice("");
                      await refresh();
                    } catch (e) {
                      notify(message(e));
                    }
                }}
              >
                <Trash2 size={15} />
              </button>
            </div>
          ))
        ) : (
          <Empty>
            Upload a document to search its contents or ask a question with
            citations.
          </Empty>
        )}
      </div>
      {choice && (
        <div className="panel">
          <h3>
            Indexed passages{" "}
            <button
              onClick={() =>
                api("/documents/" + choice + "/reindex", "POST")
                  .then(() => notify("Index refreshed."))
                  .catch((e) => notify(message(e)))
              }
            >
              <RefreshCw size={14} />
              Re-index
            </button>
          </h3>
          {chunks.map((c) => (
            <div className="passage" key={c.id}>
              <small>
                Page / sheet {c.page} · Passage {c.ordinal}
              </small>
              <p>{c.text}</p>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

export function Models({
  models,
  current,
  choose,
}: {
  models: Model[];
  current: string;
  choose: (id: string) => void;
}) {
  return (
    <div className="cards">
      {models
        .find((m) => m.id === "auto")
        ?.detail.includes("Offline reference") && (
        <div className="panel">
          <h3>Enable open-ended chat</h3>
          <p>
            On your Mac, open <b>Setup General Chat.command</b> in the project
            folder. It sets up Qwen through Ollama. Refresh this page after the
            download, then use Auto chat.
          </p>
        </div>
      )}
      {models.map((m) => (
        <div className="panel" key={m.id}>
          <div className="cardtop">
            <Cpu />
            <span className={"pill " + (m.available ? "green" : "")}>
              {m.available ? "Available" : "Unavailable"}
            </span>
          </div>
          <h3>{m.name}</h3>
          <p>
            {m.provider} · {m.location}
            {m.context ? " · " + m.context + " tokens" : ""}
          </p>
          <small>{m.detail}</small>
          <button
            disabled={!m.available || m.id === current}
            onClick={() => choose(m.id)}
          >
            {m.id === current ? (
              <>
                <Check size={14} />
                Selected
              </>
            ) : (
              "Use model"
            )}
          </button>
        </div>
      ))}
    </div>
  );
}

export function Projects({
  select,
  notify,
}: {
  select: (id: string | null, name: string) => void;
  notify: Notice;
}) {
  const [rows, setRows] = useState<Row[]>([]),
    [name, setName] = useState("");
  const reload = () =>
    api("/projects")
      .then(setRows)
      .catch((e) => notify(message(e)));
  useEffect(() => {
    reload();
  }, []);
  return (
    <div className="panel">
      <form
        className="searchline"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api("/projects", "POST", { title: name });
            setName("");
            reload();
          } catch (e) {
            notify(message(e));
          }
        }}
      >
        <Folder size={18} />
        <input
          aria-label="Project name"
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
          placeholder="Name a new project"
        />
        <button disabled={!name.trim()}>
          <Plus size={14} />
          Create
        </button>
      </form>
      {[{ id: null, title: "Personal workspace" }, ...rows].map((p) => (
        <button
          key={p.id || "personal"}
          className="widebtn"
          onClick={() => select(p.id, p.title)}
        >
          <Folder size={18} />
          {p.title}
          <ChevronRight size={16} />
        </button>
      ))}
    </div>
  );
}

export function Memory({
  prefs,
  save,
  notify,
}: {
  prefs: Preferences;
  save: (p: Preferences) => void;
  notify: Notice;
}) {
  const [rows, setRows] = useState<Row[]>([]),
    [text, set] = useState(""),
    [days, setDays] = useState(90);
  const load = () =>
    api("/memory")
      .then(setRows)
      .catch((e) => notify(message(e)));
  useEffect(() => {
    load();
  }, []);
  return (
    <div className="panel">
      <h3>Saved memory</h3>
      <p>
        Save a note explicitly to use it as context in related conversations.
        Each note has an expiry date.
      </p>
      <label className="check">
        <input
          type="checkbox"
          checked={prefs.memory}
          onChange={(e) => save({ ...prefs, memory: e.target.checked })}
        />
        Use saved memory
      </label>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api("/memory", "POST", { text, days });
            set("");
            load();
          } catch (e) {
            notify(message(e));
          }
        }}
      >
        <label>
          New note
          <textarea
            value={text}
            onChange={(e) => set(e.target.value)}
            maxLength={1500}
          />
        </label>
        <label>
          Keep for (days)
          <input
            type="number"
            value={days}
            min={1}
            max={365}
            onChange={(e) => setDays(+e.target.value)}
          />
        </label>
        <button disabled={!prefs.memory || !text.trim()}>Save note</button>
      </form>
      {rows.map((m) => (
        <div className="listrow" key={m.id}>
          <div className="grow">
            {m.text}
            <small>
              Expires {new Date(m.expires * 1000).toLocaleDateString()}
            </small>
          </div>
          <button
            aria-label="Delete note"
            onClick={() =>
              api("/memory/" + m.id, "DELETE")
                .then(load)
                .catch((e) => notify(message(e)))
            }
          >
            <Trash2 size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}

export function Agents({ notify }: { notify: Notice }) {
  const [rows, set] = useState<Row[]>([]);
  const load = () =>
    api("/agents")
      .then(set)
      .catch((e) => notify(message(e)));
  useEffect(() => {
    load();
  }, []);
  return (
    <div className="panel">
      <h3>
        Execution history{" "}
        <button onClick={load}>
          <RefreshCw size={14} />
          Refresh
        </button>
      </h3>
      {!rows.length && (
        <Empty>Send a message to inspect its agent activity here.</Empty>
      )}
      {rows.map((r) => (
        <details className="passage" key={r.id}>
          <summary>
            {r.model} · {r.status} ·{" "}
            {new Date(r.created * 1000).toLocaleString()}
          </summary>
          {r.events.map((e: Row) => (
            <div className="listrow" key={e.id}>
              <span className="dot" />
              <div className="grow">
                <strong>{e.agent}</strong>
                <small>{e.summary}</small>
              </div>
              <small>{e.duration_ms.toFixed(1)} ms</small>
            </div>
          ))}
        </details>
      ))}
    </div>
  );
}

export function Status({ health }: { health: Row }) {
  return (
    <div className="panel">
      <h3>Application status</h3>
      {Object.entries(health)
        .filter(([k]) => k !== "keys")
        .map(([k, v]) => (
          <div key={k} className="listrow">
            <span className="grow">{k}</span>
            <b>
              {v === true
                ? "Configured"
                : v === false
                  ? "Unconfigured"
                  : String(v ?? "CPU only")}
            </b>
          </div>
        ))}
    </div>
  );
}

export function Settings({
  prefs,
  save,
  health,
  notify,
  account,
  openAccount,
  logout,
}: {
  prefs: Preferences;
  save: (p: Preferences) => void;
  health: Row;
  notify: Notice;
  account: string;
  openAccount: () => void;
  logout: () => void;
}) {
  const [key, setKey] = useState("");
  return (
    <>
      <div className="panel">
        <h3>Workspace preferences</h3>
        <label>
          Appearance
          <select
            value={prefs.appearance}
            onChange={(e) =>
              save({ ...prefs, appearance: e.target.value as "dark" | "light" })
            }
          >
            <option>dark</option>
            <option>light</option>
          </select>
        </label>
        <label>
          Response style
          <select
            value={prefs.style}
            onChange={(e) => save({ ...prefs, style: e.target.value })}
          >
            {["Balanced", "Concise", "Detailed"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Response language
          <input
            defaultValue={prefs.language}
            maxLength={60}
            onBlur={(e) => {
              if (e.target.value.trim() && e.target.value !== prefs.language)
                save({ ...prefs, language: e.target.value });
            }}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={prefs.memory}
            onChange={(e) => save({ ...prefs, memory: e.target.checked })}
          />
          Retrieve my saved memory
        </label>
      </div>
      <div className="panel">
        <h3>Inference provider</h3>
        <p>
          The server controls endpoint addresses. Set OLLAMA_URL and
          OLLAMA_MODEL for local chat, or COMPAT_URL and COMPAT_MODEL for HTTPS
          inference.
        </p>
        <label>
          Compatible provider key
          <input
            type="password"
            value={key}
            disabled={!health.keys}
            autoComplete="off"
            onChange={(e) => setKey(e.target.value)}
          />
        </label>
        <button
          disabled={!health.keys}
          onClick={() =>
            api("/settings/key", "PUT", { key })
              .then(() => {
                setKey("");
                notify("Provider key updated.");
              })
              .catch((e) => notify(message(e)))
          }
        >
          Save key
        </button>
        {!health.keys && (
          <small>
            Set NEXUS_KEY_ENCRYPTION on the server to enable encrypted key
            storage.
          </small>
        )}
      </div>
      <div className="panel">
        <h3>Account</h3>
        <p>{account}</p>
        <div className="actions">
          <button onClick={openAccount}>Switch account</button>
          <button onClick={logout}>Sign out</button>
        </div>
      </div>
    </>
  );
}
