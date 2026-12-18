#!/usr/bin/env python3
"""Ajoute un événement sourcé à data/events.json (la source est obligatoire).

Exemple :
  python3 scripts/add_event.py --date 2026-03-02 --lat 48.73 --lon 37.58 --place Kramatorsk \
    --title "Frappe sur ..." --type "Frappe" --precision ville \
    --source-name "ISW" --source-url "https://..." --status "confirmé"
Types usuels : "Mouvement du front", "Frappe", "Revendication", "Analyse".
"""
import argparse, json, pathlib, re, unicodedata

path = pathlib.Path(__file__).resolve().parent.parent / "data/events.json"
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for k in ("date", "place", "title", "type", "precision", "source-name", "source-url"):
    ap.add_argument(f"--{k}", required=True)
ap.add_argument("--lat", type=float, required=True)
ap.add_argument("--lon", type=float, required=True)
ap.add_argument("--status", default="à vérifier")
ap.add_argument("--note", default="")
a = ap.parse_args()

if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
    raise SystemExit("--date doit être au format AAAA-MM-JJ")
if not a.source_url.startswith(("http://", "https://")):
    raise SystemExit("--source-url doit être une URL http(s)")
if not (-90 <= a.lat <= 90 and -180 <= a.lon <= 180):
    raise SystemExit("Coordonnées invalides : vérifie lat/lon")

slug = unicodedata.normalize("NFKD", a.place).encode("ascii", "ignore").decode().lower()
slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
doc = json.loads(path.read_text(encoding="utf-8"))
new_id = f"{a.date}-{slug}"
if any(e["id"] == new_id for e in doc["events"]):
    new_id += f"-{len(doc['events'])}"
doc["events"].append({
    "id": new_id, "date": a.date, "lat": a.lat, "lon": a.lon, "place": a.place, "title": a.title,
    "type": a.type, "precision": a.precision, "status": a.status,
    "source_name": a.source_name, "source_url": a.source_url, "note": a.note,
})
doc["events"].sort(key=lambda e: e["date"])
from validate import validate_events
validate_events(doc["events"])
path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Ajouté :", new_id)
