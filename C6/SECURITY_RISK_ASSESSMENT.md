# Teras Hub security risk assessment (C6)

Likelihood and damage are our own judgement, not measured rates.

| ID | What could go wrong | Likelihood | Damage | Protection and status |
|---|---|---|---|---|
| T1 | **Attacker:** a compromised core router joins the building tunnel (VNI 103) | Low | High: reaches CCTV and door systems, which no tenant or outsider may reach | Edges accept VXLAN only from the other edge's address. **Built and tested** |
| T2 | **Attacker:** as T1, but forging the other edge's address | Low | High: same as T1 | **Not protected.** Our test bypassed the rule. Needs authenticated tunnels, such as IPsec |
| T3 | **Attacker:** a compromised core reads tenant traffic | Low | High: VXLAN does not encrypt, so tenant data is exposed | **Not protected** (not tested). Needs encryption, such as IPsec |
| T4 | **Mistake:** two tenants are given the same VNI | Medium | High: tenants could be joined together | The C1 YANG check rejects the intent before it is applied (`results/c1-validation.txt`) |
| T5 | **Mistake:** a route is changed by hand | Medium | Medium: traffic takes the wrong path or stops | The C4 pipeline detects and repairs it when it runs (`results/c4-live-20261217T184306Z.txt`) |
| T6 | **Leaked password:** someone takes over a member's GitHub account | Low | High: they can change the intent or code, including removing the firewall rule | **Not built.** Recommended: two-factor login and a required review before merging |
| T7 | **Failure:** one edge-to-core cable is cut | Medium | High: tenants and building systems lose their connection between edges | Backup routes alone do not recover (ADR 004). The C5 monitor switched to core2 in our test (ADR 005) |

Anyone with administrator access to the machine running the lab controls the whole network.

## Demonstrated protection

Command: `python3 C6/protect.py`
Evidence: `results/C6/c6-protection-20261228T210502Z.txt`

| Test | Result |
|---|---|
| Attack on CCTV without the rule | 3 of 3 pings answered |
| Same attack with the rule | 0 of 3 pings answered |
| Same-tenant traffic with the rule, via core1 and core2 | Pass |
| Tenant isolation with the rule | Pass |
| Attack with a forged source address | 3 of 3 pings answered (rule bypassed) |
