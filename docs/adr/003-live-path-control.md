# ADR 003 · Verify both edges when changing the active path

C4 · Draft for team review

## What did we need to decide?

Teras Hub needs to move traffic between two core routers without breaking tenant isolation. A manual route change can affect just one edge. How should the pipeline decide whether a change is needed and whether it worked?

## Which options did we compare?

1. Use the active core stored by the Mininet lab. This is simple and fast, but a manual route change can leave that value unchanged.
2. Read the installed routes and VXLAN IDs at both edges, compare them with validated intent, then call the C2 Python API only when the selected path differs.

## What did we implement and observe?

We implemented option 2. C4 checks the target core's routes to both tunnel endpoints before switching. When we deliberately moved Edge A to Core 1, the cached value still said Core 2. C4 identified Edge A, invoked the path API and verified both edges. Repeating the Core 2 request produced zero path writes. All five rounds passed six connectivity checks and 30 directed probes each. See the [live run](../../results/c4-live-20261217T184306Z.txt).

The [first run](../../results/c4-live-20261217T184025Z.txt) stopped on malformed VXLAN JSON. C4 now rereads live text output if JSON decoding fails. All [five parser tests](../../results/c4-vxlan-regression.txt) passed, including rejection of a changed VNI.

## What does it cost, and when would we reconsider?

The extra reads and packet tests take time. Text parsing depends on the installed tools. The API updates both edges even when only one drifted. A second operator could change a route between the final read and the write. Revisit the API if concurrent operators or live VNI changes become necessary.
