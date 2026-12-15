# Spurtrenner und Bibliothek für Lofi Gecko (Raspberry Pi)

Kleiner Dienst fürs Heimnetz: nimmt einen Song an, trennt ihn in sechs Spuren
(Gesang, Drums, Bass, Gitarre, Klavier, Rest) und stellt sie der App bereit.
Dazu hält er eine gemeinsame Bibliothek, über die PC und Handy ihr Archiv abgleichen.

Gemessen auf einem Raspberry Pi 400 (4 GB, 64-Bit) mit 3 Threads: 32,6 s je Abschnitt von 7,8 s,
19½ min für einen Song von 3:22 min, höchstens 1,6 GB RAM und 56 °C.

## Einrichten

Nötig sind ein 64-Bit-System (`uname -m` = `aarch64`), Python 3.11 oder neuer und `ffmpeg`.
Alle Befehle laufen in diesem Ordner.

```bash
sudo useradd --system --home /var/lib/lofi-stems --shell /usr/sbin/nologin lofi
sudo mkdir -p /opt/lofi-stems/modelle /etc/lofi-stems
sudo cp -r lofi_stems /opt/lofi-stems/
sudo python3 -m venv /opt/lofi-stems/venv
sudo /opt/lofi-stems/venv/bin/pip install -r requirements.txt
sudo curl -fL -o /opt/lofi-stems/modelle/htdemucs_6s_fp16weights.onnx \
  https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/htdemucs_6s_fp16weights.onnx
sudo install -o root -g lofi -m 640 einstellungen.beispiel.json /etc/lofi-stems/einstellungen.json
sudo cp lofi-stems.service /etc/systemd/system/
```

Dann in `/etc/lofi-stems/einstellungen.json` bei `adresse` die Heimnetz-Adresse des Pi eintragen
(im Router fest vergeben). Ist das Heimnetz nicht `192.168.178.0/24`, muss auch `IPAddressAllow`
in der systemd-Datei angepasst werden. Danach das Passwort setzen:

```bash
cd /opt/lofi-stems && sudo venv/bin/python -m lofi_stems passwort
sudo systemctl enable --now lofi-stems
journalctl -u lofi-stems -f
```

Gespeichert wird nur ein Hash des Passworts. Der Dienst lauscht nur auf der einen eingetragenen Adresse
und spricht http. Er ist fürs Heimnetz gedacht und gehört nicht per Portfreigabe ins Internet.

ONNX Runtime schickt ab Werk Nutzungsdaten an Microsoft. Der Dienst schaltet das ab (`ORT_DISABLE_TELEMETRY=1`).

## Aktualisieren

Bibliothek, Aufträge und Einstellungen bleiben dabei erhalten. Ein laufender Auftrag beginnt nach dem Neustart von vorn.

```bash
sudo cp -r /opt/lofi-stems/lofi_stems /opt/lofi-stems/alt-$(date +%F)   # falls du zurück willst
sudo cp -r lofi_stems /opt/lofi-stems/
sudo systemctl restart lofi-stems
```

## Einstellungen

| Name | Bedeutung |
|---|---|
| `threads` | Rechenkerne; 4 ist rund 12 % schneller, lässt aber keinen Kern frei |
| `max_temp` | ab dieser Temperatur Pause zwischen den Abschnitten (°C) |
| `max_mb`, `max_minuten` | Grenzen je hochgeladener Datei und je Trennung (ganzer Song oder Stück) |
| `max_song_minuten`, `songs_gb` | längster Song in der Song-Ablage (Vorgabe 180) und Platz für alle Songs dort (Vorgabe 5) |
| `speicher_gb`, `reserve_gb` | Obergrenze für alle Aufträge; so viel bleibt auf der Karte immer frei |
| `bibliothek_gb` | Obergrenze für die Bibliothek, kommt zu `speicher_gb` dazu |
| `aufraeumen_tage` | fertige Aufträge nach so vielen Tagen löschen; `0` = nie |

## Schnittstelle

Jede Anfrage braucht den Kopf `X-Lofi-Key` (Passwort, mit `encodeURIComponent` kodiert).
Im Browser ist nur die in `herkunft` eingetragene Seite zugelassen.

