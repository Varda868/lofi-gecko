// node --test tests/archiv.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ARTEN, artVon, songVon, ordnen, sterneNeu } from '../archiv.js';

const f = (file, extra = {}) => ({ id: file, file, name: file, created: 0, ...extra });

test('Art kommt aus dem Dateinamen, nicht aus dem Anzeigenamen', () => {
  assert.equal(artVon(f('Lied A_vocals', { label: 'Mein Gesang_drums' })), 'vocals');
  assert.equal(artVon(f('ลาก่อน 12:30–14:05_piano')), 'piano');
  assert.equal(artVon(f('atmo Regen', { atmo: true })), 'atmo');
  assert.equal(artVon({ id: 's1', name: 'Set 3' }), 'eigene');
  assert.equal(artVon(f('a_vocals_live')), 'eigene');
});

test('Song ist der Teil vor der Endung', () => {
  assert.equal(songVon(f('Lied A_vocals')), 'Lied A');
  assert.equal(songVon(f('Mein Sample')), 'Mein Sample');
  assert.equal(songVon({ id: 't', name: 'Aufnahme 1' }), 'Aufnahme 1');
});

test('Ordnen nach Song hält die Spuren eines Songs zusammen, Gesang zuerst', () => {
  const l = [f('B_drums', { created: 3 }), f('A_drums', { created: 2 }), f('B_vocals', { created: 1 }), f('A_vocals', { created: 4 })];
  assert.deepEqual(ordnen(l, { nach: 'song', art: 'alle' }).map(x => x.id), ['A_vocals', 'A_drums', 'B_vocals', 'B_drums']);
});

test('Neueste, Art, Sterne und Filter', () => {
  const l = [f('X_bass', { created: 1, sterne: 5 }), f('Y_vocals', { created: 3 }), f('Z_bass', { created: 2, sterne: 2 })];
  assert.deepEqual(ordnen(l, { nach: 'neu', art: 'alle' }).map(x => x.id), ['Y_vocals', 'Z_bass', 'X_bass']);
  assert.deepEqual(ordnen(l, { nach: 'sterne', art: 'alle' }).map(x => x.id), ['X_bass', 'Z_bass', 'Y_vocals']);
  assert.deepEqual(ordnen(l, { nach: 'art', art: 'alle' }).map(x => x.id), ['Y_vocals', 'Z_bass', 'X_bass']);
  assert.deepEqual(ordnen(l, { nach: 'neu', art: 'bass' }).map(x => x.id), ['Z_bass', 'X_bass']);
  assert.equal(l[0].id, 'X_bass');   // Eingabe bleibt unverändert
});

test('Gleicher Zeitpunkt: feste Reihenfolge über die Kennung', () => {
  const l = [f('b', { created: 1 }), f('a', { created: 1 })];
  assert.deepEqual(ordnen(l, { nach: 'neu', art: 'alle' }).map(x => x.id), ['a', 'b']);
});

test('Sterne: tippen setzt, nochmal den höchsten tippen nimmt sie weg', () => {
  assert.equal(sterneNeu(0, 3), 3); assert.equal(sterneNeu(3, 5), 5); assert.equal(sterneNeu(3, 3), 0); assert.equal(sterneNeu(undefined, 1), 1);
});

test('Arten mit den deutschen Namen, „Alle“ zuerst', () => {
  assert.deepEqual(ARTEN.map(a => a[1]), ['Alle', 'Gesang', 'Drums', 'Bass', 'Gitarre', 'Klavier', 'Rest', 'Atmo', 'Eigene']);
});

test('Aufnahmen ohne „created“: die Zeit kommt aus der Kennung, die Objekte bleiben dieselben', () => {
  const alt = { id: 'take-1000', name: 'alt' }, neu = { id: 'take-2000', name: 'neu', sterne: 1 }, zeit = t => +t.id.slice(5);
  const r = ordnen([alt, neu], { nach: 'neu', art: 'alle' }, zeit);
  assert.deepEqual(r.map(x => x.name), ['neu', 'alt']); assert.equal(r[0], neu);
  assert.deepEqual(ordnen([neu, alt], { nach: 'sterne', art: 'alle' }, zeit).map(x => x.name), ['neu', 'alt']);
});
