# Stufe 1: Seite bauen (Startseite erzeugen, Platzhalter ersetzen)
FROM python:3.13-alpine AS build
WORKDIR /src
COPY config.json ./
COPY scripts/ scripts/
COPY templates/ templates/
COPY site/ site/
RUN python3 scripts/build.py --out /src/dist

# Stufe 2: Nur die fertigen Dateien mit nginx ausliefern (läuft ohne root, Port 8080)
FROM nginxinc/nginx-unprivileged:stable-alpine
LABEL de.schule.projekt="schule"
COPY deploy/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build --chmod=a+rX /src/dist /usr/share/nginx/html
EXPOSE 8080
