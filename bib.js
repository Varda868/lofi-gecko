// Lofi Gecko – gemeinsame Bibliothek auf dem Pi (Gegenstück: pi-stems/lofi_stems/bibliothek.py)
// Der Pi ist die Sammelstelle. Jedes Gerät merkt sich dessen Verzeichnis, den Ton holt es erst bei Bedarf.
// Es gewinnt der Eintrag mit der späteren Änderungszeit, selbst geänderte Felder je Feld (siehe vereinen). Gelöscht wird nie durch den Abgleich:
// Was auf dem Pi gelöscht wurde, bleibt auf den Geräten liegen und wird nicht wieder hochgeschickt.
const ARTEN = ['files', 'sets', 'takes'];
const MIT_TON = new Set(['files', 'takes']);
const NUR_DIESER = new Set([400, 404, 413]);   // Fehler, die nur einen Eintrag betreffen, halten den Rest nicht auf

// Nur ein selbst vergebener Name macht einen Eintrag stark; ohne Namen ist er der schwächste (1)
const stand = o => o.geaendert || (o.label ? o.created : 0) || 1;
const angaben = ({ id, geaendert, blob, url, ...rest }) => rest;
const mischen = (o, e) => ({ ...o, ...e.meta, ...(o.bpm && !e.meta.bpm ? { bpm: o.bpm } : {}), geaendert: e.geaendert });

// Selbst geänderte Felder (Name, Sterne …) tragen ihre eigene Zeit in `zeiten`. So gehen bei gleichzeitigen
// Änderungen auf zwei Geräten weder Name noch Sterne verloren: je Feld gewinnt die spätere Änderung.
const feldZeiten = (alt, felder, t) => ({ ...(alt || {}), ...Object.fromEntries(Object.keys(felder).map(k => [k, t])) });
// lokaler Eintrag o, Eintrag e des Pi (nicht gelöscht) → zusammengeführt, und ob der Pi die neue Fassung braucht
function vereinen(o, e) {
  const piNeuer = e.geaendert > stand(o), zl = o.zeiten || {}, zp = e.meta.zeiten || {};
  const w = piNeuer ? mischen(o, e) : { ...o }, zeiten = { ...zp, ...zl };
  let hoch = !piNeuer;
  for (const k of new Set([...Object.keys(zl), ...Object.keys(zp)])) {
    const l = zl[k] || 0, p = zp[k] || 0, [von, t] = p > l ? [e.meta, p] : l > p ? [o, l] : [null, l];
    if (!von) continue;   // gleich alt: es gilt die neuere Fassung des ganzen Eintrags
    if (k in von) w[k] = von[k]; else delete w[k];
    zeiten[k] = t; if (von === o && piNeuer) hoch = true;
  }
  if (Object.keys(zeiten).length) w.zeiten = zeiten;
  if (hoch) w.geaendert = piNeuer ? e.geaendert + 1 : stand(o);
  return { wert: w, hoch };
}
const gleich = (a, b) => a.geaendert === b.geaendert && JSON.stringify(angaben(a)) === JSON.stringify(angaben(b));

