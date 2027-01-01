# Empirical findings

Answers to the spec's open questions plus operational discoveries, dated.
Spec references: doc/spec.md §9–10.

## 2026-08-26 — spec §10 step 1 probes

### Gigabyte `?v=` IS the payload MD5 — confirmed

Downloaded `PreInstall_9.3.3.117.zip` (385,737 bytes) from
`download.gigabyte.com/FileList/Driver/...?v=3e6276410f8eaa97f1b9a614a75325c0`;
local `md5sum` matches the `?v=` value exactly. Gigabyte artefact identity is
therefore free at Tier 1 — no download needed for within-vendor dedup or
change detection.

### ASRock `download.asrock.com` is NOT enumerable

- It is S3 behind CloudFront (`server: AmazonS3`, `x-amz-*` headers,
  `x-amz-cf-pop: MNL52-P1`).
- Directory paths (`/Drivers/`, `/Drivers/All/WLAN/`) return HTTP 200 with an
  **empty body** — no index page. `/Drivers/All/` oddly 403s.
- S3 `ListObjectsV2` (`/?list-type=2&prefix=...`) returns a custom 404, so
  bucket listing is blocked at the edge.
- Conclusion: the catalogue must be reached through board Download.html pages,
  as the spec's fallback assumed. Silver lining: S3 `ETag` on single-part
  objects is the payload MD5 (multipart ones carry a `-N` suffix and are not),
  and `last-modified` is served — HEAD requests give cheap change detection.

### Gigabyte www is behind Akamai TLS-fingerprint filtering

- Plain curl/httpx → 403 site-wide regardless of User-Agent
  (`errors.edgesuite.net` reference page).
- Chrome-impersonated TLS via `curl_cffi` → 200.
- Chrome TLS **with an overridden honest UA** → 403: Akamai checks UA/TLS
  consistency. The listing crawler must present full Chrome identity; the
  honest-UA policy is applied where vendors allow it.
- `download.gigabyte.com` (the payload CDN) accepts plain clients with an
  honest UA — Tier-2 fetches stay honestly identified.

### Gigabyte catalogue shape

- `GetProducts` (product line 2) returns 3,278 motherboards in one ~236 KB
  call; entries are just `productId`/`skuId`/`productName`.
- Name-based chipset scoping (`winidx.scope`) marks 313 boards in scope —
  in line with the spec's 150–250 estimate once revision variants are counted.
- `GetProductTabDataAsync/Support/{id}` matches the spec: `download` tab →
  `child[]` categories (`driver`, `bios`, `utility`, …) → `data[]` entries
  with `fileName`, `fileVersion`, `fileSize`, `fileReleaseDate`, `filePath`,
  and the `info[]` facet list (`infoParentId` 32 = component, 35 = OS with
  147 = Win11 x64, 36 = language).

### MSI (probed after Gigabyte crawl)

- Same Akamai posture as Gigabyte: full Chrome identity required on
  www.msi.com (honest UA → 403 even with Chrome TLS).
- CSRF token via `csrf-token` meta tag on any support page; needed only for
  the ~8 enumeration calls, panel API confirmed tokenless.
- Only filter type 1 (Product Segment) carries tags for motherboards: 7 series
  tags. 448 unique products across them; 177 in scope by name-based chipset
  matching.
- Panel response: `result.downloads` is a dict of
  `{category title: [entries]}` **with stray non-list keys** (`type_title`,
  `os`) mixed in, and occasionally list-of-string values — parser must
  type-check both levels.
- `download_sha256` quirk confirmed exactly as spec §4.1 (`SHA-256:{hex}<br>`);
  `download_id` 32767 = AMD chipset driver, matching the spec's example.
- **MSI download URLs are not version-addressed**
  (`dvr_exe/mb/amd_chipset_drivers_am4_am5.zip`) — the same URL is overwritten
  with new versions over time. `download_id` is the only safe artefact
  identity; never key on URL. Also means a Tier-2 fetch must happen close to
  the Tier-1 observation or the hash may not match the listing.
- The 313-board Gigabyte crawl: 11,435 listings → 4,089 artefacts, of which
  3,909 are per-board BIOS images; **drivers dedup to 150 unique artefacts**
  (each with a distinct MD5). Spec §2's ~15-family/enormous-dedup premise is
  holding: top artefact (Realtek audio 6.0.9927.1) is shared by 220 boards.

## 2026-08-26 — §10 step 4 validation gate: PASSED

Fetched the same-version driver pairs from MSI and Gigabyte and extracted:

- **MediaTek Wi-Fi 7 v5.7.0.4669**: INF sha256 `7e16f455…` and SYS
  `e77858fc…` byte-identical across both vendors, despite different wrappers
  (Gigabyte nests a self-extracting .exe; MSI ships flat).
- **MediaTek Bluetooth v1.1044.0.556**: likewise identical (`5957917e…` /
  `86056ea8…`).
- Payload-level hashes differ everywhere, as §6.1 predicted. INF-level
  identity works; the project premise holds.

Related discoveries:

- **AMD chipset packages are unextractable statically**: a single
  `AMD_Chipset_Software.exe` — custom LZMA-packed PE, no embedded
  cab/zip/7z signatures, unpacks only at runtime. 7-Zip sees a bare PE.
  Family assignment for these rides on the (unambiguous) listing name;
  HWIDs for the AMD chipset family need another source later.
- **MSI reuses/renumbers version strings**: `download_id` 32767 now carries
  `7.12.04.858` but the identical sha256 the spec recorded against
  `8.03.25.247` — consistent with in-place URL overwrites. Also two live
  download_ids (32767, 33274) share a version string but have different
  payloads.
- MSI labels the spec's motivating RZ616 driver "AMD WIFI Drivers"
  (AMD-rebadged MediaTek). Needs INF-evidence merge into the MediaTek Wi-Fi
  family.
- **Known family-rule gap**: MediaTek Wi-Fi 6E (3.x line) and Wi-Fi 7 (5.x
  line) are separate silicon/version lines currently lumped as one family,
  which corrupts that family's water level. Split via HWID sets once the
  backfill extraction completes. Check Realtek Wi-Fi (8852 vs 8922) for the
  same issue.

## 2026-08-26 — ASRock is behind Imperva Incapsula

