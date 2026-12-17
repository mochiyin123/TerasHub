"""Small lab-only HTTP service that identifies its Mininet endpoint."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import errno
import socket
import sys


class Identity(BaseHTTPRequestHandler):
    def do_GET(self):
        payload = (self.server.identity + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if sys.argv[1] == "--expect-block":
        try:
            with socket.create_connection((sys.argv[2], 8080), timeout=2):
                sys.exit("Unexpected TCP connection to building service")
        except OSError as error:
            if not isinstance(error, socket.timeout) and error.errno not in (errno.EHOSTUNREACH, errno.ETIMEDOUT):
                raise
            print("No TCP connection:", error)
            sys.exit(0)
    with HTTPServer((sys.argv[1], 8080), Identity) as server:
        server.identity = sys.argv[2]
        server.serve_forever()
