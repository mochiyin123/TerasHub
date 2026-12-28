
# TerasHub Security Risk Assessment

## 1. Introduction

This document identifies the main security risks in the TerasHub
multi-tenant network and evaluates their likelihood and impact.

The assessment focuses on tenant isolation, VXLAN configuration,
network path management and security monitoring.

Likelihood and impact ratings are qualitative project assessments,
not measured incident probabilities.

## 2. Risk Assessment Matrix

| ID | Security Threat | Likelihood | Impact | Risk Level |
|---|---|---|---|---|
| R1 | Cross-tenant communication caused by incorrect network isolation | Medium | High | High |
| R2 | Incorrect or duplicated VXLAN Network Identifier (VNI) | Medium | High | High |
| R3 | Unauthorized or incorrect underlay path changes | Medium | High | High |
| R4 | Failure to detect network isolation problems | Medium | Medium | Medium |

## 3. Risk Details and Mitigation

### R1: Cross-Tenant Communication

**Description:**

A configuration mistake could allow one tenant to communicate
with another tenant's devices and access network resources that
should remain isolated.

**Potential impact:**

- Exposure of tenant information.
- Unauthorized access to another tenant's network.
- Loss of network confidentiality.

**Existing protection:**

- Separate OVS VLAN access-port assignments.
- Separate VXLAN VNIs for each tenant.
- Cross-tenant connectivity tests.

**Mitigation:**

Run the C6 security audit to verify that same-tenant communication
works while cross-tenant communication remains blocked.

### R2: Incorrect VXLAN Configuration

**Description:**

An incorrect or duplicated VNI could cause traffic to be associated
with the wrong tenant.

**Potential impact:**

- Tenant traffic mixing.
- Loss of network separation.
- Unintended access between tenants.

**Existing protection:**

- Unique VNI assignments: 101, 102 and 103.
- C4 checks the actual VXLAN configuration against expected values.

**Mitigation:**

Check VNI assignments on both VXLAN tunnel endpoints and stop
the audit if the actual assignments do not match expectations.

### R3: Unauthorized or Incorrect Path Changes

**Description:**

An unauthorized or incorrect network path change could disrupt
traffic or affect communication between the network endpoints.

**Potential impact:**

- Network disruption.
- Unexpected routing behaviour.
- Reduced availability.

**Existing protection:**

- C4 CHECK, PLAN, APPLY and VERIFY pipeline.
- Path selection restricted to configured Core 1 and Core 2.
- Health checks before recovery.

**Mitigation:**

Require route changes to go through the existing C4 pipeline
and verify both edge routes after every change.

**Remaining limitation:**

The current demonstration does not implement authenticated
multi-user management access. Management access control remains
an area for future improvement.

### R4: Failure to Detect Isolation Problems

**Description:**

An isolation problem may remain unnoticed if the network is not
regularly tested.

**Potential impact:**

- Security configuration errors may go undetected.
- Longer time before problems are identified.

**Existing protection:**

- C5 network monitoring.
- C6 tenant-isolation audit.
- CSV and JSON test evidence.

**Mitigation:**

Run the security audit after relevant network configuration
changes and retain the test evidence.

## 4. Security Testing Results

The C6 security audit was executed using a live Mininet network.

| Test | Expected Result | Actual Result |
|---|---|---|
| Edge A VNI assignments | Correct | PASS |
| Edge B VNI assignments | Correct | PASS |
| Same-tenant connectivity | Allowed | 6/6 PASS |
| Cross-tenant communication | Blocked | 30/30 PASS |

Overall result: PASS

Evidence:

`results/C6/c6-security-20261228T190002Z.json`

## 5. Conclusion

The security audit demonstrated that the tested TerasHub tenant
isolation configuration worked as expected.

The three tenants used separate VXLAN VNIs, same-tenant
connectivity was successful, and all 30 cross-tenant isolation
tests passed.

The audit provides a repeatable way to check the existing
security protection and identify potential configuration errors.

Further improvements could include authenticated management
access and continuous security monitoring.
