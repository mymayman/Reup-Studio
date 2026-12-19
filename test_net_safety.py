"""Dùng requests và urllib3 thật, thay bộ phân giải DNS và điểm gửi bằng mock."""

from io import BytesIO
from threading import Event
import unittest
from unittest.mock import Mock, patch

import requests
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.exceptions import ProtocolError
from urllib3.response import HTTPResponse

from net_safety import Cancelled, NetworkError, public_url, request, validate_url


def records(*ips):
    return [(2 if ":" not in ip else 23, 1, 6, "", (ip, 443)) for ip in ips]


def reply(status=200, location=None, body=b"video"):
    headers = {"Location": location} if location is not None else {}
    return HTTPResponse(body=BytesIO(body), headers=headers, status=status, preload_content=False)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.dns = self.enterContext(patch("socket.getaddrinfo", return_value=records("93.184.216.34")))
        self.send = self.enterContext(patch.object(HTTPConnectionPool, "urlopen", autospec=True))
        self.send.return_value = reply()

    def test_syntax_and_public_url_are_offline(self):
        self.assertEqual(validate_url("HTTPS://EXAMPLE.COM:443/đẹp.mp4?q=1#frag"),
                         "https://example.com:443/đẹp.mp4?q=1")
        self.assertEqual(validate_url("https://bücher.de/"), "https://xn--bcher-kva.de/")
        self.assertEqual(public_url("https://user:pw@example.com/video.mp4?sig=x#part"),
                         "https://example.com/video.mp4")
        for url in (None, "", "abc", "ftp://example.com", "http://localhost", "http://["):
            self.assertEqual(public_url(url), "")
        self.dns.assert_not_called()
        self.send.assert_not_called()

    def test_hide_tokens_but_keep_public_video_ids_on_expected_domains(self):
        origin = "https://example.com"
        for path in ("/token/abc/file.mp4", "/a/access_token/abc", "/sIg=abc",
                     "/%73ecret/abc", "/%2573ecret/abc", "/123456789abcdef012345678"):
            self.assertEqual(public_url(origin + path), origin)
        yt = "https://www.youtube.com/watch"
        self.assertEqual(public_url(yt + "?v=aBcDeFgH123&sig=x#abc"), yt + "?v=aBcDeFgH123")
        self.assertEqual(public_url(yt + "?v=short"), yt)
        self.assertEqual(public_url(origin + "/watch?v=aBcDeFgH123"), origin + "/watch")
        for good in ("https://www.xiaohongshu.com/explore/123456789abcdef012345678",
                     "https://www.xiaohongshu.com/discovery/item/123456789abcdef012345678",
                     "https://www.tiktok.com/@author.1/video/1234567890123456789"):
            self.assertEqual(public_url(good + "?xsec_token=abc#fragment"), good)
            self.assertEqual(public_url(origin + "/" + good.split("/", 3)[-1]), origin)
        self.dns.assert_not_called()

    def test_reject_malformed_special_and_private_before_dns(self):
        for url in ("file:///C:/clip.mp4", "ftp://example.com", "http://user@example.com",
                    "http://example.com:0", "http://example.com:70000", "http://example.com:",
                    "http://example.com\\@example.net/", "http://example.com/\r\nHost:evil",
                    "http://example.com%00", "http://[2001:4860::1]extra", "http://[v1.public]",
                    "http://[fe80::1%25eth0]", "http://[::ffff:8.8.8.8]", "http://[::1]",
                    "http://[fd00::1]", "http://[2002:7f00:1::]", "http://[ff02::1]",
                    "http://[2001:db8::1]", "http://[64:ff9b::7f00:1]", "http://10.1.2.3",
                    "http://192.168.1.1", "http://127.1", "http://127.0.0.1.", "http://2130706433",
                    "http://0x7f000001", "http://0177.0.0.1", "http://0x7f.0x00.0x00.0x01",
                    "http://127。0。0。1", "http://169.254.169.254", "http://100.64.0.1",
                    "http://224.0.0.1", "http://0.0.0.0", "http://intranet", "http://app.localhost",
                    "http://camera.local", "http://service.internal", "http://printer.home.arpa"):
            with self.subTest(url=url), self.assertRaises(NetworkError):
                request(url)
        self.dns.assert_not_called()
        self.send.assert_not_called()

    def test_mixed_dns_and_rebinding_are_blocked(self):
        self.dns.return_value = records("93.184.216.34", "::1")
        with self.assertRaises(NetworkError):
            request("https://example.com/")
        self.send.assert_not_called()
        self.dns.side_effect = [records("93.184.216.34"), records("127.0.0.1")]
        self.send.return_value = reply(302, "/other")
        with self.assertRaises(NetworkError):
            request("https://example.com/")
        self.assertEqual(self.send.call_count, 1)

    def test_pinned_ip_original_host_sni_certificate_and_no_credentials(self):
        headers = {"Host": "localhost", "Authorization": "value", "Cookie": "session=x",
                   "Proxy-Authorization": "value", "X-Api-Key": "value", "Content-Length": "70",
                   "Accept-Encoding": "gzip", "Range": "bytes=0-4", "User-Agent": "Reup Studio"}
        url = "https://example.com:8443/video.mp4?sig=abc"
        with patch("requests.sessions.get_netrc_auth") as auth, request(url, headers=headers) as result:
            self.assertEqual(result.url, url)
            self.assertEqual(list(result.iter_content(2)), [b"vi", b"de", b"o"])
            auth.assert_not_called()
        self.dns.assert_called_once()
        pool = self.send.call_args.args[0]
        sent = self.send.call_args.kwargs
        self.assertEqual((pool.host, pool.port), ("93.184.216.34", 8443))
        self.assertEqual(pool.conn_kw["server_hostname"], "example.com")
        self.assertEqual(pool.assert_hostname, "example.com")
        self.assertEqual(pool.cert_reqs, "CERT_REQUIRED")
        self.assertEqual(sent["url"], "/video.mp4?sig=abc")
        self.assertFalse(sent["preload_content"])
        self.assertFalse(sent["redirect"])
        self.assertEqual(sent["headers"]["Host"], "example.com:8443")
        self.assertEqual(sent["headers"]["Range"], "bytes=0-4")
        self.assertEqual(sent["headers"]["Accept-Encoding"], "identity")
        for key in ("Authorization", "Cookie", "Proxy-Authorization", "X-Api-Key", "Content-Length"):
            self.assertNotIn(key, sent["headers"])

    def test_ipv6_literal_and_head(self):
        with request("http://[2001:4860:4860::8888]/", method="HEAD"):
            self.dns.assert_not_called()
            self.assertEqual(self.send.call_args.args[0].host, "2001:4860:4860::8888")
            self.assertEqual(self.send.call_args.kwargs["method"], "HEAD")
            self.assertEqual(self.send.call_args.kwargs["headers"]["Host"], "[2001:4860:4860::8888]")

    def test_redirect_never_reads_body_and_drops_sensitive_headers(self):
        redirect = reply(303, "//cdn.example.com/next")
        redirect.read = Mock(side_effect=AssertionError("Không được đọc nội dung chuyển hướng"))
        redirect.headers["Set-Cookie"] = "session=abc"
        self.send.side_effect = [redirect, reply()]
        headers = {"Content-Type": "application/json", "X-YouTube-Client-Name": "1",
                   "Origin": "https://example.com", "Referer": "https://example.com/?sig=abc"}
        with request("https://example.com/start", method="POST", data=b"{}", headers=headers) as result:
            self.assertEqual(result.url, "https://cdn.example.com/next")
            self.assertTrue(redirect.closed)
        redirect.read.assert_not_called()
        first, second = [call.kwargs for call in self.send.call_args_list]
        self.assertEqual((first["method"], first["body"]), ("POST", b"{}"))
        self.assertEqual(first["headers"]["Referer"], "https://example.com/")
        self.assertEqual((second["method"], second["body"]), ("GET", None))
        for key in (*headers, "Cookie"):
            self.assertNotIn(key, second["headers"])

    def test_untrusted_redirects_stop_before_second_send(self):
        for code, location in ((301, "http://example.com/down"), (302, "https://127.0.0.1/"),
                               (303, "https://user:pw@example.com"), (302, "ftp://example.com"),
                               (307, "https://example.net/"), (308, "https://example.net/")):
            self.send.reset_mock()
            self.send.return_value = reply(code, location)
            with self.subTest(location=location), self.assertRaises(NetworkError):
                request("https://example.com/", method="POST", data=b"{}")
            self.assertEqual(self.send.call_count, 1)

    def test_redirect_limit(self):
        self.send.side_effect = lambda *a, **kw: reply(302, "/again")
        with self.assertRaises(NetworkError):
            request("https://example.com/")
        self.assertEqual(self.send.call_count, 6)

    def test_error_text_never_includes_url_token_or_transport_details(self):
        url = "https://example.com/clip?token=hidden"
        self.send.side_effect = requests.ConnectionError(url)
        with self.assertRaises(NetworkError) as error:
            request(url)
        self.assertNotIn("hidden", str(error.exception))
        self.send.side_effect = None
        self.send.return_value = reply(403)
        self.send.return_value.read1 = Mock(side_effect=ProtocolError(url))
        with request(url) as result:
            with self.assertRaises(requests.HTTPError) as http:
                result.raise_for_status()
            self.assertNotIn("hidden", str(http.exception))
            with self.assertRaises(NetworkError) as read:
                list(result.iter_content(2))
            self.assertNotIn("hidden", str(read.exception))

    def test_invalid_method_header_or_timeout(self):
        for opts in ({"method": "TRACE"}, {"headers": {"User-Agent": "A\r\nCookie: x"}},
                     {"timeout": None}, {"timeout": 0}, {"timeout": float("inf")}):
            with self.subTest(opts=opts), self.assertRaises(NetworkError):
                request("https://example.com/", **opts)
        self.send.assert_not_called()

    def test_cancel_before_dns_and_between_chunks(self):
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            request("https://example.com/", cancel=cancel)
        self.dns.assert_not_called()
        cancel.clear()
        read = self.send.return_value.read1 = Mock(side_effect=[b"v", b"i", b""])
        with request("https://example.com/", cancel=cancel) as result:
            stream = result.iter_content(65536)
            self.assertEqual(next(stream), b"v")
            cancel.set()
            with self.assertRaises(Cancelled):
                next(stream)
            read.assert_called_once()

    def test_dns_failure_and_timeout(self):
        self.dns.side_effect = OSError("private detail")
        with self.assertRaises(NetworkError) as error:
            request("https://example.com/")
        self.assertNotIn("private detail", str(error.exception))
        waiting = Event()
        self.addCleanup(waiting.set)
        self.dns.side_effect = lambda *a, **kw: waiting.wait(2) and records("93.184.216.34")
        with self.assertRaisesRegex(NetworkError, "Quá thời gian"):
            request("https://example.com/", timeout=0.02)
        self.send.assert_not_called()
