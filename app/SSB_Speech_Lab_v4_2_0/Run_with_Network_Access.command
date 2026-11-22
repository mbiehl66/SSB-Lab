#!/bin/zsh
# SSB Speech Lab — start with access from other devices on the local network.
#
# The loopback window stays plain HTTP; a second HTTPS listener is opened for
# the LAN. The key link and certificate instructions are printed in Terminal.
set -euo pipefail
HERE="${0:A:h}"
export SSB_LAB_LAN=1
export SSB_LAB_TLS=1
exec "$HERE/Update_or_Run_v4_2.command" "$@"
