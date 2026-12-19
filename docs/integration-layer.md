# Integration layer

The current transport is the official non-interactive CLI for each provider.

Codex App Server and Grok ACP are the next transports. They sit behind the same `ProviderAdapter` contract (`health`, `authenticate`, `start`, `stream`, `interrupt`, `get_usage`). Replacing the subprocess launch does not change the API or the console.

## Auth

`authenticate()` runs a native status command and returns `authenticated: true | false | null`. It does not return command output, tokens, or account identifiers.

## Recovery

If a provider process dies, the run is marked failed and the worktree is kept. `POST /workflows/{thread_id}/recover` starts execute again on that worktree. It does not create a second tree.
