import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bibliothek } from '../bib.js';

// Pi im Arbeitsspeicher, mit denselben Regeln wie pi-stems/lofi_stems/bibliothek.py
function falscherPi(kennung = 'bib-1') {
  const alle = new Map(), toene = new Map(), p = { kennung, rev: 0, rufe: [], aus: false, voll: false, alle, toene };
  const netz = () => { if (p.aus) throw Object.assign(new Error('Pi nicht erreichbar'), { ohneNetz: true }); };
  const ab = e => { e.rev = ++p.rev; alle.set(e.art + '/' + e.id, e); return structuredClone(e); };
  p.bibliothek = async (seit, bib) => {
    netz(); const alles = !seit || bib !== p.kennung || seit > p.rev;
    return { bib: p.kennung, rev: p.rev, alles, eintraege: structuredClone([...alle.values()].filter(e => alles || e.rev > seit).sort((a, b) => a.rev - b.rev)) };
  };
  p.eintragen = async (art, id, geaendert, meta) => {
    netz(); p.rufe.push(`eintragen ${id}`); const alt = alle.get(art + '/' + id);
    if (alt && geaendert <= alt.geaendert) return structuredClone(alt);
    return ab({ art, id, geaendert, meta: structuredClone(meta), ton: alt ? alt.ton : null, geloescht: false });
  };
  p.tonSenden = async (art, id, daten) => {
    netz(); p.rufe.push(`ton ${id}`); if (p.voll) throw new Error('Bibliothek auf dem Pi ist voll');
    const e = alle.get(art + '/' + id); if (!e || e.geloescht) throw new Error('Das gibt es hier nicht');
    toene.set(art + '/' + id, daten); return ab({ ...e, ton: daten.byteLength ?? daten.size });
  };
  p.bibLoeschen = async (art, id) => {
    netz(); const e = alle.get(art + '/' + id); toene.delete(art + '/' + id);
    return ab({ ...e, geaendert: Math.max(p.uhr ?? 5000, e.geaendert), meta: {}, ton: null, geloescht: true });
  };
  return p;
}

function geraet(pi, uhr = { t: 1000 }) {
  const daten = { files: new Map(), sets: new Map(), takes: new Map() }, toene = new Map(); let gemerkt = null;
  const lokal = {
    alle: async art => structuredClone([...daten[art].values()]), holen: async (art, id) => structuredClone(daten[art].get(id)),
    sichern: async (art, o) => { daten[art].set(o.id, structuredClone(o)); }, ton: async (art, id) => toene.get(id) ?? null,
  };
  const merk = { lesen: async () => structuredClone(gemerkt), schreiben: async s => { gemerkt = structuredClone(s); } };
  const g = { daten, toene, uhr, darf: true, neu: () => { g.bib = bibliothek({ pi, lokal, merk, darf: () => g.darf, jetzt: () => uhr.t }); return g.bib.laden(); } };
  g.spur = (id, mehr = {}) => { daten.files.set(id, { id, name: id, file: id, dur: 1, bpm: 85, size: 4, created: 500, ...mehr }); toene.set(id, new Uint8Array([1, 2, 3, 4]).buffer); };
  g.bib = bibliothek({ pi, lokal, merk, darf: () => g.darf, jetzt: () => uhr.t });
  return g;
}

test('eine Spur kommt samt Ton auf den Pi und erscheint auf dem zweiten Gerät', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi);
  a.spur('f-1', { label: 'Gesang' }); await a.bib.abgleich(); await b.bib.abgleich();
  assert.equal(pi.toene.get('files/f-1').byteLength, 4);
  assert.equal(b.bib.eintrag('files', 'f-1').meta.label, 'Gesang');
  assert.equal(b.daten.files.size, 0);                       // Ton erst bei Bedarf
  assert.deepEqual(b.bib.nurPi('files', new Set()).map(o => [o.id, o.label, o.bpm]), [['f-1', 'Gesang', 85]]);
});

test('ein zweiter Abgleich ohne Änderung schickt nichts', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); a.daten.sets.set('set-1', { id: 'set-1', name: 'x', created: 7 });
  await a.bib.abgleich(); pi.rufe.length = 0; await a.bib.abgleich(); await a.neu(); await a.bib.abgleich();
  assert.deepEqual(pi.rufe, []);
});

