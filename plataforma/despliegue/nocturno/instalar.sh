#!/bin/sh
# Instala el despliegue nocturno de gipuzkoa mugituz (#91). Se ejecuta como root desde esta carpeta:
#   sudo sh plataforma/despliegue/nocturno/instalar.sh
# Copia (no enlaza) el guion: ni as ni el equipo pueden cambiar lo que se ejecuta con sudo sin volver a instalar.
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" -eq 0 ] || { echo "Ejecutar como root" >&2; exit 1; }
id as >/dev/null

id despliegue >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /nonexistent \
    --shell /usr/sbin/nologin --user-group despliegue

install -d -o as -g as -m 0755 /var/lib/mugituz-despliegue
install -o root -g root -m 0755 mugituz_despliegue.py /usr/local/sbin/mugituz-despliegue

install -o root -g root -m 0440 sudoers /etc/sudoers.d/.020_mugituz-despliegue.nuevo
if visudo -cf /etc/sudoers.d/.020_mugituz-despliegue.nuevo; then
    mv /etc/sudoers.d/.020_mugituz-despliegue.nuevo /etc/sudoers.d/020_mugituz-despliegue
else
    rm -f /etc/sudoers.d/.020_mugituz-despliegue.nuevo
    echo "Regla de sudo inválida: no se instala" >&2
    exit 1
fi

install -o root -g root -m 0644 mugituz-despliegue.service mugituz-despliegue.timer \
    mugituz-despliegue-arranque.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mugituz-despliegue.timer
systemctl enable mugituz-despliegue-arranque.service
systemctl list-timers mugituz-despliegue.timer --no-pager
