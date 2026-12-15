// Archiv: Art und Song eines Eintrags erkennen, Listen ordnen, Sterne umschalten.
// Reine Funktionen ohne Seite und Speicher, geprüft mit node --test tests/archiv.test.mjs

export const ARTEN = [['alle', 'Alle'], ['vocals', 'Gesang'], ['drums', 'Drums'], ['bass', 'Bass'], ['guitar', 'Gitarre'],
  ['piano', 'Klavier'], ['other', 'Rest'], ['atmo', 'Atmo'], ['eigene', 'Eigene']];

// Reihenfolge beim Ordnen, wie die Spuren nach dem Trennen kommen (STEM_ORDER in index.html)
const FOLGE = ['vocals', 'drums', 'bass', 'other', 'guitar', 'piano', 'atmo', 'eigene'];
const ENDUNG = /_(vocals|drums|bass|guitar|piano|other)$/;
const datei = e => String(e.file ?? e.name ?? '');
const vergleich = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

// Art kommt aus dem Dateinamen, damit ein Umbenennen sie nicht verändert
export function artVon(e) {
  if (e.atmo) return 'atmo';
  const m = datei(e).match(ENDUNG);
  return m ? m[1] : 'eigene';
}

export function songVon(e) {
  const d = datei(e), m = d.match(ENDUNG);
  return m ? d.slice(0, m.index) : String(e.name ?? e.file ?? '');
}

const nachArt = (a, b) => FOLGE.indexOf(artVon(a)) - FOLGE.indexOf(artVon(b));
const vorZeit = e => e.created || 0;

// Neue Liste: erst nach Art filtern, dann ordnen. Die Eingabe bleibt unverändert, die Einträge sind dieselben Objekte.
// `zeit` liefert den Zeitpunkt eines Eintrags (Aufnahmen tragen ihn nur in der Kennung).
export function ordnen(liste, { nach = 'neu', art = 'alle' } = {}, zeit = vorZeit) {
  const neueste = (a, b) => zeit(b) - zeit(a) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const regel = {
    song: (a, b) => vergleich.compare(songVon(a), songVon(b)) || nachArt(a, b) || neueste(a, b),
    art: (a, b) => nachArt(a, b) || neueste(a, b),
    sterne: (a, b) => (b.sterne || 0) - (a.sterne || 0) || neueste(a, b),
  }[nach] || neueste;
  return liste.filter(e => art === 'alle' || artVon(e) === art).sort(regel);
}

// Antippen setzt die Sterne; den aktuell höchsten noch einmal antippen nimmt sie weg
export function sterneNeu(alt, getippt) { return (alt || 0) === getippt ? 0 : getippt; }
