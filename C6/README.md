# TerasHub C6: security

## Run (PowerShell, container `terashub`, no other lab running)

    docker exec terashub python3 C6/protect.py
    docker exec terashub python3 C6/security_audit.py

The container needs `iptables` (see the Dockerfile).

- `protect.py` attacks the CCTV from core1, adds the firewall rule, attacks again, checks that
  normal traffic still works, then shows that a forged source address bypasses the rule.
  A good run ends with `PASS C6 protection`.
- `security_audit.py` checks the VNIs, same-tenant connectivity and tenant isolation.
  A good run ends with `OVERALL SECURITY AUDIT: PASS`.

## Documents

- Threat list: [SECURITY_RISK_ASSESSMENT.md](SECURITY_RISK_ASSESSMENT.md)
- Decision record: [ADR 006](../docs/adr/006-security-protection.md)
- Results: `results/C6/`

## Limits

The rule checks only the source address. It does not authenticate or encrypt traffic, and it is
applied by `protect.py`, not by the normal network build.

## AI use

ChatGPT helped prepare the audit code and the first risk assessment. Claude helped write
`protect.py` and redraft the risk assessment, ADR 006 and this guide. We ran the tests in our own
Mininet environment.
