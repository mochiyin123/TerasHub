# Teras Hub C4 | Local development

Keep C4 beside C1 in the group repository. Python 3.8+ and yanglint on PATH are required. The existing C1/validate.py and C1/intent.json supply the check and intended state. No pip packages or Mininet privileges are needed for this exercise.

## One-command rehearsal

From the repository root inside the Linux container run

```bash
python3 C4/demo.py
```

The demo starts a temporary loopback HTTP server on an available port. It checks rejected input, a read-only plan, an update, a repeat run, simulated drift, rejection of an outdated write and a verified repair. It closes the server when finished. Only the temporary mock is changed. The example uses research VNI 202 initially, 102 in the baseline C1 intent and 999 for a manual edit. The server chooses unused values if these numbers are already taken.

## Step through the exercise

In one terminal from the repository root, leave this running.

```bash
python3 C4/mock_api.py
```

In another terminal in the same container run each command separately.

```bash
python3 C4/pipeline.py plan
python3 C4/pipeline.py apply
python3 C4/pipeline.py apply
python3 C4/mock_api.py drift
python3 C4/pipeline.py audit
python3 C4/pipeline.py apply
python3 C4/pipeline.py audit
python3 C4/pipeline.py apply --intent C1/examples/duplicate-vni.json
```

The first audit exits 3 because it found a difference. The second exits 0 after repair. The final command exits 1 for the deliberate invalid input. Exit 2 indicates a tool, transport or verification problem. Stop the server with Ctrl+C. Restarting discards its memory. The standalone server binds to 127.0.0.1 on port 8765. The demo uses a separate temporary instance.

## Explain the pipeline

1. CHECK calls C1 before the client makes any request. A duplicate VNI must stop execution here.
2. PLAN compares the running configuration with the validated input. Tenant order matters because the supplied C2 maps array positions to local ports. A difference from the last successfully applied configuration is flagged as drift. A requested edit to intent alone is a planned change.
3. APPLY recomputes the plan and sends a full configuration only if a difference exists. A version check prevents a stale write. If the state changed, review a fresh plan. After a lost response, re-read state before retrying.
4. VERIFY reads back the configuration and checks the mock consistency response. A second apply still verifies even when it skips the write.

## Provisional API contract for discussion with Amy

| Request | Mock response or behaviour |
| --- | --- |
| GET /state | JSON with running, last_applied, writes, mode and a version in the ETag header |
| PUT /state | Full C1 JSON with If-Match. Mock returns 412 for a stale version or 422 for invalid input |
| GET /verify | If-Match binds the check to the version just read. Returns ok and mode |
| POST /mock/drift | Lab-only fault injection. Changes the running research VNI while preserving the approved baseline |

The HTTP adapter is api_client.py. Confirm Amy's routes, authentication, response shape, version handling and update scope before connecting. If her API exposes only per-edge updates, coordinate both edges, handle partial failures, and check consistency before reporting success. If it lacks a last-applied snapshot, store a durable verified baseline in the integration. A real GET must inspect the running network. Live verification must include both edges, correct server identities, tenant isolation and the building service control. Replace mock labels and checks when integrating. Keep the fault injection route confined to this mock.

For the report, keep mock results labelled as development checks. Collect final evidence on the group's running Mininet network. Include ChatGPT's assistance with the pipeline, mock API, tests and instructions in the group's final AI declaration.
