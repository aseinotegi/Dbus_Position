#!/bin/sh
# Salud del servicio «copias»: la última copia salió bien y tiene menos de 26 h.
grep -q '"ok": true' /copias/ultima.json 2>/dev/null || exit 1
[ -n "$(find /copias -maxdepth 1 -name ultima.json -mmin -1560)" ]
