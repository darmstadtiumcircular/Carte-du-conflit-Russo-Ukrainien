#!/usr/bin/env python3
"""Met à jour la carte : récupère l'historique DeepState, régénère data/frontline.json puis la page.

Usage: python3 scripts/update.py

Source : dépôt communautaire github.com/cyterat/deepstate-map-data (un MultiPolygon de la zone
occupée par jour, publié par ce dépôt vers 03:00 UTC). Si ce miroir n'est plus alimenté, ce script
l'indique : la carte ne peut pas être plus fraîche que sa source.
L'historique avant 2024-07-08 vient de VIINA (figé) ; pour le recalculer : voir scripts/build_data.py.
"""
import datetime, json, os, pathlib, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "scripts"))
import build_data  # noqa: E402
import gdelt_events  # noqa: E402

REPO = "https://github.com/cyterat/deepstate-map-data.git"
MAX_AGE_DAYS = 3


def main():
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "clone", "--depth", "1", REPO, tmp + "/src"], check=True)
        # historique DeepState quotidien (dossier data/) + historique VIINA figé lu dans data/viina_cache.json
        build_data.main(str(pathlib.Path(tmp) / "src" / "data"), None, str(root / "data/frontline.json"))

    last = json.loads((root / "data/frontline.json").read_text(encoding="utf-8"))["series"][-1]["date"]
    age = (datetime.date.today() - datetime.date.fromisoformat(last)).days
    if age > MAX_AGE_DAYS:
        print(f"ATTENTION : la dernière donnée date du {last} ({age} jours). La source amont n'est plus à jour.", file=sys.stderr)

    # Événements automatiques GDELT : une panne de GDELT ne doit jamais bloquer la mise à jour du front.
    days = os.environ.get("GDELT_BACKFILL_DAYS", "").strip()
    try:
        gdelt_events.run(days=int(days) if days else None)
    except SystemExit as e:
        print("GDELT ignoré :", e, file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print("GDELT ignoré (erreur) :", repr(e), file=sys.stderr)

    subprocess.run([sys.executable, str(root / "scripts/build_site.py")], check=True)


if __name__ == "__main__":
    main()
