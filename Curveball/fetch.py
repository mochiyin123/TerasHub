"""Download directly, bypassing any container proxy."""
import hashlib
import http.client
import json
import sys
import time

PORT = 18091


def fetch(address, name, port=PORT):
    conn = http.client.HTTPConnection(address, int(port), timeout=8)
    start = time.monotonic()
    result = {"bytes": 0}
    digest = hashlib.sha256()
    try:
        conn.request("GET", "/" + name)
        response = conn.getresponse()
        result["status"] = response.status
        for chunk in iter(lambda: response.read(65536), b""):
            digest.update(chunk)
            result["bytes"] += len(chunk)
    except (OSError, http.client.HTTPException) as exc:
        result["error"] = str(exc)
    finally:
        conn.close()
    result.update(seconds=round(time.monotonic()-start, 5), sha256=digest.hexdigest())
    return result


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit("usage: fetch.py ADDRESS FILE [PORT]")
    print(json.dumps(fetch(*sys.argv[1:])))
