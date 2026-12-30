export type ProviderId = "openai" | "anthropic" | "xai";
export type Policy = "ask" | "auto" | "full";
export type RunStatus = "running" | "interrupted" | "completed" | "rejected" | "failed";
export type AuthState = "unknown" | "signed-in" | "signed-out";
export type Hold = "approval" | "operator" | "dropped" | null;
export type Phase = "started" | "routed" | "workspace" | "approval" | "execute" | "done";

export type Turn = {
  id: string;
  role: "operator" | "agent";
  provider: ProviderId | null;
  text: string;
};

export type Project = {
  id: string;
  name: string;
  instructions: string;
  turns: Turn[];
};

export type ProviderCard = {
  id: ProviderId;
  label: string;
  tool: string;
  version: string;
  binary: string;
  note: string;
};

export type LogEvent = {
  id: string;
  type: string;
  title: string;
  detail: string;
};

export type WorkFile = {
  path: string;
  content: string;
};

export type Usage = {
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  source: "event" | "unavailable";
};

export type Run = {
  id: string;
  threadId: string | null;
  prompt: string;
  preferred: ProviderId | "";
  selected: ProviderId;
  policy: Policy;
  status: RunStatus;
  events: LogEvent[];
  files: WorkFile[];
  diff: string;
  usage: Usage;
  worktree: string;
  sessionId: string;
  projectId: string;
  context: string;
  phase: Phase;
  hold: Hold;
  approvalNote: string | null;
  result: string;
};