All listing properties (www.asrock.com, pg.asrock.com, www.asrock.com.tw)
serve an Incapsula JS-challenge interstitial (HTTP 200, ~850 bytes, iframe to
`/_Incapsula_Resource`). Not passed by: plain curl, curl_cffi Chrome
impersonation, or headless Chromium (headless-shell and full, with
webdriver masking, 30 s + reloads). Suspected IP-reputation component —
this connection is in the Converge CGNAT ranges the spec §9 already flags
for one unrelated block. `download.asrock.com` (CloudFront) is NOT
challenged, so Tier-2 payload fetches are unaffected; only listing pages are
gated.

Options, in order of preference:
1. Re-test from a different egress (alternate ISP path per spec §9) — if it
   passes there, this is IP scoring and a scheduled crawl just needs to run
   from that path.
2. Harvest `incap_ses_*`/`visid_incap_*` cookies from a real browser session
   and reuse them in curl_cffi (cookies are long-lived); breaks unattended
   weekly runs but fine for backfill.
3. Stealth-browser forks (patchright/camoufox) if 1–2 fail.

**RESOLVED (same day) via option 2 — browser-harvested cookies.** Cookies
from a real Firefox session pass Incapsula with *plain curl TLS* plus the
harvesting browser's User-Agent — no impersonation needed once the cookies
exist. Convention: `data/asrock_cookies.txt`, line 1 = Cookie header value,
line 2 = the browser's User-Agent. Key detail: each Incapsula site id needs
its own `visid_incap_*` cookie — pg.asrock.com is site 2836327,
www.asrock.com is 2784046 — so visit **both** hosts in the browser before
copying. The crawler skips a host whose cookie is missing and says so.

pg.asrock.com crawled 2026-08-26: 69 in-scope boards, 1,234 listings,
123 unique artefacts (content-addressed URLs dedup exactly as §4.3
promised; SHA-256 inline on every entry; `ClickRate(...)` onclick carries
clean category + version). The download URL *path* is the authoritative
kind taxonomy (/Drivers/, /BIOS/, /Utility/). 'SATA Floppy Image' = F6
preinstall packages; AzureWave-branded radios carry Realtek silicon.
**www.asrock.com — cookie relay does NOT work; camoufox does.** Corrected
finding: replaying real-browser cookies for www always re-challenges — the
Incapsula session is bound to the solving browser's TLS fingerprint. (An
earlier "curl reuse works" note was a misread: the 300-char preview cut off
before the `_Incapsula_Resource` marker; it was the challenge page.) Three
cleared-www-cookie pastes from the user all re-challenged through curl,
confirming binding.

**Working path: headless Camoufox** clears both hosts unaided and instantly.
Two gotchas resolved:
- The browser it fetches (152.0.4-beta.29) hits a
  `Browser.setDefaultViewport` protocol error on `new_page()` with camoufox
  0.4.11 + playwright 1.62. Fix: create the page in a `no_viewport=True`
  context.
- `camoufox fetch` has no version pin and pulls latest; keep package+browser
  in step, and use the no_viewport workaround.

Crawler ships **camoufox primary, cookie-relay fallback**. Snapshots are
client-agnostic, so pg's cookie-crawled pages cache-hit and only www is
browser-fetched on the switch-over.

Tier-2 note: 4 of 29 ASRock payloads hash-MISMATCH their published SHA-256
(Realtek_Audio v9879.1, Floppy v9.3.3.245, ASMedia_SATA3 v3.3.5, ASMedia_USB4
v1.0.0.0) — the file at the content-addressed URL was evidently repacked
after the page hash was written. So ASRock URLs are version-addressed, not
truly content-addressed; treat the published hash as advisory and keep the
computed one authoritative. The four rows keep their published hash and the
payloads are stored under their computed hash for later reconciliation.

First four-vendor publish (828 boards, 55 families): ASRock's Phantom
Gaming listings are dramatically stale — median lag 617 d, 67/69 boards
>365 d behind (pg subset only; the www catalogue may differ).

## 2026-08-26 — ASUS crawl

- Honest User-Agent accepted (no TLS gate, unlike MSI/Gigabyte).
- `PDHashedId` confirmed not validated — empty string works on GetPDDrivers
  (spec §4.4 open question closed).
- **`Id` and even download URLs vary per board for the same payload**:
  13,451 listings resolved to only 503 distinct published sha256 values and
  1,869 distinct URLs. Artefact identity = published sha256 (fallback: URL
  basename); never the Id.
- **ASUS lists deep version history**: 1,108 unique driver artefacts totalling
  183 GB — far beyond the spec's estimate, because every historical version
  stays listed. Tier-2 policy for ASUS: fetch newest per (vendor, family)
  plus unassigned only (`winidx fetch --newest-only`); the metadata rows
  carry versions/dates for the lag metric without payloads.
- Naming needs its own rule set ('AMD RZ616 Wi-Fi' = rebadged MediaTek,
  'MD RAID' typo, 'MTK'/'QCA'/'RTK' abbreviations, 'Marvell' = Aquantia
  AQtion). After normalising `_`→space and matching URL basenames:
  1,314/1,317 drivers assigned, 0 INF conflicts; only MSI's 3 bare
  'BlueTooth Driver' entries stay parked for INF evidence.

## 2026-08-26 — INF-evidence pass and first full publish

- Depth-2/3 extraction + content-sniffing (7z flattens .msi contents to
  extensionless file-table stream names) recovered INFs from installer-style
  packages. MSI's three bare 'BlueTooth Driver' entries resolved to **Intel
  Bluetooth** purely by HWID overlap.
- Generation splits are HWID-anchored (MediaTek Wi-Fi 6E DEV_0608/0616/7902
  vs Wi-Fi 7 DEV_0717/0738; BT via USB PIDs), with same-version adoption and
  a version-major fallback. AMD RZ-series families fold into the MediaTek
  subfamilies through the same pass. 'MTK ACX' turned out to be a separate
  BT LE-Audio companion driver line (mtkbtacx.inf), also bundled inside main
  BT packages.
- Known bundle relationships (Killer ⊃ Intel Wi-Fi + I225, chipset INF ⊃
  serial-io/GNA, DTT ⊃ IPF, BT ⊃ LE-Audio) are whitelisted in the INF
  cross-check; everything else flags. Final state: 1,314/1,317 rule-assigned
  + 3 evidence-assigned, **0 conflicts**.
