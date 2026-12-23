# Studio for a team. See "Run it for your team" in README.md.
FROM python:3.13-slim-trixie

# Node and a C++ compiler are for the room pictures, Chromium is for the tour check.
WORKDIR /app
COPY requirements.txt .
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends nodejs g++ \
 && pip install --no-cache-dir -r requirements.txt \
 && playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/*

COPY build.py LICENSE ./
COPY drafttour drafttour
COPY projects projects
# The models of the collections are not in git. The image gets them inside it, so the server never has to download one.
RUN python -m drafttour.packs --into drafttour/library
COPY docker/start.sh /start.sh

# Blender is not included, so realistic light is switched off.
ENV DRAFTTOUR_HOME=/data DRAFTTOUR_OFF=light HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=4)"]
ENTRYPOINT ["sh", "/start.sh"]
