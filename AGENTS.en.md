# nodetools development and acceptance rules

[中文](AGENTS.md)

Maintainers review these rules and AI coding tools follow them. Confirm the task, target devices and scope of authorization before applying the relevant sections.

- **Check existing evidence first.** Reuse evidence for the same model, firmware, role and resource layout. Collect only missing information that affects the task.
- **Default to read-only hardware access.** Query power state only by default. Controls require authorization and must respect applicable test windows.
- **Evaluate each capability separately.** Without a matching hardware sample, leave the capability unverified during qualification or revalidation. Report implementation, automated tests, hardware reads, controls or interactive sessions, and physical bulk tests separately.
- **Preserve verified behavior.** Extend the existing architecture for new models. Never remove assertions, broaden exceptions or lower acceptance criteria to pass tests.

## 1. Design and architecture

### Before making changes

Start with the [documentation index](docs/README.md). Read the target OEM adapter and the sections on shared infrastructure, vendor adapters and endpoint selection for management commands in the [developer guide](docs/DEVELOPMENT.en.md) and [Chinese edition](docs/DEVELOPMENT.md).

For new models, vendor reviews, shared device changes and firmware compatibility checks, follow the [BMC adaptation standard](docs/BMC-ADAPTATION-STANDARD.md) (canonical v1.7). Check the English [standard v1.7](docs/BMC-ADAPTATION-STANDARD.en.md), especially ARCH-01, LAYER-01, DATA-01, INVENTORY-01, MODEL-01, CAP-MAC and CAP-CONSOLE. Use the [onboarding checklist](docs/NEW-MODEL-CHECKLIST.en.md) and [Chinese edition](docs/NEW-MODEL-CHECKLIST.md).

### Change authority

- Preserve package responsibilities, inventory fields, command defaults, output, adapters, credentials and transport interfaces. Use the existing structure for defect fixes, models, capabilities, safety, performance and reliability improvements.
- Obtain explicit maintainer approval for cross-layer restructuring, incompatible interfaces, changes to category names, hierarchy or support scope, and modifications to architecture checks or their baseline. Proceed within existing approvals. Personal preference or a change of tools alone does not justify restructuring.
- Keep the ae00fcb architecture baseline independent of the implementation under test. Document the rationale, affected users, migration and regression results for approved changes. Update only approved differences.
- Use one interface for equivalent operations. Shared layers own vendor-neutral interfaces and workflows. Explain and regression-test new shared extension points.

- Treat confirmed Shell prototypes and sample output as acceptance criteria. Implement vendor logic in the OEM adapter. Compare identical inputs and test fields, order, units, precision, missing values, zeros and errors. Obtain approval before filtering, sorting, deduplicating or changing semantics.

## 2. OEM adapters

### Layout and responsibilities

1. Follow the [adaptation plan](docs/BMC-ADAPTATION-PLAN.en.md) and [Chinese edition](docs/BMC-ADAPTATION-PLAN.md). Under `nodetools_runtime/oem/vendors/<vendor>/`, create generic/, hgx/ and nvl/ packages for supported platforms. Use `__init__.py` entry points and keep functional modules inside each package.
2. Organize NVL by vendor, gb200 or gb300, then compute_tray, nvswitch_tray or powershelf. Record support for each role separately. Implement power shelves independently by vendor and model. Never infer component suppliers from the compute vendor or invent support.
3. Use stable product models for names and directories. Store raw BMC model strings and BIOS and BMC versions separately. Audit naming across vendors. Renaming directories cannot expand certification.
4. Before adding or moving a concrete model, review all registered siblings for its vendor and platform. Give each model a separate module. Keep shared and default logic in models, common, base and platform entry points. Update registration, active evidence class identifiers, tests and documentation together.
5. Split all affected siblings together. Do not expand legacy layout exceptions, restore removed compatibility directories, re-export old classes or fabricate module identities. OEM adapters own vendor paths, field semantics, fan controls and firmware differences.

### Read order for verified capabilities

- For a known vendor, platform, role, generation and capability, try the verified fixed endpoints first. When inventory provides identity and those endpoints work, avoid redundant discovery through the service root, Managers, Systems or unrelated collections.
- Validate resource identity, units, expected reading completeness and zeros. Only after fixed endpoints are unavailable or fail validation may discovery proceed within the requested capability. Respect explicit system_id, manager_id and chassis_id selections, --no-cache and write-time identity and safety checks.
- Reuse the layout across firmware versions for the same vendor, model and generation. Test existing behavior on new firmware. Add a layout only for observed differences in resources or output semantics. A firmware version change alone must not trigger adapter switching or discovery.
- Test CLI defaults with representative inventory. Require no extra flags when OEM defaults suffice. Test fixed paths, missing or invalid resources, scoped fallback and explicit selection separately. Treat extra startup discovery or changed normal request order as regressions.

