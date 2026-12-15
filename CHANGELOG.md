# Changelog

Versionen nach dem Schema MAJOR.MINOR.PATCH. Die Versionsnummer steht in der App unter Setup → Hilfe.

## 1.10.2 – 2026-12-15

- **↶ holt entfernte Slots zurück**: Beim Entfernen bleibt der Ton (die letzten 4) im Speicher; Rückgängig setzt ihn mit Ausschnitt, Tempo, Modus, Name und Ein/Aus wieder in denselben Slot, solange der leer ist. Nach Neuladen der App nicht mehr möglich.

## 1.10.1 – 2026-12-15

- **Pause bei der Aufnahme**: Neben ● Rec erscheint während einer Aufnahme ⏸. Pausiert nur die Aufnahme, die Musik läuft weiter; ⏺ setzt auf der nächsten Eins wieder ein (Taste blinkt bis dahin, nochmal tippen bricht ab). Alles landet in einer Datei, Zeitanzeige und Länge zählen nur die aufgenommene Zeit.

## 1.10.0 – 2026-12-15

- **Schneiden vor dem Trennen** (braucht Pi-Dienst 1.2.0): Ein geschickter Song bleibt auf dem Pi, im Schnittfenster wählt man mit den Griffen A und B ein Stück, hört es an („▶ ab A“, „▶ bis B“) und lässt nur dieses Stück trennen – beliebig oft aus demselben Song, ohne ihn neu zu schicken; auch am Handy, das nie den ganzen Song lädt
- **Songs auf dem Pi**: Liste unter den Aufträgen, ✂ öffnet das Schnittfenster wieder, 🗑 löscht den Song nach Rückfrage
- Stücke heißen `<Song> m:ss–m:ss`; ihre Spuren stehen mit Art im Archiv und zeigen Titel und Startzeit
- Mit einem älteren Pi-Dienst wird wie bisher der ganze Song getrennt, die App bittet um ein Update
- **Pi-Dienst 1.2.0**: Song-Ablage (`/songs`) mit Lautstärke-Hülle, Hörprobe und Stück als Auftrag; neue Einstellungen `max_song_minuten` (180) und `songs_gb` (5)

## 1.9.0 – 2026-12-15

- **Archiv ordnen**: nach Neueste, Song, Art (Gesang, Drums, Bass …) oder Sternen; die Wahl merkt sich das Gerät
- **Nach Art filtern**: Knöpfe über den Spuren zeigen nur Gesang, Drums, Bass, Gitarre, Klavier, Rest, Atmo oder eigene Samples
- **Sterne**: jede Spur, jedes Set und jede Aufnahme lässt sich mit 1–5 Sternen bewerten; mit dem Pi sehen alle Geräte dieselben Sterne

## 1.8.1 – 2026-12-15

- Vinyl-Rauschen und Leiern laufen nur noch, solange der Beat spielt. Bisher rauschte es nach dem Stoppen und nach jedem Vorhören leise weiter

## 1.8.0 – 2026-12-15

- **Gemeinsame Bibliothek auf dem Pi**: Spuren, Sets, Aufnahmen und eigene Namen liegen gesammelt auf dem Raspberry Pi, alle Geräte zeigen dieselbe Liste. Abgleich im Heimnetz von allein, unterwegs arbeitest du normal weiter
- Das Handy bleibt schlank: Ton kommt erst beim Laden vom Pi. **Auf diesem Gerät behalten** holt ihn dauerhaft, bei einem Set mit allen Spuren
- Archiv zeigt bei jedem Eintrag, wo er liegt; über **⋯** getrennt: **Von diesem Gerät entfernen** und **Auf dem Pi löschen** (mit Rückfrage, Kopien auf anderen Geräten bleiben)
- Fertig getrennte Songs legt der Pi selbst in die Bibliothek, **In die Slots laden** holt sie direkt
- Pi-Dienst 1.1.0: neue Ablage mit eigener Obergrenze (`bibliothek_gb`, Vorgabe 10 GB)
- Set laden: Fehlt eine Spur, steht das jetzt da, statt dass die alte Spur im Slot bleibt

## 1.7.0 – 2026-12-14

- **Spurtrennung auf dem Raspberry Pi**: kleiner Dienst fürs Heimnetz (`pi-stems/`), der Songs mit HTDemucs 6s in Gesang, Drums, Bass, Gitarre, Klavier und Rest trennt. Warteschlange, Fortschritt mit Restzeit, Passwortschutz
- Setup: **Spurtrenner (Pi)** mit Adresse, Schlüssel und „Verbindung testen“
- Samples-Tab: **🧩 An den Pi schicken** (auch am Handy), Auftragsliste, **⤓ Ins Archiv holen** und **🗑 Auf dem Pi löschen**
- Trennung im Browser ist nur noch Notlösung ohne Pi: läuft mit WebAssembly statt WebGPU im Hintergrund, die App bleibt bedienbar, „Abbrechen“ wirkt sofort und der Arbeitsspeicher wird danach wieder frei
- Getrennte Spuren in den Slots stehen mit erkanntem Tempo im Archiv statt mit 0 BPM
- Fehler behoben: ausgeblendete Knöpfe und Leisten im Samples-Tab waren trotzdem sichtbar

## 1.5.0 – 2026-12-14

