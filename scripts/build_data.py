#!/usr/bin/env python3
"""Construit data/frontline.json : historique de la zone occupée depuis février 2022.

Deux sources, chacune étiquetée dans les données :
  - VIINA (Zhukov & Ayers) : contrôle territorial dérivé de la presse, 2022-02-23 → 2024-07-07,
    cellules par localité (précision grossière). Fichiers control.json + tessellation.json.
  - DeepState : contours quotidiens, 2024-07-08 → aujourd'hui (dépôt cyterat/deepstate-map-data, dossier data/).

Usage: python3 scripts/build_data.py <dossier DeepState data/> [<dossier VIINA>] [sortie.json]
Sans dossier VIINA, l'historique figé est relu depuis data/viina_cache.json (cas de la mise à jour quotidienne).
"""
import glob, json, os, re, sys, warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
from shapely.geometry import shape, mapping, Polygon
from shapely.ops import transform, unary_union
from pyproj import Transformer

TOL = 0.005
MIN_AREA_DEG2 = 3e-6
PREC = 3
STEP_OLD, STEP_RECENT, RECENT_FROM = 14, 7, "2025-06-01"   # pas des instantanés géométriques
to_area = Transformer.from_crs("EPSG:4326", "ESRI:102025", always_xy=True).transform


def area_km2(g):
    return round(transform(to_area, g).area / 1e6)


def rnd(c):
    return [round(c[0], PREC), round(c[1], PREC)] if isinstance(c[0], (int, float)) else [rnd(x) for x in c]


def pack(g):
    s = g.simplify(TOL, preserve_topology=True)
    parts = [p for p in (s.geoms if s.geom_type == "MultiPolygon" else [s]) if p.area >= MIN_AREA_DEG2]
    return {"type": "MultiPolygon", "coordinates": [rnd(mapping(p)["coordinates"]) for p in parts]}


def viina(folder):
    ctrl = json.load(open(os.path.join(folder, "control.json")))
    tess = json.load(open(os.path.join(folder, "tessellation.json")))
    cells = {}
    for k, ring in tess.items():
        if len(ring) >= 4:
            p = Polygon(ring)
            cells[int(k)] = p if p.is_valid else p.buffer(0)
    out = []
    for s in ctrl:
        d = f"{s['d'][:4]}-{s['d'][4:6]}-{s['d'][6:]}"
        if d >= "2024-07-08":
            continue
        polys = [cells[i] for i in set(s["r"]) | set(s.get("c", [])) if i in cells]
        g = unary_union([p.buffer(0.01) for p in polys]).buffer(-0.01)
        out.append({"date": d, "source": "VIINA", "area_km2": area_km2(g), "geometry": pack(g)})
    return out


def deepstate(folder):
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "deepstatemap_data_*.geojson"))):
        m = re.search(r"(\d{4})(\d{2})(\d{2})", os.path.basename(f))
        d = "-".join(m.groups())
        feats = json.load(open(f))["features"]
        g = unary_union([shape(x["geometry"]).buffer(0) for x in feats if x.get("geometry")])
        out.append({"date": d, "source": "DeepState", "area_km2": area_km2(g), "geometry": pack(g)})
    return out


def main(ds_dir, viina_dir=None, dst="data/frontline.json"):
    here = os.path.dirname(os.path.abspath(dst))
    cache = os.path.join(here, "viina_cache.json")   # historique figé (jusqu'au 2024-07-07), calculé une seule fois
    if viina_dir:
        old = viina(viina_dir)
        json.dump(old, open(cache, "w"), separators=(",", ":"))
    else:
        old = json.load(open(cache))
    rows = sorted(old + deepstate(ds_dir), key=lambda r: r["date"])
    series = [{"date": r["date"], "area_km2": r["area_km2"], "source": r["source"]} for r in rows]
    from datetime import date
    snaps, last_kept = [], None
    for i, r in enumerate(rows):
        step = STEP_RECENT if r["date"] >= RECENT_FROM else STEP_OLD
        cur = date.fromisoformat(r["date"])
        first_of_src = i == 0 or rows[i - 1]["source"] != r["source"]
        if last_kept is None or (cur - last_kept).days >= step or first_of_src or i == len(rows) - 1:
            snaps.append(r)
            last_kept = cur
    json.dump({"sources": {"VIINA": "Zhukov & Ayers, VIINA (github.com/zhukovyuri/VIINA)",
                           "DeepState": "DeepState via github.com/cyterat/deepstate-map-data"},
               "snapshots": snaps, "series": series}, open(dst, "w"), separators=(",", ":"))
    print(len(snaps), "instantanés,", len(series), "jours,", rows[0]["date"], "→", rows[-1]["date"])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
