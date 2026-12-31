from winidx.publish import _MSI_CODE, _equiv, _parallel, _water_lines
from winidx.versions import parse


def test_nvidia_equiv():
    assert _equiv("NVIDIA Graphics", "32.0.15.9186") == "591.86"
    assert _equiv("NVIDIA Graphics", "32.0.16.1088 ") == "610.88"
    assert _equiv("NVIDIA Graphics", "32.0.101.6881") is None   # Intel scheme
    assert _equiv("Intel VGA", "32.0.15.9186") is None


def test_realtek_uad_equiv():
    assert _equiv("Realtek Audio", "10007.1_UAD_WHQL") == "6.0.10007.1"
    assert _equiv("Realtek Audio", "9999.2 uad") == "6.0.9999.2"
    assert _equiv("Realtek Audio", "6.0.9954.3") is None


def test_parallel_lines():
    assert _parallel(["2023-01-01", "2025-06-01"], ["2024-01-01", "2026-01-01"])
    assert not _parallel(["2020-01-01", "2022-01-01"], ["2023-01-01", "2026-01-01"])
    assert _parallel(None, ["2023-01-01", "2026-01-01"])


def test_water_lines():
    fam_lines = {
        32: {"top": parse("32.0.31041.1004"), "date": "2026-08-01",
             "disp": "32.0.31041.1004", "span": ["2023-01-01", "2026-08-01"]},
        25: {"top": parse("25.8.1"), "date": "2026-07-01", "disp": "25.8.1",
             "span": ["2024-01-01", "2026-07-01"]},
        21: {"top": parse("21.1.0"), "date": "2021-01-01", "disp": "21.1.0",
             "span": ["2019-01-01", "2021-01-01"]},
    }
    got = _water_lines({"family": "AMD Graphics", "version_normalised": [32, 0, 31041, 1004]}, fam_lines)
    assert [x["major"] for x in got] == [32, 25, 21]
    assert got[0]["water_line"] and not got[0]["parallel_to_water"]
    assert got[1]["parallel_to_water"] and not got[2]["parallel_to_water"]


def test_msi_board_code():
    assert _MSI_CODE.match("7C96v1L9").group(1) == "7C96"
    assert _MSI_CODE.match("7E15") is None


def test_parallel_needs_real_overlap():
    # AMD's last 31.x build landed a week after the first 32.x: a handover
    assert not _parallel(["2022-09-15", "2024-06-03"], ["2024-05-28", "2026-09-03"])


def test_realtek_dual_spelling_folds_into_one_row():
    from winidx.publish import _fold_realtek_aliases

    def row(ver, fams, pub):
        return {"driver_ver": ver, "driver_date": "2026-04-07",
                "driver_ver_aliases": [], "family_ids": set(fams),
                "artefact_ids": set(fams), "hwids": {"PCI\\VEN_10EC&DEV_8125"},
                "first_published": pub}
    groups = {("rt640x64.inf", "10.080.0407.2026"): row("10.080.0407.2026", {1}, "2026-09-07"),
              ("rt640x64.inf", "10.080.50.0407"): row("10.080.50.0407", {2}, "2026-09-16"),
              ("rt640x64.inf", "10.080.0301.2026"): row("10.080.0301.2026", {3}, None)}
    groups[("rt640x64.inf", "10.080.0301.2026")]["driver_date"] = "2026-03-01"
    _fold_realtek_aliases(groups)
    assert set(groups) == {("rt640x64.inf", "10.080.50.0407"),
                           ("rt640x64.inf", "10.080.0301.2026")}   # no twin: kept
    merged = groups[("rt640x64.inf", "10.080.50.0407")]
    assert merged["driver_ver_aliases"] == ["10.080.0407.2026"]
    assert merged["family_ids"] == {1, 2} and merged["first_published"] == "2026-09-07"


def test_inf_series():
    from winidx.publish import _inf_series
    assert _inf_series("u0403049.inf") == "u*.inf"
    assert _inf_series("amdwin-u0199286.inf") == "amdwin-u*.inf"
    assert _inf_series("rt640x64.inf") == "rt640x64.inf"
    assert _inf_series(None) is None


