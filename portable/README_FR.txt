MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Décompressez toute l’archive ZIP dans un dossier accessible en écriture et lancez MrTor.exe. Gardez le dossier _internal à côté du programme. Python n’est pas requis.

Au premier lancement, MrTor choisit une langue du système prise en charge ou l’anglais. Le choix sous le logo est enregistré dans le profil. WebUI et le lecteur utilisent la langue du navigateur et disposent de leur propre sélecteur.

Ouvrez un fichier .torrent ou collez un lien magnet. Vérifiez le dossier, les fichiers et l’espace libre. Le dossier par défaut est Downloads. Retirer un torrent de la liste conserve ses fichiers. La suppression sur disque est définitive.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Pour changer de PC, quittez avec Ctrl+Q et copiez tout le dossier, y compris Data et Downloads. Conservez les chemins absolus des fichiers externes. Vérifiez-les avant de reprendre. Réactivez le démarrage automatique et les liens magnet.

Cliquez sur la version en bas. Vérification automatique quotidienne. Avant de redémarrer, MrTor enregistre la progression et les pauses et sauvegarde la base dans Data/Backups. N’activez que des extensions Python de confiance.

Architecture et restauration → docs/architecture_FR.md
WebUI / JSON API → docs/web-api_FR.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Sélectionnez les torrents, cliquez sur « Envoyer sur le réseau local » et laissez la fenêtre ouverte. Sur le second PC, cliquez sur « Recevoir sur le réseau local », ouvrez l’image du code QR et choisissez un dossier. Réservez le code à usage unique au destinataire (validité de 5 minutes). Les blocs vérifiés sont copiés et les originaux conservés.

Médiathèque
Activez le tri dans les paramètres généraux avant l’ajout. Une fois le téléchargement terminé, les films, séries et morceaux sont classés dans le dossier de destination ou de téléchargement. Faites un clic droit sur un torrent actif et complet pour prévisualiser ou annuler le dernier renommage. La recherche facultative sur TMDB nécessite un jeton de lecture.

Diffuser sur le téléviseur
Dans Fichiers, faites un clic droit sur une vidéo et choisissez « Diffuser sur le téléviseur ». Sélectionnez un récepteur DLNA ou Chromecast sur le même réseau IPv4 de confiance. Gardez la fenêtre ouverte. L’appareil reçoit les blocs vérifiés via HTTP pendant le téléchargement. L’arrêt ferme le flux. Aucun transcodage.

Analyser les fichiers
Après téléchargement, MrTor vérifie localement les noms, en-têtes et entrées ZIP. Activez Microsoft Defender dans les paramètres généraux. Un risque élevé suspend le torrent. Une analyse incomplète bloque le tri. Clic droit pour consulter le rapport ou relancer l’analyse. Dans Fichiers, VirusTotal envoie sur demande uniquement le SHA-256 avec votre clé API. Cette empreinte peut identifier le fichier. Une coche ne garantit pas la sécurité.

VPN · Kill Switch
Connectez le VPN et choisissez son adaptateur dans Paramètres → VPN · Kill Switch. La barre d’état indique la liaison ou le blocage. Les pauses manuelles sont conservées. Sur un autre PC, sélectionnez à nouveau la carte. La protection est limitée à MrTor. Vérifiez séparément le pare-feu, le DNS et les routes fractionnées. Choisissez un VPN IPv4 à tunnel complet. Les transferts sont suspendus jusqu’au retour de la route. IPv6, RSS, recherche, mises à jour, API externes, LAN, TV et accès distant à WebUI sont désactivés.

MrTor · PWA / Web Push
Ouvrez WebUI en HTTPS avec un certificat de confiance sur le téléphone. Ajoutez-la à l’écran d’accueil, ouvrez-la et connectez-vous. Dans Installation et notifications, choisissez les téléchargements terminés, les erreurs ou les alertes de sécurité. Autorisez les notifications et faites un test. Laissez MrTor et WebUI actifs sur le PC. Web Push nécessite Internet et reste désactivé avec VPN Kill Switch. La déconnexion supprime cet abonnement.

Telegram
Suivez MrTor pour les nouveautés et les conseils. L’abonnement est facultatif. https://t.me/MrTor_channel

Créez un bot dédié avec @BotFather. Séparez les identifiants numériques par des virgules. Envoyez /start en privé. Le jeton est lié au compte Windows. VPN Kill Switch désactive le bot. Saisissez le jeton dans Paramètres → Telegram et activez le bot. /list envoie les noms des torrents à Telegram. Utilisez l’identifiant court pour suspendre et reprendre. Les notifications ne contiennent ni noms ni chemins. Gardez MrTor actif. Sur un autre PC, saisissez à nouveau le jeton. Gardez-le secret.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ Kio/s
/limit 0 0 · Zéro supprime la limite supplémentaire

