#!/bin/sh
# Hydra-OS's install. The README's one command fetches this file into a new folder of its own and runs it from a chat
# in the Claude app's Code tab:
#
#   /bin/sh install.sh <the process that started that chat's shell> [--helpers no]
#
# What it does, in order:
# 1. It goes on only when that process is Claude Code, so setup can use that chat's own Claude Code and the Mac needs
#    nothing else installed. Run any other way, it says so in one line and goes no further.
# 2. It fetches catalog.json, this repo's list of what it publishes, and its signature, catalog.json.sig, and checks the
#    signature with Hydra-OS's public key, written out below. TRANSPARENCY.md and the download page print the key's
#    fingerprint, to compare.
# 3. It fetches the Hydra-OS zip the list names and checks its sha256 against the list.
# 4. When both match, it unpacks the zip here and runs Hydra-OS's own setup from it, with that Claude Code. When either
#    doesn't, it says so in one line and changes nothing.
#
# That confirms the download matches what this repo publishes, not that the code is safe: read it if you wish. It uses
# only the Mac's own tools, curl, openssl, plutil and ditto, and nothing of git, Apple's developer tools or the Mac's
# own Python.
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
from=https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate
if /usr/bin/curl -fsSL --proto '=https' -O "$from/catalog.json" -O "$from/catalog.json.sig" &&
  printf '%s\n' '-----BEGIN PUBLIC KEY-----' 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEDftLcdylOmR9zkw9faD4TsIB1nvQsT64WnVvsiY32R0TN/VDaS1pZegQumClEySA08LDiEiN1hqBZnp65slBmQ==' '-----END PUBLIC KEY-----' > key.pem &&
  /usr/bin/openssl base64 -d -A -in catalog.json.sig -out catalog.der &&
  /usr/bin/openssl dgst -sha256 -verify key.pem -signature catalog.der catalog.json >/dev/null 2>&1 &&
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
