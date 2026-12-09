# Python 3.12 (la misma versión del CI) sobre Debian 12 «bookworm».
# Debian 11 «bullseye» ya no tiene soporte y sus paquetes de seguridad
# devuelven 404, lo que rompía el apt-get install.
FROM python:3.12-slim-bookworm

# Configuración básica de Python
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# INSTALAMOS DEPENDENCIAS DEL SISTEMA (CRÍTICO PARA WEASYPRINT)
# El Python de la imagen está en /usr/local, así que no hacen falta los
# paquetes python3-* de Debian.
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias de Python
COPY requirements.txt /app/
RUN pip install --upgrade pip
RUN pip install -r requirements.txt
RUN pip install playwright
# Instalamos las dependencias del sistema y el navegador Chromium
RUN playwright install --with-deps chromium
# Copiar el código
COPY . /app/

# Recopilar archivos estáticos (necesario para Swagger UI y WhiteNoise)
# Usamos una SECRET_KEY temporal porque Django la requiere para cualquier comando manage.py
# La key real se inyecta en runtime vía variables de entorno de Render
RUN SECRET_KEY=temp-build-key DATABASE_URL=sqlite:///tmp.db python manage.py collectstatic --noinput

# Comando de arranque para Render usando Gunicorn y auto-correr migraciones
# --timeout 180: WeasyPrint necesita más de 30s para PDFs grandes (manual=489KB/48 páginas)
# --workers 1: Render Free tiene 512MB RAM, 1 worker evita OOM al generar PDFs
# --access-logfile -: Imprime logs de cada request HTTP en la consola de Render
CMD sh -c "python manage.py migrate && gunicorn contrataciones.wsgi:application --bind 0.0.0.0:$PORT --timeout 180 --workers 1 --access-logfile -"
