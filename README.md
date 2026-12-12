# Carte de l'évolution du front russo-ukrainien

Carte interactive (un seul fichier HTML) : zone occupée par date, comparaison entre deux dates,
courbe de surface, et événements localisés avec leur source cliquable.

## Contenu

| Chemin | Rôle |
|---|---|
| `config.json` | Réglages : clé CARTO. |
| `index.html`, `docs/index.html`, `dist/carte.html` | La carte, autonome (données intégrées), en trois copies identiques : racine et `docs/` pour GitHub Pages. |
| `data/frontline.json` | Contours de la zone occupée (VIINA puis DeepState, tous les 7-14 jours) + surface quotidienne. |
| `data/events.json` | Événements : date, lieu (lat/lon), titre, type, précision, statut, **source obligatoire**. |
| `scripts/update.py` | Récupère l'historique à jour, régénère données et page. |
| `scripts/gdelt_events.py` | Détection automatique d'événements via GDELT → `data/events_gdelt.json`. |
| `scripts/add_event.py` | Ajoute un événement (refuse s'il n'a pas de source). |
| `scripts/build_site.py` | Valide les événements et assemble `dist/carte.html`. |
| `.github/workflows/update.yml` | Mise à jour quotidienne automatique. |

## Mise à jour automatique

1. Crée un dépôt GitHub et envoie tout le contenu de ce dossier, **y compris le dossier caché `.github`** (il contient le workflow ; il est souvent oublié lors d'un glisser-déposer).
2. Réglages > Pages > « Deploy from a branch » > branche `main`, dossier `/ (root)` **ou** `/docs` : les deux contiennent un `index.html`.
   Si le site affiche le README au lieu de la carte, c'est qu'aucun `index.html` n'est à l'endroit choisi.
3. Onglet Actions > « Mise à jour de la carte » > Run workflow, pour vérifier. Ensuite il tourne chaque jour à 04:30 UTC :
   il télécharge l'historique, reconstruit la carte et commit `data/`, `dist/`, `docs/` et `index.html`.

En local : `pip install shapely pyproj && python3 scripts/update.py`.
Le script affiche un avertissement si la dernière donnée a plus de 3 jours.

## Ajouter un événement

```
python3 scripts/add_event.py --date 2026-03-02 --lat 48.73 --lon 37.58 --place Kramatorsk \
  --title "..." --type "Frappe" --precision ville --source-name "ISW" --source-url "https://..." --status "confirmé"
python3 scripts/build_site.py
```

## Événements automatiques (GDELT)

`scripts/gdelt_events.py` lit les fichiers « Events » de GDELT 2.0 (toutes les 15 min, gratuit, sans clé) et garde les combats
et attaques (codes CAMEO 18/19/20) situés dans une ville d'Ukraine ou de Russie, avec un acteur UKR/RUS, au moins 4 sources
et 8 mentions. Résultat : `data/events_gdelt.json`. Le workflow quotidien l'exécute ; une panne de GDELT ne bloque pas le front.

**Limite de fond** : GDELT place l'événement sur un lieu *cité dans l'article*, pas forcément là où l'action a eu lieu.
Garde-fous appliqués :
- homonymes mal géocodés écartés (une grande ville située à plus de 30 km de sa vraie position) ;
- combats à moins de 80 km de la ligne de front du jour ; lieux russes à moins de 250 km du front ;
- une source qui cite plusieurs lieux : un seul est gardé (le mieux noté) et c'est signalé dans la fiche ;
- doublons : même histoire reprise par plusieurs médias, ou événements à moins de 15 km à ±1 jour, fusionnés ; 5 meilleurs par jour.

Sur la carte : masqués par défaut (case « Auto (GDELT) »), marqueurs gris pointillés, statut « automatique, non vérifié ».
La fiche indique la distance estimée au front. Titre et position sont générés automatiquement et restent approximatifs.

- Rattrapage / recalcul : Actions > « Mise à jour de la carte » > Run workflow > `gdelt_days` (7 par défaut, 30 max conseillé).
  Un recalcul remplace les événements automatiques de la période.
- Réglage : `python3 scripts/gdelt_events.py --dry-run --days 2 --min-sources 4 --min-mentions 8 --per-day 5` ; le journal
  indique le nombre d'événements écartés par motif.
- Pas d'historique avant le premier lancement. Citer : « GDELT Project » (gdeltproject.org).
- Vérifié sur des données synthétiques au format officiel (61 colonnes) et sur des cas réels de ce dépôt ; pas testé sur les
  serveurs GDELT depuis l'environnement de création (accès bloqué).

## Clé CARTO (fond de carte)

Depuis le 25 septembre 2026, CARTO exige une clé pour ses tuiles raster (gratuite : carto.com/basemaps/apikey).
Mets-la dans `config.json`, à côté de l'`index.html` servi par GitHub Pages : `{"carto_key": "TA_CLE"}`, puis commit.
La page lit ce fichier au chargement (aucune reconstruction nécessaire) ; le workflow peut aussi l'intégrer à la construction. Sans clé, seul le fond de secours intégré s'affiche.
La clé sera visible dans le code de la page publique : c'est normal pour des tuiles ; restreins-la dans le tableau
de bord CARTO si l'option existe, et ne la réutilise pas sur d'autres projets. L'attribution « © OpenStreetMap
contributors © CARTO » est affichée et ne doit pas être retirée.

## Actualiser depuis la carte (sans script)

Le bouton « ↻ Actualiser » de la carte télécharge directement, depuis le dépôt `cyterat/deepstate-map-data`
(accessible depuis un navigateur), les jours publiés depuis la dernière donnée embarquée, recalcule la surface
et les ajoute à la frise. Rien n'est enregistré : à la prochaine ouverture, la page repart de son contenu embarqué.
Pour que le fichier lui-même soit à jour, utilise le workflow GitHub Actions ci-dessus.

## Sources de données

- **Contours 2022-02-23 → 2024-07-07 : VIINA** (Zhukov & Ayers, github.com/zhukovyuri/VIINA), contrôle territorial dérivé de la presse, par localité. Précision grossière ; inclut les zones « contestées ». Ces données figées sont mises en cache dans `data/viina_cache.json`.
- **Contours 2024-07-08 → aujourd'hui : DeepState**, via le dépôt communautaire `cyterat/deepstate-map-data` (un fichier par jour). Mis à jour automatiquement.
- **Événements** : `data/events.json`, chacun avec une source cliquable.

## Fenêtre temporelle des événements

Un événement est visible 90 jours avant et après sa date (réglable : constante `WINDOW` dans `src/template.html`),
avec une opacité et une taille décroissantes. La date exacte est dans la fiche.

## Limites connues

- Les surfaces VIINA et DeepState ne sont pas strictement comparables (méthodes différentes) : un léger saut est visible au 8 juillet 2024.
- Contours simplifiés (~500 m), un instantané tous les 7 jours (depuis juin 2025) ou 14 jours avant ; la surface, elle, est calculée chaque jour.
- **Événements** : 36 à ce jour (février 2022 → juillet 2026). Les 8 premiers sont « amorçage - à vérifier » ; les autres ont une URL réelle issue de recherches mais la page n'a pas été relue en entier (« date connue, page non relue »). Aucun flux automatique : ajout via `scripts/add_event.py`. Il reste beaucoup à compléter, notamment 2023-2025 et août-décembre 2026.
- ACLED (clé d'accès gratuite requise) serait la suite logique pour automatiser les événements.
- Le workflow GitHub Actions n'a pas pu être exécuté depuis l'environnement de création ; `update.py` a été testé.
- Licences : le code du dépôt DeepState est en GPL-3 ; vérifie les conditions de réutilisation de DeepState et de VIINA avant publication.
