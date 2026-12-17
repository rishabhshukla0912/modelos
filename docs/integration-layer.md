# Integration layer notes

## Proving the adapters

1. Install official CLIs and authenticate them outside ModelOS.
2. Replace stub `health()` and `authenticate()` methods with real version checks
   and non-secret auth probes.
3. Implement `start()` / `stream()` using the provider’s supported protocol
   (Codex App Server, Claude Code structured output, Grok ACP).
4. Normalize every provider event into the vocabulary in
   `observability/events/`.
5. Add a failure-injection test: kill the provider process mid-stream and
   confirm task state is preserved.

## Safety checklist

- Never log raw tokens or credentials.
- Bind only to 127.0.0.1.
- Require explicit workspace registration before any file or terminal access.
- Keep approval policies in front of destructive commands.
