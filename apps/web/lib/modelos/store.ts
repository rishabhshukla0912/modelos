import { create } from "zustand";
import { API, apiUp, readSse } from "./api";
import { diffFor, pickProvider, planFiles, sessionIdFor, usageFor } from "./engine";
import type { AuthState, LogEvent, Policy, Project, ProviderId, Run } from "./types";

type ConsoleState = {
  prompt: string;
  preferred: ProviderId | "";
  policy: Policy;
  auth: Record<ProviderId, AuthState>;
  projects: Project[];
  activeProjectId: string;
  activeId: string | null;
  selectedPath: string | null;
  runs: Run[];
  api: boolean;
  setPrompt: (value: string) => void;
  setPreferred: (value: ProviderId | "") => void;
  setPolicy: (value: Policy) => void;
  setAuth: (id: ProviderId, value: AuthState) => void;
  setProjectName: (name: string) => void;
  setInstructions: (instructions: string) => void;
  newProject: () => void;
  selectProject: (id: string) => void;
  handoff: (target: ProviderId) => void;
  selectRun: (id: string) => void;
  selectFile: (path: string | null) => void;
  start: () => void;
  decide: (approved: boolean) => void;
  interrupt: () => void;
  drop: () => void;
  resume: () => void;
  runTeam: () => void;
};

const AUTH: Record<ProviderId, AuthState> = { openai: "unknown", anthropic: "unknown", xai: "unknown" };
const FIRST_PROJECT = "project-local";
let timers: number[] = [];

function clearTimers() { timers.forEach((id) => window.clearTimeout(id)); timers = []; }
function later(ms: number, fn: () => void) { timers.push(window.setTimeout(fn, ms)); }
function event(type: string, title: string, detail: string): LogEvent { return { id: crypto.randomUUID(), type, title, detail }; }
function patch(id: string, updater: (run: Run) => Run) { useConsole.setState((state) => ({ runs: state.runs.map((run) => (run.id === id ? updater(run) : run)) })); }
function pushEvent(id: string, item: LogEvent) { patch(id, (run) => ({ ...run, events: [...run.events, item] })); }
function current(id: string) { return useConsole.getState().runs.find((run) => run.id === id); }
function speak(projectId: string, role: "operator" | "agent", provider: ProviderId | null, text: string) {
  useConsole.setState((state) => ({ projects: state.projects.map((project) => project.id === projectId ? { ...project, turns: [...project.turns, { id: crypto.randomUUID(), role, provider, text }].slice(-24) } : project) }));
}
function briefFor(projectId: string): string {
  const project = useConsole.getState().projects.find((item) => item.id === projectId);
  if (!project) return "";
  const lines: string[] = [];
  if (project.instructions.trim()) lines.push(`Instructions: ${project.instructions.trim()}`);
  for (const turn of project.turns.slice(-6)) lines.push(`${turn.role === "operator" ? "operator" : turn.provider ?? "agent"}: ${turn.text}`);
  return lines.join("\n");
}

