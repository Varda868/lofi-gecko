// Lofi Gecko – Spurtrennung im Browser (PC): HTDemucs 6 Spuren als ONNX (StemSplitio/htdemucs-6s-onnx, MIT)
// läuft mit onnxruntime-web, bevorzugt WebGPU, sonst WebAssembly (langsam). Nur auf Abruf geladen.
const ORT_URL = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/ort.webgpu.min.mjs';
export const MODEL_URL = 'https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/htdemucs_6s_fp16weights.onnx';
export const SOURCES = ['drums', 'bass', 'other', 'vocals', 'guitar', 'piano'];
const SR = 44100, N = 343980, CH = 2, OVERLAP = Math.floor(N / 4), STRIDE = N - OVERLAP;
const CACHE = 'lofi-gecko-models';

let ort = null, session = null, backend = '';

export function hasWebGPU() { return typeof navigator !== 'undefined' && !!navigator.gpu; }

// Modell einmal laden und im Browser-Cache ablegen (beim nächsten Mal kein Download)
async function modelBytes(onDl) {
  let cache = null;
  try { cache = await caches.open(CACHE); const hit = await cache.match(MODEL_URL); if (hit) { onDl && onDl(1, 0, 0, true); return new Uint8Array(await hit.arrayBuffer()); } } catch (e) { cache = null; }
  const res = await fetch(MODEL_URL, { mode: 'cors' });
  if (!res.ok) throw new Error('Modell-Download fehlgeschlagen (' + res.status + ')');
  const total = +res.headers.get('content-length') || 0, reader = res.body.getReader(), parts = []; let got = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); got += value.length; onDl && onDl(total ? got / total : 0, got, total, false); }
  const bytes = new Uint8Array(got); let o = 0; for (const p of parts) { bytes.set(p, o); o += p.length; }
  try { if (cache) await cache.put(MODEL_URL, new Response(bytes, { headers: { 'content-type': 'application/octet-stream' } })); } catch (e) { /* Cache voll – dann eben beim nächsten Mal neu laden */ }
  return bytes;
}
export async function modelCached() { try { const c = await caches.open(CACHE); return !!(await c.match(MODEL_URL)); } catch (e) { return false; } }
export async function dropModel() { try { await caches.delete(CACHE); } catch (e) {} session = null; }

export async function load(onDl, onLog) {
  if (session) return backend;
  if (!ort) { onLog && onLog('Lade ONNX Runtime …'); ort = await import(ORT_URL); ort.env.wasm.numThreads = 1; ort.env.wasm.wasmPaths = ORT_URL.replace(/[^/]+$/, ''); }
  const bytes = await modelBytes(onDl);
  onLog && onLog('Starte das Modell …');
  const tries = hasWebGPU() ? [['webgpu'], ['wasm']] : [['wasm']]; let err = null;
  for (const ep of tries) {
    try { session = await ort.InferenceSession.create(bytes, { executionProviders: ep, graphOptimizationLevel: 'all' }); backend = ep[0]; return backend; }
    catch (e) { err = e; session = null; }
  }
  throw err || new Error('Modell konnte nicht gestartet werden');
}

function window_(n) { const t = OVERLAP, w = new Float32Array(n).fill(1); for (let i = 0; i < t; i++) { const f = i / (t - 1); w[i] = f; w[n - 1 - i] = f; } return w; }

// left/right: Float32Array bei 44,1 kHz. Ergebnis: je Spur ein Mono-Float32Array (L+R)/2, gleiche Länge.
export async function separate(left, right, onProg, isCancelled) {
  if (!session) throw new Error('Modell nicht geladen');
  const total = left.length, chunks = Math.max(1, Math.ceil(total / STRIDE)), win = window_(N);
  const out = SOURCES.map(() => new Float32Array(total)), weight = new Float32Array(total), buf = new Float32Array(CH * N);
  const inName = session.inputNames[0], outName = session.outputNames[0], t0 = performance.now();
  for (let i = 0; i < chunks; i++) {
    if (isCancelled && isCancelled()) throw new Error('abgebrochen');
    const start = i * STRIDE, end = Math.min(start + N, total), len = end - start;
    buf.fill(0); buf.set(left.subarray(start, end), 0); buf.set(right.subarray(start, end), N);
    const res = await session.run({ [inName]: new ort.Tensor('float32', buf, [1, CH, N]) });
    const d = res[outName].data, S = res[outName].dims[1] || SOURCES.length;
    for (let s = 0; s < Math.min(S, SOURCES.length); s++) {
      const o = out[s], l0 = (s * CH) * N, r0 = (s * CH + 1) * N;
      for (let k = 0; k < len; k++) o[start + k] += (d[l0 + k] + d[r0 + k]) * 0.5 * win[k];
    }
    for (let k = 0; k < len; k++) weight[start + k] += win[k];
    if (res[outName].dispose) res[outName].dispose();
    const el = (performance.now() - t0) / 1000; onProg && onProg((i + 1) / chunks, el / (i + 1) * (chunks - i - 1), i + 1, chunks);
    await new Promise(r => setTimeout(r, 0));
  }
  for (const o of out) for (let k = 0; k < total; k++) o[k] = weight[k] > 1e-3 ? o[k] / weight[k] : 0;
  return out;
}