- **Vendor renumbering caught and corrected**: AMD repacks MediaTek BT with
  its own version scheme (listing '1.8240.169' for the canonical '1.10xx'
  line), which falsely topped the 6E water level. Publish now uses each
  payload's INF DriverVer whenever INF evidence exists and none of it
  matches the listing version.
- First three-vendor publish (759 boards, 53 families, 26,868 HWID files).
  Vendor lag v0 (interpret with care until ASRock lands and preinstall/beta
  handling is reviewed): median lag ASUS 37 d, MSI 120 d, Gigabyte 158 d;
  boards >365 d behind on ≥1 family: Gigabyte 291/313, ASUS 225/269,
  MSI 65/177.

## 2026-08-26 — full four-vendor index (ASRock www included)

Camoufox unlocked www.asrock.com: ASRock 69 → 365 boards. First complete
publish: **1,124 boards, 55 families, 1,534 driver artefacts, 35,458 HWID
files, 0 INF conflicts.** Two new bundle relationships whitelisted from
ASRock www payloads: Realtek HD-audio packages bundle the USB-audio
component; Gigabyte ships combined WLAN+BT packages (its BT-only
'mb_driver_640' also needed a specific rule so its 'WLAN+BT' hint stopped
pulling it into Realtek Wi-Fi). 9 more ASRock payloads hash-MISMATCH their
published SHA-256 (in-place repacks, as before) — stored under computed hash,
listing hash kept.

Final vendor lag (all four; still interpret with the §7 caveats):
| vendor | boards | median | p90 | worst | >365d |
|---|---|---|---|---|---|
| asrock | 363 | 172 | 1298 | 2969 | 308 |
| asus | 269 | 45 | 676 | 1631 | 229 |
| gigabyte | 313 | 175 | 1367 | 1655 | 291 |
| msi | 177 | 114 | 340 | 1878 | 65 |

MSI clearly best-maintained (p90 340 d, only 37% of boards >1yr behind);
ASRock/Gigabyte worst (>90% of boards a year-plus behind on ≥1 family).
Store: 35 GB payloads, 744 MB published JSON.

## 2026-08-26 — live on Cloudflare R2

First deploy done. Canonical base: **https://windriverindex.tucny.com**
(bucket `windriverindex`, custom domain). Verified: 200 + application/json,
`access-control-allow-origin: *`, Brotli on the wire, `latest/` = 1h
revalidate, `/v1/{date}/` = immutable. Credentials live in
~/.config/winidx/r2.env (chmod 600, account API token, never committed).

Outstanding CDN tweak: responses show `cf-cache-status: DYNAMIC` — Cloudflare
doesn't edge-cache `.json` by default, so add a Cache Rule (hostname
windriverindex.tucny.com → Eligible for cache, Edge TTL = use cache-control)
to stop every request falling through to R2 and burning Class B ops.

## 2026-08-26 — human-readable landing page

`public/index.html` (self-contained, theme-aware dashboard: vendor-lag
scorecard, back-catalogue heatmap, worst-offender boards, JSON links, GitHub
links) deploys to the bucket root. Serves fine at /index.html.

Two Cloudflare notes:
- **Root `/` 404s.** R2 custom domains don't resolve an index document.
  Fix (one-time, free): tucny.com → Rules → Transform Rules → Rewrite URL →
  when hostname = windriverindex.tucny.com AND URI path = "/", rewrite path
  to /index.html. Serves the page at / without changing the URL.
- **Plain `python-urllib` UA gets 403** (Cloudflare bot protection) while
  curl/browsers work. Fine for humans, but a driver-checker using a default
  UA may be blocked — consider a WAF/bot exception for the /v1/ paths if
  programmatic consumers hit it.

## Related prior art — Lenovo publishes what §1 says nobody does (laptops)

Lenovo Legion Toolkit's "check for driver and software updates" is a Vantage
replacement that reads Lenovo's public, machine-readable update catalogs —
no scraping. Two flavors:
- Per-machine-type (MTM) catalog (what LLT/Vantage/System Update use):
  individual packages (driver/BIOS/firmware/app) with version, date,
  checksum, URL — maps directly onto our artefact model.
- Enterprise deployment catalog https://download.lenovo.com/cdrt/td/catalogv2.xml:
  coarser whole-OS driver *packs* + BIOS per model; carries version, date,
  crc (SHA-256), md5, URL. Verified current (2026-01 entries).

Implications for this project:
- Refines spec §1: the "no machine-readable source of truth" claim is
  vendor-specific. The four in-scope desktop-board vendors don't publish one;
  Lenovo (laptops) does. LLT is a working instance of the §11 client checker —
  but per-vendor only ("latest Lenovo ships for this MTM"), the same blind
  spot §1 critiques in MSI Center / Armoury Crate. Our cross-vendor,
  HWID-family water level is the differentiator LLT/Lenovo lack.
- Cheapest future laptop source (§2 "leave the door open"): clean public
  catalog, SHA-256+MD5 (slots into the content-addressed store and INF dedup),
  no anti-bot (cf. the ASRock Incapsula fight). Would add a laptop-side data
  point for the RZ616 family from the motivating story.
- LLT is GPL — learn endpoints from it, don't reuse code (we'd hit Lenovo's
  catalog directly anyway). Not built; laptops are out of v1 scope.

## Environment notes

- Python 3.14.7 via uv (system python3 is 3.12; `uv python install 3.14`).
- Crawls run from a PH Converge connection; see spec §9 for the AU routing
  pathology if anything AU-hosted is slow.

## Graphics cards (v0.3, 2026-08-27)

- Card enumeration: Gigabyte product line 3 (1,606 products), MSI product
  line 4 / `product_line=vga` (580), ASUS typeid 1233 (1,877). Era gate =
  RTX 30/40/50, RX 6000/7000/9000, Arc A/B (`scope.extract_gpu`; the token
  regex must eat `™` between brand and number — 67→388 in-scope difference).
- **MSI ships no GPU drivers at all**: every one of 477 card driver panels
  is an `os: []` husk plus a `Drivers[].downloads_html` HTML blurb pointing
  at the NVIDIA App / vendor download sites. Only VBIOS + utilities are
  versioned. Not a parser gap — verified 0/477 panels contain a file.
- The three AIB postures: ASUS updates card pages (median worst-lag 65 d),
  Gigabyte freezes them near launch (median 1,228 d), MSI delegates.
