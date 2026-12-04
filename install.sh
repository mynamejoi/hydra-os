#!/bin/sh
# Hydra-OS's install. The README's one command fetches this file into a new folder of its own and runs it from a chat
# in the Claude app's Code tab:
#
#   /bin/sh install.sh <the process that started that chat's shell> [--helpers no]
#
# What it does, in order:
# 1. It goes on only when that process is Claude Code, so setup can use that chat's own Claude Code and the Mac needs
#    nothing else installed. Run any other way, it says so in one line and goes no further.
# 2. Before anything is downloaded, it checks this Mac and the Claude app: macOS 13 or later, a chip Hydra-OS has a
#    Python for, and the Claude app at a version Hydra-OS was tested with, as the app tells its chats or its own
#    Info.plist says. Anything else, it says so in one line and goes no further.
# 3. It fetches catalog.json, this repo's list of what it publishes, and its signature, catalog.json.sig, and checks the
#    signature with Hydra-OS's public keys, written out below: its own, and once there's one, a backup whose private
#    half is kept offline. A signature by either is taken. TRANSPARENCY.md and the download page print each key's
#    fingerprint, to compare.
# 4. It fetches the Hydra-OS zip the list names and checks its sha256 against the list.
# 5. When both match, it unpacks the zip here and runs Hydra-OS's own setup from it, with that Claude Code. When either
#    doesn't, it says so in one line and changes nothing.
#
# That confirms the download matches what this repo publishes, not that the code is safe: read it if you wish. It uses
# only the Mac's own tools, sw_vers, uname, curl, openssl, plutil and ditto, and nothing of git, Apple's developer
# tools or the Mac's own Python.
set -u
claude_code=""
if [ -n "${1:-}" ]; then
  claude_code="$(/bin/ps -o comm= -p "$1" 2>/dev/null)"
  shift
fi
if [ "${claude_code##*/}" != claude ]; then
  echo "This didn't run from a chat in the Claude app's Code tab, so nothing was changed. Start a new chat there and paste the install line again."
  exit 1
fi
older() {  # whether version $1 is older than $2, compared number by number
  a="$1."
  b="$2."
  while [ -n "$b" ]; do
    x="${a%%.*}"
    y="${b%%.*}"
    a="${a#*.}"
    b="${b#*.}"
    x="${x%%[!0-9]*}"  # a part's own number: 2 of 2-beta
    y="${y%%[!0-9]*}"
    [ -n "$x" ] || x=0
    [ -n "$y" ] || y=0
    [ "$x" -lt "$y" ] && return 0
    [ "$x" -gt "$y" ] && return 1
  done
  return 1
}
macos="$(SYSTEM_VERSION_COMPAT=0 /usr/bin/sw_vers -productVersion 2>/dev/null)"  # never the 10.16 of old apps
if [ -z "$macos" ] || older "$macos" 13; then
  echo "Hydra-OS needs macOS 13 Ventura or later, so nothing was changed."
  exit 1
fi
case "$(/usr/bin/uname -m)" in
  arm64|x86_64) ;;  # the chips Hydra-OS's own Python is pinned for, in the zip's scripts/python.pins
  *) echo "Hydra-OS doesn't have a Python for this Mac's chip yet, so nothing was changed."; exit 1 ;;
esac
app="${CLAUDE_CODE_DESKTOP_APP_VERSION:-}"  # the Claude app's own version, as it tells its chats, else its Info.plist
for plist in /Applications/Claude.app/Contents/Info.plist ${HOME:+"$HOME/Applications/Claude.app/Contents/Info.plist"}; do
  [ -z "$app" ] && [ -f "$plist" ] && app="$(/usr/bin/plutil -extract CFBundleShortVersionString raw -o - "$plist" 2>/dev/null)"
done
if [ -z "$app" ]; then
  echo "Hydra-OS couldn't find the Claude app's version, so nothing was changed. Paste the install line into a new chat in the Claude app's Code tab."
  exit 1
fi
if older "$app" 6.28899.2; then  # the oldest Claude app Hydra-OS was tested with
  echo "This Claude app is older than Hydra-OS needs, so nothing was changed. Update the Claude app, then paste the install line into a new chat in its Code tab."
  exit 1
fi
from=https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate
# Hydra-OS's public keys, as its scripts/shop_key.json ships them: its own, then its backup's once there's one
keys='MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEDftLcdylOmR9zkw9faD4TsIB1nvQsT64WnVvsiY32R0TN/VDaS1pZegQumClEySA08LDiEiN1hqBZnp65slBmQ=='
signed() {
  rest="$keys "
  while [ -n "$rest" ]; do
    key="${rest%% *}"
    rest="${rest#* }"
    [ -n "$key" ] || continue
    printf '%s\n' '-----BEGIN PUBLIC KEY-----' "$key" '-----END PUBLIC KEY-----' > key.pem &&
      /usr/bin/openssl dgst -sha256 -verify key.pem -signature catalog.der catalog.json >/dev/null 2>&1 && return 0
  done
  return 1
}
if /usr/bin/curl -fsSL --proto '=https' -O "$from/catalog.json" -O "$from/catalog.json.sig" &&
  /usr/bin/openssl base64 -d -A -in catalog.json.sig -out catalog.der &&
  signed &&
  zip="$(/usr/bin/plutil -extract core.zip raw -o - catalog.json)" &&
  sum="$(/usr/bin/plutil -extract core.sha256 raw -o - catalog.json)" &&
  /usr/bin/curl -fsSL --proto '=https' -o core.zip "$from/$zip" &&
  got="$(/usr/bin/openssl dgst -sha256 core.zip)" && [ "${got##* }" = "$sum" ] &&
  /usr/bin/ditto -x -k core.zip core; then
  echo "The download matches what this repo publishes."
else
  echo "The download didn't match what this repo publishes, so nothing was changed."
  exit 1
fi
exec /bin/sh core/bin/hydra-setup --claude "$claude_code" ${1+"$@"}
