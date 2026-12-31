# ADR 002 – Network Intent Validation Using YANG

- Component: C1 – Intent with a Schema
- Status: Implemented and tested
- Owner: Nariesya

## 1. Context

Teras Hub requires three isolated tenant networks. The software start-up and university research group share the same IP subnet, while building management requires a separate network.

Incorrect network configurations, such as duplicate VXLAN Network Identifiers (VNIs), could compromise tenant isolation. Therefore, network intent must be validated before deployment.

## 2. Options Considered

### Option A – Separate Configuration Formats

Maintain a dedicated YANG-compatible configuration file and translate it into the JSON format required by the network implementation.

This approach provides structured validation but introduces additional translation logic and increases the risk of inconsistencies between configuration files.

### Option B – Shared JSON Intent with YANG Validation

Maintain a single JSON intent file shared by C1 and C2 and validate it against a custom YANG model before deployment.

This approach reduces configuration duplication and allows the same network intent to be used for validation and topology creation.

## 3. Decision and Evidence

Option B was selected because it provides a consistent configuration format, simplifies maintenance and reduces the risk of configuration inconsistencies.

The implementation consists of the following files:

- [intent.json](../../C1/intent.json) – Defines the desired network configuration.
- [teras-hub.yang](../../C1/teras-hub.yang) – Defines the network validation rules.
- [validate.py](../../C1/validate.py) – Validates the configuration using yanglint.
- [test_c1.py](../../C1/test_c1.py) – Performs automated validation tests.

The validation rules include:

- Unique tenant names and VXLAN identifiers.
- Valid VNI range from 1 to 16777215.
- Exactly three predefined tenants.
- A shared subnet for the startup and research tenants.
- A separate subnet for building management.
- Correct host assignments and ordering.
- Valid group IPv4 and IPv6 address blocks.

### Experimental Results

The following results were recorded during the integrated testing conducted on 30 December 2026.

| Test | Result | Status |
|---|---|---|
| Valid network intent | Exit code 0 | PASS |
| Duplicate VNI rejection | Exit code 1 | PASS |
| Automated validation tests | 15/15 passed | PASS |
| Test execution time | 0.313 seconds | Recorded |

An invalid configuration was created by assigning VNI 101 to both the startup and research tenants. The YANG validator rejected the configuration because it violated the VNI uniqueness constraint.

The automated tests also confirmed that invalid network intent prevents a simulated C2 entry point from being executed.

### Supporting Evidence

- [Valid intent verification](../../results/all/20261230T100316Z/01-C1.txt)
- [Duplicate VNI rejection](../../results/all/20261230T100316Z/02-C1.txt)
- [Automated validation tests](../../results/all/20261230T100316Z/03-C1.txt)
- [Earlier C1 validation results](../../results/c1-validation.txt)

## 4. Consequences and Trade-offs

### Advantages

- Prevents invalid network configurations from reaching the deployment stage.
- Reduces configuration duplication between C1 and C2.
- Improves configuration consistency and maintainability.
- Supports automated validation before network changes.

### Limitations

- Requires additional dependencies, including yanglint.
- Requires the YANG model to be maintained whenever network requirements change.
- The current model supports only three predefined tenants.
- Schema validation cannot guarantee that the running network matches the intended configuration. Runtime verification is handled by C4.

The current approach should be reconsidered if Teras Hub requires dynamic tenant provisioning or additional network services. Supporting these changes would require updates to the YANG model, network implementation and automated tests.