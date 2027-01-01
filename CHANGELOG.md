# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims
to follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The
published data schema is versioned separately (see `schema_version` in every
`public/v1/*.json` file).

## [Unreleased]

## [0.11.0] — 2027-01-01

### Added

- The refresh runs in Docker (`compose.yaml`, `ops/docker/`): a toolchain
  image (uv, 7-Zip, innoextract from master, rclone, Camoufox) run against a
  mounted checkout, with the payload store mountable from a NAS. Host setup
  and storage sizing are in `ops/docker/README.md`.
- `winidx prune --keep-days N` deletes extracted payloads past a grace
  period. Fetch now treats an extracted payload as held, so a pruned store
  doesn't trigger downloads again.
- `winidx extract --retry-empty` re-attempts payloads that unpacked to
  nothing indexable.
- Community files: contributing guide, security policy, code of conduct,
  accessibility statement, issue forms and a pull request template.
- Dependabot watches the refresh image's base, uv and rclone images.
- Intel's Ethernet Adapter Complete Driver Pack is a silicon source (#25):
  its INFs reach `infs.json` with source `silicon`, the I225/I226 and I219
  families get a silicon-vendor version from its Windows 11 INFs
  (`e2fn.inf`, `e1dn.inf`), and the Intel LAN families' `download_hint`
  points at the pack instead of Intel's Driver & Support Assistant.
- `infs.json` rows carry `silicon_files`: for each silicon-vendor package
  that ships the INF, the package's URL and version and the INF's path
  inside it (`Release_31_4/PRO2500/Winx64/W11/e2fn.inf`).
- `boards.json` and the by-board files fill `revision` (text, `"1.0/1.1"`)
  and a new `revisions` list (`["1.0", "1.1"]`) for boards listed per
  hardware revision (Gigabyte `(rev. 1.0/1.1)`, MSI `(Rev 2)`), parsed from
  the name (#26). `revision` briefly went out as a list on 31 December 2026,
  which WdiCheck 0.7.0 and earlier could not parse; it is text again.

### Changed

- The landing page widens to 1400px and the per-machine page to 1200px;
  prose keeps a readable line length.
- Dependencies: curl-cffi 0.17.0, camoufox 0.5.9, pytest 9.2.0 and the
  transitive set; uv 0.13.13 in the refresh image. camoufox now has a floor
  of 0.5.8, because a playwright bump past its cap resolved back to 0.4.11.
- The Docker refresh installs as a system unit under `/opt/WinDriverIndex`,
  and `WINIDX_NETWORK=host` covers hosts whose Docker bridge has no route out.

### Fixed

- Realtek's LAN page gained button text in its download cell (by early
  December 2026), which the row parser read as the title, so the Realtek LAN silicon
  source had found nothing since. It now finds the title cell.
- Intel renamed its graphics driver page and the old address serves it
  without the download section, so the installer link was missed. Intel
  pages are now addressed by download ID, which redirects to the current
  name; the Intel `download_hint` links use the same form.
- The refresh script and systemd unit fetch `--newest-only`; plain `fetch`
  queued every historical driver version (~2.2 TB).
- Payloads that unpack to nothing indexable are recorded (`payload_empty`).
  Extract reopened them on every run, and a pruned store fetched them again.
- A timed-out request is retried with backoff (3 s, 30 s, 2 min) instead of
  once; a single hang at Gigabyte's API ended a whole refresh.
- HP's Realtek audio softpaqs for AMD laptops carry AMD's ACP INFs, which
  tripped the INF cross-check against AMD Graphics.
- Lenovo's pcsupport began refusing the crawler's own User-Agent on the MSE
  product trees (403), which silently enumerated no Legion/LOQ machines.
  Those requests use the browser-header client, and a failed tree now stops
  the crawl.

## [0.10.0] — 2026-11-02

### Added

- `silicon-lag.json` families carry their water's age (`water_age_days`:
  how long since anyone shipped a newer driver), and silicon vendors
  the median across their families and `families_water_over_365d`. Days
  behind alone reads 0 for every vendor at a water nobody moves.
  `share_current` (pairings at the water) per row and cell.
- `builds_behind` per pairing (by-board files, `silicon-lag.json`
  medians) and `builds_365d` per family: distinct builds any source
  published. They are not silicon releases (board vendors' own builds
  count, parallel lines mix in), so they don't normalise for a silicon
  vendor's cadence.

