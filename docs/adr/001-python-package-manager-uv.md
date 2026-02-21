## ADR-001: Python Package Manager - uv

**Context:** Python dependency management has historically been a pain point. The project needs fast, reproducible installs across local dev, CI and Docker builds.

**Options Considered:**
- pip + requirements.txt (traditional, universal)
- poetry (lockfile, virtual env management, popular in 2021-2023)
- uv (Rust-based, drop-in pip replacement, 10-100x faster)

**Decision:** uv

**Rationale:** uv resolves and installs dependencies an order of magnitude faster than pip or poetry. It handles virtual environment creation, lockfiles (uv.lock) and Python version management in a single tool. For a portfolio piece in 2026, uv signals awareness of modern Python tooling. It's backed by Astral (the ruff team) and has reached production stability. Poetry's resolver is notoriously slow and its PEP 517 build backend has compatibility issues with some scientific packages (numpy, scipy). pip works but lacks a lockfile without pip-tools as a second tool.

**Consequences:**
- pyproject.toml as the single source of truth for dependencies
- uv.lock committed to repo for reproducible builds
- Docker builds use `uv pip install` for fast layer caching
- CI uses `uv sync` for deterministic environments
- Contributors who don't have uv can still use `pip install -e .` as fallback (pyproject.toml is PEP 621 compliant)

**Revisit Trigger:** Never - this is a one-way door that only gets better as uv matures.

---