- Upstream GPU silicon sources: NVIDIA AjaxDriverService JSON (gfwsl) for
  GeForce, Intel Arc page 785597, AMD Adrenalin page (existing). NVIDIA's
  Windows driver INF scheme is 32.0.15.xxxx (=5xx.xx marketing); Intel's is
  32.0.101.xxxx — same major, so one Dell manifest that titles a GeForce
  package with an Intel-scheme version pollutes the NVIDIA major-32
  same-line footnote (cosmetic, single package).
- ASRock cards (Arc/Radeon) not yet enumerated — different page family.

## HP (v0.3, 2026-08-28)

- HPIA cloud catalog: `hpia.hpcloud.hp.com/ref/platformList.cab` (603
  commercial platforms, per-OS `IsWindows11` flags = the era gate) +
  `ref/{sid}/{sid}_64_11.0.{release}.cab` per platform. The release id in
  the URL must be LOWERCASE (`22h2`; `22H2` 404s). XML is UTF-8 where
  Dell's catalogs are UTF-16 — `_extract_cab` sniffs.
- Solutions/UpdateInfo carry version, ISO date, category, silicon vendor,
  ftp.hp.com URL, MD5+SHA256. Softpaq ids (spNNNNNN) are globally stable →
  free cross-platform dedupe. Multi-name platforms (840/846/850 G5 = 83b2)
  become one board per product name sharing artefacts.
- HP phrasings needed rules: "Intel NIC Driver", "Intel WLAN Driver",
  "Intel Video Driver and Control Panel" (iGPU), "Realtek High-Definition
  (HD) Audio", "HP Integrated Audio — REALTEK".
- Fleet posture: median lag 712 d, 99% of systems >1 yr behind on at least
  one family, but only 6% silent ≥2 yr — HP keeps posting packages, pinned
  at validated-but-old versions.
- No consumer lines in HPIA (Pavilion/OMEN/Victus/Envy) — HP Support
  Assistant has no public catalog equivalent.

## 2026-09-13 — second full refresh: ASRock publishes a wrong SHA256

- ASRock's Realtek Audio `2422_UAD_WHQL` listing carries the SHA256 of the
  SATA Floppy `20.2.6.1025.3` zip (`c0fa7500…`). When the floppy payload was
  fetched, the audio artefact inherited Intel RST INFs by hash and tripped
  three INF conflicts. `assign` now runs `_untrust_shared_hashes`: one vendor,
  one published hash, two URLs, two families → keep the hash only on the
  artefact whose URL basename appears inside the payload's paths, NULL the
  other. Idempotent because the crawler re-stamps listed hashes every run.
- Phantom Gaming host (`pg.asrock.com`) was being skipped as "did not clear
  Incapsula" — NOT a cookie problem (Camoufox is the primary path and solves
  both hosts). Its index now embeds the post-challenge sensor loader
  `/_Incapsula_Resource?SWJIYLWA=` on the solved page, and the crawler treated
  any `_Incapsula_` string as a challenge. `_is_challenge` now matches only
  the interstitial (SWUDNSAI iframe) or the incident page. pg had been
  silently skipped since 2026-09-02 (only one board, Z790 PG Lightning SE, is
  pg-only; every other PG board is also on www).
- HP: six `ref miss` 404s are brand-new G2q platforms without reference cabs
  yet — benign.
- Extract: one ASRock payload is a non-archive .exe and one Dell Intel
  graphics cab is corrupt (`igd11dxva32.dl_` data error) — the two
  `failed` are expected, not pipeline faults.
- Windows Update Catalog picker was querying Realtek Bluetooth with
  `PCI\VEN_10EC&DEV_B851` (a Wi-Fi id) and took a **Net** driver's
  6101.19.138.600 as the Bluetooth water. Two causes: `_VEN_IDS` knew only
  Realtek's PCI vendor id (10EC), so every USB Bluetooth id (0BDA) was
  dropped as "foreign silicon" and only the combo card's Wi-Fi PCI ids
  survived; and nothing checked the returned row's class. Fixes: USB VIDs
  added (Intel 8087, Realtek 0BDA); Bluetooth families query USB prefixes
  only; rows whose title class word ("Net Driver Update") is known and not
  among the family component's classes are rejected.
- Class map calibration from the catalog snapshots: Intel SST (audio) and
  Intel GNA (npu) rows are "System Driver Update", so audio and npu accept
  System; Intel ME's only rows were `net` (Wi-Fi 9260 id contamination) and
  AMD Chipset's dropped rows were AMD RAID (SCSIAdapter) — both correctly
  rejected. Intel ME now has no upstream row, which is right.
- Order matters: the catalog crawl ranks query ids by family HWIDs, so it
  must run AFTER extract/assign of the same refresh, not alongside the
  vendor crawls (running it first ranked from the previous cycle's ids and
  picked different prefixes for AMD Graphics / Realtek Wi-Fi).
- `publish` diffs "What changed" against the LOCAL public/v1 files. Publishing
  twice before deploying (as when fixing something mid-refresh) shrinks the
  delta to the minutes between the two publishes. Before the final publish,
  restore `water-level.json`, `boards.json`, `changes.json` from the live
  `/v1/latest/` (still the last deploy) so the delta spans deploy-to-deploy.

## 2026-09-22 — third full refresh: memory profile and a Dell audio bundle

Run inside a memory-accounted systemd scope (`systemd-run --user --scope
-p MemoryAccounting=yes`, sampling `memory.current`/`memory.stat` every 5 s):

| stage | peak anon RSS | peak cgroup charge (incl. page cache) |
|---|---|---|
| crawl (8 sources in parallel) | 1.15 GB | 2.2 GB |
| fetch --newest-only (494 payloads, 30 GB) | 1.2 GB | 6.0 GB |
| extract (325 payloads) | **3.3 GB** | 7.1 GB |
| assign / wucatalog | 45 MB | 4.5 GB |
| publish (110k files) | 134 MB | 6.4 GB |

Anonymous memory is what a box actually needs: ~3.5 GB, set by 7-Zip
unpacking gigabyte-scale NVIDIA/Intel packages in `extract`. The crawl-stage
figure is almost entirely the Camoufox browser for ASRock (~1.3 GB RSS);
every Python crawler is 70–160 MB. The cgroup charge above that is
reclaimable page cache from streaming payloads to disk, not a requirement.
A 4 GB box works; 8 GB avoids swapping while page cache is hot.

