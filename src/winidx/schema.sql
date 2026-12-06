-- Schema v1 — entities per doc/spec.md §3.
-- Boards and artefacts are deliberately separate; board_artefact carries the
-- per-listing date that the lag metric is computed from.

CREATE TABLE IF NOT EXISTS family (
    family_id       INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    silicon_vendor  TEXT NOT NULL,   -- amd | intel | realtek | mediatek | ite | asmedia | oem
    component       TEXT NOT NULL,   -- chipset | graphics | lan | wlan | bluetooth | audio |
                                     -- storage | usb | npu | utility
    hwids           TEXT NOT NULL DEFAULT '[]'   -- JSON array, populated from INF extraction
);

CREATE TABLE IF NOT EXISTS board (
    board_id           INTEGER PRIMARY KEY,
    vendor             TEXT NOT NULL,   -- msi | gigabyte | asrock | asus
    vendor_product_id  TEXT NOT NULL,
    name               TEXT NOT NULL,
    slug               TEXT,
    revision           TEXT,
    chipset            TEXT,
    socket             TEXT,
    release_date       TEXT,
    support_url        TEXT,
    product_type       TEXT NOT NULL DEFAULT 'motherboard',
    smbios             TEXT,            -- JSON {key: [values]}, see publish._smbios
    first_seen         TEXT NOT NULL,
    last_seen          TEXT NOT NULL,
    UNIQUE (vendor, vendor_product_id)
);

CREATE TABLE IF NOT EXISTS artefact (
    artefact_id         INTEGER PRIMARY KEY,
    vendor              TEXT NOT NULL,
    vendor_artefact_id  TEXT NOT NULL,  -- MSI download_id, Gigabyte fileName,
                                        -- ASRock download URL, ASUS id
    kind                TEXT NOT NULL DEFAULT 'driver',  -- driver | bios | utility | firmware | other
    family_id           INTEGER REFERENCES family (family_id),
    component_hint      TEXT,            -- vendor-published categorisation, aids family assignment
    version_raw         TEXT,
    version_normalised  TEXT,            -- JSON int array from versions.parse, NULL if unparseable
    release_date        TEXT,
    file_size           INTEGER,
    url                 TEXT,
    sha256              TEXT,            -- vendor-published, or computed after Tier 2 fetch
    md5                 TEXT,            -- Gigabyte ?v= (verified = payload MD5), or computed
    os_raw              TEXT,
    is_beta             INTEGER NOT NULL DEFAULT 0,
    -- 'vendor' = a motherboard/system vendor's listing (scored by vendor-lag);
    -- 'upstream' = a reference source (WU Catalog, silicon vendor): raises the
    -- water level, never enters vendor-lag denominators.
    source_type         TEXT NOT NULL DEFAULT 'vendor',
    description_raw     TEXT,
    description_text    TEXT,
    first_seen          TEXT NOT NULL,
    last_seen           TEXT NOT NULL,
    UNIQUE (vendor, vendor_artefact_id)
);

CREATE TABLE IF NOT EXISTS board_artefact (
    board_id     INTEGER NOT NULL REFERENCES board (board_id),
    artefact_id  INTEGER NOT NULL REFERENCES artefact (artefact_id),
    listed_date  TEXT,
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    PRIMARY KEY (board_id, artefact_id)
);

-- One row per `winidx crawl` invocation; snapshots on disk are keyed by run_date.
CREATE TABLE IF NOT EXISTS crawl_run (
    run_id      INTEGER PRIMARY KEY,
    vendor      TEXT NOT NULL,
    run_date    TEXT NOT NULL,
    started     TEXT NOT NULL,
    finished    TEXT,
    boards      INTEGER,
    artefacts   INTEGER,
    notes       TEXT
);

-- Tier 2: contents of fetched payloads. Only identity-relevant files are
-- recorded (.inf and the binaries they ship with); INF+SYS hash sets are the
-- cross-vendor identity (spec §6.2).
CREATE TABLE IF NOT EXISTS payload_file (
    payload_sha256  TEXT NOT NULL,
    path            TEXT NOT NULL,   -- within the archive, nested layers joined with '!'
    file_sha256     TEXT NOT NULL,
    size            INTEGER NOT NULL,
    PRIMARY KEY (payload_sha256, path)
);

