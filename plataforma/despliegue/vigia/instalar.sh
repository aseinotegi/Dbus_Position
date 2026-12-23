#!/bin/sh
# Instala el vigía de contenedores de Garaiz (#547). Se ejecuta como root, desde la copia de producción de as con
# main revisada (nunca desde la del usuario equipo):
#   cd /home/as/Dbus_Position && sudo sh plataforma/despliegue/vigia/instalar.sh
# Copia (no enlaza) el guion. No toca Docker ni Compose. Si la configuración del correo ya existe, no la pisa.
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" -eq 0 ] || { echo "Ejecutar como root" >&2; exit 1; }
id as >/dev/null
id -nG as | tr ' ' '\n' | grep -qx docker || { echo "as debe poder usar Docker (grupo docker)" >&2; exit 1; }

install -d -o as -g as -m 0750 /var/lib/mugituz-vigia
install -d -o root -g root -m 0700 /etc/mugituz-vigia
if [ ! -e /etc/mugituz-vigia/vigia.env ]; then
    install -o root -g root -m 0600 vigia.env.ejemplo /etc/mugituz-vigia/vigia.env
fi
# Aunque ya existiera: solo root la lee (systemd se la pasa al servicio)
chown root:root /etc/mugituz-vigia/vigia.env
chmod 0600 /etc/mugituz-vigia/vigia.env
install -o root -g root -m 0755 mugituz_vigia.py /usr/local/sbin/mugituz-vigia

install -o root -g root -m 0440 sudoers /etc/sudoers.d/.040_mugituz-vigia.nuevo
if visudo -cf /etc/sudoers.d/.040_mugituz-vigia.nuevo; then
    mv /etc/sudoers.d/.040_mugituz-vigia.nuevo /etc/sudoers.d/040_mugituz-vigia
else
    rm -f /etc/sudoers.d/.040_mugituz-vigia.nuevo
    echo "Regla de sudo inválida: no se instala" >&2
    exit 1
fi

install -o root -g root -m 0644 mugituz-vigia.service mugituz-vigia.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mugituz-vigia.timer
systemctl list-timers mugituz-vigia.timer --no-pager

if grep -q '^VIGIA_SMTP_SERVIDOR=..*' /etc/mugituz-vigia/vigia.env; then
    /usr/local/sbin/mugituz-vigia probar || echo "El correo de prueba no salió: revisa /etc/mugituz-vigia/vigia.env" >&2
else
    echo "Falta el correo: rellena /etc/mugituz-vigia/vigia.env (sudo nano) y prueba con"
    echo "  sudo /usr/local/sbin/mugituz-vigia probar"
fi
