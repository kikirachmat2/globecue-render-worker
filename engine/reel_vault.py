"""GlobeCue Reel Stock Vault — Rolling Pre-Rendered Queue & Zero-Duplicate Registry.

Stores verified, ready-to-publish 9:16 Reels in Supabase Storage (`reels/vault/`)
and tracks their schedule + dedup fingerprints in `reels/state/reel_vault.json`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("globecue.reel_vault")
WIB = timezone(timedelta(hours=7))
VAULT_OBJECT_PATH = "reels/state/reel_vault.json"


def _sb_cfg() -> Tuple[str, str, str]:
    sb_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    return sb_url, sb_key, bucket


def normalize_headline(headline: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(headline or "").lower()).strip()


def compute_title_hash(headline: str) -> str:
    norm = normalize_headline(headline)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24] if norm else ""


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def empty_vault(target_stock: int = 3) -> Dict[str, Any]:
    return {
        "version": 1,
        "target_stock": int(target_stock),
        "updated_at": time.time(),
        "items": [],
        "published_slugs": [],
        "published_hashes": [],
        "published_media_sha256": [],
    }


def load_reel_vault(target_stock: int = 3) -> Dict[str, Any]:
    sb_url, sb_key, bucket = _sb_cfg()
    if not sb_url or not sb_key:
        return empty_vault(target_stock)
    try:
        r = requests.get(
            f"{sb_url}/storage/v1/object/public/{bucket}/{VAULT_OBJECT_PATH}?t={int(time.time())}",
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                data["target_stock"] = int(target_stock)
                data.setdefault("published_slugs", [])
                data.setdefault("published_hashes", [])
                data.setdefault("published_media_sha256", [])
                return data
    except Exception as exc:
        logger.debug("load_reel_vault fallback to empty: %s", exc)
    return empty_vault(target_stock)


def _merge_vault_state(remote: Dict[str, Any], local: Dict[str, Any]) -> Dict[str, Any]:
    """Union-merge published registries & ready items to prevent concurrent GHA/SG2 clobbering."""
    merged = dict(local)
    pub_slugs = list(dict.fromkeys([str(x) for x in (remote.get("published_slugs") or [])] + [str(x) for x in (local.get("published_slugs") or [])]))
    pub_hashes = list(dict.fromkeys([str(x) for x in (remote.get("published_hashes") or [])] + [str(x) for x in (local.get("published_hashes") or [])]))
    pub_media = list(dict.fromkeys([str(x) for x in (remote.get("published_media_sha256") or [])] + [str(x) for x in (local.get("published_media_sha256") or [])]))
    pub_slug_set = {s.lower() for s in pub_slugs}
    _STATUS_RANK = {"PUBLISHED": 4, "READY": 3, "NEEDS_REVISION": 2, "REJECTED": 1}
    items_by_slug: Dict[str, Dict[str, Any]] = {}
    for src_items in (remote.get("items") or [], local.get("items") or []):
        for it in src_items:
            if not isinstance(it, dict):
                continue
            sl = str(it.get("slug") or "").strip().lower()
            if not sl:
                continue
            if sl in pub_slug_set and str(it.get("status") or "").upper() != "PUBLISHED":
                continue
            cur = items_by_slug.get(sl)
            if cur is None:
                items_by_slug[sl] = it
            else:
                r_new = _STATUS_RANK.get(str(it.get("status") or "").upper(), 0)
                r_cur = _STATUS_RANK.get(str(cur.get("status") or "").upper(), 0)
                if r_new > r_cur or (
                    r_new == r_cur
                    and float(it.get("updated_at") or 0.0) >= float(cur.get("updated_at") or 0.0)
                ):
                    items_by_slug[sl] = it
    merged["published_slugs"] = pub_slugs
    merged["published_hashes"] = pub_hashes
    merged["published_media_sha256"] = pub_media
    merged["items"] = list(items_by_slug.values())
    merged["updated_at"] = max(float(remote.get("updated_at") or 0.0), float(local.get("updated_at") or 0.0), time.time())
    return merged


def save_reel_vault(vault: Dict[str, Any], overwrite: bool = False) -> bool:
    sb_url, sb_key, bucket = _sb_cfg()
    if not sb_url or not sb_key:
        return False
    if overwrite:
        merged = dict(vault)
        merged["updated_at"] = time.time()
    else:
        remote = load_reel_vault(target_stock=int(vault.get("target_stock") or 3))
        merged = _merge_vault_state(remote, vault)
    try:
        r = requests.post(
            f"{sb_url}/storage/v1/object/{bucket}/{VAULT_OBJECT_PATH}",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {sb_key}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            data=json.dumps(merged, ensure_ascii=True, indent=2).encode("utf-8"),
            timeout=15,
        )
        return r.status_code in (200, 201)
    except Exception as exc:
        logger.warning("save_reel_vault failed: %s", exc)
        return False


def is_duplicate_reel(
    vault: Dict[str, Any],
    slug: str,
    headline: str = "",
    media_sha256: str = "",
    local_db: Optional[Path] = None,
) -> Tuple[bool, str]:
    s_norm = str(slug or "").strip().lower()
    t_hash = compute_title_hash(headline) if headline else ""
    m_hash = str(media_sha256 or "").strip().lower()

    if s_norm and s_norm in {str(x).lower() for x in (vault.get("published_slugs") or [])}:
        return True, f"published_slug:{s_norm}"
    if t_hash and t_hash in set(vault.get("published_hashes") or []):
        return True, f"published_title_hash:{t_hash}"
    if m_hash and m_hash in {str(x).lower() for x in (vault.get("published_media_sha256") or [])}:
        return True, f"published_media_sha256:{m_hash[:12]}"

    for it in vault.get("items") or []:
        st = str(it.get("status") or "")
        if st not in ("READY", "PUBLISHING", "PUBLISHED"):
            continue
        if s_norm and str(it.get("slug") or "").strip().lower() == s_norm:
            return True, f"vault_item_slug:{s_norm}({st})"
        if t_hash and str(it.get("title_hash") or "") == t_hash:
            return True, f"vault_item_title_hash:{t_hash}({st})"
        if m_hash and str(it.get("media_sha256") or "").strip().lower() == m_hash:
            return True, f"vault_item_media_sha256:{m_hash[:12]}({st})"

    if local_db is not None and local_db.exists():
        try:
            with sqlite3.connect(str(local_db), timeout=5) as conn:
                has_tbl = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='reel_publish_ledger'"
                ).fetchone()
                if has_tbl:
                    if s_norm and conn.execute("SELECT 1 FROM reel_publish_ledger WHERE slug = ?", (s_norm,)).fetchone():
                        return True, f"ledger_slug:{s_norm}"
                    if t_hash and conn.execute("SELECT 1 FROM reel_publish_ledger WHERE title_hash = ?", (t_hash,)).fetchone():
                        return True, f"ledger_title_hash:{t_hash}"
                    if m_hash and conn.execute("SELECT 1 FROM reel_publish_ledger WHERE media_sha256 = ?", (m_hash,)).fetchone():
                        return True, f"ledger_media_sha256:{m_hash[:12]}"
        except Exception as exc:
            logger.debug("local_db dedup check error: %s", exc)

    return False, ""


def assign_schedule_dates(vault: Dict[str, Any], start_date_wib: Optional[str] = None) -> Dict[str, Any]:
    """Assign unique sequential WIB dates to READY items (breaking news first, evergreen next)."""
    today_dt = (
        datetime.strptime(start_date_wib, "%Y-%m-%d").replace(tzinfo=WIB)
        if start_date_wib
        else datetime.now(WIB)
    )
    published_dates = {
        str(it.get("published_date_wib") or "")
        for it in (vault.get("items") or [])
        if it.get("status") == "PUBLISHED" and it.get("published_date_wib")
    }
    ready_items = [it for it in (vault.get("items") or []) if it.get("status") == "READY"]
    ready_items.sort(
        key=lambda it: (
            0 if str(it.get("rubric") or "").upper() in ("DAILY NEWS", "BREAKING") else 1,
            -int(it.get("zura_score") or 0),
            float(it.get("created_at") or 0.0),
        )
    )
    offset = 0
    for it in ready_items:
        while True:
            cand_date = (today_dt + timedelta(days=offset)).strftime("%Y-%m-%d")
            offset += 1
            if cand_date not in published_dates:
                it["scheduled_date_wib"] = cand_date
                break
    return vault


def upload_vault_media(
    mp4_path: Path,
    cover_path: Path,
    slug: str,
    grid1_path: Optional[Path] = None,
) -> Dict[str, str]:
    sb_url, sb_key, bucket = _sb_cfg()
    urls: Dict[str, str] = {}
    if not sb_url or not sb_key:
        return urls
    targets = [(mp4_path, f"reels/vault/{slug}_reel.mp4", "video/mp4", "mp4_url")]
    if cover_path.exists():
        targets.append((cover_path, f"reels/vault/{slug}_cover.jpg", "image/jpeg", "cover_url"))
    if grid1_path is not None and grid1_path.exists():
        targets.append((grid1_path, f"reels/vault/{slug}_grid1.jpg", "image/jpeg", "grid1_url"))

    for src_p, obj_p, ctype, key_name in targets:
        if not src_p.exists():
            continue
        try:
            r = requests.post(
                f"{sb_url}/storage/v1/object/{bucket}/{obj_p}",
                headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}", "Content-Type": ctype, "x-upsert": "true"},
                data=src_p.read_bytes(),
                timeout=120,
            )
            if r.status_code in (200, 201):
                urls[key_name] = f"{sb_url}/storage/v1/object/public/{bucket}/{obj_p}"
        except Exception as exc:
            logger.warning("upload_vault_media %s failed: %s", key_name, exc)
    return urls


def delete_vault_object(public_url: str) -> None:
    sb_url, sb_key, bucket = _sb_cfg()
    if not sb_url or not sb_key or not public_url:
        return
    marker = f"/storage/v1/object/public/{bucket}/"
    if marker not in public_url:
        return
    obj_path = public_url.split(marker, 1)[1].split("?", 1)[0]
    try:
        requests.delete(
            f"{sb_url}/storage/v1/object/{bucket}/{obj_path}",
            headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
            timeout=15,
        )
    except Exception:
        pass


def deposit_reel_to_vault(
    art: Dict[str, Any],
    sb: Dict[str, Any],
    mp4_path: Path,
    cover_path: Path,
    verdict: Dict[str, Any],
    qa: Dict[str, Any],
    media_stats: Dict[str, int],
    grid1_path: Optional[Path] = None,
    target_stock: int = 3,
) -> Dict[str, Any]:
    slug = str(art["slug"])
    headline = str(art.get("headline") or "").strip()
    standfirst = str(art.get("standfirst") or "").strip()
    debate = str(sb.get("debate_question") or "What is your take?").strip()
    media_sha = compute_file_sha256(mp4_path)

    vault = load_reel_vault(target_stock=target_stock)
    dup, reason = is_duplicate_reel(vault, slug, headline=headline, media_sha256=media_sha)
    if dup:
        return {"deposited": False, "reason": f"duplicate:{reason}", "vault_summary": vault_summary(vault)}

    urls = upload_vault_media(mp4_path, cover_path, slug, grid1_path=grid1_path)
    if not urls.get("mp4_url"):
        return {"deposited": False, "reason": "upload_failed", "vault_summary": vault_summary(vault)}

    ig_fb_caption = (
        f"{headline}\n\n{standfirst}\n\n{debate}\n\n"
        f"Full brief at globecue.tech\n#GlobeCue #WorldNews #BreakingNews"
    )
    th_caption = f"{headline}\n\n{debate}"
    yt_title = (headline[:92] + " #Shorts") if len(headline) <= 92 else (headline[:89] + "... #Shorts")
    yt_desc = f"{headline}\n\n{standfirst}\n\n{debate}\n\nFull brief: https://globecue.tech/article/{slug}\n#Shorts #GlobeCue #WorldNews"

    entry = {
        "slug": slug,
        "headline": headline,
        "title_hash": compute_title_hash(headline),
        "media_sha256": media_sha,
        "rubric": str(art.get("rubric") or "DAILY NEWS"),
        "category": str(art.get("category") or "world"),
        "status": "READY",
        "created_at": time.time(),
        "scheduled_date_wib": "",
        "zura_score": int(verdict.get("zura_score") or 0),
        "tier": str(verdict.get("tier") or "STRICT"),
        "video_beats": int(media_stats.get("video_beats") or 0),
        "pixabay_beats": int(media_stats.get("pixabay_beats") or 0),
        "real_footage_beats": int(media_stats.get("real_footage_beats") or 0),
        "cover_fallback_beats": int(media_stats.get("cover_fallback_beats") or 0),
        "whisper_aligned": bool(qa.get("whisper_aligned", True)),
        "whisper_match_ratio": float(qa.get("whisper_match_ratio") or 1.0),
        "av_duration_drift_sec": float((qa.get("ratio_check") or {}).get("av_duration_drift_sec") or 0.0),
        "triage_status": "READY",
        "duration_sec": float(qa.get("duration_sec") or 0.0),
        "lufs": float(qa.get("lufs") or -14.0),
        "ratio_verified": True,
        "mp4_url": urls["mp4_url"],
        "cover_url": urls.get("cover_url", ""),
        "grid1_url": urls.get("grid1_url", ""),
        "ig_fb_caption": ig_fb_caption,
        "th_caption": th_caption,
        "yt_title": yt_title,
        "yt_desc": yt_desc,
        "published_ids": {},
    }
    vault.setdefault("items", []).append(entry)

    # Purge stale unpublished items > 14 days old
    cutoff = time.time() - (14 * 86400)
    kept: List[Dict[str, Any]] = []
    for it in vault["items"]:
        if it.get("status") == "READY" and float(it.get("created_at") or time.time()) < cutoff:
            delete_vault_object(it.get("mp4_url", ""))
            delete_vault_object(it.get("cover_url", ""))
            delete_vault_object(it.get("grid1_url", ""))
            continue
        kept.append(it)
    vault["items"] = kept[-40:]
    assign_schedule_dates(vault)
    save_reel_vault(vault)
    return {"deposited": True, "entry": entry, "vault_summary": vault_summary(vault)}




def get_pending_revisions(vault: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return NEEDS_REVISION items eligible for retry (revision_count < 1)."""
    items = vault.get("items") or []
    revs = [
        it for it in items
        if it.get("status") == "NEEDS_REVISION" and int(it.get("revision_count") or 0) < 1
    ]
    revs.sort(key=lambda it: (int(it.get("revision_count") or 0), -int(it.get("zura_score") or 0)))
    return revs