def test_mediatek_chip_named_in_listing():
    import re
    from winidx.families import SPLIT_TEXT
    route = lambda parent, text: {s for s, p in SPLIT_TEXT[parent] if re.search(p, text)}
    assert route("MediaTek Wi-Fi", "mt7921_rz616_25.40.2.579") == {"MediaTek Wi-Fi 6E"}
    assert route("MediaTek Bluetooth", "mtk mt7925 bluetooth - 11") == {"MediaTek Bluetooth (Wi-Fi 7)"}
    assert route("MediaTek Wi-Fi", "mediatek wlan driver - 11") == set()


def test_changes_name_the_silicon_vendor(tmp_path):
    import json
    from winidx.publish import _changes
    (tmp_path / "water-level.json").write_text(json.dumps({
        "generated": "2026-10-23T00:00:00+00:00",
        "data": [{"family": "AMD Graphics", "version": "32.0.31041.1004"}]}))
    water = [{"family": "AMD Graphics", "version": "32.0.32015.7029",
              "first_published": "2026-10-20", "published_by": ["silicon"]}]
    ch = _changes(tmp_path, water, [], "2026-10-31T00:00:00+00:00",
                  {"AMD Graphics": "amd"})
    (move,) = ch["water"]
    assert move["published_by"] == ["silicon"] and move["silicon_vendor"] == "amd"
    assert move["dir"] == "up"


def test_changes_history_merges_a_day_and_keeps_earlier_refreshes(tmp_path):
    import json
    from winidx.publish import _changes

    def publish(versions, generated):
        water = [{"family": f, "version": v, "first_published": None, "published_by": ["x"]}
                 for f, v in versions.items()]
        ch = _changes(tmp_path, water, [], generated)
        for name, data in (("water-level.json", water), ("changes.json", ch)):
            (tmp_path / name).write_text(json.dumps({"generated": generated, "data": data}))
        return ch

    publish({"A": "1.0", "B": "1.0"}, "2026-10-30T09:00:00+00:00")   # first: nothing to diff
    publish({"A": "2.0", "B": "1.0"}, "2026-10-31T09:00:00+00:00")
    publish({"A": "2.0", "B": "2.0"}, "2026-11-01T09:00:00+00:00")
    ch = publish({"A": "2.0", "B": "3.0"}, "2026-11-01T18:00:00+00:00")   # same day
    assert [h["as_of"][:10] for h in ch["history"]] == ["2026-11-01", "2026-10-31"]
    (b,) = ch["history"][0]["water"]
    assert (b["family"], b["from"], b["to"]) == ("B", "1.0", "3.0")
    assert ch["water"] == ch["history"][0]["water"]   # top level stays the latest
    ch = publish({"A": "2.0", "B": "1.0"}, "2026-11-01T20:00:00+00:00")   # undone same day
    assert [h["as_of"][:10] for h in ch["history"]] == ["2026-10-31"]
    assert publish({"A": "2.0", "B": "1.0"}, "2026-11-02T09:00:00+00:00")["history"] == ch["history"]


