#!/bin/sh
# Only provision this dedicated database. Never erase or reseed existing documents.
set -eu
umask 077
base=http://127.0.0.1:5984
request() {
  printf 'user = "%s:%s"\n' "$COUCHDB_USER" "$COUCHDB_PASSWORD" |
    curl --config - -sS --max-time 5 -o /dev/null -w '%{http_code}' \
      -H 'Content-Type: application/json' "$@"
}
tries=0
until [ "$(request "$base/_users")" = 200 ]; do
  tries=$((tries+1))
  [ "$tries" -lt 60 ] || exit 1
  sleep 2
done
case "$(request -X PUT "$base/obsidian")" in
  201|202|412) ;;
  *) exit 1 ;;
esac
user="$base/_users/org.couchdb.user:vaultsync"
case "$(request "$user")" in
  200) ;;
  404)
    # The client password is generated as hex. Keep it out of process arguments.
    printf '{"name":"vaultsync","password":"%s","roles":[],"type":"user"}' "$SYNC_PASSWORD" >/tmp/client-$$.json
    trap 'rm -f "/tmp/client-$$.json"' EXIT
    case "$(request -X PUT --data-binary "@/tmp/client-$$.json" "$user")" in
      201|202) ;;
      *) exit 1 ;;
    esac ;;
  *) exit 1 ;;
esac
acl='{"admins":{"names":[],"roles":["_admin"]},"members":{"names":["vaultsync"],"roles":[]}}'
[ "$(request -X PUT -d "$acl" "$base/obsidian/_security")" = 200 ]
COUCHDB_USER=vaultsync
COUCHDB_PASSWORD="$SYNC_PASSWORD"
[ "$(request "$base/obsidian")" = 200 ]