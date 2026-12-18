#!/usr/bin/env python3
"""Assemble dist/carte.html (fichier unique, données intégrées) depuis src/template.html + data/*.json.

Usage: python3 scripts/build_site.py
"""
import json, os, pathlib

root = pathlib.Path(__file__).resolve().parent.parent
front = json.loads((root / "data/frontline.json").read_text(encoding="utf-8"))
events = json.loads((root / "data/events.json").read_text(encoding="utf-8"))["events"]

from validate import validate_events, validate_front
validate_events(events)
validate_front(front)

base = json.loads((root / "data/basemap.json").read_text(encoding="utf-8"))
data = {"basemap": base, "snapshots": front["snapshots"], "series": front["series"], "events": events}
payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
# Clé CARTO : variable d'environnement CARTO_KEY, sinon config.json {"carto_key": "..."}
cfg_path = root / "config.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
carto_key = os.environ.get("CARTO_KEY") or cfg.get("carto_key", "")
if not carto_key:
    print("ATTENTION : aucune clé CARTO (config.json) : seul le fond de secours intégré sera affiché.")
html = (root / "src/template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", payload)
html = html.replace('/*__CARTO_KEY__*/""', json.dumps(carto_key))
import datetime
html = html.replace("/*__BUILD__*/", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
out = root / "dist/carte.html"
out.parent.mkdir(exist_ok=True)
out.write_text(html, encoding="utf-8")
# Copies pour GitHub Pages : docs/index.html (réglage « /docs ») et index.html (réglage « racine »)
(root / "docs").mkdir(exist_ok=True)
for extra in (root / "docs/index.html", root / "index.html"):
    extra.write_text(html, encoding="utf-8")
print(f"{out} ({out.stat().st_size/1e6:.1f} Mo) : {len(data['snapshots'])} instantanés, {len(events)} événements")
