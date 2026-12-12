#!/usr/bin/env python3
"""Détecte automatiquement des événements de combat dans GDELT 2.0 et les écrit dans data/events_gdelt.json.

Source : fichiers « Events » GDELT 2.0, un toutes les 15 minutes (https://data.gdeltproject.org/gdeltv2/AAAAMMJJHHMMSS.export.CSV.zip),
61 colonnes séparées par des tabulations, sans en-tête. Gratuit, sans clé. Citer : « GDELT Project » (gdeltproject.org).

Filtres (volontairement stricts, GDELT est bruité) :
  - code CAMEO racine 18 (agression), 19 (combats) ou 20 (violence de masse) ;
  - lieu de l'action en Ukraine (FIPS « UP ») ou en Russie (« RS »), au niveau d'une ville, dans la zone 43-57°N / 21-50°E ;
  - un acteur ukrainien (UKR) ou russe (RUS) ;
  - au moins --min-sources sources distinctes et --min-mentions mentions ;
  - événement daté au plus 2 jours avant son apparition dans GDELT (écarte les articles sur des faits anciens).
Les événements proches (même jour, même maille de 0,1°, même code racine) sont fusionnés ; on garde les --per-day meilleurs par jour.

Usage :
  python3 scripts/gdelt_events.py --dry-run --days 2      # essai : affiche les candidats sans rien écrire
  python3 scripts/gdelt_events.py                          # incrémental depuis la dernière exécution (7 jours si premier lancement)
  python3 scripts/gdelt_events.py --days 30                # (re)calcule les 30 derniers jours
Les titres et positions sont générés automatiquement et NON vérifiés : ils sont marqués « automatique, non vérifié ».
"""
import argparse, datetime as dt, io, json, os, pathlib, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT_DIR / "data/events_gdelt.json"
BASES = ["https://data.gdeltproject.org/gdeltv2/", "http://data.gdeltproject.org/gdeltv2/"]
NCOL = 61
# index des colonnes (GDELT 2.0 Events)
C = dict(id=0, date=1, a1=6, a1c=7, a2=16, a2c=17, code=26, root=28, gold=30, mentions=31, sources=32,
         gtype=51, gname=52, gcountry=53, lat=56, lon=57, added=59, url=60)
COUNTRIES = {"UP", "RS"}
ACTORS = {"UKR", "RUS"}
ROOT_LABEL = {"18": "Attaque", "19": "Combats", "20": "Violence de masse"}
GEO_TYPES = {"4"}                        # 4 = ville du monde
BBOX = (43.0, 57.0, 21.0, 50.0)          # lat min, lat max, lon min, lon max
STEP = dt.timedelta(minutes=15)


def stamp(t): return t.strftime("%Y%m%d%H%M%S")
def parse_stamp(s): return dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)


def fetch_file(ts):
    """Télécharge et décompresse le fichier d'un instant donné ; None s'il n'existe pas."""
    name = f"{ts}.export.CSV.zip"
    for base in BASES:
        for attempt in range(2):
            try:
                with urllib.request.urlopen(base + name, timeout=40) as r:
                    data = r.read()
                z = zipfile.ZipFile(io.BytesIO(data))
                return z.read(z.namelist()[0]).decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
            except Exception:
                time.sleep(1.5)
    return None


def parse_rows(text, min_sources, min_mentions):
    """Retourne (candidats, lignes_totales, lignes_au_mauvais_format)."""
    cands, total, bad = [], 0, 0
    for line in text.splitlines():
        if not line.strip():
            continue
        total += 1
        c = line.split("\t")
        if len(c) != NCOL:
            bad += 1
            continue
        try:
            if c[C["root"]] not in ROOT_LABEL or c[C["gcountry"]] not in COUNTRIES or c[C["gtype"]] not in GEO_TYPES:
                continue
            if c[C["a1c"]] not in ACTORS and c[C["a2c"]] not in ACTORS:
                continue
            sources, mentions = int(c[C["sources"]]), int(c[C["mentions"]])
            if sources < min_sources or mentions < min_mentions:
                continue
            lat, lon = float(c[C["lat"]]), float(c[C["lon"]])
            if not (BBOX[0] <= lat <= BBOX[1] and BBOX[2] <= lon <= BBOX[3]):
                continue
            url = c[C["url"]].strip()
            if not url.startswith(("http://", "https://")):
                continue
            d = dt.datetime.strptime(c[C["date"]], "%Y%m%d").date()
            added = dt.datetime.strptime(c[C["added"]][:8], "%Y%m%d").date()
            if (added - d).days > 2 or d > added + dt.timedelta(days=1):
                continue
            gold = float(c[C["gold"]] or 0)
        except (ValueError, IndexError):
            bad += 1
            continue
        cands.append(dict(gid=c[C["id"]], date=d.isoformat(), lat=lat, lon=lon, place=c[C["gname"]], root=c[C["root"]],
                          code=c[C["code"]], sources=sources, mentions=mentions, url=url,
                          score=sources * 2 + mentions + abs(gold) / 10))
    return cands, total, bad


