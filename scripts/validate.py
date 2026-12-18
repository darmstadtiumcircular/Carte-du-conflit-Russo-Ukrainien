"""Contrôles communs au formulaire en ligne de commande et à la publication."""
from datetime import date
from math import isfinite
from urllib.parse import urlsplit

TYPES = {"Frappe", "Frappe / attaque", "Mouvement du front", "Revendication", "Analyse", "Politique / diplomatie"}


def valid_date(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Date invalide {value!r}")


def validate_events(events):
    ids, facts = set(), set()
    for e in events:
        for key in ("id", "date", "place", "title", "type", "precision", "status", "source_name", "source_url"):
            if not isinstance(e.get(key), str) or not e[key].strip():
                raise ValueError(f"{e.get('id')} : champ manquant {key}")
        valid_date(e["date"])
        for key, limit in (("lat", 90), ("lon", 180)):
            v = e.get(key)
            if type(v) not in (int, float) or not isfinite(v) or abs(v) > limit:
                raise ValueError(f"{e['id']} : {key} invalide")
        url = urlsplit(e["source_url"])
        if url.scheme not in ("http", "https") or not url.hostname or any(c.isspace() for c in e["source_url"]):
            raise ValueError(f"{e['id']} : lien invalide")
        if e["type"] not in TYPES:
            raise ValueError(f"{e['id']} : type inconnu")
        fact = tuple(" ".join(e[k].lower().split()) for k in ("date", "place", "title"))
        if e["id"] in ids or fact in facts:
            raise ValueError(f"{e['id']} : doublon")
        ids.add(e["id"])
        facts.add(fact)


def validate_front(front):
    series = {}
    for key in ("series", "snapshots"):
        previous = ""
        for row in front[key]:
            d = row["date"]
            valid_date(d)
            area = row["area_km2"]
            if d <= previous or not isfinite(area) or area <= 0 or row["source"] not in ("VIINA", "DeepState"):
                raise ValueError(f"{key} : donnée invalide au {d}")
            previous = d
            if key == "series":
                series[d] = (area, row["source"])
            elif series.get(d) != (area, row["source"]) or not row["geometry"]["coordinates"]:
                raise ValueError(f"Contour incohérent au {d}")
        if not previous or previous != max(series):
            raise ValueError(f"{key} : dernière date manquante")
