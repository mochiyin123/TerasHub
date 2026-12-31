#!/bin/bash
set -eu
cd "$(dirname "$0")"
for tool in python3 yanglint; do
    command -v "$tool" || { echo "Missing $tool"; exit 1; }
done
case "${1:-}" in
  --quick) ;;
  --live)
    for tool in mn ip ping ovs-vsctl iptables; do
        command -v "$tool" || { echo "Missing $tool"; exit 1; }
    done
    python3 -c 'import mininet.net'
    ovs-vsctl --timeout=5 show >/dev/null || service openvswitch-switch start
    ovs-vsctl --timeout=5 show
    python3 -c 'import sys; sys.path.insert(0,"C2"); import c2; c2.preflight()'
    set -- ;;
  *) echo "Use --quick or --live"; exit 1 ;;
esac
exec python3 -u run_all.py "$@"