- Wall clock 3 h 44 min: crawls 2 h 23 min (Gigabyte 2 h 23 min alone —
  its edge slow-walked us for the first 90 min with 30–80 s gaps that match
  the 60 s request timeout + one retry, then recovered to 1–5 s; the same
  crawl took 36 min on 09-13), fetch 1 h 12 min, extract 3 min, everything
  else under 1 min each, deploy separate.
- Crawl: 436 new artefacts (ASUS 191, Dell 73, Lenovo 65, MSI 36, ASRock 34,
  Gigabyte 26, HP 11). 13 new machines, 4 water moves (Intel DTT 9.x →
  26.03.101.171 via MSI, Intel VGA 32.0.101.9030 via silicon, two wucatalog).
- Fetch: 13 hash mismatches, all the known kind — the three ASRock in-place
  repacks (Floppy 9.3.3.245, ASMedia SATA3, ASMedia USB4), nine MSI md5s,
  one Dell (YRR93). Stored under computed hash, listing hash kept.
- Extract: 2 failures, both corrupt AT THE VENDOR (payload sha256/md5 match
  what the vendor publishes): Gigabyte's NVIDIA 545.84 package
  (`6036227e…`, 7-Zip "Headers Error", 616.92 from the same line extracts
  fine) and ASUS `DRV_VGA_Intel_SZ_TSD_W11_64_V3101013678` (`b167405a…`,
  truncated zip, `igd11dxva32.dl_` data error — the same file the 09-13 note
  attributed to Dell; it has re-failed on every run since 08-27). Failed
  payloads were never recorded, so they were retried each run and `extract`
  exited 1 whenever `failed > 0`: the weekly unit's stop-before-publish
  guard would have tripped every week. Now: a failed unpack goes into
  `payload_quarantine` (sha, reason, date) and is skipped by later runs;
  `winidx extract --retry-quarantined` clears the table first (use after
  improving the unpacker). The stage's failure exit is reserved for the
  systemic case — failures outnumbering successes (7-Zip missing, tmp
  full) — so a handful of vendor-corrupt files never blocks publish. The
  282 no-INF payloads are still re-unpacked every run (nothing is recorded
  for them; ~3 min, harmless).
- Assign: one INF conflict, `gna.inf` 3.05.00.1611 spanning Intel Chipset
  INF / Intel GNA / Realtek Audio. Dell's retail-named "Realtek High
  Definition Audio Driver" 9RT47 (6.0.9954.3) bundles the whole Intel
  SST/SoundWire/GNA companion set (14 Intel INFs next to 40 Realtek/Dell
  extension INFs) exactly like the OEM laptop audio packages.
  `BUNDLE_OK` gains (Realtek Audio, Intel GNA) and, because the cross-check
  is pairwise over every family sharing the hash and the same gna.inf ships
  in the chipset INF utility, (Realtek Audio, Intel Chipset INF).
- HP's platform list carries "HP ProDesk 405 G6 Small Form Factor PC" under
  two platform ids; both are indexed as separate machines (5478, 5480).
- Every published file now carries `"license": "CC-BY-4.0"` beside
  `schema_version` (repo: MIT code, CC BY 4.0 data — LICENSE, LICENSE-DATA).

## 2026-09-28 — consumer feedback: HWID ownership, INF versions, SMBIOS keys

Prompted by a driver-checker app built on the published data (replies in
doc/upstream-requests.md).

- One INF is not one chip. Realtek's `rt640x64.inf`/`rt25cx21x64.inf` bind
  8125, 8126, 8127, 8136, 8161, 8168… in a single file (600 KB of SUBSYS
  lines), and ship in all three LAN generations' packages plus the odd
  combined LAN+WLAN bundle. Family HWID sets built as "every HWID of every INF
  in the family's payloads" put 27% of HWIDs in several families, and
  by-hwid (last writer wins) then answered at random. What worked: split
  anchors own their HWIDs outright, and an INF counts for a family only when
  it is in a consistent share of that family's payloads, relative to the
  family that carries it most (INF_RIDE_ALONG = 0.5). An absolute
  payload-count rule fails: DTT and chipset-INF bundles carry the IPF INF
  more often than IPF's own packages, which would strip IPF of every HWID.
- The INF regex scan also catches `[Strings]` keys (`…DEVICEDESC`),
  registry paths (`Services\pci\Parameters`) and `PCI\VID_…` tokens. A
  "no dots" rule is wrong: `SWC\AMDOCL-23.19` is a real ID.
- by-hwid repeated each family's full `known_versions` (every vendor URL) in
  every HWID file: 9.1 GB for 65k files, and the per-file `generated` stamp
  made every deploy re-upload all of it. Moved to by-family/; by-hwid is
  now ~40 MB.
- SMBIOS keys the catalogs already carried: Dell `systemID` = SMBIOS SKU
  Number; HP platform `SystemID` = baseboard product; Lenovo machine type =
  first 4 characters of the MTM product name (catalogv2 lists every sibling
  type); MSI BIOS file names start with the board code (`7C96v1L9` =
  MS-7C96, in the baseboard product string). Several MSI boards share a code
  (MEG X570 ACE/UNIFY = MS-7C35).
