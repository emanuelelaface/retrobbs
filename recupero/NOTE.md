# Recupero di ADVENTURE

Il disco contiene un programma in linguaggio macchina con avvio BASIC `10 SYS2304` e 26 file Koala. La cartella `plugins/lighthouse/images/` conserva tutti i file immagine con i byte originali. Nel programma compare anche il nome `02.KLA`, che non è sul disco e non è usato da alcuna scena. La scelta delle immagini viene dalle routine del programma. Al primo arrivo il molo carica `06A.KLA`, ai ritorni `06B.KLA`.

## Sorgenti e dati

| File | Uso |
| --- | --- |
| `ADVENTURE.prg` | Programma estratto, inclusi i due byte dell’indirizzo di caricamento. |
| `ADVENTURE.asm` | Disassemblaggio riorganizzato in sorgente 6510 con etichette, istruzioni, tabelle e testi PETSCII. I nomi e i commenti sono ricostruiti. |
| `assemble.py` | Assemblatore a due passate per la sintassi usata nel listato. Funziona anche senza il PRG originale. |
| `reference.py` | Interprete parziale delle istruzioni usate dalla logica. Intercetta tastiera, stampa e caricamento per verificare lo stato. |
| `extract.py` | Legge le catene di settori del D81 fornito, controlla la versione e rigenera PRG, grafica e JSON. |
| `../plugins/lighthouse/story.json` | Dati modificabili del port. Contiene 22 luoghi più la schermata di sconfitta, 38 uscite direzionali, 8 oggetti, 143 comandi e messaggi. |
| `../plugins/lighthouse/game.py` | Regole della partita, stati degli enigmi e consumo della luce. |
| `../plugins/lighthouse/terminal.py` | Trasferimento Koala, split, paginazione e lettura dei tasti. |

## Riassemblare il programma

Dalla radice del pacchetto si può verificare il listato e scrivere una nuova copia. Per evitare sostituzioni accidentali il percorso di uscita deve essere libero.

```bash
python3 recupero/assemble.py
python3 recupero/assemble.py -o ricostruito.prg
```

Il PRG risultante del listato fornito ha 33.283 byte. Il confronto binario con il file sul D81 è riuscito. L’assemblatore non legge il PRG per produrre il codice. Il primo byte in memoria è a `$0801`, l’ultimo a `$8A01`. Per giocare sul C64 restano necessari i file Koala sul drive 8.

| Dato | SHA-256 |
| --- | --- |
| D81 allegato | `eecdaf61e3cde8761e4f37e32bbc8e097f11e5dc0fefa85d369178b09916e89b` |
| PRG originale e riassemblato | `14d48154f3beaa2d73761f1ee7e7bcec38f71f7228be4d7f6979c9d16119811f` |

L’assemblatore riconosce istruzioni 6502, simboli, `#<` e `#>`, offset costanti e le direttive `!byte`, `!word`, `!fill` e `!pet`. Nei testi `!pet` le minuscole usano i codici da $41 a $5A e le maiuscole da $C1 a $DA. Il listato conserva anche gli spazi delle righe originali. Gli indirizzi di alcune aree di lavoro sono fissi. Se cambi la lunghezza di una routine o di un testo, controlla i riferimenti numerici e la memoria usata dallo schermo, in particolare a $8400. Il risultato identico vale per il sorgente fornito.

## Ripetere l’estrazione

```bash
python3 recupero/extract.py "/percorso/The Lighthouse.d81" estrazione-nuova
```

Il comando legge solo la versione del disco indicata sopra e scrive in una nuova directory. Richiede il file `ADVENTURE.prg` di riferimento incluso. Non modifica il D81. Per cambiare una frase della BBS puoi invece modificare direttamente il JSON e riavviare il server. Il confronto automatico con la versione recuperata segnalerà gli eventuali cambiamenti intenzionali.

## Punti utili del listato

| Indirizzo | Funzione |
| --- | --- |
| `$0900` e `$0920` | Inizializzazione e ciclo dei comandi |
| `$09A1` e `$8075` | Interprete e tabella delle 143 coppie di puntatori |
| `$0E69` | Ripristino dello stato iniziale |
| `$117D` | Selezione del colore della spia |
| `$12E0` e `$8310` | Descrizioni delle stanze e indice |
| `$7A39` | Interrupt raster dello schermo diviso |
| `$7BC7` e `$7DB2` | Scelta e indice delle immagini |
| `$7FDF` | Consumo della luce ed eventi a tempo |
| `$8056–$806E` | Porta, stanza, inventario, enigmi, eventi e luce |
| `$8356` | Uscite direzionali |

## Fedeltà e interventi nel port

La copia PRG e il sorgente riassemblabile conservano anche le particolarità del binario. Il plugin ha alcuni adattamenti per l’uso in BBS.

- La grafica è trasferita senza conversione. Le righe di testo si adattano alla larghezza del terminale. Su PET64 si usano 39 colonne per evitare lo scorrimento automatico sul margine destro. Lo storico recente rimane visibile sotto la barra.
- Sono stati ricomposti gli spazi e corretti pochi segni di punteggiatura. La descrizione illuminata della grotta si interrompeva a “East lies”. L’aggiunta “the cave entrance.” deriva dalla destinazione est registrata nella mappa.
- Nella grotta `EXAMINE CAVE` punta a $45B8, cioè all’inizio di otto byte di istruzioni. Il port mostra la stringa leggibile da $45C0. Alcune risposte doppie provenienti dai controlli del molo sono state ridotte a una sola.
- Il limite di 18 caratteri è stato esteso per accettare anche `EXAMINE STALACTITES`. Maiuscole, minuscole e spazi superflui sono equivalenti. Una riga vuota e i nuovi comandi di aiuto non consumano turni.
- La freccia di ritorno, `EXIT` e `QUIT` permettono di uscire in qualsiasi momento. Si può ricominciare con `PLAY AGAIN` dopo entrambi gli esiti. La sconfitta blocca le altre azioni di gioco.
- Rimangono le regole del disco anche nei casi insoliti. Per esempio `GO CAVE` e `GO DOORWAY` restituiscono i rispettivi messaggi originali. La mappa usa le direzioni corrispondenti. L’esame della campana usa lo stesso gestore delle altre azioni sulla campana.
- Il turno viene applicato dopo l’azione. Quando l’indicatore arriva a zero resta un’ultima possibilità. La prima mossa dopo `PLAY AGAIN` segue lo stesso conteggio del programma originale.

I test confrontano i comandi e gli stati della versione Python con le routine 6510. Verificano 142 comandi in ciascuno dei 22 luoghi da uno stato di base, escludendo `EXIT` che ha una nuova funzione in BBS. Controllano separatamente progressione, mosse errate, oggetti abbandonati, entrambi gli ordini di vittoria, perdita della luce e riavvio. Il confronto dei testi ignora impaginazione e punteggiatura e tratta esplicitamente le correzioni indicate.
