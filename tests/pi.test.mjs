// node --test tests/pi.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { adresse, wavLesen, verbindung, restText } from '../pi.js';

test('Adresse: kurze Eingaben werden vollständig', () => {
  for (const [ein, aus] of [
    ['192.168.178.20', 'http://192.168.178.20:8600'],
    [' 192.168.178.20:9000/ ', 'http://192.168.178.20:9000'],
    ['http://192.168.178.20:8600/ping', 'http://192.168.178.20:8600'],
    ['raspberrypi.local', 'http://raspberrypi.local:8600'],
    ['10.0.0.5', 'http://10.0.0.5:8600'],
    ['localhost:8600', 'http://localhost:8600'],
    ['https://pi.example.org', 'https://pi.example.org'],
    ['https://pi.example.org:8443/', 'https://pi.example.org:8443'],
  ]) assert.equal(adresse(ein), aus, ein);
});

test('Adresse: unverschlüsselt nur ins Heimnetz, sonst ginge das Passwort offen durchs Internet', () => {
  for (const ein of ['http://example.org', '8.8.8.8', 'http://172.32.0.1', 'http://192.168.178.20@example.org', '192.168.1.1.example.org'])
    assert.throws(() => adresse(ein), /Heimnetz/, ein);
  for (const ein of ['', '   ', 'http://', 'ftp://192.168.178.20', 'zwei wörter'])
    assert.throws(() => adresse(ein), /Adresse/, ein);
});

function wav({ kanaele = 1, rate = 24000, bits = 16, werte = [0, 1000, -32768, 32767], liste = true } = {}) {
  const extra = liste ? 8 + 26 : 0, b = new ArrayBuffer(44 + extra + werte.length * 2), d = new DataView(b);
  const t = (o, s) => [...s].forEach((c, i) => d.setUint8(o + i, c.charCodeAt(0)));
  t(0, 'RIFF'); d.setUint32(4, b.byteLength - 8, true); t(8, 'WAVEfmt '); d.setUint32(16, 16, true); d.setUint16(20, 1, true);
  d.setUint16(22, kanaele, true); d.setUint32(24, rate, true); d.setUint32(28, rate * kanaele * bits / 8, true); d.setUint16(32, kanaele * bits / 8, true); d.setUint16(34, bits, true);
  let o = 36; if (liste) { t(o, 'LIST'); d.setUint32(o + 4, 26, true); o += 34; }   // schreibt ffmpeg vor die Daten
  t(o, 'data'); d.setUint32(o + 4, werte.length * 2, true); werte.forEach((w, i) => d.setInt16(o + 8 + i * 2, w, true));
  return b;
}

test('WAV vom Pi lesen, auch mit zusätzlichem Block vor den Daten', () => {
  for (const liste of [true, false]) {
    const w = wavLesen(wav({ liste }));
    assert.equal(w.rate, 24000); assert.deepEqual([...w.daten], [0, 1000, -32768, 32767]);
  }
});

test('WAV: alles andere wird abgelehnt statt als Rauschen im Archiv zu landen', () => {
  assert.throws(() => wavLesen(wav({ kanaele: 2 })), /Spur/);
  assert.throws(() => wavLesen(new TextEncoder().encode('{"fehler":"nein, hier ist nichts zu holen"}').buffer), /Spur/);
  assert.throws(() => wavLesen(new ArrayBuffer(3)), /Spur/);
  assert.throws(() => wavLesen(wav().slice(0, 74)), /Spur/, 'abgeschnittene Übertragung');
});

test('Restzeit in ruhigen Worten', () => {
  assert.equal(restText(null), ''); assert.equal(restText(20), 'gleich fertig'); assert.equal(restText(70), 'noch ca. 1 min'); assert.equal(restText(1172), 'noch ca. 20 min');
});

