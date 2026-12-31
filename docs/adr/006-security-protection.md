# ADR 006: Protecting the VXLAN tunnels from the underlay

- Status: Accepted
- Component: C6
- Owner: Yan Ping

## 1. What did we have to decide, and why does it matter?

VXLAN does not check who sends a packet. In our test, core1 created its own tunnel end with VNI 103
and reached the CCTV. No outsider may reach the building systems, so tenant VNIs alone are not enough.

## 2. Which options did we consider?

1. **Firewall on each edge:** accept UDP port 4789 only from the other edge's address.
2. **IPsec between the edges:** authenticate and encrypt the tunnel traffic.

## 3. What did we choose, and what is the evidence?

We chose option 1. It is two rules, is easy to explain, and works with both core paths.

- Without the rule the attacker got 3 of 3 replies from the CCTV.
- With the rule the attacker got 0 of 3, and edge A counted the dropped packets.
- Same-tenant traffic passed through core1 and core2, and tenant isolation passed.

Evidence: `results/C6/c6-protection-20261228T210502Z.txt`

## 4. What does it cost, and what would make us change it?

- **It can be bypassed.** When the attacker forged edge B's address, the CCTV answered 3 of 3 pings.
- It does not encrypt, so a compromised core can still read traffic.
- The rule is applied by `C6/protect.py` only. It is not yet part of the normal network build.
- A new edge would need the rules updated.

We would move to IPsec if the cores cannot be trusted. It needs key management, adds packet
overhead (so the MTU must be reviewed) and we have not built or tested it.

## 30 December repeat

The [filter demonstration](../../results/all/20261230T100316Z/14-C6.txt) again showed the source-address limitation. The [audit](../../results/all/20261230T100316Z/15-C6.txt) confirmed VNI assignments, six connectivity checks and 30 directed isolation checks. These tests do not establish tunnel authentication.
