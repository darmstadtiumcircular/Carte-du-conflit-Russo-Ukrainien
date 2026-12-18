# Maintenance de la carte

- Modifiez l’interface dans `src/template.html`. Conservez le style actuel sauf demande explicite.
- Conservez les sources et les statuts de vérification. Vérifiez les articles avant de changer leur statut.
- Distinguez les périodes VIINA et DeepState. Conservez les données historiques et les ajouts locaux des utilisateurs.
- Après une modification, lancez `python3 scripts/build_site.py`, `python3 -m unittest discover -s tests` puis `node tests/site.cjs`. Vérifiez que les trois pages produites sont identiques.
- Les fichiers HTML sont générés. Évitez les modifications manuelles de ces copies.
