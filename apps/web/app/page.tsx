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
  const [events, setEvents] = useState<string[]>([]);
  const [files, setFiles] = useState<string[]>([]);
  const [fileContent, setFileContent] = useState<{path: string; content: string} | null>(null);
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

  async function loadFiles(tid: string) {
    try {
      const r = await fetch(`${API}/worktrees/${tid}/files`);
      const data = await r.json();
      setFiles(data.files || []);
    } catch {}
  }

  async function viewFile(path: string) {
    if (!threadId) return;
    try {
      const r = await fetch(`${API}/worktrees/${threadId}/file?path=${encodeURIComponent(path)}`);
      const data = await r.json();
      setFileContent({ path, content: data.content || data.detail || "" });
    } catch (e) {
      setFileContent({ path, content: String(e) });
    }
  }

  async function runWorkflow() {
    setLoading(true);
    setResult(null);
    setEvents([]);
    setFiles([]);
    setFileContent(null);
    try {
      const params = new URLSearchParams({
        prompt: prompt || "hello",
        approval_policy: policy,
      });
      if (selected) params.set("preferred_provider", selected);

      const es = new EventSource(`${API}/workflows/stream?${params.toString()}`);
      es.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data);
          setEvents((prev) => [...prev.slice(-40), JSON.stringify(data)]);
          if (data.type === "workflow.finished") {
            setResult(data.data);
            const tid = data.data?.thread_id || null;
            setThreadId(tid);
            if (tid) loadFiles(tid);
            es.close();
            setLoading(false);
            loadUsage();
          }
        } catch {}
      };
      es.onerror = () => {
        es.close();
        setLoading(false);
      };
    } catch (e) {
      setResult({ error: String(e) });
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
      if (threadId) loadFiles(threadId);
      setThreadId(null);
      loadUsage();
    } catch (e) {
      setResult({ error: String(e) });
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 1000, margin: "2rem auto", padding: "0 1rem", fontFamily: "system-ui" }}>
      <h1>ModelOS</h1>
      <p style={{ color: "#aaa" }}>Local multi-model orchestration — live feed + worktree browser</p>

      <h2>Providers</h2>
      <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 140 }}>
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
        rows={3}
        placeholder="What should the agent do?"
        style={{ width: "100%", padding: "0.5rem", margin: "0.5rem 0" }}
      />
      <button onClick={runWorkflow} disabled={loading} style={{ padding: "0.5rem 1rem" }}>
        {loading ? "Streaming…" : "Run workflow (live)"}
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

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginTop: "1rem" }}>
        <div>
          <h3>Live events</h3>
          <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 220, fontSize: "0.8rem" }}>
            {events.length ? events.join("\n") : "No events yet…"}
          </pre>
        </div>
        <div>
          <h3>Worktree files</h3>
          <div style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 220, fontSize: "0.8rem" }}>
            {files.length
              ? files.map((f) => (
                  <div key={f} style={{ cursor: "pointer", padding: "2px 0" }} onClick={() => viewFile(f)}>
                    {f}
                  </div>
                ))
              : "No worktree or already cleaned up"}
          </div>
          {fileContent && (
            <pre style={{ background: "#1a1a1a", padding: "0.75rem", borderRadius: 6, marginTop: 8, maxHeight: 200, overflow: "auto", fontSize: "0.75rem" }}>
              {fileContent.path}\n{fileContent.content}
            </pre>
          )}
        </div>
      </div>

      {result && (
        <>
          <h3>Final state</h3>
          <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto" }}>
            {JSON.stringify(result, null, 2)}
          </pre>
        </>
      )}

      <h2>Usage ledger</h2>
      <button onClick={loadUsage} style={{ marginBottom: 8 }}>Refresh</button>
      <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto", maxHeight: 180 }}>
        {JSON.stringify(usage, null, 2)}
      </pre>
    </main>
  );
}
