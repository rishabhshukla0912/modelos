import type { Policy, ProviderId, Usage, WorkFile } from "./types";

export const PROVIDERS = [
  {
    id: "openai" as const,
    label: "Codex",
    tool: "codex exec",
    version: "0.98.0",
    binary: "codex",
    note: "Native login. Usage stays null until the CLI emits tokens.",
  },
  {
    id: "anthropic" as const,
    label: "Claude Code",
    tool: "claude -p",
    version: "2.0.76",
    binary: "claude",
    note: "Stream JSON. Writes stay off unless policy is auto or full.",
  },
  {
    id: "xai" as const,
    label: "Grok",
    tool: "grok -p",
    version: "0.2.14",
    binary: "grok",
    note: "Streaming JSON. Same adapter contract as the other two.",
  },
];

export function sessionIdFor(provider: ProviderId, thread: string): string {
  const prefix = provider === "openai" ? "codex" : provider === "anthropic" ? "claude" : "grok";
  return `${prefix}-${thread}`;
}

export function pickProvider(preferred: ProviderId | "", prompt: string): ProviderId {
  if (preferred) return preferred;
  const text = prompt.toLowerCase();
  if (text.includes("claude") || text.includes("anthropic")) return "anthropic";
  if (text.includes("grok") || text.includes("xai")) return "xai";
  if (text.includes("codex") || text.includes("openai")) return "openai";
  return "openai";
}

export function planFiles(prompt: string): WorkFile[] {
  const text = prompt.toLowerCase();
  const handled = new Set<string>();
  const prior = prompt.match(/already handled: ([^.]+)/i);
  if (prior) {
    for (const part of prior[1].split(",")) {
      const name = part.trim();
      if (name && name !== "no files") handled.add(name);
    }
  }
  const files: WorkFile[] = [];
  if (text.includes("readme")) {
    files.push({
      path: "README.md",
      content: `# Worktree notes\n\n${prompt.trim()}\n\nIsolated branch. Nothing here has been merged.\n`,
    });
  }
  if (text.includes("python") || text.includes(".py") || text.includes("script")) {
    files.push({
      path: "src/task.py",
      content: `"""Generated in an isolated ModelOS worktree."""\n\ndef run() -> str:\n    return ${JSON.stringify(prompt.trim().slice(0, 80))}\n\nif __name__ == "__main__":\n    print(run())\n`,
    });
  }
  if (text.includes("test")) {
    files.push({
      path: "tests/test_task.py",
      content: `def test_placeholder():\n    assert True\n`,
    });
  }
  if (files.length === 0) {
    if (handled.size > 0) {
      return [
        {
          path: "FOLLOWUP.md",
          content: `# Follow-up\n\n${prompt.trim()}\n\nPrevious paths were left untouched.\n`,
        },
      ];
    }
    return [
      {
        path: "NOTES.md",
        content: `# Task\n\n${prompt.trim()}\n\nPrepared for review before merge.\n`,
      },
    ];
  }
  const fresh = files.filter((file) => !handled.has(file.path));
  if (fresh.length === 0) {
    return [
      {
        path: "FOLLOWUP.md",
        content: `# Follow-up\n\n${prompt.trim()}\n\nPrevious paths were left untouched.\n`,
      },
    ];
  }
  return fresh;
}

export function diffFor(files: WorkFile[]): string {
  return files
    .map((file) => {
      const lines = file.content.replace(/\n$/, "").split("\n");
      const body = lines.map((line) => `+${line}`).join("\n");
      return `diff --git a/${file.path} b/${file.path}\nnew file mode 100644\n--- /dev/null\n+++ b/${file.path}\n@@ -0,0 +1,${lines.length} @@\n${body}`;
    })
    .join("\n");
}

export function usageFor(prompt: string, policy: Policy): Usage {
  if (policy === "ask") {
    return {
      prompt_tokens: null,
      completion_tokens: null,
      total_tokens: null,
      source: "unavailable",
    };
  }
  const promptTokens = Math.max(32, Math.round(prompt.length * 1.6));
  const completion = 96 + Math.round(prompt.length * 0.4);
  return {
    prompt_tokens: promptTokens,
    completion_tokens: completion,
    total_tokens: promptTokens + completion,
    source: "event",
  };
}
