# ESS POS per Omega64 e RetroBBS

Il tasto **S** apre il [Public Operations Screen di ESS](https://pos.ess.eu/). Il plugin legge soltanto i dati pubblici della schermata iniziale POS. La lingua dei comandi e delle etichette è l’inglese, come nel menu Omega64 e nel sito. Le istruzioni qui sotto sono in italiano.

## Installazione su una BBS esistente

Estrai il kit in una cartella separata dal server. Apri un terminale nella cartella che contiene `installa_esspos.py`. Usa il Python della BBS e sostituisci `/percorso/retrobbs` con la directory che contiene `common`, `plugins` e il file INI.

Per Omega64, il primo comando mostra le modifiche previste. Il secondo le applica.

```bash
python3 installa_esspos.py /percorso/retrobbs --prova
python3 installa_esspos.py /percorso/retrobbs
```

Per RetroBBS standard esegui invece il comando seguente.

```bash
python3 installa_esspos.py /percorso/retrobbs --standard
```

Riavvia il processo BBS. Con Omega64 trovi **S · ESS POS** nel menu principale, accanto a Exit BBS. Con il profilo standard la voce compare in **Web Services**. Se usi entrambi i profili puoi eseguire le due installazioni nella stessa directory.

Il programma copia il plugin, la guida, la licenza e i test. Mantiene le impostazioni locali e inserisce la voce nel menu. Prima della modifica salva il file INI con il suffisso `.pre-esspos`. Sulla precisa versione Omega64 Games fornita aggiorna anche la verifica del numero di voci in `tests/test_chat.py`, con lo stesso backup. Se il tasto è occupato o trova una versione diversa del plugin, interrompe l’installazione senza sovrascriverla. Una seconda installazione identica lascia i file invariati.

Per annullare, a BBS ferma ripristina i file di cui è stato creato il backup, tenendo conto delle eventuali modifiche successive. Rimuovi i nuovi file elencati durante l’installazione se nessun altro profilo usa ESS POS.

### Archivio completo

In `RetroBBS-ESS-POS.zip` i due menu sono già configurati. Estrai la cartella `retrobbs` separatamente. Per una nuova installazione controlla indirizzo, porta e percorsi prima dell’avvio. Il profilo Omega64 mantiene le impostazioni del progetto precedente. Per aggiornare un server attivo usa il kit per conservare configurazione e dati locali.

### Installazione manuale

Copia `plugins/esspos.py` in `plugins` e `LICENSE-ESS.txt` nella radice di RetroBBS. Aggiungi queste voci nella sezione scelta. Sostituisci N con il prossimo numero libero, aumenta `entries` di uno e verifica che la scorciatoia sia libera in tutto il menu. Ometti l’opzione `waitkey`, perché il plugin legge già i tasti.

```ini
entryNtitle = ESS POS
entryNkey   = s
entryNfunc  = ESSPOS
```

## Uso

| Tasto | Azione |
| --- | --- |
| S | Apre il riepilogo dalla BBS. |
| B | Mostra le 23 misure di corrente, le sei posizioni FC/IBS e il ramo del dipolo. Premi di nuovo B per tornare. |
| M | Mostra il messaggio completo degli operatori. Premi di nuovo M per tornare. |
| Spazio o Invio | Sfoglia il testo o torna al riepilogo dopo l’ultima pagina. |
| I | Apre l’immagine Beam Dump sui terminali grafici, quando il sito fornisce un fotogramma valido. Spazio torna ai dati. |
| R | Richiede subito un aggiornamento. |
| Q o freccia sinistra del C64 | Torna alla BBS. |

La prima schermata mostra modalità e destinazione, potenza media, corrente, durata dell’impulso, energia stimata, frequenze, consensi, criogenia, magnetron, alta tensione e le prime due righe del messaggio. **Rate** riunisce Beam Frequency e Repetition Rate, che provengono dallo stesso campo. Il colore di OP req. segue la logica della pagina originale, con Pass in verde e Inhibit in rosso.

In alto compare l’ora in cui il server BBS ha verificato i dati. La riga **OPS** mostra invece la data del messaggio. Gli orari usano il fuso di Lund (CET/CEST) e indicano UTC se Python non dispone dei dati di fuso orario.

Il terminale aggiorna i dati ogni 10 secondi. Su Turbo56K trasmette solo le righe cambiate. Il limite di inattività della BBS vale anche qui. Gli altri terminali ricevono il testo e, sotto 40 colonne o 23 righe, una versione impaginata.

| Indicatore | Significato |
| --- | --- |
| GW OK | Il gateway ESS segnala la connessione. |
| GW ? | I dati della pagina sono arrivati, ma manca la conferma del gateway. |
| OFFLINE | Il gateway segnala un’interruzione. Le misure vengono nascoste. |
| ERROR / NO DATA | Servizio irraggiungibile, risposta illeggibile o nessun dato valido. Premi R per riprovare. |
| -- | Dato assente, non valido o senza formula definita. |

La funzione immagine verifica la destinazione e la presenza di 1.048.576 elementi, come la pagina. Il server ESS genera la mappa a colori. OmegaTerm per C64 PAL e Desktop la riceve in alta risoluzione, 184 × 184 punti, nello stesso formato di Hi-Res Images. Un retino fisso sfuma gli otto passaggi della scala, così resta visibile anche l’alone attorno al fascio. Gli altri C64 ricevono l’immagine multicolore centrata. Le proporzioni sono sempre quadrate. L’immagine si scarica solo premendo I.

## Prova e configurazione

Dalla radice della BBS puoi interrogare la pagina senza avviare il server. Il primo comando mostra il riepilogo, il secondo le correnti e il terzo esegue i test con dati simulati.

```bash
python3 plugins/esspos.py
python3 plugins/esspos.py --line
python3 -m unittest discover -s tests -p test_esspos.py -v
```

La parte testuale usa la libreria standard di Python. Per l’immagine PET64 servono Pillow e NumPy, già previsti da RetroBBS. L’alta risoluzione usa anche `mucsufli.py`, `_mucencode.py` e `c64gfx.py` nella cartella dei plugin. Se mancano, il plugin invia l’immagine multicolore. Non serve una chiave API. La versione installata non usa mai valori di prova per sostituire i dati mancanti.

L’indirizzo predefinito è `https://pos.ess.eu`. Solo se usi una copia locale del sito, aggiungi alla sezione `[PLUGINS]` già presente nel file INI la riga seguente. Per la prova da terminale puoi passare `--url http://127.0.0.1:8000`.

```ini
esspos_url = http://127.0.0.1:8000
```

## Corrispondenza con i sorgenti ESS

Il plugin esegue richieste HTTP GET a `/data/api/v3/page/pos` e `/data/-/gwhealth/NSO:Ops:SID`. La cache di cinque secondi è condivisa fra gli utenti dello stesso processo e usa ETag. Un aggiornamento manuale può riusare una risposta ricevuta da meno di un secondo. Solo se la pagina v3 risponde 404, il plugin usa per cinque minuti la richiesta v2 limitata agli stessi 58 campi. L’immagine arriva da `/data/api/v3/image/` per la sola telecamera POS.

Le formule derivano da `WebSites/pos/dashboard.json`. Per MblIbs e BeamDump i coefficienti per la potenza sono rispettivamente 216 e 856, mentre il riquadro dell’energia mostra 361,5 e 869 MeV. Sono due serie distinte nei sorgenti. Per Target, indice 8, il file fornito non specifica una formula. Il plugin mantiene visibili la destinazione e i monitor, indicando con `--` i valori senza formula per evitare zeri fuorvianti.

Autori dei sorgenti di riferimento indicati nella schermata ESS, Emanuele Laface e Dirk Nordt. La licenza MIT originale è in `LICENSE-ESS.txt`.