| Aufruf | Zweck |
|---|---|
| `GET /ping` | Version, Modell, Warteschlange, Temperatur, Platz, Grenzen |
| `POST /jobs` | Tondatei als Body, Name im Kopf `X-Lofi-Name` (kodiert); liefert den Auftrag mit `id` |
| `GET /jobs`, `GET /jobs/{id}` | `status` (`wartet`, `läuft`, `fertig`, `fehler`), `fortschritt` in %, `restzeit` in s, `spuren` |
| `GET /jobs/{id}/stems/{name}?fmt=app` | WAV, mono, 24 kHz, 16 Bit (Format der App) |
| `GET /jobs/{id}/stems/{name}?fmt=full` | WAV, Stereo, 44,1 kHz, 16 Bit |
| `DELETE /jobs/{id}` | löscht den Auftrag mit allen Dateien, stoppt ihn vorher, falls er läuft |

Namen der Spuren: `drums`, `bass`, `other`, `vocals`, `guitar`, `piano`. Fast leere tragen `empty: true`.
`bib` ist die Kennung der Spur in der Bibliothek, `null` heißt: liegt dort nicht.

### Bibliothek

`{art}` ist `files` (Spuren), `sets` oder `takes` (Aufnahmen).

| Aufruf | Zweck |
|---|---|
| `GET /bib?seit={rev}&bib={kennung}` | alles, was seit dem Stand `rev` neu ist; kennt der Pi den Stand nicht, kommt alles (`alles: true`) |
| `PUT /bib/{art}/{id}` | JSON `{geaendert, meta}`; gilt nur, wenn `geaendert` (ms) neuer ist. Antwort ist der gültige Stand |
| `PUT /bib/{art}/{id}/ton` | Ton als Body: Spuren als PCM (mono, 24 kHz, 16 Bit), Aufnahmen als Datei |
| `GET /bib/{art}/{id}/ton` | Ton, mit `Range` auch ein Ausschnitt |
| `DELETE /bib/{art}/{id}` | löscht den Ton; ein Merkzettel bleibt, damit kein Gerät den Eintrag zurückbringt |

Alles liegt lesbar unter `daten/bibliothek`: je Eintrag eine `.json` und der Ton als `.ton`. Das ist keine
Datensicherung. Wer eine möchte, kopiert diesen Ordner regelmäßig an einen anderen Ort.

### Songs schneiden (ab 1.2.0)

Ein Song wird einmal hochgeladen und bleibt auf dem Pi; die App wählt daraus Stücke, die einzeln getrennt werden.

| Aufruf | Zweck |
|---|---|
| `POST /songs` | Tondatei als Body, Name im Kopf `X-Lofi-Name`; liefert `{id, name, dauer, groesse, angelegt}` |
| `GET /songs`, `DELETE /songs/{id}` | alle Songs; einen löschen (laufende Stücke haben eine eigene Kopie und laufen weiter) |
| `GET /songs/{id}/huelle?von&bis&n` | `n` Lautstärke-Werte (1–4000, je 1 Byte) zwischen `von` und `bis` (s) |
| `GET /songs/{id}/ton?von&dauer` | Hörprobe, höchstens 30 s, WAV mono 24 kHz 16 Bit |
| `POST /songs/{id}/teile` | JSON `{von, bis}`; legt das Stück als Auftrag `<Song> m:ss–m:ss` an (mindestens 1 s, höchstens `max_minuten`) |

`/ping` meldet dazu `songs: {anzahl, belegt_gb, grenze_gb, max_song_minuten}`; fehlt das, kann der Dienst noch nicht schneiden.
Die Songs liegen unter `daten/songs`, je Song ein Ordner mit der Datei, `song.json` und `huelle.bin` (100 Werte je Sekunde).
Gelöscht wird dort nur auf Wunsch.

## Tests

```bash
pip install -r requirements-test.txt
python -m pytest tests
```

## Lizenzen

- Modell: HTDemucs 6s von Meta (MIT), ONNX-Export von StemSplit (`StemSplitio/htdemucs-6s-onnx`, MIT).
  Es wird beim Einrichten geladen und liegt nicht in diesem Repo.
- Das Verfahren (Abschnitte mit überlappendem Überblenden) folgt `demucs-onnx` von StemSplit (MIT).
- ONNX Runtime (MIT), NumPy, Starlette und Uvicorn (BSD), FFmpeg vom System.
