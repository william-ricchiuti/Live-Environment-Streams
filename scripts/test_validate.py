#!/usr/bin/env python3
"""
Offline tests for validate.py against local mock servers (no internet needed).

    python scripts/test_validate.py
"""

import http.server
import socket
import shutil
import socketserver
import ssl
import subprocess
import tempfile
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import validate  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"x" * 200 + b"\xff\xd9"
REGIONAL = {"ID", "TH"}
T = 1  # probe timeout in seconds (retry uses 2)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path
        if p == "/good.m3u8":
            self._send(200, b"#EXTM3U\n#EXT-X-VERSION:3\n", "application/vnd.apple.mpegurl")
        elif p == "/html.m3u8":
            self._send(200, b"<html>blocked</html>", "text/html")
        elif p == "/missing.m3u8":
            self._send(404)
        elif p == "/nocontent.m3u8":  # what Iowa DOT's server sends for an offline camera
            self.send_response(204)
            self.end_headers()
        elif p.startswith("/slow"):  # accepts, never answers
            time.sleep(10)
        elif p in ("/healthy.mjpg", "/silent.mjpg"):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            self.wfile.flush()
            try:
                if p == "/silent.mjpg":
                    time.sleep(10)  # headers, then nothing
                    return
                for _ in range(100):  # endless for the probe's purposes
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n")
                    self.wfile.flush()
                    time.sleep(0.2)
            except OSError:
                pass
        elif p == "/moved_dead.m3u8":
            self.send_response(302)
            self.send_header("Location", closed_port_url())
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif p == "/second_try.m3u8":  # 503 once, then fine
            Handler.tries = getattr(Handler, "tries", 0) + 1
            self._send(200, b"#EXTM3U\n") if Handler.tries > 1 else self._send(503)
        elif p == "/drip.mjpg":  # a header that never ends
            try:
                self.wfile.write(b"HTTP/1.1 200 OK\r\nX-A: ")
                for _ in range(60):
                    self.wfile.write(b"a")
                    time.sleep(0.25)
            except OSError:
                pass
        elif p == "/clip.mp4":
            self._send(200, b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 4000, "video/mp4")
        elif p == "/notmp4.mp4":
            self._send(200, b"<html>nope</html>" * 10, "text/html")
        else:
            self._send(404)


class Garbage(socketserver.BaseRequestHandler):
    """Accepts a connection and replies with bytes that are not HTTP (curl prints 000)."""

    def handle(self):
        try:
            self.request.recv(4096)
            self.request.sendall(b"\x15\x03\x01\x00\x02\x02\x28 not http at all\r\n\r\n")
        except OSError:
            pass


class Empty(socketserver.BaseRequestHandler):
    """Accepts a connection and closes it without a reply."""

    def handle(self):
        try:
            self.request.recv(4096)
        except OSError:
            pass


def start(server_cls, handler):
    srv = server_cls(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def start_self_signed_tls():
    """HTTPS copy of the mock server with a self-signed certificate, or None without openssl."""
    if not shutil.which("openssl"):
        return None, None, None
    tmp = tempfile.TemporaryDirectory()
    cert, key = f"{tmp.name}/cert.pem", f"{tmp.name}/key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-keyout", key, "-out", cert],
                   check=True, capture_output=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"https://127.0.0.1:{srv.server_address[1]}", tmp


