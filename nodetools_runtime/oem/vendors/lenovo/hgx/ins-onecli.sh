#!/bin/bash
set -euo pipefail
# Lenovo DS580020, OneCLI 5.5.0 for Linux x86_64
url=https://download.lenovo.com/servers/mig/2026/03/03/64355/lnvgy_utl_lxce_onecli01v-5.5.0_linux_indiv.tgz
digest=3c03f594c495280adc324d99fe83ef06863e4f8a0f6378894b50672b8022f9bd
dest=/opt/lenovo/onecli
check() {
    local tool
    tool=$(type -P onecli || echo "$dest/onecli")
    [[ -x $tool ]] && "$tool" --version && echo "OneCLI ready at $tool"
}
if (( $# == 0 )); then set -- --check; fi
case "$1" in
    --check) [[ $# == 1 ]] || exit 2
        check || { echo "OneCLI unavailable. Use $0 --install [ARCHIVE]" >&2; exit 1; }
        exit 0 ;;
    --install) [[ $# -le 2 ]] || exit 2 ;;
    *) echo "Usage: $0 --check | --install [ARCHIVE]" >&2; exit 2 ;;
esac
if check; then exit 0; fi
[[ $EUID == 0 && $(uname -sm) == 'Linux x86_64' ]] ||
    { echo "Requires root on Linux x86_64" >&2; exit 1; }
[[ ! -e $dest && ! -L $dest ]] || { echo "Refusing to overwrite $dest" >&2; exit 1; }
mkdir -p /opt/lenovo
work=$(mktemp -d /opt/lenovo/.onecli.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
if [[ $# == 2 ]]; then
    cp -- "$2" "$work/package.tgz"
else
    curl -fsSL --proto '=https' "$url" -o "$work/package.tgz"
fi
cd "$work"
echo "$digest  package.tgz" | sha256sum -c -
mkdir bin
tar --no-same-owner -xzf package.tgz -C bin
bin/onecli --version
mv -T bin "$dest"
check
