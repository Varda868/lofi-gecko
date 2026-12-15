// Lofi Gecko – Verbindung zum Spurtrenner im Heimnetz (Raspberry Pi, siehe pi-stems/)
// Chrome und Edge lassen eine https-Seite nach einmaliger Erlaubnis per http ins lokale Netz
// („Local Network Access“). Firefox und Safari können das nicht.
const PORT = 8600;
const PRIVAT = /^(10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|[a-z0-9-]+\.local)$/;
const EIGENER = /^(localhost|127\.\d+\.\d+\.\d+)$/;

// „192.168.178.20“ -> „http://192.168.178.20:8600“
export function adresse(text) {
  const t = String(text || '').trim(); let u;
  try { u = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(t) ? t : 'http://' + t); } catch (e) { throw new Error('Adresse fehlt oder ist nicht lesbar, z. B. 192.168.178.20:8600'); }
  if (u.protocol === 'https:') return u.origin;
  if (u.protocol !== 'http:') throw new Error('Adresse bitte ohne Zusatz eingeben, z. B. 192.168.178.20:8600');
  if (!PRIVAT.test(u.hostname) && !EIGENER.test(u.hostname)) throw new Error('Ohne https geht es nur zu einer Adresse im Heimnetz');
  return `http://${u.hostname}:${u.port || PORT}`;
}

// Mono-WAV mit 16 Bit, so wie der Pi es mit fmt=app liefert
export function wavLesen(puffer) {
  const d = new DataView(puffer), n = puffer.byteLength, wort = o => o + 4 <= n ? String.fromCharCode(d.getUint8(o), d.getUint8(o + 1), d.getUint8(o + 2), d.getUint8(o + 3)) : '';
  let rate = 0;
  if (wort(0) === 'RIFF' && wort(8) === 'WAVE') for (let o = 12; o + 8 <= n;) {
    const art = wort(o), groesse = d.getUint32(o + 4, true);
    if (art === 'fmt ' && d.getUint16(o + 8, true) === 1 && d.getUint16(o + 10, true) === 1 && d.getUint16(o + 22, true) === 16) rate = d.getUint32(o + 12, true);
    if (art === 'data') { if (!rate || o + 8 + groesse > n) break; return { rate, daten: new Int16Array(puffer.slice(o + 8, o + 8 + (groesse & ~1))) }; }
    o += 8 + groesse + (groesse & 1);
  }
  throw new Error('Spur vom Pi ist unvollständig oder nicht lesbar');
}

export function restText(s) { return s == null ? '' : s < 45 ? 'gleich fertig' : `noch ca. ${Math.round(s / 60) || 1} min`; }

// Was der Browser zum Zugriff ins lokale Netz sagt: granted, prompt, denied oder '' (kennt die Erlaubnis nicht)
async function erlaubnis(eigener) {
  for (const name of [eigener ? 'loopback-network' : 'local-network', 'local-network-access'])
    try { return (await navigator.permissions.query({ name })).state; } catch (e) { /* anderer Name oder anderer Browser */ }
  return '';
}