def closed_port_url():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}/x"


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = []
        for server_cls, handler, attr in (
            (http.server.ThreadingHTTPServer, Handler, "http"),
            (socketserver.ThreadingTCPServer, Garbage, "garbage"),
            (socketserver.ThreadingTCPServer, Empty, "empty"),
        ):
            srv, base = start(server_cls, handler)
            cls.servers.append(srv)
            setattr(cls, attr, base)
        tls, cls.tls_base, cls._tmp = start_self_signed_tls()
        if tls:
            cls.servers.append(tls)

    @classmethod
    def tearDownClass(cls):
        for srv in cls.servers:
            srv.shutdown()

    def check(self, url_type, url, country, want, detail_has=None, max_seconds=None):
        props = {"url_type": url_type, "url": url, "country_code": country}
        t0 = time.monotonic()
        outcome, detail = validate.probe(props, T, REGIONAL)
        took = time.monotonic() - t0
        self.assertEqual(outcome, want, f"{url} -> {outcome} ({detail})")
        if detail_has:
            self.assertIn(detail_has, detail)
        if max_seconds is not None:
            self.assertLess(took, max_seconds, f"{url} took {took:.1f}s")
        return detail

    # HLS
    def test_hls_good(self):
        self.check("hls", self.http + "/good.m3u8", "US", "ok")

    def test_hls_html_body_fails(self):
        self.check("hls", self.http + "/html.m3u8", "US", "failed", "not an HLS playlist")

    def test_hls_404_fails_even_when_regional(self):
        self.check("hls", self.http + "/missing.m3u8", "TH", "failed", "HTTP 404")

    def test_hls_204_empty_fails(self):
        self.check("hls", self.http + "/nocontent.m3u8", "US", "failed", "HTTP 204 with empty body")

    def test_hls_timeout_us(self):
        self.check("hls", self.http + "/slow1.m3u8", "US", "timeout")

    def test_hls_timeout_regional(self):
        self.check("hls", self.http + "/slow2.m3u8", "ID", "unreachable_from_runner")

    def test_hls_http000_garbage_regional(self):
        d = self.check("hls", self.garbage + "/x.m3u8", "TH", "unreachable_from_runner")
        self.assertIn("no HTTP response", d)

    def test_hls_http000_empty_reply_regional(self):
        self.check("hls", self.empty + "/x.m3u8", "TH", "unreachable_from_runner")

    def test_hls_http000_refused_regional(self):
        self.check("hls", closed_port_url(), "TH", "unreachable_from_runner")

    def test_hls_http000_garbage_us(self):
        self.check("hls", self.garbage + "/x.m3u8", "US", "unreachable", "no HTTP response")

    def test_redirect_to_dead_host_is_not_a_server_answer(self):
        for url_type in ("hls", "mjpeg"):
            self.check(url_type, self.http + "/moved_dead.m3u8", "TH", "unreachable_from_runner")

    def test_one_retry(self):
        self.check("hls", self.http + "/second_try.m3u8", "US", "ok")

    def test_endless_header_is_cut_off(self):
        self.check("mjpeg", self.http + "/drip.mjpg", "US", "timeout", max_seconds=8)

    # TLS certificate errors are failed for every country, never unreachable_from_runner
    def tls_url(self):
        if not self.tls_base:
            self.skipTest("openssl not available")
        return self.tls_base

    def test_hls_self_signed_cert_fails_regional(self):
        self.check("hls", self.tls_url() + "/good.m3u8", "TH", "failed", "TLS certificate error")

    def test_hls_self_signed_cert_fails_us(self):
        self.check("hls", self.tls_url() + "/good.m3u8", "US", "failed", "TLS certificate error")

    def test_mjpeg_self_signed_cert_fails_regional(self):
        self.check("mjpeg", self.tls_url() + "/healthy.mjpg", "ID", "failed", "TLS certificate error")

    def test_malformed_url_fails_even_when_regional(self):
        for url_type in ("hls", "mjpeg"):
            for url in (self.http + "/a b.m3u8", "camera/x.mjpg", "http:///x", "htp://a.org/x"):
                self.check(url_type, url, "TH", "failed", "malformed URL")

    # Command line
    def run_cli(self, *args):
        script = Path(validate.__file__)
        return subprocess.run([sys.executable, str(script), "--dry-run", *args],
                              capture_output=True, text=True)

    def test_filter_that_matches_nothing_is_an_error(self):
        res = self.run_cli("--source", "no_such_source")
        self.assertEqual(res.returncode, 2)
        self.assertIn("no stream matches", res.stderr)

    def test_empty_shard_is_not_an_error(self):
        for i in range(3):  # 8 streams in 14 shards: some are empty
            self.assertEqual(self.run_cli("--source", "hessen_mobil", "--shard", f"{i}/99").returncode, 0)

    def test_limit_must_be_positive(self):
        self.assertEqual(self.run_cli("--limit", "0").returncode, 2)
        self.assertEqual(self.run_cli("--limit", "3").returncode, 0)

    # MJPEG
    def test_mjpeg_healthy_endless_stream_is_ok_and_fast(self):
        self.check("mjpeg", self.http + "/healthy.mjpg", "TW", "ok", "JPEG frame", max_seconds=1)

    def test_mjpeg_silent_stream_fails(self):
        self.check("mjpeg", self.http + "/silent.mjpg", "TW", "failed", "no bytes", max_seconds=5)

    def test_mjpeg_no_headers_times_out(self):
        self.check("mjpeg", self.http + "/slow.mjpg", "TW", "timeout")

    def test_mjpeg_no_headers_regional(self):
        self.check("mjpeg", self.http + "/slow.mjpg", "ID", "unreachable_from_runner")

    def test_mjpeg_garbage_regional(self):
        self.check("mjpeg", self.garbage + "/x", "TH", "unreachable_from_runner")

    # MP4
    def test_mp4_ok(self):
        self.check("mp4", self.http + "/clip.mp4", "DE", "ok", "MP4 header")

    def test_mp4_wrong_content_fails(self):
        self.check("mp4", self.http + "/notmp4.mp4", "DE", "failed", "ftyp")


if __name__ == "__main__":
    unittest.main(verbosity=2)
