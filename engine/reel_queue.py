"""Supabase Storage queue & media manager for GlobeCue Reels vNext."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

QUEUE_OBJECT_PATH = "reels/v2/queue.json"
STATUS_RANK = {"PUBLISHED": 3, "READY": 2, "EXPIRED": 1, "FAILED": 0}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_title_hash(title: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def _headers(sb_key: str, content_type: str = "") -> Dict[str, str]:
    h = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
    }
    if content_type:
        h["Content-Type"] = content_type
    return h


def public_object_url(sb_url: str, bucket: str, object_path: str) -> str:
    base = sb_url.rstrip("/")
    obj = object_path.lstrip("/")
    return f"{base}/storage/v1/object/public/{bucket}/{obj}"


def load_queue(sb_url: str, sb_key: str, bucket: str = "globecue-media") -> Dict[str, Any]:
    """Load reels/v2/queue.json from Supabase Storage (fresh, no-cache)."""
    base = sb_url.rstrip("/")
    url = f"{base}/storage/v1/object/authenticated/{bucket}/{QUEUE_OBJECT_PATH}?t={int(time.time() * 1000)}"
    try:
        resp = requests.get(
            url,
            headers={**_headers(sb_key), "Cache-Control": "no-cache"},
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
    except (requests.RequestException, ValueError):
        pass
    return {"version": 2, "updated_at": time.time(), "items": []}


def merge_queue_items(
    remote_items: List[Dict[str, Any]],
    local_items: List[Dict[str, Any]],
    max_items: int = 60,
) -> List[Dict[str, Any]]:
    """Merge queue items deterministically by slug, preferring higher status rank then newer updated_at."""
    merged: Dict[str, Dict[str, Any]] = {}
    for item in list(remote_items or []) + list(local_items or []):
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip()
        if not slug:
            continue
        cur = merged.get(slug)
        if cur is None:
            merged[slug] = dict(item)
            continue
        r_new = STATUS_RANK.get(str(item.get("status") or ""), 0)
        r_cur = STATUS_RANK.get(str(cur.get("status") or ""), 0)
        if r_new > r_cur:
            merged[slug] = dict(item)
        elif r_new == r_cur:
            t_new = float(item.get("updated_at") or item.get("created_at") or 0.0)
            t_cur = float(cur.get("updated_at") or cur.get("created_at") or 0.0)
            if t_new >= t_cur:
                merged[slug] = dict(item)

    all_items = list(merged.values())
    ready_items = [it for it in all_items if it.get("status") == "READY"]
    other_items = [it for it in all_items if it.get("status") != "READY"]
    other_items.sort(key=lambda x: float(x.get("updated_at") or x.get("created_at") or 0.0), reverse=True)
    keep_other = max(0, max_items - len(ready_items))
    combined = ready_items + other_items[:keep_other]
    combined.sort(key=lambda x: float(x.get("created_at") or 0.0))
    return combined


def save_queue(
    queue: Dict[str, Any],
    sb_url: str,
    sb_key: str,
    bucket: str = "globecue-media",
    merge_remote: bool = True,
) -> bool:
    """Atomically upsert reels/v2/queue.json to Supabase Storage."""
    items = list(queue.get("items") or [])
    if merge_remote:
        remote = load_queue(sb_url, sb_key, bucket)
        items = merge_queue_items(remote.get("items") or [], items)
    payload = {
        "version": 2,
        "updated_at": time.time(),
        "items": items,
    }
    base = sb_url.rstrip("/")
    url = f"{base}/storage/v1/object/{bucket}/{QUEUE_OBJECT_PATH}"
    resp = requests.post(
        url,
        headers={
            **_headers(sb_key, "application/json"),
            "x-upsert": "true",
            "cache-control": "no-cache",
        },
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        timeout=20,
    )
    return resp.status_code in (200, 201)


def upload_file(
    local_path: Path,
    object_path: str,
    content_type: str,
    sb_url: str,
    sb_key: str,
    bucket: str = "globecue-media",
) -> Optional[str]:
    """Upload a local file to Supabase Storage and return its public URL."""
    if not local_path.exists():
        return None
    base = sb_url.rstrip("/")
    obj = object_path.lstrip("/")
    url = f"{base}/storage/v1/object/{bucket}/{obj}"
    with open(local_path, "rb") as f:
        resp = requests.post(
            url,
            headers={
                **_headers(sb_key, content_type),
                "x-upsert": "true",
                "cache-control": "public, max-age=3600",
            },
            data=f,
            timeout=90,
        )
    if resp.status_code in (200, 201):
        return public_object_url(sb_url, bucket, obj)
    return None


def delete_objects(
    object_paths: List[str],
    sb_url: str,
    sb_key: str,
    bucket: str = "globecue-media",
) -> bool:
    """Delete storage objects by path list (ignore empty)."""
    prefixes = [p.lstrip("/") for p in (object_paths or []) if p and p.strip()]
    if not prefixes:
        return True
    base = sb_url.rstrip("/")
    url = f"{base}/storage/v1/object/{bucket}"
    resp = requests.delete(
        url,
        headers=_headers(sb_key, "application/json"),
        data=json.dumps({"prefixes": prefixes}),
        timeout=20,
    )
    return resp.status_code in (200, 204)