export function verbindung(adr, schluessel) {
  const basis = adresse(adr), lokal = basis.startsWith('http:'), eigener = EIGENER.test(new URL(basis).hostname);

  async function ruf(weg, { frist, ...opt } = {}) {
    const stand = lokal ? await erlaubnis(eigener) : 'granted'; let r;
    try {
      r = await fetch(basis + weg, {
        ...opt, headers: { 'X-Lofi-Key': encodeURIComponent(schluessel), ...opt.headers }, cache: 'no-store',
        ...(lokal ? { targetAddressSpace: eigener ? 'loopback' : 'local' } : {}),
        ...(frist && stand !== 'prompt' ? { signal: AbortSignal.timeout(frist) } : {}),   // solange Chrome fragt, nicht drängeln
      });
    } catch (e) {
      const danach = lokal ? await erlaubnis(eigener) : 'granted';
      const fehler = new Error(danach === 'denied' ? 'Der Browser sperrt den Zugriff aufs Heimnetz. Auf das Schloss- oder Regler-Symbol neben der Adresse tippen und den Zugriff aufs lokale Netzwerk erlauben.'
        : danach === 'prompt' ? 'Bitte die Frage des Browsers nach dem lokalen Netzwerk mit „Zulassen“ beantworten.'
        : danach === '' ? 'Dieser Browser kann nicht ins Heimnetz. Bitte ein aktuelles Chrome oder Edge nehmen.'
        : 'Pi nicht erreichbar. Bist du im Heimnetz (WLAN), und ist der Pi an?');
      fehler.ohneNetz = true; throw fehler;
    }
    if (r.ok) return r;
    let text = ''; try { text = (await r.json()).fehler; } catch (e) { /* keine Antwort vom Dienst selbst */ }
    throw Object.assign(new Error(text || `Der Pi antwortet mit Fehler ${r.status}`), { status: r.status });
  }
  const json = async (weg, opt) => (await ruf(weg, { frist: 15000, ...opt })).json();
  const auftrag = id => '/jobs/' + encodeURIComponent(id);
  const ping = () => json('/ping');
  const eintrag = (art, id) => `/bib/${encodeURIComponent(art)}/${encodeURIComponent(id)}`;
  const song = id => '/songs/' + encodeURIComponent(id);

  return {
    ping,
    jobs: async () => (await json('/jobs')).jobs,
    async senden(datei) {
      const p = await ping();   // vorher fragen: eine Ablehnung mitten im Hochladen käme nur als „keine Verbindung“ an
      if (datei.size > p.max_mb * 1e6) throw new Error(`Datei ist größer als ${p.max_mb} MB`);
      if (p.belegt_gb >= p.speicher_gb) throw new Error('Speicher auf dem Pi ist voll, bitte alte Aufträge löschen');
      return (await ruf('/jobs', { method: 'POST', body: datei, headers: { 'X-Lofi-Name': encodeURIComponent(datei.name) } })).json();
    },
    spur: async (id, name) => wavLesen(await (await ruf(`${auftrag(id)}/stems/${encodeURIComponent(name)}?fmt=app`)).arrayBuffer()),
    loeschen: id => json(auftrag(id), { method: 'DELETE' }),
    // ohne Rückfrage des Browsers erreichbar? Nur dann meldet sich die App von allein
    erlaubt: async () => !lokal || (await erlaubnis(eigener)) === 'granted',

    // --- Bibliothek ---
    async bibliothek(seit, bib) {
      try { return await json(`/bib?seit=${seit}&bib=${encodeURIComponent(bib)}`); }
      catch (e) { if (e.status === 404) throw Object.assign(new Error('Der Dienst auf dem Pi kennt noch keine Bibliothek, bitte dort aktualisieren'), { alt: true }); throw e; }
    },
    eintragen: (art, id, geaendert, meta) => json(eintrag(art, id), { method: 'PUT', body: JSON.stringify({ geaendert, meta }) }),
    bibLoeschen: (art, id) => json(eintrag(art, id), { method: 'DELETE' }),
    async tonSenden(art, id, daten) {
      const p = await ping(), n = daten.byteLength ?? daten.size, b = p.bibliothek;   // vorher fragen, siehe senden()
      if (n > p.max_mb * 1e6) throw Object.assign(new Error(`Größer als ${p.max_mb} MB, bleibt nur auf diesem Gerät`), { status: 413 });
      if (b.belegt_gb * 1e9 + n > b.grenze_gb * 1e9) throw Object.assign(new Error('Bibliothek auf dem Pi ist voll, bitte dort etwas löschen'), { status: 507 });
      return (await ruf(eintrag(art, id) + '/ton', { method: 'PUT', body: daten })).json();
    },
    ton: async (art, id, von, bis) => (await ruf(eintrag(art, id) + '/ton', bis ? { headers: { Range: `bytes=${von}-${bis - 1}` } } : {})).arrayBuffer(),

    // --- Songs: einmal hochladen, Stücke daraus trennen (Dienst ab 1.2.0) ---
    kannSchneiden: async () => !!(await ping()).songs,
    async songHochladen(datei) {
      const p = await ping(), s = p.songs;   // vorher fragen, siehe senden()
      if (!s) throw Object.assign(new Error('Pi bitte aktualisieren: Der Dienst dort kann noch keine Songs schneiden'), { alt: true });
      if (datei.size > p.max_mb * 1e6) throw new Error(`Datei ist größer als ${p.max_mb} MB`);
      if (s.belegt_gb * 1e9 + datei.size > s.grenze_gb * 1e9) throw new Error('Platz für Songs auf dem Pi ist voll, bitte alte Songs löschen');
      return (await ruf('/songs', { method: 'POST', body: datei, headers: { 'X-Lofi-Name': encodeURIComponent(datei.name) } })).json();
    },
    songs: async () => (await json('/songs')).songs,
    songLoeschen: id => json(song(id), { method: 'DELETE' }),
    // n = Breite der Zeichenfläche; der Pi nimmt nur ganze Zahlen von 1 bis 4000
    huelle: async (id, von, bis, n) => new Uint8Array(await (await ruf(`${song(id)}/huelle?von=${von}&bis=${bis}&n=${Math.min(4000, Math.max(1, Math.round(n)))}`, { frist: 15000 })).arrayBuffer()),
    songTon: async (id, von, dauer) => wavLesen(await (await ruf(`${song(id)}/ton?von=${von}&dauer=${dauer}`, { frist: 30000 })).arrayBuffer()),
    // Der Pi schneidet das Stück erst aus (bei 15 min Ton dauert das), darum mehr Zeit als sonst
    teilTrennen: (id, von, bis) => json(song(id) + '/teile', { frist: 120000, method: 'POST', body: JSON.stringify({ von, bis }), headers: { 'Content-Type': 'application/json' } }),
  };
}
