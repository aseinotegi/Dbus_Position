#!/bin/sh
grep -q '"ok": true' /estado/externa.json 2>/dev/null || exit 1
[ -n "$(find /estado -maxdepth 1 -name externa.json -mmin -1560)" ]
