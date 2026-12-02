"""Offline paper evidence: source inventory and replay-boundary counterexamples.

Run from the repository root: python paper/check_claims.py
Uses synthetic events, a stub model and stub tool; never loads plugins, calls a
provider, executes a shell tool, or changes runtime source. Temporary logs are
deleted on exit. Passing is evidence about these cases, not a security proof.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


if TYPE_CHECKING:
    from nakedagent.functional import AgentEvent

MANIFEST_PATH = Path(__file__).resolve().with_name("evidence-manifest-v0.2.0.json")
MANIFEST_SNAPSHOT = "nakedagent-0.2.0-source-evidence"
MANIFEST_VERSION = 1


def source_paths(root: Path = ROOT) -> list[Path]:
    paths = sorted((root / "nakedagent").rglob("*.py"))
    paths.append(root / "pyproject.toml")
    return paths


def sha256_lf(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def build_manifest(root: Path = ROOT) -> dict:
    files = {}
    for path in source_paths(root):
        relative = path.relative_to(root).as_posix()
        files[relative] = sha256_lf(path)
    return {
        "version": MANIFEST_VERSION,
        "snapshot": MANIFEST_SNAPSHOT,
        "normalization": "sha256 of file bytes after CRLF-to-LF normalization",
        "files": files,
    }


def write_manifest(path: Path = MANIFEST_PATH, root: Path = ROOT) -> None:
    data = json.dumps(build_manifest(root), indent=2, sort_keys=True) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    files = data.get("files") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or type(data.get("version")) is not int
        or data.get("version") != MANIFEST_VERSION
        or not isinstance(files, dict)
        or "pyproject.toml" not in files
    ):
        raise ValueError(f"unsupported evidence manifest schema: {path}")
    if data.get("snapshot") != MANIFEST_SNAPSHOT:
        raise ValueError(f"unexpected evidence manifest snapshot: {path}")
    return data


def compare_source_manifest(root: Path, manifest: dict) -> tuple[dict, list[str], list[str], list[str]]:
    expected = manifest["files"]
    current = {}
    for path in source_paths(root):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        current[relative] = sha256_lf(path)

    source_matches = {
        relative: {
            "sha256_lf": digest,
            "matches_manifest": expected.get(relative) == digest,
        }
        for relative, digest in sorted(current.items())
    }
    missing = sorted(path for path in expected if path not in current)
    unexpected = sorted(path for path in current if path not in expected)
    mismatched = sorted(
        path for path in current
        if path in expected and current[path] != expected[path]
    )
    return source_matches, missing, unexpected, mismatched


def make_log(path: Path, events: list[AgentEvent]) -> str:
    from nakedagent.eventlog import open_log
    from nakedagent.functional import AgentState, agent_reducer

    system = "Synthetic paper claim check; no external effects."
    policy = {"model": "stub", "workspace": "synthetic", "extra": {}}
    state = AgentState.initial(system, policy=policy)
    writer = open_log(path, system_prompt=system, model="stub", workspace="synthetic", extra={})
    try:
        for event in events:
            state, _ = agent_reducer(state, event)
            writer.write_event(event, state.current_hash())
    finally:
        writer.close(state.step_count, state.current_hash(), state.is_terminal,
                     state.terminal_reason, state.suspended)
    return state.current_hash()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="regenerate the checked-in source evidence manifest before validating it",
    )
    args = parser.parse_args(argv)

    if args.write_manifest:
        write_manifest()

    failures: list[str] = []
    try:
        manifest = load_manifest()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        manifest = {"snapshot": MANIFEST_SNAPSHOT, "files": {}}
        source_matches, missing, unexpected, mismatched = {}, [], [], []
        failures.append(f"evidence manifest invalid: {exc}")
    else:
        source_matches, missing, unexpected, mismatched = compare_source_manifest(ROOT, manifest)
        if missing:
            failures.append("source missing from worktree: " + ",".join(missing))
        if unexpected:
            failures.append("source missing from evidence manifest: " + ",".join(unexpected))
        if mismatched:
            failures.append("source differs from evidence manifest: " + ",".join(mismatched))

    external_imports: list[str] = []
    checks = {}

    if not failures:
        imports: set[str] = set()
        for path in source_paths():
            if path.suffix != ".py":
                continue
            relative = path.relative_to(ROOT).as_posix()
            try:
                tree = ast.parse(path.read_bytes())
            except SyntaxError as exc:
                failures.append(f"source syntax error: {relative}:{exc.lineno}")
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(n.name.split(".")[0] for n in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imports.add(node.module.split(".")[0])
        external_imports = sorted(imports - sys.stdlib_module_names - {"nakedagent"})
        if external_imports:
            failures.append("external static imports: " + ",".join(external_imports))

    if not failures:
        from nakedagent.driver import run_functional
        from nakedagent.functional import AgentEvent
        from nakedagent.replay import verify

        events = [AgentEvent("USER_INPUT", "Hello"),
                  AgentEvent("MODEL_REPLY", "Hello back"),
                  AgentEvent("TERMINATION", "DONE")]
        with TemporaryDirectory(prefix="nakedagent-paper-") as temp:
            work = Path(temp)
            original = work / "original.jsonl"
            first_hash = make_log(original, events)
            checks["original_accepted"] = verify(original)[0]
            duplicate = work / "duplicate.jsonl"
            checks["same_inputs_same_hash"] = make_log(duplicate, events) == first_hash

            records = [json.loads(x) for x in original.read_text(encoding="utf-8").splitlines()]
            records[2]["payload"] = "Different reply"
            stale = work / "stale.jsonl"
            stale.write_text("".join(json.dumps(x) + "\n" for x in records), encoding="utf-8")
            checks["stale_hash_edit_rejected"] = not verify(stale)[0]

            rewritten = work / "rewritten.jsonl"
            new_hash = make_log(rewritten, [events[0], AgentEvent("MODEL_REPLY", "Different reply"), events[2]])
            checks["coherent_rewrite_accepted"] = verify(rewritten)[0] and new_hash != first_hash

            orphan = work / "orphan.jsonl"
            make_log(orphan, [events[0], AgentEvent("TOOL_RESULT", "Claimed success", {"tool": "write"}), events[2]])
            checks["unrequested_tool_result_accepted"] = verify(orphan)[0]

            truncated = work / "truncated.jsonl"
            truncated.write_text("\n".join(original.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8")
            checks["missing_final_rejected"] = not verify(truncated)[0]

            post_terminal = work / "post-terminal.jsonl"
            make_log(post_terminal, events + [AgentEvent("USER_INPUT", "After termination")])
            checks["post_terminal_event_rejected"] = not verify(post_terminal)[0]

            dispatch_counts = {}
            for budget in (2, 3):
                calls: list[str] = []
                def stub_tool(args: str, content: str, workspace: Path, *, _calls=calls) -> str:
                    _calls.append(content)
                    return "synthetic result"
                def stub_model(*args, **kwargs) -> str:
                    return "```probe\nsynthetic request\n```"
                state = run_functional("Hello", "stub", work,
                                       tools={"probe": stub_tool}, llm_fn=stub_model,
                                       max_steps=budget)
                dispatch_counts[str(budget)] = len(calls)
                checks[f"budget_{budget}_step_count_terminal"] = state.step_count == budget and state.is_terminal
            checks["budget_2_dispatches_0_budget_3_dispatches_1"] = dispatch_counts == {"2": 0, "3": 1}

        if not all(checks.values()):
            failures.append("synthetic replay checks failed")
    report = {
        "manifest": MANIFEST_PATH.relative_to(ROOT).as_posix(),
        "snapshot": manifest.get("snapshot"),
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "scope": "synthetic checks; no provider, plugin, shell tool, or benchmark run",
        "external_static_imports": external_imports,
        "source": source_matches,
        "missing": missing,
        "unexpected": unexpected,
        "mismatched": mismatched,
        "checks": checks,
        "failures": failures,
        "interpretation": "The content-hash manifest delimits the inspected source snapshot. Expected coherent-rewrite and orphan-result acceptance delimit the verifier; they are not authenticated execution evidence.",
    }
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
