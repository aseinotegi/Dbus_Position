#!/bin/sh
# Instala la base de experimentos de Garaiz (#91). Se ejecuta como root desde esta carpeta, en la copia
# de producción de as con main revisada (nunca desde la del usuario equipo):
#   cd /home/as/Dbus_Position && sudo sh plataforma/despliegue/experimentos/instalar.sh
# Copia (no enlaza) el guion: ni as ni el equipo pueden cambiar lo que se ejecuta con sudo sin volver a instalar.
# No crea el contenedor ni toca la base de producción: eso lo hace la primera «preparar».
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" -eq 0 ] || { echo "Ejecutar como root" >&2; exit 1; }
id as >/dev/null
id equipo >/dev/null
id -nG as | tr ' ' '\n' | grep -qx docker || { echo "as debe poder usar Docker (grupo docker)" >&2; exit 1; }
# Docker anterior a la 28 dejaba llegar desde la red local a puertos publicados en 127.0.0.1 (la clave protege igual)
version=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo 0)
[ "${version%%.*}" -ge 28 ] 2>/dev/null || echo "Aviso: Docker $version; conviene la 28 o posterior" >&2

install -d -o as -g as -m 0700 /var/lib/mugituz-experimentos
# Cadenas de conexión completas para el programa de equipo, sin que pasen por la pantalla (setgid: grupo equipo)
install -d -o as -g equipo -m 2750 /var/lib/mugituz-experimentos-conexion
install -o root -g root -m 0755 mugituz_experimentos.py /usr/local/sbin/mugituz-experimentos

install -o root -g root -m 0440 sudoers /etc/sudoers.d/.030_mugituz-experimentos.nuevo
if visudo -cf /etc/sudoers.d/.030_mugituz-experimentos.nuevo; then
    mv /etc/sudoers.d/.030_mugituz-experimentos.nuevo /etc/sudoers.d/030_mugituz-experimentos
else
    rm -f /etc/sudoers.d/.030_mugituz-experimentos.nuevo
    echo "Regla de sudo inválida: no se instala" >&2
    exit 1
fi
sudo -l -U equipo /usr/local/sbin/mugituz-experimentos estado >/dev/null
echo "Instalado. Primera preparación: los días reservados (evaluador) y después «preparar», como equipo."
