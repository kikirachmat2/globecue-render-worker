# AGENTS.md — GlobeCue Render Worker (`kikirachmat2/globecue-render-worker`)

> **PUBLIC REPOSITORY SECURITY RULE**: This repository is **PUBLIC** on GitHub. NEVER commit IP addresses, private domains/endpoints, SSH paths, API keys, tokens, or internal server topology here. Use GitHub Actions Secrets/Inputs only.

Inherits global right-hand rules from `~/.gemini/GEMINI.md`.

## 1. System Map & Coupling
- **Role**: Stateless GitHub Actions media-sourcing + Remotion 4.x / FFmpeg fallback render worker triggered by Zura's `ops/reel_vault_supervisor.py` for GlobeCue Reels.
- **Key Paths**: `.github/workflows/`, `engine/`, `remotion/`.
- **Critical Invariants**:
  - Fail-closed Vision QC (never publish broken/black/misaligned frames).
  - Respect Lyra directives, media floor floors, and GHA job timeout budget (`timeout-minutes`) to avoid mid-deposit cutoffs.
  - Keep input/output contract synchronized with `GlobeCue` and `Personal AI/ops/reel_vault_supervisor.py`.

## 2. Extra-Detail Verification Gate (Zero-FAIL Before Push)
1. **Python Syntax Check**: `python3 -m py_compile engine/*.py` (all Python modules in `engine/`).
2. **Workflow & Remotion Check**: Validate YAML syntax for `.github/workflows/*.yml` and Remotion/Node scripts when touched.
3. **Public-Repo Secret & Leak Scan**: Audit `git diff --cached` line-by-line to confirm ZERO secrets, ZERO IPs, ZERO local macOS paths, and ZERO `.mp4`/temp artifacts.

## 3. Deploy & Verification
- Deployment is push-driven via GitHub Actions (`git push origin main`).
- When modifying workflow/render runtime logic, verify workflow registration and trigger/inspect a run status (`gh run list` / `gh run view` filtered via `context-mode`) until green.

## 4. Autonomous Self-Healing & Clean-Workstation Execution
- **Self-Healing Pipeline**: Execute media sourcing -> fail-closed Vision QC -> Remotion 4.x with automatic FFmpeg fallback autonomously; never emit broken/black frames or stall past workflow timeout.
- **Code-Only Workstation**: Author and run syntax/bundle checks locally only; execute all full video renders strictly on GitHub Actions runners (keep workstation clean of temp media).

## 5. Mandatory Engineering Log & Upgrade Thinking
- Append every non-trivial change to `docs/ENGINEERING_LOG.md` (sanitized for public repo!) with root-cause trace, verification proof, and 1–2 concrete Next-Level Upgrade proposals.
