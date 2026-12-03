#!/usr/bin/env python3
"""
Baut die Schul-Webseite.

    python3 scripts/build.py              -> baut nach ./dist
    python3 scripts/build.py --out PFAD   -> baut nach PFAD (nutzt der Server-Hook)

Ablauf:
  1. Alles aus site/ wird kopiert. Ordner und Dateien, die mit "_" oder "."
     beginnen (z. B. site/_vorlage), werden NICHT veröffentlicht.
  2. Jeder Unterordner von site/ mit einer index.html ist ein "Angebot".
     Titel, Symbol, Farbe usw. stehen als <meta name="angebot:..."> in dieser
     index.html (siehe site/_vorlage/index.html).
  3. Die Startseite wird aus templates/startseite.html erzeugt und listet
     automatisch alle Angebote auf.
  4. Platzhalter {{SCHULNAME}} und {{UNTERTITEL}} werden in allen HTML-Dateien
     durch die Werte aus config.json ersetzt.

Nur Python-Standardbibliothek, keine Abhängigkeiten.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "site"
TEMPLATE = ROOT / "templates" / "startseite.html"
CONFIG = ROOT / "config.json"
MARKER = ".schule-build"  # kennzeichnet Build-Ordner, damit nie etwas anderes gelöscht wird

FARBEN = ("blau", "gruen", "orange", "lila", "rot", "tuerkis", "pink", "gelb")
RESERVIERT = {"assets"}
ORDNERNAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Eingebundene Fremd-Ressourcen (Skripte, Schriften, Bilder von fremden Servern)
# sind aus Datenschutzgründen unerwünscht und werden von der CSP ohnehin blockiert.
EXTERN = re.compile(
    r"""<(?:script|link|img|iframe|audio|video|source|embed|object)\b[^>]*"""
    r"""\b(?:src|href|data)\s*=\s*["']?(?:https?:)?//""",
    re.IGNORECASE,
)
NEIN = {"nein", "no", "false", "0", "aus"}


def warn(msg: str) -> None:
    print(f"WARNUNG: {msg}", file=sys.stderr)


def fehler(msg: str) -> None:
    print(f"FEHLER: {msg}", file=sys.stderr)
    sys.exit(1)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


@dataclass
class Angebot:
    ordner: str
    titel: str
    beschreibung: str
    symbol: str
    farbe: str
    reihenfolge: int