// pi: Verbindung aus pi.js · lokal: Archiv dieses Geräts · merk: merkt sich das Verzeichnis · darf: false = gerade keinen Ton schicken
export function bibliothek({ pi, lokal, merk, darf = () => true, melden = () => {}, jetzt = Date.now }) {
  let kopf = { bib: '', rev: 0 }, lauf = null, nochmal = false;
  const index = new Map(), eintrag = (art, id) => index.get(art + '/' + id), setzen = e => { index.set(e.art + '/' + e.id, e); return e; };
  const daAufPi = e => !!e && !e.geloescht && (!MIT_TON.has(e.art) || e.ton != null);
  const sichern = () => merk.schreiben({ ...kopf, eintraege: [...index.values()] });

  // Verzeichnis auffrischen; true, wenn sich auf dem Pi etwas geändert hat
  async function nachsehen() {
    const a = await pi.bibliothek(kopf.rev, kopf.bib);
    if (a.alles) index.clear();
    a.eintraege.forEach(setzen); kopf = { bib: a.bib, rev: a.rev };
    return a.eintraege.length > 0;
  }

  async function runde() {
    let offen = 0, neues = await nachsehen(), einzeln = null;
    try {
      for (const art of ARTEN) for (const { id } of await lokal.alle(art)) try {
        const o = await lokal.holen(art, id); if (!o) continue;   // inzwischen entfernt
        let e = eintrag(art, id);
        if (e && !e.geloescht && e.geaendert !== stand(o)) {
          const { wert, hoch } = vereinen(o, e);
          if (!gleich(wert, o)) { await lokal.sichern(art, wert); neues = true; }
          if (hoch) { e = setzen(await pi.eintragen(art, id, stand(wert), angaben(wert))); neues = true; }
        } else if (!e || (e.geloescht && stand(o) > e.geaendert)) { e = setzen(await pi.eintragen(art, id, stand(o), angaben(o))); neues = true; }
        if (e.geloescht || !MIT_TON.has(art) || e.ton != null) continue;
        if (!darf()) { offen++; continue; }
        const ton = await lokal.ton(art, id); if (!ton) continue;
        melden(o.label || o.name || ''); setzen(await pi.tonSenden(art, id, ton)); neues = true;
      } catch (f) { if (!NUR_DIESER.has(f.status)) throw f; einzeln ||= f; }
    } finally { if (neues) await sichern(); }
    if (einzeln) throw einzeln;
    return { offen, neues };
  }

  return {
    eintrag, nachsehen,
    async laden() { const s = await merk.lesen(); if (s) { kopf = { bib: s.bib, rev: s.rev }; index.clear(); s.eintraege.forEach(setzen); } },
    // Läuft schon einer, hängt er eine weitere Runde an
    abgleich() {
      if (lauf) { nochmal = true; return lauf; }
      lauf = (async () => { try { let r, neues = false; do { nochmal = false; r = await runde(); neues ||= r.neues; } while (nochmal); return { offen: r.offen, neues }; } finally { lauf = null; } })();
      return lauf;
    },
    // beide · pi · hier (noch nicht oben) · geloescht (hier noch da, auf dem Pi gelöscht) · weg
    ort(art, id, hier) { const e = eintrag(art, id); return daAufPi(e) ? (hier ? 'beide' : 'pi') : !hier ? 'weg' : e && e.geloescht ? 'geloescht' : 'hier'; },
    // Einträge, die nur der Pi hat, in derselben Form wie im Archiv des Geräts
    nurPi: (art, hier) => [...index.values()].filter(e => e.art === art && daAufPi(e) && !hier.has(e.id)).map(e => ({ id: e.id, ...e.meta })),
    async aendern(art, id, felder) {
      const o = await lokal.holen(art, id), e = eintrag(art, id), neuer = Math.max(jetzt(), (o ? stand(o) : 0) + 1, (e ? e.geaendert : 0) + 1);
      if (o) return lokal.sichern(art, { ...o, ...felder, zeiten: feldZeiten(o.zeiten, felder, neuer), geaendert: e && e.geloescht ? e.geaendert : neuer });
      setzen(await pi.eintragen(art, id, neuer, { ...e.meta, ...felder, zeiten: feldZeiten(e.meta.zeiten, felder, neuer) })); await sichern();
    },
    // Datei wurde gerade (wieder) geladen: kennt der Pi sie, gelten seine Angaben; nach einem Löschen zählt sie als neu
    neu(art, o) { const e = eintrag(art, o.id); return !e ? o : e.geloescht ? { ...o, geaendert: e.geaendert + 1 } : mischen(o, e); },
    async loeschen(art, id) { setzen(await pi.bibLoeschen(art, id)); await sichern(); },
    async wiederherstellen(art, id) {
      const o = await lokal.holen(art, id), e = eintrag(art, id);
      await lokal.sichern(art, { ...o, geaendert: Math.max(jetzt(), (e ? e.geaendert : 0) + 1) }); return this.abgleich();
    },
  };
}
