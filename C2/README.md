# Teras Hub | C2 underlay and tenant overlays

This is a standalone C2 component for WIC2005. The group address plan assumes student ID 23002158 owns 10.58.0.0/16 and fd00:2158::/32. Confirm the lowest full ID and add the member's name in the shared README.

## First run

Extract this folder into the directory shared with your course Linux container or VM. Run the commands in a Linux terminal inside that environment. Use Python 3.8+ with Mininet 2.3, running Open vSwitch daemons, iproute2, iputils-ping, sysctl, IPv6, Linux bridge and VXLAN support. Mininet needs permission to create namespaces and links. An ordinary Windows PowerShell session can only run the offline plan with python.

From the extracted TerasHub-C2 folder run

```bash
python3 c2.py plan
sudo python3 c2.py test
```

If the course container already runs as root, omit sudo. Allow roughly two minutes for the expected timeouts. The test creates the lab, verifies core1, disconnects the edge-A uplink to core1, checks core2, restores the link and verifies core1 again. It stops the network on exit. Only a completed run ending in PASS C2 live checks counts as a pass. Keep the actual UTC-stamped results/*.log and the matching intent file. A setup failure may occur before a log is opened. Save the terminal error in that case.

For interactive inspection start a fresh lab with

```bash
sudo python3 c2.py cli
```

At the mininet> prompt enter each line separately

```text
nodes
net
startup-h1 ping -c 3 10.58.1.20
research-h1 ping -c 3 10.58.1.20
startup-h1 python3 -c "import urllib.request as u; print(u.urlopen('http://10.58.1.20:8080', timeout=3).read())"
research-h1 python3 -c "import urllib.request as u; print(u.urlopen('http://10.58.1.20:8080', timeout=3).read())"
cctv-h1 ping -c 3 10.58.2.20
vta ip -d link show type vxlan
vta ip route get 10.58.255.2
core1 ip -s link show core1b
exit
```

Use test for the scripted failure exercise. CLI mode is for inspection and does not poll link health. Stop one instance before starting another. If OVS is unavailable, check that ovs-vsctl show works in the course environment and that python3 can import mininet. If creating a VXLAN link returns Operation not supported or Operation not permitted, check the course VM kernel and container permissions.

## Reading the topology

Each diagram edge is a pair. thA and thB are Open vSwitch access switches. vta and vtb are Linux tunnel endpoints in separate namespaces. This keeps each edge's routing table independent. Each OVS access port connects only to its corresponding local tunnel-facing port through an access VLAN. A separate Linux bridge per tenant connects that port to one VXLAN device. The local tags stay at the edge. The routed links carry VXLAN over IPv4 UDP port 4789. The endpoint MTU is 1450 for a 1500-byte underlay.

| Tenant | Host A | Host B | IPv4 A and B | IPv6 prefix | Local VLAN | VNI |
|---|---|---|---|---|---|---|
| Start-up | startup-h1 | startup-h2 | 10.58.1.10 and .20 | fd00:2158:1::/64 | 10 | 101 |
| Research | research-h1 | research-h2 | 10.58.1.10 and .20 | fd00:2158:1::/64 | 20 | 102 |
| Building | cctv-h1 | door-h2 | 10.58.2.10 and .20 | fd00:2158:2::/64 | 30 | 103 |

IPv4 tenant prefixes are /24. IPv6 endpoints end in ::10 and ::20. The two tunnel addresses are 10.58.255.1 and 10.58.255.2. The four /30 transit networks start at 10.58.0.0, .4, .8 and .12. Only the Linux core routers forward between transit links.

## What the evidence means

- Each right-hand endpoint serves its name on TCP 8080. The two requests to 10.58.1.20 should return startup-h2 and research-h2 respectively. A ping alone cannot identify the responder.
- The building pair provides a positive control before testing door-h2 from all four other hosts. The test adds an on-link route for the door address with a unique test source so a missing default gateway cannot by itself explain denial.
- Each host has a unique secondary IPv4 address in 10.58.99.0/24 for testing only. All six use the same on-link test prefix in separate overlays. Each phase expects six successful same-tenant directed pings and 24 unsuccessful cross-tenant pings. These are intended outcomes. Review the live logs for observations.
- Both edges' next hops and the selected core's outgoing packet counter are recorded around tenant requests. Lab.reconcile checks path-specific reachability on demand and replaces both endpoint routes if needed. This is a scripted C2 path test. The C3 owner still needs to implement and measure the two comparison methods. OVS access ports here face hosts and local VTEPs. An OpenFlow underlay comparison needs controlled uplinks on the routed path.
- For integration, the C1/C4 owner can validate intent.json with the group's YANG model before calling this component. Lab.build, Lab.primary_link, Lab.reconcile, verify and Lab.close are Python entry points. The standalone plan performs local consistency checks. The group still needs its YANG validation, live diff, idempotent API pipeline and drift detection.

## AI use

ChatGPT helped prepare the C2 topology, addressing, automated checks, documentation and proposed ADR. The group must review this proposal, run the network, and record its own decisions and measurements.
