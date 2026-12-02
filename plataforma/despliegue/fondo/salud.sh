#!/bin/sh
# Sano si el fondo existe y tiene menos de 9 días (se regenera cada 7).
test -n "$(find /data/gipuzkoa.pmtiles -mtime -9 2>/dev/null)"
