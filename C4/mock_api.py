"""Loopback-only, in-memory development server. Restart to reset the mock."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "C1"))
from validate import validate

INTENT = Path(__file__).resolve().parents[1] / "C1" / "intent.json"


def set_research_vni(state, value):
    research = next(t for t in state["tenants"] if t["name"] == "research")
    research["vni"] = value


class MockServer(HTTPServer):
    def __init__(self, port=8765):
        initial = validate(INTENT)
        # Seed a valid older configuration so the first plan has a real diff.
        used = {item["vni"] for item in initial["tenants"]}
        self.old_vni = next(v for v in range(202, 206) if v not in used)
        set_research_vni(initial, self.old_vni)
        self.running = initial
        self.last_applied = deepcopy(initial)
        self.version = uuid.uuid4().hex
        self.writes = 0
        self.requests_seen = 0
        super().__init__(("127.0.0.1", port), Handler)

    @property
    def etag(self):
        return '"' + self.version + '"'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, code, **values):
        data = json.dumps({"mode": "mock", **values}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", self.server.etag)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        server = self.server
        server.requests_seen += 1
        if self.path == "/state":
            self.respond(200, running=server.running, last_applied=server.last_applied,
                         writes=server.writes)
        elif self.path == "/verify":
            if self.headers.get("If-Match") != server.etag:
                return self.respond(412)
            tenants = server.running["tenants"]
            unique = len({t["vni"] for t in tenants}) == len(tenants)
            self.respond(200, ok=unique and server.running == server.last_applied)
        else:
            self.respond(404)

    def do_PUT(self):
        server = self.server
        server.requests_seen += 1
        if self.path != "/state":
            return self.respond(404)
        if self.headers.get("If-Match") != server.etag:
            return self.respond(412)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536:
                return self.respond(413)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "candidate.json"
                path.write_bytes(self.rfile.read(size))
                candidate = validate(path)
        except ValueError:
            return self.respond(422)
        # Single-threaded server. Both snapshots change only after validation.
        server.running = candidate
        server.last_applied = deepcopy(candidate)
        server.version = uuid.uuid4().hex
        server.writes += 1
        self.respond(200, writes=server.writes)

    def do_POST(self):
        # Deliberate out-of-band change for this mock only.
        server = self.server
        server.requests_seen += 1
        if self.path != "/mock/drift":
            return self.respond(404)
        used = {t["vni"] for t in server.running["tenants"] + server.last_applied["tenants"]}
        value = next(v for v in range(999, 1006) if v not in used)
        set_research_vni(server.running, value)
        server.version = uuid.uuid4().hex
        self.respond(200, research_vni=value)


if __name__ == "__main__":
    from api_client import Client
    if sys.argv[1:] == ["drift"]:
        print(Client().request("POST", "/mock/drift")[0])
    elif len(sys.argv) == 1:
        with MockServer() as server:
            print("MOCK API on 127.0.0.1:8765. Ctrl+C to stop.", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        sys.exit("Usage: python3 mock_api.py [drift]")
