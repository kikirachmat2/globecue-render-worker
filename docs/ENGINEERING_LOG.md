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

## 2026-12-28 | `rules-v2` | Autonomous Self-Healing & Clean-Workstation Rules
- **Files**: `AGENTS.md`, `docs/ENGINEERING_LOG.md`
- **Root Cause & Logic Trace**: Reinforced public-safe rules for autonomous Remotion-to-FFmpeg fallback, fail-closed Vision QC, and running all heavy renders strictly on CI runners.
- **Fix / Change**: Added Autonomous Self-Healing & Clean-Workstation Execution section to `AGENTS.md`.
- **Verification**: `python3 -m py_compile engine/*.py` + strict public leak scan clean; pushed to `origin/main`.
- **Upgrade Next**:
  1. Emit a compact structured render health JSON artifact (duration, fallback used, QC score) so upstream orchestrators can auto-tune render parameters without manual review.

## 2026-12-29 | Wave 2 | Public Render-Worker Spec Sync, Timed Vision Cooldown & CI Smoke
- **Files**: `engine/reel_studio_v4.py`, `engine/reel_ffmpeg_fallback.py`, `remotion/src/ReelComposition.tsx`, `remotion/src/components/BroadcastOverlays.tsx`, `.github/workflows/ci-smoke.yml`
- **Root Cause & Logic Trace**:
  1. Worker permanently blacklisted Gemini keys on the first 429 and lacked fresh `gemini-3.7-flash`/`gemini-flash-latest` and SambaNova/updated OpenRouter VL fallbacks.
  2. Remotion `ReelComposition.tsx` outro (1.2s) and `BroadcastOverlays.tsx` safe-zone positions drifted from `reel_template_spec.py` (2.5s, header 292, credit 220/565, subtitle bottom 610).
  3. `--enable-multi-process-on-linux=true` triggered Remotion 5.0 deprecation warning; FFmpeg fallback omitted DebateOutro CTA and silently dropped missing `libass` subtitles.
  4. Repo lacked a lightweight CI smoke gate (`py_compile` + `tsc --noEmit`).
- **Fix/Change**: Synced timed `_GEMINI_COOLDOWN`, live Gemini/SambaNova/OpenRouter Vision chains, Groq 400 retry, `used_vision` flag, fail-closed `libass`, DebateOutro CTA, removed deprecated Remotion flag, aligned Remotion safe-zone/outro to `reel_template_spec.py`, and added `.github/workflows/ci-smoke.yml` (100% public-safe).
- **Verification Proof**: `py_compile engine/*.py`, `remotion` `npx tsc --noEmit`, public-leak grep scan clean, GHA `ci-smoke.yml` + dispatched `render-reel.yml`.
- **Next-Level Upgrade Proposal**: Add Remotion single-frame still smoke render in CI once dependency caching is enabled.
