"""Run every Teras Hub test in order and print one summary table.

From the repository root, as root, with no other lab running:
    python3 run_all.py --quick    offline tests only, about 10 seconds
    python3 run_all.py            everything, about 25 minutes
    python3 run_all.py --only C5  one part (C1, C2, C3, C4, C5, C6 or CURVEBALL)
Full output of each test is saved in results/all/<time>/.
"""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
# (part, what it shows, command, exit code that means success, offline?)
STEPS = [
    ("C1", "good intent accepted", "C1/validate.py", 0, True),
    ("C1", "duplicate VNI rejected", "C1/validate.py C1/examples/duplicate-vni.json", 1, True),
    ("C1", "validation tests", "C1/test_c1.py", 0, True),
    ("C2", "packet size API tests", "C2/test_mtu_api.py", 0, True),
    ("C4", "VXLAN reading tests", "C4/test_vxlan.py", 0, True),
    ("C4", "mock API demo", "C4/demo.py", 0, True),
    ("CURVEBALL", "offline tests", "Curveball/test_offline.py", 0, True),
    ("C2", "network, isolation, core failover", "C2/c2.py test --intent C1/intent.json", 0, False),
    ("C2", "packet size API demo", "C2/mtu_demo.py", 0, False),
    ("C3", "routing against OpenFlow", "C3/c3.py --trials 10", 0, False),
    ("C4", "live pipeline and drift repair", "C4/live.py --demo", 0, False),
    ("C5", "monitor and recovery", "C5/monitor.py", 0, False),
    ("C5", "packet size warning", "C5/mtu_demo.py", 0, False),
    ("C6", "tunnel protection", "C6/protect.py", 0, False),
    ("C6", "security audit", "C6/security_audit.py", 0, False),
    # Exit 2 means the alarm worked but large files did not stall. That is expected here.
    ("CURVEBALL", "default run (alarm only)", "Curveball/run.py", 2, False),
    ("CURVEBALL", "stall reproduced and fixed", "Curveball/run.py --black-hole", 0, False),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="offline tests only")
    parser.add_argument("--only", type=str.upper, choices=sorted({s[0] for s in STEPS}))
    args = parser.parse_args()
    steps = [s for s in STEPS if (s[4] or not args.quick) and args.only in (None, s[0])]
    if not steps:
        parser.error("No offline tests for this part. Remove --quick.")
    folder = ROOT / "results" / "all" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True)
    # C3 runs its switches in software, as in the Week 4 lab, unless told otherwise.
    env = {"C3_DATAPATH": "user", **os.environ, "PYTHONUNBUFFERED": "1"}
    rows, failed = [], 0
    for number, (part, title, command, expected, _) in enumerate(steps, 1):
        print(f"[{number}/{len(steps)}] {part}: {title} ...", flush=True)
        log, start = folder / f"{number:02}-{part}.txt", time.monotonic()
        with log.open("w", encoding="utf-8") as stream:
            stream.write(f"python3 {command}\n\n")
            stream.flush()
            try:
                code = subprocess.run([sys.executable, *command.split()], cwd=ROOT, env=env, timeout=1500,
                                      stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
        ok = code == expected
        failed += not ok
        rows.append(f"| {part} | {title} | {'PASS' if ok else 'FAIL'} | {time.monotonic() - start:.0f} s | {log.name} |")
        print("    " + ("PASS" if ok else f"FAIL (exit {code}), see {log.relative_to(ROOT)}"), flush=True)
    table = ["| Part | Test | Result | Time | Output |", "|---|---|---|---|---|", *rows, "",
             f"{len(rows) - failed} of {len(rows)} passed"]
    (folder / "summary.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    print("\n" + "\n".join(table) + f"\n\nSaved in {folder.relative_to(ROOT)}")
    if failed:
        print("If a lab was left running, clean up with: mn -c")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
