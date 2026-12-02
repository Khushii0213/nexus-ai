import { HostedModels } from "./HostedModels";
import { motion, useReducedMotion } from "framer-motion";
import { Button } from "./components/ui/button";
import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  ArrowUp,
  AudioLines,
  BookOpen,
  Boxes,
  BrainCircuit,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronsUpDown,
  Code2,
  Copy,
  Cpu,
  Database,
  FileSearch,
  FileText,
  FlaskConical,
  Folder,
  Globe2,
  Layers3,
  Menu,
  MessageSquare,
  Mic,
  Network,
  PanelRight,
  Paperclip,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Settings as Gear,
  SlidersHorizontal,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Volume2,
  X,
  Zap,
} from "lucide-react";
import { api, streamChat } from "./api";
import { Mark, OrbitArt } from "./visual";
import { Markdown } from "./markdown";
import {
  Agents,
  Knowledge,
  Memory,
  Models,
  Projects,
  Settings,
  Status,
  message,
  scoped,
} from "./panels";
import { lazy, Suspense } from "react";
const Lab = lazy(() => import("./lab").then((m) => ({ default: m.Lab })));
import { useVoice, VoicePanel } from "./voice";
import type {
  Activity as Event,
  Message,
  Model,
  Preferences,
  Row,
  Screen,
  Source,
} from "./types";

