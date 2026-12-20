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

- **Inspection**. The Python CLI's `--read-only` mode builds a fresh registry
  containing only the built-in `read` function. It skips both plugin directories,
  including plugin-provided restrictions, and disallows event logging and resume.
  Use a trusted installation or checkout outside the workspace and select the
  directory with `-w`. Python imports happen before CLI options take effect.
  In both modes, the built-in file tools refuse paths that resolve under the
  workspace's top-level `.git` or `.nakedagent` entries. Other directories
  can still contain sensitive material, including nested repositories.
- **Data sharing**. The model receives prompts and can receive workspace files
  and directory listings. Read-only mode limits tool permissions. It does not
  sandbox Python, redact secrets or disable model requests. Choose a workspace
  and endpoint suitable for the data.
- **Plugins**. In regular sessions, user-global `~/.nakedagent/plugins/` loads
  by default. Workspace plugins run only with `--trust-workspace-plugins`
  or its alias `--trust-plugins`. They run with your account's privileges.
- **Shell**. By default, the built-in shell prompts for confirmation on a
  terminal and denies commands without one. `--allow-shell` selects the
  allowlist policy even on a terminal. Commands must match an allowed prefix
  and run without a confirmation prompt. Plugins run outside this policy.

## License

MIT - see [LICENSE](LICENSE).