test('Umbenennen wandert zum anderen Gerät, der neuere Name gewinnt', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); b.spur('f-1');
  await a.bib.abgleich(); await b.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { label: 'alt' });
  b.uhr.t = 3000; await b.bib.aendern('files', 'f-1', { label: 'neu' });
  await b.bib.abgleich(); await a.bib.abgleich(); await b.bib.abgleich();
  assert.equal(a.daten.files.get('f-1').label, 'neu'); assert.equal(b.daten.files.get('f-1').label, 'neu');
});

test('ein Name aus der Zeit vor der Bibliothek geht nicht verloren', async () => {
  const pi = falscherPi(), handy = geraet(pi), pc = geraet(pi);
  handy.spur('f-1', { label: 'Mein Name', created: 100 }); pc.spur('f-1', { created: 900 });   // PC hat sie später geladen, ohne Namen
  await pc.bib.abgleich(); await handy.bib.abgleich(); await pc.bib.abgleich();
  assert.equal(pc.daten.files.get('f-1').label, 'Mein Name');
});

test('nur auf dem Pi liegende Spur lässt sich umbenennen', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich();
  await b.bib.aendern('files', 'f-1', { label: 'vom PC' });
  assert.equal(b.bib.eintrag('files', 'f-1').meta.label, 'vom PC'); assert.equal(b.daten.files.size, 0);
  await a.bib.abgleich(); assert.equal(a.daten.files.get('f-1').label, 'vom PC');
});

test('auf dem Pi gelöscht: das andere Gerät behält seine Kopie und schickt sie nicht wieder hoch', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); b.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich();
  await a.bib.loeschen('files', 'f-1'); await b.bib.abgleich(); await a.bib.abgleich();
  assert.ok(b.daten.files.has('f-1') && a.daten.files.has('f-1')); assert.equal(pi.toene.size, 0);
  assert.equal(b.bib.ort('files', 'f-1', true), 'geloescht'); assert.deepEqual(b.bib.nurPi('files', new Set()), []);
  b.uhr.t = 9000; await b.bib.aendern('files', 'f-1', { label: 'nur hier' }); await b.bib.abgleich();   // Umbenennen holt sie nicht zurück
  assert.equal(pi.toene.size, 0); assert.equal(b.daten.files.get('f-1').label, 'nur hier');
});

test('gelöschte Spur auf Wunsch wieder auf den Pi legen, auch wenn die Uhr nachgeht', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1', { label: 'x' }); await a.bib.abgleich(); pi.uhr = 90000; await a.bib.loeschen('files', 'f-1');
  await a.bib.wiederherstellen('files', 'f-1');
  assert.equal(a.bib.ort('files', 'f-1', true), 'beide'); assert.equal(pi.toene.size, 1); assert.equal(pi.alle.get('files/f-1').meta.label, 'x');
});

test('vom Gerät entfernt bleibt auf dem Pi', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); a.daten.files.delete('f-1'); a.toene.delete('f-1'); await a.bib.abgleich();
  assert.equal(a.bib.ort('files', 'f-1', false), 'pi'); assert.equal(pi.toene.size, 1);
});

test('Ort einer Spur', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1');
  assert.equal(a.bib.ort('files', 'f-1', true), 'hier');
  await a.bib.abgleich(); assert.equal(a.bib.ort('files', 'f-1', true), 'beide');
  pi.alle.get('files/f-1').ton = null; pi.alle.get('files/f-1').rev = ++pi.rev; a.darf = false; await a.bib.abgleich();
  assert.equal(a.bib.ort('files', 'f-1', true), 'hier');     // ohne Ton zählt der Pi nicht als Kopie
});

test('Pi aus: nichts geht verloren, der Rest wird nachgeholt', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); pi.aus = true;
  await assert.rejects(a.bib.abgleich(), e => e.ohneNetz); await a.neu();
  pi.aus = false; await a.bib.abgleich(); assert.equal(pi.toene.size, 1);
});

test('abgebrochen zwischen Angaben und Ton: beim nächsten Mal folgt der Ton', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); pi.voll = true;
  await assert.rejects(a.bib.abgleich(), /voll/); pi.voll = false; pi.rufe.length = 0;
  await a.bib.abgleich(); assert.deepEqual(pi.rufe, ['ton f-1']);
});