def aggregate(cands, per_day):
    groups = {}
    for x in cands:
        k = (x["date"], round(x["lat"] / 0.1), round(x["lon"] / 0.1), x["root"])
        g = groups.get(k)
        if g is None:
            groups[k] = dict(x)
        else:
            best = x if x["score"] > g["score"] else g
            merged = dict(best)
            merged["mentions"] = g["mentions"] + x["mentions"]
            merged["sources"] = max(g["sources"], x["sources"])
            merged["score"] = g["score"] + x["score"]
            groups[k] = merged
    by_day = {}
    for g in groups.values():
        by_day.setdefault(g["date"], []).append(g)
    out = []
    for d, lst in by_day.items():
        lst.sort(key=lambda g: -g["score"])
        out.extend(lst[:per_day])
    return out


def to_event(g):
    city = g["place"].split(",")[0].strip() or "lieu inconnu"
    host = (urlparse(g["url"]).hostname or "source").removeprefix("www.")
    return {
        "id": f"{g['date']}-gdelt-{g['gid']}", "date": g["date"], "lat": round(g["lat"], 4), "lon": round(g["lon"], 4),
        "place": city, "title": f"{ROOT_LABEL[g['root']]} signalés — {city}",
        "type": "Auto (GDELT)", "precision": "ville", "status": "automatique, non vérifié",
        "source_name": host, "source_url": g["url"],
        "note": f"GDELT : {g['mentions']} mentions, {g['sources']} sources, code CAMEO {g['code']}. Titre et position générés automatiquement.",
        "auto": True,
    }


def load_state():
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"last_ts": None, "events": []}


def run(days=None, dry_run=False, min_sources=3, min_mentions=5, per_day=5, keep_days=400, workers=8, max_files=3000):
    now = dt.datetime.now(dt.timezone.utc)
    end = (now - dt.timedelta(hours=1)).replace(second=0, microsecond=0)
    end = end.replace(minute=end.minute - end.minute % 15)
    state = load_state()
    if days is not None:
        start = end - dt.timedelta(days=days)
        start = start.replace(minute=start.minute - start.minute % 15)
    elif state.get("last_ts"):
        start = parse_stamp(state["last_ts"]) + STEP
    else:
        start = end - dt.timedelta(days=7)
    stamps, t = [], start
    while t <= end and len(stamps) < max_files:
        stamps.append(stamp(t)); t += STEP
    if not stamps:
        print("GDELT : rien de nouveau à traiter.")
        return state
    print(f"GDELT : {len(stamps)} fichiers de 15 min ({stamps[0]} → {stamps[-1]})")

    cands, total, bad, missing = [], 0, 0, 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for text in ex.map(fetch_file, stamps):
            if text is None:
                missing += 1
                continue
            c, n, b = parse_rows(text, min_sources, min_mentions)
            cands += c; total += n; bad += b
    print(f"GDELT : {total} lignes lues, {missing} fichiers absents, {len(cands)} candidats avant fusion")
    if total and bad / total > 0.05:
        sys.exit(f"GDELT : format inattendu ({bad}/{total} lignes invalides). Vérifie NCOL/colonnes dans gdelt_events.py.")
    if missing > len(stamps) * 0.5:
        sys.exit(f"GDELT : {missing}/{len(stamps)} fichiers introuvables : serveur injoignable ou bloqué ? État non modifié.")

    new = [to_event(g) for g in aggregate(cands, per_day)]
    print(f"GDELT : {len(new)} événements retenus")
    if dry_run:
        for e in sorted(new, key=lambda e: e["date"])[:60]:
            print(f"  {e['date']} {e['place']:<22} {e['title']:<42} {e['source_name']}  {e['note'][:48]}")
        return state

    keep = {e["id"]: e for e in state["events"]}
    # sur une période recalculée, on remplace les événements auto de cette période
    lo = start.date().isoformat()
    keep = {k: e for k, e in keep.items() if e["date"] < lo}
    for e in new:
        keep[e["id"]] = e
    cutoff = (now.date() - dt.timedelta(days=keep_days)).isoformat()
    events = sorted((e for e in keep.values() if e["date"] >= cutoff), key=lambda e: e["date"])
    state = {"source": "GDELT Project (gdeltproject.org)", "last_ts": stamps[-1], "events": events}
    OUT.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"GDELT : {len(events)} événements automatiques au total → {OUT}")
    return state


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, help="traiter les N derniers jours (sinon : depuis la dernière exécution)")
    ap.add_argument("--dry-run", action="store_true", help="affiche les candidats sans écrire")
    ap.add_argument("--min-sources", type=int, default=3)
    ap.add_argument("--min-mentions", type=int, default=5)
    ap.add_argument("--per-day", type=int, default=5)
    ap.add_argument("--keep-days", type=int, default=400)
    a = ap.parse_args()
    run(a.days, a.dry_run, a.min_sources, a.min_mentions, a.per_day, a.keep_days)
