# Qualification tasks

- [Qualify a new model](new-model-onboarding.en.md)
- [Extend an existing model](existing-model-extension.en.md)
- [Revalidate a model](model-revalidation.en.md)
- [Check firmware compatibility](firmware-compatibility.en.md)
- [Add a command or capability](capability-extension.en.md)
- [Run offline regression](offline-regression.en.md)

## Acceptance procedure

Follow the [standard](../BMC-ADAPTATION-STANDARD.en.md) and [checklist](../NEW-MODEL-CHECKLIST.en.md). Record revision, product, role, firmware, permitted targets and window. Start with archived samples. Default to read-only and power status. Control, interactive and bulk work require applicable authorization. Never infer permission from a template.

Derive actions per role from commands.arguments (NODE_PROGRAMS, SENSOR_COMMANDS, INFO_COMMANDS), config.INFO_ACTIONS and management parsers. Compare with audit.read_audit.cases_for(role). Classify every difference, including optional flags and standalone tools. Check applicability, implementation and evidence separately. Never execute a registry as a batch.

Compare nodemacs with raw interfaces, adapters, ports, BMC and boot options. Preserve source order and vendor fields, including down ports and BF3. Collect only missing dependencies. Replay before releasing access. Redact secrets.

Report verdict, target and versions, per-role command results, automated tests, live reads, actual writes and restoration, interactive and bulk results, missing URI/field, impact, hardware needed and reason, evidence paths and follow-up. Keep skipped and unsupported cases distinct from passes.
