# Teras Hub • C1 intent validation

Run these commands inside the Week 8 Linux environment from the extracted TerasHub-C1 folder. C1 needs Python 3.8+ and yanglint 2.x. pyang is optional for the tree view. C1 runs without root or a network.

## Quick demonstration

```bash
yanglint -v
python3 validate.py
python3 validate.py examples/duplicate-vni.json
echo $?
python3 test_c1.py
```

The valid case should exit 0. Both tenants share 10.58.1.0/24 with separate VXLAN identifiers. The bad file changes research from 102 to 101, already assigned to startup. Look for a unique VNI error and exit 1. A missing executable returns 2 and blocks further work. If yanglint is missing, use the same environment where you ran the Week 8 YANG exercises. No pip packages are needed. Run pyang -f tree teras-hub.yang for a view of the model.

## How it works

- intent.json is the desired state from the supplied C2 baseline. Its IPv4 and IPv6 allocations assume group block 2158. Host addresses are derived in C2 from the listed subnets and edge order.
- teras-hub.yang defines a keyed list with exactly three tenants because the present emulator supports three. The list key enforces distinct names. The unique statement enforces separate VNIs. The must expressions enforce shared startup and research subnets, a distinct building subnet and correct host order. Subnets 0, 99 and 255 are reserved for infrastructure and checks.
- validate.py parses input and rejects duplicate JSON fields. It wraps the plain JSON in the top-level teras-hub:intent object in a temporary file for yanglint. The original JSON stays in C2 format. Passing the unwrapped file directly to yanglint omits that required module name.
- test_c1.py makes temporary invalid copies and checks rejection. It also uses a harmless stand-in to check that a rejected intent never launches C2.

## Connect to Amy’s C2

Use the shared repository's current intent as the source of truth. With TerasHub-C1 and TerasHub-C2 in the same parent directory, run the following from TerasHub-C1 to check Amy's file and invoke C2's offline plan.

```bash
python3 validate.py ../TerasHub-C2/intent.json --c2 ../TerasHub-C2/c2.py
```

The bundled intent is a matching standalone example. Once integrated, keep one authoritative file and use the same explicit path on every run. If Amy changed the JSON structure, compare it with this model before changing the rules. Do not replace her work.

To run the existing C2 test in a dedicated Mininet environment with OVS running, use the command below. It creates a temporary topology, deliberately disconnects the primary lab link, restores it and tears down the lab. Omit sudo when already root.

```bash
sudo python3 validate.py ../TerasHub-C2/intent.json --c2 ../TerasHub-C2/c2.py --mode test
```

Only a valid document reaches C2. The wrapper passes a private snapshot of the checked values. Calling c2.py directly bypasses this YANG check. For C4, import validate from validate.py and use the returned dictionary before any network request. A validation failure must stop the pipeline. The C2 offline plan prints a topology. C4 still needs a live state comparison, API apply, verification, second-run check and drift detection.

## Evidence and ownership

Save your own run from the Linux terminal with the commands below. Review the actual output and the exit codes before committing. The example rejection is expected. Add the observed evidence to the proposed ADR, adapting its numbering to the group repository.

```bash
mkdir -p results
(
  yanglint -v
  python3 validate.py
  echo "Valid case exit $?"
  python3 validate.py examples/duplicate-vni.json
  echo "Duplicate VNI exit $?"
  python3 test_c1.py
) > results/c1-validation.txt 2>&1
cat results/c1-validation.txt
```

## AI use

ChatGPT helped draft the C1 schema, Python validation wrapper, tests, instructions and proposed decision record. It tested the schema and offline C2 handoff in a separate environment. The group should record its own configuration tests and network observations.
