# Despliegue en Raspberry Pi

Requisitos: Raspberry Pi 4 o 5 (recomendado con 2 GB o más) con **SO de 64 bits** (Raspberry Pi OS Lite
64‑bit), conexión a internet y, si puede ser, un SSD o un pendrive USB para los datos. El servicio
usa unos 60 MB de RAM y el histórico crece unos 15–25 MB al día con toda la flota.

## 1. Instalar Docker (una sola vez)

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER      # cierra la sesión y vuelve a entrar
docker compose version             # comprobar
```

## 2. Traer el proyecto y arrancar

```bash
git clone https://github.com/aseinotegi/Dbus_Position.git
cd Dbus_Position
cp .env.example .env               # opcional: puerto, líneas, reentrenamiento
mkdir -p datos
docker compose up -d --build       # compila la imagen arm64 en la propia Raspberry (1–3 min)
```

Se levantan **dos servicios**: `dbus` (mapa, histórico de Dbus y predicción) y `recolector` (recopilación
multimodal de Gipuzkoa y Renfe Cercanías en `datos/red/`).

- Mapa: `http://IP-de-la-raspberry:8080/` · vista móvil: `/movil.html`
- Recopilación: `docker compose exec recolector python -m localizacion_buses recopilar --estado`
- Estado: `docker compose ps` (debe decir `healthy`) · registros: `docker compose logs -f`
- El contenedor se reinicia solo (`restart: unless-stopped`), también tras un corte de luz.

Para usar la **ubicación desde el móvil** hace falta HTTPS: descomenta `--https` en `docker-compose.yml`, ejecuta
`docker compose up -d` y abre `https://IP-de-la-raspberry:8080/`. El navegador avisará del certificado autofirmado.

## 3. Seguimiento durante la semana

```bash
curl -s localhost:8080/salud            # {"ok": true, ...}
curl -s localhost:8080/api/historico    # posiciones, viajes, predicciones y error de la estimación
docker compose exec dbus python -m localizacion_buses historico   # informe completo en datos/informes/
```

Copia de seguridad (sin parar el servicio):

```bash
docker compose exec dbus python -c "import sqlite3; s=sqlite3.connect('/app/datos/historico.sqlite'); d=sqlite3.connect('/app/datos/copia.sqlite'); s.backup(d); d.close()"
```

## 4. Actualizar

```bash
git pull && docker compose up -d --build     # los datos de ./datos se conservan
```

## Alternativa: imagen compilada desde el PC

```bash
docker buildx build --platform linux/arm64,linux/amd64 -t USUARIO/dbus-mapa:latest --push .
```
Después, en la Raspberry, cambia `build: .` por `image: USUARIO/dbus-mapa:latest` y ejecuta `docker compose pull && docker compose up -d`.

## Datos en el SSD (recomendado)

Monta el SSD (p. ej. en `/mnt/ssd`) y en `.env` pon `DATOS=/mnt/ssd/dbus`. Los dos servicios guardarán ahí todo.

Espacio orientativo con la configuración por defecto (Gipuzkoa + Cercanías San Sebastián, ficheros originales incluidos):
del orden de **100–300 MB al día**, más los GTFS (unos 45 MB por versión de todos los operadores). En un SSD de
512 GB hay sitio para años. Para recoger toda Euskadi: `OPERADORES=todos` y `RENFE_NUCLEOS=61,60` en `.env`.
