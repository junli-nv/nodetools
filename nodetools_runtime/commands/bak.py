"""Collect and compare host-prefixed command output."""

import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher, unified_diff
from itertools import count

from nodetools_runtime.core import hostlist
from nodetools_runtime.errors import NodetoolsError

_HOST = re.compile(r"[A-Za-z0-9_.-]+")
_ERROR = re.compile(r"ERROR(?:\s|:|$)")


_ALIGNED_FIELD = re.compile(r"(\S+)(?: {2,}|[ \t]*\t[ \t]*)(.+)")


def compare_fields(lines, *, table=False, autodetect=False, summary=False):
    """Print differing field values, grouped by the nodes that reported them."""
    settings = {}
    ignored = 0
    hosts_without_settings = set()
    # Old BIOS dumps prefix read-only names with #. Detect per host before
    # parsing because sorted input can place attributes before the header.
    bios_hosts = set()
    if summary:
        lines = list(lines) if not isinstance(lines, list) else lines
        for raw in lines:
            node, _, text = raw.partition(":")
            if re.fullmatch(r"\[Key[ =]BIOS\.Setup\.[^#]+#[^\]]+\]", text.strip()):
                bios_hosts.add(node.strip())
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        host, colon, item = line.partition(":")
        host = host.strip()
        item = item.strip()
        key, equals, value = item.partition("=")
        key = key.strip()
        if not colon or not _HOST.fullmatch(host):
            ignored += 1
            continue
        # Section markers are metadata, not attributes. Keep them in text diffs.
        if re.fullmatch(r"\[Key[ =][^\]]+\]", item):
            hosts_without_settings.add(host)
            continue
        if host in bios_hosts and re.fullmatch(r"#[A-Za-z][A-Za-z0-9_]*", key):
            key = key[1:]
        error = _ERROR.match(item)
        if summary and (not equals or error):
            return False
        if not equals and autodetect:
            aligned = _ALIGNED_FIELD.fullmatch(item)
            key, value = aligned.groups() if aligned else ("", "")
        elif not equals:
            parts = item.split(maxsplit=1)
            key, value = parts if len(parts) == 2 else ("", "")
        if autodetect and not error and (not key or len(key.split()) != 1):
            return
        if not key or error:
            hosts_without_settings.add(host)
            ignored += 1
            continue
        attributes = settings.setdefault(host, {})
        value = value.strip()
        if attributes.setdefault(key, value) != value:
            if autodetect:
                return
            raise NodetoolsError(f"line {number}: conflicting values for {host}:{key}")

    if autodetect and not settings:
        return
    if ignored:
        print(f"bak: ignored {ignored} non-setting line(s)", file=sys.stderr)
    hosts_without_settings.difference_update(settings)
    if hosts_without_settings:
        print(f"bak: no settings for {hostlist.compact(hosts_without_settings)}", file=sys.stderr)
    if not settings:
        raise NodetoolsError("no key-value fields found (expected HOST:KEY=VALUE or HOST:KEY VALUE)")

    all_hosts = set(settings)
    keys = sorted({key for attributes in settings.values() for key in attributes})
    differences = 0
    rows = []
    if summary:
        _show_node_groups(settings, keys)
        return True
    for key in keys:
        groups = defaultdict(list)
        for host in all_hosts:
            groups[settings[host].get(key)].append(host)
        if len(groups) == 1:
            continue
        differences += 1
        ranked = sorted(
            groups.items(), key=lambda entry: (-len(entry[1]), entry[0] is None, entry[0] or "")
        )
        if table:
            reported = "; ".join(f"{value!r} ({len(hosts)})" for value, hosts in ranked if value is not None)
            rows.append((key, reported, str(len(groups.get(None, ())))))
        else:
            print(key)
            for value, hosts in ranked:
                display = "<missing>" if value is None else repr(value)
                print(f"  {display} ({len(hosts)}): {hostlist.compact(hosts)}")
    if table:
        print("\nField differences:")
        if rows:
            _show_field_table(rows)
    print(f"{len(all_hosts)} nodes compared, {differences}/{len(keys)} attributes differ")
    return True


