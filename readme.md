# Omega64 BBS

A bulletin board system for the Commodore 64 and other 8-bit computers. Callers go straight to the main menu, without an account.

Call `omegabbs.scumm.it:6400` with [OmegaTerm](https://github.com/emanuelelaface/omegaterm) or [RetroTerm](https://github.com/retrocomputacion/retroterm), or open [omegabbs.scumm.it](https://omegabbs.scumm.it) in a browser. Other PETSCII, ANSI, MSX, VT52 and ZX Spectrum terminals work too, with fewer pictures and sounds.

Omega64 BBS is built on [RetroBBS](https://github.com/retrocomputacion/retrobbs) 0.61 by Jorge Castillo and Pablo Roldán. This repository only has the parts that Omega64 uses. The original project has more plug-ins, accounts with a login screen, and the full reference of the configuration file, the TML language and the Turbo56K protocol.

## What is in the menu

| Function | Plug-in | What it does |
|---|---|---|
| `RADIO` | `radio.py` | Search and play Internet radios |
| `PODCAST` | `podcast.py` | Search and play podcasts |
| `MUSIC` | `music.py` | Search YouTube Music, play single tracks or a playlist |
| `HVSC` | `hvsc.py` | Search and play SID tunes of the High Voltage SID Collection |
| `C64GFX` | `c64gfx.py` | Browse the C64 pixel art of [c64gfx.com](https://c64gfx.com) |
| `MUCSUFLI` | `mucsufli.py` | Picture gallery with your own photos |
| `APODHIRES` | `apodhires.py` | NASA Astronomy Picture of the Day |
| `CERN` | `cern.py` | LHC Page 1, the status of the Large Hadron Collider |
| `ESSPOS` | `esspos.py` | Public Operations Screen of the European Spallation Source |
| `ARTEMIS` | `artemis.py` | Telemetry and orbit of the Artemis mission |
| `LIGHTHOUSE` | `lighthouse/` | The Lighthouse, a text adventure with pictures |
| `PAWN` | `pawn/` | The Pawn 2.3, run from its original C64 disks |
| `CHAT` | `chat.py` | Chat between the callers |

The main menu also shows how many callers are online and how many visits the BBS has had. Both numbers change on the screen while the caller looks at them.

Files in `plugins/` that start with an underscore are helpers of the others. `webaudio.py` plays the audio of radios, podcasts and music.

## Install

You need Python 3.10 or later, Git, [FFmpeg](https://ffmpeg.org) 4 or later, and [Deno](https://deno.com) to play music from YouTube. [SIDDumpHR](https://github.com/retrocomputacion/SIDDumpHR) in the `PATH` is optional. It replaces the slower SID emulation in Python.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python omegabbs.py -c omega.ini
```

`-v1` to `-v4` set how much is logged. 1 is errors only.

### Run it as a service

An example for systemd, in `/etc/systemd/system/omegabbs.service`. Change the user and the paths.

```ini
[Unit]
Description=Omega64 BBS
After=network-online.target
Wants=network-online.target

[Service]
User=bbs
WorkingDirectory=/srv/omega64
ExecStart=/srv/omega64/.venv/bin/python omegabbs.py -c omega.ini
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

The user of the service must be able to write to `bbsfiles/` and `tmp/`.

## Configure

Everything is in [omega.ini](omega.ini). Set `ip` and `port` to the address where the BBS listens, and `lines` to the number of simultaneous callers. When nobody is connected the BBS reloads the file by itself after a change. A new address or port needs a restart.

To add a menu entry, use the next number and raise `entries`:

```ini
entry15title = My entry
entry15key   = y
entry15func  = FUNCTION
```

**Every entry needs its own key.** If two entries share a key, only the last one appears in the menu.

Options for the `[PLUGINS]` section, all of them optional:

| Option | Use |
|---|---|
| `c64gfx_contact` | Public address or page that c64gfx.com can use to contact you. It is sent with every request |
| `esspos_url` | Address of a local copy of the ESS page |
| `ytcookies` | Path of a `cookies.txt` file for YouTube |

`entryNurl` in the Artemis entry replaces the address of its data.

OmegaTerm plays radio, podcasts and music at 31 kHz. When the connection of a caller cannot keep up, the BBS starts again at 16 kHz by itself. The environment variable `OMEGA_SID_MAX_HZ=16000` sets this limit for everybody. After each stream at 31 kHz a `[SID05]` line in the log tells how many times the sound has stopped.

To add a plug-in, put a Python file in `plugins/` with a `setup()` that returns its function name and parameters, and a `plugFunction(conn)`. It is loaded at the next start.

## The plug-ins

### Radio, podcasts, music and HVSC

| Key | Action |
|---|---|
| Up / Down | Move, also to the previous or next page |
| Left / Right | Move by a whole page |
| RETURN | Play |
| ← or DEL | Go back, from the results to a new search |
| SPACE | Music only. Add the track to the playlist or remove it |
| P / S / C | Music only. Play the playlist in sequence, shuffle it, clear it |

On terminals without cursor keys, `K` and `J` move, `-` and `+` change page. SPACE stops the audio on OmegaTerm, X on RetroTerm and STOP on MSX.

If YouTube Music refuses a search, the plug-in searches YouTube instead and the log tells why. To test the search from the server:

```sh
.venv/bin/python -m plugins.music daft punk
```

### Picture gallery

Copy JPG or PNG files into `plugins/muc4_data/`. They appear the next time somebody opens the gallery, without a restart. The BBS converts each photo when it is first viewed and keeps the last 128 conversions in memory. A file can have up to 32 MiB and 40 megapixels.

- Photos come first, in order of name and number, followed by the native `.muc` and `.koa` pictures.
- Files with the same name and different extensions are one picture. A photo takes the place of a native picture with the same name.

| Key | Action |
|---|---|
| 1–4 | Open a picture of this page |
| RETURN or SPACE | Open the selected picture, then the next one |
| Left / Right | Previous and next picture |
| Up / Down | Change page in the guide |
| M | Switch between MUCSUFLI and Koala |
| V | Change the view of a MUCSUFLI picture. Choose a single field if it flickers |
| I | Show the guide |
| Q, DEL or ← | Go back, from a picture to the guide and from the guide to the main menu |

NASA APOD works in the same way. Its pictures stay in `tmp/apod/` as long as they are in the list.

### C64GFX

Choose a gallery with its letter or with the cursor keys. In the lists of artists, categories and keywords, F finds a name. In a picture, Left and Right go to the previous and next one, F shows the borders and I the title, artist and date.

The first visit downloads the catalogue, which is then kept in `tmp/` and checked once a day. To download it before the first caller does:

```sh
.venv/bin/python plugins/c64gfx.py -c omega.ini
```

### ESS POS

B shows the beam current monitors, M the full message of the operators, I the picture of the beam dump, R reloads and Q leaves. The data refreshes every 10 seconds. To read the page from the server:

```sh
.venv/bin/python plugins/esspos.py
```

### The Lighthouse and The Pawn

Both games are played in English and run on the server, one game for each caller. SPACE goes from a picture to the text, and `?` lists the commands.

In The Pawn, `SAVE` and `LOAD` ask for a name. Saved games last until the end of the call. Commands that start with a slash, like `/HINTS`, `/IMAGE` and `/EXIT`, do not take a turn.

### Chat

Choose a nick of up to 10 characters. Up and Down select who receives the message, everybody or one person. A single `.` leaves the chat. Messages have up to 240 characters and are only kept in memory.

## Files that are not in the repository

| Path | Content |
|---|---|
| `bbsfiles/db.json` | Visit counters, and the accounts and messages of earlier versions. Keep it private and back it up |
| `tmp/` | Caches. You can delete them while the BBS is stopped |

`bbsfiles/logoff.tml` and the files in `bbsfiles/logout/` are the good-bye screen for each type of terminal. If you add `bbsfiles/newsession.tml`, it is shown before the menu of every new call.

## Credits and license

The program is distributed under the [GNU GPL version 3](LICENSE).

- Jorge Castillo (Pastbytes) created Turbo56K, RetroTerm and RetroBBS. Pablo Roldán (Durandal) develops RetroBBS and RetroTerm.
- Emanuele Laface wrote the Omega64 plug-ins and keeps this version.
- The calculations of `esspos.py` come from the ESS page by Emanuele Laface and Dirk Nordt, under the [MIT license](LICENSE-ESS.txt).
- `common/cpu65.py` and `common/siddumpparser.py` are based on SIDdump by Lasse Öörni (cadaver), with work by Stein Pedersen.
- `common/ymparse.py` has code from [sid2psg.py](https://github.com/simondotm/ym2149f) by simondotm, under the MIT license.
- `common/turbomodem.py` comes from [PYCGMS](https://csdb.dk/release/?id=258681) by L.A.Style.
- The sampling technique of `common/omega_sid.py` is by Pex "Mahoney" Tufvesson. Antonio Savona wrote the player its tables come from.
- Fonts: BetterPixels by AmericanHamster, karen2blackint by PaulSpades.
- The Pawn is © 1985, 1986 Magnetic Scrolls Ltd. The MUCSUFLI demo pictures are by Algorithm of Algotech. C64GFX pictures belong to their authors. The license of this program does not cover them.
