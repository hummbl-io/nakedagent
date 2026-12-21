# nakedagent

<p align="center">
  <img src="docs/demo.gif" alt="nakedagent reading app.py, recovering from a wrong tool call, and patching the greeting — live session with qwen3.5:9b via Ollama" width="720">
</p>

*A real recorded session: the agent reads `app.py`, hits a wrong tool call, recovers,
and patches the file — unedited transcript, qwen3.5:9b via Ollama. The GIF's typing
animation is presentation timing; every line is from
[`docs/demo-transcript.txt`](docs/demo-transcript.txt).*

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23001340.svg)](https://doi.org/10.5281/zenodo.23001340)

Archival preprint DOI — not peer review, independent validation, or a DOI for the revised living manuscript.

A coding agent with **no third-party Python runtime dependencies**.
The agent uses Python 3.10+ and its standard library. Live coding sessions
also need a model service, such as Ollama.

## Try it offline

From a clone of this repository, run:

```bash
python -m examples.replay_demo
```

This synthetic demo writes a temporary event log, verifies it, changes one
record, and shows that replay rejects the change. It needs no model, API key,
network connection, or plugins, and removes its temporary files on exit.
It demonstrates log consistency, not authentication or proof that external
actions occurred. For a live coding session, see **Quick start** below.

With a model service running, the interactive session looks like this:

```
$ python -m nakedagent
nakedagent -- workspace: /home/you/myproject -- model: qwen2.5-coder:7b
Ctrl-D to exit.

> add a .gitignore for a Python project
```

## Why

nakedagent keeps the Python dependency surface small: `urllib` + `json` +
`subprocess` + `re`, all from the standard library, drive the tool-use loop.
You can read the implementation and replay recorded transitions without
installing provider SDKs. Python, the model service, and any tools or plugins
you enable still have their own security and maintenance requirements.

## What you get for that

- **Tools**: `shell`, `read`, `write`, `patch` (search/replace edits, aider's
  simplest edit format). That's the whole *foundation* tool surface.
  `shell` is confirmation-first in interactive mode and requires `--allow-shell`
  and a matching `--shell-allowlist` entry in non-interactive mode.
- **Model backend**: [Ollama](https://ollama.com) by default — local-first,
  no API key required to try it. For models too large to run locally,
  `--api openai` speaks the OpenAI-compatible format that hosted APIs,
  vLLM/LM Studio and gateways share (see below).
- **Tool-call format**: the model writes a fenced code block whose language
  tag is the tool name; nakedagent parses it out of the response text after
  each turn. Works with any model that can write a code fence — no dependency
  on a provider's native function-calling API.
- **Plugins**: drop a `.py` file in `.nakedagent/plugins/` (repo-local,
  requires `--trust-workspace-plugins`) or `~/.nakedagent/plugins/`
  (user-global, loaded by default) that defines a `TOOLS` dict (add or
  override tools) and/or a `DISABLE` list (remove tools entirely). A read-only
  configuration of the built-in tools disables `shell`, `write`, and `patch`.
  Each tool carries a `.usage` attribute that controls its prompt example,
  so a plugin replacing a tool replaces its syntax too. No registration,
  no framework — see
  [`DOCTRINE.md`](DOCTRINE.md) for the omakase framing. Repo-local plugins
  are off by default because they execute with your privileges — only pass
  the flag in workspaces you trust.

See [`docs/architecture/architecture.md`](docs/architecture/architecture.md) for how the loop and tool
parser work, including what was learned from reading gptme's and aider's
actual source before writing this.

## Quick start

```bash
git clone https://github.com/hummbl-io/nakedagent.git
cd nakedagent
ollama pull qwen2.5-coder:7b   # or any model you like
python -m nakedagent           # interactive
python -m nakedagent "explain what this repo does"   # one-shot
```

### Inspect a workspace with the Python CLI

Run from a trusted nakedagent checkout. Point `-w` at a separate workspace
whose contents you are willing to share with the configured model.

```bash
python -B -m nakedagent --read-only -w /path/to/project "Explain the project structure"
python -B -m nakedagent --read-only -w /path/to/project
```

Both one-shot and interactive sessions expose only the built-in `read` tool.
The agent skips user and workspace plugins, including any custom read filters.
Requests for shell access, edits or custom tools are rejected at dispatch.
The model can still receive file contents and directory listings. Keep secrets
out of the selected workspace. In both regular and read-only sessions, the
built-in read tool lists directories and accepts regular files up to 8 MiB.
Results are shortened after 8,000 characters.

Read-only sessions reject `--allow-shell`, `--shell-allowlist`, either plugin
trust flag, `--event-log` and `--resume`. Use complete long option names in
scripts. The Python CLI no longer accepts abbreviated long options.

### Larger models

Small local models get the loop running; bigger models make it good. Point
nakedagent at any OpenAI-compatible server. The key comes from an
environment variable (`--api-key-env`, default `OPENAI_API_KEY`), never a flag:

```bash
# hosted API
OPENAI_API_KEY=... python -m nakedagent --api openai --host https://api.openai.com/v1 -m <model>

# self-hosted (vLLM, LM Studio) — no key needed
python -m nakedagent --api openai --host http://localhost:8000/v1 -m <model>
```

## Shell safety for automation

Without `--allow-shell`, the built-in shell asks for confirmation when standard
input is a terminal and denies commands otherwise. With `--allow-shell`, only
commands matching an allowed prefix can run. This skips confirmation even
when a terminal is attached.

```bash
python -m nakedagent "run project checks" --allow-shell --shell-allowlist "git status" --shell-allowlist "ls"
```

`--shell-allowlist` is prefix-based. If you pass `--allow-shell` with an empty
allowlist, all non-interactive shell commands are blocked.

No `pip install` step. That's not an oversight — `nakedagent/` only imports
the standard library, so running it in place works.

## Tamper-evident event log + replay

One-shot runs can go through the functional lane — the agent is a pure Mealy
machine (`functional.agent_reducer`: `(state, event) -> (state, actions)`),
and a thin driver (`driver.py`) performs the actual model/tool IO while
appending every event to a JSONL log:

```bash
python -m nakedagent "add a .gitignore" --event-log run.jsonl
```

Each logged event carries the Merkle state hash *after* that transition, so
the trace is a tamper-evident receipt. It detects stale or inconsistent edits
to that record; it does not authenticate who wrote it, prove external tool
effects occurred, or prevent a coherent rewrite. Replay reconstructs the run
with zero model calls and verifies the whole chain:

```bash
python -m nakedagent.replay run.jsonl
# PASS run.jsonl: verified 5 events (1 tool results); final hash 6d1e0965…
```

## Status

MVP. Two wire formats (Ollama native + OpenAI-compatible), four foundation
tools, no streaming UI. The plugin
seam is the one extension surface — see [`DOCTRINE.md`](DOCTRINE.md).
Went through two independent peer reviews (headless GLM-5.2, and a
separately-running devin session, both 2026-09-09) before this first push —
between them they found five real bugs, all fixed with regression tests,
documented in [`docs/architecture/architecture.md`](docs/architecture/architecture.md) alongside what's
still genuinely not here and why.

## Research & Citation

If you use nakedagent in academic research or want to study its architecture, please cite our research paper:

> Reuben Bowlby, **"NakedAgent: Standard-Library Coding Agents with Explicit Effect Boundaries and Offline Replay"**, living manuscript in [`paper/`](paper/), 2026. The earlier Zenodo deposit is archival and does not reflect the revised claim scope.

Preprint PDF and LaTeX sources are available under [`paper/`](paper/). For machine-readable citation metadata, see [`CITATION.cff`](CITATION.cff).

## License

MIT. See [LICENSE](LICENSE).
