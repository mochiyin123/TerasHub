C2 Evidence – Teras Hub Network Topology



Live Test Evidence



File: C2-live-test-2026-12-17.log



The log records the successful execution of the C2 Mininet topology and its network validation tests.



**Tests Demonstrated**:

1\. \*\*Tenant connectivity:\*\* Startup, research and building tenants successfully communicate with their respective hosts.

2\. \*\*IPv4 and IPv6:\*\* Connectivity is verified using both IP address families.

3\. \*\*Tenant isolation:\*\* Different tenants cannot communicate with one another.

4\. \*\*Directed connectivity checks:\*\* All 30 directed probes produce the expected results.

5\. \*\*Backup path:\*\* When the primary Core 1 path is unavailable, the network selects Core 2.

6\. \*\*Recovery:\*\* After Core 1 is restored, the network selects Core 1 again.



**Test Result:**

PASS C2 live checks



The final test confirms successful connectivity, tenant isolation, backup-path operation and recovery.