def record_triage_outcome(
    art: Dict[str, Any],
    verdict: Dict[str, Any],
    qa: Dict[str, Any],
    media_stats: Dict[str, int],
    triage_status: str,
    target_stock: int = 3,
) -> Dict[str, Any]:
    """Record NEEDS_REVISION or REJECTED outcome in the vault triage ledger."""
    slug = str(art.get("slug") or "").strip()
    if not slug:
        return {"recorded": False, "reason": "missing_slug"}
    vault = load_reel_vault(target_stock=target_stock)
    items = vault.setdefault("items", [])
    reasons = list(verdict.get("failed_hard_gates") or []) + list(verdict.get("failed_floor_gates") or [])
    if not reasons and verdict.get("reasoning"):
        reasons = [str(verdict.get("reasoning"))[:140]]
    reasons = list(dict.fromkeys(str(r) for r in reasons if r))[:8]

    existing = next((it for it in items if str(it.get("slug") or "") == slug and it.get("status") in ("NEEDS_REVISION", "REJECTED")), None)
    now_ts = time.time()
    if existing is not None:
        rev_cnt = int(existing.get("revision_count") or 0) + 1
        final_st = "REJECTED" if (triage_status == "REJECTED" or rev_cnt >= 1) else "NEEDS_REVISION"
        existing["status"] = final_st
        existing["triage_status"] = final_st
        existing["revision_count"] = rev_cnt
        existing["triage_reasons"] = reasons
        existing["zura_score"] = int(verdict.get("zura_score") or 0)
        existing["pixabay_beats"] = int(media_stats.get("pixabay_beats") or 0)
        existing["updated_at"] = now_ts
    else:
        final_st = "NEEDS_REVISION" if triage_status == "NEEDS_REVISION" else "REJECTED"
        items.append({
            "slug": slug,
            "headline": str(art.get("headline") or "").strip(),
            "title_hash": compute_title_hash(str(art.get("headline") or "")),
            "status": final_st,
            "triage_status": final_st,
            "revision_count": 1 if final_st == "NEEDS_REVISION" else 0,
            "triage_reasons": reasons,
            "zura_score": int(verdict.get("zura_score") or 0),
            "pixabay_beats": int(media_stats.get("pixabay_beats") or 0),
            "created_at": now_ts,
            "updated_at": now_ts,
        })

    cutoff_rej = now_ts - (7 * 86400)
    vault["items"] = [
        it for it in items
        if not (it.get("status") == "REJECTED" and float(it.get("updated_at") or it.get("created_at") or now_ts) < cutoff_rej)
    ][-60:]
    save_reel_vault(vault)
    return {"recorded": True, "status": final_st, "slug": slug}




