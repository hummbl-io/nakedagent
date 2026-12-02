import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("paper_check_claims", ROOT / "paper" / "check_claims.py")
check_claims = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_claims)


class TestPaperEvidenceManifest(unittest.TestCase):
    def test_current_source_matches_checked_in_manifest(self):
        manifest = check_claims.load_manifest()
        _matches, missing, unexpected, mismatched = check_claims.compare_source_manifest(ROOT, manifest)
        self.assertEqual(missing, [])
        self.assertEqual(unexpected, [])
        self.assertEqual(mismatched, [])

    def test_compare_detects_mismatch_and_unexpected_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            manifest = check_claims.build_manifest(root)

            (package / "a.py").write_text("VALUE = 2\n", encoding="utf-8")
            (package / "new.py").write_text("NEW = True\n", encoding="utf-8")
            subpackage = package / "subpackage"
            subpackage.mkdir()
            (subpackage / "injected.py").write_text("INJECTED = True\n", encoding="utf-8")
            _matches, missing, unexpected, mismatched = check_claims.compare_source_manifest(root, manifest)

            self.assertEqual(missing, [])
            self.assertEqual(unexpected, ["nakedagent/new.py", "nakedagent/subpackage/injected.py"])
            self.assertEqual(mismatched, ["nakedagent/a.py"])

    def test_manifest_writer_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\r\n", encoding="utf-8", newline="")
            (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            first = root / "first.json"
            second = root / "second.json"
            check_claims.write_manifest(first, root)
            check_claims.write_manifest(second, root)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_checker_has_no_git_object_dependency(self):
        source = (ROOT / "paper" / "check_claims.py").read_text(encoding="utf-8")
        self.assertNotIn("git show", source)
        self.assertNotIn("subprocess", source)


if __name__ == "__main__":
    unittest.main()
