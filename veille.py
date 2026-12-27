"""Veille : annonce dans Discord les nouvelles versions stables de la stack.

Pour suivre un outil de plus, ajouter une ligne dans SOURCES.
Aucune dépendance externe : uniquement la bibliothèque standard.
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ETAT = Path(__file__).with_name("etat.json")
STABLE = re.compile(r"v?\d+(\.\d+)+")  # écarte alpha, beta, RC, dev


def lire(url):
    # Discord et certains registres refusent le User-Agent par défaut de Python
    req = urllib.request.Request(url, headers={"User-Agent": "brainstore-ops/1.0"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        return json.load(rep)


def flutter():
    d = lire("https://storage.googleapis.com/flutter_infra_release/releases/releases_linux.json")
    actuel = d["current_release"]["stable"]
    r = next(x for x in d["releases"] if x["hash"] == actuel and x["channel"] == "stable")
    dart = r.get("dart_sdk_version", "?").split()[0]
    return r["version"], f"Dart {dart}", "https://docs.flutter.dev/release/release-notes"


def pub(paquet):
    def source():
        v = lire(f"https://pub.dev/api/packages/{paquet}")["latest"]["version"]
        return v, "", f"https://pub.dev/packages/{paquet}/changelog"
    return source


def packagist(paquet):
    def source():
        versions = lire(f"https://repo.packagist.org/p2/{paquet}.json")["packages"][paquet]
        stables = [x["version"] for x in versions if STABLE.fullmatch(x["version"])]
        v = max(stables, key=lambda s: tuple(int(n) for n in s.lstrip("v").split(".")))
        return v, "", f"https://github.com/{paquet}/releases/tag/{v}"
    return source


SOURCES = {
    "Flutter": flutter,
    "Drift": pub("drift"),
    "Riverpod": pub("flutter_riverpod"),
    "Laravel": packagist("laravel/framework"),
}


def publier(texte):
    corps = json.dumps({"content": texte[:2000], "allowed_mentions": {"parse": []}}).encode()
    req = urllib.request.Request(
        os.environ["DISCORD_WEBHOOK"], data=corps,
        headers={"Content-Type": "application/json", "User-Agent": "brainstore-ops/1.0"})
    urllib.request.urlopen(req, timeout=30).close()


def formater(nom, version, detail, lien, ancienne):
    avant = f" (avant : {ancienne})" if ancienne else ""
    detail = f", {detail}" if detail else ""
    return f"- **{nom} {version}**{detail}{avant} : <{lien}>"


def main():
    etat = json.loads(ETAT.read_text()) if ETAT.exists() else {}
    premiere_fois = not etat
    lignes, erreurs = [], []
    for nom, source in SOURCES.items():
        try:
            version, detail, lien = source()
        except Exception as e:  # une source en panne ne bloque pas les autres
            erreurs.append(f"{nom} : {type(e).__name__} {e}")
            continue
        ancienne = etat.get(nom)
        if version != ancienne:
            lignes.append(formater(nom, version, detail, lien, ancienne))
            etat[nom] = version
    if lignes:
        titre = "**Veille activée, versions actuelles**" if premiere_fois else "**Nouvelles versions**"
        publier("\n".join([titre, *lignes]))
        # Écrit seulement après l'envoi : si Discord échoue, on réessaie demain
        ETAT.write_text(json.dumps(etat, indent=2, ensure_ascii=False) + "\n")
    print("\n".join(lignes) or "Rien de nouveau.")
    if erreurs:
        sys.exit("Sources en erreur :\n" + "\n".join(erreurs))


if __name__ == "__main__":
    main()
