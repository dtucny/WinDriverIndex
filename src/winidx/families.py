"""Family seeding and assignment (spec §6).

Deliberately NOT a clusterer: the family set is small and hand-seeded, each
with ordered regex rules over the artefact's vendor id + title + component
hint. INF evidence (shared inf_sha256 across artefacts) is used as a
cross-check afterwards — a hash shared across two families is a rule bug and
gets reported, never silently merged.

Preinstall/boot-disk variants (F6-style, separate version lines) are split
into their own '<family> (preinstall)' families so they don't pollute the
water-level metric of the full packages.

Rule order matters: bluetooth before wlan (titles like 'MediaTek Wi-Fi 7
Bluetooth Driver' contain both), i225 before generic Intel LAN, etc.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict

from .hwids import base as hwid_base, specific

# (family name, silicon_vendor, component, [patterns])
RULES: list[tuple[str, str, str, list[str]]] = [
    # Specific AMD components come before AMD Chipset: ASUS files NPU under a
    # 'chipset/amd/npu' path whose normalised text contains 'chipset amd',
    # which the chipset rule would otherwise claim.
    ("AMD Graphics", "amd", "graphics",
     [r"amd graphics", r"amd apu", r"\bapu\b", r"amd vga",
      r"amd.{0,10}graphic", r"radeon", r"adrenalin"]),
    ("AMD RAID", "amd", "storage",
     # 'md raid' covers ASUS's typo'd 'MD RAID Driver' listings. A generic
     # 'raid driver' pattern is a trap: it caught Intel RST via MSI's
     # 'AHCI/RAID Drivers' component hint. ASRock's F6 'SATA Floppy Image'
     # zips are keyed by their URL path (amd/sata vs intel/sata).
     [r"amd raid", r"am[45] raid", r"raidxpert", r"\bmd raid",
      r"amd/sata/"]),
    # HP titles it 'AMD Neural Processing Unit (NPU)', and the first Ryzen AI
    # builds 'AMD Image Processing Unit (IPU)' (kipudrv.inf); Intel NPU's
    # 'neural processing' would claim both
    ("AMD NPU", "amd", "npu", [r"amd npu", r"npu amd", r"amd neural processing",
                               r"amd image processing unit"]),
    ("AMD Bluetooth", "amd", "bluetooth", [r"amd blue", r"amd bt\b"]),
    ("AMD Wi-Fi", "amd", "wlan", [r"amd wi-?fi"]),
    ("AMD Chipset", "amd", "chipset", [r"amd chipset", r"chipset amd"]),

    # NB: Gigabyte's component hint for both radio drivers is 'WLAN+BT', so
    # bluetooth rules must demand the word 'bluetooth', never a bare 'bt'.
    # BT LE-Audio companion (mtkbtacx.inf) has its own version line and is
    # also bundled inside the main BT packages.
    ("MediaTek LE Audio", "mediatek", "bluetooth",
     [r"acx.*le audio", r"mtk acx", r"mtkbtacx"]),
    ("MediaTek Bluetooth", "mediatek", "bluetooth",
     [r"mediatek.*bluetooth", r"mtk.*bluetooth", r"mtkbt", r"mtk bt\b"]),
    # AMD RZ6xx/RZ7xx radios are rebadged MediaTek silicon (ASUS labels them
    # 'AMD RZ616 ...'); rule order keeps them out of the AMD families.
    ("MediaTek Bluetooth", "mediatek", "bluetooth", [r"rz\d{3}.*bluetooth"]),
    ("MediaTek Wi-Fi", "mediatek", "wlan",
     [r"mediatek", r"\bmtk\b", r"mtk6e", r"mtk ?79", r"rz\d{3}.*wi-?fi"]),

    ("Qualcomm Bluetooth", "qualcomm", "bluetooth", [r"qualcomm.*blue", r"qca.*bluetooth"]),
    ("Qualcomm Wi-Fi", "qualcomm", "wlan", [r"qualcomm", r"\bqca\b"]),

    ("Realtek USB Audio", "realtek", "audio", [r"realtek usb audio", r"realtekusb"]),
    ("Realtek Audio", "realtek", "audio",
     [r"realtek hd (audio|universal)", r"realtekdch", r"realtek audio",
      r"audio rtk", r"realtek high-? ?definition",
      r"audio/realtek\(", r"audio driver.{0,5}realtek"]),
    # AzureWave is a module maker; ASRock's AzureWave radio packages carry
    # Realtek silicon (same 1.1061.x / 2024.10.x version lines ASUS labels
    # RTK 8821/8822) — INF cross-check verifies.
    # 'realtek bt driver' is Gigabyte's BT-only package (mb_driver_640); it
    # carries a 'WLAN+BT' component hint that would otherwise pull it into
    # Realtek Wi-Fi, so this specific phrase must win here first. A bare
    # 'bt' can't be used — the same hint pollutes the real Wi-Fi package.
    ("Realtek Bluetooth", "realtek", "bluetooth",
     [r"realtek.*blue", r"realtek bt driver", r"rtl88\d+.*bt driver", r"bt rtk",
      r"rtk \d{4}\w* (bluetooth|bt)\b", r"azurewave.*bluetooth"]),
    ("Realtek Wi-Fi", "realtek", "wlan",
     # 'wireless' must be claimed here before the LAN rule's '.*lan' can eat
     # Lenovo's 'Realtek 8922AE Wireless LAN Driver' phrasing
     [r"realtek.*wi-?fi", r"realtek.*wlan", r"realtek.*wireless", r"wifi rtk",
      r"rtl88\d+.*wifi", r"rtk \d{4}\w* wifi", r"azurewave"]),
    ("Realtek LAN", "realtek", "lan",
     [r"realtek.*(pci-e ethernet|lan)", r"realtek8125", r"realtek8126",
      r"realtek.*ethernet", r"\b1168\.\d"]),

    ("Intel I225/I226 LAN", "intel", "lan", [r"i22[56]"]),
    ("Intel I211 LAN", "intel", "lan", [r"i211"]),
    ("Intel I219 LAN", "intel", "lan", [r"i219"]),
    # 'Killer' is one brand over three schemes (Intel's release table shows
    # it plainly): Killer Wi-Fi IS the Intel Wi-Fi driver line, the Ethernet
    # parts are Realtek-scheme (1168/1125/1126.x), and the Performance
    # Suite/Control Center is its own software line. One family mixed them —
    # a suite version was the 'family newest' over a Wi-Fi driver listing.
    ("Killer Suite", "intel", "lan",
     [r"killersuite", r"killer network universal",
      r"killer (?:wlan and lan|performance)",
      r"killer[ _]?component[ _]?extension"]),
    # Dell titles put a whole adapter roster between 'Killer' and the
    # component word ('Killer AX1690/AX1675/AX1650 and Intel AX411/… Wi-Fi
    # Controller Driver'), hence the wide windows
    ("Killer Bluetooth", "intel", "bluetooth",
     [r"killer[^.]{0,80}bluetooth", r"killer bt\b",
      r"killer.*bluetooth (?:uwd )?driver"]),
    ("Killer Wi-Fi", "intel", "wlan",
     [r"killer[^.]{0,80}wi-?fi", r"wi-?fi[^.]{0,20}killer", r"killer wireless",
      r"killer.*wlan driver", r"killer.*wi-?fi (?:controller |uwd )?driver"]),
    ("Killer LAN", "intel", "lan", [r"killer"]),
    # MSI's '10G Super Lan' boards ship Aquantia/Marvell AQtion silicon;
    # INF evidence will confirm or split this once extracted.
    # Marvell acquired Aquantia; ASUS labels the same AQtion line 'Marvell'.
    ("Aquantia LAN", "aquantia", "lan",
     [r"aquantia", r"10g.*lan", r"marvell (ethernet|lan)", r"lan marvell"]),
    ("Intel LAN", "intel", "lan", [r"intel (lan|network|ethernet)", r"61 intel",
     r"intel.*ethernet", r"intel nic driver"]),
    ("Intel Bluetooth", "intel", "bluetooth", [r"intel blue", r"intel bt\b", r"ax2\d\d.*bluetooth", r"\b607\b"]),
    # iGPU phrasings must beat Intel Wi-Fi: 'Intel UHD Graphics 630 Driver'
    # matched the Wi-Fi rule's \b630\b and put a 26.20.100.x GRAPHICS version
    # at the top of the Wi-Fi water (caught via a Dell Inspiron listing)
    ("Intel VGA", "intel", "graphics",
     [r"uhd graphics", r"iris xe", r"intel hd graphics",
      # HP's phrasing for the iGPU package
      r"intel video driver"]),
    # niche China-market WAPI driver: 'Intel Wireless ...' phrasing, but its
    # 21.2010.x versions are not the WLAN driver line
    ("Intel WAPI", "intel", "wlan",
     [r"authentication and privacy infrastructure"]),
    ("Intel Wi-Fi", "intel", "wlan",
     # bare 'Wi-Fi Driver V22.x' on ASUS Intel boards is Intel's 22.x line
     [r"intel.{0,4}wi-?fi", r"ax2\d\d.*wi-?fi", r"wifi intel", r"\b630\b",
      r"wi-fi driver v22\.", r"intel wireless", r"intel wlan",
      # Dell: 'Intel BE2xx/AX4xx/AX2xx/9xxx Wi-Fi Driver'
      r"intel (?:be|ax)\dxx/[\w/]+ wi-?fi driver"]),

    ("Intel Chipset INF", "intel", "chipset",
     [r"intel inf", r"infupdate", r"intel chipset", r"intel/inf/"]),
    ("Intel ME", "intel", "chipset",
     [r"management engine", r"\d+ consumer \d", r"intel me\b", r"\bmei\b"]),
    ("Intel IPF", "intel", "chipset", [r"innovation platform"]),
    # must precede the generic GNA rule: ASUS's 'Intel GNA Driver V31.0.101.x'
    # is a graphics-scheme version (see Intel VGA note below)
    ("Intel VGA", "intel", "graphics", [r"gna driver v3\d\.0\.101"]),
    ("Intel GNA", "intel", "npu", [r"gna"]),
    # Meteor Lake's NPU was the 'Movidius Vision Processing Unit (VPU)'
    ("Intel NPU", "intel", "npu", [r"intel npu", r"neural processing",
                                   r"vision processing unit", r"movidius"]),
    ("Intel DTT", "intel", "chipset", [r"dynamic tuning", r"\bdtt\b", r"\bdptf\b",
     r"thermal framework"]),
    ("Intel Serial I/O", "intel", "chipset", [r"serial i/?o", r"serialio"]),
    ("Intel HID Event Filter", "intel", "chipset", [r"hid event", r"\bhid\b"]),
    ("Intel PMT", "intel", "chipset", [r"platform monitoring", r"\bpmt\b"]),
    ("Intel Platform Performance", "intel", "chipset",
     [r"platform performance", r"\bippp\b"]),
    ("Intel VGA", "intel", "graphics",
     # ASUS mislabels at least one graphics package 'Intel GNA Driver
     # V31.0.101.x' — 3x.0.101.x is unambiguously the graphics scheme, and
     # left in GNA it poisons that family's water level (and, via the
     # behind-since-water floor, 639 boards' worst-lag).
     [r"intel s?vga", r"intel graphic", r"graphicdch",
      r"intel.{0,16}graphics driver", r"gna driver v3\d\.0\.101"]),
    # VMD is packaged inside the RST line (iaStorVD.inf), not a separate family
    ("Intel RST", "intel", "storage",
     [r"rapid storage", r"irste?\b", r"\brste?\b", r"\bvmd\b", r"intel/sata/"]),
    ("Thunderbolt", "intel", "usb", [r"thunderbolt", r"\btbt\b"]),

    ("Intel SST", "intel", "audio", [r"smart sound", r"\bsst\b"]),
    # GPU firmware/VBIOS updates version on a different line (95.x) than the
    # drivers (32.x) and must not share a family with them.
    ("GPU VBIOS", "nvidia", "graphics", [r"\bvbios\b", r"gpu firmware"]),
    ("NVIDIA Graphics", "nvidia", "graphics",
     [r"n?vidia", r"n?vdia", r"geforce", r"game ready", r"\bquadro\b"]),
    ("Intel ISH", "intel", "chipset", [r"sensor hub", r"\bish\b",
     r"integrated sensor"]),
    ("Intel WWAN", "intel", "wwan", [r"intel.*wwan", r"xmm ?7\d+"]),   # HP: 'XMM 7560R+'
    ("WWAN (module vendors)", "oem", "wwan",
     [r"wwan", r"quectel", r"fibocom", r"\bwan driver\b"]),
    ("Camera", "oem", "camera", [r"camera"]),
    ("Card Reader", "oem", "usb", [r"card reader", r"smartcard"]),
    ("Fingerprint Reader", "oem", "usb",
     [r"fingerprint", r"goodix", r"synaptics.*(fp|fingerprint)"]),
    # Lenovo multi-silicon combo packages (one zip covering Realtek+MediaTek
    # etc.); versions aren't cross-vendor comparable, but each family's lag
    # against the newest combo across all Lenovo machines is meaningful.
    ("Notebook WLAN (multi-silicon)", "oem", "wlan",
     [r"lenovo\.com.*\bwlan driver\b"]),
    ("Notebook Bluetooth (multi-silicon)", "oem", "bluetooth",
     [r"lenovo\.com.*\bbluetooth driver\b"]),
    ("Notebook Chipset (OEM)", "oem", "chipset",
     [r"lenovo\.com.*\bchipset driver\b"]),
    ("Laptop OEM Audio", "oem", "audio",
     [r"thinkpad audio", r"senary", r"conexant", r"cirrus", r"fortemedia"]),
    ("ASPEED Graphics", "aspeed", "graphics", [r"aspeed"]),
    ("AMI Remote NDIS", "ami", "lan", [r"remote ndis"]),
    ("LHDC Audio", "oem", "audio", [r"lhdc"]),
    ("ASMedia SATA", "asmedia", "storage", [r"asmedia.*sata"]),
    ("ASMedia USB", "asmedia", "usb", [r"asmedia.*usb", r"asmedia"]),
    ("ITE", "ite", "usb", [r"\bite\b", r"it8[0-9]{2}"]),
    # ASUS-branded generic radio packages: silicon unidentifiable from the
    # listing; INF/HWID evidence will split these into real families later.
    ("USB-C Connector Manager", "oem", "usb",
     [r"usb connector manager", r"\bucsi\b"]),
    ("Realtek UCM", "realtek", "usb", [r"\bucm\b", r"ucmcx"]),
    ("ASUS Bluetooth (unspecified)", "oem", "bluetooth",
     [r"asus bluetooth", r"\basus bt\b"]),
    ("ASUS Wi-Fi (unspecified)", "oem", "wlan", [r"asus wi-?fi"]),
    ("USB Audio Firmware Tool", "oem", "audio",
     [r"usb.?audio.*(fw|firmware)", r"audio fw update"]),
    ("DTS Audio", "dts", "audio", [r"\bdts\b"]),
]
# Deliberately unmatched, pending INF evidence: MSI's bare 'BlueTooth Driver'
# entries (silicon vendor unidentifiable from the listing alone).

_PREINSTALL = re.compile(r"preinstall|bootdisk|sata floppy|sata/floppy",
                         re.IGNORECASE)

# Generation splits, anchored on HWIDs only one generation's INFs carry
# (versions interleave across generations, so version comparison inside a
# parent family is meaningless). The AMD RZ-series parents are rebadged
# MediaTek and resolve into the same subfamilies — one unified pass, so a
# 'Wi-Fi'-labelled package carrying BT INFs still lands correctly.
# Artefacts without INF evidence adopt the subfamily of an evidenced artefact
# with the same normalised version, then fall back to version-major lines.
SPLIT_PARENTS = {"MediaTek Wi-Fi", "MediaTek Bluetooth",
                 "AMD Wi-Fi", "AMD Bluetooth", "Realtek LAN",
                 "Notebook Chipset (OEM)",
                 "Killer LAN", "Killer Wi-Fi", "Killer Bluetooth"}
SUBFAMILIES: list[tuple[str, str, str, set[str]]] = [
    ("MediaTek Wi-Fi 7", "mediatek", "wlan",
     {r"PCI\VEN_14C3&DEV_0717", r"PCI\VEN_14C3&DEV_0738"}),
    ("MediaTek Wi-Fi 6E", "mediatek", "wlan",
     {r"PCI\VEN_14C3&DEV_0608", r"PCI\VEN_14C3&DEV_0616",
      r"PCI\VEN_14C3&DEV_7902"}),
    ("MediaTek Bluetooth (Wi-Fi 7)", "mediatek", "bluetooth",
     {r"USB\VID_0489&PID_E0FA", r"USB\VID_0489&PID_E10F"}),
    ("MediaTek Bluetooth (Wi-Fi 6E)", "mediatek", "bluetooth",
     {r"USB\VID_0489&PID_E0C8", r"USB\VID_0489&PID_E0CD"}),
    # Realtek Ethernet generations: 8111/8168 GbE vs 8125 2.5GbE vs 8126 5GbE
    # — distinct silicon, interleaving version schemes (1168.x vs
    # 10.x/11.x/1125.x vs 1126.x).
    ("Realtek 8168 LAN", "realtek", "lan",
     {r"PCI\VEN_10EC&DEV_8168", r"PCI\VEN_10EC&DEV_8111"}),
    ("Realtek 8125 LAN", "realtek", "lan", {r"PCI\VEN_10EC&DEV_8125"}),
    ("Realtek 8126 LAN", "realtek", "lan", {r"PCI\VEN_10EC&DEV_8126"}),
    # Notebook chipset combos split by platform via version-major fallback
    # only (no HWID anchors — these rows are rarely fetched)
    ("Notebook Chipset (Intel)", "intel", "chipset", set()),
    ("Notebook Chipset (AMD)", "amd", "chipset", set()),
    # version-fallback target only: ASRock labels suites 'Killer WLAN/LAN
    # driver', so the suite's NN.YY majors get yanked back out by version
    ("Killer Suite", "intel", "lan", set()),
]
# Silicon named in the listing text, for split parents' rows without INF
# evidence. Lenovo (metadata only, never unpacked) numbers MediaTek builds on
# year lines (25.40.x, 26.40.x) shared by both generations, so neither HWIDs
# nor version majors can place them — but its titles name the chip ('MTK
# RZ616 Bluetooth Driver', 'MT7921_RZ616_25.40.2.579'). All of MT7920/21/22
# (RZ608/RZ616) run the Wi-Fi 6E driver (mtkwl6ex.inf); MT7925/27 (RZ717) the
# Wi-Fi 7 one.
_MTK_6E = r"mt792[012]|rz6\d\d"
_MTK_7 = r"mt792[57]|rz7\d\d"
SPLIT_TEXT: dict[str, list[tuple[str, str]]] = {
    **{p: [("MediaTek Wi-Fi 6E", _MTK_6E), ("MediaTek Wi-Fi 7", _MTK_7)]
       for p in ("MediaTek Wi-Fi", "AMD Wi-Fi")},
    **{p: [("MediaTek Bluetooth (Wi-Fi 6E)", _MTK_6E),
           ("MediaTek Bluetooth (Wi-Fi 7)", _MTK_7)]
       for p in ("MediaTek Bluetooth", "AMD Bluetooth")},
}

SPLIT_VERSION_FALLBACK: dict[str, dict[int, str]] = {
    "MediaTek Wi-Fi": {5: "MediaTek Wi-Fi 7", 3: "MediaTek Wi-Fi 6E"},
    "AMD Wi-Fi": {5: "MediaTek Wi-Fi 7", 3: "MediaTek Wi-Fi 6E"},
    # majors: 1168=8168's ASUS/Lenovo scheme; 10/11/1125 are all 8125 lines
    # (Realtek official 10.x/11.x, ASUS 1125.x); 1126/1127=8126; 1..9=legacy GbE
    "Realtek LAN": {1168: "Realtek 8168 LAN", 1166: "Realtek 8168 LAN",
                    1125: "Realtek 8125 LAN",
                    1126: "Realtek 8126 LAN", 1127: "Realtek 8126 LAN",
                    10: "Realtek 8125 LAN", 11: "Realtek 8125 LAN",
                    1: "Realtek 8168 LAN", 7: "Realtek 8168 LAN",
                    8: "Realtek 8168 LAN", 9: "Realtek 8168 LAN"},
    # Intel chipset-INF scheme is 10.x; AMD laptop chipset lines are 2.x/5.x
    "Notebook Chipset (OEM)": {10: "Notebook Chipset (Intel)",
                               2: "Notebook Chipset (AMD)",
                               5: "Notebook Chipset (AMD)",
                               4: "Notebook Chipset (AMD)"},
    # suite majors are NN.YY (33.22=2022 … 40.25/50.26); majors 2/3 stay
    # text-routed — E3100 Ethernet's real driver is 2.1.5.7, same major as
    # old Killersuite 2.3.x
    "Killer LAN": {m: "Killer Suite" for m in (33, 34, 35, 36, 40, 50)},
    "Killer Wi-Fi": {m: "Killer Suite" for m in (33, 34, 35, 36, 40, 50)},
    "Killer Bluetooth": {m: "Killer Suite" for m in (33, 34, 35, 36, 40, 50)},
}

# Family pairs that legitimately share INFs because one package bundles the
# other's component (never merged, never flagged): Killer packages carry
# Intel Wi-Fi and I225 INFs, chipset INF bundles serial-io/GNA, DTT ships IPF.
BUNDLE_OK: set[frozenset] = {
    frozenset(p) for p in [
        ("Intel Chipset INF", "Intel Serial I/O"),
        ("Intel Chipset INF", "Intel GNA"),
        # the chipset INF utility bundles every platform-component INF
        ("Intel Chipset INF", "Intel IPF"),
        ("Intel Chipset INF", "Intel DTT"),
        ("Intel Chipset INF", "Intel PMT"),
        ("Intel Chipset INF", "Intel HID Event Filter"),
        # OEM laptop audio packages carry the same Realtek HDA (and Intel
        # SST/GNA companion) INFs the retail packages ship
        ("Laptop OEM Audio", "Realtek Audio"),
        ("Laptop OEM Audio", "Intel GNA"),
        # ...and that gna.inf is byte-identical to the chipset INF utility's
        # copy (Dell CYHJH 6.2.55, Dec 2026); the check is pairwise
        ("Laptop OEM Audio", "Intel Chipset INF"),
        # AMD graphics preinstall bundles carry the RAID bottom drivers,
        # and chipset installers bundle GPU INFs (allowed() strips the
        # ' (preinstall)' suffix before matching, so plain names suffice)
        ("AMD RAID", "AMD Graphics"),
        ("AMD Graphics", "AMD Chipset"),
        # ASUS's unlabeled Wi-Fi packages are Realtek silicon
        ("ASUS Wi-Fi (unspecified)", "Realtek Wi-Fi"),
        # Intel iGPU driver packages bundle GNA INFs too
        ("Intel VGA", "Intel GNA"),
        # Dell's retail-named Realtek HDA packages (e.g. 9RT47 6.0.9954.3)
        # carry the Intel SST/GNA companion INFs exactly like the OEM
        # laptop audio bundles; the chipset pair is needed because the
        # same gna.inf also sits in the chipset INF utility and the
        # cross-check is pairwise across every family sharing the hash
        ("Realtek Audio", "Intel GNA"),
        ("Realtek Audio", "Intel Chipset INF"),
        # ...and HP's Realtek HDA softpaqs for AMD laptops (sp174866, Nov
        # 2026) carry AMD's ACP audio co-processor INFs, the same bytes the
        # AMD graphics packages ship under Packages/Drivers/Audio
        ("Realtek Audio", "AMD Graphics"),
        ("Intel DTT", "Intel IPF"),
        # Dell's "Intel Software Integrated Package" builds that INF evidence
        # files under DTT (GWCH8 26.28.7.1) carry HidEventFilter.inf too
        ("Intel DTT", "Intel HID Event Filter"),
        # ...and the Serial IO and PMT INFs HP ships as their own softpaqs
        ("Intel DTT", "Intel Serial I/O"),
        ("Intel DTT", "Intel PMT"),
        # Radeon packages (Dell's, and AMD's own Adrenalin) carry the NPU's
        # kipudrv.inf
        ("AMD Graphics", "AMD NPU"),
        ("Killer LAN", "Intel Wi-Fi"),
        ("Killer LAN", "Intel I225/I226 LAN"),
        ("Killer Suite", "Intel Wi-Fi"),
        ("Killer Suite", "Intel Bluetooth"),
        ("Killer Suite", "Intel I225/I226 LAN"),
        ("Killer Suite", "Killer LAN"),
        ("Killer Suite", "Killer Wi-Fi"),
        ("Killer Suite", "Killer Bluetooth"),
        ("Killer Wi-Fi", "Intel Wi-Fi"),
        ("Killer Wi-Fi", "Intel Bluetooth"),
        ("Killer Wi-Fi", "Killer Bluetooth"),
        ("Killer Bluetooth", "Intel Bluetooth"),
        ("MediaTek LE Audio", "MediaTek Bluetooth (Wi-Fi 7)"),
        ("MediaTek LE Audio", "MediaTek Bluetooth (Wi-Fi 6E)"),
        # mtkbtacx.inf (Bluetooth audio class extension, SWC\VEN_0E8D&SID_0001)
        # ships in every MediaTek Bluetooth package, 6E and Wi-Fi 7 alike
        ("MediaTek Bluetooth (Wi-Fi 6E)", "MediaTek Bluetooth (Wi-Fi 7)"),
        ("MediaTek Bluetooth", "MediaTek Bluetooth (Wi-Fi 6E)"),
        ("MediaTek Bluetooth", "MediaTek Bluetooth (Wi-Fi 7)"),
        # Intel PROSet-style LAN packages carry INFs for every Intel NIC, so
        # the generic family legitimately shares INFs with the per-silicon ones.
        ("Intel LAN", "Intel I211 LAN"),
        ("Intel LAN", "Intel I219 LAN"),
        ("Intel LAN", "Intel I225/I226 LAN"),
        # Killer suites bundle Intel Bluetooth alongside LAN/Wi-Fi.
        ("Killer LAN", "Intel Bluetooth"),
        # Combined Realtek LAN+WLAN packages exist on several boards.
        ("Realtek Wi-Fi", "Realtek LAN"),
        ("Realtek Wi-Fi", "Realtek 8168 LAN"),
        ("Realtek Wi-Fi", "Realtek 8125 LAN"),
        ("Realtek Wi-Fi", "Realtek 8126 LAN"),
        # combined Realtek LAN packages bundle all three generations' INFs
        ("Realtek 8168 LAN", "Realtek 8125 LAN"),
        ("Realtek 8168 LAN", "Realtek 8126 LAN"),
        ("Realtek 8125 LAN", "Realtek 8126 LAN"),
        ("Realtek LAN", "Realtek 8168 LAN"),
        ("Realtek LAN", "Realtek 8125 LAN"),
        ("Realtek LAN", "Realtek 8126 LAN"),
        # Both MediaTek BT generations bundle the same LE-audio ACX INF.
        ("MediaTek Bluetooth (Wi-Fi 7)", "MediaTek Bluetooth (Wi-Fi 6E)"),
        # Gigabyte's 'ITE USB driver' package ships the Realtek UcmCx INF.
        ("ITE", "Realtek UCM"),
        # Realtek HD-audio packages bundle the USB-audio component; Gigabyte
        # ships combined WLAN+BT packages that carry both radios' INFs.
        ("Realtek Audio", "Realtek USB Audio"),
        ("Realtek Wi-Fi", "Realtek Bluetooth"),
    ]
}


def run(conn: sqlite3.Connection, *, log=print) -> dict:
    compiled = [(name, sv, comp, [re.compile(p, re.IGNORECASE) for p in pats])
                for name, sv, comp, pats in RULES]

    def family_id(name: str, sv: str, comp: str) -> int:
        row = conn.execute("SELECT family_id FROM family WHERE name = ?", (name,)).fetchone()
        if row:
            return row["family_id"]
        return conn.execute(
            "INSERT INTO family (name, silicon_vendor, component) VALUES (?, ?, ?)",
            (name, sv, comp)).lastrowid

    n_assigned = 0
    unmatched = []
    for row in conn.execute(
            "SELECT artefact_id, vendor, vendor_artefact_id, description_text,"
            " component_hint, url, version_raw FROM artefact"
            " WHERE kind = 'driver' AND source_type = 'vendor'").fetchall():
        url_path = (row["url"] or "").split("?")[0].split("://")[-1]
        text = " ".join(filter(None, (row["vendor_artefact_id"], url_path,
                                      row["description_text"],
                                      row["component_hint"],
                                      row["version_raw"]))).lower()
        text = re.sub(r"\(r\)|®|™", " ", text)   # 'intel(r) chipset' etc.
        # Filenames tokenise with underscores ('Intel_Chipset_Driver_...');
        # hyphens are kept — 'wi-fi' patterns rely on them.
        text = text.replace("_", " ")
        hit = next(((name, sv, comp) for name, sv, comp, pats in compiled
                    if any(p.search(text) for p in pats)), None)
        if not hit:
            unmatched.append((row["vendor"], row["vendor_artefact_id"],
                              row["description_text"]))
            # a previously-assigned row that no longer matches any rule must
            # not keep its stale family (the evidence pass may re-fill it)
            conn.execute("UPDATE artefact SET family_id = NULL"
                         " WHERE artefact_id = ?", (row["artefact_id"],))
            continue
        name, sv, comp = hit
        if _PREINSTALL.search(text):
            name += " (preinstall)"
        conn.execute("UPDATE artefact SET family_id = ? WHERE artefact_id = ?",
                     (family_id(name, sv, comp), row["artefact_id"]))
        n_assigned += 1
    conn.commit()

    _untrust_shared_hashes(conn, log)
    _apply_splits(conn, family_id, log)
    _populate_hwids(conn)
    _evidence_reassign(conn, log)
    _populate_hwids(conn)
    conn.execute("DELETE FROM family WHERE family_id NOT IN"
                 " (SELECT DISTINCT family_id FROM artefact WHERE family_id IS NOT NULL)")
    conflicts = _inf_cross_check(conn, log)

    log(f"assign: {n_assigned} assigned, {len(unmatched)} unmatched, "
        f"{conflicts} INF conflicts")
    for vendor, vid, desc in unmatched:
        log(f"  UNMATCHED {vendor} {vid} — {desc!r}")
    return {"assigned": n_assigned, "unmatched": len(unmatched),
            "conflicts": conflicts, "failed": conflicts}


def _untrust_shared_hashes(conn, log) -> int:
    """A vendor listing the SAME published sha256 under two different URLs in
    two different families is a vendor copy-paste error (ASRock 2026-09: the
    Realtek Audio 2422 page carried the SATA Floppy 20.2.6.1025.3 hash).  Once
    the real payload is fetched, every artefact sharing that hash inherits its
    INF evidence, so the wrong one borrows a foreign family's INFs.  Decide by
    content: keep the hash only on artefacts whose URL basename appears in
    the payload's own paths; NULL it on the rest.  Runs every assign because
    the crawler re-stamps the listed hash each run."""
    n = 0
    groups = conn.execute("""
        SELECT a.vendor, a.sha256
        FROM artefact a
        WHERE a.sha256 IS NOT NULL AND a.source_type = 'vendor' AND a.kind = 'driver'
        GROUP BY a.vendor, a.sha256
        HAVING COUNT(DISTINCT a.url) > 1
           AND COUNT(DISTINCT COALESCE(a.family_id, -1)) > 1""").fetchall()
    for g in groups:
        paths = [r[0].lower() for r in conn.execute(
            "SELECT path FROM payload_file WHERE payload_sha256 = ?", (g["sha256"],))]
        if not paths:
            continue                      # nothing fetched yet: nothing to borrow
        rows = conn.execute(
            "SELECT artefact_id, vendor_artefact_id, url FROM artefact"
            " WHERE vendor = ? AND sha256 = ?", (g["vendor"], g["sha256"])).fetchall()
        def stem(url):
            base = (url or "").split("?")[0].rsplit("/", 1)[-1].lower()
            return base.rsplit(".", 1)[0] if "." in base else base
        matching = [r for r in rows if stem(r["url"]) and
                    any(stem(r["url"]) in pth for pth in paths)]
        if not matching or len(matching) == len(rows):
            continue                      # cannot tell which side is wrong
        for r in rows:
            if r in matching:
                continue
            conn.execute("UPDATE artefact SET sha256 = NULL WHERE artefact_id = ?",
                         (r["artefact_id"],))
            log(f"  untrusted hash: {g['vendor']} {r['vendor_artefact_id']} shares "
                f"{g['sha256'][:12]} with {matching[0]['vendor_artefact_id']} "
                f"(payload content matches the latter)")
            n += 1
    conn.commit()
    return n


def _artefact_hwids(conn, artefact_id) -> set[str]:
    hwids: set[str] = set()
    for (blob,) in conn.execute(
            "SELECT i.hwids FROM inf i JOIN artefact a ON a.sha256 = i.payload_sha256"
            " WHERE a.artefact_id = ?", (artefact_id,)):
        hwids.update(specific(json.loads(blob)))
    return hwids


def _apply_splits(conn, family_id, log) -> None:
    sub_fids = {name: family_id(name, sv, comp) for name, sv, comp, _ in SUBFAMILIES}
    by_version: dict[str, int] = {}
    undecided = []
    n_anchored = n_named = 0
    for parent in sorted(SPLIT_PARENTS):
        row = conn.execute("SELECT family_id FROM family WHERE name = ?",
                           (parent,)).fetchone()
        if not row:
            continue
        for a in conn.execute(
                "SELECT artefact_id, version_normalised, vendor_artefact_id,"
                " description_text, version_raw FROM artefact"
                " WHERE family_id = ?", (row["family_id"],)).fetchall():
            hwids = _artefact_hwids(conn, a["artefact_id"])
            hits = [name for name, _, _, anchors in SUBFAMILIES
                    if hwids and any(h.startswith(anchor) for h in hwids
                                     for anchor in anchors)]
            # a bundle carrying several generations' INFs (Realtek combined
            # LAN packages ship 8168+8125+8126 together) is ambiguous —
            # route it by its version line instead of the first anchor hit
            target = hits[0] if len(hits) == 1 else None
            if target:
                conn.execute("UPDATE artefact SET family_id = ? WHERE artefact_id = ?",
                             (sub_fids[target], a["artefact_id"]))
                n_anchored += 1
                if a["version_normalised"]:
                    by_version[a["version_normalised"]] = sub_fids[target]
                continue
            # no INF evidence: the listing may name the silicon. Not fed to
            # by_version — year-line versions are shared across generations.
            text = " ".join(filter(None, (a["vendor_artefact_id"], a["description_text"],
                                          a["version_raw"]))).lower()
            named = {sub for sub, pat in SPLIT_TEXT.get(parent, [])
                     if re.search(pat, text)}
            if len(named) == 1:
                conn.execute("UPDATE artefact SET family_id = ? WHERE artefact_id = ?",
                             (sub_fids[named.pop()], a["artefact_id"]))
                n_named += 1
            else:
                undecided.append((parent, a))
    moved = left = 0
    for parent, a in undecided:   # no INF evidence: adopt an evidenced sibling
        fid = by_version.get(a["version_normalised"])
        if not fid and a["version_normalised"]:
            t = json.loads(a["version_normalised"])
            name = SPLIT_VERSION_FALLBACK.get(parent, {}).get(t[0])
            # Killer Control Center/suite 2.x/3.x always carries a ≥1000
            # component (3.1122.x, 2.4.1549); E3100-era Ethernet's real
            # 2.1.5.7 never does — structure separates them where text lies
            if not name and parent.startswith("Killer") and t[0] in (2, 3) \
                    and any(p >= 1000 for p in t[1:]):
                name = "Killer Suite"
            if name:
                fid = sub_fids[name]
        if fid:
            conn.execute("UPDATE artefact SET family_id = ? WHERE artefact_id = ?",
                         (fid, a["artefact_id"]))
            moved += 1
        else:
            left += 1
    log(f"  splits: {n_anchored} anchored by HWID, {n_named} named in the listing, "
        f"{moved} adopted by version, "
        f"{left} left unsplit")
    conn.commit()


def _evidence_reassign(conn, log) -> None:
    """Move unassigned / '(unspecified)' artefacts to the family whose HWID
    set their own INFs overlap — listing text failed, silicon doesn't lie."""
    fam_hwids = {r["family_id"]: (r["name"], set(json.loads(r["hwids"])))
                 for r in conn.execute("SELECT family_id, name, hwids FROM family"
                                       " WHERE name NOT LIKE '%(unspecified)%'")}
    candidates = conn.execute("""
        SELECT a.artefact_id, a.vendor, a.vendor_artefact_id, a.family_id
        FROM artefact a LEFT JOIN family f ON f.family_id = a.family_id
        WHERE a.kind = 'driver'
          AND (a.family_id IS NULL OR f.name LIKE '%(unspecified)%')""").fetchall()
    for a in candidates:
        hwids = _artefact_hwids(conn, a["artefact_id"])
        if not hwids:
            continue
        scores = sorted(((len(hwids & fh), fid, name)
                         for fid, (name, fh) in fam_hwids.items()), reverse=True)
        if scores and scores[0][0] > 0 and (len(scores) < 2 or scores[1][0] < scores[0][0]):
            _, fid, name = scores[0]
            conn.execute("UPDATE artefact SET family_id = ? WHERE artefact_id = ?",
                         (fid, a["artefact_id"]))
            log(f"  evidence: {a['vendor']} {a['vendor_artefact_id']} -> {name} "
                f"({scores[0][0]} HWIDs)")
    conn.commit()


