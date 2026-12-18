# Carte de l'évolution du front russo-ukrainien

Carte interactive (un seul fichier HTML) : zone occupée par date, comparaison entre deux dates,
courbe de surface, et événements localisés avec leur source cliquable.

## Contenu

| Chemin | Rôle |
|---|---|
| `config.json` | Réglages : clé CARTO. |
| `index.html`, `docs/index.html`, `dist/carte.html` | La carte, autonome (données intégrées), en trois copies identiques : racine et `docs/` pour GitHub Pages. |
| `data/frontline.json` | Contours de la zone occupée (VIINA puis DeepState, tous les 7-14 jours) + série des surfaces. |
| `data/events.json` | Événements : date, lieu (lat/lon), titre, type, précision, statut, **source obligatoire**. |
| `scripts/update.py` | Récupère l'historique à jour, régénère données et page. |
| `scripts/add_event.py` | Ajoute un événement (refuse s'il n'a pas de source). |
| `scripts/build_site.py` | Valide les événements et assemble `dist/carte.html`. |
| `.github/workflows/update.yml` | Mise à jour quotidienne automatique. |

## Version 1.1.1

La recherche fonctionne avec ChatGPT sans clé API OpenAI. Vous pouvez demander directement dans une conversation connectée à GitHub « Recherchez les événements vérifiables des sept derniers jours et ajoutez-les à data/events.json dans darmstadtiumcircular/Carte-du-conflit-Russo-Ukrainien sur main. Vérifiez le déploiement. »


La courbe respecte les dates réelles. Elle est interrompue au changement de méthode du 8 juillet 2024. Le comparateur conserve les deux contours et masque la différence chiffrée entre sources différentes. Les dates de génération, du front et du dernier événement du dépôt figurent dans la légende.

## Mise à jour automatique

Le workflow `.github/workflows/update.yml` reconstruit les pages après modification des sources sur main. Le déclenchement quotidien à 04 h 30 UTC et le lancement manuel depuis Actions téléchargent également les contours. Un historique amputé ou daté dans le futur est refusé. Le workflow teste les résultats avant de synchroniser les trois pages et de déployer le dossier docs avec GitHub Pages. Vérifiez le résultat dans Actions. Le déploiement nécessite Pages activé et les droits d’écriture du workflow.

Pour reconstruire sans téléchargement avec Python 3.12 et Node.js 22 ou plus récent, lancez à la racine du dépôt

```sh
python3 scripts/build_site.py
python3 -m unittest discover -s tests
node tests/site.cjs
```

Pour actualiser les contours, installez shapely et pyproj puis lancez `python3 scripts/update.py`. Un avertissement signale une dernière donnée de plus de trois jours.

## Ajouter un événement

```
python3 scripts/add_event.py --date 2026-03-02 --lat 48.73 --lon 37.58 --place Kramatorsk \
  --title "..." --type "Frappe" --precision ville --source-name "ISW" --source-url "https://..." --status "confirmé"
python3 scripts/build_site.py
```

## Ajouter des événements depuis la carte

Boutons **＋ Événement** et **✨ Recherche IA** du panneau.

- **Formulaire** : date, type, titre, lieu, coordonnées (ou « Choisir sur la carte »), **source obligatoire** (nom + lien http/https). L'ajout s'affiche tout de suite (contour pointillé) et reste dans le navigateur de l'appareil.
- **Recherche IA** prépare une demande selon la période, le nombre et le thème choisis. Cliquez sur « Copier la demande », puis envoyez-la dans ChatGPT avec la connexion GitHub et les droits d’écriture sur le dépôt. ChatGPT peut alors mettre à jour le fichier des événements. GitHub Actions reconstruit et publie la carte. La carte ne détient aucun jeton GitHub et ne lance aucune recherche en arrière-plan.
- **Sans accès GitHub** ouvre l’import local. Copiez la demande JSON dans ChatGPT, vérifiez les sources et importez la réponse. Les ajouts restent sur cet appareil.
- **Rendre définitif** : onglet « Mes ajouts » → copier le JSON → l'insérer dans `data/events.json` sur GitHub (le lien est fourni) → la carte se reconstruit seule. Optionnel : `"github_repo": "utilisateur/depot"` dans `config.json`.

La légende explique la couleur par type (jaune = mouvement du front, violet = revendication, vert = analyse, rouge = frappe/attaque, bleu = politique/diplomatie).

Aucune restriction géographique : tout lieu du monde est accepté (frappes en Russie, diplomatie, etc.), seules des coordonnées valides sont exigées.

**Supprimer** : dans la fiche d'un point, bouton « Supprimer » (ajout local) ou « Masquer » (événement du dépôt, masqué sur cet appareil seulement ; liste et restauration dans « Mes ajouts »). Pour supprimer pour tout le monde, retirer l'événement de `data/events.json`.

GDELT a été retiré (géolocalisation non fiable).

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

Par défaut, la carte affiche le jour sélectionné et les 90 jours précédents. Dans « Légende et notes », cochez « Inclure aussi les 90 jours suivants » pour explorer les événements postérieurs.

## Limites connues

- Les surfaces VIINA et DeepState ne sont pas strictement comparables (méthodes différentes) : un léger saut est visible au 8 juillet 2024.
- Contours simplifiés (~500 m), un instantané tous les 7 jours (depuis juin 2025) ou 14 jours avant ; la fréquence des surfaces dépend des observations disponibles.
- **Événements** au lancement de la v1.1, 70 entrées dont 34 marquées « source consultée », 28 pages non relues et 8 entrées d’amorçage à vérifier. Les contrôles techniques ne certifient pas les faits.
- ACLED (clé d'accès gratuite requise) serait la suite logique pour automatiser les événements.
- Licences : le code du dépôt DeepState est en GPL-3 ; vérifie les conditions de réutilisation de DeepState et de VIINA avant publication.
