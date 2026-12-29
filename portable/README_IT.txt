MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Estrai l’intero ZIP in una cartella scrivibile ed esegui MrTor.exe. Mantieni la cartella _internal accanto al programma. Non occorre installare Python.

Al primo avvio MrTor sceglie una lingua di sistema supportata o l’inglese. La lingua scelta sotto il logo viene salvata nel profilo. WebUI e lettore usano la lingua del browser e hanno un selettore autonomo.

Apri un file .torrent o incolla un link magnet. Verifica destinazione, file selezionati e spazio libero. La cartella predefinita è Downloads. Rimuovere il torrent dall’elenco conserva i file. L’eliminazione dal disco è definitiva.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Per trasferire il programma, esci con Ctrl+Q e copia tutta la cartella, incluse Data e Downloads. Mantieni i percorsi assoluti dei file esterni. Verificali prima di riprendere. Registra nuovamente l’avvio automatico e i link magnet.

Fai clic sulla versione in basso. Controllo automatico giornaliero. Prima del riavvio MrTor salva avanzamento e pause e crea una copia del database in Data/Backups. Attiva solo plugin Python affidabili.

Architettura e ripristino → docs/architecture_IT.md
WebUI / JSON API → docs/web-api_IT.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Seleziona i torrent, scegli «Invia tramite LAN» e lascia aperta la finestra. Sul secondo PC scegli «Ricevi tramite LAN», apri l’immagine del codice QR e seleziona una cartella. Condividi il codice monouso solo con il destinatario (validità di 5 minuti). Le parti verificate vengono copiate e gli originali restano sul primo PC.

Raccolta multimediale
Attiva l’ordinamento nelle impostazioni generali prima di aggiungere i torrent. Al termine del download, film, serie e musica vengono organizzati nella cartella di destinazione o di download. Fai clic destro su un torrent completo e attivo per visualizzare l’anteprima o annullare l’ultima rinomina. La ricerca facoltativa su TMDB richiede un token di lettura.

Trasmetti alla TV
In File fai clic destro sul video e scegli «Trasmetti alla TV». Seleziona un ricevitore DLNA o Chromecast nella stessa rete IPv4 fidata. Lascia aperta la finestra. I blocchi verificati vengono inviati via HTTP durante il download. Interrompi per chiudere il flusso. Nessuna transcodifica.

Analizza i file
Al termine MrTor verifica localmente nomi, intestazioni e voci ZIP. Attiva Microsoft Defender nelle impostazioni generali. Il rischio elevato sospende il torrent. Un’analisi incompleta blocca l’ordinamento. Clic destro per il rapporto o una nuova analisi. In File, VirusTotal invia su richiesta solo lo SHA-256 con la chiave API. L’hash può identificare il file. La spunta non garantisce la sicurezza.

VPN · Kill Switch
Connetti la VPN e scegli la scheda in Impostazioni → VPN · Kill Switch. La barra di stato indica il collegamento o il blocco. Le pause manuali vengono mantenute. Su un altro PC seleziona di nuovo la scheda. La protezione riguarda MrTor. Verifica a parte firewall, DNS e routing diviso. Scegli una VPN IPv4 con tunnel completo. I trasferimenti si fermano fino al ripristino del percorso. IPv6, RSS, ricerca, aggiornamenti, API esterne, LAN, TV e accesso remoto a WebUI sono disattivati.

MrTor · PWA / Web Push
Apri WebUI sul telefono tramite HTTPS con certificato attendibile. Aggiungila alla schermata Home, aprila e accedi. In Installazione e notifiche scegli download completati, errori o avvisi di sicurezza. Consenti le notifiche e invia una prova. Lascia attivi MrTor e WebUI sul PC. Web Push richiede Internet ed è disattivato con VPN Kill Switch. Uscendo si elimina l’iscrizione del dispositivo.

Telegram
Segui MrTor per novità e consigli. L’iscrizione è facoltativa. https://t.me/MrTor_channel

Crea un bot dedicato con @BotFather. Separa gli ID numerici con virgole. Invia /start in privato. Il token è legato all’utente Windows. VPN Kill Switch disattiva il bot. Inserisci il token in Impostazioni → Telegram e attiva il bot. /list invia i nomi a Telegram. Usa l’ID breve per sospendere e riprendere. Le notifiche non includono nomi né percorsi. Lascia MrTor attivo. Su un altro PC inserisci nuovamente il token. Non condividerlo.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Zero rimuove il limite aggiuntivo

