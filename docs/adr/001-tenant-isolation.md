# ADR: VXLAN-Based Tenant Isolation

* Status: Proposed
* Component: C2 – Underlay and Tenant Overlays

## Context

Teras Hub supports a software startup, a university research group, and building-management systems. The startup and research group may use overlapping IP address ranges. Building systems such as CCTV and door controllers must remain isolated from tenant networks.

## Decision

Use separate VXLAN Network Identifiers (VNIs) for each tenant:

* Startup: VNI 101
* Research: VNI 102
* Building: VNI 103

The startup and research tenants use the same IPv4 subnet to demonstrate that overlapping addresses can exist in separate tenant overlays. The building network uses a separate subnet and VNI.

The underlay uses Core1 and Core2 to provide alternative paths between the edge switches. The C2 implementation will provide reusable topology and verification functions for integration with the group's API and automation work.

## Consequences

* Separate VNIs provide logical separation between tenant overlays.
* Overlapping tenant IP addresses can be used without requiring unique addresses across all tenants.
* Building-management traffic has a separate overlay from startup and research traffic.
* Underlay connectivity and alternative paths must be tested.
* Isolation and connectivity claims must be supported by test evidence.

## Validation

The implementation will be validated using:

* Same-tenant connectivity tests.
* Cross-tenant isolation tests.
* Building-network isolation tests.
* 30 directed connectivity probes.
* Core 1 failure, Core 2 failover and Core 1 recovery tests



All live C2 validation checks passed. Detailed results are recorded in evidence/C2-live-test-2026-12-17.log.



## References

* RFC 7348 – Virtual eXtensible Local Area Network (VXLAN).

