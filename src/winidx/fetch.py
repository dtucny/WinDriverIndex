"""Tier 2 payload fetch (spec §5): download artefacts not yet in the
content-addressed store, hash, verify against vendor-published hashes.

Store layout: data/payloads/{sha256[:2]}/{sha256}{ext}. The store holds one
copy per unique payload; artefact rows point at it via their sha256 column
(computed here for vendors that don't publish one). `prune` may delete
payloads once extracted; an extracted payload counts as held, so fetch
doesn't download it again.

MSI URLs are overwritten in place across versions (see doc/findings.md), so a
hash mismatch against the published value likely means the listing moved on —
re-crawl rather than retrying.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from pathlib import Path

from . import config
from .http import PoliteClient

FETCH_KINDS = ("driver",)   # BIOS/utility payloads add ~tens of GB and no families

# Vendors whose artefact URLs are NOT payloads (Lenovo's point at package
# descriptor XMLs; real payload URLs live inside the descriptor — Tier-2 for
# Lenovo means parsing those out first, a roadmap follow-up). HP softpaq URLs
# are the payloads, with the catalog's sha256 to verify against.
METADATA_ONLY_VENDORS = ("lenovo",)


def payload_path(sha256: str, ext: str = ".zip") -> Path:
    return config.PAYLOAD_DIR / sha256[:2] / f"{sha256}{ext}"


def stored_payload(sha256: str) -> Path | None:
    """The stored file for a payload, whatever extension it was saved under
    (Dell ships .EXE, not .zip)."""
    return next(iter(payload_path(sha256).parent.glob(sha256 + ".*")), None)


def run(conn: sqlite3.Connection, run_date: str, *, vendor: str | None = None,
        limit: int | None = None, kinds=FETCH_KINDS, newest_only: bool = False,
        log=print) -> dict:
    where = (f"kind IN ({','.join('?' * len(kinds))}) AND url IS NOT NULL"
             " AND source_type = 'vendor'"
             f" AND vendor NOT IN ({','.join('?' * len(METADATA_ONLY_VENDORS))})")
    params: list = list(kinds) + list(METADATA_ONLY_VENDORS)
    if vendor:
        where += " AND vendor = ?"
        params.append(vendor)
    rows = conn.execute(
        f"SELECT artefact_id, vendor, vendor_artefact_id, family_id, version_raw,"
        f" url, sha256, md5, file_size"
        f" FROM artefact WHERE {where} ORDER BY vendor, artefact_id", params).fetchall()
    if newest_only:
        rows = _newest_per_family(rows)
        log(f"fetch: newest-only narrowed to {len(rows)} payloads")

    client = PoliteClient("payloads", run_date)
    n_fetched = n_skipped = n_mismatch = 0
    for row in rows:
        if _already_stored(conn, row):
            n_skipped += 1
            continue
        if limit is not None and n_fetched >= limit:
            break
        try:
            sha, md5, size, path = _download(client, row["url"])
        except Exception as exc:
            log(f"FETCH FAIL {row['vendor']} {row['vendor_artefact_id']}: {exc}")
            continue
        ok = True
        if row["sha256"] and row["sha256"] != sha:
            ok = False
            log(f"HASH MISMATCH (sha256) {row['vendor']} {row['vendor_artefact_id']}: "
                f"published {row['sha256'][:12]} != payload {sha[:12]}")
        if row["md5"] and row["md5"] != md5:
            ok = False
            log(f"HASH MISMATCH (md5) {row['vendor']} {row['vendor_artefact_id']}")
        n_mismatch += not ok
        if ok:
            conn.execute("UPDATE artefact SET sha256 = ?, md5 = ?, file_size = ?"
                         " WHERE artefact_id = ?",
                         (sha, md5, size, row["artefact_id"]))
        conn.commit()
        n_fetched += 1
        log(f"fetched {row['vendor']} {row['vendor_artefact_id']} "
            f"{size / 1e6:.1f} MB {sha[:12]}")
    if vendor in (None, "silicon"):
        n_fetched += _fetch_upstream(conn, client, limit, log)
    stats = {"fetched": n_fetched, "skipped": n_skipped, "mismatched": n_mismatch}
    log(f"fetch: {stats}")
    return stats


def _fetch_upstream(conn, client, limit, log) -> int:
    """Installers the latest silicon crawl linked (upstream_payload), for the
    release each family lists. Nothing publishes their hashes, so a stored
    row is simply skipped."""
    from .vendors.silicon import DOWNLOAD_HEADERS, PAYLOAD_ONLY
    rows = conn.execute(
        "SELECT p.family, p.version, p.url, p.sha256 FROM upstream_payload p"
        " JOIN artefact a ON a.vendor = 'silicon' AND a.vendor_artefact_id = p.family"
        " AND a.version_raw = p.version AND a.last_seen = p.last_seen"
        # packs whose version is no driver's version have no such artefact:
        # take the rows the latest silicon crawl linked
        " UNION SELECT p.family, p.version, p.url, p.sha256 FROM upstream_payload p"
        f" WHERE p.family IN ({', '.join('?' * len(PAYLOAD_ONLY))})"
        " AND p.last_seen = (SELECT MAX(last_seen) FROM artefact WHERE vendor = 'silicon')"
        " ORDER BY 1", sorted(PAYLOAD_ONLY)).fetchall()
    n = 0
    for row in rows:
        if row["sha256"] and _held(conn, row["sha256"]):
            continue
        if limit is not None and n >= limit:
            break
        host = row["url"].split("/")[2]
        try:
            sha, _md5, size, _path = _download(client, row["url"],
                                               headers=DOWNLOAD_HEADERS.get(host),
                                               reject_html=True)
        except Exception as exc:
            log(f"FETCH FAIL silicon {row['family']} {row['version']}: {exc}")
            continue
        conn.execute("UPDATE upstream_payload SET sha256 = ?, file_size = ?"
                     " WHERE family = ? AND url = ?",
                     (sha, size, row["family"], row["url"]))
        n += 1
        log(f"fetched silicon {row['family']} {row['version']} "
            f"{size / 1e6:.1f} MB {sha[:12]}")
    return n


def _newest_per_family(rows) -> list:
    """Newest artefact per (vendor, family), plus every family-less artefact —
    enough for INF identity and HWIDs without mirroring vendors' full version
    history (ASUS alone lists 183 GB of historical driver payloads)."""
    from . import versions
    best: dict[tuple, object] = {}
    unassigned = []
    for r in rows:
        if r["family_id"] is None:
            unassigned.append(r)
            continue
        key = (r["vendor"], r["family_id"])
        if key not in best or (versions.compare_key(versions.parse(r["version_raw"]))
                               > versions.compare_key(versions.parse(best[key]["version_raw"]))):
            best[key] = r
    return list(best.values()) + unassigned


def _already_stored(conn, row) -> bool:
    sha = row["sha256"]
    if not sha and row["md5"]:
        # Another row for the same payload (same MD5) may know the SHA-256.
        peer = conn.execute(
            "SELECT sha256 FROM artefact WHERE md5 = ? AND sha256 IS NOT NULL LIMIT 1",
            (row["md5"],)).fetchone()
        sha = peer["sha256"] if peer else None
        if sha and _held(conn, sha):
            conn.execute("UPDATE artefact SET sha256 = ? WHERE artefact_id = ?",
                         (sha, row["artefact_id"]))
            conn.commit()
            return True
        return False
    return bool(sha) and _held(conn, sha)


def _held(conn, sha: str) -> bool:
    """In the store, or already extracted (the store may have been pruned)."""
    return stored_payload(sha) is not None or conn.execute(
        "SELECT 1 FROM payload_file WHERE payload_sha256 = ?1"
        " UNION ALL SELECT 1 FROM payload_empty WHERE payload_sha256 = ?1 LIMIT 1",
        (sha,)).fetchone() is not None


def prune(conn: sqlite3.Connection, keep_days: int, *, dry_run: bool = False,
          log=print) -> dict:
    """Delete stored payloads that are extracted and older than keep_days.
    Unextracted and quarantined payloads stay, so extract can still reach
    them; the grace period lets a recent extract fix re-read new payloads
    (older ones are fetched again if their rows are cleared)."""
    from .extract import extracted
    done = extracted(conn)
    cutoff = time.time() - keep_days * 86400
    n = size = 0
    for path in config.PAYLOAD_DIR.glob("*/*"):
        st = path.stat()
        if path.name.split(".")[0] in done and st.st_mtime < cutoff:
            n += 1
            size += st.st_size
            if not dry_run:
                path.unlink()
    stats = {"pruned": n, "gb": round(size / 1e9, 1)}
    log(f"prune{' (dry run)' if dry_run else ''}: {stats}")
    return stats


def _download(client: PoliteClient, url: str, *,
              headers: dict[str, str] | None = None,
              reject_html: bool = False) -> tuple[str, str, int, Path]:
    # Payloads reach 1.3 GB (AMD graphics); the listing-tier timeout is far
    # too short for them.
    resp = client.get(url, timeout=1800, headers=headers)
    if reject_html and "text/html" in (resp.headers.get("content-type") or ""):
        # a download host's refusal page, not the file (AMD without Referer)
        raise ValueError("got an HTML page instead of the file")
    body = resp.content
    sha = hashlib.sha256(body).hexdigest()
    md5 = hashlib.md5(body).hexdigest()
    ext = Path(url.split("?")[0]).suffix or ".bin"
    path = payload_path(sha, ext if len(ext) <= 5 else ".bin")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return sha, md5, len(body), path


def add_manual(conn: sqlite3.Connection, path: Path, run_date: str, *,
               families: list[str], version: str, url: str,
               published: str | None = None, log=print) -> str:
    """Store a silicon-vendor installer downloaded by hand (Realtek's files sit
    behind a CAPTCHA) and record it in upstream_payload for each family it
    covers, so extract and publish treat it like a fetched one. `url` is
    the vendor's download link, for provenance."""
    from . import db
    body = path.read_bytes()
    sha = hashlib.sha256(body).hexdigest()
    dest = payload_path(sha, path.suffix.lower() or ".bin")
    if not stored_payload(sha):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    for family in families:
        db.upsert_upstream_payload(conn, run_date, family=family, version=version,
                                   url=url, published=published)
        conn.execute("UPDATE upstream_payload SET sha256 = ?, file_size = ?"
                     " WHERE family = ? AND url = ?", (sha, len(body), family, url))
    log(f"stored {path.name} {len(body) / 1e6:.1f} MB {sha[:12]} for {', '.join(families)}")
    return sha