def audit_and_rank_vault_candidates(vault: Dict[str, Any], today_wib: Optional[str] = None) -> Dict[str, Any]:
    """Daily pre-publish QC over all READY candidates: demote failing items, rank best-first, assign dates."""
    now_ts = time.time()
    max_age_s = 7 * 86400
    ready_kept: List[str] = []
    moved_rev: List[str] = []
    rejected: List[str] = []

    for it in (vault.get("items") or []):
        if it.get("status") != "READY":
            continue
        reasons: List[str] = []
        if not it.get("ratio_verified", True):
            reasons.append("ratio_unverified")
        if it.get("whisper_aligned") is False:
            reasons.append("whisper_unaligned")
        if float(it.get("av_duration_drift_sec") or 0.0) > 0.50:
            reasons.append("av_drift>0.50")
        if int(it.get("pixabay_beats") or 0) > 3:
            reasons.append("pixabay_beats>3")
        if int(it.get("zura_score") or 0) < 80:
            reasons.append("zura_score<80")
        if (now_ts - float(it.get("created_at") or now_ts)) > max_age_s:
            reasons.append("expired>7d")

        if reasons:
            rev_cnt = int(it.get("revision_count") or 0) + 1
            new_st = "REJECTED" if ("expired>7d" in reasons or rev_cnt >= 2) else "NEEDS_REVISION"
            it["status"] = new_st
            it["triage_status"] = new_st
            it["revision_count"] = rev_cnt
            it["triage_reasons"] = reasons
            it["updated_at"] = now_ts
            (rejected if new_st == "REJECTED" else moved_rev).append(str(it.get("slug") or ""))
        else:
            ready_kept.append(str(it.get("slug") or ""))

    assign_schedule_dates(vault, start_date_wib=today_wib)
    return {"ready": ready_kept, "moved_to_revision": moved_rev, "rejected": rejected}