class MetaLeser(HTMLParser):
    """Liest <title> und alle <meta name="angebot:..."> aus einer HTML-Datei."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.titel = ""
        self._im_titel = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "meta" and a.get("name", "").startswith("angebot:"):
            self.meta[a["name"][len("angebot:"):].strip().lower()] = a.get("content", "").strip()
        elif tag == "title":
            self._im_titel = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._im_titel = False

    def handle_data(self, data):
        if self._im_titel:
            self.titel += data


def lade_config() -> dict[str, str]:
    try:
        cfg = json.loads(CONFIG.read_text("utf-8"))
    except FileNotFoundError:
        fehler(f"{CONFIG.name} fehlt.")
    except json.JSONDecodeError as e:
        fehler(f"{CONFIG.name} ist kein gültiges JSON: {e}")
    for key in ("schulname", "untertitel"):
        if not isinstance(cfg.get(key), str) or not cfg[key].strip():
            fehler(f'In {CONFIG.name} fehlt "{key}".')
    return cfg


def sammle_angebote() -> list[Angebot]:
    angebote = []
    for ordner in sorted(SITE_DIR.iterdir()):
        name = ordner.name
        if not ordner.is_dir() or name.startswith(("_", ".")) or name in RESERVIERT:
            continue
        index = ordner / "index.html"
        if not index.is_file():
            warn(f"site/{name}/ hat keine index.html und wird nicht verlinkt.")
            continue
        if not ORDNERNAME.match(name):
            warn(f'Ordnername "{name}" ungültig (nur a-z, 0-9 und "-", keine Umlaute/Leerzeichen). Übersprungen.')
            continue

        leser = MetaLeser()
        leser.feed(index.read_text("utf-8"))
        m = leser.meta
        if m.get("anzeigen", "ja").lower() in NEIN:
            continue

        farbe = m.get("farbe", "blau").lower()
        if farbe not in FARBEN:
            warn(f'site/{name}: Farbe "{farbe}" unbekannt, nehme "blau". Erlaubt: {", ".join(FARBEN)}')
            farbe = "blau"
        try:
            reihenfolge = int(m.get("reihenfolge", "100"))
        except ValueError:
            warn(f"site/{name}: angebot:reihenfolge muss eine Zahl sein.")
            reihenfolge = 100

        angebote.append(Angebot(
            ordner=name,
            titel=m.get("titel") or leser.titel.split("–")[0].strip() or name.capitalize(),
            beschreibung=m.get("beschreibung", ""),
            symbol=m.get("symbol") or "📘",
            farbe=farbe,
            reihenfolge=reihenfolge,
        ))
    angebote.sort(key=lambda a: (a.reihenfolge, a.titel.lower()))
    return angebote


def render_angebote(angebote: list[Angebot]) -> str:
    if not angebote:
        return '<p class="leer">Hier gibt es bald etwas zu entdecken! 🌱</p>'
    karten = []
    for a in angebote:
        text = f'\n        <span class="karte__text">{esc(a.beschreibung)}</span>' if a.beschreibung else ""
        karten.append(
            f'    <li>\n'
            f'      <a class="karte farbe-{a.farbe}" href="{a.ordner}/">\n'
            f'        <span class="karte__symbol" aria-hidden="true">{esc(a.symbol)}</span>\n'
            f'        <span class="karte__titel">{esc(a.titel)}</span>{text}\n'
            f'      </a>\n'
            f'    </li>'
        )
    return '<ul class="raster" role="list">\n' + "\n".join(karten) + "\n  </ul>"


def build(out: Path) -> None:
    cfg = lade_config()
    if (SITE_DIR / "index.html").exists():
        fehler("site/index.html darf es nicht geben – die Startseite wird automatisch erzeugt "
               "(Vorlage: templates/startseite.html).")

    out = out.resolve()
    if out in (ROOT, SITE_DIR) or ROOT.is_relative_to(out):
        fehler(f"Ungültiger Ausgabeordner: {out}")
    if out.exists() and not (out / MARKER).exists():
        fehler(f"{out} existiert und ist kein Build-Ordner – wird nicht überschrieben.")

    angebote = sammle_angebote()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".build-", dir=out.parent))
    try:
        ziel = tmp / "site"
        shutil.copytree(SITE_DIR, ziel,
                        ignore=lambda _d, names: [n for n in names if n.startswith(("_", "."))])

        startseite = (TEMPLATE.read_text("utf-8")
                      .replace("{{ANGEBOTE}}", render_angebote(angebote))
                      .replace("{{STAND}}", dt.date.today().strftime("%d.%m.%Y")))
        (ziel / "index.html").write_text(startseite, "utf-8")

        ersetzungen = {
            "{{SCHULNAME}}": esc(cfg["schulname"]),
            "{{UNTERTITEL}}": esc(cfg["untertitel"]),
        }
        for datei in ziel.rglob("*.html"):
            text = datei.read_text("utf-8")
            if EXTERN.search(text):
                warn(f"{datei.relative_to(ziel)} bindet Inhalte von fremden Servern ein "
                     "(Datenschutz!). Bitte Dateien lokal unter site/ ablegen.")
            neu = text
            for alt, wert in ersetzungen.items():
                neu = neu.replace(alt, wert)
            if neu != text:
                datei.write_text(neu, "utf-8")

        (ziel / MARKER).write_text("Von scripts/build.py erzeugt. Nicht von Hand ändern.\n", "utf-8")
        ziel.chmod(0o755)

        if out.exists():
            shutil.rmtree(out)
        ziel.rename(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"Fertig: {len(angebote)} Angebot(e) -> {out}")
    for a in angebote:
        print(f"  {a.symbol}  {a.titel}  (/{a.ordner}/)")


def main() -> None:
    p = argparse.ArgumentParser(description="Baut die Schul-Webseite.")
    p.add_argument("--out", type=Path, default=ROOT / "dist", help="Ausgabeordner (Standard: dist/)")
    build(p.parse_args().out)


if __name__ == "__main__":
    main()