Assistente RSS
In Impostazioni → Regole RSS → Aggiungi apri l’assistente RSS. Descrivi la regola e incolla un titolo per riga. Verifica le corrispondenze, compila l’editor, controlla feed, categoria e cartella e salva. Vale la prima regola corrispondente. L’analisi integrata funziona offline. Per l’IA facoltativa avvia Ollama e seleziona un modello GGUF locale. La ricerca valuta seed, qualità, dimensione e rischio nel titolo senza analizzare i file.
Serie «Orbita», stagione 2, 1080p, senza doppiaggio

Pianificazione intelligente
Attiva i profili settimanali e la pianificazione nel menu della velocità. Scegli giorni, orari e limiti o pausa. Per la notte indica il giorno di inizio. Vale il limite più basso. Attiva giochi e chiamate separatamente. Anche la dettatura nei browser elencati conta. Al termine vengono ripristinati i limiti precedenti. Separa i nomi .exe con virgole. Windows rileva i giochi in primo piano e l’uso del microfono. Orari uguali indicano l’intera giornata. 0 indica nessun limite.

Sottotitoli
OpenSubtitles riceve hash e lingue di tutti i video attivi completati. Chiave API obbligatoria, accesso facoltativo. Disattivato con protezione VPN. Attiva la ricerca nelle impostazioni e indica le lingue (it,en). Una corrispondenza hash viene salvata accanto al video come Film.it.srt senza sovrascrivere i file. Consulta il registro. Su un altro PC reinserisci la chiave. Si applicano le quote del servizio.
https://www.opensubtitles.com/consumers

Sincronizzazione profilo · Argon2id / AES-256-GCM
Dal menu torrent crea una copia in OneDrive o Syncthing. La password (almeno 12 caratteri) non viene salvata. Unisci il file .mrtorprofile sul secondo PC con la stessa password, poi la nuova versione sul primo. La sincronizzazione manuale comprende aspetto, limiti, orari, categorie, tag, RSS e torrent. I percorsi locali sono predefiniti. Credenziali, VPN, WebUI e file restano locali. Usa solo copie fidate perché contengono URL RSS e tracker. I backup in profile-backups usano la stessa password. Prima dell’unione viene creata una copia locale. I nuovi torrent sono in pausa. Le regole RSS attive possono avviare download. Le eliminazioni non si sincronizzano.

Diagnostica di connessione
Apri la diagnostica dal menu velocità. Confronta le porte configurata ed effettiva, TCP/UDP per IPv4 e IPv6 e gli esiti UPnP/NAT-PMP. Inserisci l’IPv4 WAN del router. 100.64.0.0/10 indica probabile CGNAT e un IP privato può indicare doppio NAT. Verifica l’inoltro con il gestore VPN. Copia il rapporto senza IP. Mantieni un torrent attivo. Riavvia la misura e connetti un peer da un’altra rete. Nessun evento non implica una porta chiusa.

Download esterni
Solo contenuti autorizzati e programmi affidabili. Sono supportati file HTTPS diretti. In Importa ed esporta inserisci un link Internet Archive (/details/…) o PeerTube (/w/…). Elenca i file, scegli file e cartella e scarica. Per yt-dlp seleziona il tuo yt-dlp.exe. Solo file singoli senza HLS, DRM o unione di tracce. Disattivato con protezione VPN di MrTor. Chiudere la finestra non annulla il download. I programmi usano i tuoi permessi. Per MrTor JSON v1 scegli il tuo eseguibile. Argomenti e output UTF-8 di seguito.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Stato di torrent e dischi
Menu velocità. SMART dipende da permessi e driver. Avviso dopo 30 minuti senza seed né download. SHA-256 legge file delle stesse dimensioni. TXT contiene percorsi locali. Verifica i percorsi. Nessuna eliminazione automatica.

Temi
Scegli OldSchool o RetroAmp nelle impostazioni di aspetto.

Lettore
Apri audio o video da File. F11 attiva o disattiva lo schermo intero. PNG salva un fotogramma accanto al video. La playlist include i brani selezionati per il download. Puoi scegliere audio e sottotitoli incorporati.

Visualizzazione WebGL facoltativa
La visualizzazione integrata funziona senza Qt WebEngine. Per l’effetto fluido scarica il modulo della stessa versione da Releases di MrTor su GitHub. Chiudi MrTor con Ctrl+Q. Estrai l’archivio nella cartella che contiene MrTor-Portable e unisci le cartelle. Avvia MrTor e riproduci un file audio. MrTor mantiene il modulo compatibile durante gli aggiornamenti. Se occorre sostituirlo, chiede conferma prima di scaricarlo. Se rifiuti, conservi la versione attuale.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/IT/player.md