# A shared INF counts toward a family only when it is part of that family's
# own packages: carried by at least this fraction of the family's payloads,
# relative to the family that carries it most consistently. A LAN INF riding
# along in one combined LAN+WLAN package (1 of ~30 Wi-Fi payloads, vs most
# payloads of each LAN family) must not make every Realtek NIC look like
# Wi-Fi; the IPF INF in every IPF package stays IPF's even though chipset and
# DTT bundles carry it more often in absolute terms.
INF_RIDE_ALONG = 0.5


def _inf_key(path: str, inf_sha256: str) -> str:
    """INF identity across versions: the file name. MSI-packaged INFs extract
    as nameless stream files, so those fall back to their content hash."""
    name = re.split(r"[/\\!]", path)[-1].lower()
    return name if name.endswith(".inf") else inf_sha256


def inf_hwids_by_name(conn) -> dict[str, set[str]]:
    """Base device-specific HWIDs each INF file name binds, across every
    indexed payload (for upstream INF versions, which carry no INF text)."""
    out: dict[str, set[str]] = defaultdict(set)
    for r in conn.execute("SELECT path, inf_sha256, hwids FROM inf WHERE hwids != '[]'"):
        name = _inf_key(r[0], r[1])
        if name.endswith(".inf"):
            out[name].update(hwid_base(h) for h in specific(json.loads(r[2])))
    return out


