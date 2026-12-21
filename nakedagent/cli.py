"""nakedagent -- a zero-dependency terminal coding agent."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from . import __version__
from .llm import APIS, DEFAULT_API_KEY_ENV, DEFAULT_HOST, LLMError
from .loop import run, run_interactive


def finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise argparse.ArgumentTypeError("value must be finite")
    return parsed


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="nakedagent", description=__doc__, allow_abbrev=False)
    p.add_argument("prompt", nargs="?", help="run once with this prompt, then exit")
    p.add_argument("-m", "--model", default="qwen2.5-coder:7b", help="model name or Ollama tag")
    p.add_argument("-w", "--workspace", type=Path, default=Path.cwd())
    p.add_argument(
        "--host",
        default=None,
        help=(
            f"model server URL (default: {DEFAULT_HOST} for ollama; required for "
            "--api openai, including the version path, e.g. https://api.openai.com/v1)"
        ),
    )
    p.add_argument(
        "--api",
        choices=APIS,
        default="ollama",
        help="wire format: ollama (local, default) or openai (any OpenAI-compatible server)",
    )
    p.add_argument(
        "--temperature",
        type=finite_float,
        default=None,
        metavar="T",
        help="sampling temperature for the model (default: the server's own default)",
    )
    p.add_argument(
        "--api-key-env",
        default=DEFAULT_API_KEY_ENV,
        metavar="VAR",
        help=(
            "environment variable holding the API key for --api openai "
            f"(default: {DEFAULT_API_KEY_ENV}); the key itself is never a flag"
        ),
    )
    p.add_argument(
        "--read-only",
        action="store_true",
        help=(
            "Offer only the built-in read tool and skip all plugins. "
            "Incompatible with shell permissions, plugin trust, --event-log and --resume. "
            "File contents can still reach the model."
        ),
    )
    p.add_argument(
        "--allow-shell",
        action="store_true",
        help="Use the shell allowlist instead of confirmation, even with a terminal attached.",
    )
    p.add_argument(
        "--shell-allowlist",
        action="append",
        default=[],
        metavar="PATTERN",
        help=(
            "Allowed shell command prefixes when --allow-shell is set. "
            "Repeatable. Example: --shell-allowlist 'git status' "
            "--shell-allowlist 'ls'"
        ),
    )
    p.add_argument(
        "--shell-timeout",
        type=int,
        default=120,
        help="Timeout in seconds for shell tool execution.",
    )
    p.add_argument(
        "--trust-plugins",
        action="store_true",
        help=(
            "Load <workspace>/.nakedagent/plugins/*.py at startup. "
            "Disabled by default to prevent arbitrary code execution on "
            "untrusted repositories. Alias of --trust-workspace-plugins."
        ),
    )
    p.add_argument(
        "--trust-workspace-plugins",
        action="store_true",
        help=(
            "Load <workspace>/.nakedagent/plugins/*.py at startup. Off by "
            "default: workspace plugins are repo-controlled code running with "
            "your privileges. Only set this in workspaces you trust. "
            "User-global ~/.nakedagent/plugins/ loads unless --read-only is set."
        ),
    )
    p.add_argument(
        "--event-log",
        type=Path,
        metavar="PATH",
        help=(
            "Run through the functional driver and append every agent event "
            "to a JSONL log at PATH. One-shot mode only. Verify with "
            "`python -m nakedagent.replay PATH`."
        ),
    )
    p.add_argument(
        "--resume",
        type=Path,
        metavar="PATH",
        help=(
            "Resume a suspended event log at PATH: replay-verify the recorded "
            "prefix, then feed PROMPT as the human verdict that lifts the "
            "suspension. PATH is reused as the event log — the suspended "
            "trailer is replaced, the Merkle chain continues."
        ),
    )
    p.add_argument("--version", action="version", version=__version__)
    args = p.parse_args(argv)

    workspace = args.workspace.resolve()
    shell_allowlist = tuple(
        pattern.strip() for pattern in args.shell_allowlist if pattern.strip()
    )
    if args.shell_timeout <= 0:
        print("error: --shell-timeout must be greater than 0", file=sys.stderr)
        return 1
    if args.read_only and (args.event_log or args.resume):
        print("error: --read-only cannot write an event log or resume one", file=sys.stderr)
        return 1
    if args.read_only and (args.allow_shell or args.shell_allowlist):
        print("error: --allow-shell and --shell-allowlist are incompatible with --read-only", file=sys.stderr)
        return 1
    if args.read_only and (args.trust_plugins or args.trust_workspace_plugins):
        print("error: --read-only cannot load plugins", file=sys.stderr)
        return 1
    if args.event_log and not args.prompt:
        print("error: --event-log requires a one-shot prompt", file=sys.stderr)
        return 1
    if args.resume and not args.prompt:
        print("error: --resume requires PROMPT as the verdict input", file=sys.stderr)
        return 1
    if args.resume and args.event_log and args.resume != args.event_log:
        print("error: --resume reuses the same path as --event-log; pass only --resume", file=sys.stderr)
        return 1
    host = args.host
    if host is None:
        if args.api != "ollama":
            # No default: silently sending a prompt (and a key) to a server
            # the user didn't name is worse than asking.
            print("error: --api openai needs --host (e.g. https://api.openai.com/v1)", file=sys.stderr)
            return 1
        host = DEFAULT_HOST
    llm_options = {}
    if args.api != "ollama":
        llm_options = {"api": args.api, "api_key_env": args.api_key_env}
    if args.temperature is not None:
        llm_options["temperature"] = args.temperature
    # Plugin trust: two flag spellings, one opt-in. `trust_plugins` always
    # rides along; `trust_workspace_plugins` is forwarded only when a trust
    # flag was actually given -- downstream defaults govern otherwise.
    tool_options: dict = {"trust_plugins": args.trust_plugins}
    if args.trust_plugins or args.trust_workspace_plugins:
        tool_options["trust_workspace_plugins"] = args.trust_workspace_plugins
    if args.read_only:
        tool_options["read_only"] = True
    try:
        if args.prompt:
            if args.event_log or args.resume:
                # Deferred import keeps `nakedagent.driver.run_functional`
                # patchable at call time (the CLI tests mock it there).
                from .driver import run_functional

                run_functional(
                    args.prompt,
                    args.model,
                    workspace,
                    host,
                    event_log_path=args.resume or args.event_log,
                    allow_shell=args.allow_shell,
                    shell_allowlist=shell_allowlist,
                    shell_timeout=args.shell_timeout,
                    llm_options=llm_options,
                    resume_from=args.resume,
                    **tool_options,
                )
            else:
                run(
                    args.prompt,
                    args.model,
                    workspace,
                    host,
                    allow_shell=args.allow_shell,
                    shell_allowlist=shell_allowlist,
                    shell_timeout=args.shell_timeout,
                    llm_options=llm_options,
                    **tool_options,
                )
        else:
            run_interactive(
                args.model,
                workspace,
                host,
                allow_shell=args.allow_shell,
                shell_allowlist=shell_allowlist,
                shell_timeout=args.shell_timeout,
                llm_options=llm_options,
                **tool_options,
            )
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError) as e:
        # Resume refusals and eventlog integrity failures land here.
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
