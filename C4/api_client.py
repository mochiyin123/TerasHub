"""Provisional HTTP contract. Adapt this module when Amy shares the real API."""
import json
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self, port=8765):
        self.base = f"http://127.0.0.1:{port}"
        self.http = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, method, path, body=None, version=None):
        headers = {"Accept": "application/json"}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode()
        if version is not None:
            headers["If-Match"] = version
        req = Request(self.base + path, data=payload, headers=headers, method=method)
        try:
            with self.http.open(req, timeout=5) as response:
                document = json.load(response)
                if not isinstance(document, dict) or document.get("mode") != "mock":
                    raise RuntimeError("Unexpected API response. Check the C4 adapter.")
                return document, response.headers.get("ETag")
        except HTTPError as error:
            if error.code == 412:
                raise RuntimeError("State changed during planning. Run plan again.") from error
            raise RuntimeError(f"{method} {path} returned HTTP {error.code}") from error

    def read(self):
        data, version = self.request("GET", "/state")
        if not version:
            raise RuntimeError("Missing state version")
        return data["running"], data["last_applied"], version

    def apply(self, desired, version):
        self.request("PUT", "/state", desired, version)

    def verify(self, version):
        result, _ = self.request("GET", "/verify", version=version)
        if result.get("ok") is not True:
            raise RuntimeError("Mock consistency checks failed")
