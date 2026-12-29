# Omega64 BBS — aggiornamento RetroBBS con chat locale

Base: RetroBBS `6e7175a` (archivio retrobbs-orig fornito).
Versione precedente: `b4a4a91`, con personalizzazioni OmegaBBS.

## Novità

- Menu principale: `v` = CERN OP1 Vistar, `c` = Chat.
- `omegabbs.py` deriva dal nuovo server RetroBBS, ma continua ad accedere
  direttamente al menu come guest, senza splash, scelta login/guest o slideshow.
  Il riconoscimento del terminale resta necessario e invariato.
- I plugin locali Artemis, CERN e HVSC sono conservati. La versione upstream
  aggiornata di WebAudio contiene già la modifica locale dello split screen.
- `omega.ini` mantiene l'indirizzo, la porta, le cinque linee e le altre
  impostazioni dell'archivio Omega fornito.
- Il nuovo plugin `plugins/chat.py` non richiede librerie aggiuntive, porte
  aggiuntive, servizi esterni o modifiche al file systemd.

## Installazione su un server esistente

L'archivio contiene l'intero progetto, nella directory `retrobbs/`.
Non contiene il database operativo `bbsfiles/db.json`, la cache SQLite,
i bytecode Python o la directory Git. Non sostituire la directory del server
con una directory vuota: conserva i dati già presenti.

La procedura consigliata sovrascrive **solo** i file presenti in
`UPDATE_FILES.txt`. Adatta il percorso assoluto della BBS e il nome della
unità systemd al server reale prima di eseguire i comandi.

1. Carica lo ZIP sul server, estrailo in una directory temporanea, non
   direttamente sopra l'installazione in uso. Per esempio:

   ```bash
   mkdir -p /tmp/omega-update
   unzip omegabbs-chat.zip -d /tmp/omega-update
   ```

2. Arresta il servizio e fai un backup della BBS **completa**, database incluso.
   Esempio (sostituisci i due valori di configurazione):

   ```bash
   LIVE=/percorso/assoluto/retrobbs
   UNIT=omegabbs.service
   sudo systemctl stop "$UNIT"
   BACKUP="${LIVE}.backup-$(date +%Y%m%d-%H%M%S)"
   cp -a "$LIVE" "$BACKUP"
   ```

   Verifica il backup prima di proseguire.

3. Copia solo i file aggiornati, evitando di sovrascrivere database, cache,
   file degli utenti, contenuti e configurazione RetroBBS stock:

   ```bash
   cd /tmp/omega-update/retrobbs
   rsync -av --files-from=UPDATE_FILES.txt ./ "$LIVE/"
   ```

   Senza rsync (GNU/Linux, dalla stessa directory):

   ```bash
   while IFS= read -r f; do cp -a --parents "$f" "$LIVE/"; done < UPDATE_FILES.txt
   ```

   Controlla permessi e proprietari dei file, e confronta `omega.ini` con
   quello del backup se hai cambiato impostazioni sul server dopo aver creato
   l'archivio originale.

4. Esegui i test e riavvia dalla directory d'installazione originale:

   ```bash
   cd "$LIVE"
   /opt/pyenvs/ema/bin/python -m unittest discover -s tests -v
   sudo systemctl start "$UNIT"
   sudo systemctl status "$UNIT" --no-pager
   sudo journalctl -u "$UNIT" -n 50 --no-pager
   ```

   Non serve cambiare ExecStart:
   ```ini
   ExecStart=/opt/pyenvs/ema/bin/python omegabbs.py -c omega.ini
   ```
   Mantieni anche il WorkingDirectory già configurato.
   Il file requirements.txt è identico nei due archivi; il plugin CHAT usa
   soltanto la libreria standard di Python.

## Come usare Chat

Premi C dal menu e scegli un nickname (1–10 caratteri: lettere, numeri e
trattino). I nick devono essere univoci anche se differiscono per maiuscole e
minuscole; ALL è riservato. Invio con nick vuoto annulla.

La schermata ha un'area messaggi a sinistra, la lista degli altri utenti in
chat a destra (ALL sempre in cima), il proprio nick nell'intestazione e la
barra di scrittura in basso. Usa freccia su/giù per scegliere il destinatario;
ALL invia a tutti gli utenti nella chat. I messaggi PM sono visibili soltanto
al mittente e al destinatario. Scrivi e premi Invio per inviare. Il tasto
DEL/Backspace cancella l'ultimo carattere. Per uscire, invia un singolo punto
(`.`) e tornerai al menu. La lista si aggiorna automaticamente, così come i
messaggi ricevuti, senza cancellare la bozza in corso.

I messaggi accettano fino a 240 caratteri ASCII stampabili; se non entrano
tutti nella barra, questa scorre orizzontalmente. I terminali devono supportare
il posizionamento del cursore e le frecce su/giù, con almeno 22 colonne e
12 righe. La schermata usa le dimensioni dichiarate dall'encoder RetroBBS.
La versione è progettata principalmente per RetroTerm/PETSCII e terminali ANSI.

La chat è condivisa dalle connessioni dello stesso processo OmegaBBS: non è
un servizio IRC esterno. Conserva soltanto fino a 100 messaggi in memoria
per partecipante mentre è nella chat, senza storico su disco e senza replay
ai nuovi arrivati. I messaggi privati non sono crittografati; ereditano il
trasporto di OmegaBBS. Le cinque linee configurate rappresentano il limite
totale di utenti BBS, non solo chat.

Se il destinatario si scollega mentre stai scrivendo, il messaggio non verrà
inviato automaticamente ad ALL, né a un'altra persona che riutilizza il suo
nick. Seleziona un nuovo destinatario esplicitamente; la bozza resta presente.

## Verifiche svolte

- Confronto tra i due archivi e mantenimento dei plugin Omega personalizzati.
- Compilazione dei file Python.
- Test automatici della stanza e delle sessioni tramite tre socket concorrenti
  (pubblici/privati, navigazione ANSI/PETSCII, aggiornamenti, collisioni nick,
  uscita, disconnessione, bozza preservata, sicurezza del rendering TML).
- Smoke test del rendering con il parser TML e gli encoder reali PET64,
  PET64std e ANSI, con le dipendenze non coinvolte sostituite da stub.

Il server completo e i terminali fisici/emulati non sono stati avviati qui:
alcune dipendenze già presenti sul tuo server non sono installate
nell'ambiente di verifica. Dopo l'installazione, prova con almeno due
client collegati (e un terzo per verificare la riservatezza dei PM) prima
di considerarlo pronto per l'uso pubblico.
