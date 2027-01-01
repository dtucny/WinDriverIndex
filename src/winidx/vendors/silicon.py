"""Silicon-vendor download pages as upstream reference sources (roadmap §3).

Complements the WU Catalog with the authoritative "what the silicon vendor
itself ships" for the biggest families. Each entry is one public download
page and a version regex; metadata only, `source_type='upstream'`, same
isolation rules as wucatalog (never in vendor-lag / fetch / rule assignment).

Verified 2026-08-27: all pages return 200 to Chrome-impersonated requests and
carry extractable versions — and each was already ahead of every board
vendor (AMD chipset 8.08.12.551 vs best-listed 8.03.25.247; Intel chipset INF
10.1.20658.8883; Intel Wi-Fi 24.60.0.3). Pages are regex-fragile by nature: a
miss is logged loudly but never fails the crawl.
"""

from __future__ import annotations

import re
import sqlite3

from .. import db, versions
from ..families import inf_hwids_by_name

VENDOR = "silicon"
BROWSER_HEADERS = True   # amd.com / intel.com want full browser identity

# (family name, page url, version regex — group 1 is the version)
# Intel pages are addressed by download ID alone, which redirects to the
# page's current name. Intel renames pages (785597 went from
# intel-arc-iris-xe-graphics-windows to intel-arc-graphics-windows in Dec
# 2026) and the old name then serves the page without its download section.
PAGES: list[tuple[str, str, str]] = [
    ("AMD Chipset",
     "https://www.amd.com/en/support/downloads/drivers.html/chipsets/am5/x670.html",
     r"[Cc]hipset_[Ss]oftware_(\d+(?:\.\d+)+)"),   # AMD_… until 2026-09, amd_… since
    # Adrenalin from a representative Ryzen CPU page — the honest upstream
    # for the AMD iGPU family (board vendors list internal-scheme or even
    # date-string versions; AMD's marketing scheme is YY.M.P).
    ("AMD Graphics",
     "https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/"
     "ryzen-7000-series/amd-ryzen-7-7800x3d.html",
     r"Adrenalin\s+(\d+\.\d+\.\d+)"),
    ("Intel Chipset INF",
     "https://www.intel.com/content/www/us/en/download/19347.html",
     r"[Vv]ersion[^0-9]{0,20}(\d+(?:\.\d+){3})"),
    ("Intel Wi-Fi",
     "https://www.intel.com/content/www/us/en/download/19351.html",
     r"[Vv]ersion[^0-9]{0,20}(\d+(?:\.\d+){2,3})"),
    ("NVIDIA Graphics",
     "https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/"
     "AjaxDriverService.php?func=DriverManualLookup&psid=131&pfid=1067"
     "&osID=135&languageCode=1033&dch=1&numberOfResults=1",
     r'"Version"\s*:\s*"(\d+\.\d+)"'),
    ("Intel VGA",
     "https://www.intel.com/content/www/us/en/download/785597.html",
     r"[Vv]ersion[^0-9]{0,20}(\d+\.\d+\.\d+\.\d+)"),
    ("Intel Bluetooth",
     "https://www.intel.com/content/www/us/en/download/18649.html",
     r"[Vv]ersion[^0-9]{0,20}(\d+(?:\.\d+){2,3})"),
    # package version is NN.YY.mdd.build; the loose shape must not match the
    # Realtek-scheme adapter drivers also on the page (1168.28.50.1224)
    ("Killer Suite",
     "https://www.intel.com/content/www/us/en/download/19779.html",
     r"\b(\d{2}\.\d{2}\.\d{3}\.\d{4})\b"),
]

