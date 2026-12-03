# Bequeme Abkürzungen. Alles geht auch ohne make (siehe README).
.PHONY: build serve docker docker-stop logs neu clean

build:          ## Seite nach dist/ bauen (ohne Docker)
	python3 scripts/build.py

serve: build    ## Schnelltest ohne Docker: http://localhost:8000
	@echo "→ http://localhost:8000  (Strg+C zum Beenden)"
	python3 -m http.server 8000 --bind 127.0.0.1 --directory dist

docker:         ## Genau wie auf dem Server (Container): http://localhost:8080
	docker compose up -d --build --wait
	@echo "→ http://localhost:$${SCHULE_PORT:-8080}  (beenden mit: make docker-stop)"

docker-stop:
	docker compose down

logs:
	docker compose logs -f

neu:            ## Neues Angebot anlegen: make neu NAME=kunst
	@test -n "$(NAME)" || { echo "Bitte so aufrufen: make neu NAME=kunst"; exit 1; }
	@echo "$(NAME)" | grep -Eq '^[a-z0-9][a-z0-9-]*$$' || { echo "Nur a-z, 0-9 und - erlaubt (ue statt ü)"; exit 1; }
	@test ! -e "site/$(NAME)" || { echo "site/$(NAME) gibt es schon"; exit 1; }
	cp -r site/_vorlage "site/$(NAME)"
	@echo "Angelegt: site/$(NAME)/index.html – jetzt Titel, Symbol und Farbe anpassen."

clean:
	rm -rf dist
