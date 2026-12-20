# Security Policy

## Reporting a Vulnerability

Email [reuben@hummbl.io](mailto:reuben@hummbl.io) privately under the
[HUMMBL security policy](https://github.com/hummbl-io/.github/blob/main/SECURITY.md).
Expect an initial response within 48 hours. Keep security reports out of public
issues, discussions and pull requests.

Include the affected revision, operating system, Python version, expected and
observed behavior, and potential impact. Use a synthetic workspace and a mock
model response where possible. Omit API keys, private endpoints, real prompts,
workspace contents and raw event logs.

## Trust boundaries

- **Workspace plugins**: `<repo>/.nakedagent/plugins/*.py` files are NOT loaded by default — they are repo-controlled Python executed with the operator's privileges. Only pass `--trust-workspace-plugins` in workspaces you trust. User-global `~/.nakedagent/plugins/` is operator-owned and always loads.
- **Untrusted repos**: run nakedagent in untrusted clones without `--trust-workspace-plugins` (the default). Clone-and-inspect is a primary use case; the plugin seam must not become a `setup.py`-style code-execution vector.
- **Shell tool**: non-interactive shell execution requires `--allow-shell` plus a prefix-based `--shell-allowlist`.

## License

MIT - see [LICENSE](LICENSE).
