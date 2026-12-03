# Webseite der Grundschule

Statische, kinderfreundliche Schul-Webseite. Sie kommt ohne Datenbank, PHP, Cookies und Tracking aus.
Die Startseite listet **automatisch** alle Angebote (Mathe, Deutsch …) auf.
Veröffentlicht wird mit einem einfachen `git push`.

## Aufbau

```
config.json              Schulname und Untertitel
site/                    Inhalt der Webseite
  assets/css/style.css   gemeinsames Design für alle Seiten
  mathe/index.html       ein Angebot = ein Ordner mit index.html
  deutsch/index.html
  _vorlage/index.html    Vorlage für neue Angebote (wird nicht veröffentlicht)
  impressum/, datenschutz/, 404.html
templates/startseite.html  Vorlage der Startseite (die Kacheln werden eingesetzt)
scripts/build.py         baut die Seite nach dist/ (nur Python 3, keine Pakete)
Dockerfile               baut die Seite und verpackt sie in einen nginx-Container
docker-compose.yml       startet den Container (lokal und auf dem Server identisch)
deploy/nginx/default.conf                nginx im Container (Security-Header usw.)
deploy/nginx/reverse-proxy-beispiel.conf Beispiel für deinen vorhandenen Reverse Proxy
deploy/git-hooks/post-receive            Server-Hook: git push -> neu bauen und starten
```

**Betrieb:** Internet → **Reverse Proxy** auf dem Server (TLS, Zertifikat) → `127.0.0.1:8080` →
**Container** (nginx ohne root, schreibgeschützt, liefert die fertige Seite aus).

**Regeln:**
- Jeder Ordner in `site/` mit einer `index.html` erscheint als Kachel auf der Startseite.
- Titel, Text, Symbol, Farbe und Reihenfolge der Kachel stehen als `<meta name="angebot:...">` in der `index.html` des Ordners.
- Mit `<meta name="angebot:anzeigen" content="nein">` erscheint eine Seite nicht als Kachel (z. B. Impressum).
- Ordner und Dateien, die mit `_` oder `.` beginnen, werden nicht veröffentlicht.
- Ordnernamen bestehen nur aus `a-z`, `0-9` und `-` (also `ue` statt `ü`).

## Neues Angebot anlegen

```sh
make neu NAME=kunst          # kopiert site/_vorlage nach site/kunst
# site/kunst/index.html bearbeiten: Meta-Angaben + Inhalt
make serve                   # ansehen
git add . && git commit -m "Kunst hinzugefügt" && git push
```

Bilder und PDFs legst du einfach in den Ordner des Angebots und verlinkst sie relativ, z. B.
`<img src="bild.jpg" alt="Beschreibung">`. Eingebunden werden nur Dateien vom eigenen Server.
YouTube, Google Fonts und CDNs blockiert der Server aus Datenschutzgründen, und der Build warnt davor.

## Lokal testen

| Befehl | Adresse | Wofür |
|---|---|---|
| `make docker` / `make docker-stop` | http://localhost:8080 | **genau wie auf dem Server**: derselbe Container mit Security-Headern und CSP |
| `make serve` | http://localhost:8000 | Schnelltest ohne Docker, nur Python 3 nötig |

Läuft eine Seite mit `make serve`, aber nicht mit `make docker`, blockiert meist die
Content-Security-Policy etwas, zum Beispiel ein `style="..."`-Attribut oder ein externes Skript.
Die Browser-Konsole (F12) zeigt dann den Grund.

Ohne `make`: `docker compose up -d --build` bzw. `python3 scripts/build.py && python3 -m http.server 8000 --directory dist`

## Server einrichten (einmalig)

Voraussetzungen: Docker mit Compose-Plugin (`docker compose version`), git, der vorhandene nginx-Reverse-Proxy mit Zertifikat.
Python braucht der Server nicht, gebaut wird im Container.