- Support spans (`dashboard.json` `support`, landing page "How long do
  they get updates?"): per vendor, how long after launch a board's driver
  families and its BIOS kept getting updates, the share whose typical
  family stopped within a year, and the share whose BIOS updates outlived
  the last driver package by a year. Launch is the board's oldest BIOS
  (only MSI publishes launch dates); HP and Lenovo list only their latest
  BIOS, so they show as having no launch dates.
- `changes.json` keeps the last 10 refreshes in `history`, newest first
  (the top-level fields stay the latest). Publishes on the same day merge
  into one refresh, as deploy's dated snapshots do. The landing page's
  "What changed" section has a dropdown to pick a refresh, and
  `tools/backfill_changes.py` rebuilds the history from the live
  snapshots (done once, back to 2026-08-28).

### Changed

- The landing page's silicon matrix shows each row's newest-driver age and
  fades cells under 100 pairings.

## [0.9.0] — 2026-11-02

### Added

- `silicon-lag.json`: the vendor-lag pairings by driver family and by
  silicon vendor, each split by board vendor, and each board vendor's lag
  against the family's all-vendor median (`median_excess_days`,
  `share_behind_family_median`), so a vendor's lag can be told apart from
  the silicon it ships. The landing page gains the silicon × board-vendor
  matrix ("Is it the vendor or the silicon?").

### Fixed

