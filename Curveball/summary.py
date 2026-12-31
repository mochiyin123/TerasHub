"""Produce a measured Markdown table from a single JSONL experiment."""
import json
from pathlib import Path
from statistics import median
import sys


def table(path):
    entries = [json.loads(s) for s in path.read_text().splitlines() if s.strip()]
    yield "# Research transfer results"
    yield ""
    yield "Source file " + path.name
    yield ""
    yield "| Stage | Outer DF | Guard | C5 warning | MTU writes | Local OK | Short OK | File OK | Median file time (s) | Inner largest passing | Inner failed | Outer failed | C4 checks |"
    yield "|---|---|---|---|---|---|---|---|---|---|---|---|---|"
    for r in entries:
        if "stage" not in r:
            continue
        counts = [str(sum(t["ok"] for t in r[k])) + "/3" for k in ("local","small","large")]
        times = [t["seconds"] for t in r["large"] if t["ok"]]
        failures = [", ".join(map(str, sorted({p["payload"] for p in r[k] if not p["ok"]})))
                    or "none" for k in ("inner","outer")]
        yield "| " + " | ".join([r["stage"],str(r["outer_df_requested"]),
                    "ALERT" if r["guard_alert"] else "PASS",
                    "ALERT" if r["c5_warning"] else "none", str(r["mtu_writes"])] +
                    counts + [f"{median(times):.4f}" if times else "—"] +
                    [str(max((p["payload"] for p in r["inner"] if p["ok"]), default="none"))] + failures + [r["c4_checks"]]) + " |"
    for r in entries:
        if "primary_recheck" in r:
            yield ""
            yield f"Core 1 file recheck after the fix: {sum(t['ok'] for t in r['primary_recheck'])}/3"
    yield ""
    yield entries[-1].get("assessment","INCOMPLETE RUN") if entries else "EMPTY LOG"
    yield ""
    yield "Times include successful file requests only. Probe sizes are IPv4 ICMP payload bytes. A listed payload failed at least once. Inspect raw logs for causes and untested sizes."


if __name__ == "__main__":
    print("\n".join(table(Path(sys.argv[1]))))
