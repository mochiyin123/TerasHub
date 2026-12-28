
# TerasHub | C6 security assessment and tenant isolation audit

C6 assesses security risks in the TerasHub multi-tenant network and
demonstrates the existing tenant-isolation protection.

It checks the VXLAN VNI assignments on both tunnel endpoints and
tests whether tenants can communicate only with their own paired hosts.

The implementation uses the existing C1, C2 and C4 components.
Python 3.8+ and the project's Mininet, Open vSwitch and Linux networking
environment are required.

## Quick demonstration

From PowerShell, run:

```bash
docker exec terashub python3 C6/security_audit.py
```

The script validates the network intent, starts a fresh Mininet lab,
performs the security checks, saves the results and stops the network.

Only a completed run ending in OVERALL SECURITY AUDIT: PASS
counts as a successful demonstration.

## How it works

### 1. VXLAN tenant separation

The three tenants use different VXLAN Network Identifiers (VNIs).

| Tenant | VNI |
|---|---:|
| Startup | 101 |
| Research | 102 |
| Building | 103 |

security_audit.py reads the actual VXLAN interface configuration
on both tunnel endpoints, vta and vtb.

It compares the observed VNI assignments against the expected values.

Both endpoints must have the correct assignments for this check to pass.

### 2. Same-tenant connectivity

The audit calls the existing C2 connectivity verification function.

It checks IPv4 and IPv6 communication between the paired hosts
belonging to the same tenant.

There are six expected successful connectivity tests.

### 3. Cross-tenant isolation

The audit calls the existing C2 tenant-isolation verification function.

It tests communication between different tenant hosts using their
unique secondary test addresses.

Communication within the same tenant is expected to succeed.
Communication between different tenants is expected to be blocked.

There are 30 directed isolation tests.

The audit reports the failed source and destination pairs if any
unexpected communication occurs.

## Security protection

The underlying tenant-isolation protection is implemented in C2
using OVS VLAN access-port tagging and separate VXLAN VNIs.

C6 does not replace or modify that implementation. It provides a
security audit that checks whether the existing protection behaves
as expected.

The audit also uses the existing C4 VXLAN-reading helper to inspect
the live interface configuration.

## Security risk assessment

The main risks identified are:

| ID | Threat | Likelihood | Impact |
|---|---|---|---|
| R1 | Cross-tenant communication | Medium | High |
| R2 | Incorrect or duplicated VNI | Medium | High |
| R3 | Unauthorized or incorrect path changes | Medium | High |
| R4 | Failure to detect isolation problems | Medium | Medium |

These are qualitative project assessments rather than measured
incident probabilities.

See `SECURITY_RISK_ASSESSMENT.md` for the detailed risk descriptions
and mitigation measures.

## What the evidence means

The audit saves its results in:

`results/C6/c6-security-<timestamp>.json`

The JSON file includes:

- Actual and expected VNI assignments.
- VNI verification results for both edges.
- Same-tenant connectivity results.
- Cross-tenant isolation results.
- Overall security audit status.

The successful demonstration produced:

| Security check | Result |
|---|---:|
| Edge A VNI assignments | PASS |
| Edge B VNI assignments | PASS |
| Same-tenant connectivity | 6/6 passed |
| Cross-tenant isolation | 30/30 passed |

Overall security audit: PASS.

These results demonstrate the tested tenant-isolation behaviour
in the Mininet environment. They do not establish protection against
every possible security threat.

## Limitations

- C6 audits the existing C2 tenant-isolation implementation rather
  than introducing a separate enforcement mechanism.
- The tests cover the configured tenants and test addresses.
- Authenticated management access is not implemented by this audit.
- A successful audit does not guarantee that every possible security
  vulnerability has been eliminated.

## AI use

ChatGPT helped prepare the security audit code, risk assessmentband troubleshooting explanations.

The team ran the security audit in its own Mininet environment.
The observed test results were saved as JSON evidence.