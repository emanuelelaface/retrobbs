"""Offline POS tests. Synthetic PVs are used only here, never by the plugin."""
from datetime import datetime
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from plugins import esspos as p


def sample(dest=7):
    d = {k: {"status": "connected", "value": 0.0, "alarm": {"severity": 0}} for k in p.FIELDS}

    def enum(key, i, *choices):
        d[key]["value"] = {"index": i, "choices": choices and list(choices)}

    enum(p.DEST, dest, "Isrc", "LebtFc", "MebtFc", "Dtl2Fc", "Dtl4Fc", "SpkIbs", "MblIbs", "BeamDump", "Target")
    enum(p.MODE, 2, "NoBeam", "Conditioning", "Probe")
    enum(p.PSS_MODE, 4, "Alarm", "Open Access", "Search", "Transition", "Beam ON")
    enum(p.PERMIT, 1, "NOK", "OK")
    enum(p.REQUEST, 0, "Pass", "Inhibit")
    enum(p.PSS, 1, "No permit", "Permit granted")
    for key in (p.SHC, p.CRYO2, p.CRYO45):
        enum(key, 1, "False", "True")
    enum(p.MW, 1, "Stop MW", "Start MW")
    enum(p.HV, 1, "OFF", "ON")
    enum(p.DIPOLE, 0, "OFF", "ON")
    for key in (p.RATE, p.RF, p.SOURCE):
        d[key].update(value=14.0, display={"units": "Hz"})
    d[p.VOLTS].update(value=74.23, display={"units": "kV"})
    d[p.MW_POWER]["value"] = [632.1]
    d[p.MW_UNITS]["display"] = {"units": "W"}
    for i, (name, key) in enumerate(p.MONITORS):
        d[key]["value"] = 0 if "FC" in name or name.startswith("A2T") else 45.6 - i * .5
    for _, key in p.STOPS:
        enum(key, 1, "Disconnected", "Extracted", "Inserted", "Moving")
    for key in d:
        if key.endswith(p.PULSE):
            d[key]["value"] = .005
    d[p.IMAGE].update(value=None, image={"elements": 1024**2, "v": "1700000000.123"})
    d[p.OPS].update(value=list(b"Demo run - synthetic readings.\nBeam diagnostics in progress."),
                    timeStamp={"secondsPastEpoch": 1798120561})
    return d


def demo(dest=7):
    return p.Snapshot(sample(dest), "DEMO", datetime(2026, 12, 24, 16, 24, 10, tzinfo=p.LOCAL))


