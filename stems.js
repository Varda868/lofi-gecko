// Lofi Gecko – Spurtrennung im Browser (Notlösung am PC, wenn kein Pi eingerichtet ist)
// HTDemucs 6 Spuren als ONNX (StemSplitio/htdemucs-6s-onnx, MIT) mit onnxruntime-web (MIT).
// Läuft als eigener Worker: Die App bleibt bedienbar, und der Arbeitsspeicher ist nach dem Beenden wieder frei.
const ORT_URL = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/ort.wasm.min.mjs';
const MODEL_URL = 'https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/htdemucs_6s_fp16weights.onnx';
const SOURCES = ['drums', 'bass', 'other', 'vocals', 'guitar', 'piano'];
const N = 343980, CH = 2, OVERLAP = Math.floor(N / 4), STRIDE = N - OVERLAP;
const CACHE = 'lofi-gecko-models';
const sag = (art, felder, mit) => postMessage({ art, ...felder }, mit || []);

// Modell einmal laden und im Browser-Cache ablegen (beim nächsten Mal kein Download)
async function modelBytes() {
  let cache = null;
  try { cache = await caches.open(CACHE); const hit = await cache.match(MODEL_URL); if (hit) return new Uint8Array(await hit.arrayBuffer()); } catch (e) { cache = null; }
  const res = await fetch(MODEL_URL, { mode: 'cors' });
  if (!res.ok) throw new Error('Modell-Download fehlgeschlagen (' + res.status + ')');
  const total = +res.headers.get('content-length') || 0, reader = res.body.getReader(), parts = []; let got = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); got += value.length; sag('laden', { got, total }); }
  const bytes = new Uint8Array(got); let o = 0; for (const p of parts) { bytes.set(p, o); o += p.length; }
  try { if (cache) await cache.put(MODEL_URL, new Response(bytes, { headers: { 'content-type': 'application/octet-stream' } })); } catch (e) { /* Cache voll – dann eben beim nächsten Mal neu laden */ }
  return bytes;
}

function window_(n) { const t = OVERLAP, w = new Float32Array(n).fill(1); for (let i = 0; i < t; i++) { const f = i / (t - 1); w[i] = f; w[n - 1 - i] = f; } return w; }

// left/right: Float32Array bei 44,1 kHz. Ergebnis: je Spur ein Mono-Float32Array (L+R)/2, gleiche Länge.
async function separate(left, right) {
  sag('start', {});
  const ort = await import(ORT_URL); ort.env.wasm.numThreads = 1; ort.env.wasm.wasmPaths = ORT_URL.replace(/[^/]+$/, '');
  // Mit Optimierung braucht das Modell beim Laden rund 5 GB und sprengt die Grenze von WebAssembly (4 GB)
  const session = await ort.InferenceSession.create(await modelBytes(), { executionProviders: ['wasm'], graphOptimizationLevel: 'disabled', enableCpuMemArena: false, enableMemPattern: false });
  const total = left.length, chunks = Math.max(1, Math.ceil(total / STRIDE)), win = window_(N);
  const out = SOURCES.map(() => new Float32Array(total)), weight = new Float32Array(total), buf = new Float32Array(CH * N);
  const inName = session.inputNames[0], outName = session.outputNames[0], t0 = performance.now();
  for (let i = 0; i < chunks; i++) {
    sag('teil', { i, chunks, rest: i ? (performance.now() - t0) / 1000 / i * (chunks - i) : null });
    const start = i * STRIDE, end = Math.min(start + N, total), len = end - start;
    buf.fill(0); buf.set(left.subarray(start, end), 0); buf.set(right.subarray(start, end), N);
    const res = await session.run({ [inName]: new ort.Tensor('float32', buf, [1, CH, N]) }), d = res[outName].data;
    for (let s = 0; s < SOURCES.length; s++) {
      const o = out[s], l0 = (s * CH) * N, r0 = (s * CH + 1) * N;
      for (let k = 0; k < len; k++) o[start + k] += (d[l0 + k] + d[r0 + k]) * 0.5 * win[k];
    }
    for (let k = 0; k < len; k++) weight[start + k] += win[k];
    if (res[outName].dispose) res[outName].dispose();
  }
  for (const o of out) for (let k = 0; k < total; k++) o[k] = weight[k] > 1e-3 ? o[k] / weight[k] : 0;
  return out;
}

onmessage = async e => {
  try { const out = await separate(e.data.left, e.data.right); sag('fertig', { spuren: Object.fromEntries(SOURCES.map((n, i) => [n, out[i]])) }, out.map(o => o.buffer)); }
  catch (err) { sag('fehler', { text: String(err && err.message || err).slice(0, 200) }); }
};