### BIOS configuration

- Separate base, opt and manual --set. Use OPT_INTEL and OPT_AMD target dictionaries with separate field aliases. Share identity checks, capability and firmware option validation, preview, idempotence, staging and complete readback. OEMs own target values, field mappings, paths and verified firmware differences. Select hardware-specific values within the shared workflow. Avoid duplicating entire workflows. Document outstanding consolidation in the developer guides.
- Require one NUMA domain per CPU socket. Disable Intel SNC. On AMD use NPS1, disable L3 Cache as NUMA and never merge sockets with NPS0. Disable Intel VMX or AMD SVM. Leave SMC EPB under OS control. Verify OS topology after activation.
- Reference formal SPEC CPU results and record sources and policy overrides. Apply supported writable candidates individually. Explain exclusions for missing, read-only, ambiguous or unmapped optional settings and continue with other candidates. Block writes when mandatory topology or virtualization requirements cannot be met.
- When firmware lacks option descriptions, inspect matching samples and verified OEM mappings. Do not guess values or abandon adaptation. Explicitly identify confirmed unsupported settings. Retain sanitized samples and replays for each model. Distinguish staging from activation. SPEC CPU results cannot certify GPU performance.

## 3. Model onboarding and qualification

Select tasks using the [procedure](docs/templates/procedure.en.md) or [Chinese edition](docs/templates/procedure.md). Templates grant no additional authorization. Report results in the response by default. Complete a separate report only when requested, retaining the standard version, clause IDs, individual results, evidence and restoration gaps.

| Intent | Template |
| --- | --- |
| Qualify a new model | [Onboarding](docs/templates/new-model-onboarding.en.md) |
| Extend an existing model | [Coverage gaps](docs/templates/existing-model-extension.en.md) |
| Revalidate a model | [Revalidation](docs/templates/model-revalidation.en.md) |
| Check firmware compatibility | [Compatibility](docs/templates/firmware-compatibility.en.md) |
| Add a command or capability | [Extension](docs/templates/capability-extension.en.md) |
| Run offline regression | [Offline regression](docs/templates/offline-regression.en.md) |