def test_graphics_card_pci_keys(tmp_path):
    from winidx import db, publish
    conn = db.connect(tmp_path / "t.sqlite")
    conn.executemany("INSERT INTO inf_device_name VALUES ('i', ?, ?)", [
        ("PCI\\VEN_10DE&DEV_2782", "NVIDIA GeForce RTX 4070 Ti"),
        ("PCI\\VEN_10DE&DEV_2705", "NVIDIA GeForce RTX 4070 Ti SUPER"),
        ("PCI\\VEN_10DE&DEV_2820", "NVIDIA GeForce RTX 4070 Laptop GPU"),
        ("PCI\\VEN_1002&DEV_744C&REV_C8", "AMD Radeon RX 7900 XTX"),
        ("PCI\\VEN_1002&DEV_744C&SUBSYS_05ED1043&REV_CC", "AMD Radeon RX 7900 XT"),
        ("PCI\\VEN_1002&DEV_73FF&SUBSYS_E4521DA2&REV_C3", "AMD Radeon RX 6750 GRE 12GB")])
    boards = [
        {"board_id": 1, "vendor": "msi", "product_type": "graphics-card",
         "chipset": "RTX 4070 TI"},
        {"board_id": 2, "vendor": "asus", "product_type": "graphics-card",
         "chipset": "RX 7900XT"},
        {"board_id": 3, "vendor": "msi", "product_type": "graphics-card",
         "chipset": "RTX 4070"},
        {"board_id": 4, "vendor": "msi", "product_type": "motherboard",
         "chipset": "B650"},
        {"board_id": 5, "vendor": "gigabyte", "product_type": "graphics-card",
         "chipset": "RX 6750GRE"}]
    assert publish._pci(conn, boards) == {
        1: {"device": ["10DE:2782"], "subsys_vendor": "1462"},
        2: {"device": ["1002:744C:CC"], "subsys_vendor": "1043"},
        5: {"device": ["1002:73FF"], "subsys_vendor": "1458"}}


def test_water_retries_past_a_stale_line_to_a_newer_corroborated_one(tmp_path):
    # AMD Chipset 2026-11: dominant 7.x, a stale high 20.x (Dell 2020-22), a
    # single-vendor fringe 10.x, and the 8.x line that replaced 7.x
    from winidx import db, publish, versions
    conn = db.connect(tmp_path / "t.sqlite")
    fid = conn.execute("INSERT INTO family (name, silicon_vendor, component)"
                       " VALUES ('AMD Chipset', 'amd', 'chipset')").lastrowid
    rows = [("dell", "20.100.0", "2020-07-01"), ("dell", "20.100.0", "2022-01-25"),
            ("hp", "10.190514", "2019-06-19"), ("hp", "10.190514", "2026-01-01")]
    rows += [(v, f"7.12.30.{i}", f"2026-02-0{i}") for i, v in
             enumerate(["dell", "asus", "msi", "hp", "lenovo", "dell", "asus", "msi"], 1)]
    rows += [(v, f"8.3.25.{i}", f"2026-0{i}-15") for i, v in
             enumerate(["asus", "msi", "lenovo", "hp", "dell"], 4)]
    for i, (vendor, ver, date) in enumerate(rows):
        db.upsert_artefact(conn, "2026-11-01", vendor=vendor, vendor_artefact_id=str(i),
                           kind="driver", family_id=fid, version_raw=ver,
                           version_normalised=versions.parse(ver).normalised_json,
                           release_date=date)
    families = {fid: {"name": "AMD Chipset"}}
    (w,) = publish._water_level(conn, families, publish._effective_versions(conn))
    assert w["version"] == "8.3.25.8" and w["best_vendor_version"] == "8.3.25.8"


def test_silicon_lag_separates_vendor_from_silicon():
    from winidx.publish import _silicon_lag
    families = {1: {"name": "Realtek Audio", "silicon_vendor": "realtek", "component": "audio"},
                2: {"name": "Intel ME", "silicon_vendor": "intel", "component": "chipset"}}
    boards = [{"board_id": b, "vendor": v} for b, v in ((1, "hp"), (2, "hp"), (3, "msi"), (4, "msi"))]
    lag = {(1, 1): 600, (2, 1): 600, (3, 1): 600, (4, 1): 600,   # everyone slow: the silicon
           (1, 2): 300, (2, 2): 300, (3, 2): 10, (4, 2): 10}     # HP slow: the vendor
    board_lag = [{"board_id": b, "family_id": f, "lag_days": d, "builds_behind": 1 if d else 0}
                 for (b, f), d in lag.items()]
    water = [{"family_id": 1, "version": "6.0", "first_published": "2020-01-01"},
             {"family_id": 2, "version": "2.0", "first_published": None}]
    out = _silicon_lag(board_lag, families, boards, water, {1: [((1, 6, 0), "2020-01-01")]})
    rtk = next(r for r in out["silicon_vendors"] if r["silicon_vendor"] == "realtek")
    assert rtk["median_lag_days"] == 600 and rtk["by_board_vendor"]["msi"]["median_lag_days"] == 600
    bv = {r["vendor"]: r for r in out["board_vendors"]}
    assert bv["hp"]["median_excess_days"] > 0 and bv["hp"]["share_behind_family_median"] == 0.5
    assert bv["msi"]["median_excess_days"] <= 0 and bv["msi"]["share_behind_family_median"] == 0
    assert [r["family"] for r in out["families"]] == ["Intel ME", "Realtek Audio"]
    assert rtk["families_water_over_365d"] == 1 and rtk["median_builds_365d"] == 0
    assert rtk["median_builds_behind"] == 1 and rtk["by_board_vendor"]["hp"]["families"] == 1


