"use client";

import { useEffect, useState } from "react";

type ProviderStatus = {
  health: { status: string; binary?: string; version?: string };
  auth: { authenticated: boolean | null; detail?: string };
  capabilities: Record<string, boolean>;
};

export default function Home() {
  const [providers, setProviders] = useState<Record<string, ProviderStatus>>({});
  const [prompt, setPrompt] = useState("");
  const [selected, setSelected] = useState("");
  const [policy, setPolicy] = useState("ask");
  const [result, setResult] = useState<any>(null);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [usage, setUsage] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  useEffect(() => {
    fetch(`${API}/providers`).then((r) => r.json()).then(setProviders).catch(() => {});
    loadUsage();
  }, [API]);

  async function loadUsage() {
    try {
      const r = await fetch(`${API}/usage`);
      setUsage(await r.json());
    } catch {}
  }

  async function runWorkflow() {
    setLoading(true);
    setResult(null);
    try {
      const res = await fetch(`${API}/workflows/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: prompt || "hello",
          preferred_provider: selected || null,
          approval_policy: policy,
        }),
      });
      const data = await res.json();
      setResult(data);
      setThreadId(data.thread_id || null);
    } catch (e) {
      setResult({ error: String(e) });
    } finally {
      setLoading(false);
    }
  }

  async function resume(approved: boolean) {
    if (!threadId) return;
    setLoading(true);
    try {
      const res = await fetch(`${API}/workflows/${threadId}/resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approved }),
      });
      const data = await res.json();
      setResult(data);
      setThreadId(null);
      loadUsage();
    } catch (e) {
      setResult({ error: String(e) });
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 900, margin: "2rem auto", padding: "0 1rem", fontFamily: "system-ui" }}>
      <h1>ModelOS</h1>
      <p style={{ color: "#aaa" }}>Local multi-model orchestration</p>

      <h2>Providers</h2>
      <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 200 }}>
        {JSON.stringify(providers, null, 2)}
      </pre>

      <h2>Run workflow</h2>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
        <select value={selected} onChange={(e) => setSelected(e.target.value)} style={{ padding: "0.4rem" }}>
          <option value="">auto / preferred</option>
          <option value="openai">OpenAI / Codex</option>
          <option value="anthropic">Anthropic / Claude</option>
          <option value="xai">xAI / Grok</option>
        </select>
        <select value={policy} onChange={(e) => setPolicy(e.target.value)} style={{ padding: "0.4rem" }}>
          <option value="ask">ask (interrupt)</option>
          <option value="auto">auto</option>
          <option value="full">full</option>
        </select>
      </div>
      <textarea
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        rows={4}
        placeholder="What should the agent do?"
        style={{ width: "100%", padding: "0.5rem", margin: "0.5rem 0" }}
      />
      <button onClick={runWorkflow} disabled={loading} style={{ padding: "0.5rem 1rem" }}>
        {loading ? "Running…" : "Run workflow"}
      </button>

      {result?.status === "interrupted" && (
        <div style={{ margin: "1rem 0", padding: "0.75rem", border: "1px solid #555", borderRadius: 6 }}>
          <strong>Approval required</strong>
          <div style={{ fontSize: "0.9rem", color: "#aaa", margin: "0.3rem 0" }}>
            Thread: {result.thread_id}
          </div>
          <button onClick={() => resume(true)} style={{ marginRight: 8 }}>Approve</button>
          <button onClick={() => resume(false)}>Reject</button>
        </div>
      )}

      {result && (
        <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, marginTop: "1rem", overflow: "auto" }}>
          {JSON.stringify(result, null, 2)}
        </pre>
      )}

      <h2>Usage ledger</h2>
      <button onClick={loadUsage} style={{ marginBottom: 8 }}>Refresh</button>
      <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 240 }}>
        {JSON.stringify(usage, null, 2)}
      </pre>
    </main>
  );
}
