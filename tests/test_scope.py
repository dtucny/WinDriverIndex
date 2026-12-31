from winidx import scope


def test_am5_with_suffix():
    assert scope.extract_chipset("B650E EAGLE") == ("B650E", "AM5")


def test_intel():
    assert scope.extract_chipset("Z790 AORUS ELITE AX") == ("Z790", "LGA1700")


def test_out_of_scope_legacy():
    assert scope.extract_chipset("GA-Z270X-Gaming 5") is None
    assert scope.extract_chipset("GA-386PS") is None


def test_am4():
    assert scope.extract_chipset("MAG B550 TOMAHAWK") == ("B550", "AM4")


def test_form_factor_suffixes_match_but_are_stripped():
    # regression: '(E|A)?\b' silently rejected every M/I/TM-suffixed name
    assert scope.extract_chipset("B550M PRO-VDH WIFI") == ("B550", "AM4")
    assert scope.extract_chipset("A620M GAMING") == ("A620", "AM5")
    assert scope.extract_chipset("MAG B650M MORTAR WIFI") == ("B650", "AM5")
    assert scope.extract_chipset("B860TM-ITX/TPM/TB4/DP") == ("B860", "LGA1851")


def test_e_variant_still_kept():
    assert scope.extract_chipset("B650E EAGLE") == ("B650E", "AM5")
    assert scope.extract_chipset("X870E AORUS MASTER") == ("X870E", "AM5")


def test_revisions():
    assert scope.revisions("B650 EAGLE AX (rev. 1.2)") == ["1.2"]
    assert scope.revisions("B650 EAGLE AX (rev. 1.0/1.1)") == ["1.0", "1.1"]
    assert scope.revisions("Z890 UD WIFI6E (rev. 1.0 / 1.1)") == ["1.0", "1.1"]
    assert scope.revisions("B550 AORUS ELITE V2 (rev. 1.2/1.3/1.4)") == ["1.2", "1.3", "1.4"]
    assert scope.revisions("B550 X GAMING (rev. 1.x)") == ["1.x"]
    assert scope.revisions("MAG B850M MORTAR MAX (Rev 2)") == ["2"]
    assert scope.revisions("A620M-C R2.0") is None
    assert scope.revisions("MPG B650I EDGE WIFI (MS-7D73)") is None