Assistant RSS
Dans Paramètres → Règles RSS → Ajouter, ouvrez l’assistant RSS. Décrivez la règle et collez un titre par ligne. Vérifiez les résultats, remplissez l’éditeur, contrôlez le flux, la catégorie et le dossier puis enregistrez. La première règle correspondante s’applique. L’analyse intégrée fonctionne hors ligne. Pour l’IA, lancez Ollama et choisissez un modèle GGUF local. La recherche évalue sources, qualité, taille et risque du titre sans analyser les fichiers.
Série «Orbite», saison 2, 1080p, sans doublage

Planification intelligente
Activez les profils hebdomadaires et le mode planifié dans le menu de vitesse. Ajoutez les jours, les horaires et les limites ou une pause. Pour la nuit, choisissez le jour de début. La limite la plus stricte prévaut. Activez jeux et appels séparément. La dictée dans un navigateur indiqué compte aussi. Les limites précédentes sont ensuite rétablies. Séparez les noms .exe par des virgules. Windows détecte les jeux au premier plan et l’utilisation du micro. Des heures identiques couvrent la journée entière. 0 signifie illimité.

Sous-titres
OpenSubtitles reçoit les empreintes et les langues de toutes les vidéos terminées actives. Clé API requise, connexion facultative. Désactivé sous protection VPN. Activez la recherche dans les paramètres et indiquez les langues (fr,en). Un résultat correspondant à l’empreinte est enregistré à côté de la vidéo sous Film.fr.srt sans écraser les fichiers. Consultez le journal. Ressaisissez la clé sur un autre PC. Les quotas du service s’appliquent.
https://www.opensubtitles.com/consumers

Synchronisation du profil · Argon2id / AES-256-GCM
Créez une copie dans OneDrive ou Syncthing via le menu des torrents. Le mot de passe (12 caractères minimum) n’est pas enregistré. Fusionnez le fichier .mrtorprofile sur le second PC avec le même mot de passe, puis la nouvelle version sur le premier. La synchronisation manuelle couvre apparence, limites, horaires, catégories, étiquettes, RSS et torrents. Les chemins locaux sont conservés par défaut. Identifiants, VPN, WebUI et fichiers restent locaux. Utilisez des copies fiables, elles contiennent les URL RSS et des trackers. Les sauvegardes dans profile-backups utilisent le même mot de passe. Une sauvegarde locale précède la fusion. Les nouveaux torrents sont en pause. Les règles RSS actives peuvent lancer des téléchargements. Les suppressions ne sont pas synchronisées.

Diagnostic de connexion
Ouvrez le diagnostic depuis le menu de vitesse. Comparez les ports configuré et réel, TCP/UDP en IPv4 et IPv6 et les résultats UPnP/NAT-PMP. Saisissez l’IPv4 WAN du routeur. 100.64.0.0/10 suggère un CGNAT, une IP privée un possible double NAT. Vérifiez la redirection auprès du VPN. Copiez le rapport sans IP. Gardez un torrent actif. Relancez la mesure et connectez un pair depuis un autre réseau. L’absence d’événements ne prouve pas la fermeture du port.

Téléchargements externes
Contenus autorisés et programmes fiables uniquement. Fichiers HTTPS directs pris en charge. Dans Import et export, collez un lien Internet Archive (/details/…) ou PeerTube (/w/…). Listez les fichiers, choisissez le fichier et le dossier puis téléchargez. Sélectionnez votre yt-dlp.exe pour yt-dlp. Fichiers individuels sans HLS, DRM ni fusion de pistes. Désactivé sous protection VPN de MrTor. Fermer la fenêtre ne coupe pas le téléchargement. Les programmes utilisent vos droits. Pour MrTor JSON v1 choisissez votre exécutable. Arguments et sortie UTF-8 ci-dessous.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

État des torrents et disques
Menu de vitesse. SMART dépend des droits et pilotes. Alerte après 30 minutes sans sources ni téléchargement. SHA-256 lit les fichiers de même taille. Le TXT contient les chemins locaux. Vérifiez les chemins. Aucune suppression automatique.

Thèmes
Choisissez OldSchool ou RetroAmp dans les paramètres d’apparence.

Lecteur
Ouvrez un fichier audio ou vidéo dans Fichiers. F11 bascule en plein écran. PNG enregistre une image à côté de la vidéo. Les pistes sélectionnées pour le téléchargement forment la liste de lecture. Les pistes audio et sous-titres intégrés sont sélectionnables.

Visualisation WebGL facultative
La visualisation intégrée fonctionne sans Qt WebEngine. Pour l’effet liquide, téléchargez le module de même version depuis les Releases de MrTor sur GitHub. Quittez MrTor avec Ctrl+Q. Extrayez l’archive dans le dossier contenant MrTor-Portable et fusionnez les dossiers. Relancez MrTor et écoutez un fichier audio. MrTor conserve le module compatible lors des mises à jour. Si son remplacement est nécessaire, MrTor demande votre accord avant le téléchargement. En cas de refus, la version actuelle est conservée.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/FR/player.md
