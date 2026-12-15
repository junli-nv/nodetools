#!/bin/bash
# Author: Junli Zhang <junliz@nvidia.com>
# Generic editable credentials template; no BCM command is executed.
exec python3 - "$@" <<'PY'
import argparse
import sys
import os
from pathlib import Path

parser = argparse.ArgumentParser(prog='gen_passwd.sh', description="Create an editable passwd.sh template (0600, never overwrites). No BCM query.")
parser.formatter_class = argparse.RawDescriptionHelpFormatter
parser.epilog = 'Examples\n  ./gen_passwd.sh\n  ./gen_passwd.sh -o /tmp/new-passwd.sh'
parser.add_argument("-o", "--output", default="passwd.sh")
parser.add_argument("-x", "--debug", action="store_true", help="show diagnostics on stderr")
parser.epilog += '\n  ./gen_passwd.sh -x -o /tmp/passwd-debug.sh'
args = parser.parse_args()
def trace(message):
    if args.debug:
        print("[gen_passwd] " + message, file=sys.stderr, flush=True)

template = """#!/bin/bash
# Replace the placeholder before import. Use one file per credential set.
# This file can be written manually. nodetools imports assignments without running it.

# Optional BCM lookup: cmsh -> category -> select the site category -> bmcsettings.
# Use the BMC account for this batch. Quote literal values with single quotes.
# The inventory importer rejects # characters and leading/trailing whitespace.
export bmc_username=root
export bmc_password='CHANGE_ME_COMPUTE'
# IPMI may use different credentials; replace these defaults independently.
export ipmi_bmc_username=${bmc_username}
export ipmi_bmc_password=${bmc_password}

"""
trace("creating credentials template; output=" + args.output + " mode=0600")
try:
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(template)
    print("wrote editable credentials template to " + str(Path(args.output)))
except FileExistsError:
    parser.exit(1, "gen_passwd: output already exists; choose another -o path or edit the existing file\n")
except OSError as exc:
    parser.exit(1, "gen_passwd: {}\n".format(exc))
PY
