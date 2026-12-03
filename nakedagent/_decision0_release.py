"""Qualify an operator-provisioned Decision-0 release without contacting a model registry."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Iterator


# Peeled public v0.1.1 commit and reviewed SHA256SUMS for that exact revision.
ALPHA_REVISION = "3373eb4fe2a0953f3e9a194033be9d7dae15a28a"
ALPHA_MANIFEST_SHA256 = "747caef8a7e355030143c56fbcdc9cbcaa70e8873aa9e2dfa0c6f0e1a5ae41e4"
_RELEASE_FILES = (
    "decide.py", "config.json", "decision0.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors",
)


@dataclass(frozen=True)
class Decision0Release:
    """Local bundle and immutable pins supplied from the operator's reviewed release record."""

    directory: str | Path
    revision: str
    manifest_sha256: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{40}", self.revision):
            raise ValueError("Decision-0 release revision must be a full lowercase Git commit ID")
        if not re.fullmatch(r"[0-9a-f]{64}", self.manifest_sha256):
            raise ValueError("Decision-0 release manifest pin must be a lowercase SHA-256 digest")
        if self.revision == ALPHA_REVISION and self.manifest_sha256 != ALPHA_MANIFEST_SHA256:
            raise ValueError("Decision-0 public alpha requires its pinned manifest SHA-256")

    @classmethod
    def public_alpha(cls, directory: str | Path) -> Decision0Release:
        return cls(directory, ALPHA_REVISION, ALPHA_MANIFEST_SHA256)

    @contextmanager
    def snapshot(self) -> Iterator[Path]:
        """Copy and verify the exact bytes the scorer will open in an owned temporary directory."""
        source = Path(self.directory)
        raw = (source / "SHA256SUMS").read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.manifest_sha256:
            raise ValueError("Decision-0 release manifest differs from its reviewed digest")
        entries = {}
        for line in raw.decode("utf-8").splitlines():
            parts = line.split(maxsplit=1)
            if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]) or parts[1] in entries:
                raise ValueError("invalid or duplicate Decision-0 release manifest entry")
            entries[parts[1]] = parts[0]
        if not set(_RELEASE_FILES).issubset(entries):
            raise ValueError("Decision-0 release manifest lacks required runtime files")

        with TemporaryDirectory(prefix="nakedagent-decision0-release-") as directory:
            staged = Path(directory)
            for name in _RELEASE_FILES:
                digest = hashlib.sha256()
                with (source / name).open("rb") as original, (staged / name).open("xb") as copy:
                    while chunk := original.read(1024 * 1024):
                        copy.write(chunk)
                        digest.update(chunk)
                if digest.hexdigest() != entries[name]:
                    raise ValueError(f"Decision-0 release file differs from its reviewed digest: {name}")
            yield staged
