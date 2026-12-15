# Lofi Gecko 🦎

**Mor-Lam-Lofi** – eine Pad-Groovebox im Browser: Lofi-Beats mit Klängen aus dem Isan (Khaen, Phin, klagende Mor-Lam-Stimmen), gebaut für das Handy und ein USB-Makropad mit 8 Tasten und Drehregler.

**App:** https://varda868.github.io/lofi-gecko/ – im Browser öffnen und „Zum Startbildschirm hinzufügen“. Läuft danach auch offline.

## Was sie kann
- 10 Spuren (Kick, Snare, Hi-Hat, Sängerin, Bass, Khaen-Akkord, Phin, Sänger, Vinyl, Regen), 4 Szenen mit weichen Übergängen
- Pads: Tippen = an/aus zum nächsten Takt, Halten = sofort, solange gedrückt
- Mixer (Solo, Lautstärke), FX mit XY-Feld (Filter/Echo), Gate, Echo-Wurf, Bandstopp
- Samples: eigene Spuren (z. B. aus einem Stem-Trenner) laden, als Loop im Takt, Tempo- und Tonart-Erkennung, „Begleitung anpassen“
- Drum-Kit aus echten Schlägen des Songs, Synth-Stimme (aaa/ooo) aus der Gesangsmelodie
- Spurtrennung: Songs auf einem Raspberry Pi im Heimnetz in 6 Spuren trennen (Dienst und Anleitung in [`pi-stems/`](pi-stems/)), am PC als Notlösung auch im Browser
- Vocal-Chops als Phrasen (½–2 Takte), tiefer stimmbar, mit Muster-Loop
- Song-Modus (Performance aufnehmen und abspielen), Audio-Aufnahme
- Archiv: geladene Spuren, Sets (kompletter Zustand) und Aufnahmen bleiben dauerhaft im Gerät (IndexedDB)
- Archiv ordnen nach Neueste, Song, Art oder Sternen, nach Art filtern, 1–5 Sterne für jeden Eintrag
- Schneiden vor dem Trennen: Song einmal auf den Pi schicken, Stücke mit Griffen A/B wählen, anhören und einzeln trennen lassen (auch am Handy)
- Gemeinsame Bibliothek: mit einem Raspberry Pi im Heimnetz sehen PC und Handy dasselbe Archiv, Ton wird erst bei Bedarf geholt

Alle Klänge sind synthetisch erzeugt (Web Audio API), es sind keine fremden Samples enthalten. Geladene Dateien bleiben im eigenen Browser und, falls eingerichtet, auf dem eigenen Pi.

Teil eines größeren Plans: dieselbe Groovebox später auf einem ESP32 (CYD 5" + ESP32-S3) in der Hosentasche.


## Fremdcode

`lame.min.js` ist [lamejs](https://github.com/zhuker/lamejs) (Commit 582bbba), eine JavaScript-Portierung von LAME (lame.sourceforge.net), unverändert eingebunden unter der LGPL – siehe `LICENSE-lamejs`. Wird nur für den MP3-Export geladen.

- Spurtrennung: HTDemucs 6s von Meta (MIT), ONNX-Export von StemSplit (`StemSplitio/htdemucs-6s-onnx`, MIT), ausgeführt mit ONNX Runtime (MIT) auf dem Pi oder mit onnxruntime-web (MIT) im Browser. Das Modell wird von Hugging Face geladen und ist nicht Teil dieses Repos.
