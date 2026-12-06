#!/bin/sh
# selfoss expects data/{cache,sqlite,favicons,thumbnails} to already exist; it
# never creates them itself. The data/ volume is typically a fresh, empty
# bind mount or named volume, so bootstrap the subdirectories on every start.
set -e
mkdir -p /run/php
if [ -z "${SELFOSS_PASSWORD:-}" ] && [ -n "${SELFOSS_PASSWORD_FILE:-}" ]; then
    SELFOSS_PASSWORD="$(cat "$SELFOSS_PASSWORD_FILE")"
    export SELFOSS_PASSWORD
fi
cd /var/www/htdocs/data
mkdir -p cache sqlite favicons thumbnails
# Not recursive: data/ can hold tens of thousands of thumbnails, and files
# selfoss writes are already owned by www-data.
chown www-data:www-data . cache sqlite favicons thumbnails
exec "$@"
