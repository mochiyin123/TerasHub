# ADR 001: VXLAN-Based Tenant Isolation

* Status: Implemented and tested
* Component: C2 – Underlay and Tenant Overlays

## Context

Teras Hub supports a software startup, a university research group, and building-management systems. The startup and research group may use overlapping IP address ranges. Building systems such as CCTV and door controllers must remain isolated from tenant networks.

The network requires a tenant-isolation approach that supports separate logical networks, overlapping IP addresses, and connectivity across two alternative underlay paths.

## Options Considered

### Option 1: VLAN-Based Tenant Isolation

Each tenant would be assigned a separate VLAN:

* Startup: VLAN 101
* Research: VLAN 102
* Building: VLAN 103

**Advantages:**
* Relatively simple to configure and manage.
* Widely supported by network switches.
* Provides Layer 2 separation between tenant networks.
* Can support overlapping IP addresses when separate routing contexts are maintained.

**Disadvantages:**
* Uses a 12-bit VLAN identifier, with 4094 usable VLAN IDs.
* Extending VLANs across larger or distributed Layer 2 environments can introduce additional complexity.
* Overlapping IP addresses require appropriate routing separation, such as separate VRFs, when communication is routed.

### Option 2: VXLAN-Based Tenant Isolation

Each tenant would be assigned a separate VXLAN Network Identifier (VNI):

* Startup: VNI 101
* Research: VNI 102
* Building: VNI 103

**Advantages:**
* Provides a 24-bit VNI space, supporting a much larger number of logical networks.
* Provides isolated Layer 2 overlays over a shared IP underlay.
* Supports overlapping IP address ranges in separate tenant overlays when their routing domains remain isolated.
* Supports the separation of building-management traffic from other tenants.
* Allows tenant overlays to operate across an IP-based underlay.

**Disadvantages:**
* Requires VXLAN tunnel configuration and additional network components.
* Adds encapsulation overhead, requiring appropriate MTU configuration.
* Requires additional verification of overlay connectivity and underlay paths.

## Decision

**Option 2: VXLAN-Based Tenant Isolation is selected.**

Separate VNIs will be used for each tenant:

* Startup: VNI 101
* Research: VNI 102
* Building: VNI 103

The startup and research tenants use the same IPv4 subnet to demonstrate that overlapping addresses can exist in separate tenant overlays. The building network uses a separate subnet and VNI to isolate building-management systems.

The underlay uses Core1 and Core2 to provide alternative paths between the edge switches. The C2 implementation provides reusable topology and verification functions for integration with the group's API and automation work.

VXLAN is selected because it provides a scalable overlay architecture that meets the project's tenant-isolation and overlapping-address requirements.

## Consequences

* Separate VNIs provide logical separation between tenant overlays.
* Overlapping tenant IP addresses can be used without requiring unique addresses across all tenants, provided their routing domains remain isolated.
* Building-management traffic has a separate overlay from startup and research traffic.
* VXLAN encapsulation introduces additional MTU requirements.
* Underlay connectivity and alternative paths must be tested.
* Isolation and connectivity claims must be supported by test evidence.

## Validation

The implementation was validated using:

* Same-tenant connectivity tests.
* Cross-tenant isolation tests.
* Building-network isolation tests.
* 30 directed connectivity probes.
* Core 1 failure, Core 2 failover and Core 1 recovery tests.

All live C2 validation checks passed. Detailed results are recorded in `evidence/C2-live-test-2026-12-17.log`.

## References

* RFC 7348 – Virtual eXtensible Local Area Network (VXLAN).