test('während der Musik wird kein Ton hochgeladen', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); a.spur('f-2'); a.darf = false;
  assert.equal((await a.bib.abgleich()).offen, 2); assert.equal(pi.toene.size, 0); assert.equal(pi.alle.size, 2);
  a.darf = true; assert.equal((await a.bib.abgleich()).offen, 0); assert.equal(pi.toene.size, 2);
});

test('neue Karte im Pi: alles, was noch auf Geräten liegt, kommt zurück', async () => {
  const alt = falscherPi(), a = geraet(alt); a.spur('f-1'); await a.bib.abgleich();
  const neu = falscherPi('bib-2'); Object.assign(alt, neu, { alle: neu.alle }); for (const k of ['bibliothek', 'eintragen', 'tonSenden', 'bibLoeschen']) alt[k] = neu[k];
  await a.bib.abgleich(); assert.equal(neu.toene.size, 1);
});

test('gleichzeitige Aufrufe laufen nacheinander und doppeln nichts', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1');
  await Promise.all([a.bib.abgleich(), a.bib.abgleich(), a.bib.abgleich()]);
  assert.deepEqual(pi.rufe, ['eintragen f-1', 'ton f-1']);
});

test('was während des Abgleichs dazukommt, wird noch mitgenommen', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); const senden = pi.tonSenden; let einmal = true;
  pi.tonSenden = async (...x) => { if (einmal) { einmal = false; a.spur('f-2'); a.bib.abgleich(); } return senden(...x); };
  await a.bib.abgleich(); assert.equal(pi.toene.size, 2);
});

test('Sets brauchen keinen Ton und kommen vollständig an', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi), set = { id: 'set-1', name: 'Abend', created: 7, slots: [{ fileId: 'f-1' }, null] };
  a.daten.sets.set('set-1', set); await a.bib.abgleich(); await b.bib.abgleich();
  assert.deepEqual(b.bib.nurPi('sets', new Set()), [set]); assert.equal(a.bib.ort('sets', 'set-1', true), 'beide');
});

test('Aufnahmen: der Ton selbst steckt nicht in den Angaben', async () => {
  const pi = falscherPi(), a = geraet(pi), blob = new Blob([new Uint8Array(9)]);
  a.daten.takes.set('take-77', { id: 'take-77', blob: 'B', url: 'blob:x', ext: 'webm', bpm: 85, dur: 3, name: 'Lofi' }); a.toene.set('take-77', blob);
  await a.bib.abgleich(); assert.deepEqual(pi.alle.get('takes/take-77').meta, { ext: 'webm', bpm: 85, dur: 3, name: 'Lofi' }); assert.equal(pi.alle.get('takes/take-77').ton, 9);
});

test('dieselbe Datei neu geladen: übernimmt den Namen vom Pi; nach dem Löschen gilt sie als neu', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.aendern('files', 'f-1', { label: 'Schön' }); await a.bib.abgleich(); await b.bib.abgleich();
  const neu = { id: 'f-1', name: 'f-1', file: 'f-1', dur: 1, bpm: 90, size: 4, created: 8000 };
  assert.equal(b.bib.neu('files', neu).label, 'Schön'); assert.deepEqual(b.bib.neu('files', { ...neu, id: 'f-9' }), { ...neu, id: 'f-9' });
  await b.bib.loeschen('files', 'f-1'); b.spur('f-1'); b.daten.files.set('f-1', b.bib.neu('files', neu)); await b.bib.abgleich();
  assert.equal(b.bib.ort('files', 'f-1', true), 'beide');
});

test('eine einzelne abgelehnte Aufnahme hält den Rest nicht auf', async () => {
  const pi = falscherPi(), a = geraet(pi); a.spur('f-1'); a.spur('f-2'); const senden = pi.tonSenden;
  pi.tonSenden = async (art, id, d) => { if (id === 'f-1') throw Object.assign(new Error('zu groß'), { status: 413 }); return senden(art, id, d); };
  await assert.rejects(a.bib.abgleich(), /zu groß/); assert.ok(pi.toene.has('files/f-2'));
});

test('nachsehen fragt nur, schickt nichts und merkt, dass der Pi die Kopie nicht mehr hat', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich(); await b.bib.loeschen('files', 'f-1');
  a.spur('f-2'); pi.rufe.length = 0; assert.equal(a.bib.ort('files', 'f-1', true), 'beide');
  await a.bib.nachsehen(); assert.equal(a.bib.ort('files', 'f-1', true), 'geloescht'); assert.deepEqual(pi.rufe, []);
  await a.bib.abgleich(); assert.equal(a.bib.ort('files', 'f-2', true), 'beide');
});