function netz(antworten) {   // ersetzt fetch und merkt sich die Anfragen
  const rufe = [];
  globalThis.fetch = async (url, o = {}) => {
    rufe.push({ url, ...o }); const a = antworten.shift();
    if (a instanceof Error) throw a;
    return new Response(a.body instanceof ArrayBuffer ? a.body : JSON.stringify(a.body ?? {}), { status: a.status ?? 200 });
  };
  return rufe;
}
const erlaubt = stand => Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { permissions: { query: async ({ name }) => { if (stand === null || name !== 'local-network') throw new TypeError(name); return { state: stand }; } } } });
const FREI = { max_mb: 150, belegt_gb: 1, speicher_gb: 10 };

test('Schlüssel und Songname gehen kodiert mit, Thai bleibt erhalten', async () => {
  erlaubt('granted'); const rufe = netz([{ body: FREI }, { status: 201, body: { id: 'a1' } }]);
  const datei = new File(['x'], 'ลาก่อน 50%.mp3', { type: 'audio/mpeg' });
  assert.deepEqual(await verbindung('192.168.178.20', 'Glück 1').senden(datei), { id: 'a1' });
  const r = rufe[1];
  assert.equal(r.url, 'http://192.168.178.20:8600/jobs'); assert.equal(r.method, 'POST'); assert.equal(r.body, datei);
  assert.equal(decodeURIComponent(r.headers['X-Lofi-Key']), 'Glück 1'); assert.equal(decodeURIComponent(r.headers['X-Lofi-Name']), 'ลาก่อน 50%.mp3');
  assert.match(Object.values(r.headers).join(), /^[\x20-\x7e]+$/);
  assert.equal(r.targetAddressSpace, 'local');
});

test('Der eigene Rechner zählt nicht als lokales Netz, https braucht keine Angabe', async () => {
  erlaubt('granted'); const rufe = netz([{}, {}]);
  await verbindung('localhost', 'x').ping(); await verbindung('https://pi.example.org', 'x').ping();
  assert.equal(rufe[0].targetAddressSpace, 'loopback'); assert.equal('targetAddressSpace' in rufe[1], false);
});

test('Zu große Datei oder voller Pi wird gemeldet, bevor etwas hochgeladen wird', async () => {
  erlaubt('granted'); const klein = new File(['xx'], 'a.mp3');
  let rufe = netz([{ body: { ...FREI, max_mb: 0.000001 } }]);
  await assert.rejects(verbindung('192.168.178.20', 'x').senden(klein), /größer als/); assert.equal(rufe.length, 1);
  rufe = netz([{ body: { ...FREI, belegt_gb: 10 } }]);
  await assert.rejects(verbindung('192.168.178.20', 'x').senden(klein), /voll/); assert.equal(rufe.length, 1);
});

test('Fehlertexte vom Pi kommen beim Nutzer an', async () => {
  erlaubt('granted'); netz([{ status: 401, body: { fehler: 'Passwort stimmt nicht' } }, { status: 500, body: new TextEncoder().encode('<html>').buffer }]);
  const pi = verbindung('192.168.178.20', 'x');
  await assert.rejects(pi.ping(), /^Error: Passwort stimmt nicht$/); await assert.rejects(pi.ping(), /500/);
});

test('Keine Verbindung: der Hinweis passt zur Ursache', async () => {
  const pi = verbindung('192.168.178.20', 'x'), weg = () => netz([new TypeError('Failed to fetch')]);
  erlaubt('denied'); weg(); await assert.rejects(pi.ping(), /Schloss/);
  erlaubt('granted'); weg(); await assert.rejects(pi.ping(), /Heimnetz/);
  erlaubt(null); weg(); await assert.rejects(pi.ping(), /Chrome/);   // Firefox und Safari kennen die Erlaubnis nicht
});

test('Kennung und Spurname werden für die Adresse kodiert', async () => {
  erlaubt('granted'); const rufe = netz([{ body: wav() }, {}]); const pi = verbindung('192.168.178.20', 'x');
  assert.equal((await pi.spur('a/b', 'vocals')).daten.length, 4); await pi.loeschen('a1');
  assert.equal(rufe[0].url, 'http://192.168.178.20:8600/jobs/a%2Fb/stems/vocals?fmt=app');
  assert.equal(rufe[1].url, 'http://192.168.178.20:8600/jobs/a1'); assert.equal(rufe[1].method, 'DELETE');
});

