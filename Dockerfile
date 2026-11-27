# Localización de buses Dbus: mapa, histórico y predicción. Multiplataforma: linux/amd64, linux/arm64
# (Raspberry Pi 4/5 con SO de 64 bits) y linux/arm/v7. Solo biblioteca estándar de Python.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Madrid \
    PUERTO=8080 \
    DBUS_DATOS=/app/datos

# openssl: solo para generar el certificado local si se usa --https. tzdata ya viene en la imagen.
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssl \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd -g 1000 dbus && useradd -u 1000 -g 1000 -M -d /app/datos dbus

WORKDIR /app
COPY localizacion_buses/ localizacion_buses/
COPY muestras/ muestras/
COPY despliegue/docker/ despliegue/docker/

VOLUME ["/app/datos"]
EXPOSE 8080

HEALTHCHECK --interval=60s --timeout=15s --start-period=180s --retries=3 \
  CMD ["python", "despliegue/docker/salud.py"]

ENTRYPOINT ["python", "despliegue/docker/entrypoint.py"]
CMD ["python", "-m", "localizacion_buses", "mapa", "--host=0.0.0.0", "--no-abrir"]