def vault_summary(vault: Dict[str, Any], today_wib: Optional[str] = None) -> Dict[str, Any]:
    today = today_wib or datetime.now(WIB).strftime("%Y-%m-%d")
    items = vault.get("items") or []
    ready = [it for it in items if it.get("status") == "READY"]
    ready.sort(key=lambda it: str(it.get("scheduled_date_wib") or "9999-99-99"))
    pub_today = any(
        it.get("status") == "PUBLISHED" and str(it.get("published_date_wib") or "") == today
        for it in items
    )
    target = int(vault.get("target_stock") or 3)
    needs_rev = [it for it in items if it.get("status") == "NEEDS_REVISION"]
    rejected = [it for it in items if it.get("status") == "REJECTED"]
    avg_px = round(sum(int(it.get("pixabay_beats") or 0) for it in ready) / len(ready), 2) if ready else 0.0
    return {
        "ready_count": len(ready),
        "needs_revision_count": len(needs_rev),
        "rejected_count": len(rejected),
        "avg_pixabay_beats": avg_px,
        "target_stock": target,
        "needs_replenish": len(ready) < max(1, target - 1),
        "published_today": pub_today,
        "next_due_slug": ready[0]["slug"] if ready else "",
        "next_due_date": ready[0].get("scheduled_date_wib", "") if ready else "",
        "ready_schedule": [
            {
                "slug": it.get("slug"),
                "scheduled_date_wib": it.get("scheduled_date_wib"),
                "rubric": it.get("rubric"),
                "zura_score": it.get("zura_score"),
            }
            for it in ready
        ],
    }


