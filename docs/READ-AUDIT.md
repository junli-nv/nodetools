# Read audit and acceptance checkpoint

Current audit usage is documented here. Historical batch results are in
[hardware validation notes](HARDWARE-VALIDATION.md#read-audit-checkpoints).
An audit run is not model-complete certification. [Documentation index](README.md).

## Repeatable checks

Replace DEVICE with an inventory host:

```bash
python3 -m nodetools_runtime.audit.read_audit DEVICE --list
python3 -m nodetools_runtime.audit.read_audit DEVICE
python3 -m nodetools_runtime.audit.batch_audit pspsu --selector-file /path/to/selector.txt --jobs 200 --expected-readings 6 --output /tmp/psu-audit.jsonl
```

The batch audit uses the production runner, saves each completed node to a
private JSONL file and refuses to overwrite existing files. Any failed or
incomplete node makes it exit nonzero. read_ok records observed execution;
only the per-capability fixture contracts in certified-reads.json certify
exact requests and row counts. Equivalent fixture coverage for all management
cases is still pending; the audit alone is not full certification.

## Audit diagnostics and credentials

Both audit entrypoints support `-x/--debug`. Diagnostics go to stderr;
read-audit JSON, batch JSONL files and regular stdout retain their formats.
The audit tools use the normal CLI defaults from inventory, including Redfish
request/connect timeouts and per-node budgets. Explicit `--timeout` and
`--node-timeout` override the corresponding defaults; no short audit-only
request/node limits are imposed. Batch `--jobs` also inherits inventory.

```bash
python3 -m nodetools_runtime.audit.read_audit DEVICE -x --only nodefan
python3 -m nodetools_runtime.audit.read_audit NVSWITCH -x --only nvswpsu
python3 -m nodetools_runtime.audit.batch_audit pspsu 'shelf[01-04]' -x --jobs 200 --expected-readings 6 --output /tmp/psu-debug.jsonl
```

For mixed Redfish/NVOS audits, `--user` and `--password-env` override only
BMC credentials. NVOS uses the configured OS credentials; `--os-user` and
`--os-password-env` provide separate optional overrides. Password-env options
take environment variable names, not expanded password values. OS passwords
are omitted from audit diagnostics. Redfish curl commands include the BMC password on terminal stderr. Redirect stderr to omit the password from saved diagnostics. Keep endpoint, account and site details in private debug records.

Switch health/monitor wrappers and both gen_* helpers also support debug.
The credential-template generator logs only its destination and permissions,
never template contents. The BCM exporter remains optional.

Offline acceptance covers the full public help/parser catalog, actual
auxiliary execution diagnostics, separate BMC/OS credentials, inherited and
explicit timeout budgets, and unchanged structured output. These checks do
not replace hardware batch acceptance or certify additional device reads.
