# RetroBBS · Foto in MUCSUFLI

Aggiornamento per la galleria MUCSUFLI di Omega64. Basta mettere un file JPG, JPEG o PNG nella cartella della galleria. Il server lo converte la prima volta che qualcuno lo apre e manda al terminale soltanto il formato richiesto. Le due edizioni di OmegaTerm 1.0.1 possono rimanere installate così come sono.

## Installazione sulla BBS esistente

1. Conserva una copia del vecchio `plugins/mucsufli.py` **fuori** dalla cartella dei plugin. RetroBBS carica automaticamente i moduli Python che trova al suo interno.
2. Dalla cartella `plugins/` di questo ZIP copia **entrambi** i file `mucsufli.py` e `_mucencode.py` nella cartella `plugins/` della BBS. Lascia al loro posto `c64gfx.py` e la cartella `muc4_data/` con le immagini della demo.
3. Per la prima prova copia una foto, per esempio `tramonto.jpg`, in `plugins/muc4_data/`. Se la cartella manca, creala.
4. Riavvia RetroBBS. La voce già configurata con `entry…func = MUCSUFLI` continua a funzionare. Puoi cambiare il titolo del menu da “Side 4 MUCSUFLI” a “Galleria MUCSUFLI”.
5. Entra nella galleria e premi **RETURN**. Le fotografie vengono prima delle immagini native. Premi **M** per confrontare la stessa foto in Koala e **V** per cambiare vista.

Per aggiungere altre immagini basta copiarle nella cartella. Esci dalla galleria e rientra per aggiornare l'elenco. Il riavvio è necessario solo quando installi o cambi il codice Python.

Questo aggiornamento usa il modulo `plugins/c64gfx.py` già presente nella versione di RetroBBS di Omega64, oltre a Pillow e NumPy che figurano fra le dipendenze del server. Per controllare le due librerie, nell'ambiente Python della BBS esegui `python3 -c "import PIL, numpy"`. Se mancano, installale nello stesso ambiente con `python3 -m pip install Pillow numpy`.

## Come vengono scelti i file

- Le foto possono avere nomi liberi. Le estensioni vengono riconosciute anche in maiuscolo. Il plugin esamina solo la cartella indicata, saltando sottocartelle, file nascosti e link simbolici.
- Le foto sono ordinate per nome e numero, seguite dalle immagini native. Per esempio, `foto2.png` precede `foto10.jpg`.
- **Usa nomi di base diversi per immagini diverse.** Le estensioni dello stesso nome vengono raggruppate senza distinguere maiuscole e minuscole. La precedenza è PNG, JPG, JPEG e infine i file nativi. Se aggiungi `1.jpg` accanto a `1.muc` e `1.koa`, la foto viene usata in entrambe le modalità. Togliendo la foto e rientrando nella galleria ritroverai l'originale.
- Le coppie `.muc` e `.koa` continuano a essere trasmesse direttamente, senza ricampionamento. Se una delle due manca, l'immagine nativa è disponibile solo ai terminali in grado di mostrare la variante presente. Il formato `.muc` è il formato MUCSUFLI v1 di OmegaTerm, lungo 31.294 byte.
- Per le fotografie il limite è di 32 MiB e 40 megapixel per file. Le foto verticali vengono orientate secondo EXIF e adattate al riquadro mantenendo le proporzioni. Eventuali margini e trasparenze hanno fondo nero. Per i PNG animati viene usata l'immagine iniziale.
- Il plugin non scrive nella cartella delle foto. Conserva in RAM fino a 128 conversioni per processo, contando separatamente i due formati. Per le immagini già in elenco controlla a ogni apertura se il file è cambiato. La cache si svuota al riavvio. I dati elaborati occupano al massimo circa 4 MiB di cache, oltre alla memoria temporanea di conversione.

## Comandi

| Tasto | Azione |
| --- | --- |
| 1–4 | Apri una delle quattro immagini della pagina attuale |
| RETURN o spazio | Apri la selezione dalla guida, poi passa alla prossima |
| Cursori sinistra e destra, oppure − e + | Immagine precedente e successiva |
| Cursori su e giù nella guida | Cambia pagina quando ci sono più di quattro immagini |
| I | Visualizza la guida e la pagina attuale |
| M | Alterna MUCSUFLI e Koala quando entrambi sono disponibili |
| V | Torna a MUCSUFLI e cambia vista tra PAL, A+B, A e B |
| Q, DEL o freccia indietro | Torna al menu della BBS |

## Resa e compatibilità

Il plugin verifica le capacità Turbo56K. OmegaTerm Desktop 1.0.1 e il client C64 PAL con il visualizzatore disponibile ricevono due campi da 280 × 184 pixel. Gli altri PET64 compatibili con Koala ricevono una bitmap multicolor da 160 × 200 punti a larghezza doppia. Chi usa un terminale senza le funzioni grafiche necessarie riceve un avviso.

La conversione ottimizza le coppie di colori di ogni gruppo di otto punti per riga, i due campi e quattro dei cinque sprite multicolore di ciascun campo. Il primo sprite resta vuoto: OmegaTerm per C64 lo usa per coprire la fascia grigia a sinistra e mostrare un bordo tutto nero. Le versioni precedenti di OmegaTerm mostrano le stesse immagini con la cornice grigia. Una penalità sulle differenze di luminosità limita lo sfarfallio. Sul C64 PAL i due campi si alternano nelle prime due viste. Se lo sfarfallio dà fastidio, premi **V** fino a scegliere un campo fisso. Il desktop può anche simulare la fusione con un filtro PAL.

La resa dipende dal soggetto. Le sfumature e i colori saturi vengono approssimati con la palette del VIC-II. Per le immagini già ottimizzate a mano conviene conservare gli originali nativi con un nome distinto.

Anche NASA APOD, CERN OP1 Vistar ed ESS POS usano questo formato. APOD applica la conversione delle foto. Per i grafici e i testi del CERN e per la mappa del beam dump di ESS ogni punto prende uno dei 16 colori del C64 e i due campi sono uguali, quindi l'immagine resta nitida e ferma in tutte le viste.

## Verifica e ripristino

Per eseguire le prove facoltative, copia anche `tests/test_muc_photos.py` e lancia dalla radice di RetroBBS il comando seguente.

```sh
python3 -m unittest discover -s tests -p test_muc_photos.py -v
```

I test usano immagini sintetiche in cartelle temporanee. Per tornare alla versione precedente ripristina il vecchio `mucsufli.py`, rimuovi `_mucencode.py` e riavvia la BBS. Mantieni le quattro coppie di file numerate della demo per il vecchio plugin.

Codice distribuito con licenza GPL-3.0. Questo pacchetto contiene solo l'aggiornamento della galleria, le istruzioni, i test e la licenza.
