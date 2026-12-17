# ADR 002 - Network Intent Validation Using YANG

**Component:** C1 - Intent with a Schema
**Status:** Implemented and tested

## 1. Context

Teras Hub requires three isolated tenant networks. The software
start-up and university research group share the same IP subnet,
while building management requires a separate network.

We need to prevent incorrect configurations from reaching the
network and potentially compromising tenant isolation.

## 2. Options Considered

### Option A - Separate YANG-formatted intent

Maintain a dedicated YANG-formatted configuration file and
translate it into the format required by the network implementation.

### Option B - Shared JSON intent with YANG validation

Maintain a shared JSON configuration file and validate it against
a custom YANG model before deployment.

## 3. Decision and Evidence

We selected Option B because it allows C1 and C2 to use a
consistent configuration format and reduces configuration duplication.

We implemented teras-hub.yang and validate.py using yanglint.

The validation rules include:

- Unique tenant names and VXLAN identifiers.
- Valid VNI range from 1 to 16777215.
- Three required tenants.
- Shared subnet for startup and research.
- Separate subnet for building management.
- Correct host assignments and address blocks.

### Actual Test Results

| Test | Result | Status |
|------|--------|--------|
| YANG compilation | No errors | PASS |
| Valid intent | Exit code 0 | PASS |
| Duplicate VNI | Exit code 1 | PASS |
| Automated tests | 15/15 passed | PASS |
| Test execution time | 0.296 seconds | Recorded |

The invalid configuration assigned VNI 101 to both startup and
research. The YANG validator rejected the configuration because
it violated the VNI uniqueness constraint.

The automated tests also confirmed that invalid intent prevents
a simulated C2 entry point from being executed.

Evidence: [C1 Validation Results](../../results/c1-validation.txt)

## 4. Consequences and Trade-offs

YANG validation introduces additional dependencies and requires
the schema to be maintained whenever network requirements change.

The current model supports three predefined tenants. Adding another
tenant would require updates to the YANG model, network implementation
and automated tests.

We would reconsider the configuration structure if Teras Hub
requires dynamic tenant provisioning in the future.
