# Group 9 · Why large research downloads stalled on Core 2

On 30 December 2026 we tested the same two Research hosts on both paths. Moving to Core 2 alone worked. With a 1400-byte backup link, large downloads stalled when we also prohibited outer fragmentation and suppressed ICMP feedback. Reducing the tenant host MTU from 1450 to 1350 bytes restored transfers while the restricted link remained in use.

## 1. How we isolated the cause

We served a short message and a 4 MiB dataset over HTTP. At each stage we downloaded the dataset locally on the server, then tested the message and dataset from the other Research host. We repeated each check three times. A download had to return HTTP 200 and match the expected byte count and SHA-256 digest.

We lowered the Core 2 link towards Edge A from 1500 to 1400 bytes. The default run allowed outer fragmentation. In the controlled black-hole run, we set the outer IPv4 Don't Fragment flag and suppressed Core 2's ICMP fragmentation-needed messages. We changed these two conditions together, so this comparison cannot isolate their individual effects. The separate C6 protection rule concerns VXLAN traffic on UDP port 4789. The experiment itself suppressed ICMP feedback.

## 2. What we measured

Each cell shows successful remote dataset transfers and the median time in seconds for successes. Local dataset downloads and remote short requests passed 3/3 at every stage in both runs. The C4 guard and C5 warning agreed in both runs.

| Stage | Default | Black hole | MTU alerts | Host writes, first / repeat |
|---|---|---|---|---|
| Primary | 3/3 · 0.0158 | 3/3 · 0.0122 | No | — |
| Backup | 3/3 · 0.0135 | 3/3 · 0.0143 | No | — |
| Reduced | 3/3 · 0.0200 | 0/3 · no median | Yes | — |
| Mitigated | 3/3 · 0.0119 | 3/3 · 0.0129 | No | 6 / 0 |
| Recreated | 3/3 · 0.0143 | 0/3 · no median | Yes | — |
| Repaired | 3/3 · 0.0139 | 3/3 · 0.0134 | No | 2 / 0 |

In the [raw black-hole measurements](../results/curveball/20261230T102439Z-blackhole.jsonl), all six failed requests returned HTTP status 200 but recorded zero body bytes and timed out after 8.01–8.02 seconds. A check that only read the HTTP status would have missed this failure. The same server delivered the file locally while all three remote transfers timed out. The short request still worked across the network. Repeating the fault produced the same result. This points to a size-dependent path problem. The default run alone would have missed the application failure. Its successful transfers do not identify exactly how the network handled oversized packets.

## 3. Finding the boundary

The largest passing outer IPv4 ICMP payload on the reduced path was 1372 bytes. A 1373-byte payload failed. Adding the 20-byte IPv4 and 8-byte ICMP headers gives a 1400-byte path MTU. Our IPv4 VXLAN topology adds another 50 bytes to a tenant IP packet, leaving 1350 bytes for that packet. The observed inner boundary agreed with the calculation. A 1322-byte payload passed and 1323 failed during both fault stages.

After repair, the host MTU limited the inner tests to 1322 bytes of payload. Larger inner sizes were not tested. Outer probes at 1373 and 1472 still failed, confirming that the restricted path remained in place.

## 4. Applying and verifying the fix

[ADR 007](../docs/adr/007-research-mtu.md) compares increasing link capacity with reducing host MTU. C1 validated a 1400-byte minimum underlay and a 1350-byte host target. C4 checked link and tunnel capacity, planned the changes, called the C2 API and verified the resulting state. All three tenants share the path, so the first application changed six hosts. Running the same policy again wrote nothing.

We then restored the unsafe 1450-byte setting on the two Research hosts as a test. The C4 guard and C5 monitor both alerted again. The C5 warning initially identified building, research and startup. On recurrence it narrowed the warning to “ALERT MTU: smallest core2 link is 1400, too small for research. Large transfers may stall”. The experiment called C4 to repair those two hosts. Repeating the application made zero writes. The monitor provided detection and the pipeline performed the repair.

C4 checks passed at every stage. After repair, six connectivity checks and 30 isolation checks passed. On returning to Core 1 with the smaller host MTU, the dataset passed 3/3 in both runs. The file tests covered Research hosts only.

## 5. Reflection

Our original small pings showed that a path was reachable. A 56-byte ping could still pass when the research workload failed. We now compare the configured MTU with path capacity and verify the result with boundary probes and a real file transfer. The most useful finding was that all default transfers succeeded despite the warning. Checking only those transfers would have given us too much confidence in the backup.

## Evidence

- [Full test summary](../results/all/20261230T100316Z/summary.md) and [C2 MTU API demonstration](../results/all/20261230T100316Z/09-C2.txt)
- Default run [table](../results/curveball/20261230T102104Z-default.md), [measurements](../results/curveball/20261230T102104Z-default.jsonl) and [log](../results/all/20261230T100316Z/16-CURVEBALL.txt)
- Black-hole run [table](../results/curveball/20261230T102439Z-blackhole.md), [measurements](../results/curveball/20261230T102439Z-blackhole.jsonl) and [log](../results/all/20261230T100316Z/17-CURVEBALL.txt)

## AI assistance

ChatGPT helped with the experiment design, code review, test checks and drafting this report and ADR from the supplied Docker output. The project template also credits Claude with reviewing the code, correcting interface names, extending the policy to all tenants and adding the black-hole mode.
