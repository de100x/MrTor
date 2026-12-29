# MrTor · Architecture et restauration

La fenêtre PySide6 transmet les commandes à un thread de travail qui gère la session libtorrent et conserve les paramètres et l’état des torrents dans SQLite. Le tableau affiche des instantanés. WebUI transmet ses requêtes au même thread.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

Le profil contient les priorités, les chemins et les données de reprise. Sauvegardez séparément les fichiers téléchargés, absents de la copie du profil. Après un déplacement interrompu, inspectez les deux dossiers avant de vérifier le torrent.

Pour changer de PC, quittez avec Ctrl+Q et copiez tout le dossier, y compris Data et Downloads. Conservez les chemins absolus des fichiers externes. Vérifiez-les avant de reprendre. Réactivez le démarrage automatique et les liens magnet.

## MrTor-update.json · SHA-256

Recherchez les mises à jour en bas de la fenêtre. Avant de redémarrer, MrTor enregistre la progression et les pauses et sauvegarde la base dans Data/Backups. N’activez que des extensions Python de confiance.

[WebUI / JSON API](web-api_FR.md) · [README](../README_FR.txt)