def _anchor_owner(hwid: str) -> str | None:
    for name, _sv, _comp, anchors in SUBFAMILIES:
        for a in anchors:
            if hwid == a or hwid.startswith(a + "&"):
                return name
    return None


def hwid_support(conn) -> dict[int, dict[str, float]]:
    """family_id -> {hwid: share of the family's payloads carrying it}: which
    HWIDs identify which family. Taking every HWID of every INF in a family's
    payloads made combined packages leak — Realtek's LAN INFs bind 8168, 8125
    and 8126 at once and ride along in Wi-Fi bundles, so 27% of HWIDs landed
    in several families. Rules:

    - a split anchor ('PCI\\VEN_10EC&DEV_8125') belongs to its subfamily
      alone, whichever package carried it;
    - otherwise an INF counts only for the families whose packages carry it
      consistently (INF_RIDE_ALONG), not those it merely rides along with;
    - '(preinstall)' variants pool with their full family, which owns the
      HWIDs (it has the water level; the F6 variant never does).

    Junk scan tokens and generic class-code IDs are dropped (hwids.specific).
    """
    names = {r[0]: r[1] for r in conn.execute("SELECT family_id, name FROM family")}
    by_name = {n: f for f, n in names.items()}
    canon = {f: by_name.get(n.removesuffix(" (preinstall)"), f)
             for f, n in names.items()}
    fams_of: dict[str, set[int]] = defaultdict(set)
    for fid, sha in conn.execute(
            "SELECT DISTINCT family_id, sha256 FROM artefact"
            " WHERE family_id IS NOT NULL AND sha256 IS NOT NULL"
            " AND kind = 'driver'"):
        fams_of[sha].add(canon[fid])

    carriers: dict[str, dict[int, set]] = defaultdict(lambda: defaultdict(set))
    fam_payloads: dict[int, set] = defaultdict(set)
    key_hwids: dict[tuple[int, str], set[str]] = defaultdict(set)
    # base HWID -> families binding it in a base INF (Intel's Wi-Fi INFs
    # bind cards with SUBSYS; the extensions riding along bind them bare)
    base_of: dict[str, set[int]] = defaultdict(set)
    cleaned: dict[str, list[str]] = {}
    for payload, path, inf_sha, blob, cls in conn.execute(
            "SELECT payload_sha256, path, inf_sha256, hwids, class FROM inf"
            " WHERE hwids != '[]'"):
        fids = fams_of.get(payload)
        if not fids:
            continue
        if inf_sha not in cleaned:
            cleaned[inf_sha] = specific(json.loads(blob))
        if not cleaned[inf_sha]:
            continue
        key = _inf_key(path, inf_sha)
        for fid in fids:
            carriers[key][fid].add(payload)
            fam_payloads[fid].add(payload)
            key_hwids[(fid, key)].update(cleaned[inf_sha])
            if (cls or "").lower() != "extension":
                for h in cleaned[inf_sha]:
                    base_of[hwid_base(h)].add(fid)

    cand: dict[str, dict[int, tuple[float, bool]]] = defaultdict(dict)
    for (fid, key), hs in key_hwids.items():
        cover = {f: len(p) / len(fam_payloads[f]) for f, p in carriers[key].items()}
        own = cover[fid] >= INF_RIDE_ALONG * max(cover.values())
        for h in hs:
            pc, po = cand[h].get(fid, (0.0, False))
            cand[h][fid] = (max(cover[fid], pc), own or po)

    support: dict[int, dict[str, float]] = defaultdict(dict)
    for h, fams in cand.items():
        owner = _anchor_owner(h)
        keep = [f for f in fams if names[f] == owner] if owner else []
        owned = [f for f, (_c, o) in fams.items() if o]
        based = base_of.get(hwid_base(h), set())
        if owned and not based & set(owned):
            # owned only through Extension INFs, which add to a device's
            # own driver: Intel's WAPI extension in every WAPI package binds
            # Intel Wi-Fi cards, and must not take them off Intel Wi-Fi
            owned += [f for f in fams if f in based and f not in owned]
        keep = keep or owned or list(fams)
        for f in keep:
            support[f][h] = round(fams[f][0], 3)
    return support


