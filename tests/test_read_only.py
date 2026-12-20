"""Offline CLI and dispatch checks for inspection sessions."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from nakedagent import cli, loop
from nakedagent.tools import tool_read


class TestReadOnly(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        self.note = self.workspace / "note.txt"
        self.note.write_text("example text", encoding="utf-8")
        self.args = ["-w", str(self.workspace), "--read-only"]

    def test_one_shot_dispatch_uses_only_builtin_read(self):
        reply = (
            "```READ note.txt\n```\n"
            "```write note.txt\nchanged\n```\n"
            "```PATCH note.txt\nignored\n```\n"
            "```shell\nignored\n```\n"
            "```custom\nignored\n```"
        )
        with (
            patch.object(loop, "load_plugins") as plugins,
            patch.object(loop.llm, "chat", side_effect=[reply, "done"]) as chat,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(cli.main([*self.args, "inspect"]), 0)
        plugins.assert_not_called()
        self.assertEqual(chat.call_count, 2)
        messages = chat.call_args.args[0]
        system = messages[0]["content"]
        self.assertIn("read-only", system)
        self.assertIn("```read ", system)
        self.assertNotIn("patch", system)
        self.assertNotIn("```write", system)
        self.assertNotIn("```shell", system)
        results = [msg["content"] for msg in messages if msg["role"] == "user"]
        self.assertIn("[READ output]\nexample text", results)
        for name in ("write", "PATCH", "shell", "custom"):
            self.assertIn(f"[{name} output]\nError: unknown tool '{name}'.", results)
        self.assertEqual(self.note.read_text(encoding="utf-8"), "example text")
        self.assertEqual(list(self.workspace.iterdir()), [self.note])

    def test_interactive_mode_keeps_same_policy_across_turns(self):
        with (
            patch("builtins.input", side_effect=["first", "second", EOFError]),
            patch.object(loop, "load_plugins") as plugins,
            patch.object(loop, "_run_until_done") as run_turn,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(cli.main(self.args), 0)
        plugins.assert_not_called()
        self.assertEqual(run_turn.call_count, 2)
        for call in run_turn.call_args_list:
            self.assertEqual(call.kwargs["tools"], {"read": tool_read})
            self.assertIn("read-only", call.args[0][0]["content"])

    def test_refuses_incompatible_options_before_effects(self):
        log = self.workspace / "session.jsonl"
        log.write_bytes(b"previous")
        with (
            patch.object(loop, "load_plugins") as plugins,
            patch.object(loop.llm, "chat") as chat,
            patch("nakedagent.driver.run_functional") as driver,
            patch("builtins.input", side_effect=EOFError) as ask,
        ):
            for options in (
                ["--trust-plugins"],
                ["--trust-workspace-plugins"],
                ["--allow-shell"],
                ["--shell-allowlist", "demo"],
                ["--shell-allowlist", "  "],
                ["--event-log", str(log)],
                ["--resume", str(log)],
            ):
                for prompt in ([], ["inspect"]):
                    with self.subTest(options=options, prompt=prompt), redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(cli.main([*self.args, *options, *prompt]), 1)
                        self.assertIn("--read-only", err.getvalue())
        for effect in (plugins, chat, driver, ask):
            effect.assert_not_called()
        self.assertEqual(log.read_bytes(), b"previous")

    def test_cli_rejects_explicit_permissions_before_selecting_a_loop(self):
        with patch.object(cli, "run") as once, patch.object(cli, "run_interactive") as interactive:
            for option in ("--allow-shell", "--trust-plugins", "--trust-workspace-plugins"):
                with self.subTest(option=option), redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main([*self.args, option]), 1)
                    self.assertEqual(cli.main([*self.args, option, "inspect"]), 1)
        once.assert_not_called()
        interactive.assert_not_called()

    def test_builtin_read_protects_workspace_metadata(self):
        registry = loop._build_tools(self.workspace, read_only=True)
        for folder in (".git", ".nakedagent"):
            target = self.workspace / folder / "example.txt"
            target.parent.mkdir()
            target.write_text("fixture contents", encoding="utf-8")
            for name in (folder, f"{folder}/example.txt"):
                with self.subTest(name=name):
                    result = registry["read"](name, "", self.workspace)
                    self.assertEqual(result, f"Error: {name} is in protected directory '{folder}'.")
        (self.workspace / ".github").mkdir()
        self.assertIn("is a directory", tool_read(".github", "", self.workspace))

    def test_builtin_read_checks_resolved_path(self):
        folder = self.workspace / ".nakedagent"
        folder.mkdir()
        try:
            (self.workspace / "alias").symlink_to(folder, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertIn("protected directory", tool_read("alias", "", self.workspace))

    def test_no_long_option_abbreviations(self):
        with patch.object(cli, "run") as run, redirect_stderr(io.StringIO()):
            for option in ("--allow-sh", "--trust-workspace", "--read-on"):
                with self.subTest(option=option), self.assertRaises(SystemExit) as exc:
                    cli.main([option, "inspect"])
                self.assertEqual(exc.exception.code, 2)
        run.assert_not_called()

    def test_registry_is_fresh_and_ignores_custom_overrides(self):
        with patch.dict(loop.TOOLS, {"read": Mock(), "extra": Mock()}):
            first = loop._build_tools(self.workspace, read_only=True)
            self.assertEqual(first, {"read": tool_read})
            first.clear()
            self.assertEqual(loop._build_tools(self.workspace, read_only=True), {"read": tool_read})

    def test_default_mode_still_uses_normal_registry_and_prompt(self):
        with (
            patch.object(loop, "load_plugins", return_value=dict(loop.TOOLS)) as plugins,
            patch.object(loop, "_run_until_done") as run_turn,
        ):
            self.assertEqual(cli.main(["-w", str(self.workspace), "inspect"]), 0)
        plugins.assert_called_once_with(self.workspace.resolve(), trust_workspace=False)
        self.assertEqual(run_turn.call_args.args[0][0]["content"], loop.SYSTEM_PROMPT)
        self.assertEqual(set(run_turn.call_args.kwargs["tools"]), {"read", "write", "patch", "shell"})
