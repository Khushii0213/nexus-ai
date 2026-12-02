import {
  ResponsiveContainer,
  LineChart,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
import { useEffect, useState } from "react";
import { Activity, Download, FlaskConical, Play, Square } from "lucide-react";
import { api } from "./api";
import { message, Notice } from "./panels";
import type { Row } from "./types";

function Chart({ run }: { run: Row }) {
  const history: Row[] = run.history || [];
  if (!history.length)
    return <p>Loss measurements appear after the first optimization step.</p>;
  return (
    <div
      className="loss-chart"
      aria-label="Training and validation cross-entropy"
    >
      <ResponsiveContainer width="100%" height={200}>
        <LineChart
          data={history}
          margin={{ top: 10, right: 15, bottom: 4, left: -20 }}
        >
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="step" tick={{ fill: "var(--dim)", fontSize: 10 }} />
          <YAxis tick={{ fill: "var(--dim)", fontSize: 10 }} />
          <Tooltip
            contentStyle={{
              background: "var(--panel)",
              border: "1px solid var(--line)",
            }}
          />
          <Line
            name="Training"
            dataKey="train"
            stroke="#a48bf1"
            dot={false}
            isAnimationActive={false}
          />
          <Line
            name="Validation"
            dataKey="validation"
            stroke="#59c9b5"
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
      <div className="legend">
        <i />
        Training <i />
        Validation
      </div>
    </div>
  );
}
export function Lab({
  notify,
  reloadModels,
}: {
  notify: Notice;
  reloadModels: () => void;
}) {
  const [runs, setRuns] = useState<Row[]>([]),
    [selected, setSelected] = useState("starter"),
    [name, setName] = useState("Robotics experiment"),
    [steps, setSteps] = useState(100),
    [context, setContext] = useState(48),
    [batch, setBatch] = useState(16),
    [width, setWidth] = useState(48),
    [corpus, setCorpus] = useState<string | null>(null),
    [prompt, setPrompt] = useState("The robot "),
    [completion, setCompletion] = useState(""),
    [temp, setTemp] = useState(0.75),
    [working, setWorking] = useState(false),
    [tab, setTab] = useState("Overview");
  const load = () =>
    api<Row[]>("/training").then((r) => {
      setRuns(r);
      return r;
    });
  useEffect(() => {
    load().catch((e) => notify(message(e)));
  }, []);
  const active = runs.some((r) => ["queued", "running"].includes(r.status));
  useEffect(() => {
    if (!active) return;
    const id = setInterval(
      () =>
        load()
          .then((r) => {
            if (!r.some((x) => ["queued", "running"].includes(x.status)))
              reloadModels();
          })
          .catch((e) => notify(message(e))),
      1200,
    );
    return () => clearInterval(id);
  }, [active]);
  const run = runs.find((r) => r.id === selected) || runs[0];
  async function start(e: React.FormEvent) {
    e.preventDefault();
    setWorking(true);
    try {
      const r = await api("/training", "POST", {
        name,
        steps,
        width,
        batch,
        context,
        corpus,
      });
      setSelected(r.id);
      await load();
      setTab("Overview");
    } catch (e) {
      notify(message(e));
    } finally {
      setWorking(false);
    }
  }
  return (
    <>
      <div className="tabs">
        {["Overview", "Train model", "Playground"].map((t) => (
          <button
            className={t === tab ? "selected" : ""}
            key={t}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Train model" ? (
        <form className="panel" onSubmit={start}>
          <h3>Train a decoder from scratch</h3>
          <p>
            Use the included robotics corpus or upload UTF-8 text with at least
            12 unique records, one per line.
          </p>
          <label>
            Run name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <label>
            Dataset
            <input
              type="file"
              accept=".txt,.md"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) {
                  setCorpus(null);
                  return;
                }
                if (f.size > 300000) {
                  notify("Upload up to 300 KB of text.");
                  e.target.value = "";
                  setCorpus(null);
                  return;
                }
                setCorpus(await f.text());
              }}
            />
          </label>
          <small>
            {corpus
              ? new Set(corpus.split(/\r?\n/).filter((x) => x.trim())).size +
                " unique raw lines"
              : "Included sample · 384 records"}{" "}
            · CPU training
          </small>
          <div className="formgrid">
            {[
              [steps, setSteps, "Steps", 1, 1500],
              [context, setContext, "Context", 8, 128],
              [batch, setBatch, "Batch size", 1, 32],
            ].map(([v, fn, label, min, max]: any) => (
              <label key={label}>
                {label}
                <input
                  type="number"
                  required
                  value={v}
                  min={min}
                  max={max}
                  onChange={(e) => fn(+e.target.value)}
                />
              </label>
            ))}
            <label>
              Width
              <select value={width} onChange={(e) => setWidth(+e.target.value)}>
                {[16, 32, 48, 64, 96].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          </div>
          <button className="primary" disabled={working || active}>
            <Play size={15} />
            {active ? "Training slot in use" : "Start training"}
          </button>
        </form>
      ) : (
        <>
          <div className="panel">
            <label>
              Checkpoint
              <select
                value={selected}
                onChange={(e) => {
                  setSelected(e.target.value);
                  setCompletion("");
                }}
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} · {r.status}
                  </option>
                ))}
              </select>
            </label>
            {run && tab === "Overview" && (
              <>
                <div className="metrics">
                  {[
                    ["Parameters", run.parameters?.toLocaleString()],
                    ["Test loss", run.test_loss?.toFixed(3)],
                    ["Perplexity", run.perplexity?.toFixed(3)],
                    ["Training time", run.duration_s?.toFixed(1) + " s"],
                  ].map(([l, v]) => (
                    <div key={l}>
                      <small>{l}</small>
                      <b>{v && v !== "undefined s" ? v : "—"}</b>
                    </div>
                  ))}
                </div>
                <h3>
                  <Activity size={16} /> Loss by training step
                </h3>
                <Chart run={run} />
                <p>
                  {run.error || "Status · " + run.status}{" "}
                  {run.records &&
                    " · " +
                      run.records.join(" / ") +
                      " train / validation / test records"}
                </p>
                <div className="actions">
                  {run.step > 0 && (
                    <a
                      className="button"
                      href={"/api/v1/training/" + run.id + "/checkpoint"}
                      download
                    >
                      <Download size={14} />
                      Checkpoint
                    </a>
                  )}
                  {[
                    "running",
                    "queued",
                    "cancelled",
                    "interrupted",
                    "failed",
                  ].includes(run.status) && (
                    <button
                      onClick={() =>
                        api(
                          "/training/" +
                            run.id +
                            "/" +
                            (["running", "queued"].includes(run.status)
                              ? "cancel"
                              : "resume"),
                          "POST",
                        )
                          .then(load)
                          .catch((e) => notify(message(e)))
                      }
                    >
                      {active ? "Cancel run" : "Resume checkpoint"}
                    </button>
                  )}
                </div>
              </>
            )}
            {tab === "Playground" && (
              <>
                <label>
                  Text prefix
                  <textarea
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                  />
                </label>
                <label>
                  Temperature · {temp}
                  <input
                    type="range"
                    min=".05"
                    max="2"
                    step=".05"
                    value={temp}
                    onChange={(e) => setTemp(+e.target.value)}
                  />
                </label>
                <button
                  className="primary"
                  disabled={working || run?.status !== "completed"}
                  onClick={async () => {
                    setWorking(true);
                    try {
                      const r = await api("/evaluation/generate", "POST", {
                        model: selected,
                        prompt,
                        temperature: temp,
                      });
                      setCompletion(prompt + r.completion);
                    } catch (e) {
                      notify(message(e));
                    } finally {
                      setWorking(false);
                    }
                  }}
                >
                  <FlaskConical size={15} />
                  Generate completion
                </button>
                {completion && <blockquote>{completion}</blockquote>}
              </>
            )}
          </div>
          {tab === "Overview" && runs.length > 1 && (
            <div className="panel">
              <h3>Compare runs</h3>
              <table>
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Steps</th>
                    <th>Test loss</th>
                    <th>Perplexity</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td>{r.name}</td>
                      <td>{r.step || 0}</td>
                      <td>{r.test_loss?.toFixed(3) ?? "—"}</td>
                      <td>{r.perplexity?.toFixed(3) ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  );
}