- **Spurtrennung am PC in 6 Spuren** (Gesang, Drums, Bass, Gitarre, Klavier, Rest): Samples-Tab „🧩 Song in 6 Spuren trennen“, nur in Browsern mit WebGPU. Modell HTDemucs 6s (Meta, MIT) als ONNX von StemSplit (`StemSplitio/htdemucs-6s-onnx`, fp16-Gewichte, ca. 136 MB), einmalig geladen und im Browser gespeichert; läuft mit onnxruntime-web
- Ergebnisse landen im Archiv, freie Slots werden gekoppelt befüllt; fast leere Spuren werden weggelassen
- Service Worker cacht nur noch eigene Dateien und die ONNX-Laufzeit

## 1.4.1 – 2026-12-14

- Plattenstopp: kurz tippen = Platte bleibt stehen, nochmal tippen = Einsatz auf der nächsten Eins (halten wie bisher)
- FX-Tab: **Shot** – spielt den Ausschnitt eines Sample-Slots einmal ab, an Plattenstopp, Radio und Filter vorbei (z. B. Ansage, während die Platte steht)

## 1.4.0 – 2026-12-14

- Pad **Regen** heißt jetzt **Atmo**; Auswahl im Mixer: nachgebaute **Isan-Nacht** (Grillen, Baumgrille, Frösche, seltener Gecko), Regen oder **eigene Aufnahmen** (＋ laden)
- Geladene Atmos: lange MP3s werden speicherschonend ausschnittweise gelesen, auf 2 Minuten gekürzt, mit weichem Loop-Übergang und auf gleiche Lautstärke gebracht; im Archiv gespeichert (nicht im Repo)
- Fehler behoben: Regen war seit dem weichen Ein-/Ausblenden stumm

## 1.3.0 – 2026-12-14

- XY-Feld: unten/oben steuert jetzt **Radio** stufenlos (statt Echo), mit gemessenem Pegelausgleich
- Echo hat einen eigenen Regler im FX-Tab

## 1.2.2 – 2026-12-14

- Vorhören: laufendes Sample zeigt „■ Stopp“, gelbe Linie läuft in der Wellenform mit; immer nur eins gleichzeitig, auch gegenüber ▶ im Archiv

## 1.2.1 – 2026-12-14

- Radio wechselt auf dem nächsten Schlag und gleitet über ca. einen halben Schlag; kurz tippen = bleibt an, nochmal tippen = aus; halten wie bisher

## 1.2.0 – 2026-12-14

- Sample-Länge frei **1–32 Takte** (− / +), auch ungerade; Hinweis bei ungeraden Längen
- **Durchlaufen**: Sample spielt vom Startpunkt bis zum Dateiende, beim Einschalten ab dem nächsten Takt von vorn; gekoppelte Spuren bleiben synchron
- Schneide-Editor: Längen bis 32 Takte
- Dehnen („Tonhöhe halten“) in Häppchen, damit lange Ausschnitte nicht ruckeln

## 1.1.0 – 2026-12-14

- Synth-Stimme „aaa/ooo“ ersetzt: Die erkannte **Gesangsmelodie spielt ein Instrument** (Khaen, Saw, Wot, Ranat, Vibraphon, Synth, Phin)
- Melodie wird geglättet und wahlweise auf die Tonleiter eingerastet
- Einsatz: **mitspielen** oder **antworten** (1 Takt später)
- Optionale **2. Stimme** (Terz oder Quinte drunter)
- **↧ als Muster**: Gesangsmelodie als Noten in die Melodie-Spur der aktuellen Szene übernehmen

## 1.0.2 – 2026-12-14

- Halte-Effekt **Radio** ersetzt Gate 1/16: solange gedrückt, klingt alles wie aus einem alten Radio oder Telefon

## 1.0.1 – 2026-12-14

- Bandstopp ersetzt durch **Plattenstopp**: halten = Teller bremst (Tonhöhe fällt, Klang wird dumpfer), loslassen = schneller Anlauf auf dem Schlag, kurz tippen = Stopp und Einsatz auf der nächsten Eins

## 1.0.0 – 2026-12-14

Erste versionierte Fassung. Enthält alles bis hierher, unter anderem:

- **Gerüst:** 16 Akkordfolgen (u. a. Bordun, Lam/Luk Thung, ii–V–I), wählbar oder gewürfelt; Szene würfeln nach Lofi-Regeln mit 🔒 pro Spur und „Original“
- **Klänge:** Bass (Rund, Sub, Kontrabass, 808, Moog), Melodie (Phin, Wot, Saw, Ranat, Khaen, Vibraphon, Synth), Akkord (Khaen, Rhodes, Wurli, Filz-Piano, Pad, Jazz-Gitarre, Orgel), Drum-Varianten im Lofi-Stil, Ein-Tipp-Stil Lofi-Hip-Hop
- **Mixer:** Lautstärke, Kneten (weich ↔ rau), Länge (kurz ↔ lang mit Raum), Tonlage (±1 Oktave)
- **Tempo:** Halftime, Tempo-Fahrt über 2/4/8 Takte, Plattenspeed, Tonhöhe halten beim Anpassen von Samples (WSOLA)
- **Samples:** Laden von Spuren, Schneide-Editor, Chops, Resample auf Slot, Drum-Kit aus Song
- **FX:** XY-Feld mit Zurückgleiten, Gate, Echo-Wurf, Bandstopp mit Anlauf, Crunch, Pumpen, Wärme
- **Archiv:** Sets, Spuren und Samples (Probehören, Umbenennen, WAV-Export), Aufnahmen (MP3 oder Original)
- Rückgängig (50 Schritte), Regen mit weichem Ein-/Ausblenden
