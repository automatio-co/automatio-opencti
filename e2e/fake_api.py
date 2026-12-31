"""Stands in for the Automatio API and its picture storage, over TLS.

It answers in the format of the real API and writes one line per request:
the path, the address asked for, and whether the request carried the key.
"""

import json
import os
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "Bearer " + os.environ["API_KEY"]
PICTURE = open("/e2e/picture.png", "rb").read()
TEXT = (
    "Sign in to your account\n\n```\n![pixel](http://automatio-api:8443/tracker.png)\n"
    "[a link](https://example.com/)\n<img src='http://automatio-api:8443/tracker.png'>"
)


class Handler(BaseHTTPRequestHandler):
    def note(self, address=""):
        with open("/log/requests.jsonl", "a") as log:
            carried = "Authorization" in self.headers
            log.write(json.dumps([self.path, address, carried]) + "\n")

    def answer(self, status, content, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.note()
        self.answer(200, PICTURE, "image/png")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.note(body["url"])
        if self.headers.get("Authorization") != KEY:
            return self.answer(401, b'{"error": "Invalid API key"}')
        if "no-such-site" in body["url"]:
            return self.answer(
                400, b'{"success": false, "error": "No site", "code": "site_not_found"}'
            )
        if "broken" in body["url"]:
            return self.answer(
                500, b'{"success": false, "error": "x", "code": "upstream_error"}'
            )
        data = {"url": body["url"], "title": "Sign *in* | Test"}
        if self.path.endswith("web_read_url"):
            data |= {"content": TEXT, "length": len(TEXT)}
        else:
            data |= {"screenshotUrl": "https://automatio-api/page-screenshots/1.png"}
        self.answer(200, json.dumps({"success": True, "data": data}).encode())


server = ThreadingHTTPServer(("0.0.0.0", 443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("/e2e/certs/cert.pem", "/e2e/certs/key.pem")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
