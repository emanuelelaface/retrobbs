# The Lighthouse per RetroBBS

Un’avventura per Commodore 64 recuperata da `The Lighthouse.d81`. Il plugin esegue il gioco sul server in Python. Ogni collegamento ha la propria partita, anche con più ospiti anonimi. Sul server bastano i file di `plugins/lighthouse/` e una voce di menu. Il D81, l’emulatore e gli strumenti di recupero non servono durante la partita.

## Prova immediata sul computer

Estrai l’archivio. Dalla cartella che contiene questa guida esegui il comando seguente con Python 3.9 o successivo.

```bash
python3 prova.py
```

La prova usa il plugin e interpreta localmente i tag che emette. Per la finestra grafica occorrono Tkinter e un display. Se mancano, si apre la versione testuale. Per selezionarla direttamente usa `python3 prova.py --testo`. Su Windows puoi usare `py -3` al posto di `python3`.

1. Premi **SPAZIO** sulla copertina per leggere il prologo.
2. Premi **SPAZIO** per iniziare. Appare il molo a schermo intero.
3. Premi **SPAZIO** per passare allo schermo diviso. Leggi la descrizione e digita un comando seguito da **RETURN**.
4. Per una prova breve digita `N`, premi SPAZIO sul faro e prova `TAKE KEY`, `INVENTORY`, `S`. Tornando al molo dovresti vedere il mare senza la barca. Con `EXIT` esci dalla partita.

La prova locale non apre porte di rete. Sulla BBS i tempi di caricamento dipendono dalla velocità del collegamento.

## Due modi di installare

### Se hai estratto il progetto completo

Nella cartella `retrobbs/` il gioco è già inserito in entrambe le configurazioni. Usa l’ambiente Python e le dipendenze di RetroBBS. Il plugin non richiede librerie aggiuntive.

| Server | Comando dalla cartella del progetto | Percorso nel menu |
| --- | --- | --- |
| Omega64 | `python3 omegabbs.py -c omega.ini` | **E** Games, poi **L** |
| RetroBBS standard | `python3 retrobbs.py -c config.ini` | **E** Play Games, poi **L** |

Avvia solo la configurazione che usi. La copia completa esclude il database utenti, i messaggi Oneliner, le cache e la cronologia Git. Per aggiornare un impianto esistente usa la procedura qui sotto da una cartella separata.

### Se la BBS è già installata

Apri un terminale nella cartella estratta che contiene `installa.py`. Sostituisci `/percorso/retrobbs` con la directory che contiene il server da aggiornare. L’opzione `--prova` elenca le operazioni senza scrivere. Esegui l’installazione effettiva quando puoi riavviare la BBS.

**Omega64**

```bash
python3 installa.py /percorso/retrobbs --prova
python3 installa.py /percorso/retrobbs
```

**RetroBBS standard**

```bash
python3 installa.py /percorso/retrobbs --standard --prova
python3 installa.py /percorso/retrobbs --standard
```

Riavvia il servizio con il tuo comando abituale. L’installatore copia il plugin, aggiorna soltanto il menu selezionato e salva gli originali modificati con suffisso `.pre-lighthouse`. Su Omega64 aggiorna anche il controllo del numero di voci nel test della chat, solo se quel file è identico alla versione allegata. Il codice della chat rimane invariato. Se il tasto L è occupato o trova file del plugin diversi, si ferma prima della copia. Si possono installare entrambe le configurazioni con due invocazioni.

Per tornare indietro ripristina i file salvati, poi sposta `plugins/lighthouse/` fuori dalla directory dei plugin se nessun menu lo usa più. Conserva eventuali modifiche successive ai file di configurazione.

### Integrazione manuale

Copia la cartella intera `plugins/lighthouse/` con `__init__.py`, `game.py`, `terminal.py`, `story.json` e la sottocartella `images/`. Mantieni le estensioni `.KLA` maiuscole. RetroBBS scopre automaticamente il pacchetto all’avvio.

In questa edizione la voce si trova in `[MENU2SECTION1]` di `omega.ini` e in `[MENU9SECTION1]` di `config.ini`. Il percorso è **E**, poi **L**. Se la voce manca nel tuo sottomenu Games, usa il primo numero libero per queste tre impostazioni e aggiorna il conteggio `entries`.

```ini
entry1title = The Lighthouse
entry1key   = l
entry1func  = LIGHTHOUSE
```

## Comandi di gioco

I testi e il vocabolario sono in inglese come sul disco.

| Comando o tasto | Effetto |
| --- | --- |
| `N`, `E`, `S`, `W`, `U`, `D` | Nord, est, sud, ovest, salita, discesa. Le direzioni disponibili sono sulla barra gialla. |
| `LOOK` | Rilegge la descrizione e gli oggetti presenti. |
| `EXAMINE` + nome | Esamina un elemento della scena o un oggetto. |
| `TAKE`, `DROP`, `USE` + nome | Prende, lascia o utilizza un oggetto. |
| `INVENTORY` | Mostra cosa porti con te. |
| `GO` + nome | Usa un accesso speciale. Le direzioni normali si indicano con una sola lettera. |
| `IMAGE` | Rivede la scena intera. Premi SPAZIO per tornare al testo. |
| `HELP` o `?` | Mostra un promemoria senza consumare un turno. |
| **DEL** | Cancella l’ultimo carattere. |
| **←** del C64, **ESC** nella prova locale | Esce anche durante una schermata grafica. |
| `EXIT` o `QUIT` | Ritorna alla BBS. La sessione termina senza salvataggio. |
| `PLAY AGAIN` | Ricomincia dopo una vittoria o una sconfitta. |

Il quadratino accanto al titolo indica la luce. Passa dal bianco al giallo, poi a grigi via via più scuri. L’attesa e il trasferimento delle immagini non consumano turni. I comandi originali, compresi `LOOK`, `IMAGE` e i tentativi non riconosciuti, consumano un turno. È possibile ricaricare il faro anche all’ultima occasione.

## Grafica e verifiche

- **RetroTerm 64 con Turbo56K e split** riceve una bitmap Koala completa per ogni nuova scena. Dopo SPAZIO restano visibili le prime 13 righe, pari a 104 linee video. Le altre 12 ospitano stato, testo e input. Un comando testuale non ritrasmette l’immagine.
- **PET64 con bitmap, senza split** passa dall’immagine al testo a piena pagina. I terminali diversi da PET64 o senza trasferimento grafico usano il gioco testuale.
- **Verifica offline** dalla cartella estratta con `python3 -m unittest discover -s tests -v`. Per i test del progetto completo servono anche le dipendenze dei plugin già presenti.
- **Verifica sull’installazione** con `python3 strumenti/verifica_retro.py /percorso/retrobbs` nell’ambiente Python di RetroBBS. Usa la connessione, il parser TML e l’encoder PET64 della BBS con una presa simulata. Controlla i 26 flussi grafici e il ritorno al menu senza avviare un server.

Le verifiche di sviluppo hanno coperto entrambi i percorsi di vittoria, la sconfitta e il riavvio. I test di integrazione hanno usato i moduli pertinenti della BBS allegata isolando database, convertitori e plugin estranei. Il rendering locale è una simulazione. La prova finale su un terminale fisico o RetroTerm in VICE resta da fare. Verifica in particolare il mantenimento dei colori nell’area superiore e il ripristino del menu a piena pagina.

Per modificare il gioco e per i dettagli del recupero apri [recupero/NOTE.md](recupero/NOTE.md). Il listato e i test rivelano la soluzione.
