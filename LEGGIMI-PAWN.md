# The Pawn 2.3 per RetroBBS

La storia e i comandi sono in inglese. Il gioco gira sul server. Puoi provare l’avventura sul computer anche senza installare la BBS e senza ROM aggiuntive.

## Inizia qui

Dalla cartella che contiene questa guida, con Python 3.9 o successivo, avvia la finestra locale.

```bash
python3 prova_pawn.py
```

Su Windows puoi usare `py -3 prova_pawn.py`. La finestra richiede Tkinter e un display. Se mancano, si apre la console. Puoi sceglierla direttamente con `python3 prova_pawn.py --testo`.

Premi **Spazio** o **Invio** per passare dalla prima immagine al racconto e per avanzare nelle pagine. Quando vedi il cursore, digita un comando e premi Invio. Prova `I`, `EXAMINE WRISTBAND`, `E`, `E`. Raggiungerai il ponte. Il comando `/EXIT` torna alla BBS, mentre nella finestra locale puoi anche premere Esc. Il comando inglese `EXIT` senza barra va al parser del gioco.

## Usa l’edizione che include già RetroBBS

Se la cartella contiene `omegabbs.py` e `retrobbs.py`, i menu sono già configurati. Avvia il profilo che usi normalmente dall’ambiente Python della BBS, con le dipendenze indicate nel suo `readme.md`. Controlla indirizzo e porta nei file INI prima di mettere il servizio in rete. Conserva la tua installazione e i tuoi dati separati da questa copia.

| Profilo | Avvio dalla cartella retrobbs | The Pawn | The Lighthouse |
|---|---|---|---|
| Omega64 | `python3 omegabbs.py -c omega.ini` | **E**, poi **T** | **E**, poi **L** |
| RetroBBS standard | `python3 retrobbs.py -c config.ini` | **E**, poi **T** | **E**, poi **L** |

Questa copia non include il database dei visitatori, i messaggi locali di OneLiners o la cache della BBS. Per aggiornare un’installazione con dati reali, usa il kit.

## Aggiungi il gioco a una BBS esistente

Fai prima una copia della configurazione e ferma il server. Dalla cartella del kit esegui la simulazione e poi il comando per il profilo scelto. Sostituisci il percorso di esempio con la cartella della BBS che contiene `plugins` e `common`.

Per Omega64 usa questi comandi.

```bash
python3 installa_pawn.py /percorso/retrobbs --prova
python3 installa_pawn.py /percorso/retrobbs
```

Per il menu Games di RetroBBS usa questi.

```bash
python3 installa_pawn.py /percorso/retrobbs --standard --prova
python3 installa_pawn.py /percorso/retrobbs --standard
```

L’installatore copia `plugins/pawn/`, inserisce la funzione `PAWN` sul tasto T e crea una copia con suffisso `.pre-pawn` di ogni file che aggiorna. Sulle due versioni Omega note adegua anche le asserzioni di `tests/test_chat.py` che contano le voci del menu. Se T è occupato o trova file del plugin modificati, si ferma prima della copia. In quel caso puoi copiare a mano il plugin e creare una voce con titolo `The Pawn`, funzione `PAWN`, tasto libero e numero di voci aggiornato nella sezione scelta. Riavvia il server dopo le modifiche.

Per rimuovere il gioco ripristina le voci precedenti dai backup, tenendo conto di eventuali modifiche successive, e sposta fuori da `plugins` la cartella `pawn`. I salvataggi degli account sono separati.

## Schermo e comandi

Su RetroTerm 64 con PET64 40×25 e Turbo56K, ogni nuova scena occupa tutto lo schermo. Il disegno C64 misura 160×152 pixel multicolore, mostrati a doppia larghezza. Titolo e invito a premere Spazio occupano i due margini liberi. Dopo Spazio il terminale conserva la parte superiore fino alla riga 13 e usa le 12 righe inferiori per luogo, punteggio, turni, testo e cursore. Se due posizioni usano la stessa illustrazione, il server evita di ritrasmetterla. Le pagine lunghe si fermano per la lettura.

Su PET64 senza split, dopo l’immagine si passa alla pagina di testo. Sugli altri terminali si gioca in modalità testuale.

| Comando | Effetto |
|---|---|
| `LOOK`, `I`, `N`, `SW`, `EXAMINE WRISTBAND` | Comandi interpretati dal gioco |
| `?` | Guida alla BBS |
| `/IMAGE` | Riapre l’immagine corrente a pieno schermo |
| `/TEXT` | Alterna visualizzazione illustrata e solo testo |
| `/HINTS` | Elenca le 11 domande del disco di aiuto |
| `/HINT 1`, `/HINT 1 2` | Mostra il primo o il secondo indizio della prima domanda |
| `SAVE`, `LOAD` | Chiedono un nome e una conferma. Rispondi `Y` per confermare |
| `/SAVES` | Elenca le partite disponibili |
| `/EXIT` | Ritorna al menu senza salvataggio automatico |

I comandi preceduti dalla barra e la guida `?` non consumano turni. Il programma conserva i comandi originali, tra cui `GRAPHICS OFF` e `GRAPHICS ON`. Se li hai disattivati dal gioco, usa `GRAPHICS ON` per riabilitarli.

