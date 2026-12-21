#!/bin/bash
set -euo pipefail
# Dell driver 2FGYM, iDRAC Tools for Linux 11.4.0.0
url=https://downloads.dell.com/FOLDER13988164M/1/Dell-iDRACTools-Web-LX-11.4.0.0-1435_A00.tar.gz
digest=b706d0ac3f09e74a32a9e6dfa883641e1edb0a8d2cbdd85908766f502417c3ca
tool=/opt/dell/srvadmin/sbin/racadm
check() {
    local path
    path=$(command -v racadm || true)
    if [[ -z $path ]]; then path=$tool; fi
    [[ -x $path ]] || return 1
    "$path" help >/dev/null 2>&1 || return 1
    echo "racadm ready at $path"
}
case "${1:---check}" in
    --check) check || { echo "racadm unavailable. Use --install [ARCHIVE]" >&2; exit 1; }; exit 0 ;;
    --install) [[ $# -le 2 ]] || exit 2 ;;
    *) echo "Usage: $0 --check | --install [ARCHIVE]" >&2; exit 2 ;;
esac
if check; then exit 0; fi
source /etc/os-release
[[ $EUID == 0 && $ID == ubuntu && $VERSION_ID == 24.04 && $(dpkg --print-architecture) == amd64 ]] ||
    { echo "Requires root on Ubuntu 24.04 amd64" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
if [[ $# == 2 ]]; then
    cp -- "$2" "$work/tools.tar.gz"
else
    curl --fail --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
        -o "$work/tools.tar.gz" "$url"
fi
cd "$work"
echo "$digest  tools.tar.gz" | sha256sum -c -
tar --no-same-owner --no-same-permissions -xzf tools.tar.gz --wildcards 'iDRACTools/racadm/UBUNTU24/x86_64/*.deb'
cd iDRACTools/racadm/UBUNTU24/x86_64
packages=()
for name in srvadmin-hapi srvadmin-idracadm7 srvadmin-idracadm8; do
    matches=(./"$name"_*.deb)
    [[ ${#matches[@]} == 1 && -f ${matches[0]} && $(dpkg-deb -f "${matches[0]}" Package) == "$name" ]] || exit 1
    packages+=("${matches[0]}")
done
apt-get install -y "${packages[@]}"
if [[ ! -e /usr/local/bin/racadm && ! -L /usr/local/bin/racadm && -x $tool ]]; then
    ln -s "$tool" /usr/local/bin/racadm
fi
check
