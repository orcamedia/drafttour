#!/bin/sh
# Run as the owner of the data folder, never as root, so that the files belong to whoever made the folder.
set -e
if [ "$(id -u)" = 0 ]; then
  if [ "$(stat -c %u /data)" = 0 ]; then chown 1000:1000 /data; fi
  exec setpriv --reuid="$(stat -c %u /data)" --regid="$(stat -c %g /data)" --clear-groups python build.py --serve 8080
fi
exec python build.py --serve 8080
