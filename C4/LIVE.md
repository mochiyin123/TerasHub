# C4 path integration with C2

Run from the repository root. Keep the HTTP mock for separate development tests.
This script imports C2/network_api.py directly. Do not start another lab first.
The validated C1/intent.json snapshot feeds C2. C2/intent.json is unused here.

## Offline

Use Python 3.8+ and yanglint.

    python3 C4/live.py
    python3 C4/live.py --intent C1/examples/duplicate-vni.json

The second command should exit nonzero before topology creation.

## Disposable live test

In an isolated course Mininet Linux environment with C2 dependencies, running OVS,
root access and yanglint, use Bash as root. Allow several minutes for isolation probes.

    mkdir -p results
    set -o pipefail
    python3 -u C4/live.py --demo 2>&1 | tee results/c4-live.txt

Check the exit status immediately with echo $?. Only a zero exit and final PASS
count as a successful run. Keep your own output. A startup error may require
cleaning up the disposable lab before retrying.

The demo validates all inputs first. It builds one lab and checks both edges'
peer routes and tunnel IDs. It requests core2, repeats the same intent, then
deliberately changes one route inside Mininet to test drift detection. It repairs
through the API, returns to core1 and stops the lab. Each verify runs six
connectivity probes and thirty isolation checks including same-tenant controls.
The repeat test measures path writes within one lab session. Restarting the script
creates a new lab. This is a planned switch, separate from C2's link failure test.

`live.py` manages path selection. A missing edge route is repaired. A VNI mismatch or an
unknown gateway stops the demo for review. Packet sizes are managed by `mtu_pipeline.py`. Route changes have no automatic rollback or concurrent writer lock. For host MTUs, the C2 API attempts a safe rollback and reports any incomplete restoration.
Use a single operator. The pre-write reread reduces stale writes but is not atomic.
Keep the live evidence separate from C4/demo.py mock results.

## Windows PowerShell with your running terashub container

Use the repository bind mount at /TerasHub-Repo. With no other lab running, use

    docker exec terashub python3 C4/test_vxlan.py
    docker exec terashub python3 C4/live.py
    docker exec terashub python3 C4/live.py --intent C1/examples/duplicate-vni.json
    docker exec terashub bash -o pipefail -c 'python3 -u C4/live.py --demo 2>&1 | tee results/c4-live-$(date -u +%Y%m%dT%H%M%SZ).txt'
    Write-Output $LASTEXITCODE

The negative test should return 1. The live run should return 0. The route guard
checks the target router's actual next hops toward both VTEPs before switching.
This covers the missing return route observed after C2 failback. It stops on an
unexpected core route and leaves that repair to C2. The edge drift injection
is a separate test.

## Reading the output

- A message about invalid VXLAN JSON means C4 requested fresh text output from the same namespace using `ip -d link show type vxlan`. It still checks all three VNIs on each edge. Missing IDs, duplicate interfaces or a mismatch stop the run.
- The first Core 2 request should change both edges. The repeat should report `APPLY skipped, zero path writes`.
- The test changes Edge A while the cached path stays on Core 2. Look for `DRIFT`, a plan for Edge A and both edges verified on Core 2 after repair.
- Each verification checks six IPv4/IPv6 connections and 30 directed probe outcomes. Of the 30, six should succeed within tenants and 24 should be blocked across tenants.
- Only claim a successful demo when the final line says `PASS C4 Mininet path demo` and the exit code is 0. This measures a controlled path change. C2 separately tests link failure and recovery.

See [ADR 003](../docs/adr/003-live-path-control.md) for the decision and evidence.
