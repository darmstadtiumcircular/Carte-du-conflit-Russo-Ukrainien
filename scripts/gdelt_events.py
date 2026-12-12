#!/usr/bin/env python3
"""Détecte automatiquement des événements de combat dans GDELT 2.0 et les écrit dans data/events_gdelt.json.

Source : fichiers « Events » GDELT 2.0, un toutes les 15 minutes (https://data.gdeltproject.org/gdeltv2/AAAAMMJJHHMMSS.export.CSV.zip),
61 colonnes séparées par des tabulations, sans en-tête. Gratuit, sans clé. Citer : « GDELT Project » (gdeltproject.org).

Filtres (volontairement stricts, GDELT est bruité) :
  - code CAMEO racine 18 (agression), 19 (combats) ou 20 (violence de masse) ;
  - lieu de l'action en Ukraine (FIPS « UP ») ou en Russie (« RS »), au niveau d'une ville, dans la zone 43-57°N / 21-50°E ;
  - un acteur ukrainien (UKR) ou russe (RUS) ;
  - au moins --min-sources (4) sources distinctes et --min-mentions (8) mentions ;
  - événement daté au plus 2 jours avant son apparition dans GDELT (écarte les articles sur des faits anciens).
Garde-fous contre les erreurs de géocodage de GDELT (le lieu est celui cité dans l'article, pas forcément celui de l'action) :
  - un nom de grande ville dont les coordonnées sont à plus de 30 km de la vraie ville est écarté (ex. « Dnipro » placé près de Kherson) ;
  - les combats (code 19) doivent être à moins de 80 km de la ligne de front du jour (data/frontline.json) ;
  - les attaques (18) et violences de masse (20) en Russie doivent être à moins de 250 km du front (en Ukraine : partout) ;
  - une même source citant plusieurs lieux est ambiguë : on ne garde qu'un lieu (le mieux noté) et on le signale ;
  - doublons : même histoire reprise par plusieurs médias, ou événements à moins de 15 km à ±1 jour, sont fusionnés ; on garde les --per-day meilleurs par jour.

Usage :
  python3 scripts/gdelt_events.py --dry-run --days 2      # essai : affiche les candidats sans rien écrire
  python3 scripts/gdelt_events.py                          # incrémental depuis la dernière exécution (7 jours si premier lancement)
  python3 scripts/gdelt_events.py --days 30                # (re)calcule les 30 derniers jours
Les titres et positions sont générés automatiquement et NON vérifiés : ils sont marqués « automatique, non vérifié ».
"""
import argparse, bisect, collections, datetime as dt, io, json, math, os, pathlib, re, sys, time, urllib.error, urllib.request, zipfile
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
ROOT_LABEL = {"18": "Attaque signalée", "19": "Combats signalés", "20": "Violences de masse signalées"}
GEO_TYPES = {"4"}                        # 4 = ville du monde
BBOX = (43.0, 57.0, 21.0, 50.0)          # lat min, lat max, lon min, lon max
STEP = dt.timedelta(minutes=15)
FRONT_COMBAT_KM, FRONT_RUSSIA_KM, CITY_TOL_KM, MERGE_KM = 80, 250, 30, 15
CITIES = {  # nom (minuscule) -> (lat, lon) : sert à détecter les homonymes mal géocodés
    "kyiv": (50.45, 30.52), "kiev": (50.45, 30.52), "kharkiv": (49.99, 36.23), "kharkov": (49.99, 36.23), "dnipro": (48.46, 35.05),
    "zaporizhzhia": (47.84, 35.14), "zaporozhye": (47.84, 35.14), "odesa": (46.48, 30.73), "odessa": (46.48, 30.73), "lviv": (49.84, 24.03),
    "kherson": (46.64, 32.62), "mykolaiv": (46.97, 32.0), "nikolaev": (46.97, 32.0), "donetsk": (48.0, 37.8), "luhansk": (48.57, 39.3),
    "mariupol": (47.1, 37.55), "sumy": (50.91, 34.8), "chernihiv": (51.49, 31.29), "poltava": (49.59, 34.55), "kramatorsk": (48.74, 37.58),
    "sloviansk": (48.85, 37.62), "bakhmut": (48.59, 38.0), "pokrovsk": (48.28, 37.18), "kostiantynivka": (48.53, 37.71),
    "kupiansk": (49.71, 37.62), "izium": (49.21, 37.26), "sievierodonetsk": (48.95, 38.49), "lysychansk": (48.9, 38.43),
    "vinnytsia": (49.23, 28.47), "zhytomyr": (50.25, 28.66), "rivne": (50.62, 26.25), "lutsk": (50.75, 25.34), "ternopil": (49.55, 25.59),
    "chernivtsi": (48.29, 25.94), "ivano-frankivsk": (48.92, 24.71), "uzhhorod": (48.62, 22.29), "kryvyi rih": (47.91, 33.39),
    "melitopol": (46.84, 35.37), "berdiansk": (46.76, 36.8), "enerhodar": (47.5, 34.65), "simferopol": (44.95, 34.1),
    "sevastopol": (44.62, 33.53), "kerch": (45.36, 36.47), "belgorod": (50.6, 36.59), "kursk": (51.73, 36.19), "bryansk": (53.24, 34.36),
    "voronezh": (51.67, 39.18), "rostov-on-don": (47.24, 39.71), "moscow": (55.75, 37.62), "cherkasy": (49.44, 32.06),
    "kropyvnytskyi": (48.51, 32.26), "khmelnytskyi": (49.42, 26.99),
}
REJECT = collections.Counter()


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def story_key(url):
    """Identifiant d'histoire : le plus long nombre (>= 6 chiffres) du chemin (dépêches reprises par plusieurs médias), sinon l'URL."""
    path = urlparse(url).path
    nums = re.findall(r"\d{6,}", path)
    return max(nums, key=len) if nums else url.split("?")[0]