// ---------- Bibliothek ----------
const BIB = { ...FREI, bibliothek: { belegt_gb: 1, grenze_gb: 10 } }, PI = 'http://192.168.178.20:8600';

test('Verzeichnis: fragt nur nach Neuem', async () => {
  erlaubt('granted'); const rufe = netz([{ body: { rev: 8 } }]);
  assert.deepEqual(await verbindung('192.168.178.20', 'x').bibliothek(7, 'ab c'), { rev: 8 }); assert.equal(rufe[0].url, PI + '/bib?seit=7&bib=ab%20c');
});

test('Dienst ohne Bibliothek: verständlicher Hinweis statt „gibt es nicht“', async () => {
  erlaubt('granted'); netz([{ status: 404, body: { fehler: 'Das gibt es hier nicht' } }]);
  await assert.rejects(verbindung('192.168.178.20', 'x').bibliothek(0, ''), e => /noch keine Bibliothek/.test(e.message) && e.alt === true);
});

test('Eintragen, Ton schicken, löschen', async () => {
  erlaubt('granted'); const rufe = netz([{ body: { rev: 1 } }, { body: BIB }, { body: { ton: 4 } }, { body: { geloescht: true } }]);
  const pi = verbindung('192.168.178.20', 'x'), ton = new ArrayBuffer(4);
  await pi.eintragen('files', 'f-1', 5, { name: 'ลาก่อน' }); await pi.tonSenden('files', 'f-1', ton); await pi.bibLoeschen('files', 'f-1');
  assert.deepEqual([rufe[0].method, rufe[0].url], ['PUT', PI + '/bib/files/f-1']); assert.deepEqual(JSON.parse(rufe[0].body), { geaendert: 5, meta: { name: 'ลาก่อน' } });
  assert.deepEqual([rufe[2].method, rufe[2].url, rufe[2].body], ['PUT', PI + '/bib/files/f-1/ton', ton]);
  assert.deepEqual([rufe[3].method, rufe[3].url], ['DELETE', PI + '/bib/files/f-1']);
});

test('Ton holen: ganz oder nur ein Ausschnitt zum Probehören', async () => {
  erlaubt('granted'); const rufe = netz([{ body: new ArrayBuffer(6) }, { status: 206, body: new ArrayBuffer(2) }]), pi = verbindung('192.168.178.20', 'x');
  assert.equal((await pi.ton('files', 'f-1')).byteLength, 6); assert.equal('Range' in rufe[0].headers, false);
  assert.equal((await pi.ton('files', 'f-1', 10, 12)).byteLength, 2); assert.equal(rufe[1].headers.Range, 'bytes=10-11');
});

test('Voller Pi oder zu große Aufnahme wird vor dem Hochladen gemeldet', async () => {
  erlaubt('granted'); let rufe = netz([{ body: { ...BIB, bibliothek: { belegt_gb: 10, grenze_gb: 10 } } }]); const pi = verbindung('192.168.178.20', 'x');
  await assert.rejects(pi.tonSenden('files', 'f-1', new ArrayBuffer(4)), e => /voll/.test(e.message) && e.status === 507); assert.equal(rufe.length, 1);
  rufe = netz([{ body: { ...BIB, max_mb: 0.000001 } }]);
  await assert.rejects(pi.tonSenden('takes', 't', new Blob(['xxxx'])), e => e.status === 413); assert.equal(rufe.length, 1);
});

test('Von allein meldet sich die App nur, wenn der Browser es schon erlaubt hat', async () => {
  const pi = verbindung('192.168.178.20', 'x'); erlaubt('prompt'); assert.equal(await pi.erlaubt(), false); erlaubt('denied'); assert.equal(await pi.erlaubt(), false);
  erlaubt('granted'); assert.equal(await pi.erlaubt(), true); assert.equal(await verbindung('https://pi.example.org', 'x').erlaubt(), true);
});
