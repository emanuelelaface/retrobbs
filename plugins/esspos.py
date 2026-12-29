"""ESS Public Operations Screen for RetroBBS. Only reads the public POS page.

Field names and calculations adapted from ESS WebSites/pos/dashboard.json.
Copyright (c) 2019 European Spallation Source ERIC, Lund, Sweden.
See LICENSE-ESS.txt for the MIT notice.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from functools import lru_cache
from html import escape
from http.client import HTTPException
from io import BytesIO
import json
import logging
import math
import re
import select
import textwrap
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo("Europe/Stockholm")
except (ImportError, KeyError):
    LOCAL = timezone.utc

LOG = logging.getLogger(__name__)
ORIGIN = "https://pos.ess.eu"
PAGE = "/data/api/v3/page/pos"
HEALTH = "/data/-/gwhealth/NSO:Ops:SID"
IMAGE = 'PBI-IMG01:Ctrl-AMC-210:ImgArrayData.{"dec":{"n":30}}'
OPS = "NSO:Ops:Msg"
PERMIT = "FBIS::beam_permit_ok"
REQUEST = "TD-M:Ctrl-SCE-1:SwBInhibit-Sel"
MODE = "TD-M:Ctrl-SCE-1:BMod-Sel"
DEST = "TD-M:Ctrl-SCE-1:BDest-Sel"
PSS_MODE = "AccPSS::PSSMode"
PSS = "FEB-010Row:CnPw-U-007:Actuators-On"
SHC = "CrS-SHC::OpMode_AutoBeam"
CRYO45 = "CrS-CDS:SC-FSM-145:CryoReady"
CRYO2 = "CrS-CDS:SC-FSM-145:CryoOK"
RATE = "NSO-BProd::BFreqMeas"
RF = "TD-M:Ctrl-SCE-1:NepEvtRfStFreqIdeal-I"
SOURCE = "TD-M:Ctrl-SCE-1:NepEvtIonMagStFreqIdeal-I"
MW = "ISrc-CS:ISS-Magtr-01:Mw-S"
MW_POWER = "ISrc-010:EMR-RFPM-010:WFPowerW.[100:1:100]"
MW_UNITS = "ISrc-CS:ISS-Magtr-01:ForwdPwr-R"
HV = "ISrc-CS:ISS-HVPS-01:Pwr-R"
VOLTS = "ISrc-CS:ISS-HVPS-01:Vol-R"
DIPOLE = "BMS:PwrC-PSD-010:Status-R"

# Beam order, followed by the A2T and dump branches.
MONITORS = (
    ("ISrc BCM", "ISrc-010:PBI-BCM-001:FlatTopCurrentR"),
    ("LEBT FC", "LEBT-010:PBI-FC-001:STAT3-MeanValueR"),
    ("LEBT BCM", "LEBT-010:PBI-BCM-001:FlatTopCurrentR"),
    ("RFQ BCM", "RFQ-010:PBI-BCM-001:FlatTopCurrentR"),
    ("MEBT BCM1", "MEBT-010:PBI-BCM-001:FlatTopCurrentR"),
    ("MEBT FC", "MEBT-010:PBI-FC-001:STAT3-MeanValueR"),
    ("MEBT BCM2", "MEBT-010:PBI-BCM-002:FlatTopCurrentR"),
    ("DTL1 BCM", "DTL-010:PBI-BCM-001:FlatTopCurrentR"),
    ("DTL2 BCM", "DTL-020:PBI-BCM-001:FlatTopCurrentR"),
    ("DTL2 FC", "DTL-020:PBI-FC-001:STAT3-MeanValueR"),
    ("DTL3 BCM", "DTL-030:PBI-BCM-001:FlatTopCurrentR"),
    ("DTL4 BCM", "DTL-040:PBI-BCM-001:FlatTopCurrentR"),
    ("DTL4 FC", "DTL-040:PBI-FC-001:STAT3-MeanValueR"),
    ("DTL5 BCM", "DTL-050:PBI-BCM-001:FlatTopCurrentR"),
    ("MBL BCM", "MBL-010LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("HBL BCM", "HBL-010LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("HEBT1 BCM", "HEBT-010LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("HEBT2 BCM", "HEBT-160LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("A2T1 BCM", "A2T-010LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("A2T2 BCM", "A2T-130LWU:PBI-BCM-001:FlatTopCurrentR"),
    ("A2T3 BCM", "A2T-130LWU:PBI-BCM-021:FlatTopCurrentR"),
    ("DmpL1 BCM", "DmpL-010Drf:PBI-BCM-001:FlatTopCurrentR"),
    ("DmpL2 BCM", "DmpL-040Drf:PBI-BCM-001:FlatTopCurrentR"),
)
STOPS = (
    ("LEBT FC", "LEBT-010:PBI-FC-001:Position-R"),
    ("MEBT FC", "MEBT-010:PBI-FC-001:Position-R"),
    ("DTL 2 FC", "DTL-020:PBI-FC-001:Position-R"),
    ("DTL 4 FC", "DTL-040:PBI-FC-001:Position-R"),
    ("IBS 1", "PBI-IBS01:Ctrl-ECAT-100:Position"),
    ("IBS 2", "PBI-IBS02:Ctrl-ECAT-100:Position"),
)

# Beam destination -> (current monitor, pulse source, factor for W, displayed MeV).
# The POS power and energy widgets intentionally use separate tables here.
BEAMS = (
    ("ISrc BCM", None, 0, 0),
    ("LEBT FC", "ISrc-010", .075, .075),
    ("MEBT FC", "MEBT-010", 3.6, 3.6),
    ("DTL2 FC", "DTL-010", 39.1, 39.1),
    ("DTL4 FC", "ISrc-010", 73.8, 73.8),
    ("DTL5 BCM", "DTL-040", 89.9, 89.9),
    ("MBL BCM", "MBL-010LWU", 216, 361.5),
    ("DmpL2 BCM", "HEBT-010LWU", 856, 869),
)
PULSE = ":PBI-BCM-001:PulseWidthR"
FIELDS = (
    OPS, PERMIT, REQUEST, MODE, DEST, PSS_MODE, PSS, SHC, CRYO45, CRYO2,
    RATE, RF, SOURCE, MW, MW_POWER, MW_UNITS, HV, VOLTS, DIPOLE, IMAGE,
    "NSO-BProd::BeamPL-SP",
) + tuple(pv for _, pv in MONITORS + STOPS) + tuple(
    name + PULSE for name in ("ISrc-010", "LEBT-010", "MEBT-010", "DTL-010",
                             "DTL-040", "DTL-050", "MBL-010LWU", "HEBT-010LWU")
)
NETWORK_ERRORS = (OSError, HTTPException, ValueError, RecursionError)
NA = "--"


def setup():
    return "ESSPOS", []


def origin(value):
    base = value.strip().rstrip("/")
    parts = urlsplit(base)
    if (parts.scheme not in ("https", "http") or not parts.hostname
            or parts.username is not None or parts.path or parts.query or parts.fragment):
        raise ValueError("Invalid esspos_url")
    return base


def get(base, path, etag=None, png=False):
    headers = {"User-Agent": "RetroBBS-ESSPOS/1.0",
               "Accept": "image/png" if png else "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    bound = 4194304 if png else 1048576
    request = Request(base + path, headers=headers)
    try:
        with urlopen(request, timeout=4 if path != HEALTH else 2) as reply:
            data = reply.read(bound + 1)
            tag = reply.headers.get("ETag")
    except HTTPError as exc:
        exc.close()
        if exc.code == 304 and etag:
            return None, etag
        raise
    if len(data) > bound:
        raise ValueError("Oversize POS response")
    if png:
        return data, tag
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Expected POS object")
    return result, tag


def mapping(v):
    return v if isinstance(v, dict) else {}


def entry(data, name):
    item = mapping(data.get(name))
    if item.get("status", "connected") != "connected":
        return {}
    if mapping(item.get("alarm")).get("severity") == 3:
        return {}  # invalid EPICS reading
    return item


@dataclass(frozen=True)
class Snapshot:
    data: dict
    status: str
    checked: datetime


class Client:
    """One cache per installation. Never show an old result as a fresh reading."""

    def __init__(self, base):
        self.base = origin(base)
        self.lock = threading.Lock()
        self.etag = self.last = self.page = None
        self.next_check = self.retry_v3 = 0

    def _read(self):
        if time.monotonic() >= self.retry_v3:
            try:
                data, tag = get(self.base, PAGE, self.etag)
            except HTTPError as exc:
                if exc.code != 404:
                    raise
                self.retry_v3 = time.monotonic() + 300
            else:
                if data is not None:
                    self.page, self.etag = data, tag
                return self.page
        # Older public screens provide the same POS fields by name.
        query = ",".join(quote(name, safe=":") for name in FIELDS)
        return get(self.base, "/data/api/v2/pvget/" + query + "?slim=1")[0]

    def read(self, refresh=False):
        with self.lock:
            now = time.monotonic()
            if self.last and now < self.next_check - (4 if refresh else 0):
                return self.last
            try:
                page = self._read()
                data = {n: item for n in FIELDS if (item := entry(page, n))}
                if not any(item.get("value") is not None for item in data.values()):
                    status = "NO DATA"
                else:
                    try:
                        health = get(self.base, HEALTH)[0].get("gwstatus")
                    except NETWORK_ERRORS:
                        health = None
                    status = "GW OK" if health == "OK" else "OFFLINE" if health == "KO" else "GW ?"
                if status in ("NO DATA", "OFFLINE"):
                    data = {}
            except NETWORK_ERRORS as exc:
                LOG.info("ESS POS request failed (%s)", type(exc).__name__)
                status, data = "ERROR", {}
            self.last = Snapshot(data, status, datetime.now(LOCAL))
            self.next_check = time.monotonic() + 5
            return self.last

    def image(self, version):
        # Build the same URL as pos.datasources.js. Never follow a URL from a PV.
        path = "/data/api/v3/image/" + quote(IMAGE, safe=":") + "?v=" + quote(version, safe="")
        return get(self.base, path, png=True)[0]


@lru_cache(maxsize=8)
def client(base=ORIGIN):
    return Client(base)


def clean(text):
    # PETSCII has no general Unicode support. Keep control codes out of TML.
    text = text.replace("µ", "u").replace("μ", "u").replace("–", "-").replace("’", "'")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch if " " <= ch <= "~" else " " for ch in text).strip()


def number(v):
    if isinstance(v, list) and len(v) == 1:
        v = v[0]
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (ValueError, OverflowError):
        return None


def value(data, key):
    return entry(data, key).get("value")


def index(data, key):
    v = value(data, key)
    n = number(v.get("index") if isinstance(v, dict) else v)
    return int(n) if n is not None and n >= 0 and n.is_integer() else None


def label(data, key):
    v, i = value(data, key), index(data, key)
    if isinstance(v, dict):
        choices = v.get("choices")
        if not isinstance(choices, list) or i is None or i >= len(choices):
            return NA
        v = choices[i]
    if isinstance(v, (str, int, float)):
        return clean(str(v)[:160]) or NA
    return NA


def beam(data):
    dest = index(data, DEST)
    if dest is None or dest >= len(BEAMS):
        return None, None, None, None
    name, src, factor, energy = BEAMS[dest]
    current = number(value(data, dict(MONITORS)[name]))
    pulse = number(value(data, src + PULSE)) if src else 0
    freq = number(value(data, RATE))
    power = None
    if None not in (current, pulse, freq):
        power = number(factor * current * pulse * freq)
    return tuple(max(0, v) if v is not None else None for v in (power, current, pulse, energy))


def frame(data):
    if (index(data, DEST) or 0) <= 6:
        return None
    info = mapping(entry(data, IMAGE).get("image"))
    version = str(info.get("v", ""))
    if info.get("v") is not None and info.get("elements") == 1024**2 and re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", version):
        return version
    return None


def message(data):
    item = entry(data, OPS)
    text = item.get("value")
    if isinstance(text, list):
        text = bytes(x & 255 for x in text[:32768] if isinstance(x, int)).decode("utf8", "replace")
    if not isinstance(text, str):
        text = ""
    text = text[:32768].split("\0", 1)[0].replace(r"\r\n", "\n").replace(r"\n", "\n").strip()
    lines = []
    for line in text.splitlines():
        lines.extend(textwrap.wrap(clean(line), 37) or [""])
    stamp = number(mapping(item.get("timeStamp")).get("secondsPastEpoch"))
    date = NA
    if stamp:
        try:
            date = datetime.fromtimestamp(stamp, LOCAL).strftime("%d/%m/%Y %H:%M:%S %Z")
        except (ValueError, OSError, OverflowError):
            pass
    return date, lines or ["No operator message"]


def route(data):
    raw = value(data, DIPOLE)
    if isinstance(raw, (int, float)):
        return {0: "Dump", 1: "Target"}.get(raw, NA)
    name = label(data, DIPOLE).upper()
    if re.search(r"\bOFF\b", name):
        return "Dump"
    return "Target" if re.search(r"\bON\b", name) else NA


# Each rendered row uses at most 39 cells. Leave the last screen column free
# so RETURN does not wrap into the next line on a C64.
DIM, GOOD, BAD = "GREY3", "LTGREEN", "PINK"
WIDTH = 39
REFRESH = 10


def ink(text, color="WHITE", inverse=False):
    content = escape(text, quote=False)
    if inverse:
        content = "<RVSON>" + content + "<RVSOFF>"
    return "<" + color + ">" + content


def fit(text, width):
    return text if len(text) <= width else text[:width-1] + "."


def field(title, text, color="WHITE", width=18):
    # At least one blank between the label and the right-aligned value.
    size = width - len(title)
    return ink(title, DIM) + ink(fit(text, size-1).rjust(size), color if text != NA else DIM)


def pair(a, b):
    # Two stable right edges at columns 19 and 39 (one-based).
    return " " + field(*a) + "  " + field(*b)


def bar(title, note="", description=""):
    left = " " + title
    right = (description + "  ") if description else ""
    note = fit(note, WIDTH-len(left)-len(right)-1)
    gap = WIDTH-len(left)-len(right)-len(note)
    return ink(left, "CYAN") + " " * gap + ink(right, DIM) + ink(note, "WHITE" if right else DIM)


def fixed(v, decimals, units="", width=11):
    if v is None:
        return NA
    suffix = " " + units if units else ""
    # Match the POS widgets' JS toFixed rounding even at ties (e.g. 1.25).
    with localcontext() as ctx:
        ctx.rounding = ROUND_HALF_UP
        text = f"{Decimal(v):.{decimals}f}"
    if text.startswith("-") and float(text) == 0:
        text = text[1:]
    if len(text + suffix) > width:
        text = f"{v:.1e}"
    return text + suffix if len(text + suffix) <= width else NA


def measure(data, key, decimals, unit, source=None, width=11):
    units = mapping(entry(data, source or key).get("display")).get("units")
    if isinstance(units, str) and units.strip():
        unit = clean(units)
    return fixed(number(value(data, key)), decimals, unit, width)


def status_color(data, key):
    i = index(data, key)
    if i not in (0, 1):
        return DIM
    return GOOD if i == (0 if key == REQUEST else 1) else BAD


def heading(snap, auto):
    color = {"GW OK": GOOD, "GW ?": "YELLOW", "DEMO": "YELLOW"}.get(snap.status, BAD)
    hdr = (ink(" ESS ", "CYAN", True) + ink(" Public Operations Screen") +
           ink(snap.status.rjust(9), color))
    stamp = snap.checked.strftime("%d/%m/%Y %H:%M:%S %Z")
    right = f"Auto {REFRESH}s" if auto else "Manual"
    return [hdr, ink(" " + stamp.ljust(WIDTH-1-len(right)) + right, DIM), ""]


def keyboard(image_ok):
    # Always draw the same five labels, even if the camera has no current
    # frame. Highlight only the keycap when an image is available.
    def key(letter, title):
        color = GOOD if letter == "I" and image_ok else "CYAN"
        return ink(letter, color, True) + ink(" " + title)
    return (" " + key("B", "Line") + " " + key("M", "Msg") + "  " +
            key("I", "Image") + "  " + key("R", "Reload") + " " + key("Q", "Back"))


def image_notice(data, graphics):
    if not graphics:
        return "Image needs a graphics terminal"
    if not data:
        return "No image - POS data unavailable"
    destination = index(data, DEST)
    if destination is not None and destination <= 6:
        return "No image for " + fit(label(data, DEST), 22)
    return "No image from beam dump camera"


def main_rows(snap):
    d = snap.data
    power, current, pulse, energy = beam(d)
    mev = f"{energy:g} MeV" if energy is not None else NA
    watts = fixed(power, 2, "W", 12)

    def flag(title, key):
        text = label(d, key)
        if key == PSS:
            text = {"Permit granted": "Granted", "No permit": "No"}.get(text, text)
        return title, text, status_color(d, key)

    rows = [
        bar("BEAM", label(d, MODE), "Mode"),
        pair(("Dest.", label(d, DEST)), ("Pulse", fixed(pulse, 3, "ms"))),
        pair(("Avg pwr" if len(watts) <= 10 else "Power", watts), ("Rate", measure(d, RATE, 1, "Hz"))),
        pair(("Current", fixed(current, 1, "mA", 10)), ("RF", measure(d, RF, 1, "Hz"))),
        pair(("Energy", mev), ("Source", measure(d, SOURCE, 1, "Hz"))),
        "",
        bar("STATUS", label(d, PSS_MODE), "PSS mode"),
        pair(flag("GBP permit", PERMIT), flag("OP req.", REQUEST)),
        pair(flag("PSS ready", PSS), flag("SHC ready", SHC)),
        pair(flag("Cryo 4.5K", CRYO45), flag("Cryo 2K", CRYO2)),
        "",
        bar("ION SOURCE"),
        pair(flag("Magnetron", MW), flag("HV supply", HV)),
        pair(("Power", measure(d, MW_POWER, 0, "W", MW_UNITS)),
             ("Voltage", measure(d, VOLTS, 1, "kV", width=10))),
        "",
    ]
    date, lines = message(d)
    rows.append(bar("OPERATORS", date))
    if not d:
        reason = {"OFFLINE": "ESS gateway offline", "ERROR": "Cannot load POS data",
                  "NO DATA": "No valid readings"}.get(snap.status, "No data")
        lines = [reason, "Press R to retry or Q to go back."]
    for i in range(3):
        text = lines[i] if i < len(lines) else ""
        if i == 2 and len(lines) > 3:
            text = text[:34] + "..."
        rows.append(ink(" " + text, "WHITE" if d else BAD) if text else "")
    return rows


def line_rows(d):
    branch = route(d)
    rows = [bar("LINAC", "Current in mA / scale 80")]

    def channel(i):
        if i >= len(MONITORS):
            return ""
        title, key = MONITORS[i]
        n = number(value(d, key))
        n = max(0, n) if n is not None else None
        text = fixed(n, 1, width=6)
        level = 0 if not n else max(1, round(3 * min(n, 80) / 80))
        active = (i < 18 or (i < 21 and branch == "Target") or (i >= 21 and branch == "Dump"))
        color = "CYAN" if active else DIM
        # The same two columns as POS. Preserve a gap even for larger values.
        if len(text) > 4:
            return field(title, text)
        return (ink(title.ljust(9), DIM) + ink(text.rjust(5) + " ") +
                ink("=" * level, color) + ink("." * (3-level), "GREY2"))

    rows.extend(" " + channel(i) + "  " + channel(i + 12) for i in range(12))
    rows += ["", bar("POSITIONS", "FC / IBS")]
    for i in range(3):
        parts = []
        for title, key in (STOPS[i], STOPS[i+3]):
            pos = index(d, key)
            text = {0: "Offline", 1: "Extracted", 2: "Inserted", 3: "Moving"}.get(pos, label(d, key))
            color = {1: GOOD, 2: "YELLOW"}.get(pos, DIM)
            parts.append((title.replace("DTL ", "DTL"), text, color))
        rows.append(pair(*parts))
    rows.append(" " + field("Dipole route", branch, width=38))
    return rows


def render(snap, view="main", page=0, graphics=False, auto=True, notice="", height=25):
    rows = heading(snap, auto)
    pages = 1
    if view == "line":
        rows += line_rows(snap.data)
    elif view == "msg":
        date, lines = message(snap.data)
        pages = (len(lines) + 16) // 17
        start = min(page, pages - 1) * 17
        rows.append(bar("OPS", date))
        rows.extend(ink(" " + line) for line in lines[start:start+17])
        rows += [""] * (21 - len(rows))
        next_action = "Next" if start + 17 < len(lines) else "POS"
        rows.append(bar(f"{start//17+1}/{pages}", "Space " + next_action))
    else:
        rows += main_rows(snap)
    # Reserve the footer and a separate feedback row. Suppress one blank
    # on 23-row clients without moving the toolbar when the state changes.
    if height == 23:
        del rows[2]
    rows.append(ink(fit(notice, WIDTH).center(WIDTH), "YELLOW") if notice else "")
    rows.append(keyboard(graphics and frame(snap.data) is not None))
    return rows, pages


def plain(row):
    from html import unescape
    return unescape(re.sub(r"<[^>]*>", "", row))


# The ESS intensity ramp and the VIC-II colours that stand for its nine steps. In an
# ordinary Euclidean Colodore quantisation, the red peak can turn orange.
RAMP = ((0, 0, 0), (0, 0, 255), (0, 128, 255), (0, 255, 255), (0, 255, 0),
        (128, 255, 0), (255, 255, 0), (255, 128, 0), (255, 0, 0))
INKS = (0, 6, 14, 3, 5, 13, 7, 8, 2)


def hires_frame(img):
    """VIC-II colours of the heatmap for OmegaTerm's 280x184 viewer, 184 dots square.

    Find how far along the ramp each dot lies, then mix the two nearest inks with a
    fixed pattern. Unlike nine flat steps, this keeps the halo around the beam.
    """
    import numpy as np
    from PIL import Image
    ramp = np.array(RAMP, dtype=np.float32)
    dots = np.asarray(img.convert("RGB").resize((184, 184), getattr(Image, "Resampling", Image).BOX),
                      dtype=np.float32)
    level = np.zeros((184, 184), dtype=np.float32)
    best = np.full((184, 184), np.inf, dtype=np.float32)
    for i in range(8):
        step = ramp[i+1] - ramp[i]
        part = ((dots - ramp[i]) @ step / (step @ step)).clip(0, 1)
        error = ((dots - ramp[i] - part[:, :, None] * step) ** 2).sum(axis=2)
        nearer = error < best
        best[nearer], level[nearer] = error[nearer], i + part[nearer]
    # Leave the bottom 4 % black. It would turn camera noise into scattered dots.
    level = (level - .3).clip(0) * 8 / 7.7
    pattern = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
    level += (np.tile(pattern, (46, 46)) + .5) / 16
    screen = np.zeros((184, 280), dtype=np.uint8)
    screen[:, 48:232] = np.array(INKS, dtype=np.uint8)[level.astype(int).clip(0, 8)]
    return screen


def c64_frame(img):
    """Fit the square POS heatmap on a 320x200 display with double-width pixels.

    Preserve the colours of the server PNG without automatic contrast changes.
    Each 4x8 multicolour cell can use black plus three local palette entries.
    """
    import numpy as np
    from PIL import Image
    indices = np.array(INKS, dtype=np.uint8)
    rgb = np.array(RAMP, dtype=np.float32)
    screen = np.zeros((200, 160, 3), dtype=np.float32)
    # The widget is a square. 100 multicolour pixels correspond to 200 dots.
    screen[:, 30:130] = np.asarray(img.convert("RGB").resize((100, 200), getattr(Image, "Resampling", Image).BOX))
    cells = screen.reshape(25, 8, 40, 4, 3).transpose(0, 2, 1, 3, 4).reshape(1000, 32, 3)
    costs = ((cells[:, :, None, :] - rgb) ** 2).sum(axis=3)
    best = costs[:, :, 0]
    codes = np.zeros((1000, 32), dtype=np.uint8)
    attrs = []
    for code in (1, 2, 3):
        # Add the colour that reduces the most error across this cell.
        gain = np.maximum(0, best[:, :, None] - costs).sum(axis=1)
        color = gain.argmax(axis=1).astype(np.uint8)
        attrs.append(indices[color])
        error = costs[np.arange(1000), :, color]
        codes[error < best] = code
        best = np.minimum(best, error)
    bits = codes.reshape(8000, 4)
    bitmap = (bits[:, 0] << 6) | (bits[:, 1] << 4) | (bits[:, 2] << 2) | bits[:, 3]
    screen_ram = (attrs[0] << 4) | attrs[1]
    return bitmap.tobytes(), screen_ram.tobytes(), attrs[2].tobytes()


def show_image(conn, blob):
    # Import graphics dependencies only when requested. Text is independent.
    from PIL import Image
    from common.imgcvt.types import cropmodes, gfxmodes
    try:
        from plugins._mucencode import paint
        from plugins.mucsufli import supports_muc, transfer
        hires = supports_muc(conn)
    except ImportError:
        hires = False  # ESS POS also runs without the Hi-Res Images plugin
    with Image.open(BytesIO(blob), formats=["PNG"]) as img:
        if max(img.size) > 2048 or min(img.size) < 1:
            return False
        img.load()
        if hires:
            conn.Sendallbin(transfer(paint(hires_frame(img))))
            return True
        if conn.mode == "PET64" and conn.T56KVer > 0 and conn.encoder.txt_geo == (40, 25):
            planes = c64_frame(img)
            stream = conn.encoder.get_bitmap_stream(planes, [0, 0], bytes(1),
                                                    gfxmodes.C64MULTI, 25, True)
            if not stream:
                return False
            conn.Sendallbin(stream)
            return True
        from common.filetools import SendBitmap
        mode = gfxmodes.C64MULTI if "PET64" in conn.mode else conn.encoder.def_gfxmode
        return SendBitmap(conn, img, gfxmode=mode, cropmode=cropmodes.FIT) is not False


class Terminal:
    def __init__(self, conn):
        self.conn = conn
        self.enc = conn.encoder
        self.cols, self.height = self.enc.txt_geo
        self.turbo = conn.T56KVer > 0
        self.mono = self.enc.tml_mono
        self.at = self.supports(0xb0)
        self.cursor = self.supports(0xb2) or "CURSOR" in self.mono
        self.graphics = bool(self.enc.gfxmodes) and (not self.turbo or self.supports(0x81))
        if self.turbo and conn.mode == "PET64" and self.graphics:
            self.graphics = self.supports(0x82) and self.supports(0x92)
        self.auto = callable(getattr(conn.socket, "fileno", None))
        self.old = []
        self.small = self.cols < 40 or self.height < 23

    def supports(self, command):
        return self.turbo and self.conn.QueryFeature(command) < 128

    def reset(self, leaving=False):
        if not self.conn.connected:
            return
        tags = "<SETOUTPUT>" if self.turbo else ""
        if self.supports(0xb3):
            tags += '<SPLIT row=0 mode="_C.mode">'
        if self.supports(0xb5):
            tags += f"<WINDOW top=0 bottom={self.height-1}>"
        if self.turbo or "TEXT" in self.mono:
            style = getattr(self.conn, "style", None) if leaving else None
            border, bg = getattr(style, "BoColor", 0), getattr(style, "BgColor", 0)
            tags += f"<TEXT page=0 border={border} background={bg}>"
        tags += "<RVSOFF><LOWER><WHITE><CLR>"
        if self.cursor:
            tags += "<CURSOR>" if leaving else "<CURSOR enable=False>"
        self.conn.SendTML(tags)
        self.old = []

    def draw(self, rows):
        if rows == self.old:
            return
        if self.old and self.at:
            changes = []
            for y in range(max(len(rows), len(self.old))):
                old = self.old[y] if y < len(self.old) else ""
                row = rows[y] if y < len(rows) else ""
                if old != row:
                    pad = " " * max(0, len(plain(old)) - len(plain(row)))
                    changes.append(f"<AT x=0 y={y}>" + row + pad)
            if changes:
                self.conn.SendTML("".join(changes))
        else:
            self.conn.SendTML("<CLR>" + "<BR>".join(rows))
        self.old = rows

    def key(self, seconds):
        if self.auto:
            try:
                if not select.select([self.conn.socket], [], [], max(0, seconds))[0]:
                    return "timer"
            except (OSError, ValueError):
                return "quit"
        packet = self.conn.Receive(1)
        if not packet:
            self.conn.connected = False
            return "quit"
        raw = packet.decode("latin1")
        if raw in (self.enc.back, "\x1b", "\x03"):
            return "quit"
        if raw in (" ", self.enc.nl, "\r"):
            return "next"
        # Match only POS shortcuts on the wire. PET terminals can set bit 7
        # on either case. Decoding first can turn e.g. $F1 into a control.
        code = packet[0]
        if self.conn.mode.startswith("PET"):
            code &= 0x7f
        if code in b"BbMmIiRrQq":
            return chr(code).lower()
        return self.enc.decode(raw).lower()

    def compact(self, snap, view, page, notice):
        """Plain text pagination for narrow terminals."""
        width, size = max(10, self.cols-1), max(1, self.height-3)
        if view == "msg":
            stamp, lines = message(snap.data)
            content = [stamp] + lines
        else:
            rows = render(snap, view, graphics=self.graphics, auto=self.auto)[0]
            content = [plain(row) for row in rows[1:-2] if row]
        lines = []
        for line in content:
            line = re.sub(r"-{3,}", " ", line)
            lines.extend(textwrap.wrap(" ".join(line.split()), width) or [""])
        pages = max(1, (len(lines) + size - 1) // size)
        page = min(page, pages - 1)
        caption = f"POS {snap.status} {page+1}/{pages}"
        nav = "SPC B M I Image R Q" if width >= 19 else "B M I Image R Q"
        body = [ink(s) for s in lines[page*size:(page+1)*size]]
        body += [""] * (size - len(body))
        return ([ink(caption[:width], "CYAN")] + body +
                [ink(fit(notice, width), "YELLOW"), ink(nav[:width], "CYAN")], pages)

    def run(self, source):
        self.reset()
        self.conn.SendTML("<CYAN>ESS POS<BR><WHITE>Loading...")
        view, page, notice = "main", 0, ""
        snap = source.read()
        notice_until = 0
        idle = getattr(self.conn.bbs, "TOut", 300) or 300
        end, next_read = time.monotonic() + idle, time.monotonic() + REFRESH
        while self.conn.connected:
            if self.small:
                rows, pages = self.compact(snap, view, page, notice)
            else:
                rows, pages = render(snap, view, page, self.graphics, self.auto, notice, self.height)
            page = min(page, pages - 1)
            self.draw(rows)
            key = self.key(min(next_read, end) - time.monotonic())
            now = time.monotonic()
            if key in ("q", "quit") or now >= end:
                return
            if key != "timer" or now >= notice_until:
                notice = ""
            if key != "timer":
                end = now + idle
            if key in ("r", "timer"):
                previous = snap
                snap = source.read(refresh=key == "r")
                if (snap.status != previous.status or frame(snap.data) != frame(previous.data)
                        or index(snap.data, DEST) != index(previous.data, DEST)):
                    notice = ""
                next_read = time.monotonic() + REFRESH
                if not snap.data:
                    view, page = "main", 0
            elif key in ("b", "m") and snap.data:
                requested = "line" if key == "b" else "msg"
                view, page = ("main" if view == requested else requested), 0
            elif key == "next":
                if page + 1 < pages:
                    page += 1
                else:
                    view, page = "main", 0
            elif key == "i":
                version = frame(snap.data)
                if not version or not self.graphics:
                    notice = image_notice(snap.data, self.graphics)
                    notice_until = now + 3
                    continue
                self.conn.SendTML("<CLR><CYAN>Beam dump<BR><WHITE>Receiving picture...<BR>SPACE to return")
                try:
                    if show_image(self.conn, source.image(version)):
                        if self.key(idle) in ("timer", "quit", "q"):
                            return
                        end = time.monotonic() + idle
                    else:
                        notice = "Image unavailable"
                except Exception as exc:
                    LOG.info("ESS POS image failed (%s)", type(exc).__name__)
                    notice = "Image unavailable"
                notice_until = time.monotonic() + 3
                self.reset()


def plugFunction(conn):
    opts = conn.bbs.PlugOptions
    try:
        source = client(opts.get("esspos_url", ORIGIN))
    except ValueError:
        conn.SendTML("<BR><RED>Invalid esspos_url<PAUSE n=2>")
        return False
    terminal = Terminal(conn)
    try:
        terminal.run(source)
    finally:
        terminal.reset(leaving=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Check the public ESS POS feed from the BBS server")
    parser.add_argument("--url", default=ORIGIN)
    parser.add_argument("--line", action="store_true")
    args = parser.parse_args()
    result = client(args.url).read()
    for row in render(result, "line" if args.line else "main", auto=False)[0][:-1]:
        print(plain(row))
    print("POS fields available:", len(result.data), "/", len(FIELDS))
    raise SystemExit(0 if result.data else 1)
