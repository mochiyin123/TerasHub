# Teras Hub (WIC2005 mini-project, Group 9)

An emulated building network for three tenants: a start-up, a research group that uses the same IP
addresses, and the building's own systems (CCTV and doors). Every tenant has its own VXLAN tunnel over two
core routers, and changes go through code: check, plan, apply, verify.

## Verified run · 30 December 2026

The [full suite](results/all/20261230T100316Z/summary.md) passed 17/17 checks in a Docker Mininet lab. The suite checks expected failures as well as successful operations. The run directory uses UTC. Earlier dated logs are retained for comparison. Mininet warned that it could not set resource limits in the live runs. Treat timings as observations from this lab, since host load may affect them.

| Part | Main observation | Evidence |
|---|---|---|
| C1 | Valid intent accepted, duplicate VNI rejected and 15 tests passed | [Rejection](results/all/20261230T100316Z/02-C1.txt) · [Tests](results/all/20261230T100316Z/03-C1.txt) |
| C2 | Three tenant identities, both address families and 30 directed probes checked on primary, backup and failback | [Network](results/all/20261230T100316Z/08-C2.txt) · [MTU API](results/all/20261230T100316Z/09-C2.txt) |
| C3 | Both methods recovered 10/10 core failures and 0/10 single-link cuts. Mean estimated core outage was 5.0 ms for routing and 6.5 ms for OpenFlow | [40 trials](results/C3/c3-20261230T100555Z.csv) |
| C4 | Repeating the same request caused no route writes. A deliberate one-edge change was detected and repaired | [Live pipeline](results/all/20261230T100316Z/11-C4.txt) |
| C5 | The monitor ignored a short glitch, recovered a sustained cable cut through C4 and enforced the switch limit | [Monitor](results/all/20261230T100316Z/12-C5.txt) · [MTU warning](results/all/20261230T100316Z/13-C5.txt) |
| C6 | The source filter blocked the unexpected address but could be bypassed with a forged trusted address. The audit passed its connectivity, isolation and VNI checks | [Filter limits](results/all/20261230T100316Z/14-C6.txt) · [Audit](results/all/20261230T100316Z/15-C6.txt) |
| Curveball | Both alarms detected the reduced path. With fragmentation and feedback blocked, large transfers went from 0/3 to 3/3 after each repair | [Report](Curveball/REPORT.md) · [Default](results/curveball/20261230T102104Z-default.md) · [Black hole](results/curveball/20261230T102439Z-blackhole.md) |

The C3 comparison uses a separate lab. The main topology installs one active route per edge. C5 requests a coordinated change through C4. The C6 protection demonstration and the curveball MTU policy are separate exercises and do not run automatically on a plain C2 build.

## Rebuild and test

Use Docker Desktop in Linux container mode on a dedicated lab machine. From the extracted project root, run the following in PowerShell. The container needs privileged access for Mininet. Use a trusted image and run one experiment at a time. The commands create a fresh container and leave existing containers alone.

```powershell
$container = "teras-g9-" + (Get-Date -Format "yyyyMMddHHmmss")
docker build -t teras-g9-lab .
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
docker run -dit --privileged --name $container -v "${PWD}:/TerasHub-Repo" teras-g9-lab
if ($LASTEXITCODE -ne 0) { throw "Container startup failed" }
docker exec $container bash check-docker.sh --quick
if ($LASTEXITCODE -ne 0) { throw "Check the offline logs" }
docker exec $container bash check-docker.sh --live
Write-Output $LASTEXITCODE
```

The quick run covers seven offline checks. The full run repeats those checks and adds ten live checks. Allow about 26 minutes. The runner writes a new timestamped folder under `results/all/` on the mounted project. A successful suite exits 0. For the individual curveball commands, exit 2 is expected for the default control where the alarm fires and files arrive. Exit 0 is expected for the black-hole reproduction and recovery. Exit 3 means inconclusive evidence.

For one component, use `docker exec $container python3 run_all.py --only C5` with the appropriate part name. Replace the example container name `terashub` in component guides with your container name.

## The parts

| Part | Folder | Owner | Decision record |
|---|---|---|---|
| C1 Intent and YANG model | [C1](C1/README.md) | Nariesya | [002](docs/adr/002-intent-validation.md) |
| C2 Network and tenants | [C2](C2/README.md) | Amy | [001](docs/adr/001-tenant-isolation.md) |
| C3 Failover, two ways | [C3](C3/README.md) | Aiman | [004](docs/adr/004-failover-method.md) |
| C4 Safe change pipeline | [C4](C4/LIVE.md) | Nariesya | [003](docs/adr/003-live-path-control.md) |
| C5 Monitoring and recovery | [C5](C5/README.md) | Yan Ping | [005](docs/adr/005-monitoring-and-automatic-recovery.md) |
| C6 Security | [C6](C6/README.md) | Yan Ping | [006](docs/adr/006-security-protection.md) |
| Curveball: packet size on Core 2 | [Curveball](Curveball/README.md) | Everyone | [007](docs/adr/007-research-mtu.md) |

`C1/intent.json` is the main intent file. Test results are in `results/` and `evidence/`.

## Address block

Nariesya has the lowest student ID in the group. Her ID ends in 2158. The last two digits give IPv4 block `10.58.0.0/16` and the four digits give IPv6 block `fd00:2158::/32`. Startup and Research share `10.58.1.0/24` on VNIs 101 and 102. Building uses `10.58.2.0/24` on VNI 103.

## How we work

We meet on Google Meet or in person. We coordinate tasks and test requests through WhatsApp and share changes through GitHub. The owner table identifies the component leads. Decision records explain the options, evidence and limitations of each technical choice.

When we disagree, each person explains their preferred option and the trade-offs. We check the project requirements and compare the options using the same lab test where possible. We discuss the results and aim to agree as a group. If we still disagree, we vote. For a tie, we ask the lecturer for guidance. We record the decision and reasoning in the relevant ADR.

## AI use

- ChatGPT assisted with the C1 schema, C2 topology and checks, C4 pipeline and mock API, early C5 and C6 drafts, curveball testing, review of results and project documentation.
- Claude helped with the C3 test and ADR 004, C5 monitor changes, C6 documentation and code, curveball changes, the suite runner and the initial README.

The measurements in this report come from the saved Docker run. AI assistance included drafting and reviewing the documentation.