- Self-extracting zips (Dell's `.EXE` packages) are unpacked: 7-Zip opens
  them only as a PE, Python's `zipfile` reads the archive. 120 more
  payloads give INFs (35 new `infs.json` rows), and the Dell-only families
  `USB-C Connector Manager` and `Intel WAPI` get HWIDs (#9); Intel LAN
  gains 290 SUBSYS IDs from Dell's `e1d.inf`.
- A family owning a HWID only through Extension INFs no longer takes it
  off the family whose own driver binds the device: Intel WAPI's extension
  binds every Intel Wi-Fi card, and had taken the 7265's IDs off Intel
  Wi-Fi.
- Silicon artefacts link a page for people (#16): NVIDIA Graphics links
  the release's page (the lookup response's `DetailsURL`), not the JSON
  driver-lookup API it is crawled from, and AMD Graphics links AMD's
  drivers page, not the Ryzen 7 7800X3D page it is crawled from.

## [0.8.0] — 2026-11-01

### Added

- `winidx add-payload`: store a silicon-vendor installer downloaded by hand
  (Realtek's files sit behind a CAPTCHA) under its download link, for
  extract and publish like a fetched one.
- Realtek's own LAN installers (#15): PCIe NetAdapterCx 11.031.50 and NDIS
  10.80.50, their "Not Support Power Saving" variants, and the USB Ethernet
  Win11/Win10 packages give `silicon` INF rows (30 rows; the variants
  install separately named `…sta.inf` INFs). Realtek 8125/8126/8168 LAN
  water carries the full build (`1125.031.50.0603`, was the prefix
  `1125.31.50`), and the NDIS release is a silicon row per family at its
  INF version, `10.080.50.0407`: the same build board vendors already ship.

### Fixed

- `water-level.json` `lines[].newest` showed the listing's label where the
  payload's INF had replaced it for ordering (ASRock's
  `v10.080.0525.2026` package installs `10.080.50.0407`; an NVIDIA 32.x line
  showed `32.0.101.7683`). It now shows the version the line is ordered by.

## [0.7.0] — 2026-11-01

### Added

- Installers 7-Zip can't open as a PE are carved apart by signature, with
  WiX Burn bundles' container files renamed from the bundle manifest
  (#11). Intel's own Wi-Fi and Bluetooth packages now give `silicon` INF
  rows (`netwtw08`/`netwtw6e`, `ibtusb`/`ibtpci` 24.80.0.2), and 61 Dell
  installers that yielded nothing now give INFs. Intel's chipset INF
  utility is an Advanced Installer bundle and still yields none.

### Changed

- `download_hint` is per family (#14): AMD Chipset and AMD RAID point at
  AMD's chipset drivers instead of Adrenalin; Intel Wi-Fi, Bluetooth,
  Chipset INF and Arc/Iris graphics link their own Intel download pages.

## [0.6.0] — 2026-11-01

### Added

- Landing page and README list [WdiCheck](https://github.com/dtucny/wdi-check),
  the Windows client, with a link to its (not yet code-signed) builds.
- HP payloads are fetched and extracted like other vendors' (#9): the
  softpaq URLs are the packages, verified against the catalog's sha256
  (381 softpaqs, 14.8 GB for the newest per family). 617 more `infs.json`
  rows; Card Reader, Intel ISH, Intel WWAN and WWAN (module vendors) now
  have HWIDs (empty families 21 → 17, 7 of them preinstall variants).

### Fixed

- Family water skipped newer version lines hidden behind a stale one
  (#13): the majority-line guard sent the water to the dominant line's top
  whenever it rejected an outlier. It now retries among the dominant line
  and corroborated lines (two board vendors, a quarter of the dominant
  line's listings). AMD Chipset water is 8.09.28.1124 (was 7.12.30.211
  behind Dell's 2020-22 20.100.0); Intel LAN moves to Intel's 20.0.3.x line
  (was 12.19.2.68); Fingerprint Reader and Realtek LAN leave 2021 Dell rows.
  `best_vendor_version` no longer comes from a rejected line (it was
  20.100.0 for AMD Chipset, `9360.1_WHQL_RTK` for Realtek Audio).
- Family rules the HP payloads exposed: "AMD Neural Processing Unit" and
  "AMD Image Processing Unit (IPU)" packages were Intel NPU (Intel NPU
  water was AMD's 32.0.20102.3930; now 32.0.100.5540); Intel's "Movidius
  Vision Processing Unit (VPU)" is Intel NPU; HP's "XMM 7560R+" is Intel
  WWAN; Dell's "Intel BE2xx/AX4xx/AX2xx/9xxx Wi-Fi Driver" is Intel Wi-Fi
  (was Killer Suite). Bundle pairs for Dell's Intel Software Integrated
  Package (DTT with Serial IO and PMT) and Radeon packages (AMD NPU).
- AMD's chipset release has a date: the release notes' publish date when
  their title names the listed version (2026-10-21 for 8.09.28.1124).

## [0.5.0] — 2026-11-01

### Added

- `infs.json` rows from silicon-vendor installers (`sources: ["silicon"]`):
  the release NVIDIA, AMD (both Adrenalin installers: `-win11-a` for the
  older display branch, `-win11-b` for RDNA3/4) and Intel graphics list
  is downloaded and its INFs extracted. Tracked per installer in the new
  `upstream_payload` table; never counted for family HWIDs, vendor lag or
  the INF conflict check.
- `boards.json` `pci` for graphics cards: the GPU's PCI device IDs (from
  display INFs' device names, new `inf_device_name` table) and the card
  maker's subsystem vendor ID.

### Fixed

- AMD's own chipset version was stuck at 8.08.12.551 since 2026-09: AMD
  renamed the installer `amd_chipset_software_…` (lower case) and the page
  pattern matched nothing. Now 8.09.28.1124. (The family water follows
  board vendors' 7.x package numbering, so it doesn't move.)

## [0.4.0] — 2026-11-01

### Changed

- Landing page "What changed": upstream sources read as "Windows Update"
  and "<chip maker> site" (AMD, Intel, NVIDIA, Realtek…) instead of
  `wucatalog` / `silicon`. `changes.json` moves carry the family's
  `silicon_vendor` for this.
- ASRock parses with selectolax's Lexbor backend (selectolax 1.0 removed
  Modest); camoufox 0.5.8 / playwright 1.62; urllib3 2.8.

### Fixed

- Payload fetch re-downloaded every Dell package (~30 GB) on each refresh:
  the "already stored" check only looked for `.zip`, and Dell payloads are
  stored as `.EXE`. It now matches any extension, as extract already did.

### Security

- certifi 2026.10.18: drops the emSign root CAs whose intermediate CA keys
  were compromised (Dependabot alert, critical). The crawlers' TLS trust
  store comes from certifi.

## [0.3.1] — 2026-10-23

### Fixed

- ASUS BIOS listings: `product.asmx/GetPDBIOS` started answering
  `{"Status":"FAIL"}` for every product, so a refresh silently saw no ASUS
  BIOS. The crawler now uses `webapi/ProductV2/GetPDBIOS` (same file list,
  plus ~5,500 older BIOS images the old endpoint never listed) and fails the
  run when most BIOS lookups fail.
- Windows Update Catalog rate limiting ("Too many search requests" after
  ~15 searches) read as "no results" and pruned 97 upstream rows. Searches
  now go 5 s apart, back off and retry on the throttle page, never keep it
  as a snapshot, and abort without pruning if throttling persists.
- Intel Chipset INF is no longer queried on Windows Update: its device IDs
  are shared with other Intel "System" drivers (a 2622.10.2.0 build became
  its water). Intel's own page remains its upstream source.
- Bundle whitelist: Intel DTT + HID Event Filter (Dell integrated
  packages), and the MediaTek Bluetooth families (`mtkbtacx.inf` ships in all).

## [0.3.0] — 2026-09-29

### Added

- Realtek's own PCIe Ethernet download page as an upstream source. Its
  Windows 11 NetAdapterCx package (`11.031.50`, 2026-08-28) sets the water
  for Realtek 8168/8125/8126 LAN as `1168.31.50` / `1125.31.50` /
  `1126.31.50`, each chip's own prefix. The page omits the build number, so
  these are version prefixes; they never become `infs.json` rows. Realtek's
  other pages add nothing current (legacy HDA audio R2.83, 2017-era Wi-Fi,
  a card reader driver older than Dell's).

## [0.2.0] — 2026-09-29

Seven vendors (ASUS, ASRock, Gigabyte, MSI, Lenovo, Dell, HP) plus
graphics cards, upstream reference sources, BIOS/AGESA currency, the board
picker and data schema 2.0. Everything below was live at release.

### Data schema 2.0.0 — consumer feedback from a driver-checker app (live 2026-09-28)

Breaking:
- `by-hwid/{hwid}.json` lists **every** family the HWID identifies
  (`families: [{family_id, family, match_share, water_level}]`, strongest
  first; top-level `family` names the first). It used to hold only the last
  family written, so 27% of HWIDs pointed at an arbitrary family
  (`PCI\VEN_10EC&DEV_8125` → "Realtek 8126 LAN"). `known_versions` moved to
  the new `by-family/{family_id}.json`; repeating it in every HWID file had
  made the directory 9.1 GB (now ~40 MB). Stale HWID files are removed on
  publish.
- `artefacts.json` `version_normalised` is a JSON array, not a JSON-encoded
  string.

Fixed:
- Family HWID sets no longer absorb every HWID of every INF in a family's
  packages. Split anchors (Realtek 8168/8125/8126, MediaTek generations)
  belong to their subfamily alone, an INF counts only for families whose
  packages carry it consistently (not ones it rides along with, like a LAN
  INF in a combined LAN+WLAN bundle), and preinstall variants pool with their
  full family. Shared HWIDs fell from 15,836 to ~5,200, and those left are
  real sharing (Intel Wi-Fi and Killer ship one driver; one Realtek INF binds
  several NIC generations). Cleaner evidence corrected two assignments
  (a Dell Intel Wi-Fi 24.50 package filed under Killer Suite).
- INF scanning no longer records `[Strings]` keys and registry paths as
  HWIDs (`PCI\VEN_8086&DEV_09AB.DEVICEDESC`, `PCI\PARAMETERS`); the filter
  also applies to already-extracted INFs. Generic class-code IDs
  (`PCI\CC_010802`, which AMD's RAID INF lists and every NVMe drive reports)
  are left out of family sets and lookups.

Added:
- `infs.json`: INF-level versions, one row per (INF file name, DriverVer)
  with HWIDs (SUBSYS/REV stripped), families, artefacts and first listing
  date — so an installed INF version is compared with INF versions.
- `water-level.json` `lines`: newest version and date span per major-version
  line, flagging lines that run parallel to the water's.
- `families.json` `version_equiv` (the listing→canonical scheme rule the
  index itself applies; NVIDIA INF→marketing, ASRock Realtek UAD) and
  `download_hint` (NVIDIA, AMD and Intel families with generic drivers).
- `boards.json` `smbios` match keys: Dell SKU numbers, HP platform IDs,
  Lenovo machine types (all siblings), MSI board codes. Crawlers record them
  in the new `board.smbios` column.
- `manifest.json`: size and sha256 of every aggregate file.

### Data 2.0.x — second round of consumer feedback (live 2026-09-28)

- `infs.json` rows gain `inf_series` (AMD's per-release display INF names
  collapse to `u*.inf` / `amdwin-u*.inf`) and `driver_ver_aliases`: Realtek's
  two stamps of one build (`10.080.0407.2026` / `10.080.50.0407`, identical
  .sys) fold into one row.
- Version-line spans use each version's first appearance and end at the
  newest version's; lines are parallel only after 90 days of overlap. A
  2026 re-listing no longer keeps AMD graphics 31.x (superseded by 32.x in
  2024) "parallel".
- MediaTek listings without INF evidence are routed to the Wi-Fi 6E / Wi-Fi 7
  subfamilies by the chip their title names (MT7920/21/22, RZ6xx vs MT7925/27,
  RZ7xx): 137 Lenovo rows, which brings Lenovo's year-numbered 25.x line to
  the device's family. Year-numbered MediaTek builds never set those
  families' water and are always a parallel line.

### Data 2.0.x — third round of consumer feedback (live 2026-09-29)

- `by-board` `bios` gains `last_bios_version` (the newest stable BIOS's
  version string, e.g. `M3CN50WW`, `7D73v1L3`) and `last_bios_version_date`,
  so a machine's SMBIOS `BIOSVersion` can be matched exactly instead of
  comparing its build date with a publish date. MSI's `(Beta version)` and
  HP's SoftPaq revision (`02.21.00 A 1`) are stripped. The board page shows
  the version.
- BIOS stats and versions ignore ASUS/ASRock "Intel ME" and "Firmware"
  rows (ME update tools, audio/USB firmware listed beside the BIOS). Three
  ASUS boards with only such rows drop out of `boards_with_bios`.
- `infs.json` gains upstream INF versions and a `sources` field. Windows
  Update Catalog rows for software-component INFs (queried by each INF's
  own `SWC\` IDs; one row per version, listing the IDs it is newest for),
  and AMD chipset component versions from AMD's release notes (GPIO, I2C,
  PSP, Interface, SMBus, PPM provisioning, 3D V-Cache and others). A client
  saw these as "newer than the index" on two real machines.
- `infs.json` keeps vendor-qualified class IDs (`PCI\VEN_1002&CC_0403`) for
  INFs that bind nothing more specific, such as AMD's `amdafd.inf`.
- Windows Update Catalog queries use each family's owned HWIDs (the by-hwid
  rules), the Realtek LAN generations query only their own chip, IDs rank by
  the newest INF version binding them (date as tie-break), and up to 6 IDs
  are queried per family instead of 3. New INFs had shifted the old
  date-ranked picks: Realtek 8125 got an 8127 driver, Intel RST lost its
  21.1 line, MediaTek 6E lost 3.6.2 (only DEV_7920 carries it). "Laptop OEM
  Audio" (several vendors' schemes) is no longer queried.

### Refreshes and site, 2026-09-02 to 2026-09-24

Added:
- The landing page shows what the latest data refresh changed: water-level
  moves (family, old → new, via, dated) and newly indexed machines, diffed
  by publish against the previously published state. A refresh that changes
  nothing keeps the last meaningful delta on display. Moves carry a
  direction; downward moves (reclassification by new INF evidence, or a
  vendor respelling like Dell's IPF `2.3.20306.4001` = `2.3.20306.4`) show
  as ▽ with a footnote.
- `tools/check_index_page.sh` executes the landing page's script against
  the real `dashboard.json` with a stub DOM (`node --check` had passed a
  render block stuck inside an error handler, which hid "What changed").
- Best/worst per vendor is split by product type, with a 5-board cohort
  floor, so a GPU no longer sits beside a motherboard.
- Licensing: code under MIT (`LICENSE`), published data under CC BY 4.0
  (`LICENSE-DATA`); every published JSON file carries
  `"license": "CC-BY-4.0"`.
- Payloads that are corrupt at the vendor (the hash matches what the
  vendor publishes) are quarantined in `payload_quarantine`; `extract`
  skips them, `extract --retry-quarantined` retries, and exit 1 is kept for
  failures outnumbering successes.
- Dependabot for `uv.lock` (weekly; camoufox and playwright grouped).
- Newly indexed machines are named with the vendor's brand prefix.

Fixed:
- Product types: Dell XPS Desktops are desktops (name-level words override
  the brand), Dell Inspiron/Vostro/Alienware form factor comes from
  CatalogIndexPC prefixes (INS/INSDT, VOSNB/VOSDT, ANWNB/ANWDT), and HP
  tablets and detachables are laptops.
- One sha256 published under two URLs in two families (ASRock's Realtek
  Audio page carrying the SATA floppy hash) no longer lends INF evidence to
  the wrong artefact.
- Windows Update Catalog: USB vendor IDs (Intel `8087`, Realtek `0BDA`) are
  recognised, Bluetooth families query USB IDs only, rows whose title class
  doesn't fit the family are rejected, and stale upstream rows are pruned.
- ASRock: solved pg.asrock.com pages embed Incapsula's sensor loader and
  were mistaken for a challenge, skipping the host for two refreshes.
- Bundle whitelist additions for genuine multi-driver packages (chipset INF
  utilities with IPF/DTT/PMT/HID, OEM Realtek HDA with Intel GNA/SST, AMD
  graphics preinstalls with RAID bottom drivers).

### Added (v0.2 groundwork)
- `artefact.source_type` (`vendor`/`upstream`) and `board.product_type`
  columns with automatic migration; upstream artefacts raise the water level
  but never enter vendor-lag, fetch, or text-rule assignment.
- **Windows Update Catalog as an upstream reference source**
  (`winidx crawl wucatalog`): queried per representative HWID (silicon-VEN
  filtered against bundle contamination), metadata only. First run: WU ships
  newer than every board vendor for 12 of 49 driver families.
- Cross-source version-scheme guard in the water level: when an upstream
  top's major version differs from the vendor top's (MediaTek is 1.x/3.x/5.x
  on vendor sites, year-based 26.x on WU), the release date arbitrates and
  the vendor row wins ties. `water-level.json` gains `upstream_only` and
  `best_vendor_version` fields.
- **Silicon-vendor download pages as upstream sources** (`winidx crawl
  silicon`): AMD chipset, Intel chipset INF / Wi-Fi / Bluetooth, regex over
  public pages, loud-miss on layout changes. With both upstream sources, 14
  of 49 families sit ahead of every board vendor; Intel Bluetooth's level is
  independently confirmed by both (24.60.0.4).

- **BIOS currency and the AGESA water level** (`bios.json` + dashboard
  section): ASUS GetPDBIOS and ASRock BIOS.html crawls added (ASRock BIOS
  rows use a different column layout; MSI BIOS descriptions were being
  dropped), AGESA versions parsed from release notes across all four vendors
  (~7,250 of 17,580 BIOS artefacts), per-line water level (AM5 1.3.0.1c,
  AM4-V2 1.2.0.F) with letters-above-digits ordering and Patch suffixes.
  Headline: BIOS pipelines stay alive even where driver listings were
  abandoned — Gigabyte inverts its driver reputation (28-day median, 96% of
  AMD boards on newest AGESA); ASRock trails again (12% BIOS-silent ≥2 yr).

- **“How’s my motherboard doing?” board picker** (`/board.html`): search
  any of the 1,124 boards, get a verdict, per-family listed-vs-newest table
  with component grouping and upstream tags, BIOS/AGESA status, and
  shareable deep links. Backed by new per-board publish output
  (`/v1/latest/by-board/{id}.json`); dateless upstream water levels fall
  back to first-observed dates for lag.

- **Lenovo (Think + Legion/LOQ) in the index**: 619 machines, 15,732
  listings via the three-layer public catalog crawl; laptop-era families
  added (NVIDIA Graphics, WWAN, Camera, Card/Fingerprint Reader, ISH, OEM
  audio). Combo multi-vendor "WLAN Driver" bundles stay unmatched by design.
- **Scope-doubling recrawl** after the form-factor-suffix fix: the published
  index now covers 2,724 machines / 64 families / 6,786 driver artefacts.
- Rule pass now clears stale family assignments when a row stops matching;
  Lenovo's `/consumer/` URLs no longer trip Gigabyte's ME pattern; Intel
  PROSet/Killer/Realtek bundle relationships whitelisted in the INF check.

- **Dashboard is now data-driven**: `publish` emits `dashboard.json` with
  every figure the landing page shows, and the page renders client-side from
  it — hardcoded-number staleness is structurally gone. Lenovo appears in
  all views; best/worst entries deep-link to the picker.

- **Realtek LAN split by silicon generation** (8168 GbE / 8125 2.5GbE /
  8126 5GbE) via the HWID-anchor machinery — validated by Realtek's own
  numbering (1168.29.50.202 and 1125.29.50.202 are the same build for two
  chips). **NVIDIA VBIOS/firmware split from the driver family** (95.x vs
  32.x lines).

- **Lenovo per-silicon combo enrichment** via pcsupport's downloads API
  (cookie warm-up + Referer): multi-silicon combo packages split into one
  listing per chip with true per-silicon versions (Realtek 8852BE/CE,
  MediaTek RZ616, Sunplus/Realtek cameras, Genesys/Realtek card readers) —
  1,663 enriched listings, recovering rows the SU catalog hides (e.g.
  Fortemedia audio).

### Changed
- **Scope tightened to era parity** (user-driven): AM4 is now 500-series
  only (A520/B550/X570) — the 300/400-series predate the Intel 600+ cutoff
  by the same margin as the excluded Intel 100–400 chipsets; and Lenovo
  consumer machines below the Windows 11 CPU floor (Kaby/Skylake ikb/isk
  codes plus the 80xx MT block) are excluded. −157 boards, −6 machines; the
  "most neglected" lists now surface genuine in-era neglect (X570 Taichi at
  7.2 yr) instead of museum pieces.

- **Same-scheme comparisons in the picker**: each board row now shows the
  newest version on the listing's own numbering line as the primary target,
  with the cross-scheme family maximum demoted to an explicit "≠ scheme"
  footnote (lag was always date-based and is unchanged). Displayed listing
  versions are now always the vendor's own strings — the INF-canonical
  'effective' version is used only for ordering (it had visibly rewritten
  MSI's 25.10.36 to a bundled component's 25.10.0.4). Ambiguous multi-chip
  Realtek bundles route by version line instead of first-anchor-wins.

- **AMD Adrenalin as an upstream source** (Ryzen CPU download page):
  AMD Graphics water is now the real Adrenalin release (26.8.1, 2026-08-20)
  instead of an ASUS date-as-version listing. Two new water guards:
  year-shaped versions (v2026.04.15) can't set water where real schemes
  exist, and when two upstream sources top different schemes (WU's internal
  WDDM 32.x vs AMD's marketing 26.x) the date-newer one wins. Silicon-page
  date extraction widened (ISO + US formats).

- **Dell consumer lines** via CatalogIndexPC's per-model catalog cabs
  (sha256-addressed, cached across runs — 922 fetched once, 0 on refresh):
  Inspiron, Vostro, Alienware, G-series, XPS Desktop and the 2025 "Dell"
  rebrand join the business lines for 913 systems total. Era gating gained a
  third conjunct — a machine's oldest driver package dates its launch stack
  (restamps can only push dates newer) — separating out-of-charter museum
  hardware from the real finding: Win11-capable 2017-18 consumer machines
  with listings frozen at launch, up to 9.1 years behind water.
- **Dell (business lines) in the index** — the whole vendor from one file:
  Dell Command Update's CatalogPC.cab (chrome-TLS) yields 379 in-era systems
  (Latitude/Precision/OptiPlex/XPS/Dell Pro) and ~2,900 packages with real
  vendorVersions, MD5s, categories and PCI ids; one request per refresh.
  Era gating was an adventure: Dell restamps 2012 packages with fresh
  catalog dates and classes TPM firmware as BIOS, so the gate is numeric
  System-BIOS scheme AND a Win11-era System-BIOS date, plus an 18-name
  denylist of extended-support 6th/7th-gen units. Known limitation: 'XPS
  9350' merges Dell's 2015 and 2024 uses of the name. Consumer lines
  (Inspiron/Alienware/G) need a separate enumeration source (as with
  Legion). Also: Gigabyte boards gained support-page links (703 backfilled);
  the picker shows "N of M — keep typing" when results are capped; publish
  clears stale by-board files.

- **Graphics cards (v0.3)**: 1,343 AIB cards from Gigabyte (385), MSI (477)
  and ASUS (481) — RTX 30/40/50, RX 6000–9000, Arc, era-gated like the
  platforms — with NVIDIA GeForce (616.56) and Intel Arc added as upstream
  silicon sources alongside Adrenalin. Card listings join the existing GPU
  driver families, so every AIB support page is measured against what the
  GPU vendor shipped yesterday. VBIOS listings land in the GPU VBIOS family.
  ASRock's Arc cards are a noted follow-up (separate page structure). Known
  cosmetic quirk: one Dell manifest titles a GeForce driver with an
  Intel-scheme version, nudging the NVIDIA same-line footnote.

- **HP (v0.3)**: 664 commercial systems via HPIA's cloud reference files —
  the same per-platform XML catalog HP Image Assistant and CMSL consume.
  Era gate is HP's own IsWindows11 flag (436 of 603 platforms). EliteBook/
  ProBook/ZBook/desks/Z through the 2025 "G1a" AI PCs; softpaq ids dedupe
  across platforms; the catalog publishes SHA256 so fetch stays
  metadata-only. Consumer lines (Pavilion/OMEN/Victus) have no public
  catalog — documented gap, as with Lenovo consumer.

### Fixed

- Every board now gets a picker page — a card whose vendor lists no
  drivers (MSI's whole GPU catalogue) previously 404'd out of the picker;
  it now says so and shows the silicon vendor's current driver as the
  reference (with a pointer to the NVIDIA App / Adrenalin / Arc Control).
- A systematic water audit caught six more families where a single
  vendor's fringe version line had won the water on a restamped date
  (Camera 81.x, Fingerprint 40.x, Intel ME—kept, see below—Thunderbolt
  61.3, WWAN 18300.x, Realtek Audio's bare-build UAD form). The
  majority-line guard now distinguishes sequential lines (Intel ME's
  year-week majors march 2512→2620: trusted) from parallel ones, where a
  fringe line needs a second vendor's corroboration (Intel RST 21.x,
  listed by Dell and Lenovo, correctly survives).
- ASRock's bare-build Realtek UAD versions (10007.1_UAD) now translate
  to the canonical 6.0.x form for ordering, via the same per-family
  scheme-translator mechanism as NVIDIA INF→marketing.
- Intel's Killer Performance Suite page joins the silicon upstream
  sources (50.26.625.2482).
- The Killer family was one brand over three version schemes (Intel's own
  release table lays it out): the Wi-Fi/Bluetooth drivers on Intel's 2x.x
  lines, Realtek-scheme Ethernet (1168/1125/1126.x), and the Performance
  Suite/Control Center software — a suite version was serving as "family
  newest" over driver listings. Split into Killer Wi-Fi / Killer Bluetooth /
  Killer LAN (Ethernet) / Killer Suite; suite 2.x/3.x versions are separated
  from E3100-era Ethernet drivers structurally (suites always carry a ≥1000
  version component).
- The "≠ scheme max" footnote no longer fires on versions that are merely
  old: a major bump only counts as a parallel line when the two lines were
  published contemporaneously (AMD's 25.x packaging vs 32.x INF overlap for
  years; Intel Bluetooth 21.x simply ended before 24.x began). Where lines
  genuinely run in parallel the label now says so instead of claiming a
  different scheme.
- Intel UHD/HD/Iris graphics packages were landing in the Intel Wi-Fi
  family ("Intel UHD Graphics 630" matched the Wi-Fi rule's 630 token) and
  a graphics version topped the Wi-Fi water; Intel's WAPI driver similarly
  polluted the Wi-Fi 21.x line. Both routed to their own families.
- The AMD Graphics upstream now records the INF-scheme "Windows Driver
  Store Version" from AMD's release notes (32.0.31041.1004 for Adrenalin
  26.8.1) instead of the marketing string, so AMD's own newest orders
  directly against the INF versions board vendors list. AMD's INF↔marketing
  mapping is a lookup table, not an algorithm (31.0.24002.92 = Adrenalin
  23.40.02), so no NVIDIA-style translation is possible.
- Windows Update Catalog queries now prefer the device ids claimed by the
  NEWEST INFs over the most common ones — popularity kept picking legacy
  chips with many subsystem variants.
- NVIDIA versions are now one comparable line: vendors list the package's
  INF DriverVer (`32.0.15.9186`) while NVIDIA speaks marketing (`591.86`);
  the algorithmic translation is applied for ordering and shown alongside
  the raw listing, so a card row reads `32.0.15.9186 = 591.86` against
  water `616.56` instead of two unrelated-looking numbers.
- Water-level integrity hardening: a majority-version-line guard stops
  vendor mislabels from topping a family with a foreign scheme (ASUS ships
  graphics 31.0.101.x and chipset 10.1.x packages titled 'Intel GNA Driver',
  which had poisoned 639 boards' worst-lag); slash-combo versions can no
  longer set water where clean rows exist; Lenovo's 'Wireless LAN' phrasing
  routes to Realtek Wi-Fi instead of Realtek LAN. Intel GNA's water is now
  3.5.0.1611, agreed by five vendors.
- Lag no longer reads "current" for behind versions that a vendor re-listed
  after the water rose: the publication-gap formula went negative and was
  clamped to 0 (found via MSI re-listing AMD RAID 9.3.3.218 days after
  9.3.3.329 shipped on WU). A behind pairing now lags at least as long as
  the newer version has existed.
- Water level no longer misreports families whose packages bundle other
  components: the INF-DriverVer override is now confined to the listing's
  major-version line (an ASUS AMD-chipset zip ships NPU INFs numbered 32.x —
  previously the global max leaked that into the AMD Chipset water level).
- AMD NPU/Graphics/RAID rules now precede AMD Chipset, so ASUS's
  `chipset/amd/npu` URL path assigns to NPU instead of Chipset.

### Known limitation
- Realtek LAN conflates distinct silicon (RTL8111/8125/8126) under
  vendor-specific version schemes (ASUS `1168.x`/`1126.x`/`1125.x`); its
  cross-vendor water level is not yet reconciled (spec §6.3).

### Added
- `winidx deploy`: sync `public/` to Cloudflare R2 via rclone, writing an
  immutable dated snapshot (`/v1/{date}/`) and updating `/v1/latest/` with
  the right Cache-Control and content types. Credentials are read only from
  the environment; `--print-cors` emits the bucket CORS policy. Wired into the
  weekly `ops/` unit as an optional final step.

## [0.1.0] — 2026-08-26

First working end-to-end pipeline across all four in-scope vendors.

### Added
- Five-stage CLI pipeline: `crawl`, `fetch`, `extract`, `assign`, `publish`
  (plus `status`), each stage a subcommand over a rebuildable SQLite store.
- Snapshot-first crawling: every listing response is written under
  `data/raw/{vendor}/{date}/` before parsing, so parsers re-run against
  history without re-crawling and interrupted runs resume for free.
- Vendor crawlers for **Gigabyte, MSI, ASUS, ASRock**:
  - Gigabyte/MSI reach their APIs through Chrome-TLS impersonation (Akamai
    fingerprint filtering); ASUS accepts an honest User-Agent.
  - ASRock listings are behind Imperva Incapsula — crawled via a headless
    Camoufox browser (primary) with a browser-cookie relay fallback.
- Content-addressed payload store (SHA-256) with within/cross-run dedup; a
  `--newest-only` fetch mode caps ASUS/ASRock deep version history.
- INF-level identity extraction: unpack (7-Zip, nested installers/MSI to
  three levels), hash INF+SYS, extract HWIDs / DriverVer / class.
- Rule-based family assignment with HWID/INF cross-checks: generation splits
  (MediaTek Wi-Fi 6E vs 7), rebadge folding (AMD RZ-series → MediaTek),
  evidence-based reassignment, and a bundle whitelist for packages that
  legitimately ship another family's INF.
- Version normalisation that compares zero-padded/prefixed/suffixed strings
  numerically while retaining the raw string.
- **Water-level and vendor-lag metrics**, preferring INF `DriverVer` over the
  listing version when a vendor renumbers the same driver.
- Static, schema-versioned JSON output under `public/v1/` including per-HWID
  point-lookup files.
- Weekly refresh systemd units in `ops/`.

### Known limitations
- ASRock listing access depends on a working Camoufox install or fresh
  session cookies; a few ASRock payloads are repacked in place and no longer
  match their published SHA-256 (computed hash is authoritative).
- Family assignment is rule-based and hand-seeded; three MSI generic
  "BlueTooth Driver" entries resolve only via INF evidence.
- Laptops, GPUs, and pre-AM4/pre-12th-gen hardware are out of scope for v1.

[Unreleased]: https://github.com/dtucny/WinDriverIndex/compare/v0.11.0...HEAD
[0.11.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/dtucny/WinDriverIndex/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/dtucny/WinDriverIndex/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/dtucny/WinDriverIndex/releases/tag/v0.1.0
