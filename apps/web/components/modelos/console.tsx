"use client";

import type { ReactNode } from "react";
import { Activity, GitBranch, ShieldCheck } from "lucide-react";
import { PROVIDERS } from "@/lib/modelos/engine";
import { useConsole } from "@/lib/modelos/store";
import type { Policy, ProviderId, RunStatus } from "@/lib/modelos/types";
import { Mark } from "./mark";

const POLICIES: { id: Policy; label: string; hint: string }[] = [
  { id: "ask", label: "Ask", hint: "Pause before writes" },
  { id: "auto", label: "Auto", hint: "Approve this run" },
  { id: "full", label: "Full", hint: "Unattended writes" },
];

export function Console() {
  const prompt = useConsole((s) => s.prompt);
  const preferred = useConsole((s) => s.preferred);
  const policy = useConsole((s) => s.policy);
  const runs = useConsole((s) => s.runs);
  const activeId = useConsole((s) => s.activeId);
  const selectedPath = useConsole((s) => s.selectedPath);
  const setPrompt = useConsole((s) => s.setPrompt);
  const setPreferred = useConsole((s) => s.setPreferred);
  const setPolicy = useConsole((s) => s.setPolicy);
  const selectRun = useConsole((s) => s.selectRun);
  const selectFile = useConsole((s) => s.selectFile);
  const start = useConsole((s) => s.start);
  const decide = useConsole((s) => s.decide);
  const auth = useConsole((s) => s.auth);
  const setAuth = useConsole((s) => s.setAuth);
  const interrupt = useConsole((s) => s.interrupt);
  const drop = useConsole((s) => s.drop);
  const resume = useConsole((s) => s.resume);
  const projects = useConsole((s) => s.projects);
  const activeProjectId = useConsole((s) => s.activeProjectId);
  const setProjectName = useConsole((s) => s.setProjectName);
  const setInstructions = useConsole((s) => s.setInstructions);
  const newProject = useConsole((s) => s.newProject);
  const selectProject = useConsole((s) => s.selectProject);
  const handoff = useConsole((s) => s.handoff);

  const api = useConsole((s) => s.api);
  const repos = useConsole((s) => s.repos);
  const activeRepoPath = useConsole((s) => s.activeRepoPath);
  const loadRepos = useConsole((s) => s.loadRepos);
  const selectRepo = useConsole((s) => s.selectRepo);
  const loadProjects = useConsole((s) => s.loadProjects);
  const project = projects.find((item) => item.id === activeProjectId) ?? projects[0];
  const visible = runs.filter((run) => run.projectId === project.id);
  const active = visible.find((run) => run.id === activeId) ?? null;
  const file = active?.files.find((item) => item.path === selectedPath) ?? null;
  const busy = active?.status === "running";

  if (api && repos.length === 0) loadRepos();
  if (api && projects.length === 1 && projects[0].id === "project-local") loadProjects();

  return (
    <main className="min-h-screen bg-bg text-fg">
      {!api && (
        <div className="bg-amber-900/40 text-amber-200 text-sm px-4 py-2 text-center border-b border-amber-700/50">
          Simulation mode — API offline. Runs are local only and do not launch real CLIs.
        </div>
      )}
      <header className="flex flex-wrap items-center gap-4 border-b border-line px-4 py-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Mark />
          <div>
            <p className="text-lg font-semibold tracking-tight">ModelOS</p>
            <p className="font-mono text-xs text-muted">Local harness · Codex, Claude, Grok</p>
          </div>
        </div>
        <div className="ml-auto flex items-center gap-2 font-mono text-xs text-muted">
          <span className="inline-flex items-center gap-1 rounded-sm bg-raised px-2 py-1">
            <Activity className="size-3 text-brass" />
            {visible.filter((run) => run.status === "running" || run.status === "interrupted").length} live
          </span>
          <span className="rounded-sm bg-raised px-2 py-1">{project.name}</span>
        </div>
      </header>

      <div className="grid gap-4 p-4 lg:grid-cols-[22rem_minmax(0,1fr)_22rem] sm:p-6">
        <section className="flex flex-col gap-4">
          <Panel
            title="Project"
            action={
              <button type="button" onClick={newProject} className="min-h-11 rounded-md border border-line px-3 text-sm">
                New
              </button>
            }
          >
            {projects.length > 1 && (
              <select
                aria-label="Project"
                value={project.id}
                onChange={(event) => selectProject(event.target.value)}
                className="mb-3 min-h-11 w-full rounded-md border border-line bg-bg px-3 text-sm"
              >
                {projects.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            )}
            <label className="mb-2 block text-sm text-muted" htmlFor="project-name">
              Name
            </label>
            <input
              id="project-name"
              value={project.name}
              onChange={(event) => setProjectName(event.target.value)}
              suppressHydrationWarning
              className="mb-3 min-h-11 w-full rounded-md border border-line bg-bg px-3 text-sm"
            />
            <label className="mb-2 block text-sm text-muted" htmlFor="instructions">
              Instructions
            </label>
            <textarea
              id="instructions"
              value={project.instructions}
              onChange={(event) => setInstructions(event.target.value)}
              rows={3}
              suppressHydrationWarning
              className="w-full resize-y rounded-md border border-line bg-bg px-3 py-3 text-sm outline-none focus:border-brass"
            />
            <p className="mt-3 text-sm text-muted">Shared history</p>
            {project.turns.length === 0 ? (
              <p className="mt-2 text-sm text-muted">Turns from every provider land here.</p>
            ) : (
              <ol className="mt-2 flex max-h-40 flex-col gap-2 overflow-auto">
                {project.turns.map((turn) => (
                  <li key={turn.id}>
                    <p className="font-mono text-xs text-brass">{turn.role === "operator" ? "operator" : turn.provider}</p>
                    <p className="text-sm">{turn.text}</p>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
          <Panel title="Dispatch">
            <label className="mb-2 block text-sm text-muted" htmlFor="repo">
              Repository
            </label>
            <select
              id="repo"
              value={activeRepoPath || ""}
              onChange={(event) => selectRepo(event.target.value || null)}
              className="mb-3 min-h-11 w-full rounded-md border border-line bg-bg px-3 text-sm"
            >
              <option value="">ModelOS folder (default)</option>
              {repos.map((repo) => (
                <option key={repo.id} value={repo.path}>
                  {repo.name} — {repo.path}
                </option>
              ))}
            </select>
            <label className="mb-2 block text-sm text-muted" htmlFor="prompt">
              Task
            </label>
            <textarea
              id="prompt"
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              rows={5}
              suppressHydrationWarning
              className="w-full resize-y rounded-md border border-line bg-bg px-3 py-3 text-sm text-fg outline-none focus:border-brass"
            />
            <div className="mt-3 grid gap-3">
              <label className="text-sm text-muted" htmlFor="provider">
                Provider
              </label>
              <select
                id="provider"
                value={preferred}
                onChange={(event) => setPreferred(event.target.value as ProviderId | "")}
                className="min-h-11 rounded-md border border-line bg-bg px-3 text-sm"
              >
                <option value="">Route from the prompt</option>
                {PROVIDERS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
              <div className="grid grid-cols-3 gap-2">
                {POLICIES.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setPolicy(item.id)}
                    className={
                      policy === item.id
                        ? "min-h-11 rounded-md bg-brass px-2 text-sm font-medium text-brass-ink"
                        : "min-h-11 rounded-md border border-line bg-raised px-2 text-sm text-fg"
                    }
                  >
                    {item.label}
                  </button>
                ))}
              </div>
              <p className="text-xs text-muted">{POLICIES.find((item) => item.id === policy)?.hint}</p>
              <button
                type="button"
                disabled={busy || !prompt.trim()}
                onClick={start}
                className="min-h-11 rounded-md bg-brass text-sm font-semibold text-brass-ink disabled:opacity-40"
              >
                {busy ? "Running…" : "Run workflow"}
              </button>
              {active?.status === "running" && (
                <div className="grid grid-cols-2 gap-2">
                  <button type="button" onClick={interrupt} className="min-h-11 rounded-md border border-line text-sm">
                    Interrupt
                  </button>
                  <button type="button" onClick={drop} className="min-h-11 rounded-md border border-line text-sm text-danger">
                    Drop provider
                  </button>
                </div>
              )}
              {active && (active.hold === "operator" || active.hold === "dropped" || active.status === "failed") && (
                <button type="button" onClick={resume} className="min-h-11 rounded-md border border-brass text-sm text-brass">
                  Resume {active.sessionId}
                </button>
              )}
            </div>
          </Panel>

          <Panel title="Providers">
            <ul className="flex flex-col gap-3">
              {PROVIDERS.map((item) => (
                <li key={item.id} className="rounded-md border border-line bg-bg p-3">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="font-medium">{item.label}</p>
                    <span className="font-mono text-xs text-brass">{auth[item.id]}</span>
                  </div>
                  <p className="mt-1 font-mono text-xs text-muted">
                    {item.tool} · {item.version}
                  </p>
                  <p className="mt-2 text-sm text-muted">{item.note}</p>
                  <div className="mt-3 grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setAuth(item.id, "signed-in")}
                      className={authButton(auth[item.id] === "signed-in")}
                    >
                      Signed in
                    </button>
                    <button
                      type="button"
                      onClick={() => setAuth(item.id, "signed-out")}
                      className={authButton(auth[item.id] === "signed-out")}
                    >
                      Needs login
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
        </section>

        <section className="flex min-w-0 flex-col gap-4">
          {active?.hold === "approval" && (
            <div className="rounded-md border border-brass bg-raised p-4">
              <div className="flex items-start gap-3">
                <ShieldCheck className="mt-0.5 size-5 text-brass" />
                <div>
                  <p className="font-medium">Approval required</p>
                  <p className="mt-1 text-sm text-muted">
                    The graph is paused before execute. Approve to write inside the worktree, or reject to drop it.
                  </p>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => decide(true)}
                  className="min-h-11 rounded-md bg-brass px-4 text-sm font-semibold text-brass-ink"
                >
                  Approve
                </button>
                <button
                  type="button"
                  onClick={() => decide(false)}
                  className="min-h-11 rounded-md border border-line px-4 text-sm text-danger"
                >
                  Reject
                </button>
              </div>
            </div>
          )}

          {active && (active.status === "completed" || active.status === "rejected") && (
            <div className="flex flex-wrap gap-2">
              {PROVIDERS.filter((item) => item.id !== active.selected).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handoff(item.id)}
                  className="min-h-11 rounded-md border border-line px-3 text-sm"
                >
                  Hand to {item.label}
                </button>
              ))}
            </div>
          )}

          <Panel title="Live events" action={active ? <Status status={active.status} sessionId={active.sessionId} /> : null}>
            {active ? (
              <ol className="flex max-h-96 flex-col gap-3 overflow-auto pr-1">
                {active.events.map((item) => (
                  <li key={item.id} className="border-l-2 border-brass pl-3">
                    <p className="font-mono text-xs text-brass">{item.type}</p>
                    <p className="text-sm font-medium">{item.title}</p>
                    <p className="text-sm text-muted">{item.detail}</p>
                  </li>
                ))}
              </ol>
            ) : (
              <Empty
                title="No run yet"
                body="One vocabulary: session.started, message.delta, approval.required, session.completed, session.failed."
              />
            )}
          </Panel>

          <Panel title="Recent runs">
            {visible.length === 0 ? (
              <p className="text-sm text-muted">Completed and paused runs land here.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {visible.map((run) => (
                  <li key={run.id}>
                    <button
                      type="button"
                      onClick={() => selectRun(run.id)}
                      className={
                        run.id === activeId
                          ? "flex w-full min-h-11 items-center justify-between gap-3 rounded-md bg-raised px-3 text-left"
                          : "flex w-full min-h-11 items-center justify-between gap-3 rounded-md px-3 text-left hover:bg-raised"
                      }
                    >
                      <span className="truncate text-sm">{run.prompt}</span>
                      <span className="shrink-0 font-mono text-xs text-muted">{run.sessionId}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </section>

        <section className="flex min-w-0 flex-col gap-4">
          <Panel
            title="Worktree"
            action={
              active?.worktree ? (
                <span className="inline-flex items-center gap-1 font-mono text-xs text-muted">
                  <GitBranch className="size-3" />
                  {active.worktree.split("/").pop()}
                </span>
              ) : null
            }
          >
            {active && active.files.length > 0 ? (
              <ul className="flex flex-col">
                {active.files.map((item) => (
                  <li key={item.path}>
                    <button
                      type="button"
                      onClick={() => selectFile(item.path)}
                      className={
                        item.path === selectedPath
                          ? "flex min-h-11 w-full items-center rounded-md bg-bg px-2 text-left font-mono text-sm text-brass"
                          : "flex min-h-11 w-full items-center rounded-md px-2 text-left font-mono text-sm text-fg"
                      }
                    >
                      {item.path}
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="No files" body="Files appear after execute. A rejected run keeps the tape and drops the tree." />
            )}
          </Panel>

          <Panel title={file ? file.path : "File"}>
            {file ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-fg">
                {file.content}
              </pre>
            ) : (
              <p className="text-sm text-muted">Select a path to read it.</p>
            )}
          </Panel>

          <Panel title="Diff">
            {active?.diff ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-brass">
                {active.diff}
              </pre>
            ) : (
              <p className="text-sm text-muted">New files show as a unified diff against an empty tree.</p>
            )}
          </Panel>

          <Panel title="Reply">
            {active?.result ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap text-sm leading-relaxed text-fg">
                {active.result}
              </pre>
            ) : (
              <p className="text-sm text-muted">Agent reply appears here after the run finishes.</p>
            )}
          </Panel>
        </section>
      </div>

      <section className="px-4 pb-10 sm:px-6">
        <Panel title="Usage ledger">
          {visible.some((run) => run.status === "completed" || run.status === "rejected" || run.status === "failed") ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="font-mono text-xs text-muted">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Task</th>
                    <th className="py-2 pr-3 font-medium">Provider</th>
                    <th className="py-2 pr-3 font-medium">Prompt</th>
                    <th className="py-2 pr-3 font-medium">Completion</th>
                    <th className="py-2 pr-3 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {visible
                    .filter((run) => run.status === "completed" || run.status === "rejected" || run.status === "failed")
                    .map((run) => (
                      <tr key={run.id} className="border-t border-line">
                        <td className="max-w-56 truncate py-3 pr-3">{run.prompt}</td>
                        <td className="py-3 pr-3 font-mono text-xs">{run.selected}</td>
                        <td className="py-3 pr-3 font-mono text-xs">
                          {run.usage.prompt_tokens ?? "—"}
                        </td>
                        <td className="py-3 pr-3 font-mono text-xs">
                          {run.usage.completion_tokens ?? "—"}
                        </td>
                        <td className="py-3 pr-3 font-mono text-xs text-muted">{run.usage.source}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="Ledger is empty"
              body="Token counts are recorded only when the stream actually includes them. Otherwise the row stays null, with the source marked unavailable."
            />
          )}
        </Panel>
      </section>
    </main>
  );
}

function Panel({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-md border border-line bg-surface p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium tracking-wide text-muted">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Status({ status, sessionId }: { status: RunStatus; sessionId: string }) {
  const label =
    status === "interrupted"
      ? "paused"
      : status === "completed"
        ? "done"
        : status === "rejected"
          ? "rejected"
          : status === "failed"
            ? "failed"
            : "running";
  const tone = status === "rejected" || status === "failed" ? "text-danger" : "text-brass";
  return (
    <span className={`font-mono text-xs ${tone}`}>
      {label} · {sessionId}
    </span>
  );
}

function authButton(on: boolean) {
  return on
    ? "min-h-11 rounded-md bg-brass text-sm font-medium text-brass-ink"
    : "min-h-11 rounded-md border border-line text-sm text-fg";
}

function Empty({ title, body }: { title: string; body: string }) {
  return (
    <div className="rounded-md border border-dashed border-line px-3 py-6">
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-sm text-muted">{body}</p>
    </div>
  );
}