# Installer links for each release's INFs (upstream_payload): (page, regex),
# page None = the family's own page above. '{ver}' is the version that page
# lists (AMD's marketing 26.10.2, not the Driver Store version). AMD splits
# Adrenalin in two: '-win11-a' carries the older display branch (RDNA2 and
# the Raphael iGPU, 32.0.21045.x in 26.10.2) and is the one CPU pages like
# the 7800X3D's link; '-win11-b' carries RDNA3/4 (32.0.32015.x) and is
# linked from RDNA3/4 product pages. Both pages also link the previous
# release and a web installer with no drivers in it, hence the version.
# AMD's chipset package unpacks at run time (no static INFs) and Killer
# Suite is an application, so neither is fetched. Intel's Wi-Fi, Bluetooth
# and chipset INF installers are WiX Burn bundles (extract._burn).
_AMD_RX9070XT = ("https://www.amd.com/en/support/downloads/drivers.html/graphics/"
                 "radeon-rx/radeon-rx-9000-series/amd-radeon-rx-9070-xt.html")
_ADRENALIN = (r'(https://drivers\.amd\.com/drivers/whql-amd-software-'
              r'adrenalin-edition-{ver}-win11-%s\.exe)')
DOWNLOADS: dict[str, list[tuple[str | None, str]]] = {
    "NVIDIA Graphics": [(None, r'"DownloadURL"\s*:\s*"(https://[^"]+/{ver}/[^"]+\.exe)"')],
    "AMD Graphics": [(None, _ADRENALIN % "a"), (_AMD_RX9070XT, _ADRENALIN % "b")],
    "Intel VGA": [(None, r'(https://downloadmirror\.intel\.com/\d+/gfx_win_[\d.]+\.exe)')],
    "Intel Wi-Fi": [(None, r'(https://downloadmirror\.intel\.com/\d+/WiFi-[\d.]+-'
                           r'Driver64-Win10-Win11\.exe)')],
    "Intel Bluetooth": [(None, r'(https://downloadmirror\.intel\.com/\d+/BT-[\d.]+-'
                               r'64UWD-Win10-Win11\.exe)')],
    "Intel Chipset INF": [(None, r'(https://downloadmirror\.intel\.com/\d+/'
                                 r'SetupChipset\.exe)')],
}
# The artefact's url, where the crawled address isn't a page for people:
# NVIDIA's is the driver-lookup API (JSON; its DetailsURL is the release's
# page), and AMD's is the 7800X3D's page, odd for a Radeon owner. A pattern
# reads the link from the crawled body; a plain URL is used as is.
LINKS = {
    "NVIDIA Graphics": re.compile(r'"DetailsURL"\s*:\s*"(https:[^"]+)"'),
    "AMD Graphics": "https://www.amd.com/en/support/download/drivers.html",
}


def page_link(family: str, url: str, body: str) -> str:
    link = LINKS.get(family)
    if isinstance(link, str):
        return link
    m = link.search(body) if link else None
    return m.group(1).replace("\\/", "/") if m else url


# drivers.amd.com answers a request without an amd.com Referer with an HTML
# page (HTTP 200), not the file.
DOWNLOAD_HEADERS = {"drivers.amd.com": {"Referer": "https://www.amd.com/"}}

_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def download_link(pattern: str, body: str, listed: str) -> str | None:
    m = re.search(pattern.replace("{ver}", re.escape(listed)), body)
    return m.group(1) if m else None


def _record_downloads(conn, client, run_date, family, body, listed, ver, date, log):
    for i, (page, pattern) in enumerate(DOWNLOADS[family]):
        if page:
            snap = "si_" + re.sub(r"[^a-z0-9]+", "_", family.lower()) + f"_dl{i}.html"
            try:
                page_body = client.get(page, snapshot=snap).content.decode("utf-8", "replace")
            except Exception as exc:
                log(f"  silicon MISS {family}: installer page failed — {str(exc)[:60]}")
                continue
        else:
            page_body = body
        link = download_link(pattern, page_body, listed)
        if link:
            db.upsert_upstream_payload(conn, run_date, family=family,
                                       version=ver, url=link, published=date)
        else:
            log(f"  silicon MISS {family}: installer link {i} for {listed} not found")


def crawl(conn: sqlite3.Connection, client, run_date: str,
          *, limit: int | None = None, log=print) -> dict:
    pages = PAGES[:limit] if limit else PAGES
    out = _crawl_pages(conn, client, run_date, pages, log)
    _amd_chipset_components(conn, client, run_date, log)
    _realtek_lan(conn, client, run_date, log)
    _intel_lan(conn, client, run_date, log)
    return out


