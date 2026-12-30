"""Group 9. One disposable Mininet session per run."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "C4"), str(ROOT / "C5")]
import live
from live import api, c2
import mtu_pipeline as pipeline
import mtu_api
import monitor as c5
from fetch import PORT
from summary import table

LOW = 1400
SAFE = LOW - 50


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def link(node, dev):
    text = c2.ip(node, "-o", "link", "show", "dev", dev)
    match = re.search(r"\bmtu\s+(\d+)\b", text)
    check(match, f"Unreadable MTU on {dev}")
    return {"mtu": int(match[1])}


def mtu(pair):
    return {d: link(n, d)["mtu"] for n, d in pair}


def inject(pair, old, new):
    before = mtu(pair)
    check((old, new) in [(1500, LOW), (SAFE, 1450)], "Unexpected MTU request")
    check(set(before.values()) <= {old, new}, "Unexpected initial MTU")
    print("PLAN", before, "target", new)
    writes = 0
    for node, dev in pair:
        if before[dev] != new:
            c2.ip(node, "link", "set", "dev", dev, "mtu", str(new))
            writes += 1
    check(set(mtu(pair).values()) == {new}, "MTU verification failed")
    print("VERIFY MTU writes", writes)
    return writes


def probe(node, dst, size, src=None):
    args = ["ping", "-4", "-M", "do", "-c", "1", "-W", "1", "-s", str(size)]
    if src:
        args += ["-I", src]
    code, output = c2.command(node, *args, dst, check=False)
    return dict(payload=size, ok=code == 0, status=code, detail=output)


def download(node, address, name, expected):
    try:
        _, raw = c2.command(node, sys.executable, str(HERE / "fetch.py"),
                            address, name, timeout=15)
        r = json.loads(raw.splitlines()[-1])
    except RuntimeError as exc:
        if "timed out running" not in str(exc):
            raise
        r = {"error": "15 second deadline"}
    r["ok"] = (r.get("status") == 200 and not r.get("error") and
               [r.get("bytes"), r.get("sha256")] == expected)
    return r


STAGES = ("primary", "backup", "reduced", "mitigated", "recreated", "repaired")
INNER = (56, 1200, 1321, 1322, 1323, 1400, 1422)
OUTER = (56, 1372, 1373, 1472)


def assess(rows):
    if tuple(r.get("stage") for r in rows) != STAGES:
        return "INCONCLUSIVE - missing or unordered stages"
    for row in rows:
        inner = INNER[:4] if row["stage"] in ("mitigated", "repaired") else INNER
        for key in ("local", "small", "large", "inner", "outer"):
            samples = row.get(key, [])
            if any(type(t.get("ok")) is not bool for t in samples):
                return "INCONCLUSIVE - invalid observation"
            if key in ("inner", "outer"):
                sizes = inner if key == "inner" else OUTER
                if [t.get("payload") for t in samples] != [n for n in sizes for _ in range(2)]:
                    return "INCONCLUSIVE - incomplete probes"
            elif len(samples) != 3:
                return "INCONCLUSIVE - incomplete downloads"
    if not all(t["ok"] for r in rows[:2] for t in r["inner"]):
        return "INCONCLUSIVE - healthy inner probes failed"
    first, second, weak, fixed, again, repaired = rows
    def good(row, keys=("local", "small", "large")):
        return all(t["ok"] for k in keys for t in row[k])
    if not good(first) or not good(second):
        return "INCONCLUSIVE - healthy baseline failed"
    for row, limit in zip(rows, (1472, 1472, 1372, 1372, 1372, 1372)):
        if not all(t["ok"] == (t["payload"] <= limit) for t in row["outer"]):
            return "INCONCLUSIVE - inspect underlay DF probes"
    if not all(good(r) and all(t["ok"] for t in r["inner"]) for r in (fixed, repaired)):
        return "INCONCLUSIVE - mitigation or second repair failed acceptance checks"
    # With outer fragmentation permitted, even a large inner DF ping may arrive.
    inner = [t for r in (weak, again) for t in r["inner"]]
    boundary = all(t["ok"] == (t["payload"] <= SAFE - 28) for t in inner)
    fragmented_control = (all(r.get("outer_df_requested") is False for r in (weak, again))
                          and all(t["ok"] for t in inner + weak["large"] + again["large"]))
    if not (boundary or fragmented_control):
        return "INCONCLUSIVE - inspect inner DF probes"
    if not good(weak, ("local", "small")) or not good(again, ("local", "small")):
        return "INCONCLUSIVE - server or small request control failed"
    if all(t["ok"] for t in weak["large"] + again["large"]):
        return "NO CONSISTENT FILE STALL - inspect fragmentation and retries"
    if any(t["ok"] for t in weak["large"] + again["large"]):
        return "INCONCLUSIVE - intermittent large transfers"
    if not all("timed out" in t.get("error", "").lower() or
               "deadline" in t.get("error", "") for t in weak["large"] + again["large"]):
        return "INCONCLUSIVE - inspect HTTP errors"
    return "REPRODUCED AND RECOVERED for this workload and configuration"


def experiment(lab, tenants, files, outer_df, black_hole, log):
    hosts = sorted((h for h in lab.hosts if h["tenant"] == "research"),
                   key=lambda h: h["side"])
    a, b = hosts
    client, server = (lab.net[h["name"]] for h in hosts)
    dst = b["ip"]
    ends = [(lab.net[h["name"]], "th%sh%s" % (h["side"], h["port"])) for h in hosts]
    # HTTP response travels from B to A, exiting Core 2 on core2a.
    backup = [(lab.net["core2"], "core2a"), (lab.net["vta"], "thacore2")]
    vx = "vx" + str(a["port"])
    tunnels = [lab.net["vta"], lab.net["vtb"]]
    check(set(mtu(backup).values()) == {1500}, "Expected backup MTU 1500")
    check(set(mtu(ends).values()) == {1450}, "Expected host MTU 1450")
    if outer_df:
        print("LAB CONDITION: outer IPv4 DF set on both Research VXLAN endpoints")
        for node in tunnels:
            c2.ip(node, "link", "set", "dev", vx, "type", "vxlan", "df", "set")
            check(" df set " in c2.ip(node, "-d", "link", "show", "dev", vx) + " ",
                  "This kernel or iproute2 did not set outer DF")
    if black_hole:
        # Core 2 cannot split a DF packet. It should tell the sender to use smaller
        # ones. Some networks filter that message, so the sender never learns.
        print("LAB CONDITION: Core 2 does not send 'fragmentation needed' messages")
        c2.command(lab.net["core2"], "iptables", "-A", "OUTPUT", "-p", "icmp",
                   "--icmp-type", "fragmentation-needed", "-j", "DROP")
    expected = {}
    for name, data in (("short.txt", b"Group 9 research request"), ("dataset.bin", os.urandom(4194304))):
        (files / name).write_bytes(data)
        expected[name] = [len(data), hashlib.sha256(data).hexdigest()]
    proc = server.popen([sys.executable, "-m", "http.server", str(PORT), "--bind", dst,
                         "--directory", str(files)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows = []
    try:
        for _ in range(20):   # wait until the server really answers, up to 10 seconds
            check(proc.poll() is None, "HTTP server failed to start")
            if download(server, dst, "short.txt", expected["short.txt"])["ok"]:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("HTTP server did not answer")
        for stage, target in (("primary", "core1"), ("backup", "core2"),
                              ("reduced", "core2"), ("mitigated", "core2"),
                              ("recreated", "core2"), ("repaired", "core2")):
            print("STAGE", stage)
            if stage == "reduced":
                print("TEST ONLY lowering Core 2 to Edge A link")
                inject(backup, 1500, LOW)
            if stage == "recreated":
                print("TEST ONLY reintroduce the unsafe host MTU on the restricted link")
                inject(ends, SAFE, 1450)
            writes = []
            if stage in ("mitigated", "repaired"):
                writes = [pipeline.reconcile(lab, tenants) for _ in range(2)]
                expected_writes = 6 if stage == "mitigated" else 2
                check(writes == [expected_writes, 0], "Unexpected number of repairs or repeat writes")
            snapshot = mtu_api.snapshot(lab)
            try:
                pipeline.guard(snapshot)
                alert = None
            except pipeline.UnsafeMTU as err:
                alert = str(err)
            print("MTU GUARD", stage, alert or "PASS")
            check(bool(alert) == (stage in ("reduced", "recreated")), "Unexpected guard result")
            # A negative test observes the fault in isolation, never approving it for service.
            live.reconcile(lab, tenants, target, lab.active)
            warning = c5.mtu_warning(lab)   # the live monitor's own check, on the core in use
            print("C5 MONITOR", stage, warning or "no MTU warning")
            check(bool(warning) == (stage in ("reduced", "recreated")), "Unexpected C5 warning")
            # live.reconcile above stops the run if any of these checks fail.
            row = dict(stage=stage, c4_checks="PASS", black_hole=black_hole, c5_warning=warning, guard_alert=alert, mtu_writes=writes, snapshot=snapshot, core=target, outer_df_requested=outer_df,
                       timestamp=datetime.now(timezone.utc).isoformat(), expected=expected,
                       client=a["name"], server=b["name"], address=dst,
                       routes=live.observe(lab, tenants), mtu=mtu(ends + backup),
                       tunnels=[c2.ip(n, "-d", "link", "show", "dev", vx) for n in tunnels])
            for key, node, name in (("local", server, "dataset.bin"), ("small", client, "short.txt"),
                                    ("large", client, "dataset.bin")):
                row[key] = [download(node, dst, name, expected[name]) for _ in range(3)]
                print(key, [(t["ok"], t.get("seconds"), t.get("error")) for t in row[key]])
            sizes = [s for s in INNER
                     if s <= row["mtu"][ends[0][1]] - 28]
            row["inner"] = [probe(client, dst, s) for s in sizes for _ in range(2)]
            row["outer"] = [probe(tunnels[1], c2.vtep("a"), s, c2.vtep("b"))
                            for s in OUTER for _ in range(2)]
            for key in ("inner", "outer"):
                print(key, [(t["payload"], t["ok"]) for t in row[key]])
            check(live.observe(lab, tenants) == row["routes"], "Path changed")
            rows.append(row)
            print(json.dumps(row), file=log, flush=True)
        print("FINAL CHECK Core 1 with the smaller host MTU retained")
        live.reconcile(lab, tenants, "core1", "core2")
        final = [download(client, dst, "dataset.bin", expected["dataset.bin"]) for _ in range(3)]
        print(json.dumps({"primary_recheck": final}), file=log, flush=True)
        check(all(t["ok"] for t in final), "Primary file transfer failed after mitigation")
        print("PASS Core 1 file recheck")
        verdict = assess(rows)
        print(verdict)
        print(json.dumps({"assessment": verdict}), file=log, flush=True)
        return verdict
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def exit_code(verdict):
    if verdict.startswith("REPRODUCED"):
        return 0
    if verdict.startswith("NO CONSISTENT"):
        return 2
    return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outer-df", action="store_true", help="extra controlled DF experiment")
    parser.add_argument("--black-hole", action="store_true",
                        help="outer DF, and Core 2 stays silent about packets that do not fit")
    args = parser.parse_args()
    args.outer_df = args.outer_df or args.black_hole
    data = live.validate(ROOT / "C1/intent.json")
    check([live.check_path(k) for k in ("primary", "backup")] == ["core1", "core2"],
          "Check C4 path intent")
    p = pipeline.policy()
    check((p["min-underlay"], p["host-mtu"]) == (LOW, SAFE), "Experiment expects 1400/1350 policy")
    c2.preflight()
    out = ROOT / "results" / "curveball"
    out.mkdir(parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out / (name + ("-blackhole" if args.black_hole else "-df" if args.outer_df else "-default") + ".jsonl")
    print("EVIDENCE", path)
    with tempfile.TemporaryDirectory() as tmp, path.open("x") as log:
        config = Path(tmp) / "intent.json"
        config.write_text(json.dumps(data))
        files = Path(tmp) / "files"
        files.mkdir()
        tenants = c2.load_intent(config)
        lab = api.configure_topology(config)
        try:
            verdict = experiment(lab, tenants, files, args.outer_df, args.black_hole, log)
            report = path.with_suffix(".md")
            report.write_text("\n".join(table(path)) + "\n", encoding="utf-8")
            print("TABLE", report)
            return exit_code(verdict)
        finally:
            api.stop_network(lab)


if __name__ == "__main__":
    sys.exit(main())
