import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from listings.http import get_json, get_text


@pytest.fixture
def serve():
    servers = []

    def start(status, headers, body):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                for k, v in {**headers, "Content-Length": str(len(body))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}/events/"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_refused_request_reports_the_firewall_headers_and_body_on_one_line(serve):
    url = serve(405, {"x-amzn-waf-action": "captcha", "Set-Cookie": "session=secret"},
                b"<html>\n<title>Human Verification</title>" + b"x" * 5000)
    with pytest.raises(urllib.error.HTTPError) as err:
        get_text(url)
    message = str(err.value)
    assert err.value.code == 405
    assert message.startswith("HTTP Error 405: ")
    assert url in message and "x-amzn-waf-action: captcha" in message and "Human Verification" in message
    assert "\n" not in message and "secret" not in message and len(message) < 800


def test_refused_request_without_firewall_headers_or_body(serve):
    with pytest.raises(urllib.error.HTTPError) as err:
        get_text(serve(405, {"Allow": "POST"}, b""))
    assert "allow: POST" in str(err.value) and "body: empty" in str(err.value)
    assert "waf" not in str(err.value)


def test_successful_request_is_unchanged(serve):
    assert get_text(serve(200, {"Content-Type": "text/html; charset=utf-8"}, "café".encode())) == "café"


def test_non_json_response_reports_status_headers_and_body(serve):
    url = serve(202, {"Content-Type": "text/html", "sg-captcha": "challenge"}, b"<html>\n<title>Robot Challenge</title>")
    with pytest.raises(json.JSONDecodeError) as err:
        get_json(url)
    message = str(err.value)
    assert "HTTP 202" in message and url in message
    assert "sg-captcha: challenge" in message and "Robot Challenge" in message and "\n" not in message


def test_json_response_is_parsed(serve):
    assert get_json(serve(200, {"Content-Type": "application/json"}, b'[{"id": 1}]')) == [{"id": 1}]