# AMD's chipset release notes list every driver in the package with its
# Windows 11 version; this maps those names to the INF each installs. The
# package itself is a runtime-unpacked installer with no static INFs, so these
# versions reach infs.json only this way. Extra HWIDs are for INFs no indexed
# package carries (observed on real machines: the SMBIOS-reported instance IDs).
_AMD_CHIPSET_RN = re.compile(
    r'href="((?:https://www\.amd\.com)?/en/resources/support-articles/'
    r'release-notes/RN-RYZEN-CHIPSET-[^"]+)"')
AMD_CHIPSET_INFS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    (r"AMD PCI Device Driver", ("amdpcidev.inf",), ()),
    (r"AMD I2C Driver", ("amdi2c.inf",), ()),
    (r"AMD UART Driver", ("amduart.inf",), ()),
    (r"AMD GPIO2 Driver", ("amdgpio2.inf",), ()),
    (r"PT GPIO Driver", ("amdgpio3.inf",), ("ACPI\\AMDIF031",)),
    (r"AMD PSP Driver", ("amdpsp.inf",), ()),
    (r"AMD IOV Driver", ("amdiov.inf",), ()),
    (r"AMD SMBUS Driver", ("smbusamd.inf",), ()),
    (r"AMD SFH I2C Driver", ("amdsfhkmdfi2c.inf", "amdsfhspbi2c.inf"), ()),
    (r"AMD SFH1\.1 Driver", ("amdsfhkmdf.inf", "amdsfhumdf.inf"), ()),
    (r"AMD MicroPEP Driver", ("amdmicropep.inf",), ()),
    (r"AMD Wireless Button Driver", ("amdwirelessbutton.inf",), ()),
    (r"AMD Interface Driver", ("amdinterface.inf",), ()),
    (r"AMD PPM Provisioning File Driver", ("amdppkg.inf",), ("ACPI\\AMDI0052",)),
    (r"AMD 3D V-Cache Performance Optimizer", ("amd3dvcache.inf",), ("ACPI\\AMDI0101",)),
    (r"AMD Application Compatibility Database", ("amdappcompat.inf",), ("ACPI\\AMDI0204",)),
]


