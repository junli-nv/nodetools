# nodevm: media-server connectivity and return routing

[中文](VIRTUAL-MEDIA-NETWORK.md) · [Documentation index](README.md)

`nodevm NODE diagnose URL` diagnoses HTTP/HTTPS media-server access, including
BCM head nodes with multiple interfaces and NAT. It reads BMC slot status, probes
the URL from the CLI host, and inspects listeners/routing when the server is local.
It never mounts/ejects media or changes routes, firewall rules or persistent settings.
Existing SMB/CIFS/NFS mount behavior is unchanged; diagnose currently accepts HTTP/HTTPS only.

## Usage

Run on the Linux media server, from the checkout root with the existing site inventory.ini:

```sh
./nodevm NODE diagnose http://192.0.2.10/isos/probe.iso
./nodevm NODE diagnose http://192.0.2.10/isos/probe.iso --capture 10
```

The second command observes incoming TCP headers for a bounded window after its own
HTTP probe. After the observation message, separately trigger ONE authorized mount
through the web UI or another terminal. Diagnose does not mount, occupy slots or
leave test-image configuration. Correlate candidates to the BMC by operation and time;
unrelated clients must not be attributed to the BMC.

Existing server-side observations can be supplied directly:

```sh
./nodevm NODE diagnose http://192.0.2.10/isos/probe.iso \
  --client-ip 198.51.100.7 --ingress mgmt0
```

Use the actual observed source, including NAT, not an assumed inventory BMC address.
If the ingress gateway is ambiguous, supply the administrator-confirmed directly
connected next hop with `--gateway IP`. These options analyze and print suggestions only.
Addresses, interfaces, gateways, priorities and table IDs are not machine-specific constants.

Requirements: Linux iproute2 (`ip -j` and TCP-port-aware route queries) and ss.
Capture additionally needs tcpdump privileges and exactly one selected node.
The duration must be greater than zero and at most 60 seconds. The packet limit is 200.
Early exit, packet loss, permissions, empty windows and multiple candidates are reported;
none establishes definite BMC identity. Resolve multiple candidates manually, then
supply the observed source/interface. Inventory request/node budgets apply;
`--timeout` and `--node-timeout` override them without automatic budget increases.
Capture needs its duration plus two seconds remaining in the node budget.

## Diagnose from evidence

1. Save `nodevm NODE status` and `nodetask NODE` results first. A configured URL,
   HTTP 202, or TaskStatus=OK is not a completed mount. Check the final TaskState
   and fresh inserted-state readback.
2. Check HTTP status, Range support and image data. The probe reads a bounded image
   segment expecting 2048 bytes and checks its ISO9660 marker; it does not download
   or validate the whole ISO. Ignored Range, redirects and HTTP errors are explicit.
   A missing ISO9660 marker alone does not establish a corrupt non-ISO9660 image.
3. Identify the probe origin. A head node reaching itself does not establish BMC
   access. HTTP probing connects directly without environment proxies or netrc.
   Only explicit media credentials are used; BMC credentials are never forwarded.
   HTTPS uses CLI-host certificate trust, not the BMC's trust policy.
4. Observe attempts at the media server and identify source/ingress, accounting for
   NAT. No observed SYN does not prove the BMC sent nothing: check whether a mount
   was triggered, its task, and the upstream path.
5. Query replies using the actual source, server source IP, TCP and service source
   port so existing policy rules participate. Compare ingress and reply interfaces.
   Firewall inspection is explicitly unverified; also inspect reverse-path filtering
   and gateways. Asymmetry alone is not proof of failure; symmetry is not proof
   that the BMC fetched the image.
6. Apply a temporary change manually only with supporting evidence and authorization,
   then retest mounting before considering persistence. Do not blindly try aliases,
   empty Image values, factory reset or firmware flashing on Connection Failure/InvalidIndex.

A remote server, ambiguous DNS, missing tools or insufficient privileges leaves
explicit unchecked scope. Diagnose does not SSH into another media server automatically.

## Suggestions, verification and rollback

Potential asymmetry produces a temporary dedicated route, a narrow policy rule,
a reply-route query, mount-verification instructions, and reverse-order rollback.
They are printed, never executed. No default-route change or disabling of firewall/
reverse-path filtering is proposed.

The selector is server source IP + media TCP source port + observed client IP.
It does not match this server's SSH-service replies. A NAT IP may aggregate clients;
the selector affects all matching connections, not exclusively one BMC.

The generator checks an existing UP interface, directly connected gateway, unused
table ID and rule priority. Connectedness does not establish the intended gateway.
Confirm the next-hop intent and recheck identifiers before applying; suggestions
do not reserve IDs. Named tables or unsafe priority selection require manual review.
After an authorized temporary test, verify the completed mount task and
Inserted=true/ConnectedVia=URI, then remove the exact suggested rule and route.
An administrator separately decides whether/how to persist a proven correction.

Exit 0 means the requested read-only checks found no failure, not proof of BMC
reachability. Exit 1 reports failures, potential asymmetric routing or incomplete
required checks while retaining diagnostic details. Default diagnosis explicitly
leaves an unobserved BMC path unknown; an explicitly requested empty capture fails.

## Verified incident and recovery

The [SMC SYS-822GS-NBRT record](hardware/smc/hgx/sys-822gs-nbrt/README.en.md)
covers BMC 01.07.07.00:

- HTTP and Range worked locally; BMC mount tasks failed with Connection Failure.
- NAT-translated attempts entered the management interface; replies used the data interface.
- A manually applied temporary HTTP-only return policy enabled two completed mounts
  with Inserted=true and ConnectedVia=URI.
- The same EjectMedia action then returned 200 and cleared Image/ImageName in both slots.
- Temporary routing was removed, all slots were empty and boot settings were unchanged.
  Neither host nor BMC was restarted by the assistant.

This verifies that recovery sequence on this machine, not the firmware's internal cause.
PATCH Inserted=false preserves configuration. SAA 1.5.0 and recommended 1.5.0-p3
reported unmount success but did not clear the residue. The operator's own BMC reset
also did not resolve it. Do not repeat these known ineffective clearing attempts.
Network access and residue cleanup are separate steps. Diagnose does not perform
recovery mounts and this change adds no clear action.