const defaults: Preferences = {
  model: "auto",
  memory: false,
  appearance: "dark",
  voice: "",
  language: "English",
  style: "Balanced",
  allow_speech_service: false,
};
const modules = [
  { name: "Projects", icon: Folder },
  { name: "Agents", icon: Network },
  { name: "Knowledge", icon: BookOpen },
  { name: "Model Lab", icon: FlaskConical },
  { name: "Voice Studio", icon: AudioLines },
] as const;
const subtitles: Partial<Record<Screen, string>> = {
  Projects: "Organize conversations and documents by project.",
  Agents: "Inspect the route, tools and timings for each conversation.",
  Knowledge: "Index documents and inspect the passages behind an answer.",
  "Model Lab": "Train, evaluate and compare your own language models.",
  "Voice Studio": "Transcribe a question and listen to the response.",
  Models: "Choose the inference provider for this workspace.",
  Memory: "Manage the notes Nexus can recall.",
  Settings: "Manage your account and workspace preferences.",
  Status: "Inspect the services available to this workspace.",
};
function download(text: string, name: string) {
  const u = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = u;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(u), 1000);
}
function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={onClose}>
      <div className="dialoghead">
        <h2>{title}</h2>
        <button aria-label="Close dialog" onClick={onClose}>
          <X size={17} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Account({
  onLogin,
  cancel,
}: {
  onLogin: (u: Row) => void;
  cancel: () => void;
}) {
  const [mode, setMode] = useState("login"),
    [name, setName] = useState(""),
    [pw, setPw] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(path: string) {
    setBusy(true);
    try {
      const u = await api(
        "/auth/" + path,
        "POST",
        path === "guest" ? undefined : { name, password: pw },
      );
      onLogin(u);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Your workspace" onClose={cancel}>
      <div className="tabs">
        {["login", "register"].map((v) => (
          <button
            key={v}
            onClick={() => {
              setMode(v);
              setError("");
            }}
            className={mode === v ? "selected" : ""}
          >
            {v === "login" ? "Sign in" : "Create account"}
          </button>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(mode);
        }}
      >
        <label>
          Username
          <input
            required
            autoFocus
            minLength={3}
            maxLength={48}
            pattern="[a-zA-Z0-9_.\-]+"
            autoComplete="username"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            required
            minLength={10}
            maxLength={128}
            autoComplete={
              mode === "login" ? "current-password" : "new-password"
            }
            value={pw}
            onChange={(e) => setPw(e.target.value)}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          {mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button type="button" disabled={busy} onClick={() => submit("guest")}>
          Use private guest session
        </button>
      </form>
      <small>
        Guest access lasts for this browser session cookie. Use a named account
        to sign in again.
      </small>
    </Modal>
  );
}
function Evidence({ refs }: { refs: Source[] }) {
  return (
    <div className="sources">
      {refs.map((r, i) => (
        <details key={i}>
          <summary>
            <FileText size={13} />[{i + 1}] {r.name}
            {r.page ? " · p. " + r.page : ""}
          </summary>
          <p>{r.text}</p>
          {r.url && (
            <a href={r.url} rel="noopener noreferrer" target="_blank">
              Open source ↗
            </a>
          )}
        </details>
      ))}
    </div>
  );
}

export default function App() {
  const reduceMotion = useReducedMotion();
  const [screen, screenTo] = useState<Screen>("Chat"),
    [account, setAccount] = useState<Row | null>(null),
    [auth, setAuth] = useState(false),
    [ready, setReady] = useState(false),
    [prefs, setPrefs] = useState(defaults),
    [health, setHealth] = useState<Row>({}),
    [models, setModels] = useState<Model[]>([]),
    [model, setModel] = useState("auto");
  const [project, setProject] = useState<string | null>(null),
    [projectName, setProjectName] = useState("Personal workspace"),
    [recent, setRecent] = useState<Row[]>([]),
    [cid, setCid] = useState<string | null>(null),
    [msgs, setMsgs] = useState<Message[]>([]),
    [input, setInput] = useState(""),
    [mode, setMode] = useState("auto"),
    [rag, setRag] = useState(false),
    [web, setWeb] = useState(false),
    [files, setFiles] = useState<
      { id: string; name: string; image?: boolean }[]
    >([]);
  const [running, setRunning] = useState(false),
    [uploading, setUploading] = useState(false),
    [trace, setTrace] = useState<Event[]>([]),
    [inspector, setInspector] = useState(false),
    [mobile, setMobile] = useState(false),
    [searching, setSearching] = useState(false),
    [query, setQuery] = useState(""),
    [results, setResults] = useState<Row[]>([]),
    [toast, setToast] = useState(""),
    [votes, setVotes] = useState<Record<string, number>>({});
  const ctrl = useRef<AbortController | null>(null),
    box = useRef<HTMLTextAreaElement>(null),
    file = useRef<HTMLInputElement>(null),
    scroll = useRef<HTMLDivElement>(null),
    speakNext = useRef(false),
    init = useRef(false);
  const notify = (s: string) => setToast(s),
    voice = useVoice(prefs, notify);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 6500);
    return () => clearTimeout(t);
  }, [toast]);
  const reloadModels = () =>
    api<Model[]>("/models")
      .then((m) => setModels(m.filter((item) => item.provider !== "Custom")))
      .catch((e) => notify(message(e)));
  const recents = (id = project) =>
    api("/conversations" + scoped(id))
      .then(setRecent)
      .catch((e) => notify(message(e)));
  async function bootstrap(u: Row) {
    setAccount(u);
    setAuth(false);
    setReady(false);
    try {
      const [p, h, m, r] = await Promise.all([
        api("/settings"),
        api("/health"),
        api("/models"),
        api("/conversations"),
      ]);
      setPrefs(p);
      setModel(p.model);
      setHealth(h);
      setModels(m.filter((item: Model) => item.provider !== "Custom"));
      setRecent(r);
      setReady(true);
      setProject(null);
      setProjectName("Personal workspace");
      resetChat();
    } catch (e) {
      notify(message(e));
    }
  }
  useEffect(() => {
    if (init.current) return;
    init.current = true;
    api("/users/me")
      .catch(() => api("/auth/guest", "POST"))
      .then(bootstrap)
      .catch((e) => {
        setAuth(true);
        notify(message(e));
      });
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = prefs.appearance;
  }, [prefs.appearance]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        if (!running) setSearching((x) => !x);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [running]);
  useEffect(() => {
    if (!searching) return;
    let current = true;
    const t = setTimeout(
      () =>
        api(
          "/conversations?" +
            new URLSearchParams({ ...(project ? { project } : {}), q: query }),
        )
          .then((r) => {
            if (current) setResults(r);
          })
          .catch((e) => notify(message(e))),
      180,
    );
    return () => {
      current = false;
      clearTimeout(t);
    };
  }, [searching, query, project]);
  useEffect(() => {
    scroll.current?.scrollIntoView({ block: "end" });
  }, [msgs]);
  function resetChat() {
    setCid(null);
    setMsgs([]);
    setTrace([]);
    setFiles([]);
    setInput("");
    setRag(false);
    setWeb(false);
    setMode("auto");
    screenTo("Chat");
    setMobile(false);
  }
  function go(v: Screen) {
    if (running && v !== "Chat") {
      notify("Stop generation before leaving this chat.");
      return;
    }
    screenTo(v);
    setMobile(false);
  }
  async function save(p: Preferences) {
    try {
      setPrefs(await api("/settings", "PUT", p));
    } catch (e) {
      notify(message(e));
    }
  }
  function choose(id: string) {
    setModel(id);
    save({ ...prefs, model: id });
  }
  async function openChat(id: string) {
    try {
      const [row, runs] = await Promise.all([
        api("/conversations/" + id),
        api("/agents?cid=" + id),
      ]);
      setCid(id);
      setMsgs(row.messages);
      setTrace(runs[0]?.events || []);
      setFiles([]);
      setInput("");
      setSearching(false);
      go("Chat");
    } catch (e) {
      notify(message(e));
    }
  }
  async function send(raw = input) {
    if (!raw.trim() || running || !ready || uploading) return;
    const selected = models.find((m) => m.id === model);
    const creatorQuestion = health.creator_question_pattern &&
      new RegExp(health.creator_question_pattern, "i").test(raw);
    if (!creatorQuestion && !selected?.available) {
      notify("Choose an available model under Models.");
      return;
    }
    const remote = !creatorQuestion && selected?.location === "remote";
    if (
      remote &&
      !confirm(
        `Send this message, recent chat history, recalled notes and selected evidence to ${selected?.name}? API usage may incur charges.`,
      )
    )
      return;
    const userMsg = { id: crypto.randomUUID(), role: "user", content: raw },
      aid = crypto.randomUUID(),
      prev = msgs;
    let id = cid,
      output = "";
    const controller = new AbortController();
    ctrl.current = controller;
    setRunning(true);
    setInput("");
    setTrace([]);
    go("Chat");
    try {
      if (!id) {
        id = (await api("/conversations", "POST", { project })).id;
        setCid(id);
      }
      setMsgs([
        ...prev,
        userMsg,
        { id: aid, role: "assistant", content: "", meta: { model } },
      ]);
      await streamChat(
        {
          conversation: id,
          prompt: raw,
          model,
          mode,
          rag,
          web,
          docs: files.filter((f) => !f.image).map((f) => f.id),
          images: files.filter((f) => f.image).map((f) => f.id),
          remote_consent: remote,
        },
        controller.signal,
        (type, data) => {
          if (type === "activity") setTrace((t) => [...t, data]);
          if (type === "sources")
            setMsgs((t) =>
              t.map((m) =>
                m.id === aid ? { ...m, meta: { ...m.meta, sources: data } } : m,
              ),
            );
          if (type === "token") {
            output += data;
            setMsgs((t) =>
              t.map((m) =>
                m.id === aid ? { ...m, content: m.content + data } : m,
              ),
            );
          }
          if (type === "done")
            setMsgs((t) =>
              t.map((m) =>
                m.id === aid
                  ? {
                      ...m,
                      id: data.id,
                      meta: {
                        ...m.meta,
                        model: data.model,
                        model_label: data.model_label,
                      },
                    }
                  : m,
              ),
            );
        },
      );
      if (speakNext.current) voice.speak(output);
    } catch (e) {
      notify(controller.signal.aborted ? "Generation stopped." : message(e));
      if (!controller.signal.aborted) setInput(raw);
      if (id) {
        try {
          const h = await api("/conversations/" + id);
          setMsgs(h.messages);
        } catch {
          setMsgs(prev);
        }
      }
    } finally {
      setRunning(false);
      ctrl.current = null;
      speakNext.current = false;
      recents();
    }
  }
  async function attach(list: FileList | null) {
    if (!list?.length) return;
    setUploading(true);
    try {
      for (const f of Array.from(list)) {
        const image = f.type.startsWith("image/");
        if (image && !health.vision && !health.ocr)
          throw Error(
            "Install Tesseract for OCR or configure VISION_MODEL for image questions.",
          );
        const form = new FormData();
        form.append("file", f);
        const r = await api(
          image ? "/vision/images" : "/documents" + scoped(project),
          "POST",
          form,
        );
        setFiles((old) => [...old, { ...r, image }]);
        if (!image) setRag(true);
        if (image && !health.vision) {
          setMode("ocr");
          notify(
            "Image attached for local text recognition. Configure a vision model for image questions.",
          );
        }
      }
    } catch (e) {
      notify(message(e));
    } finally {
      setUploading(false);
      if (file.current) file.current.value = "";
    }
  }
  const latest = msgs.filter((x) => x.role === "assistant").at(-1),
    selected = models.find((m) => m.id === model);
  const navigation = (name: Screen, Icon: typeof Folder) => (
    <button
      className={"navitem " + (screen === name ? "active" : "")}
      onClick={() => go(name)}
      key={name}
    >
      <Icon size={17} />
      <span>{name === "Knowledge" ? "Knowledge base" : name}</span>
    </button>
  );
  const renderSide = () => (
    <>
      <div className="brand">
        <Mark />
        <b>
          NEXUS<span> AI</span>
        </b>
      </div>
      <Button
        className="newchat shrink-0"
        disabled={running}
        onClick={resetChat}
      >
        <Plus size={17} />
        New chat <span>+</span>
      </Button>
      <button
        className="navitem searchnav"
        disabled={running}
        onClick={() => {
          setQuery("");
          setSearching(true);
        }}
      >
        <Search size={16} />
        Search chats<kbd>⌘ K</kbd>
      </button>
      <div className="navlabel">Workspace</div>
      {modules.map((m) => navigation(m.name, m.icon))}
      <div className="navlabel recentlabel">Recent chats</div>
      <div className="recent">
        {recent.length ? (
          recent.slice(0, 12).map((r) => (
            <button
              key={r.id}
              disabled={running}
              className={
                "navitem " + (r.id === cid && screen === "Chat" ? "active" : "")
              }
              onClick={() => openChat(r.id)}
            >
              <MessageSquare size={14} />
              <span>{r.title}</span>
            </button>
          ))
        ) : (
          <small>Your chats will appear here.</small>
        )}
      </div>
      <div className="sidebottom">
        {navigation("Models", Cpu)}
        {navigation("Memory", BrainCircuit)}
        {navigation("Settings", Gear)}
        <button
          className="profile"
          disabled={running}
          onClick={() => setAuth(true)}
        >
          <span className="avatar">
            {(account?.name || "G").slice(0, 1).toUpperCase()}
          </span>
          <span>
            <b>
              {account?.name.startsWith("guest-")
                ? "Guest workspace"
                : account?.name || "Workspace"}
            </b>
            <small>Personal account</small>
          </span>
          <ChevronsUpDown size={15} />
        </button>
      </div>
    </>
  );
  return (
    <div
      className={
        "shell " + (inspector && screen === "Chat" ? "inspecting" : "")
      }
    >
      <aside className={"sidebar " + (mobile ? "open" : "")}>
        {renderSide()}
      </aside>
      {mobile && (
        <button
          className="shade"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <main>
        <header className="topbar">
          <button
            className="icon mobilemenu"
            aria-label="Open navigation"
            onClick={() => setMobile(true)}
          >
            <Menu size={19} />
          </button>
          <button className="crumb" onClick={() => go("Projects")}>
            <Layers3 size={15} />
            {projectName}
          </button>
          <ChevronRight size={14} />
          <span>{screen === "Chat" ? "Chat workspace" : screen}</span>
          <div className="topend">
            <button className="statuslink" onClick={() => go("Status")}>
              <i className={"dot " + (!ready ? "off" : "")} />
              {ready ? "System online" : "Connecting"}
            </button>
            <button
              className={"icon " + (inspector ? "on" : "")}
              aria-label="Toggle activity panel"
              onClick={() => {
                setInspector(!inspector);
                go("Chat");
              }}
            >
              <PanelRight size={17} />
            </button>
          </div>
        </header>
        {screen === "Chat" ? (
          <div className="chatlayout">
            <div className="chatcol">
              <div className="conversation">
                <div className="chatinner">
                  {!msgs.length ? (
                    <>
                      <motion.div
                        initial={reduceMotion ? false : { opacity: 0.82 }}
                        animate={{ opacity: 1 }}
                        transition={{ duration: 0.28 }}
                        className="hero"
                      >
                        <div className="heroart">
                          <OrbitArt />
                        </div>
                        <div className="herocopy">
                          <div className="eyebrow">
                            <span className="signal" />
                            NEXUS WORKSPACE
                          </div>
                          <h1>
                            What’s on
                            <br />
                            your mind?
                          </h1>
                          <p>
                            Start a conversation, explore your documents,
                            <br className="desktop" /> or experiment with a
                            model.
                          </p>
                        </div>
                      </motion.div>
                      <div className="sectionlabel">
                        <span>Start exploring</span>
                      </div>
                      <div className="starters">
                        {[
                          {
                            title: "Ask a question",
                            sub: "Get an explanation with an example",
                            icon: Zap,
                            action: () => {
                              setInput("What is machine learning?");
                              setMode("auto");
                              box.current?.focus();
                            },
                          },
                          {
                            title: "Ask a document",
                            sub: "Find answers with sources",
                            icon: FileSearch,
                            action: () => go("Knowledge"),
                          },
                          {
                            title: "Open Model Lab",
                            sub: "Explore training runs",
                            icon: FlaskConical,
                            action: () => go("Model Lab"),
                          },
                        ].map(({ title, sub, icon: Icon, action }) => (
                          <button className="auto" key={title} onClick={action}>
                            <span className="tileicon">
                              <Icon size={18} />
                            </span>
                            <ArrowRight className="tilearrow" size={14} />
                            <b>{title}</b>
                            <small>{sub}</small>
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="threadhead">
                        <small>Conversation</small>
                        <button
                          disabled={running}
                          aria-label="Delete conversation"
                          onClick={async () => {
                            if (cid && confirm("Delete this conversation?"))
                              try {
                                await api("/conversations/" + cid, "DELETE");
                                resetChat();
                                recents();
                              } catch (e) {
                                notify(message(e));
                              }
                          }}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                      {msgs.map((m, i) => (
                        <article key={m.id} className={"msg " + m.role}>
                          <div className="msghead">
                            {m.role === "assistant" ? (
                              <Mark small />
                            ) : (
                              <span className="usericon">
                                {(account?.name || "U")[0].toUpperCase()}
                              </span>
                            )}
                            <strong>
                              {m.role === "assistant" ? "Nexus AI" : "You"}
                            </strong>
                            {m.meta?.model && (
                              <small>
                                {m.meta.model_label ||
                                  models.find((x) => x.id === m.meta?.model)
                                    ?.name ||
                                  m.meta.model}
                              </small>
                            )}
                          </div>
                          {m.role === "assistant" ? (
                            <Markdown text={m.content || "…"} />
                          ) : (
                            <div className="plaintext">{m.content}</div>
                          )}
                          {m.meta?.sources?.length ? (
                            <Evidence refs={m.meta.sources} />
                          ) : null}
                          {m.meta?.status && <small>{m.meta.status}</small>}
                          <div className="msgtools">
                            {m.role === "user" ? (
                              <button
                                disabled={running}
                                title="Edit and resend"
                                onClick={() => {
                                  setInput(m.content);
                                  box.current?.focus();
                                }}
                              >
                                <Pencil size={13} />
                              </button>
                            ) : (
                              <>
                                <button
                                  title="Copy response"
                                  onClick={() =>
                                    navigator.clipboard
                                      .writeText(m.content)
                                      .then(() => notify("Copied."))
                                      .catch(() =>
                                        notify("Clipboard unavailable."),
                                      )
                                  }
                                >
                                  <Copy size={13} />
                                </button>
                                <button
                                  title="Read aloud"
                                  onClick={() => voice.speak(m.content)}
                                  disabled={!voice.playback}
                                >
                                  <Volume2 size={14} />
                                </button>
                                <button
                                  title="Regenerate response"
                                  disabled={running}
                                  onClick={() =>
                                    send(
                                      msgs
                                        .slice(0, i)
                                        .reverse()
                                        .find((v) => v.role === "user")
                                        ?.content || "",
                                    )
                                  }
                                >
                                  <RefreshCw size={13} />
                                </button>
                                {[1, -1].map((v) => (
                                  <button
                                    key={v}
                                    title={v === 1 ? "Helpful" : "Unhelpful"}
                                    disabled={running}
                                    className={votes[m.id] === v ? "on" : ""}
                                    onClick={() =>
                                      api(
                                        "/chat/" + m.id + "/feedback",
                                        "POST",
                                        { vote: v },
                                      )
                                        .then(() =>
                                          setVotes({ ...votes, [m.id]: v }),
                                        )
                                        .catch((e) => notify(message(e)))
                                    }
                                  >
                                    {v === 1 ? (
                                      <ThumbsUp size={13} />
                                    ) : (
                                      <ThumbsDown size={13} />
                                    )}
                                  </button>
                                ))}
                                <button
                                  title="Download response"
                                  onClick={() =>
                                    download(m.content, "nexus-response.md")
                                  }
                                >
                                  <ArrowDownToLine size={14} />
                                </button>
                              </>
                            )}
                          </div>
                        </article>
                      ))}
                      <div ref={scroll} />
                    </>
                  )}
                </div>
              </div>
              <div className="composeArea">
                <div className="composer">
                  {files.length > 0 && (
                    <div className="filechips">
                      {files.map((f) => (
                        <button
                          key={f.id}
                          disabled={running}
                          onClick={async () => {
                            try {
                              if (f.image)
                                await api("/vision/images/" + f.id, "DELETE");
                              setFiles(files.filter((x) => x.id !== f.id));
                            } catch (e) {
                              notify(message(e));
                            }
                          }}
                        >
                          <FileText size={13} />
                          {f.name}
                          <X size={12} />
                        </button>
                      ))}
                    </div>
                  )}
                  <textarea
                    ref={box}
                    aria-label="Message Nexus"
                    value={input}
                    maxLength={8000}
                    rows={2}
                    placeholder={
                      uploading ? "Indexing attachment…" : "Message Nexus…"
                    }
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        send();
                      }
                    }}
                  />
                  <div className="composebar">
                    <input
                      type="file"
                      hidden
                      multiple
                      ref={file}
                      accept=".pdf,.txt,.md,.docx,.csv,.xlsx,image/png,image/jpeg,image/webp"
                      onChange={(e) => attach(e.target.files)}
                    />
                    <button
                      className="icon"
                      title="Attach file"
                      disabled={!ready || running || uploading}
                      onClick={() => file.current?.click()}
                    >
                      <Paperclip size={17} />
                    </button>
                    <span className="barline" />
                    <label className="inlineSelect">
                      <Network size={15} />
                      <select
                        aria-label="Agent mode"
                        value={mode}
                        onChange={(e) => setMode(e.target.value)}
                      >
                        <option value="auto">Auto agent</option>
                        <option value="documents">Documents</option>
                        <option value="data">Data analysis</option>
                        <option value="code">Coding</option>
                        <option value="research" disabled={!health.search}>
                          Research {health.search ? "" : "(configure key)"}
                        </option>
                        <option value="ocr" disabled={!health.ocr}>
                          Local OCR {health.ocr ? "" : "(install Tesseract)"}
                        </option>
                        <option value="vision" disabled={!health.vision}>
                          Vision {health.vision ? "" : "(configure model)"}
                        </option>
                      </select>
                    </label>
                    <button
                      className={"icon " + (rag ? "on" : "")}
                      title="Use knowledge base"
                      aria-pressed={rag}
                      onClick={() => setRag(!rag)}
                    >
                      <BookOpen size={16} />
                    </button>
                    <button
                      className={"icon " + (web ? "on" : "")}
                      title={
                        health.search
                          ? "Use web search"
                          : "Configure BRAVE_SEARCH_KEY to enable web search"
                      }
                      disabled={!health.search}
                      onClick={() => setWeb(!web)}
                    >
                      <Globe2 size={16} />
                    </button>
                    <span className="grow" />
                    <button
                      className={"icon " + (voice.listening ? "on" : "")}
                      title="Voice input"
                      onClick={() =>
                        prefs.allow_speech_service && voice.available
                          ? voice.record((t) =>
                              setInput((old) => old + " " + t),
                            )
                          : go("Voice Studio")
                      }
                    >
                      <Mic size={17} />
                    </button>
                    <button
                      className="send"
                      aria-label={running ? "Stop generation" : "Send message"}
                      disabled={
                        !running && (!ready || !input.trim() || uploading)
                      }
                      onClick={() => (running ? ctrl.current?.abort() : send())}
                    >
                      {running ? <Square size={16} /> : <ArrowUp size={18} />}
                    </button>
                  </div>
                </div>
                <div className="composerfoot">
                  <label>
                    <i className="dot" />
                    <select
                      aria-label="Chat model"
                      value={model}
                      onChange={(e) => choose(e.target.value)}
                    >
                      {models.length ? (
                        models.map((m) => (
                          <option
                            key={m.id}
                            value={m.id}
                            disabled={!m.available}
                          >
                            {m.name}
                            {m.available ? "" : " · unavailable"}
                          </option>
                        ))
                      ) : (
                        <option value="auto">Auto chat</option>
                      )}
                    </select>
                  </label>
                  <span>
                    {selected?.id === "auto" ? selected.detail : selected?.name}
                  </span>
                </div>
              </div>
            </div>
            {inspector && (
              <aside className="inspector">
                <h3>
                  Turn activity
                  <button
                    className="icon"
                    aria-label="Close activity"
                    onClick={() => setInspector(false)}
                  >
                    <X size={15} />
                  </button>
                </h3>
                {trace.length ? (
                  trace.map((t, i) => (
                    <div key={i} className="trace">
                      <i className="dot" />
                      <b>{t.agent}</b>
                      <small>{t.summary}</small>
                    </div>
                  ))
                ) : (
                  <p>Send a message to see the agents used for that turn.</p>
                )}
                {latest?.meta?.sources && (
                  <Evidence refs={latest.meta.sources} />
                )}{" "}
                {!!latest?.meta?.memories?.length && (
                  <>
                    <h3>Recalled notes</h3>
                    {latest.meta.memories.map((m, i) => (
                      <p key={i}>{m}</p>
                    ))}
                  </>
                )}
              </aside>
            )}
          </div>
        ) : (
          <div className="page">
            <div className="pageinner">
              <h1>{screen === "Knowledge" ? "Knowledge base" : screen}</h1>
              <p className="subtitle">{subtitles[screen]}</p>
              {screen === "Knowledge" && (
                <Knowledge
                  project={project}
                  notify={notify}
                  ask={(id, name) => {
                    resetChat();
                    setFiles([{ id, name }]);
                    setRag(true);
                    box.current?.focus();
                  }}
                />
              )}
              {screen === "Projects" && (
                <Projects
                  notify={notify}
                  select={(id, name) => {
                    setProject(id);
                    setProjectName(name);
                    resetChat();
                    recents(id);
                  }}
                />
              )}
              {screen === "Models" && (
                <>
                  <HostedModels
                    models={models}
                    refresh={reloadModels}
                    choose={choose}
                  />
                  <Models models={models} current={model} choose={choose} />
                </>
              )}
              {screen === "Agents" && <Agents notify={notify} />}
              {screen === "Model Lab" && (
                <Suspense fallback={<p>Loading Model Lab…</p>}>
                  <Lab notify={notify} reloadModels={reloadModels} />
                </Suspense>
              )}
              {screen === "Memory" && (
                <Memory prefs={prefs} save={save} notify={notify} />
              )}
              {screen === "Voice Studio" && (
                <VoicePanel
                  v={voice}
                  prefs={prefs}
                  save={save}
                  send={(t) => {
                    speakNext.current = true;
                    send(t);
                  }}
                />
              )}
              {screen === "Status" && <Status health={health} />}
              {screen === "Settings" && (
                <Settings
                  prefs={prefs}
                  save={save}
                  health={health}
                  notify={notify}
                  account={account?.name || ""}
                  openAccount={() => setAuth(true)}
                  logout={() =>
                    api("/auth/logout", "POST")
                      .then(() => {
                        setReady(false);
                        setAccount(null);
                        setRecent([]);
                        setModels([]);
                        resetChat();
                        setAuth(true);
                      })
                      .catch((e) => notify(message(e)))
                  }
                />
              )}
            </div>
          </div>
        )}
      </main>
      {auth && <Account onLogin={bootstrap} cancel={() => setAuth(false)} />}{" "}
      {searching && (
        <Modal title="Search chats" onClose={() => setSearching(false)}>
          <input
            autoFocus
            placeholder="Search by conversation title"
            aria-label="Search titles"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {results.length ? (
            results.map((r) => (
              <button
                className="widebtn"
                key={r.id}
                onClick={() => openChat(r.id)}
              >
                <MessageSquare size={15} />
                {r.title}
              </button>
            ))
          ) : (
            <p>No matching conversations.</p>
          )}
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
          <button
            aria-label="Dismiss notification"
            onClick={() => setToast("")}
          >
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
