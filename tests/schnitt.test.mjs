// node --test tests/schnitt.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { ansicht, mmss } from '../schnitt.js';

const nah = (a, b, d = 1e-9) => assert.ok(Math.abs(a - b) <= d, `${a} ≠ ${b}`);

test('Start: ganzer Song zu sehen, A am Anfang, B nach 30 s', () => {
  const a = ansicht(600, 900);
  assert.deepEqual([a.v0, a.v1, a.A, a.B], [0, 600, 0, 30]);
  const kurz = ansicht(12.5, 900);
  assert.deepEqual([kurz.v1, kurz.A, kurz.B], [12.5, 0, 12.5]);
});

test('A bleibt vor B: kein Tauschen, mindestens 0,1 s Abstand', () => {
  const a = ansicht(600, 900);
  a.setzen('A', 50); nah(a.A, 29.9); assert.equal(a.B, 30);
  a.setzen('B', 10); nah(a.B, 30); nah(a.A, 29.9, 1e-9);
  a.setzen('A', 5); a.setzen('B', 1); nah(a.B, 5.1);
});

test('Griffe bleiben im Song, Unsinn wird ignoriert', () => {
  const a = ansicht(100, 900);
  a.setzen('A', -5); assert.equal(a.A, 0);
  a.setzen('B', 500); assert.equal(a.B, 100);
  a.setzen('A', NaN); assert.equal(a.A, 0); a.setzen('B', Infinity); assert.equal(a.B, 100); a.setzen('B', '7'); assert.equal(a.B, 100);
  a.setzen('X', 3); assert.deepEqual([a.A, a.B], [0, 100]);
});

test('Feinschritt verschiebt einen Griff', () => {
  const a = ansicht(100, 900); a.setzen('A', 10); a.setzen('B', 20);
  a.schieben('A', 0.1); nah(a.A, 10.1); a.schieben('B', -0.1); nah(a.B, 19.9);
});

test('Zoom halbiert um eine Stelle, die Stelle bleibt unter dem Finger', () => {
  const a = ansicht(600, 900), x = a.zuX(100, 800);
  a.zoom(0.5, 100);
  nah(a.v1 - a.v0, 300); nah(a.zuX(100, 800), x); assert.ok(a.v0 >= 0 && a.v1 <= 600);
  a.zoom(0.5, 590); assert.ok(a.v0 >= 0 && a.v1 <= 600); nah(a.v1 - a.v0, 150);
  for (let i = 0; i < 20; i++) a.zoom(0.5, 300);
  nah(a.v1 - a.v0, 2);                            // kleinste Ansicht 2 s
  for (let i = 0; i < 20; i++) a.zoom(3, 0);
  assert.deepEqual([a.v0, a.v1], [0, 600]);        // nie mehr als der ganze Song
});

test('Ansicht verschieben bleibt im Song', () => {
  const a = ansicht(600, 900); a.zoom(0.1, 300);
  const breite = a.v1 - a.v0;
  a.schieben('ansicht', -1000); assert.equal(a.v0, 0); nah(a.v1, breite);
  a.schieben('ansicht', 1e6); assert.equal(a.v1, 600); nah(a.v0, 600 - breite);
  a.schieben('ansicht', NaN); assert.equal(a.v1, 600);
});

test('Umrechnen Zeit ↔ Bildpunkt hin und zurück', () => {
  const a = ansicht(754, 900); a.zoom(0.3, 200);
  for (const t of [a.v0, 150.25, 200, a.v1]) nah(a.zuT(a.zuX(t, 800), 800), t, 1e-9);
  nah(a.zuX(a.v0, 800), 0); nah(a.zuX(a.v1, 800), 800);
});

test('Prüfen nennt den Grund, warum nicht getrennt werden kann', () => {
  const a = ansicht(3000, 900);
  a.setzen('B', 100); a.setzen('A', 30); a.setzen('B', 30.5);
  assert.equal(a.pruefen(), 'Stück ist kürzer als 1 Sekunde');
  a.setzen('B', 31); assert.equal(a.pruefen(), null);
  a.setzen('B', 30 + 900); assert.equal(a.pruefen(), null);
  a.setzen('B', 30 + 900.5); assert.equal(a.pruefen(), 'Stück ist länger als 15 Minuten');
  assert.equal(ansicht(100, 15).pruefen(), 'Stück ist länger als 0.25 Minuten');
  const kaputt = ansicht(100, 900); kaputt.A = NaN; assert.equal(kaputt.pruefen(), 'Stück liegt nicht im Song');
});

test('Zeiten wie auf dem Pi: m:ss, abgerundet', () => {
  assert.equal(mmss(754), '12:34'); assert.equal(mmss(59.9), '0:59'); assert.equal(mmss(3600), '60:00'); assert.equal(mmss(0.5), '0:00');
});
