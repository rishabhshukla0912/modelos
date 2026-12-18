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
  const [selected, setSelected] = useState("openai");
  const [result, setResult] = useState<string>("");
  const [loading, setLoading] = useState(false);

  const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  useEffect(() => {
    fetch(`${API}/providers`)
      .then((r) => r.json())
      .then(setProviders)
      .catch(() => setResult("API unreachable — is the backend running?"));
  }, [API]);

  async function startTask() {
    setLoading(true);
    setResult("");
    try {
      const res = await fetch(`${API}/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: selected, prompt: prompt || "hello" }),
      });
      const data = await res.json();
      setResult(JSON.stringify(data, null, 2));
    } catch (e) {
      setResult(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 800, margin: "2rem auto", padding: "0 1rem" }}>
      <h1>ModelOS</h1>
      <p style={{ color: "#aaa" }}>Local multi-model orchestration — Next.js frontend</p>

      <h2>Providers</h2>
      <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, overflow: "auto" }}>
        {JSON.stringify(providers, null, 2)}
      </pre>

      <h2>Start task</h2>
      <select value={selected} onChange={(e) => setSelected(e.target.value)} style={{ padding: "0.4rem", marginBottom: "0.5rem" }}>
        <option value="openai">OpenAI / Codex</option>
        <option value="anthropic">Anthropic / Claude</option>
        <option value="xai">xAI / Grok</option>
      </select>
      <textarea
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        rows={4}
        placeholder="What should the agent do?"
        style={{ width: "100%", padding: "0.5rem", margin: "0.5rem 0" }}
      />
      <button onClick={startTask} disabled={loading} style={{ padding: "0.5rem 1rem" }}>
        {loading ? "Starting…" : "Start"}
      </button>
      {result && (
        <pre style={{ background: "#111", padding: "1rem", borderRadius: 6, marginTop: "1rem", overflow: "auto" }}>
          {result}
        </pre>
      )}
    </main>
  );
}
