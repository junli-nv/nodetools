# SMC BIOS opt evidence

`sys-822gs-nbrt-opt-read.json` is a sanitized real B200
SYS-822GS-NBRT capture from HGX002, collected through
`nodebios HGX002 opt --dry-run`. Capture time and repository HEAD
are recorded inside the JSON. The feature was an uncommitted worktree
change at capture time; HEAD identifies the base revision only.

The five resources cover the opt adapter's GET phase, not every request
made during CLI identity discovery. Only model/BIOS identity, the eight
target BIOS attributes, registry location and their registry entries
are retained. Network addresses, credentials and system serials are omitted.
SHA256SUMS covers the sample. The pytest replay checks the checksum,
real numeric registry IDs with textual BIOS values, all target previews,
and the exact GET-only sequence.

The HGX002 capture is read/preview evidence only. B300 SYS-822GS-NB3RT
now has live opt previews and matching option-description responses for
the four firmware/BIOS layouts rechecked on 2026-12-16; see the
[B300 manifests](../../sys-822gs-nb3rt/redfish-archives/MANIFEST.json).
The B300 preview and sample coverage is complete for those layouts.
BIOS writes, activation, performance and whole-model acceptance remain pending. The independent
B200 activation trial below retains its own scope.

See [developer guide](../../../../../DEVELOPMENT.en.md) and [中文指南](../../../../../DEVELOPMENT.md) for per-model base/opt policy
and SPEC CPU reference requirements. No BIOS apply or reboot was performed for HGX002; see the HGX125 trial below.

## HGX125 B200 BIOS 1.5 activation trial

`sys-822gs-nbrt-hgx125-opt-validation.json` records sanitized before,
after-stage and after-activation responses. One BIOS PATCH staged all eight
targets; six values changed. Unrelated pending attributes were unchanged.
After at least four minutes, one successful IPMI power cycle was performed.
All eight active targets then matched. A prior explicit Redfish backend
attempt was rejected before a power request because system_id was unspecified.
The successful CLI command used IPMI despite intending the OEM Redfish path;
its Redfish POST-count check therefore failed after CLI success. No additional
power operation was sent. This distinction is retained in the audit record.
OS verification passed: NUMA changed from four nodes to two, the same eight
B200 GPU UUIDs remained visible, slurmd is active, and Slurm now reports
IDLE+DRAIN with gpu:b200:8(S:0-1), without INVALID_REG. The historical Reason
text remains; DRAIN was not cleared. No unrelated active BIOS fields changed.
Repeated opt returned success with PATCH and POST explicitly forbidden,
confirming no repeated write. GPU performance has not been tested.
Original values are preserved in states.before for a separately authorized
rollback, followed by the same staging wait, power cycle and active verification.
SNC/virtualization originally were Auto/Enabled; EPB remains OS controlled.
