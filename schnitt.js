// Lofi Gecko – Rechenlogik der Schnittansicht: Stücke aus einem Song auf dem Pi wählen (Gegenstück: pi-stems/lofi_stems/songs.py)
// Zeiten in Sekunden. A und B sind die Griffe, v0–v1 der sichtbare Ausschnitt.
const ABSTAND = 0.1, KLEINSTE = 2, KUERZESTES = 1;
const zahl = x => typeof x === 'number' && Number.isFinite(x);
const klemmen = (x, a, b) => Math.min(b, Math.max(a, x));

// m:ss, abgerundet – dieselbe Regel wie zeit_text auf dem Pi, damit Anzeige und Auftragsname übereinstimmen
export function mmss(s) { const t = Math.floor(s); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`; }

// dauer: Länge des Songs, maxStueck: längstes Stück, das der Pi trennt (max_minuten · 60)
export function ansicht(dauer, maxStueck) {
  return {
    dauer, maxStueck, v0: 0, v1: dauer, A: 0, B: Math.min(dauer, 30),
    // faktor < 1 vergrößert; die Stelle `um` bleibt an derselben Stelle im Bild
    zoom(faktor, um) {
      if (!zahl(faktor) || faktor <= 0 || !zahl(um)) return;
      const alt = this.v1 - this.v0, breite = klemmen(alt * faktor, Math.min(KLEINSTE, dauer), dauer);
      const anteil = klemmen((um - this.v0) / alt, 0, 1);
      this.v0 = klemmen(um - anteil * breite, 0, dauer - breite); this.v1 = this.v0 + breite;
    },
    // Griff auf eine Zeit setzen; A bleibt mindestens 0,1 s vor B, statt dass die Griffe tauschen
    setzen(griff, t) {
      if (!zahl(t)) return;
      if (griff === 'A') this.A = klemmen(t, 0, Math.max(0, this.B - ABSTAND));
      else if (griff === 'B') this.B = klemmen(t, Math.min(dauer, this.A + ABSTAND), dauer);
    },
    // Feinschritt eines Griffs, oder mit 'ansicht' den sichtbaren Ausschnitt verschieben
    schieben(griff, delta) {
      if (!zahl(delta)) return;
      if (griff === 'ansicht') { const breite = this.v1 - this.v0; this.v0 = klemmen(this.v0 + delta, 0, dauer - breite); this.v1 = this.v0 + breite; }
      else this.setzen(griff, this[griff] + delta);
    },
    zuX(t, breite) { return (t - this.v0) / (this.v1 - this.v0) * breite; },
    zuT(x, breite) { return this.v0 + x / breite * (this.v1 - this.v0); },
    // null = darf getrennt werden, sonst der Grund für die gesperrte Taste (gleiche Worte wie auf dem Pi)
    pruefen() {
      if (!zahl(this.A) || !zahl(this.B) || !(0 <= this.A && this.A < this.B && this.B <= dauer)) return 'Stück liegt nicht im Song';
      if (this.B - this.A < KUERZESTES) return 'Stück ist kürzer als 1 Sekunde';
      if (this.B - this.A > maxStueck) return `Stück ist länger als ${maxStueck / 60} Minuten`;
      return null;
    },
  };
}
