"""Exercise C4 against a temporary HTTP server using the real C1 validator."""
from contextlib import contextmanager
from threading import Thread
import sys

from api_client import Client
from mock_api import MockServer
from pipeline import INTENT, InvalidIntent, run


@contextmanager
def temporary_mock():
    with MockServer(port=0) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        worker.start()
        try:
            yield server, Client(server.server_port)
        finally:
            server.shutdown()
            worker.join()


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


def demonstrate():
    print("C4 DEVELOPMENT DEMO | Local HTTP mock | No live network")
    with temporary_mock() as (server, client):
        try:
            run(client, "apply", INTENT.parent / "examples" / "duplicate-vni.json")
        except InvalidIntent as error:
            print("Expected C1 rejection:", str(error).splitlines()[0])
        else:
            raise RuntimeError("Bad intent was accepted")
        require(server.requests_seen == 0, "Rejected input reached the API")
        print("PASS invalid input | zero HTTP requests")
        run(client, "plan")
        require(server.writes == 0, "Plan wrote to the server")
        run(client, "apply")
        require(server.writes == 1, "First apply should write once")
        run(client, "apply")
        require(server.writes == 1, "Repeat apply made an extra write")
        print("PASS idempotency | 1 first write, 0 repeat writes")
        previous, _, version = client.read()
        print("\nSimulating a manual edit in the mock only")
        client.request("POST", "/mock/drift")
        require(run(client, "audit") == 3, "Missed drift")
        require(server.writes == 1, "Audit changed the configuration")
        try:
            client.apply(previous, version)
        except RuntimeError as error:
            if "State changed" not in str(error):
                raise
            print("PASS stale write rejected by the mock API")
        else:
            raise RuntimeError("Stale write was accepted")
        run(client, "apply")
        require(server.writes == 2, "Expected one repair")
        require(run(client, "audit") == 0, "Drift remains after repair")
        print("\nPASS C4 MOCK DEMO | 2 accepted PUTs in total | live C2 verification pending")


if __name__ == "__main__":
    try:
        demonstrate()
    except (RuntimeError, OSError, ValueError) as error:
        sys.exit(f"DEMO FAILED: {error}")
