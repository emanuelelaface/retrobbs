# C64GFX per Omega64 BBS

## Installazione sulla versione con la chat ottimizzata

1. Estrai l'archivio in una directory temporanea. Usa la cartella che contiene `omega.ini` come origine dei file. Nel pacchetto completo è `retrobbs/`.
2. Salva una copia della configurazione del server. Copia `plugins/c64gfx.py` nella directory `plugins/` accanto a `chat.py`. Tieni eventuali backup Python fuori da quella directory perché RetroBBS importa automaticamente i plugin.
3. Se usi ancora la configurazione originale di Omega64 con la chat, puoi copiare l’intero `omega.ini` fornito. Se lo hai modificato, integra soltanto le righe della sezione riportata sotto. Conserva le tue impostazioni e le voci esistenti.
4. Se vuoi eseguire le verifiche automatiche, copia anche i due file di `tests/`. Il test del menu in `test_chat.py` ora controlla anche G.
5. Riavvia il servizio OmegaBBS quando puoi interrompere le sessioni attive. Prova G dal menu principale. L'avvio resta `ExecStart=/opt/pyenvs/ema/bin/python omegabbs.py -c omega.ini` con la directory di lavoro abituale.

La configurazione fornita mantiene le prime sei voci. Nella sezione esistente `[MAINMENUSECTION1]` imposta `entries = 8` e sostituisci la vecchia voce 7 di uscita con questo blocco.

```ini
entry7title = C64GFX
entry7key   = g
entry7func  = C64GFX

entry8title = Exit BBS
entry8key   = x
entry8func  = EXIT
```

Se il tuo menu ha altre voci, usa i numeri liberi successivi e aggiorna il totale. Assegna G una sola volta. Il plugin mantiene i tasti C per Chat e V per CERN, l’accesso diretto come ospite e la configurazione del server. Usa Pillow e NumPy già richiesti da RetroBBS.

## Primo avvio

Il primo accesso a una galleria scarica i metadati del catalogo. Per evitare l’attesa al primo utente puoi preparare la cache dalla directory della BBS, con lo stesso utente del servizio e con accesso in scrittura a `[PATHS] temp`.

```bash
/opt/pyenvs/ema/bin/python plugins/c64gfx.py -c omega.ini
```

La BBS conserva il catalogo in `tmp/c64gfx-catalog-v1.json.gz` con i percorsi predefiniti. Controlla se ci sono aggiornamenti ogni 24 ore, alla prima richiesta utile. Se la rete cade o mancano parti del nuovo catalogo, rimane disponibile la copia valida precedente. Senza permessi di scrittura la cache resta in memoria fino al riavvio.

L’[API C64GFX](https://c64gfx.com/api) è pubblica e non richiede chiavi. Il sito chiede di indicare un recapito nello User-Agent. Per includerlo, aggiungi `c64gfx_contact =` con un indirizzo pubblico o una pagina di contatto nella sezione `[PLUGINS]` di `omega.ini`. Il sito e il server delle immagini ricevono questo campo nelle richieste HTTPS. Evita credenziali e dati riservati.

## Navigazione

Dal menu principale premi **G**. Il menu C64GFX si può usare con le frecce e RETURN oppure con i tasti diretti.

| Tasto | Vista | Contenuto |
| --- | --- | --- |
| N | Newest | Opere ordinate per data di uscita |
| H | Hot | Selezione Hot del sito |
| P | Popular | Classifica Popular del sito |
| G | Great | Selezione Great del sito |
| A | Recently Added | Ultime aggiunte al catalogo |
| L | Recently Liked | Opere apprezzate di recente sul sito |
| R | Random | Ordine casuale stabile fino all’uscita dalla lista |
| C | Categories | Categorie e tecniche grafiche |
| K | Keywords | Parole chiave indicizzate dal sito |
| O | On This Day | Oggi, oppure mese e giorno scelti |
| D | Daily Picks | Immagini e artisti del giorno, con archivio per data |
| B | Browse Artists | Artisti in ordine alfabetico e loro opere |
| S | Search | Ricerca per titolo, artista, categoria, parola chiave, formato, anno o ID |

Negli elenchi di artisti, categorie e parole chiave premi **F** per trovare parte del nome. Ad esempio, premi B, poi F, scrivi `Mermaid` e premi RETURN. Seleziona un artista e quindi un titolo. Nella ricerca libera puoi combinare più termini. Il plugin cerca localmente nel catalogo e, se il testo corrisponde a una parola chiave ufficiale, mostra prima le opere associate dal sito.

| Dove | Tasti | Effetto |
| --- | --- | --- |
| Elenchi | CRSR su / giù | Muove la selezione |
| Elenchi | CRSR sinistra / destra | Pagina precedente o successiva |
| Elenchi | RETURN | Apre la voce evidenziata |
| Immagine | CRSR sinistra / destra | Opera precedente o successiva della stessa lista |
| Immagine | CRSR su / giù oppure − / + | Altri tasti per scorrere le immagini |
| Immagine | F | Alterna l’area C64 e la vista completa con bordi |
| Immagine | I | Mostra titolo, artisti, data, formato e ID |
| Ricerca | DEL | Cancella l’ultimo carattere |
| Tutte le viste | ← del C64 | Torna indietro di un livello |

Il tasto **←** è la freccia separata in alto a sinistra sulla tastiera C64, codice PETSCII `$5F` su RetroTerm. **CRSR sinistra** è SHIFT più CRSR orizzontale, codice `$9D`. Il tasto di ritorno segue le impostazioni del terminale RetroBBS. Fuori dai campi di testo funziona anche DEL. Uscendo dal visualizzatore ritrovi l'ultima opera vista, anche se hai cambiato pagina. Premendo ancora ← risali fino al menu principale.

## Immagini, rete e verifiche

- Per le immagini serve un terminale grafico compatibile, ad esempio RetroTerm 64 in VICE con Turbo56K. I terminali solo testo possono consultare il catalogo. Il tempo di trasferimento della schermata dipende dalla velocità del collegamento.
- Su C64 il plugin sceglie Hi-Res o Multicolor, usa le coordinate dell'API se disponibili e invia una bitmap tramite l'encoder RetroBBS. Per FLI, interlacciamento, sprite, animazioni o bordi estesi la resa è un adattamento statico. Per le immagini con il tag `full-border`, F richiede la versione integrale.
- Le classifiche Hot, Popular, Great e Recently Liked e le associazioni delle parole chiave usano gli identificativi delle gallerie pubbliche. Daily Picks usa il servizio pubblico della pagina giornaliera. Queste viste possono richiedere un aggiornamento del plugin se il sito cambia struttura. Le liste mostrate comprendono solo le opere presenti nell'API. Il server deve poter raggiungere `c64gfx.com` e `d2certfx9n6wgt.cloudfront.net` via HTTPS.
- Le [opere](https://c64gfx.com/license.html) restano dei rispettivi autori. Il plugin mostra i crediti, scarica i PNG su richiesta e mantiene al massimo le ultime cinque immagini in memoria per sessione. L'archivio non include immagini di C64GFX.
- Per eseguire i test senza collegarti al sito, dalla directory della BBS usa `/opt/pyenvs/ema/bin/python -m unittest discover -s tests -v`. Per una verifica sul tuo impianto apri due opere consecutive con RetroTerm in VICE, torna alla lista e controlla che la seconda sia evidenziata. Poi torna al menu principale e prova C e V.
