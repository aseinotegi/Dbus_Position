# Imagen común a la plataforma y a todos los operadores (recolectores, API, herramientas). Python 3.12, amd64/arm64.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Madrid \
    PUERTO=8080 \
    DBUS_DATOS=/app/datos

# openssl: solo para generar el certificado local si se usa --https. tzdata ya viene en la imagen.
# libexpat1: la necesita osmium (callejero de OpenStreetMap).
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssl libexpat1 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd -g 1000 dbus && useradd -u 1000 -g 1000 -M -d /app/datos dbus

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY plataforma/ plataforma/
COPY operadores/ operadores/
# La versión que enseña Información sale de aquí (primera entrada)
COPY CHANGELOG.md ./

EXPOSE 8000

ENTRYPOINT ["python", "plataforma/despliegue/docker/entrypoint.py"]
CMD ["uvicorn", "plataforma.api.app:app", "--host=0.0.0.0", "--port=8000"]
