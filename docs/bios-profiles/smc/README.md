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

This is read/preview evidence only. BIOS writes, post-reboot activation
and GPU performance remain unverified. B300 SYS-822GS-NB3RT is covered
by software fixtures only for this feature; its live opt preview and
attribute registry sample remain outstanding. This archive does not
establish complete model certification.

See DEVELOPMENT.md and DEVELOPMENT.en.md for per-model base/opt policy
and SPEC CPU reference requirements. No BIOS apply or reboot was performed.
