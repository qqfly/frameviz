#!/bin/sh
# SPDX-License-Identifier: MIT
# The C++ SDK packager supplies the release and archive checksum.
set -eu
umask 077
case "@FRAMEVIZ_PLATFORM@:$(uname -s):$(uname -m)" in
    linux-arm64:Linux:aarch64|linux-arm64:Linux:arm64|linux-x86_64:Linux:x86_64|linux-x86_64:Linux:amd64|macos-arm64:Darwin:arm64) ;;
    *) echo "This FrameViz SDK requires @FRAMEVIZ_PLATFORM@. Check the OS and CPU architecture." >&2; exit 1 ;;
esac

root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
binary="$root/bin/frameviz-server"
release='@FRAMEVIZ_RELEASE@'
expected='@FRAMEVIZ_HOST_SHA256@'

if [ -n "${FRAMEVIZ_DISCOVERY_PATH:-}" ]; then
    state=$(dirname -- "$FRAMEVIZ_DISCOVERY_PATH")
else
    state=${FRAMEVIZ_HOME:-"$HOME/.local/share/qqfly/frameviz"}
fi
directory="$state/runtimes/$release"
destination="$directory/frameviz-server"

verified() {
    [ -f "$1" ] && [ ! -L "$1" ] && [ -x "$1" ] || return 1
    if command -v sha256sum >/dev/null 2>&1; then
        digest=$(sha256sum < "$1")
    else
        digest=$(shasum -a 256 < "$1")
    fi
    [ "${digest%% *}" = "$expected" ]
}

if ! verified "$binary"; then
    printf '%s\n' 'The bundled FrameViz Host failed SHA-256 verification.' >&2
    exit 1
fi
if ! verified "$destination"; then
    if [ -e "$destination" ] || [ -L "$destination" ]; then
        printf 'An existing FrameViz Host at %s has different contents.\n' "$destination" >&2
        exit 1
    fi
    mkdir -p "$directory"
    staged=$(mktemp "$directory/.install-XXXXXXXX")
    trap 'rm -f -- "$staged"' EXIT
    cp -p "$binary" "$staged"
    if ! ln "$staged" "$destination" 2>/dev/null && ! verified "$destination"; then
        printf 'Could not install the FrameViz Host at %s. An existing runtime has different contents.\n' \
            "$destination" >&2
        exit 1
    fi
fi
printf '%s\n' "$destination"