def _populate_hwids(conn) -> None:
    support = hwid_support(conn)
    for (fid,) in conn.execute("SELECT family_id FROM family").fetchall():
        conn.execute("UPDATE family SET hwids = ? WHERE family_id = ?",
                     (json.dumps(sorted(support.get(fid, ()))), fid))
    conn.commit()


def _inf_cross_check(conn, log) -> int:
    """An inf_sha256 appearing under two different families means a rule bug."""
    def allowed(a: str, b: str) -> bool:
        strip = lambda n: n.removesuffix(" (preinstall)")
        return (strip(a) == strip(b)) or frozenset((strip(a), strip(b))) in BUNDLE_OK

    n = 0
    for row in conn.execute("""
            SELECT i.inf_sha256, GROUP_CONCAT(DISTINCT f.name) AS fams
            FROM inf i
            JOIN artefact a ON a.sha256 = i.payload_sha256
            JOIN family f ON f.family_id = a.family_id
            GROUP BY i.inf_sha256 HAVING COUNT(DISTINCT a.family_id) > 1"""):
        names = row["fams"].split(",")
        if all(allowed(a, b) for i, a in enumerate(names) for b in names[i + 1:]):
            continue
        log(f"  INF CONFLICT {row['inf_sha256'][:12]} spans: {row['fams']}")
        n += 1
    return n