CREATE TABLE IF NOT EXISTS inf (
    payload_sha256  TEXT NOT NULL,
    path            TEXT NOT NULL,
    inf_sha256      TEXT NOT NULL,
    provider        TEXT,
    class           TEXT,
    driver_date     TEXT,            -- from DriverVer, ISO
    driver_ver      TEXT,
    hwids           TEXT NOT NULL DEFAULT '[]',   -- JSON array
    PRIMARY KEY (payload_sha256, path)
);

-- INF-level versions known from upstream sources without a payload: the
-- Windows Update Catalog (software components, queried by their SWC\ IDs)
-- and AMD's chipset release notes (per-driver version table). No DriverVer
-- date: `published` is the source's own date. One row per version, with the
-- HWIDs it is newest for (OEM builds of one INF register different IDs).
-- Merged into infs.json.
CREATE TABLE IF NOT EXISTS upstream_inf (
    source          TEXT NOT NULL,   -- 'wucatalog' | 'amd-release-notes'
    inf_name        TEXT NOT NULL,   -- lower-case file name
    driver_ver      TEXT NOT NULL,
    published       TEXT,
    hwids           TEXT NOT NULL DEFAULT '[]',   -- JSON array, base IDs
    title           TEXT,
    url             TEXT,
    last_seen       TEXT NOT NULL,
    PRIMARY KEY (source, inf_name, driver_ver)
);

-- Installers behind silicon-vendor releases (NVIDIA, AMD, Intel download
-- pages). The upstream artefact row is one per family and moves on with each
-- release, so its payloads live here, one row per installer (AMD ships two
-- per release). Fetched and
-- extracted like vendor payloads; their INFs reach infs.json as
-- sources 'silicon' and nothing else (no family HWIDs, no INF cross-check).
CREATE TABLE IF NOT EXISTS upstream_payload (
    family      TEXT NOT NULL,   -- family name, as the silicon artefact's id
    version     TEXT NOT NULL,   -- the silicon artefact's version_raw
    url         TEXT NOT NULL,
    published   TEXT,
    sha256      TEXT,            -- computed on fetch
    file_size   INTEGER,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    PRIMARY KEY (family, url)
);

-- Device names display INFs give their hardware IDs (the models section's
-- %key% resolved through [Strings]): 'PCI\VEN_10DE&DEV_2782' is "NVIDIA
-- GeForce RTX 4070 Ti". Matches graphics-card boards to PCI IDs.
CREATE TABLE IF NOT EXISTS inf_device_name (
    inf_sha256  TEXT NOT NULL,
    hwid        TEXT NOT NULL,   -- as the INF binds it, upper case
    name        TEXT NOT NULL,
    PRIMARY KEY (inf_sha256, hwid)
);

-- Payloads 7-Zip could not open: corrupt at the vendor (hash matches what
-- they publish), so retrying every run only re-fails. Rows are skipped by
-- extract until `winidx extract --retry-quarantined` clears them.
CREATE TABLE IF NOT EXISTS payload_quarantine (
    payload_sha256  TEXT PRIMARY KEY,
    reason          TEXT NOT NULL,
    quarantined     TEXT NOT NULL    -- ISO date of the failed extraction
);

-- Payloads that unpacked to nothing indexable (firmware, apps, formats 7-Zip
-- can't open). Recorded so extract doesn't reopen them every run and so a
-- pruned store doesn't fetch them again; `winidx extract --retry-empty`
-- clears the table after an extraction fix.
CREATE TABLE IF NOT EXISTS payload_empty (
    payload_sha256  TEXT PRIMARY KEY,
    extracted       TEXT NOT NULL    -- ISO date of the extraction
);

CREATE INDEX IF NOT EXISTS idx_payload_file_hash ON payload_file (file_sha256);
CREATE INDEX IF NOT EXISTS idx_inf_hash ON inf (inf_sha256);

CREATE INDEX IF NOT EXISTS idx_artefact_family ON artefact (family_id);
CREATE INDEX IF NOT EXISTS idx_artefact_md5 ON artefact (md5);
CREATE INDEX IF NOT EXISTS idx_artefact_sha256 ON artefact (sha256);