def load_front():
    """Fonction (lat, lon, date) -> distance en km à la ligne de front, ou None si indisponible."""
    try:
        from shapely.geometry import Point, shape
        from shapely.ops import transform
        snaps = json.loads((ROOT_DIR / "data/frontline.json").read_text(encoding="utf-8"))["snapshots"]
    except Exception as e:  # noqa: BLE001
        print("GDELT : filtre « distance au front » désactivé :", repr(e))
        return None
    dates = [x["date"] for x in snaps]
    KX, KY = math.cos(math.radians(48.5)) * 111.32, 110.57
    cache = {}

    def boundary(i):
        if i not in cache:
            g = transform(lambda x, y, z=None: (x * KX, y * KY), shape(snaps[i]["geometry"]))
            cache[i] = g.boundary
        return cache[i]

    def dist(lat, lon, date):
        i = max(0, bisect.bisect_right(dates, date) - 1)
        return boundary(i).distance(Point(lon * KX, lat * KY))
    return dist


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
                          code=c[C["code"]], sources=sources, mentions=mentions, url=url, story=story_key(url), country=c[C["gcountry"]],
                          score=sources * 2 + mentions + abs(gold) / 10))
    return cands, total, bad


def geo_filter(cands, front):
    """Écarte les positions incohérentes et annote la distance au front."""
    out = []
    for x in cands:
        name = x["place"].split(",")[0].strip().lower()
        ref = CITIES.get(name)
        if ref and km(x["lat"], x["lon"], *ref) > CITY_TOL_KM:
            REJECT["homonyme mal géocodé"] += 1
            continue
        x["front_km"] = None
        if front:
            d = front(x["lat"], x["lon"], x["date"])
            x["front_km"] = d
            if x["root"] == "19" and d > FRONT_COMBAT_KM:
                REJECT["combats loin du front"] += 1
                continue
            if x["country"] == "RS" and d > FRONT_RUSSIA_KM:
                REJECT["lieu russe loin du front"] += 1
                continue
        elif x["country"] == "RS":
            REJECT["lieu russe sans filtre front"] += 1
            continue
        out.append(x)
    return out


