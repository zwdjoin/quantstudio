#!/bin/sh
# Administrator-only template. Does not install or remove any files.
set -eu
[ "${1:-}" = "--approved" ] || { echo "Requires explicit administrator approval" >&2; exit 2; }
[ "$("/usr/bin/id" -u)" = 0 ] || { echo "Run by approved administrator" >&2; exit 2; }
case "${2:-}" in
  start) /bin/launchctl bootstrap system /Library/LaunchDaemons/org.quantstudio.witness.plist ;;
  stop|rollback) /bin/launchctl bootout system/org.quantstudio.witness ;;
  status) /bin/launchctl print system/org.quantstudio.witness ;;
  *) echo "Usage: service-control.sh --approved start|stop|status|rollback" >&2; exit 2 ;;
esac
