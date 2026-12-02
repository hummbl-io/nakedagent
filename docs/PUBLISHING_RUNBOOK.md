# Publishing Runbook — nakedagent

This runbook documents the exact procedure to publish **nakedagent** to **PyPI** and **GitHub Releases** following the HUMMBL gold standard.

---

## 1. Package Status & Pre-Flight Checks

Before releasing:
1. **Zero Runtime Dependencies**: The package specifies `dependencies = []` in `pyproject.toml`. Confirmed:
   ```bash
   python -c "import tomllib; deps = tomllib.load(open('pyproject.toml','rb'))['project'].get('dependencies', []); assert len(deps) == 0"
   ```
2. **Test Suite**: 100% green test pass across unit tests:
   ```bash
   python -m unittest discover -s tests -v
   ```
3. **Paper Evidence Manifest**: The checked-in manifest matches `nakedagent/**/*.py` and `pyproject.toml`:
   ```bash
   python paper/check_claims.py
   ```
   After any intentional runtime source change, regenerate it with `python paper/check_claims.py --write-manifest` and review the manifest diff as part of the source review.
4. **Clean Build**: Distribution packages (`.tar.gz` and `.whl`) build with zero warnings:
   ```bash
   python -m build
   ```

---

## 2. Recommended Release Path: PyPI Trusted Publishing (OIDC)

PyPI Trusted Publishing eliminates long-lived API tokens in favor of short-lived OIDC exchange tokens between GitHub Actions and PyPI.

### Step 1: Register the Trusted Publisher on PyPI
1. Log into [pypi.org](https://pypi.org).
2. Go to **Account Settings → Publishing** ([https://pypi.org/manage/account/publishing/](https://pypi.org/manage/account/publishing/)).
3. Under **Add a publisher**, select **GitHub**:
   - **PyPI Project Name**: `nakedagent`
   - **Owner**: `hummbl-io`
   - **Repository name**: `nakedagent`
   - **Workflow name**: `publish-pypi.yml`
   - **Environment name**: `pypi`
4. Click **Add**.

### Step 2: Tag and Release
Once merged to `main`:
```bash
git checkout main
git pull origin main
git tag -s v0.2.0 -m "Release v0.2.0: Zero-dependency coding agent foundation"
git push origin v0.2.0
```

### Step 3: Automated Workflow Execution
The `.github/workflows/publish-pypi.yml` workflow will automatically:
1. Verify the tag matches `pyproject.toml` version `0.2.0`.
2. Validate the checked-in paper evidence manifest before tests, build, or publication.
3. Run the full unit test suite.
4. Build the source distribution (`sdist`) and wheel (`bdist_wheel`).
5. Validate zero runtime dependencies.
6. Publish directly to PyPI via OIDC.
7. Generate SHA-256 checksums.
8. Create a GitHub Release attaching the wheel, sdist, and checksums.

---

## 3. Alternative Direct Manual Upload (First-time bootstrap)

If you prefer to claim the `nakedagent` name immediately on PyPI via token:
```bash
# Build distributions
python -m build

# Upload to PyPI using twine
pip install twine
python -m twine upload dist/*
```
*(When prompted, enter `__token__` as username and your PyPI API token as password).*

---

## 4. Post-Publish Verification

Verify in a clean environment:
```bash
# Test installation from PyPI
pip install nakedagent

# Verify CLI entry point
nakedagent --help

# Verify module execution
python -m nakedagent --help
```

**Isolation warning**: run these verification commands from a neutral working
directory — never from the repository root. Python prepends the current
directory to `sys.path`, so running from the repo root makes `import nakedagent`
resolve to the working tree instead of the installed package, which silently
invalidates the verification (observed in practice during the v0.2.0 release).
Either `cd` to a neutral directory first or use `python -I` (isolated mode).
Always print the resolved module path as proof:

```bash
python -c "import nakedagent; print(nakedagent.__file__)"
# MUST show a site-packages path inside the clean environment,
# NOT a path inside the repository working tree.
```