```sh
# 1. Benutzer nur für das Deployment (kann per SSH ausschließlich git, keine Shell)
grep -q git-shell /etc/shells || echo /usr/bin/git-shell | sudo tee -a /etc/shells
sudo adduser --disabled-password --gecos "" --shell /usr/bin/git-shell deploy
sudo usermod -aG docker deploy                    # darf Container starten (siehe Sicherheit!)
sudo mkdir -p /home/deploy/.ssh
sudo nano /home/deploy/.ssh/authorized_keys        # deinen öffentlichen SSH-Schlüssel eintragen
sudo chown -R deploy:deploy /home/deploy/.ssh && sudo chmod 700 /home/deploy/.ssh && sudo chmod 600 /home/deploy/.ssh/authorized_keys

# 2. Git-Repository mit Deploy-Hook (post-receive aus deploy/git-hooks/, z. B. per scp hochladen)
sudo mkdir -p /srv/git /srv/schule
sudo git init --bare -b main /srv/git/schule.git
sudo cp post-receive /srv/git/schule.git/hooks/post-receive
sudo chmod +x /srv/git/schule.git/hooks/post-receive
sudo chown -R deploy:deploy /srv/git/schule.git /srv/schule

# 3. Optional: anderen Port wählen, falls 8080 auf dem Server schon belegt ist
echo "SCHULE_PORT=8081" | sudo -u deploy tee /srv/schule/.env

# 4. Reverse Proxy: Block aus deploy/nginx/reverse-proxy-beispiel.conf übernehmen,
#    server_name, Zertifikatspfade und Port (proxy_pass) anpassen
sudo nginx -t && sudo systemctl reload nginx
```

Auf deinem Rechner:

```sh
git remote add origin deploy@DEIN-SERVER:/srv/git/schule.git
git push -u origin main
```

Der Hook baut das Image und startet den Container. Danach ist die Seite unter https://schule.abc.com erreichbar.
Der Container startet nach einem Neustart des Servers automatisch (`restart: unless-stopped`).

**Läuft der Reverse Proxy selbst in Docker?** Dann erreicht er `127.0.0.1` des Hosts nicht.
Verbinde stattdessen beide Container über ein gemeinsames Docker-Netzwerk und nutze `proxy_pass http://schule-web-1:8080;`.

## Veröffentlichen

```sh
git push
```

Der Hook auf dem Server baut ein neues Image und tauscht den Container aus. Das dauert etwa eine Sekunde.
Schlägt der Build fehl (z. B. ein Fehler in `config.json`), läuft die alte Version weiter.
Der Push zeigt dann die Fehlermeldung an.

**Rollback:** die Änderung lokal rückgängig machen und erneut pushen:

```sh
git revert HEAD && git push
```

**Logs und Status auf dem Server:** `docker logs schule-web-1`, `docker ps`

Änderst du den Hook, musst du ihn erneut nach `/srv/git/schule.git/hooks/` kopieren.
Alles andere, auch die nginx-Konfiguration im Container und das Dockerfile, wird mit jedem Push aktualisiert.

## Sicherheit und Datenschutz

- Die Seite ist rein statisch: Es gibt kein CMS, keine Logins und keine Formulare und damit kaum Angriffsfläche.
- **Container gehärtet:** nginx läuft ohne root, das Dateisystem ist schreibgeschützt, alle Linux-Capabilities sind entzogen, `no-new-privileges`. Der Port ist nur an `127.0.0.1` gebunden und damit von außen nur über den Reverse Proxy erreichbar.
- Strenge Security-Header (CSP ohne `unsafe-inline`, HSTS, nosniff, Frame-Schutz). Sie werden im Container gesetzt, setze sie im Reverse Proxy nicht doppelt. Erlaubt sind nur `GET` und `HEAD`, versteckte Dateien sind gesperrt.
- Keine Cookies, kein Tracking, keine externen Ressourcen. Der Container protokolliert keine IPs. Im Reverse Proxy werden IPs gekürzt geloggt (siehe Beispiel) und nach 14 Tagen gelöscht.
- **Wichtig:** Wer pushen darf, kann über das Dockerfile beliebige Container auf dem Server starten, und die Gruppe `docker` ist praktisch root. Trage in `authorized_keys` nur vertrauenswürdige Schlüssel ein.
- Barrierefreiheit: gute Kontraste (WCAG AA), Tastaturbedienung, „Zum Inhalt springen“-Link, große Klickflächen, `prefers-reduced-motion`.