def test_builds_behind_counts_releases_up_to_the_water():
    from winidx.publish import _builds_behind
    hist = [((1, 1), "2024-01-01"), ((1, 2), None), ((1, 3), "2025-01-01"), ((1, 5), "2026-01-01")]
    assert _builds_behind(hist, (1, 5)) == 0
    assert _builds_behind(hist, (1, 2)) == 2
    assert _builds_behind(hist, (1, 4)) == 1   # a build nobody else lists
    assert _builds_behind(hist, (1, 9)) == 0   # above the water (a rejected line)


def test_support_spans_from_oldest_bios(tmp_path, monkeypatch):
    import datetime as dt
    from winidx import db, publish
    conn = db.connect(tmp_path / "t.sqlite")
    monkeypatch.setattr(publish, "SUPPORT_MIN_BOARDS", 1)
    conn.execute("INSERT INTO family (family_id, name, silicon_vendor, component) VALUES"
                 " (1,'a','x','lan'), (2,'b','x','lan'), (3,'c','x','lan')")
    for bid, vendor in ((1, "gigabyte"), (2, "hp")):
        conn.execute("INSERT INTO board (board_id, vendor, vendor_product_id, name, first_seen,"
                     " last_seen) VALUES (?, ?, ?, 'x', 'd', 'd')", (bid, vendor, str(bid)))
    n = 0

    def listing(bid, kind, fam, date):
        nonlocal n
        n += 1
        conn.execute("INSERT INTO artefact (artefact_id, vendor, vendor_artefact_id, kind, family_id,"
                     " release_date, first_seen, last_seen) VALUES (?, 'v', ?, ?, ?, ?, 'd', 'd')",
                     (n, str(n), kind, fam, date))
        conn.execute("INSERT INTO board_artefact VALUES (?, ?, ?, 'd', 'd')", (bid, n, date))

    for date in ("2020-01-01", "2021-01-01", "2024-01-01"):   # launch 2020, BIOS for 4 years
        listing(1, "bios", None, date)
    for fam, date in ((1, "2020-03-01"), (2, "2020-06-01"), (3, "2022-01-01")):
        listing(1, "driver", fam, date)
    listing(2, "bios", None, "2020-01-01")   # HP: only its latest BIOS, no launch date
    for fam in (1, 2, 3):
        listing(2, "driver", fam, "2020-02-01")
    sup = publish._support_spans(conn)
    g = sup["gigabyte"]
    assert g["median_driver_span_days"] == (dt.date(2020, 6, 1) - dt.date(2020, 1, 1)).days
    assert g["median_bios_span_days"] == 1461 and g["driver_span_under_1y_pct"] == 100
    assert g["bios_outlived_drivers_1y_pct"] == 100   # BIOS went on 2 years past the last driver
    assert sup["hp"] == {"boards": 0, "of": 1}


def test_board_revision_stays_text():
    # 'revision' went out as a list once and broke clients that declare it a
    # string; the list form lives in 'revisions'
    from winidx.publish import _set_revision
    b = {"name": "B650 EAGLE AX (rev. 1.0/1.1)"}
    _set_revision(b)
    assert b["revision"] == "1.0/1.1" and b["revisions"] == ["1.0", "1.1"]
    b = {"name": "MAG B550 TOMAHAWK"}
    _set_revision(b)
    assert b["revision"] is None and b["revisions"] is None