def _rn_rows(body: str) -> list[list[str]]:
    import html as _html
    rows = []
    for tr in re.findall(r"<tr.*?</tr>", body, re.S):
        cells = [re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        rows.append(cells)
    return rows


# Realtek's own PCIe Ethernet page lists its retail Windows 11 NetAdapterCx
# package as '11.031.50'. Each chip's INF in that package carries the chip's
# prefix instead of 11 (rt25cx21: 1125.31.50.x, rt68cx21: 1168.31.50.x; Windows
# Update's 8127 build is 1127.31.50.603), which is the scheme the family water
# uses. The page omits the build (fourth) part and the files sit behind a
# CAPTCHA, so they are downloaded by hand (`winidx add-payload`, keyed by the
# page's download link). When the stored installer is the release the page
# lists, each family gets its chip INF's full DriverVer (1125.031.50.0603);
# otherwise 'prefix.31.50', a version prefix. The NDIS package (10.80.50,
# rt640x64.inf) is recorded only from a stored installer: as a prefix it
# would cover every 10.080.50.x build already listed. The 'Not Support Power
# Saving' variants (x.x.20) install differently named INFs (rt25cx21x64sta)
# and are never recorded as releases.
REALTEK_LAN_URL = "https://www.realtek.com/Download/List?cate_id=584"
REALTEK_DOWNLOAD = "https://www.realtek.com/Download/ToDownload?type=direct&downloadid="
REALTEK_LAN_FAMILIES = {"Realtek 8168 LAN": ("1168", "rt68cx21x64.inf"),
                        "Realtek 8125 LAN": ("1125", "rt25cx21x64.inf"),
                        "Realtek 8126 LAN": ("1126", "rt26cx21x64.inf")}
_RTK_NETADAPTER = re.compile(r"^Win11 Auto Installation Program \(NetAdapterCx\)$")
_RTK_NDIS = re.compile(r"^Win10/Win11 Auto Installation Program \(NDIS\)$")


def _realtek_row(body: str, title: re.Pattern) -> tuple[str, str | None, str | None] | None:
    """(package version, ISO date, download link) of the row titled exactly so."""
    for tr in re.findall(r"<tr.*?</tr>", body, re.S):
        cells = [c for row in _rn_rows(tr)[:1] for c in row if c]
        # the download cell comes first and may carry button text ("Fast
        # Download Alternative Link", seen Dec 2026): find the title cell
        at = next((i for i, c in enumerate(cells) if title.match(c)), None)
        if at is None:
            continue
        cells = cells[at:]
        if len(cells) >= 3 and re.fullmatch(r"\d+\.\d+\.\d+", cells[1]):
            m = re.fullmatch(r"(\d{4})/(\d{2})/(\d{2})", cells[2])
            dl = re.search(r"downloadid=(\d+)", tr)
            return (cells[1], f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None,
                    REALTEK_DOWNLOAD + dl.group(1) if dl else None)
    return None


def parse_realtek_lan(body: str) -> tuple[str, str] | None:
    """(package version, ISO date) of the Win11 NetAdapterCx package with
    power saving (the '- Not Support Power Saving' build is a variant)."""
    row = _realtek_row(body, _RTK_NETADAPTER)
    return row[:2] if row else None


def _stored_inf_ver(conn, url: str | None, version: str, inf: str) -> str | None:
    """DriverVer of `inf` in the hand-stored installer behind `url`, if that
    installer is the release the page lists now."""
    if not url:
        return None
    row = conn.execute(
        "SELECT i.driver_ver FROM upstream_payload p JOIN inf i ON i.payload_sha256 = p.sha256"
        " WHERE p.url = ? AND p.version = ? AND lower(i.path) LIKE ?",
        (url, version, "%" + inf)).fetchone()
    return row["driver_ver"] if row else None


def _realtek_lan(conn, client, run_date, log) -> int:
    try:
        body = client.get(REALTEK_LAN_URL, snapshot="si_realtek_lan.html"
                          ).content.decode("utf-8", "replace")
    except Exception as exc:
        log(f"  silicon MISS Realtek LAN: fetch failed — {str(exc)[:80]}")
        return 0
    found = _realtek_row(body, _RTK_NETADAPTER)
    if not found:
        log("  silicon MISS Realtek LAN: NetAdapterCx row not found (layout changed?)")
        return 0
    pkg, date, url = found
    major, minor, rev = pkg.split(".")
    if major != "11":
        log(f"  silicon MISS Realtek LAN: unexpected package scheme {pkg}")
        return 0
    ndis = _realtek_row(body, _RTK_NDIS)
    for title, row in (("NetAdapterCx", found), ("NDIS", ndis)):
        if row and row[2] and not conn.execute(
                "SELECT 1 FROM upstream_payload WHERE url = ? AND version = ?"
                " AND sha256 IS NOT NULL", (row[2], row[0])).fetchone():
            log(f"  silicon: Realtek {title} {row[0]} not stored — download {row[2]}"
                f" by hand and run `winidx add-payload` for its INF build")
    n = 0
    for family, (prefix, inf) in REALTEK_LAN_FAMILIES.items():
        fam = conn.execute("SELECT family_id FROM family WHERE name = ?",
                           (family,)).fetchone()
        if not fam:
            continue
        ver = (_stored_inf_ver(conn, url, pkg, inf)
               or f"{prefix}.{int(minor)}.{int(rev)}")
        db.upsert_artefact(
            conn, run_date, vendor=VENDOR, vendor_artefact_id=family,
            kind="driver", family_id=fam["family_id"], source_type="upstream",
            version_raw=ver, version_normalised=versions.parse(ver).normalised_json,
            release_date=date, os_raw="Win11 64",
            description_text=f"Realtek NetAdapterCx {pkg} — Silicon-vendor download page",
            url=REALTEK_LAN_URL)
        n += 1
        log(f"  silicon: {family:20} -> {ver} ({date or 'no date'})")
        if ndis and (nver := _stored_inf_ver(conn, ndis[2], ndis[0], "rt640x64.inf")):
            db.upsert_artefact(
                conn, run_date, vendor=VENDOR, vendor_artefact_id=f"{family} (NDIS)",
                kind="driver", family_id=fam["family_id"], source_type="upstream",
                version_raw=nver, version_normalised=versions.parse(nver).normalised_json,
                release_date=ndis[1], os_raw="Win10/Win11 64",
                description_text=f"Realtek NDIS {ndis[0]} — Silicon-vendor download page",
                url=REALTEK_LAN_URL)
            log(f"  silicon: {family + ' (NDIS)':20} -> {nver} ({ndis[1] or 'no date'})")
    conn.commit()
    return n


# Intel's Ethernet Adapter Complete Driver Pack: one zip (1.4 GB at 31.4)
# with every wired driver, a directory per adapter line and OS
# (Release_31_4/PRO2500/Winx64/W11/e2fn.inf). The pack's own version (31.4)
# is no driver's version, so it is never an artefact: the payload is recorded
# under PAYLOAD_ONLY_FAMILY for fetch/extract, and once its INFs are stored
# each family below gets a silicon artefact at its Windows 11 INF's
# DriverVer. The per-OS "Network Adapter Driver for Windows 11" package on
# Intel's site lags the pack (31.3 / e2fn 2.1.5.12 while the pack had 31.4 /
# 2.1.5.15, Dec 2026), so the pack is the source.
INTEL_LAN_URL = ("https://www.intel.com/content/www/us/en/download/15084.html")
INTEL_LAN_PAYLOAD_FAMILY = "Intel LAN"
INTEL_LAN_FAMILIES = {"Intel I225/I226 LAN": "e2fn.inf",
                      "Intel I219 LAN": "e1dn.inf"}
# families whose upstream_payload rows have no silicon artefact of the same
# name and version (fetch takes the latest crawl's rows as they are)
PAYLOAD_ONLY = {INTEL_LAN_PAYLOAD_FAMILY}
_INTEL_LAN_ZIP = re.compile(r'(https://downloadmirror\.intel\.com/\d+/Release_(\d+(?:\.\d+)+)\.zip)')


def parse_intel_lan(body: str) -> tuple[str, str, str | None] | None:
    """(pack version, zip url, ISO date) from the Complete Driver Pack page."""
    m = _INTEL_LAN_ZIP.search(body)
    if not m:
        return None
    url, ver = m.group(1), m.group(2)
    # the page tabulates every past release's date; the current one follows
    # the 'Version NN.N' teaser as 'December 18, 2026'
    date = None
    v = re.search(r"Version\s+" + re.escape(ver) + r"\s*</span>", body)
    d = re.compile(r"([A-Z][a-z]{2})[a-z]*\s+(\d{1,2}),\s*(\d{4})").search(
        body, v.end(), v.end() + 400) if v else None
    if d:
        import datetime as _dt
        try:
            date = _dt.datetime.strptime(" ".join(d.groups()), "%b %d %Y").date().isoformat()
        except ValueError:
            pass
    return ver, url, date


def _intel_lan(conn, client, run_date, log) -> int:
    try:
        body = client.get(INTEL_LAN_URL, snapshot="si_intel_lan.html"
                          ).content.decode("utf-8", "replace")
    except Exception as exc:
        log(f"  silicon MISS Intel LAN: fetch failed — {str(exc)[:80]}")
        return 0
    found = parse_intel_lan(body)
    if not found:
        log("  silicon MISS Intel LAN: driver pack link not found (layout changed?)")
        return 0
    pack, url, date = found
    db.upsert_upstream_payload(conn, run_date, family=INTEL_LAN_PAYLOAD_FAMILY,
                               version=pack, url=url, published=date)
    n = 0
    for family, inf in INTEL_LAN_FAMILIES.items():
        fam = conn.execute("SELECT family_id FROM family WHERE name = ?",
                           (family,)).fetchone()
        ver = _stored_inf_ver(conn, url, pack, "/w11/" + inf)
        if not fam or not ver:
            if fam:
                log(f"  silicon: {family:20} -> pack {pack} not stored yet (next fetch)")
            continue
        db.upsert_artefact(
            conn, run_date, vendor=VENDOR, vendor_artefact_id=family,
            kind="driver", family_id=fam["family_id"], source_type="upstream",
            version_raw=ver, version_normalised=versions.parse(ver).normalised_json,
            release_date=date, os_raw="Win11 64",
            description_text=f"Intel Ethernet Adapter Complete Driver Pack {pack}"
                             f" ({inf}) — Silicon-vendor download page",
            url=INTEL_LAN_URL)
        n += 1
        log(f"  silicon: {family:20} -> {ver} ({date or 'no date'})")
    conn.commit()
    return n


def parse_chipset_rn(body: str) -> list[tuple[str, str, str, tuple[str, ...]]]:
    """(component title, Windows 11 version, INF name, extra HWIDs) from the
    release notes' driver table (header row: '', Windows 10, Windows 11, ...).
    'Not Applicable' and unmapped components are skipped."""
    out = []
    win11 = None
    for cells in _rn_rows(body):
        if "Windows 11" in cells:
            win11 = cells.index("Windows 11")
            continue
        if win11 is None or len(cells) <= win11 or not versions.parse(cells[win11]).tuple:
            continue
        for pattern, infs, extra in AMD_CHIPSET_INFS:
            if re.match(pattern, cells[0], re.I):
                out += [(cells[0], cells[win11], inf, extra) for inf in infs]
                break
    return out


def _amd_chipset_components(conn, client, run_date, log) -> int:
    snap = conn.execute("SELECT 1 FROM family WHERE name = 'AMD Chipset'").fetchone()
    if not snap:
        return 0
    try:
        page = client.get(next(u for f, u, _ in PAGES if f == "AMD Chipset"),
                          snapshot="si_amd_chipset.html").content.decode("utf-8", "replace")
        href = _AMD_CHIPSET_RN.search(page)
        if not href:
            log("  silicon: AMD chipset release-notes link not found")
            return 0
        url = href.group(1)
        url = url if url.startswith("http") else "https://www.amd.com" + url
        body = client.get(url, snapshot="si_amd_chipset_rn.html"
                          ).content.decode("utf-8", "replace")
    except Exception as exc:
        log(f"  silicon: AMD chipset release notes failed — {str(exc)[:60]}")
        return 0
    # the article's JSON-LD carries its publish date
    m = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', body)
    date = m.group(1) if m else None
    # the drivers page carries no date; the notes for the same version do
    # (and a date kept from an earlier version would be wrong)
    title = re.search(r"<title>[^<]*?(\d+(?:\.\d+){3})", body)
    conn.execute("UPDATE artefact SET release_date ="
                 " CASE WHEN version_raw = ? THEN ? END"
                 " WHERE vendor = ? AND vendor_artefact_id = 'AMD Chipset'",
                 (title.group(1) if title else None, date, VENDOR))
    n = 0
    known = inf_hwids_by_name(conn)
    for title, ver, inf, extra in parse_chipset_rn(body):
        db.upsert_upstream_inf(
            conn, run_date, source="amd-release-notes", inf_name=inf,
            driver_ver=ver, published=date,
            hwids=sorted(known.get(inf, set()) | set(extra)), title=title, url=url)
        n += 1
    pruned = db.prune_upstream_inf(conn, run_date, "amd-release-notes")
    log(f"  silicon: AMD chipset components -> {n} INF versions"
        + (f", pruned {pruned}" if pruned else ""))
    if n == 0:
        log("  silicon MISS AMD chipset components: table not parsed (layout changed?)")
    return n


_RN_HREF = re.compile(r'href="(/en/resources/support-articles/release-notes/'
                      r'[^"]+)"')
_STORE_VER = re.compile(r"Windows Driver Store Version\s*"
                        r"(3\d\.0\.\d{4,5}\.\d+)")


def _amd_store_version(client, drivers_body: str, log) -> str | None:
    """INF-scheme version from the release notes linked on the drivers page.
    A notes page can carry several editions (Adrenalin + PRO); the max is
    the current consumer branch."""
    href = _RN_HREF.search(drivers_body)
    if not href:
        log("  silicon: AMD release-notes link not found — keeping marketing version")
        return None
    try:
        body = client.get("https://www.amd.com" + href.group(1),
                          snapshot="si_amd_graphics_rn.html"
                          ).content.decode("utf-8", "replace")
    except Exception as exc:
        log(f"  silicon: AMD release notes fetch failed — {str(exc)[:60]}")
        return None
    hits = [m.group(1) for m in _STORE_VER.finditer(body)
            if versions.parse(m.group(1)).tuple]
    return max(hits, key=lambda v: versions.compare_key(versions.parse(v))) \
        if hits else None


def _crawl_pages(conn, client, run_date, pages, log):
    n = n_new = 0
    for family, url, pattern in pages:
        fam = conn.execute("SELECT family_id FROM family WHERE name = ?",
                           (family,)).fetchone()
        if not fam:
            log(f"  silicon: family {family!r} not in DB — skipping")
            continue
        snap = "si_" + re.sub(r"[^a-z0-9]+", "_", family.lower()) + ".html"
        try:
            body = client.get(url, snapshot=snap).content.decode("utf-8", "replace")
        except Exception as exc:
            log(f"  silicon MISS {family}: fetch failed — {str(exc)[:80]}")
            continue
        matches = [m for m in re.finditer(pattern, body)
                   if versions.parse(m.group(1)).tuple]
        if not matches:
            log(f"  silicon MISS {family}: version pattern found nothing "
                f"(page layout changed?)")
            continue
        # a page can carry both '24.60.0' and '24.60.0.3' — take the max
        m = max(matches, key=lambda x: versions.compare_key(versions.parse(x.group(1))))
        ver = listed = m.group(1)
        # best-effort release date near the version match: ISO first (AMD),
        # then US format (Intel), within a generous window
        window = body[m.end():m.end() + 3000]
        iso = re.search(r"(\d{4}-\d{2}-\d{2})", window)
        mon = re.search(r"([A-Z][a-z]{2})[a-z]*\s+(\d{1,2}),\s*(\d{4})", window)
        if mon and not iso:
            import datetime as _dt
            try:
                iso = None
                date_mon = _dt.datetime.strptime(
                    f"{mon.group(1)} {mon.group(2)} {mon.group(3)}",
                    "%b %d %Y").date().isoformat()
            except ValueError:
                date_mon = None
        else:
            date_mon = None
        dm = _DATE.search(window)
        if iso and (not dm or iso.start() < dm.start()):
            date = iso.group(1)
        elif date_mon:
            date = date_mon
        else:
            date = (f"{dm.group(3)}-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}"
                    if dm else None)
        desc = f"Silicon-vendor download page: {family}"
        if family == "AMD Graphics":
            # AMD's marketing string (26.8.1) can't be ordered against the
            # INF-scheme versions every board vendor lists, and the mapping
            # is a lookup table, not an algorithm (31.0.24002.92 = Adrenalin
            # 23.40.02). The linked release notes publish the INF form —
            # 'Windows Driver Store Version 32.0.31041.1004' — so record
            # THAT as the version and keep the marketing name in the text.
            store = _amd_store_version(client, body, log)
            if store:
                desc = f"Adrenalin {ver} — {desc}"
                ver = store
        _, is_new = db.upsert_artefact(
            conn, run_date, vendor=VENDOR,
            vendor_artefact_id=family,
            kind="driver",
            family_id=fam["family_id"],
            source_type="upstream",
            version_raw=ver,
            version_normalised=versions.parse(ver).normalised_json,
            release_date=date,
            os_raw="Win11 64",
            description_text=desc,
            url=page_link(family, url, body),
        )
        n += 1
        n_new += is_new
        log(f"  silicon: {family:20} -> {ver} ({date or 'no date'})")
        if family in DOWNLOADS:
            _record_downloads(conn, client, run_date, family, body, listed, ver,
                              date, log)
        conn.commit()
    log(f"silicon: {n} families matched, {n_new} new")
    return {"boards": 0, "listings": n, "new_artefacts": n_new}