def one_place_per_story(cands):
    """Une source qui cite plusieurs lieux est ambiguë : on garde le lieu le mieux noté (puis le plus proche du front)."""
    by = collections.defaultdict(list)
    for x in cands:
        by[x["story"]].append(x)
    out = []
    for lst in by.values():
        cells = {(round(x["lat"] / 0.2), round(x["lon"] / 0.2)) for x in lst}
        lst.sort(key=lambda x: (-x["score"], x["front_km"] if x["front_km"] is not None else 1e9))
        best = dict(lst[0])
        best["n_places"] = len(cells)
        REJECT["lieu secondaire d'une source ambiguë"] += sum(1 for x in lst[1:] if (round(x["lat"] / 0.2), round(x["lon"] / 0.2)) != (round(best["lat"] / 0.2), round(best["lon"] / 0.2)))
        out.append(best)
    return out


def aggregate(cands, per_day, front=None):
    cands = one_place_per_story(geo_filter(cands, front))
    cands.sort(key=lambda x: -x["score"])
    accepted = []
    for x in cands:
        d = dt.date.fromisoformat(x["date"])
        for a in accepted:
            if abs((dt.date.fromisoformat(a["date"]) - d).days) <= 1 and km(a["lat"], a["lon"], x["lat"], x["lon"]) <= MERGE_KM:
                a["mentions"] += x["mentions"]; a["sources"] = max(a["sources"], x["sources"]); a["score"] += x["score"]
                REJECT["doublon fusionné"] += 1
                break
        else:
            accepted.append(dict(x))
    by_day = collections.defaultdict(list)
    for g in accepted:
        by_day[g["date"]].append(g)
    out = []
    for lst in by_day.values():
        lst.sort(key=lambda g: -g["score"])
        out.extend(lst[:per_day])
        REJECT["au-delà du plafond par jour"] += max(0, len(lst) - per_day)
    return out


def to_event(g):
    city = g["place"].split(",")[0].strip() or "lieu inconnu"
    host = (urlparse(g["url"]).hostname or "source").removeprefix("www.")
    return {
        "id": f"{g['date']}-gdelt-{g['gid']}", "date": g["date"], "lat": round(g["lat"], 4), "lon": round(g["lon"], 4),
        "place": city, "title": f"{ROOT_LABEL[g['root']]} — {city}",
        "type": "Auto (GDELT)", "precision": "ville", "status": "automatique, non vérifié",
        "source_name": host, "source_url": g["url"],
        "note": f"GDELT : {g['mentions']} mentions, {g['sources']} sources, CAMEO {g['code']}. Lieu = ville citée dans l'article (approximatif)"
                + (f", à ≈ {g['front_km']:.0f} km de la ligne de front" if g.get("front_km") is not None else "")
                + (f" ; {g['n_places']} lieux cités dans cette source, un seul retenu" if g.get("n_places", 1) > 1 else "")
                + ". Titre généré automatiquement.",
        "auto": True,
    }


def load_state():
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"last_ts": None, "events": []}


def run(days=None, dry_run=False, min_sources=4, min_mentions=8, per_day=5, keep_days=400, workers=8, max_files=3000):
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

    REJECT.clear()
    new = [to_event(g) for g in aggregate(cands, per_day, load_front())]
    print(f"GDELT : {len(new)} événements retenus ; écartés : " + (", ".join(f"{k} {v}" for k, v in REJECT.most_common()) or "aucun"))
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
    ap.add_argument("--min-sources", type=int, default=4)
    ap.add_argument("--min-mentions", type=int, default=8)
    ap.add_argument("--per-day", type=int, default=5)
    ap.add_argument("--keep-days", type=int, default=400)
    a = ap.parse_args()
    run(a.days, a.dry_run, a.min_sources, a.min_mentions, a.per_day, a.keep_days)