class DataTests(unittest.TestCase):
    def test_registration(self):
        self.assertEqual(p.setup(), ("ESSPOS", []))
        self.assertEqual(len(set(p.FIELDS)), 58)
        self.assertEqual(len(p.MONITORS), 23)
        self.assertEqual(len(p.STOPS), 6)

    def test_all_destinations(self):
        for i, (ci, si, factor, display) in enumerate([
            (0, None, 0, 0), (1, "ISrc-010", .075, .075),
            (5, "MEBT-010", 3.6, 3.6), (9, "DTL-010", 39.1, 39.1),
            (12, "ISrc-010", 73.8, 73.8), (13, "DTL-040", 89.9, 89.9),
            (14, "MBL-010LWU", 216, 361.5), (22, "HEBT-010LWU", 856, 869)
        ]):
            d = sample(i)
            d[p.MONITORS[ci][1]]["value"] = 3.0
            if si:
                d[si + ":PBI-BCM-001:PulseWidthR"]["value"] = .125
            pulse = .125 if si else 0
            self.assertEqual(p.beam(d), (factor*3*pulse*14, 3, pulse, display))
        self.assertEqual(p.label(sample(8), p.DEST), "Target")
        self.assertEqual(p.beam(sample(8)), (None,)*4)

    def test_invalid_or_missing(self):
        d = sample()
        d[p.MONITORS[-1][1]]["value"] = -1
        self.assertEqual(p.beam(d)[:2], (0, 0))
        for st in ("unavailable", "waiting_first_value", "no_value", "not_allowed"):
            d[p.RATE]["status"] = st
            self.assertIsNone(p.beam(d)[0])
        for bad in (None, [None], float("nan"), "NaN", "inf", {}, True):
            self.assertIsNone(p.number(bad))
        d[p.PERMIT]["alarm"]["severity"] = 3
        self.assertEqual(p.label(d, p.PERMIT), "--")
        d[p.DEST]["value"]["index"] = -1
        self.assertEqual(p.label(d, p.DEST), "--")

    def test_colors_and_units(self):
        d = sample()
        self.assertEqual(p.status_color(d, p.REQUEST), p.GOOD)
        d[p.REQUEST]["value"]["index"] = 1
        self.assertEqual(p.status_color(d, p.REQUEST), p.BAD)
        self.assertEqual(p.status_color(d, p.PERMIT), p.GOOD)
        self.assertEqual(p.measure(d, p.MW_POWER, 0, "?", p.MW_UNITS), "632 W")
        self.assertEqual(p.measure(d, p.VOLTS, 1, "?"), "74.2 kV")
        self.assertEqual(p.fixed(-0.00057, 0, "W"), "0 W")
        self.assertEqual(p.fixed(1.25, 1, "mA"), "1.3 mA")

    def test_message(self):
        d = sample()
        msg = "Città\\r\\n<CLR> & <PAUSE n=20>\x1b\0ignored"
        d[p.OPS]["value"] = [b if b < 128 else b-256 for b in msg.encode("utf8")]
        stamp, lines = p.message(d)
        self.assertIn("24/12/2026", stamp)
        self.assertEqual(lines, ["Citta", "<CLR> & <PAUSE n=20>"])
        safe = p.ink(lines[1])
        self.assertNotIn("<PAUSE", safe)
        self.assertEqual(p.plain(safe), lines[1])
        d[p.OPS]["value"] = "One\\nTwo"
        self.assertEqual(p.message(d)[1], ["One", "Two"])

    def test_branch_and_image(self):
        d = sample()
        self.assertEqual(p.route(d), "Dump")
        for value, result in [(1, "Target"), ("ON", "Target"), (0, "Dump"), ("unknown", "--")]:
            d[p.DIPOLE]["value"] = value
            self.assertEqual(p.route(d), result)
        self.assertIsNone(p.frame(sample(6)))
        self.assertEqual(p.frame(d), "1700000000.123")
        d[p.IMAGE]["image"]["elements"] = 1
        self.assertIsNone(p.frame(d))
        d[p.IMAGE]["image"].update(elements=1024**2, v="../bad")
        self.assertIsNone(p.frame(d))

    def test_c64_colors(self):
        try:
            from PIL import Image
            import numpy  # C64 image dependency
        except ImportError:
            self.skipTest("C64 bitmap dependencies unavailable")
        for color, expected in [("#ff0000", 2), ("#0000ff", 6), ("#ffff00", 7)]:
            with Image.new("RGB", (512, 512), color) as picture:
                bitmap, screen, ram = p.c64_frame(picture)
            self.assertEqual((len(bitmap), len(screen), len(ram)), (8000, 1000, 1000))
            self.assertEqual(bitmap[0], 0)  # black side panel
            center = 12*40+20
            self.assertEqual(bitmap[center*8], 0x55)
            self.assertEqual(screen[center] >> 4, expected)

    def test_hires_colors(self):
        try:
            import numpy as np
            from PIL import Image
        except ImportError:
            self.skipTest("Hi-res dependencies unavailable")
        for color, inks in [("#ff0000", {2}), ("#0000ff", {0, 6}), ("#000000", {0}), ("#000008", {0}),
                            ("#ffff00", {13, 7}), ("#0040ff", {6, 14})]:
            with Image.new("RGB", (1024, 1024), color) as picture:
                dots = p.hires_frame(picture)
            self.assertEqual(dots.shape, (184, 280))
            self.assertEqual(set(dots[:, 48:232].ravel()), inks, color)
            self.assertFalse(dots[:, :48].any() or dots[:, 232:].any())
        # Brighter means further along the ramp, all the way from black to red.
        ramp = np.array([np.interp(np.linspace(0, 8, 1024), range(9), c) for c in zip(*p.RAMP)]).T
        dots = p.hires_frame(Image.fromarray(np.tile(ramp.round().astype(np.uint8), (1024, 1, 1))))
        steps = np.array([p.INKS.index(ink) for ink in dots[:, 48:232].ravel()]).reshape(184, 184)
        means = steps.reshape(46, 4, 46, 4).mean(axis=(0, 1, 3))
        self.assertTrue((np.diff(means) >= 0).all())
        np.testing.assert_allclose(means, (np.linspace(.09, 7.91, 46) - .3).clip(0) * 8 / 7.7, atol=.1)

    def test_picture_format(self):
        try:
            from io import BytesIO
            from PIL import Image
            from common.imgcvt.types import gfxmodes
            from test_muc_photos import Session, pixel
        except ImportError:
            self.skipTest("Picture dependencies unavailable")
        blob = BytesIO()
        Image.new("RGB", (1024, 1024), "red").save(blob, "PNG")
        conn = Session(b"")
        self.assertTrue(p.show_image(conn, blob.getvalue()))
        packet, = conn.binary
        self.assertEqual((packet[:6], len(packet)), (bytes.fromhex("ff 93 01 00 3e 7a"), 31301))
        for field in (0, 1):
            self.assertEqual([pixel(packet[6:-1], x, 90, field) for x in (0, 47, 48, 140, 231, 232)],
                             [0, 0, 2, 2, 2, 0])
        # The multicolour bitmap for other C64 terminals, or without Hi-Res Images on the BBS.
        for options, modules in ({"muc": False}, {}), ({}, {"plugins.mucsufli": None}):
            conn = Session(b"", **options)
            conn.encoder.get_bitmap_stream = Mock(return_value=b"bitmap")
            with patch.dict("sys.modules", modules):
                self.assertTrue(p.show_image(conn, blob.getvalue()))
            self.assertEqual(conn.binary, [b"bitmap"])
            self.assertEqual(conn.encoder.get_bitmap_stream.call_args.args[3], gfxmodes.C64MULTI)

    def test_invalid_reply(self):
        for reply in ({}, {"x": 1}, {p.PSS: {"status": "unavailable", "value": 2}}):
            with patch.object(p, "get", return_value=(reply, None)):
                result = p.Client(p.ORIGIN).read()
            self.assertEqual((result.status, result.data), ("NO DATA", {}))

    def test_session_sharing(self):
        from concurrent.futures import ThreadPoolExecutor
        source = p.Client(p.ORIGIN)
        with patch.object(p, "get", side_effect=[(sample(), None), ({"gwstatus": "OK"}, None)]) as get:
            with ThreadPoolExecutor(5) as pool:
                results = list(pool.map(lambda _: source.read(), range(5)))
        self.assertTrue(all(result is results[0] for result in results))
        self.assertEqual(get.call_count, 2)

    def test_all_views_fit(self):
        for dest in range(9):
            snap = demo(dest)
            snap.data[p.OPS]["value"] = "line<CLR>\n" * 24
            snap.data[p.MODE]["value"] = "LongPulseVerification"
            for view in ("main", "msg", "line"):
                for h in (23, 24, 25):
                    rows, count = p.render(snap, view, 0, True, True, height=h)
                    self.assertLessEqual(len(rows), h)
                    self.assertLessEqual(max(len(p.plain(s)) for s in rows), 39)
                    self.assertNotIn("<CLR>", "".join(rows))
                    if view == "msg":
                        self.assertEqual(count, 2)
                    if view == "main":
                        self.assertEqual(" Image" in "".join(rows), dest > 6)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        srv = self.server
        srv.paths.append(self.path)
        code, result = 200, sample()
        if self.path == p.HEALTH:
            result = {"gwstatus": srv.health}
        elif self.path == p.PAGE:
            code = srv.code
            if code == 200 and self.headers.get("If-None-Match") == '"test"':
                code = 304
        elif self.path.startswith("/data/api/v3/image/"):
            result = b"PNG-TEST"
        elif not self.path.startswith("/data/api/v2/pvget/"):
            code = 404
        self.send_response(code)
        if code == 200:
            self.send_header("ETag", '"test"')
        self.end_headers()
        if code == 200:
            self.wfile.write(result if isinstance(result, bytes) else json.dumps(result).encode())

    def log_message(self, *args):
        pass


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join()

    def setUp(self):
        self.srv.paths, self.srv.code, self.srv.health = [], 200, "OK"
        self.feed = p.Client("http://127.0.0.1:%s/" % self.srv.server_port)

    def test_cache_gateway_and_recovery(self):
        first = self.feed.read()
        self.assertEqual(first.status, "GW OK")
        self.assertIs(self.feed.read(), first)
        self.assertEqual(self.srv.paths, [p.PAGE, p.HEALTH])
        self.feed.next_check = 0
        self.srv.health = "KO"
        second = self.feed.read()
        self.assertEqual((second.status, second.data), ("OFFLINE", {}))
        self.feed.next_check = 0
        self.srv.health = "?"
        self.assertEqual(self.feed.read().status, "GW ?")
        self.feed.next_check = 0
        self.srv.code = 500
        self.assertEqual(self.feed.read().data, {})
        self.feed.next_check = 0
        self.srv.code, self.srv.health = 200, "OK"
        self.assertEqual(self.feed.read().data, first.data)

    def test_old_server(self):
        self.srv.code = 404
        self.assertEqual(self.feed.read().status, "GW OK")
        path = self.srv.paths[1]
        self.assertTrue(path.startswith("/data/api/v2/pvget/"))
        self.assertTrue(path.endswith("?slim=1"))
        self.assertEqual(path.count(","), 57)

    def test_no_retry_on_denial(self):
        self.srv.code = 403
        self.assertEqual(self.feed.read().status, "ERROR")
        self.assertEqual(self.srv.paths, [p.PAGE])

    def test_camera_path(self):
        self.assertEqual(self.feed.image("29.12"), b"PNG-TEST")
        self.assertIn("/api/v3/image/PBI-IMG01:Ctrl-AMC-210:ImgArrayData.%7B", self.srv.paths[0])
        self.assertTrue(self.srv.paths[0].endswith("?v=29.12"))


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = socket.socketpair()
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.buf = []
        self.conn = SimpleNamespace(encoder=SimpleNamespace(
            back="_", nl="\r", txt_geo=(40, 25), gfxmodes=[1], decode=str.swapcase, tml_mono={}),
            mode="PET64", connected=True, socket=self.a, bbs=SimpleNamespace(TOut=3, PlugOptions={}), T56KVer=.5,
            QueryFeature=lambda cmd: 1, Receive=self.a.recv, SendTML=self.buf.append)
        self.feed = Mock()
        self.feed.read.return_value = demo()

    def run_keys(self, keys):
        self.b.sendall(keys)
        with patch.object(p, "client", return_value=self.feed):
            p.plugFunction(self.conn)
        return "".join(self.buf)

    def test_interaction(self):
        text = self.run_keys(b"B M RQe")
        self.assertIn("LINAC", text)
        self.assertIn("1/1", text)
        self.assertIn("<AT ", text)
        self.assertEqual(self.feed.read.call_count, 2)
        self.assertTrue(text.endswith("<CURSOR>"))
        self.assertEqual(self.a.recv(1), b"e")

    def test_clock_tick(self):
        with patch.object(p.select, "select", side_effect=[([], [], []), ([self.a], [], [])]):
            self.run_keys(b"_")
        self.assertEqual(self.feed.read.call_count, 2)

    def test_picture(self):
        with patch.object(p, "show_image", return_value=True) as image:
            self.run_keys(b"I Q")
        image.assert_called_once_with(self.conn, self.feed.image.return_value)
        self.feed.image.assert_called_once_with("1700000000.123")

    def test_no_frame(self):
        self.feed.read.return_value = demo(0)
        self.assertIn("No image", self.run_keys(b"IQ"))
        self.feed.image.assert_not_called()

    def test_small(self):
        self.conn.encoder.txt_geo = (22, 23)
        self.conn.T56KVer = 0
        self.assertIn("POS DEMO", self.run_keys(b" B Q"))

    def test_eof(self):
        self.b.close()
        with patch.object(p, "client", return_value=self.feed):
            p.plugFunction(self.conn)
        self.assertFalse(self.conn.connected)


if __name__ == "__main__":
    unittest.main()