export const useConsole = create<ConsoleState>((set, get) => ({
  prompt: "Add a short NOTES.md that restates this task, then stop.",
  preferred: "",
  policy: "ask",
  auth: AUTH,
  projects: [{ id: FIRST_PROJECT, name: "Local repo", instructions: "Keep changes inside the worktree. Do not redo files another agent already wrote.", turns: [] }],
  activeProjectId: FIRST_PROJECT,
  activeId: null,
  selectedPath: null,
  runs: [],
  api: false,
  setPrompt: (prompt) => set({ prompt }),
  setPreferred: (preferred) => set({ preferred }),
  setPolicy: (policy) => set({ policy }),
  setAuth: (id, value) => set((state) => ({ auth: { ...state.auth, [id]: value } })),
  setProjectName: (name) => set((state) => ({ projects: state.projects.map((project) => project.id === state.activeProjectId ? { ...project, name } : project) })),
  setInstructions: (instructions) => set((state) => ({ projects: state.projects.map((project) => project.id === state.activeProjectId ? { ...project, instructions } : project) })),
  newProject: () => { const id = crypto.randomUUID(); set((state) => ({ projects: [...state.projects, { id, name: "New project", instructions: "", turns: [] }], activeProjectId: id, activeId: null, selectedPath: null })); },
  selectProject: (id) => set({ activeProjectId: id, activeId: null, selectedPath: null }),
  handoff: (target) => { const run = get().runs.find((item) => item.id === get().activeId); if (!run || (run.status !== "completed" && run.status !== "rejected")) return; const wrote = run.files.map((file) => file.path).join(", ") || "no files"; set({ preferred: target, prompt: `Continue in this project. ${run.selected} already handled: ${wrote}. Do not rewrite those paths.` }); get().start(); },
  selectRun: (id) => { const run = get().runs.find((item) => item.id === id); set({ activeId: id, selectedPath: run?.files[0]?.path ?? null }); },
  selectFile: (selectedPath) => set({ selectedPath }),
  runTeam: () => { void startRemote(get().prompt.trim(), true); },
  start: () => { clearTimers(); const { prompt, preferred, policy, auth, activeProjectId } = get(); const text = prompt.trim(); if (!text) return; void (async () => { if (await apiUp()) { useConsole.setState({ api: true }); await startRemote(text, false); return; } useConsole.setState({ api: false }); startLocal(text, preferred, policy, auth, activeProjectId); })(); },
  decide: (approved) => {
    const id = get().activeId;
    const run = id ? current(id) : undefined;
    if (!id || !run || run.hold !== "approval") return;
    if (get().api && run.id) {
      // Real backend resume
      fetch(`${API}/workflows/${run.id}/resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approved }),
      }).then(async (res) => {
        if (!res.ok) {
          pushEvent(id, event("session.failed", "Resume failed", `status ${res.status}`));
          return;
        }
        const body = await res.json();
        pushEvent(id, event("approval.granted", approved ? "Approved" : "Rejected", `Backend resumed: ${body.status}`));
        patch(id, (item) => ({ ...item, status: body.status === "completed" ? "completed" : "interrupted", hold: null, approvalNote: approved ? "Approved by operator." : "Rejected by operator." }));
      }).catch((err) => pushEvent(id, event("session.failed", "Resume error", String(err))));
      return;
    }
    // Simulation path
    if (!approved) {
      pushEvent(id, event("approval.denied", "Rejected", "Execute skipped. Session kept."));
      later(200, () => {
        pushEvent(id, event("session.completed", "Closed", "Rejected. Worktree removed. Session id kept for the ledger."));
        patch(id, (item) => ({ ...item, status: "rejected", phase: "done", hold: null, approvalNote: "Rejected by operator.", files: [], diff: "", worktree: "" }));
        speak(run.projectId, "agent", run.selected, "Rejected. No files written.");
      });
      return;
    }
    pushEvent(id, event("approval.granted", "Approved", `Writes allowed on ${run.sessionId}.`));
    patch(id, (item) => ({ ...item, status: "running", phase: "approval", hold: null, approvalNote: "Approved by operator." }));
    later(180, () => execute(id));
  },
  interrupt: () => {
    const id = get().activeId;
    const run = id ? current(id) : undefined;
    if (!id || !run || run.status !== "running") return;
    clearTimers();
    if (get().api && run.id) {
      fetch(`${API}/workflows/${run.id}/interrupt`, { method: "POST" }).catch(() => {});
    }
    pushEvent(id, event("session.interrupted", "Interrupted", `${run.sessionId} stopped. History kept.`));
    patch(id, (item) => ({ ...item, status: "interrupted", hold: "operator" }));
  },
  drop: () => {
    const id = get().activeId;
    const run = id ? current(id) : undefined;
    if (!id || !run || run.status !== "running") return;
    clearTimers();
    pushEvent(id, event("session.failed", "Provider dropped", `${run.sessionId} disconnected. Files already written are kept.`));
    patch(id, (item) => ({ ...item, status: "failed", hold: "dropped" }));
  },
  resume: () => {
    const id = get().activeId;
    const run = id ? current(id) : undefined;
    if (!id || !run) return;
    if (run.hold !== "operator" && run.hold !== "dropped" && run.status !== "failed") return;
    const auth = get().auth[run.selected];
    if (auth === "signed-out") {
      pushEvent(id, event("session.failed", "Still signed out", "Mark the provider signed in after the native login, then resume."));
      return;
    }
    if (get().api && run.id) {
      fetch(`${API}/workflows/${run.id}/recover`, { method: "POST" })
        .then(async (res) => {
          if (!res.ok) {
            pushEvent(id, event("session.failed", "Recover failed", `status ${res.status}`));
            return;
          }
          const body = await res.json();
          pushEvent(id, event("session.started", "Recovered", `Backend restarted: ${JSON.stringify(body).slice(0, 120)}`));
          patch(id, (item) => ({ ...item, status: "running", hold: null }));
        })
        .catch((err) => pushEvent(id, event("session.failed", "Recover error", String(err))));
      return;
    }
    pushEvent(id, event("session.started", "Session resumed", `Same id ${run.sessionId}. No second worktree.`));
    patch(id, (item) => ({ ...item, status: "running", hold: null }));
    if (run.files.length > 0) {
      later(200, () => {
        pushEvent(id, event("session.completed", "Resumed", "Existing files kept. Nothing written again."));
        patch(id, (item) => ({ ...item, status: "completed", phase: "done", hold: null }));
        speak(run.projectId, "agent", run.selected, "Resumed. Existing files kept.");
      });
      return;
    }
    later(200, () => advance(id));
  },
}));

function startLocal(text: string, preferred: ProviderId | "", policy: Policy, auth: Record<ProviderId, AuthState>, activeProjectId: string) {
  const id = crypto.randomUUID();
  const selected = pickProvider(preferred, text);
  const short = id.slice(0, 8);
  const sessionId = sessionIdFor(selected, short);
  const signedOut = auth[selected] === "signed-out";
  const context = briefFor(activeProjectId);
  const run: Run = { id, prompt: text, preferred, selected, policy, status: signedOut ? "failed" : "running", events: [...(context ? [event("context.assembled", "Context handed over", context)] : []), event("session.started", "Session opened", `${sessionId} \u00b7 native auth ${auth[selected]}. No credentials stored.`)], files: [], diff: "", usage: { prompt_tokens: null, completion_tokens: null, total_tokens: null, source: "unavailable" }, worktree: `.modelos/worktrees/wt-${short}`, sessionId, projectId: activeProjectId, context, phase: "started", hold: signedOut ? "dropped" : null, approvalNote: null };
  useConsole.setState((state) => ({ runs: [run, ...state.runs].slice(0, 12), activeId: id, selectedPath: null }));
  speak(activeProjectId, "operator", null, text);
  if (signedOut) { pushEvent(id, event("session.failed", "Login required", `${selected} is marked signed out. Sign in with the native CLI, then resume.`)); speak(activeProjectId, "agent", selected, "Blocked. Provider is signed out."); return; }
  advance(id);
}

async function startRemote(text: string, team: boolean) {
  const { preferred, policy, activeProjectId } = useConsole.getState();
  const id = crypto.randomUUID();
  const selected = (preferred || "openai") as ProviderId;
  const sessionId = sessionIdFor(selected, id.slice(0, 8));
  const run: Run = { id, prompt: text, preferred, selected, policy, status: "running", events: [event("session.started", "API session", `${API} \u00b7 ${sessionId}`)], files: [], diff: "", usage: { prompt_tokens: null, completion_tokens: null, total_tokens: null, source: "unavailable" }, worktree: "", sessionId, projectId: activeProjectId, context: "", phase: "started", hold: null, approvalNote: null };
  useConsole.setState((state) => ({ runs: [run, ...state.runs].slice(0, 12), activeId: id, selectedPath: null }));
  const response = await fetch(team ? `${API}/workflows/multi` : `${API}/workflows/run`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt: text, preferred_provider: preferred || null, approval_policy: policy, project_id: activeProjectId === "project-local" ? null : activeProjectId, providers: ["openai", "anthropic", "xai"] }) });
  if (!response.ok) { pushEvent(id, event("session.failed", "API error", `status ${response.status}`)); patch(id, (item) => ({ ...item, status: "failed", hold: "dropped" })); return; }
  await readSse(response, (type, data) => { const detail = typeof data.error === "string" ? data.error : JSON.stringify(data).slice(0, 240); pushEvent(id, event(type, type, detail)); if (type === "workflow.finished") { const status = data.status === "interrupted" ? "interrupted" : "completed"; patch(id, (item) => ({ ...item, status, phase: "done", hold: status === "interrupted" ? "approval" : null })); } if (type === "workflow.error") patch(id, (item) => ({ ...item, status: "failed", hold: "dropped" })); });
}

function advance(id: string) {
  const run = current(id);
  if (!run || run.status !== "running") return;
  if (run.phase === "started") { later(240, () => { pushEvent(id, event("message.delta", "Routed", `${run.selected} via one event vocabulary.`)); patch(id, (item) => ({ ...item, phase: "routed" })); advance(id); }); return; }
  if (run.phase === "routed") { later(280, () => { pushEvent(id, event("workspace.ready", "Worktree ready", run.worktree)); patch(id, (item) => ({ ...item, phase: "workspace" })); advance(id); }); return; }
  if (run.phase === "workspace" || run.phase === "approval" || run.phase === "execute") {
    if (run.policy === "ask" && run.approvalNote !== "Approved by operator." && run.phase !== "execute") { later(220, () => { pushEvent(id, event("approval.required", "Waiting", "Writes stay blocked until you approve.")); patch(id, (item) => ({ ...item, status: "interrupted", phase: "approval", hold: "approval", approvalNote: "Approval requested before execute." })); }); return; }
    execute(id);
  }
}

function execute(id: string) {
  const run = current(id);
  if (!run || run.files.length > 0) { if (run && run.files.length > 0) { pushEvent(id, event("session.completed", "Resumed", "Existing files kept. Nothing written again.")); patch(id, (item) => ({ ...item, status: "completed", phase: "done", hold: null })); speak(run.projectId, "agent", run.selected, "Existing files kept."); } return; }
  const files = planFiles(run.prompt);
  const usage = usageFor(run.prompt, run.policy === "ask" ? "auto" : run.policy);
  patch(id, (item) => ({ ...item, phase: "execute", status: "running", hold: null }));
  pushEvent(id, event("message.delta", "Executing", files.map((file) => file.path).join(", ")));
  later(360, () => { const live = current(id); if (!live || live.status !== "running") return; pushEvent(id, event("session.completed", "Finished", usage.source === "event" ? `${usage.total_tokens} tokens on ${live.sessionId}.` : `No token counters on ${live.sessionId}.`)); patch(id, (item) => ({ ...item, status: "completed", phase: "done", hold: null, files, diff: diffFor(files), usage })); speak(live.projectId, "agent", live.selected, `Wrote ${files.map((file) => file.path).join(", ")}.`); useConsole.setState({ selectedPath: files[0]?.path ?? null }); });
}
