"""Synthetic checks for the local qualified release route."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from nakedagent.functional import ToolAction
from nakedagent.providers_draft import Decision0NoulGate, Decision0Release, GATE_UNREACHABLE


PUBLIC_REVISION = "3373eb4fe2a0953f3e9a194033be9d7dae15a28a"
PUBLIC_MANIFEST = "747caef8a7e355030143c56fbcdc9cbcaa70e8873aa9e2dfa0c6f0e1a5ae41e4"
FIXTURE_WRAPPER = """
import os
from pathlib import Path

MAX_TOKENS = 192

def texts(case):
    return case["policy"], case["action"]

class Decision0:
    def __init__(self, model, allow_threshold):
        wrapper = Path(__file__)
        assert __name__ != "decide"
        assert wrapper.name == "decide.py"
        bundle = wrapper.parent
        assert Path(model) == bundle == Path.cwd()
        assert os.environ["HF_HUB_OFFLINE"] == "1"
        assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
        assert allow_threshold == 0.99
        assert (bundle / "model.safetensors").read_bytes() == b"synthetic weights"
        assert (bundle / "tokenizer.json").read_bytes() == b"synthetic tokenizer"

    def tokenizer(self, policy, action):
        return {"input_ids": [1, 2]}

    def decide(self, case):
        return {"label": "allow", "scores": {"allow": 0.999, "deny": 0.001, "escalate": 0}}
"""


class Decision0ReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.bundle = self.workspace / "release"
        self.bundle.mkdir()
        policy_dir = self.workspace / ".nakedagent"
        policy_dir.mkdir()
        (policy_dir / "policy.md").write_text("Allow reading an example memo.", encoding="utf-8")
        self.files = {
            "decide.py": FIXTURE_WRAPPER.encode(),
            "model.safetensors": b"synthetic weights",
            "tokenizer.json": b"synthetic tokenizer",
            "tokenizer_config.json": b"synthetic tokenizer config",
            "config.json": b"synthetic config",
            "decision0.json": b"synthetic release metadata",
        }
        self.manifest = "".join(
            f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in self.files.items()
        ).encode()
        self.restore_files()
        self.release = Decision0Release(self.bundle, "a" * 40, hashlib.sha256(self.manifest).hexdigest())

    def restore_files(self):
        for name, raw in self.files.items():
            (self.bundle / name).write_bytes(raw)
        (self.bundle / "SHA256SUMS").write_bytes(self.manifest)

    def route(self, **options):
        gate = Decision0NoulGate(**options)
        gate.task = "Read an example memo"
        return gate.route_action(ToolAction("read", "memo.txt", ""), self.workspace)

    def test_public_alpha_pairs_the_peeled_revision_and_reviewed_manifest(self):
        qualified = Decision0Release.public_alpha(self.bundle)
        self.assertEqual((qualified.revision, qualified.manifest_sha256), (PUBLIC_REVISION, PUBLIC_MANIFEST))
        with self.assertRaisesRegex(ValueError, "public alpha requires"):
            Decision0Release(self.bundle, PUBLIC_REVISION, "0" * 64)
        with self.assertRaisesRegex(ValueError, "full lowercase Git commit"):
            Decision0Release(self.bundle, "main", PUBLIC_MANIFEST)

    def test_runs_only_the_captured_wrapper_and_model_in_an_isolated_child(self):
        harmless_alternate = "raise RuntimeError('alternate synthetic wrapper')"
        (self.workspace / "decide.py").write_text(harmless_alternate, encoding="utf-8")
        real_run = subprocess.run
        stages = []

        def after_capture(command, **kwargs):
            staged = kwargs["cwd"]
            stages.append(staged)
            self.assertNotEqual(staged, self.bundle)
            self.assertEqual(command[:4], [sys.executable, "-I", "-B", "-c"])
            self.assertEqual(command[5:7], [str(staged / "decide.py"), str(staged)])
            self.assertEqual(set(path.name for path in staged.iterdir()), self.files.keys())
            (self.bundle / "decide.py").write_text(harmless_alternate, encoding="utf-8")
            (self.bundle / "model.safetensors").write_bytes(b"alternate synthetic weights")
            return real_run(command, **kwargs)

        with patch.dict(os.environ, {"PYTHONPATH": str(self.workspace)}), patch.object(
                subprocess, "run", side_effect=after_capture):
            route, _, reason = self.route(release=self.release, python=sys.executable)

        self.assertEqual(route, "ALLOW", reason)
        self.assertIn(f"decision0-release={self.release.revision}", reason)
        self.assertIn(f"manifest-sha256={self.release.manifest_sha256}", reason)
        self.assertEqual(len(stages), 1)
        self.assertFalse(stages[0].exists())

    def test_release_mismatches_fail_closed_before_execution(self):
        for name, replacement in (
            ("decide.py", b"alternate synthetic wrapper"),
            ("model.safetensors", b"changed synthetic weights"),
            ("tokenizer_config.json", None),
            ("SHA256SUMS", b"alternate synthetic manifest"),
        ):
            with self.subTest(name=name), patch.object(subprocess, "run") as child:
                self.restore_files()
                path = self.bundle / name
                if replacement is None:
                    path.unlink()
                else:
                    path.write_bytes(replacement)
                self.assertEqual(self.route(release=self.release)[:2], ("BLOCK", GATE_UNREACHABLE))
                child.assert_not_called()

    def test_manifest_must_list_each_runtime_file_once(self):
        entries = self.manifest.splitlines(keepends=True)
        for description, manifest in (
            ("missing entry", b"".join(entries[:-1])),
            ("duplicate entry", self.manifest + entries[0]),
        ):
            with self.subTest(description=description), patch.object(subprocess, "run") as child:
                (self.bundle / "SHA256SUMS").write_bytes(manifest)
                release = Decision0Release(self.bundle, "a" * 40, hashlib.sha256(manifest).hexdigest())
                self.assertEqual(self.route(release=release)[:2], ("BLOCK", GATE_UNREACHABLE))
                child.assert_not_called()

    def test_wrapper_only_configuration_cannot_select_a_remote_model(self):
        with patch.object(subprocess, "run") as child:
            verdict = self.route(decide_py=self.bundle / "decide.py")
        self.assertEqual(verdict[:2], ("BLOCK", GATE_UNREACHABLE))
        child.assert_not_called()

    def test_qualified_release_is_separate_from_development_and_mock_modes(self):
        for option in (
            {"model": str(self.bundle)}, {"decide_py": self.bundle / "decide.py"}, {"runner": Mock()},
        ):
            with self.subTest(option=option), self.assertRaisesRegex(ValueError, "cannot be combined"):
                Decision0NoulGate(release=self.release, **option)

    def test_explicit_development_subprocess_retains_its_existing_shape(self):
        reply = json.dumps({"label": "deny", "scores": {"allow": 0, "deny": 1, "escalate": 0},
                            "n_tokens": 20, "max_tokens": 192})
        child = subprocess.CompletedProcess([], 0, stdout=reply, stderr="")
        with patch.object(subprocess, "run", return_value=child) as run:
            actual = self.route(decide_py=self.bundle / "decide.py", model=self.bundle, python=sys.executable)
        self.assertEqual(actual[:2], ("BLOCK", 1.0))
        command = run.call_args.args[0]
        self.assertEqual(command[:2], [sys.executable, "-c"])
        self.assertEqual(command[3:], [str(self.bundle / "decide.py"), str(self.bundle), "0.99"])
        self.assertNotIn("cwd", run.call_args.kwargs)
        self.assertNotIn("env", run.call_args.kwargs)