test('Sterne wandern über den Pi zum zweiten Gerät, der Name bleibt', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { sterne: 4 }); await a.bib.abgleich(); await b.bib.abgleich();
  assert.equal(pi.alle.get('files/f-1').meta.sterne, 4); assert.equal(pi.alle.get('files/f-1').meta.name, 'f-1');
  assert.equal(b.bib.eintrag('files', 'f-1').meta.sterne, 4);
  assert.deepEqual(b.bib.nurPi('files', new Set()).map(o => [o.id, o.sterne]), [['f-1', 4]]);
});

test('Sterne an einer Spur, die nur auf dem Pi liegt, kommen beim anderen Gerät an', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich();
  b.uhr.t = 2000; await b.bib.aendern('files', 'f-1', { sterne: 2 });
  await a.bib.abgleich(); assert.equal(a.daten.files.get('f-1').sterne, 2); assert.equal(b.daten.files.size, 0);
});

test('Umbenennen auf einem Gerät ohne Sterne-Anzeige lässt die Sterne stehen', async () => {
  const pi = falscherPi(), a = geraet(pi), alt = geraet(pi); a.spur('f-1'); alt.spur('f-1');
  await a.bib.abgleich(); await alt.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { sterne: 5 }); await a.bib.abgleich(); await alt.bib.abgleich();
  alt.uhr.t = 3000; await alt.bib.aendern('files', 'f-1', { label: 'Neu' }); await alt.bib.abgleich(); await a.bib.abgleich();
  assert.equal(a.daten.files.get('f-1').label, 'Neu'); assert.equal(a.daten.files.get('f-1').sterne, 5);
  assert.equal(pi.alle.get('files/f-1').meta.sterne, 5);
});

test('gleichzeitig: Sterne auf einem Gerät, Umbenennen auf dem anderen – beides bleibt überall', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); b.spur('f-1');
  await a.bib.abgleich(); await b.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { sterne: 5 }); await a.bib.abgleich();
  b.uhr.t = 3000; await b.bib.aendern('files', 'f-1', { label: 'Neu' });   // B hat vorher nicht abgeglichen
  await b.bib.abgleich(); await a.bib.abgleich(); await b.bib.abgleich();
  for (const [wer, g] of [['A', a], ['B', b]]) assert.deepEqual([g.daten.files.get('f-1').label, g.daten.files.get('f-1').sterne], ['Neu', 5], wer);
  assert.deepEqual([pi.alle.get('files/f-1').meta.label, pi.alle.get('files/f-1').meta.sterne], ['Neu', 5]);
});

test('gleichzeitig: ein Stern-Tipp macht eine Umbenennung auf dem anderen Gerät nicht rückgängig', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1', { label: 'Alt' }); b.spur('f-1', { label: 'Alt' });
  await a.bib.abgleich(); await b.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { label: 'Neu' }); await a.bib.abgleich();
  b.uhr.t = 3000; await b.bib.aendern('files', 'f-1', { sterne: 2 });
  await b.bib.abgleich(); await a.bib.abgleich(); await b.bib.abgleich();
  for (const [wer, g] of [['A', a], ['B', b]]) assert.deepEqual([g.daten.files.get('f-1').label, g.daten.files.get('f-1').sterne], ['Neu', 2], wer);
});

test('gleichzeitig: Gerät ohne eigene Kopie vergibt Sterne mit altem Verzeichnis – die Umbenennung geht nicht verloren', async () => {
  const pi = falscherPi(), a = geraet(pi), b = geraet(pi); a.spur('f-1'); await a.bib.abgleich(); await b.bib.abgleich();
  a.uhr.t = 2000; await a.bib.aendern('files', 'f-1', { label: 'Neu' }); await a.bib.abgleich();
  b.uhr.t = 3000; await b.bib.aendern('files', 'f-1', { sterne: 4 });   // B kennt den neuen Namen noch nicht
  await a.bib.abgleich(); await b.bib.abgleich();
  assert.deepEqual([a.daten.files.get('f-1').label, a.daten.files.get('f-1').sterne], ['Neu', 4]);
  assert.deepEqual([b.bib.eintrag('files', 'f-1').meta.label, b.bib.eintrag('files', 'f-1').meta.sterne], ['Neu', 4]);
});