def _show_node_groups(settings, keys):
    changes = defaultdict(list)
    missing = defaultdict(list)
    different = absent = 0
    total = len(settings)
    for key in keys:
        groups = defaultdict(set)
        for host, attrs in settings.items():
            groups[attrs.get(key)].add(host)
        unseen = groups.pop(None, set())
        if unseen:
            absent += 1
            missing[frozenset(unseen)].append(key)
        if len(groups) < 2:
            continue
        different += 1
        # Only omit the majority group when its membership is unambiguous.
        reference = "(none)"
        if not unseen:
            value = max(groups, key=lambda v: len(groups[v]))
            if len(groups[value]) > total / 2:
                reference = f"{_field_value(value)} ({len(groups.pop(value))})"
        for value, hosts in groups.items():
            changes[frozenset(hosts)].append((key, reference, _field_value(value)))

    print(f"{total} nodes compared, {different} fields with different values, "
          f"{absent} fields with missing reports")

    def title(hosts):
        unit = "node" if len(hosts) == 1 else "nodes"
        return f"NODELIST: {hostlist.compact(set(hosts))} ({len(hosts)} {unit})"

    def ordered(groups):
        return sorted(groups, key=lambda hosts: (len(hosts), sorted(hosts)))

    for hosts in ordered(changes):
        print("\n" + title(hosts))
        rows = [("Attribute", "Majority (nodes)", "This group"), *changes[hosts]]
        left = max(len(row[0]) for row in rows)
        middle = max(len(row[1]) for row in rows)
        for index, (key, majority, actual) in enumerate(rows):
            prefix = "# " if index == 0 else "  "
            print(f"{prefix}{key:<{left}}  {majority:<{middle}}  {actual}")
    if missing:
        print("\n++ Missing fields by node group")
        for index, hosts in enumerate(ordered(missing)):
            if index:
                print()
            print(title(hosts))
            print("# Attribute")
            for key in missing[hosts]:
                print(f"  {key}")


def _field_value(value):
    return repr(value) if not value or value == "(none)" or not value.isprintable() else value


def _show_field_table(rows):
    header = ("Field", "Reported values (nodes)", "Missing")
    rows = [header, *rows]
    field_width, values_width, missing_width = (max(map(len, column)) for column in zip(*rows))
    for field, values, missing in rows:
        print(f"{field:<{field_width}}  {values:<{values_width}}  {missing:>{missing_width}}")


def _marked_line(reference, values, serial):
    """Merge changed spans in reference coordinates, including insertions."""
    spans = set()
    for value in values:
        if value == reference:
            continue
        for tag, _, _, start, end in SequenceMatcher(None, value, reference).get_opcodes():
            if tag != "equal":
                spans.add((start, end))
    if not spans:
        return reference
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts = []
    cursor = 0
    for start, end in merged:
        parts.extend((reference[cursor:start], f"[DIFF{next(serial)}]"))
        cursor = end
    return "".join(parts) + reference[cursor:]


def _show_similar(groups):
    """Match equal-length outputs against the first member of each cluster."""
    clusters = []
    by_length = defaultdict(list)
    for rows, hosts in groups.items():
        for cluster in by_length[len(rows)]:
            reference = cluster[0][0]
            score = sum(1 if a == b else SequenceMatcher(None, a, b).quick_ratio()
                        for a, b in zip(rows, reference))
            if score >= len(rows) * 0.5:
                break
        else:
            cluster = []
            clusters.append(cluster)
            by_length[len(rows)].append(cluster)
        cluster.append((rows, hosts))
    for cluster in clusters:
        serial = count(1)
        hosts = [host for _, members in cluster for host in members]
        columns = zip(*(rows for rows, _ in cluster))
        _show_group(hosts, (_marked_line(col[0], set(col), serial) for col in columns))


def collect_text(lines, mode):
    """Group output by host, optionally merging identical output or diffing groups."""
    outputs = defaultdict(list)
    unmatched = 0
    for line in lines:
        host, colon, payload = line.rstrip("\r\n").partition(":")
        host = host.strip()
        if colon and _HOST.fullmatch(host):
            outputs[host].append(payload[1:] if payload.startswith(" ") else payload)
        elif line.strip():
            unmatched += 1

    if unmatched:
        print(f"bak: ignored {unmatched} line(s) without a host prefix", file=sys.stderr)
    if not outputs:
        raise NodetoolsError("no host output found (expected HOST:OUTPUT)")

    groups = defaultdict(list)
    for host, output in outputs.items():
        groups[tuple(output)].append(host)
    ranked = sorted(groups.items(), key=lambda group: (-len(group[1]), min(group[1])))
    if mode == "collect":
        for output, hosts in ranked:
            _show_group(hosts, output)
        return

    if mode == "similar":
        _show_similar(groups)

    reference, hosts = ranked[0]
    print(f"Reference ({len(hosts)}): {hostlist.compact(hosts)}")
    for variant, hosts in ranked[1:]:
        print(f"\nVariant ({len(hosts)}): {hostlist.compact(hosts)}")
        for line in unified_diff(reference, variant, fromfile="reference",
                                 tofile="variant", lineterm=""):
            print(line)
    print(f"\n{len(outputs)} nodes compared, {len(groups)} distinct outputs")


def _show_group(hosts, output):
    print("---------------")
    print(hostlist.compact(hosts))
    print("---------------")
    for line in output:
        print(line)