- Missing by-hwid files return Cloudflare's 27 KB HTML 404 (Custom Error
  Rules are paid-plan only). The zone's Browser Cache TTL (4 h) also
  overrode shorter origin values: 404s were cached 4 h and every latest/
  file went out as max-age=14400, not the uploaded 300. Set to "Respect
  Existing Headers" on 2026-09-28; latest/ now serves max-age=300. A
  dashboard-managed Worker on windriverindex.tucny.com/v1/* now turns R2 404s
  into `{"error":"not_found"}` (application/json, CORS, max-age=300); its
  same-zone fetch() goes straight to R2. Free plan: 100k Worker
  requests/day, and every /v1 request counts.

## 2026-09-29 — BIOS versions (third round of consumer feedback)

- Windows reports a BIOS's build date, and vendors publish it later: willow's
  M3CN50WW was built 2026-04-23 and published in August. Only a version
  comparison can say "current".
- Lenovo gives three dates for one BIOS package: pcsupport file `Date`,
  shown on the web page (2026-08-03); the System Update descriptor's
  `<ReleaseDate>` (2026-08-07, used by the index and by Vantage); and
  `Updated`, the document's "Last Modified" (2026-08-20). The document's
  "Original Publish Date" (2023) is the first BIOS in the series.
- ASUS files Intel ME update tools (component "Intel ME", 1,137 rows) and
  audio/USB firmware ("Firmware") under BIOS; ASRock has 14 "Firmware" rows.
  The BIOS stage excludes both.
- BIOS version strings and SMBIOS `BIOSVersion`: ASUS, Gigabyte, ASRock,
  Dell and Lenovo consumer are identical. HP's SMBIOS string is
  `<family> Ver. <version>`, and some SoftPaqs append a revision
  (`02.21.00 A 1`). MSI lists `<board code>v<ver>` (`7D73v1L2`) where SMBIOS
  has `1.L2`. Lenovo Think catalogv2 strings mix forms (`1.36`,
  `M1UKT79A_1.0.0.121`, `BIOS1.63_EC1.34`, `(none)-1.12`,
  `R1FET65W(1.39)_R1PET45W(1.37)`).
- Windows Update updates software-component INFs (SWC\ IDs) on their own,
  so installed Realtek service/HSA/APO and Nahimic versions run ahead of
  every board vendor's package. The Catalog search answers exact IDs only,
  and OEM builds of one INF register different IDs (Nahimic
  `a-volutenhapo4swc.inf`: AID_0002 has no builds, AID_0802 tops out at
  4.15.4.0, AID_0302 at 5.0.9.0). Newest is therefore per ID. Only IDs
  bound by exactly one INF file name are queried.
- AMD's chipset release notes (RN-RYZEN-CHIPSET-*) carry a per-driver
  version table (Windows 10 / Windows 11 columns) and a JSON-LD
  `datePublished`. The package installer has no static INFs, so this is the
  only source for those INF versions.
- AMD's HD Audio bus INF `amdafd.inf` binds only `PCI\VEN_1002&CC_0403(00)`.
  Crash Defender `amdfendr.inf` binds `ROOT\AMDLOG`, which the INF scan
  regex doesn't include.
- NVIDIA's lookup service lists releases the day they ship (617.14 on
  2026-09-22, the same day as that refresh's crawl, which missed it).
- 2026-09-29 refresh: Windows Update query picks are fragile. Family HWID
  sets hold every ID of every INF in the family's packages (4,023 for
  Realtek 8125, incl. 8126/8127/8168), and ranking by newest INF date let
  fresh INFs reorder the top 3: 8125 was answered by an 8127 driver,
  RST lost the B06F/B07F ids that carry 21.1, MediaTek 6E lost DEV_7920
  (the only id with 3.6.2.1427; all 6E chips tie because one INF binds
  them). Now: owned HWIDs, Realtek LAN anchors only, rank by (INF version,
  date), 6 queries per family (~235 per run).
- Upstream pruning keys on `last_seen < run_date`, so a same-day re-run
  keeps rows an earlier run wrote. After changing wucatalog family rules
  mid-day, delete the affected rows by hand.
- Realtek download centre (realtek.com/Download/List?cate_id=N): 584 = PCIe
  Ethernet (Win11 NetAdapterCx `11.031.50` + NDIS `10.80.50`), 585 = USB
  Ethernet (`115X.23.20`), 593 = legacy HD Audio R2.83 (non-DCH, 2024; the
  page tells users to get codec drivers from the OEM), 590 = card reader
  (10.0.26100.21378, older than Dell's), 660–675 = 2017–2019 Wi-Fi. Pages
  answer a plain browser UA. Downloads go through SubmitDownloadRequest ->
  token -> /Download/Captcha: CAPTCHA-gated, so metadata only. The
  NetAdapterCx package number maps to per-chip INF prefixes
  (11.031 -> 1125.31 / 1126.31 / 1127.31 / 1168.31).

## 2026-10-23 — fifth full refresh

- ASUS retired `support/api/product.asmx/GetPDBIOS`: HTTP 200 with
  `{"Result":null,"Status":"FAIL"}` for every pdid. `support/webapi/
  ProductV2/GetPDBIOS` (same params) returns the same Files entries with a
  relative `DownloadUrl.Global`, and more history (5,541 BIOS images from
  2019–2024 not listed before; no hash or URL overlap with existing rows).
- Microsoft Update Catalog now rate-limits search: after ~15 queries at
  1.5 s it serves a normal 200 page saying "Too many search requests.
  Please wait a few minutes and try again." At 5 s spacing a 400-query run
  hit it once and cleared after a 90 s + 180 s backoff.
- Intel Chipset INF device IDs return unrelated Intel "System" driver
  updates on the Catalog (2622.10.2.0); the family is now WU-blocklisted.
- Run: crawls 16:24–17:29 (all first try), fetch 76 min (502 payloads),
  extract 3 min; 1,248 new artefacts before the ASUS BIOS re-crawl.


## 2026-11-01 — silicon-vendor installers (fourth round of consumer feedback)

- Every silicon page links its installer: NVIDIA's AjaxDriverService JSON
  (`DownloadURL`, 1.04 GB for 621.01), AMD's CPU/GPU driver pages, Intel's
  download pages (`downloadmirror.intel.com`). All answer ranged GETs to a
  Chrome-impersonated client.
- `drivers.amd.com` needs `Referer: https://www.amd.com/`; without it the
  installer URL returns a 21 KB HTML page with a 200/206 status, not an error.
- AMD splits each Adrenalin release into two installers, each ~1 GB:
  `…-win11-a.exe` carries the older display branch (26.10.2: driver
  25.10.45.20 = Driver Store 32.0.21045.20006, `u0205498.inf`, 276 AMD
  device IDs incl. the Raphael iGPU `DEV_164E` and RX 6000 `73BF`, no
  RDNA3/4) and `…-win11-b.exe` the current one (26.20.15.12 = 32.0.32015.12012).
  CPU pages with an RDNA2 iGPU (7800X3D) link only `-a`; RDNA3/4 pages (RX
  9070 XT, 7840HS) only `-b`. The release notes list both Driver Store
  versions; `_amd_store_version` takes the max, so AMD Graphics water is the
  `-b` branch's and is not reachable for `-a` devices.
- AMD renamed the chipset installer from `AMD_Chipset_Software_…` to
  `amd_chipset_software_8.09.28.1124.exe` (seen on the 2026-10-23 crawl);
  the case-sensitive pattern found nothing and the 2026-09-29 row stood.
- Intel Wi-Fi, Bluetooth and Chipset INF installers are WiX Burn bundles
  (IDK `SFX.exe`): 7-Zip sees only the PE; `-t#` splits off an inner PE,
  whose overlay holds the UX cab and an attached-container cab of
  extensionless files (UTF-16 INFs, `.cat`, MSIs). Not unpacked yet. The
  Intel Arc/Iris package (`gfx_win_*.exe`) opens directly.
- pci.ids has no subsystem entries for recent cards (none under
  `10DE:2782`); NVIDIA INFs list some board-partner SUBSYS IDs
  (`2782&SUBSYS_51301462`) but name them all by chip. VBIOS downloads,
  which embed the subsystem ID, exist for 152 ASUS, ~170 Gigabyte and 9 MSI
  cards of 1,353.

## 2026-11-01 — HP payloads (issue #9) and the AMD Chipset water (issue #13)

- HP softpaq URLs (`ftp.hp.com/pub/softpaq/spNNNNNN-NNNNNN/spNNNNNN.exe`)
  are the payloads, and 7-Zip opens them directly. Newest per family plus
  unassigned: 382 softpaqs, 14.8 GB; 381 fetched in ~2 h, every sha256
  matching the catalog; `sp170138` is a 404.
- The INFs exposed rule misses that text alone had hidden: HP and Lenovo
  title AMD's NPU "AMD Neural Processing Unit (NPU)" or (first Ryzen AI
  builds) "AMD Image Processing Unit (IPU)", which Intel NPU's `neural
  processing` claimed; Intel's Meteor Lake NPU is the "Movidius Vision
  Processing Unit (VPU)"; HP writes "XMM 7560R+" with a space. Dell's
  "Intel Software Integrated Package" carries the Serial IO and PMT INFs HP
  ships separately, and Dell's Radeon packages carry `kipudrv.inf`.
- Intel WWAN (XMM 7360/7560, every line ends 2024) has a Dell 6.x line,
  an HP 2.x line and HP 0.5.x; INF evidence now puts 12 Dell rows in the
  family, so the water is Dell's 6.19041.03006.1. Neither answer means much
  for a discontinued modem.
- AMD Chipset water was 7.12.30.211 although board vendors had listed 8.x
  since March: the highest raw version was Dell's 20.100.0 (2020-22), the
  majority guard rejected it and jumped to the dominant 7.x line, so 8.x was
  never a candidate. HP's `19.10.RC10.190514a` parses as 10.190514 and a
  Windows Update 10.0.1.42 row keeps that line from looking stale.
- Intel's Wi-Fi and Bluetooth installers are WiX Burn bundles: `7zz -t#`
  splits the stub; the second PE's overlay holds the UX cab (with
  `BurnManifest` mapping container ids like `a20` to `WiFiDriver\Netwtw08.INF`)
  and the attached-container cab. Bluetooth's INFs sit in an MSI inside the
  container, as `filXXXX` streams; each INF's `CatalogFile=` gives its name.
  Intel's `SetupChipset.exe` is Advanced Installer (`AICustAct.dll`), mostly
  a bundled .NET 4.7.2; its INFs are not in any format 7-Zip opens.
- The same carving opens 61 Dell installers that had yielded no INFs.

## 2026-11-01 — Realtek's own LAN installers (issue #15)

- Realtek's download links (`/Download/ToDownload?type=direct&downloadid=N`)
  call `SubmitDownloadRequest`, which returns a token for a human CAPTCHA
  page; there is no direct file URL. The files were downloaded by hand and
  stored with `winidx add-payload`.
- PCIe NetAdapterCx 11.031.50 (`Install_PCIE_Win11_11031_DMAROFF_09222026`):
  `rt25cx21x64.inf` 1125.031.50.0603 and siblings for 8126/8127/8168/8166/
  8124/8110, all DriverVer 2026-06-03, plus `rtots640x64.inf` 10.080.50.0407.
- NDIS 10.80.50, listed 2026-10-05: `rt640x64.inf` **10.080.50.0407**
  (2026-04-07), the build ASRock and Dell already list. ASRock's
  `Realtek_LAN(v10.080.0525.2026).zip` carries that same INF; the label is
  ASRock's.
- "Not Support Power Saving" variants (x.x.20) install `…sta.inf` files
  (`rt25cx21x64sta.inf` 1125.031.20.0603, `rt640x64sta.inf` 10.080.20.0407),
  so a device on one reports a different INF name.
- USB Ethernet (cate_id 585): Win11 `rtu5Ncx22x64sta.inf` 115N.23.20.0605
  (8152/8153/8155/8156…), Win10 `rtump64x64sta.inf` 10.68.20.0605.

## 2026-11-01 — Dell self-extracting zips; Extension INFs and HWID ownership

- 218 stored payloads (mostly Dell) are zips behind a PE stub: Dell's
  `…_WIN64_….EXE` for Cypress USB-C (`CyUcmClient.inf`), Intel WAPI, Intel
  LAN (`e1d.inf`), Killer, panel drivers. `7zz` opens them only as PE (the
  stub's sections) and refuses `-tzip`; `-t#` reports one "zip" spanning the
  whole file. Python's `zipfile` reads them from the central directory at
  the end. 120 of them carry INFs; the rest are firmware and applications.
- `USB-C Connector Manager` and `Intel WAPI` (Dell-only, issue #9) get
  HWIDs from them: `ACPI\CYP0002`–`CYP0006` (were mis-owned by Intel Serial
  I/O) and WAPI's `SWC\VID_8086&WAPI&SID_0010`.
- Intel's `WapiExtension.inf` is an **Extension** INF binding every Intel
  Wi-Fi card bare (`PCI\VEN_8086&DEV_095A`) — and one ME device. It is in
  every WAPI package, so ownership by coverage gave WAPI the 7265 IDs and
  took them off Intel Wi-Fi, whose own INFs bind them only with SUBSYS.
  Extension-only ownership now no longer excludes families binding the
  device (by base ID) in a base INF. A global "extensions never claim a
  base INF's HWIDs" rule is wrong: DTS and OEM audio families are mostly
  Extension INFs and lost most of their HWIDs under it.

## 2026-11-02 — lag by silicon vendor (`silicon-lag.json`)

The question: is HP's 597-day median HP's, or the silicon it ships (Realtek
audio, MediaTek)? Same pairings as vendor-lag, split by family.silicon_vendor:

- Intel is most of the pairings (23.7k of ~46k) and the slowest big
  silicon vendor, median 298 days; Realtek 209; AMD 246; NVIDIA 162;
  MediaTek the most current at 103. OEM parts (camera, fingerprint, card
  reader: laptop-only families) are the worst rows (median 985), and
  Qualcomm (1231).
- HP is slow on every silicon row, though not always the slowest: Intel
  597 (worst; Lenovo next at 414), AMD 415 (Gigabyte worse, 629), Realtek
  403 (Lenovo worse, 464). On Realtek Audio specifically HP sits at the
  common 168 days; Dell (587) and Lenovo (446) are the slow ones there.
- Mix-adjusted (each pairing minus its family's all-vendor median): HP is
  the only vendor whose median pairing is behind its peers, +56 days, with
  57% of its pairings behind the family median (Gigabyte and Lenovo 45%,
  ASUS 29%). So the 597 is HP's, not Realtek's.
- Caveat: lag counts from the water level, which moves when anyone
  (including the silicon vendor) ships; families with frequent releases
  carry more lag for everyone. That is what the per-row reading controls.
  Many families' lags cluster on one water date (168 days for Realtek Audio
  at most vendors), so medians are lumpy.

Follow-up (consumer review): days behind can't see the silicon vendor's
pace. At a water nobody moves, every vendor at it reads 0; behind it, lag
is at least the water's age (Qualcomm's 1,231 for everyone is its
Bluetooth water from 2023-06). Water age per family is the direct test of
"stopped shipping":

- Median newest-driver age: MediaTek 82 days, NVIDIA 86, Realtek 104,
  AMD 167, Intel 186, Qualcomm 622. No Realtek or MediaTek family's water
  is over a year old; MediaTek's are WU / ASRock / Lenovo builds from
  2026-02 to 2026-09. So MediaTek's ~100-day lag is not a stagnant water.
- Stale waters are Intel's (7 of 28 families over a year: WWAN 2,322 days,
  I211 LAN, WAPI, Killer LAN, Thunderbolt 539), OEM parts (Camera 1,779,
  USB Audio Firmware Tool, USB-C Connector Manager), Qualcomm Bluetooth,
  DTS.
- "Versions behind" does not work from this data: the index holds builds,
  not releases. Every board vendor's build counts (Realtek Audio: 49
  distinct line builds a year), parallel lines mix in, and NVIDIA bumps
  the major each release, so per-line counting collapses it. The crawl
  overwrites the silicon/WU artefact each run (one row per family), so
  there's no upstream release history to count from. Published as
  `builds_behind` / `builds_365d` with that definition; a real releases
  count needs the upstream history kept.

## 2026-11-02 — abandonment vs fading support

- "Never updated since launch" barely exists outside graphics cards: 3 of
  1,640 boards launched ≥2 years ago with a usable launch date. Listing
  dates are package dates (HP 100%, MSI/Lenovo ~99%, ASUS 91%, Dell 87%
  equal the artefact's own date), so a launch date has to come from
  elsewhere: the oldest BIOS, which for MSI lands a median 14 days before
  its published launch (p10 −115, p90 +15). HP (1.2 BIOS per board) and
  Lenovo (2.5) keep only recent BIOS, so they can't be dated.
- Graphics cards are where day-one abandonment is common: 256 Gigabyte
  cards list one NVIDIA driver from launch and nothing since.
- Support span (launch → newest package, median across a board's
  families): MSI 3.5 yr, Dell 3.2, ASRock 3.0, ASUS 2.7, Gigabyte 1.7.
  BIOS spans 3.6–4.1 yr for all five. Gigabyte is the outlier: 12.9% of
  boards' typical family stopped within a year, and on 21.1% BIOS updates
  kept coming a year after the last driver package of any kind (ASRock
  10.6%, ASUS 3.8%, Dell 0.3%, MSI 0).
- "Any family updated" is too generous a span: shared platform packages
  (AMD chipset on every AM4 board) keep ~80–100% of boards "updated"; the
  per-family median is the measure published.


## 2026-12-07 — dependency ceilings: playwright and Python 3.15

- camoufox 0.5.8 and 0.5.9 require `playwright<1.63`. Dependabot's bump to
  playwright 1.65 resolved by falling back to camoufox 0.4.11 (the last
  release without the cap, and the one with the setDefaultViewport
  breakage). `pyproject.toml` now floors camoufox at 0.5.8 and Dependabot
  ignores playwright 1.63+.
- Python 3.15 breaks the ASRock crawl. `fpgen` (camoufox's fingerprint
  generator) decodes its lookup tables with `base64.b85decode`, and 3.15
  raises `binascii.Error: Incomplete Base85 group` on data 3.14 accepted, so
  `Camoufox.__enter__` fails before the browser starts. Everything else
  (tests, the other seven crawlers) passes on 3.15.2. Stay on 3.14 until
  fpgen is fixed; Dependabot ignores Python minor bumps for the image.

## 2027-01-01 — Intel's Ethernet driver pack (issue #25)

Intel publishes wired drivers two ways: per-OS packages ("Network Adapter
Driver for Windows 11", download 727998, 40 MB) and the Ethernet Adapter
Complete Driver Pack (download 15084, one 1.4 GB zip). The per-OS package
lags the pack: on 2026-12-31 it was 31.3 with `e2fn.inf` 2.1.5.12 while the
pack was 31.4 with 2.1.5.15, the version Windows Update already carried. So
the pack is the source.

- The pack's version (31.4) is no driver's version and must never become an
  artefact in a LAN family, where it would top the water. Its payload is
  recorded under "Intel LAN" in `upstream_payload` with no artefact
  (`silicon.PAYLOAD_ONLY`; fetch takes those rows from the latest crawl).
  Once extracted, I225/I226 and I219 get silicon artefacts at the DriverVer
  of `W11/e2fn.inf` and `W11/e1dn.inf`, so the first refresh after a new
  pack records the payload and the next one moves the version.
- Layout: `Release_31_4/<line>/Winx64/<os>/`, lines PRO1000 (1 GbE: e1d,
  e1dn, e1r), PRO2500 (I225/I226: e2f, e2fn), PROXGB/PRO40GB/PROCGB (server),
  OS dirs W11, NDIS68 (Windows 10), WS2022, WS2025. Only 79 of its 1,050
  files are INFs.
- The pack is not always newest: its `e1dn.inf` was 20.0.3.28 while OEM
  packages and Windows Update had 20.0.3.35.
- The page gives the current release's date as "December 18, 2026" after
  the version teaser; the table of dates below it lists past releases only.

