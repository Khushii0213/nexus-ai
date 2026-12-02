import { useState } from "react";
import { api } from "./api";
import type { Model } from "./types";

export function HostedModels({
  models,
  refresh,
  choose,
}: {
  models: Model[];
  refresh: () => Promise<unknown>;
  choose: (id: string) => void;
}) {
  const [provider, setProvider] = useState("openai");
  const info = models.find((m) => m.id === provider);
  const [model, setModel] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const official = provider === "openai" ? "OpenAI" : "Anthropic";
  async function connect(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice("");
    try {
      await api("/models/connection/" + provider, "PUT", {
        key,
        model: (model ?? info?.model_id ?? "").trim(),
      });
      setKey("");
      await refresh();
      choose(provider);
      setNotice(official + " connected and selected for chat.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Connection failed.");
    } finally {
      setBusy(false);
    }
  }
  async function disconnect() {
    setBusy(true);
    setNotice("");
    try {
      await api("/models/connection/" + provider, "DELETE");
      await refresh();
      setNotice("Disconnected.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Disconnect failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel" onSubmit={connect}>
      <h3>Connect GPT or Claude</h3>
      <p>
        Use a provider API key you’re authorized to use. Messages you send use
        that provider’s API billing.
      </p>
      <label>
        Provider
        <select
          value={provider}
          disabled={busy}
          onChange={(e) => {
            setProvider(e.target.value);
            setModel(null);
            setKey("");
            setNotice("");
          }}
        >
          <option value="openai">OpenAI GPT</option>
          <option value="anthropic">Anthropic Claude</option>
        </select>
      </label>
      <label>
        Model ID
        <input
          key={provider}
          value={model ?? info?.model_id ?? ""}
          onChange={(e) => setModel(e.target.value)}
          disabled={busy}
          required
        />
      </label>
      <label>
        {official} API key
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={key}
          disabled={busy}
          onChange={(e) => setKey(e.target.value)}
          required
        />
      </label>
      <small>
        The server keeps the key in memory for this sign-in for up to eight
        hours. Connecting checks model access. Sending a message requests an
        answer.
      </small>
      <div className="actions">
        <button className="primary" disabled={busy || !key.trim()}>
          {busy ? "Working…" : "Connect and use"}
        </button>
        {info?.available && (
          <button type="button" disabled={busy} onClick={disconnect}>
            Disconnect
          </button>
        )}
      </div>
      {notice && <p role="status">{notice}</p>}
    </form>
  );
}
