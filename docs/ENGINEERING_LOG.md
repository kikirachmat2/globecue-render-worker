# Engineering Log — GlobeCue Render Worker

Public-safe technical log for render pipeline changes, Remotion/FFmpeg fallback reliability, and GHA worker upgrades. Never record secrets, IPs, or private host details here.

## Entry Template
```markdown
## YYYY-MM-DD | `<short-sha>` | <Scope / Title>
- **Files**: `<path1>`, `<path2>`
- **Root Cause & Logic Trace**: `<GHA dispatch -> media sourcing -> Vision QC -> Remotion/FFmpeg render -> artifact upload>`
- **Fix / Change**: `<concise diff summary>`
- **Verification**: `<py_compile + YAML/Remotion check + GHA run proof>`
- **Upgrade Next**: `<1-2 concrete next-level speed/quality/reliability upgrades>`
```

---

## 2026-12-28 | `baseline` | Public-Safe Agent Rules & Engineering Log Bootstrap
- **Files**: `AGENTS.md`, `docs/ENGINEERING_LOG.md`
- **Root Cause & Logic Trace**: Public render worker had no repo-level guardrails enforcing public-repo leak prevention and cross-repo render contract parity.
- **Fix / Change**: Added public-safe `AGENTS.md` and `docs/ENGINEERING_LOG.md`.
- **Verification**: `python3 -m py_compile engine/*.py` passed; clean diff verified zero secrets/IPs; pushed to `origin/main`.
- **Upgrade Next**:
  1. Add a lightweight PR/push CI smoke workflow running `py_compile` + `remotion` bundle dry-check so broken renders never consume a 45-minute render job.