1. Determine applicability from roles and commands. Review implementation and evidence independently. Do not limit scope to registered OEM capabilities. Generic discovery results cannot certify a model.
2. Match vendor, platform, role, generation, actual BMC-reported model, firmware and layout. Never substitute another platform's samples. Certify per firmware and capability. Provide separate evidence for IPMI, NVOS and writes. List each unverified capability or control.
3. Record actual model, firmware, configuration, ordered normal request paths, counts, expected rows, fallback behavior and automated fixtures in docs/certified-reads.json. Add executable tests for new fixed-read declarations. Never expand legacy_unreviewed or treat it as certification.
4. Before migration, review [GB300 validation history](docs/NVL-VALIDATION.en.md) and the [fixed baseline](docs/NVL-VALIDATED-BASELINE.json). Preserve SMC, Wistron and Lenovo verification scope and roles. Consult hardware validation records for later SMC and Wistron checks. Recover missing associations from original evidence. Past availability does not establish current access.
5. For legacy scripts the user confirms were tested on hardware, compare source, actions and output against the [legacy crosswalk](docs/OEM-CROSSWALK.md#hgx-current). Complete offline migration regression without requiring repeated hardware reproduction. Preserve the original scope and record current checks separately. New models, firmware and controls require independent verification. Migrate conflicting interfaces under the agreed plan and explain the impact.

## 4. Redfish snapshots and evidence

- Map requested capabilities to required URIs, fields and verification methods before collection. Reuse matching archives and prior offline results for live retests. Fill confirmed gaps only. Do not turn a retest into new archival work, certification or exporter development.
- Cover necessary query parameters, members, pagination and firmware option descriptions. Avoid indiscriminate tree traversal, repeated budget increases and irrelevant data. Bound retries. Fix exporter omissions with regression tests. Record device limitations, failed paths, exclusions and affected conclusions individually.
- Check required resources specified by `redfish dump --path`, the exit status and capture.required_failures. Saving a file does not establish acceptance. Close missing_archives and replay_gaps only after collection, sanitization review, checksum verification and replay. Tests allowing known gaps leave those gaps open.
- For nodemacs follow CAP-MAC and the developer guide on MAC collection and acceptance. Inspect model port maps, host and BMC interfaces, adapters, ports, network functions, BF3 and boot options. Keep vendor fields, source order, down ports, zero addresses and multiple address records. Never filter by link state, reorder or deduplicate. Verify response dependencies before deciding coverage.
- Archive under `docs/hardware/<vendor>/<generic|hgx|nvl>/<model>/` with NVL role subdirectories. Keep one current snapshot per vendor, role, model, firmware and layout. Retain distinct exceptional states. Track replacements through Git and previous_capture.
- Use schema 3 for docs/hardware/MANIFEST.json. Keep each redfish-archives/MANIFEST.json as a compact schema 2 index and put details in `manifests/<role>/<model>.json`. Update the index and recursive SHA256SUMS together. Preserve source identities, payloads, hashes, strict replays and open gaps. Restrict raw materials under section 8.

## 5. Command behavior and compatibility

### Invocation and output

- Device commands use `PROGRAM NODE(S) [RESOURCE] [ACTION] [ARGS]`. Default to reads and put the node immediately after the program in help and examples. For sensors and role status, `node*` targets compute nodes, `nvsw*` targets NVSwitch and `ps*` targets power shelves. General management commands retain their own target scope. nodefru supports explicitly selected power shelf chassis. See the [command reference](docs/COMMANDS.en.md).
- Add options only for concrete needs. Follow section 8 of the developer guide for positional arguments, layered help and Bash completion. Keep inventory import positional. Do not restore -i, --apply or --from for inventory import, or removed inventory fields such as generation, system_model and product_vendor.
- When an agreed convention supersedes existing behavior, update implementation, help, documentation and tests together. Explain the effect on callers. Avoid flags, wrappers, duplicate implementations or output branches added solely for legacy usage.
- Use nodeos for OS SSH operations, with bmc as one resource group. Keep action handlers separate and reuse OS transport. BMC account operations accept positional usernames and passwords as appropriate. Detect slots, channels and validation resources internally. Use nodebmc for BMC interface operations. Verify help and debug behavior for every action.
- Use report.sensor_text for default sensor text, details and CSV. Display whole watts, degrees Celsius, RPM and percentages. Show volts and amps to one decimal place. Round ties away from zero only when rendering. Keep original precision in JSON, calculations, threshold comparisons and health checks. Display missing readings as NA and retain measured zeros. Check shared output changes against final output from all applicable vendor and role snapshots.

### Help and diagnostics

- Group common examples by task. Group workflows by vendor and model when protocols, sequencing or recovery differ. Use recognizable hosts such as smc01 and dell01. Share command lines across languages and keep vendor notes in the adapter package.

- Every public command, nested subcommand and new action with dedicated options needs runnable examples in its own help. Present the introduction, arguments and examples in that order. Place examples once at the end in epilog. Use the same order for both languages and both help levels. Preserve workflows and notes. Show short workflows in normal help and technical overrides in --help-full.
- Deliver help with the feature. Cover default reads, host ranges and available preview and precheck workflows. Document password and environment prerequisites and illustrate how to apply writes. Test parsing and action coverage without executing device operations.
- Support -x/--debug on every public command, standalone entry and independently parsed subcommand. Preserve debug flags through nested parsers and propagate them to execution. Write diagnostics to stderr so JSON, JSONL and CSV remain parseable. Redfish debug includes reproducible curl requests and HTTP status.
- Audit tools use commands.context._apply_defaults, inherit inventory request and node budgets and support explicit timeout overrides. Never forward BMC credential overrides to NVOS SSH. Resolve OS credentials separately. Audit logs and diagnostics must exclude OS passwords and credential template contents. Test flag placement, actual stderr and credential routing.

## 6. Hardware access and authorization

- Use /bin/bash from the repository root. Verify target, role and authorization first. Use the existing inventory.ini without -i for live work. If missing, create it locally with mode 0600 from authorized site settings only. Never overwrite an existing site inventory. Reserve -i for explicitly selected inventories or isolated tests and report the override. See [live inventory](docs/DEVELOPMENT.en.md#live-inventory).
- Never perform power controls, firmware updates or other writes during read-only validation. Implement and automatically test power on and off. Live switching requires applicable authorization and a test window. Power state reads do not certify control. Report missing write or interactive tests as gaps. They grant no permission to act. Do not request approval again within existing authorization.
- Complete vendor-specific vm_prepare before each nodevm mount or insert write. For Connection Failure, InvalidIndex or retained image URLs, read the [virtual media network guide](docs/VIRTUAL-MEDIA-NETWORK.en.md), [Chinese edition](docs/VIRTUAL-MEDIA-NETWORK.md) and model record first.
- Check URL access from the CLI host, retrieval by the BMC and media visibility on the managed host separately. Check NAT source addresses and server return routing before retrying. Keep diagnosis read-only and never execute printed route advice. Preserve incident evidence and avoid repeating ineffective clearing attempts. HTTP 202 confirms request acceptance only.

## 7. Regression testing and delivery

### Fan, power and bulk acceptance

Review fan and power capabilities together for each representative device and each model and firmware combination. Record endpoints, physical reading counts, units, zero and alarm handling, fallback and evidence for the actual topology.

| Target | Acceptance requirements |
| --- | --- |
| HGX compute node | Read fans and physical PSUs. |
| NVL compute tray | Read fans. The tray has no physical PSUs. nodepsu may use HSC power as a clearly labeled proxy. |
| NVSwitch tray | No physical PSUs. Check HSC/PDB telemetry through BMC, NVOS and other read-only interfaces. Empty Redfish PSU collections do not establish absence of telemetry. Record BMC and NVOS access separately. |
| NVL power shelf | Check physical rack PSUs and the fan readings supplied by their modules. |

- Missing HGX or NVL compute fan readings leave adaptation incomplete without exception. Report HSC power, input and output voltage, and independently reported input and output watts separately. Never invent or extrapolate missing output watts.
- Do not register NVSwitch fan commands or probe fans in routine read audits. The N5500_LD BMC 88.0002.1962 returned empty fan collections and NVOS rejected the query. This cannot count as a successful read. Require independent hardware evidence before reassessing another switch model.
- Run automated multi-node acceptance at the requested scope and concurrency, including `--jobs 200` when requested. Account for expected readings on every node. Report failures, timeouts, HTTP request counts, elapsed time and process resource use. Never conceal failures by lowering concurrency or extending timeouts.
- Verify that slow or failing nodes cannot suppress other results, queued nodes receive independent execution budgets and transports close after use. Persist results incrementally per node so interruptions preserve coverage. Reproduce field failures using the original selectors and settings. Add CLI regression tests for the affected layout and partial failures.
- Missing supported readings or failed bulk tests block completion. A conclusion of unsupported hardware or BMC capability requires actual readback evidence. Do not declare model or release acceptance without paired fan and power checks and bulk evidence.

### Pre-commit checks

1. For management commands, shared dispatch, transport or adapter changes, use the validation matrix in section 7 of both developer guides. Exercise direct reads through runtime.Runner, including build_device and adapter selection. Mock only transport and assert exact request order and counts. Changes to certified reads require new hardware evidence and an explanation. Never loosen counts or delete path assertions.
2. Run tests/test_architecture_contract.py in a Git checkout. For model changes first run tests/test_model_module_layout.py and tests/test_vendor_layout.py. For shared reads run tests/test_read_audit_replay.py and tests/test_published_redfish_archives.py. Archive checks cover all certified models and firmware, including revalidation of historical models.
3. tests/test_help_examples.py dynamically walks every command tree, standalone module, switch wrapper and `gen_*` script. Check help order, visible examples, parsing and debug coverage. Never substitute a fixed list of top-level commands.
4. After the relevant section 7 checks, run `python3 -m pytest -q` and `git diff --check`. The direct-read-contract CI job runs the full suite including tests/test_direct_read_contract.py, tests/test_psu_aliases.py and archive checks. For cross-layer changes, verify clean packages and historical replay on Python 3.8 and 3.12 as described in the developer guide.
5. Lead with the conclusion. Report actual scope, normal request counts, hardware readback, unverified items and impact. Separate automated results, live reads, writes, interactive checks and physical bulk tests. Evidence with documented gaps may be delivered. Leave affected capabilities unverified.

## 8. Documentation and Git maintenance

- Keep methods, requirements, active work and historical observations separate. Update affected bilingual guides, standards, checklists, template references, inventory and evidence links with implementation changes. Check links, versions and obsolete paths. Retain site instructions such as cmsh credential lookup. Generic inventory operations must work without BCM.
- Keep both root READMEs focused on purpose, requirements, support, minimal configuration, common queries and documentation links. Limit AI onboarding to a short example and template link. Update the homepage when introductory workflows change. Maintain command details, model behavior, coverage and validation history in topic guides.
- Keep inventory.example.ini as the sole public inventory example. Record site summaries in [hardware validation](docs/HARDWARE-VALIDATION.en.md) and its [Chinese edition](docs/HARDWARE-VALIDATION.md). Avoid dated audit directories and separate batch history files.
- Commit and push sanitized archives, model manifests, indexes, checksums and executable replays with qualification changes. Keep source nodes, capture time, code revision and original evidence in restricted records. Never commit site inventories, real credentials, tokens, log directories or raw authenticated debug logs.
- Resolve check failures before pushing. CI neither edits code nor grants hardware write permission. Describe checks as merge-blocking only when required by branch protection.
- Update AGENTS.md and AGENTS.en.md together. Keep section numbers, rule order, permissions and acceptance criteria aligned for bilingual review.