### Salvataggi

Prova `SAVE`, poi `PONTE`, poi `Y`, premendo Invio ogni volta. Muoviti, quindi digita `LOAD`, `PONTE`, `Y`. Puoi usare al massimo 24 nomi, ciascuno di 1–16 caratteri. Inizia con una lettera inglese o una cifra. Sono ammessi anche spazi interni e trattini. Riutilizzando il nome e confermando sostituisci la partita.

- **Omega64 e altri ospiti** mantengono le partite nella memoria della singola connessione. Puoi uscire dal gioco e rientrare dal menu. La disconnessione le cancella.
- **Utenti autenticati** dispongono di una cartella individuale sotto `bbsfiles/pawn-saves/`. Il processo della BBS deve poter scrivere nella sua cartella dati.
- **Prova sul computer** usa `~/.retrobbs-pawn/` nella cartella personale.

Il formato del plugin conserva il blocco di stato di 7.305 byte del gioco con immagine, luogo e punteggio. I dischi vengono sempre letti in sola lettura.

## Recupero dei dati

Il riferimento è lo ZIP fornito con `PAWN0.D64`, `PAWN1.D64` e `PAWN2.D64`. Il D64 singolo ricevuto all’inizio riportava 23 settori con stato anomalo ed è stato escluso. I primi due dischi dello ZIP contengono il gioco. Il terzo contiene i due programmi di aiuto.

- `plugins/pawn/data/` contiene i due D64 di gioco e gli indizi estratti. Tieni i D64 insieme al plugin. L’esecuzione usa il programma e i dati originali.
- `plugins/pawn/images/` contiene le 30 immagini Koala esportate, numerate da 00 a 29 in ordine fisico. Il gioco sceglie la scena tramite la propria tabella. I titoli nei margini vengono aggiunti solo durante la visualizzazione.
- `recupero_pawn/` contiene il programma di avvio, i due PRG di aiuto, il catalogo, il blocco delle miniature, una trascrizione grezza delle istruzioni e `testi.json`. L’indice ha 1.180 voci non vuote più una voce finale vuota. I segnaposto, i refusi e la punteggiatura compressa sono conservati. Modificare questo JSON non modifica il gioco.
- `plugins/pawn/processor.py` implementa in Python le istruzioni 6510 usate da questa edizione. Il file `game.py` collega il programma al disco virtuale, all’input, ai testi, alle immagini e ai salvataggi. `terminal.py` gestisce RetroBBS. Il codice del port è modificabile. I sorgenti storici del gioco non sono stati recuperati.

Per ripetere l’estrazione in una **nuova cartella** usa il comando seguente con il tuo archivio di partenza.

```bash
python3 estrai_pawn.py estrazione --zip /percorso/The-Pawn_C64_EN.zip
```

Senza `--zip` lo script usa i due D64 inclusi nel plugin ed estrae i dati di gioco. Per rigenerare anche i documenti serve il terzo disco dallo ZIP. I controlli di integrità accettano la versione specifica fornita. Per il formato del catalogo C64 ho consultato il [capitolo 7 delle note tecniche dMagnetic](https://www.dettus.net/dMagnetic/dMagnetic_datastructures.pdf). La verifica delle immagini usa direttamente la routine grafica del programma allegato.

## Verifiche e limiti

Per i test del kit basta la libreria standard di Python. Con il pacchetto completo valgono anche i requisiti degli altri plugin.

```bash
python3 -m unittest discover -s tests -p "test_pawn.py" -v
```

Il core Python è quello predefinito. Su un server lento puoi compilare l’acceleratore C99 con `python3 accelera_pawn.py` nella cartella completa che contiene il plugin. Occorrono `cc` o GCC. Per un’installazione dal kit puoi copiare anche lo script nella radice di RetroBBS ed eseguirlo da lì. Riavvia il server per caricarlo. Il confronto fra i due core è l’unico test saltato se l’acceleratore manca. Con `PAWN_PYTHON=1` si forza l’esecuzione Python.

Dalla cartella del kit, con l’ambiente Python della BBS, `python3 strumenti/verifica_pawn.py /percorso/retrobbs` controlla su una connessione simulata i pacchetti prodotti dalla BBS installata. Non apre porte di rete.

Le prove includono il confronto delle 30 scene con il decoder originale, l’incontro con Kronos, la consegna del messaggio, la variazione di punteggio, il ripristino da un’altra sessione, l’isolamento degli utenti, il passaggio a solo testo e il ritorno ai menu. Il caricamento salta le schermate del distributore. La presentazione BBS usa il passaggio da schermo intero a split anche per le richieste di miniature. I tasti funzione e lo scorrimento raster della macchina originale non sono riprodotti. Mancano una partita fino al finale e la prova su C64 fisico collegato.

Il gioco si identifica come The Pawn 2.3, © 1985, 1986 Magnetic Scrolls Ltd. Il file LICENSE del progetto riguarda il software RetroBBS. I dati del gioco provengono dai dischi allegati.