LEARNING_OBJECT_PATH = "reels/state/reel_learning.json"
SAFE_NEWS_DOMAINS = {
    "reuters", "apnews", "bloomberg", "bbc", "cnn", "cnbc", "globecue",
    "wikimedia", "nasa", "pixabay", "nytimes", "theguardian", "ft", "wsj",
    "techcrunch", "theverge", "electrek", "variety",
}


def load_reel_learning() -> Dict[str, Any]:
    """Load persistent cloud learning memory (bad domains/authors + QC lessons)."""
    default: Dict[str, Any] = {
        "bad_domains": [],
        "bad_video_authors": [],
        "failure_lessons": [],
        "winning_lessons": [],
        "updated_at": 0.0,
    }
    sb_url, _, bucket = _sb_cfg()
    if not sb_url:
        return default
    try:
        r = requests.get(
            f"{sb_url}/storage/v1/object/public/{bucket}/{LEARNING_OBJECT_PATH}?t={int(time.time())}",
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict):
                for k in ("bad_domains", "bad_video_authors", "failure_lessons", "winning_lessons"):
                    if not isinstance(data.get(k), list):
                        data[k] = []
                return data
    except Exception as exc:
        logger.debug("load_reel_learning fallback: %s", exc)
    return default


def record_reel_learning(
    outcome: str,
    slug: str,
    verdict: Dict[str, Any],
    qa: Dict[str, Any],
    beats: List[Dict[str, Any]],
) -> bool:
    """Persist bad visual sources & QC lessons to Supabase so stateless GHA workers learn."""
    sb_url, sb_key, bucket = _sb_cfg()
    if not sb_url or not sb_key:
        return False
    mem = load_reel_learning()
    bad_doms = list(mem.get("bad_domains") or [])
    bad_vids = list(mem.get("bad_video_authors") or [])
    fail_ls = list(mem.get("failure_lessons") or [])
    win_ls = list(mem.get("winning_lessons") or [])

    if outcome == "READY":
        summary = str(verdict.get("growth_verdict_summary") or verdict.get("reasoning") or "").strip()[:140]
        entry = f"[QC_WIN zura={verdict.get('zura_score')}] {slug}: {summary}".strip()
        if entry and entry not in win_ls:
            win_ls.append(entry)
    else:
        pa = (qa.get("per_beat_audit") or {})
        mismatched = {int(i) - 1 for i in (pa.get("mismatched_indices") or []) if str(i).isdigit()}
        for idx in mismatched:
            if not (0 <= idx < len(beats)):
                continue
            b = beats[idx]
            vtype = str(b.get("visualType") or "")
            if vtype == "graphic":
                continue
            courtesy = str(b.get("courtesy") or "").strip()
            tok = ""
            if ":" in courtesy:
                tok = courtesy.split(":", 1)[1].strip().lower()
            elif b.get("sourceDomain"):
                tok = str(b.get("sourceDomain") or "").strip().lower()
            if not tok or len(tok) < 3:
                continue
            if any(safe in tok for safe in SAFE_NEWS_DOMAINS):
                continue
            if vtype == "video":
                if tok not in bad_vids:
                    bad_vids.append(tok)
            else:
                if tok not in bad_doms:
                    bad_doms.append(tok)
        fix = str(verdict.get("top_fix_if_rejected") or verdict.get("growth_verdict_summary") or "").strip()[:150]
        if fix:
            entry = f"[QC_FAIL] {fix}"
            if entry not in fail_ls:
                fail_ls.append(entry)

    mem["bad_domains"] = bad_doms[-60:]
    mem["bad_video_authors"] = bad_vids[-60:]
    mem["failure_lessons"] = fail_ls[-8:]
    mem["winning_lessons"] = win_ls[-8:]
    mem["updated_at"] = time.time()

    try:
        r = requests.post(
            f"{sb_url}/storage/v1/object/{bucket}/{LEARNING_OBJECT_PATH}",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {sb_key}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            data=json.dumps(mem, ensure_ascii=True, indent=2).encode("utf-8"),
            timeout=12,
        )
        return r.status_code in (200, 201)
    except Exception as exc:
        logger.debug("record_reel_learning failed: %s", exc)
        return False
