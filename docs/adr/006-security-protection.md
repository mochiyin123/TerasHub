
# ADR 006: Tenant Isolation Security Protection

- Status: Accepted
- Date: 2026-12-29
- Decision owner: C6

## Context

TerasHub is a multi-tenant network supporting Startup, Research,
and Building tenants.

Each tenant must be separated so that devices belonging to different
tenants cannot communicate with one another.

Incorrect VLAN or VXLAN configuration could cause traffic leakage
between tenants.

C6 is responsible for assessing these security risks and demonstrating
that the existing tenant-isolation protection works correctly.

## Decision

The project uses the existing OVS VLAN tagging and VXLAN Network
Identifier (VNI) separation implemented in C2.

Each tenant has a unique VNI:

| Tenant | VNI |
|---|---:|
| Startup | 101 |
| Research | 102 |
| Building | 103 |

C6 introduces an independent security audit to verify the actual
VXLAN assignments and test tenant connectivity and isolation.

The audit checks both VXLAN tunnel endpoints.

## Security Protection

The implemented protection consists of:

1. Separate OVS VLAN access-port assignments.
2. Unique VXLAN VNIs for each tenant.
3. Same-tenant connectivity verification.
4. Cross-tenant isolation verification.
5. Security evidence saved in JSON format.

The audit does not modify network configuration. It checks the
existing protection and reports any failed tests.

## Security Risk Assessment

The main risks identified are:

- Cross-tenant communication caused by incorrect isolation.
- Incorrect or duplicated VXLAN VNI configuration.
- Unauthorized or incorrect network path changes.
- Failure to detect tenant-isolation problems.

The likelihood and impact ratings are qualitative assessments
for this project.

See `C6/SECURITY_RISK_ASSESSMENT.md` for the detailed assessment.

## Verification Results

The security audit was executed using a live Mininet network.

| Verification | Result |
|---|---:|
| Edge A VNI assignments | PASS |
| Edge B VNI assignments | PASS |
| Same-tenant connectivity | 6/6 PASS |
| Cross-tenant isolation | 30/30 PASS |

Overall security audit: PASS

The results confirmed that:

- Both VXLAN endpoints used the expected VNI assignments.
- Same-tenant communication was successful.
- All tested cross-tenant communication attempts were blocked.

## Evidence

Security audit implementation:

`C6/security_audit.py`

Risk assessment:

`C6/SECURITY_RISK_ASSESSMENT.md`

Test evidence:

`results/C6/c6-security-20261228T190002Z.json`

## Consequences

The security audit provides a repeatable way to verify the
existing tenant-isolation protection.

It also creates evidence that can be used to demonstrate
the security controls during the project presentation.

However, this implementation is an audit of the existing
network protection. It does not introduce authenticated
management access or protect against every possible security threat.

Future improvements could include authenticated management
access, access-control policies, and continuous security auditing.
