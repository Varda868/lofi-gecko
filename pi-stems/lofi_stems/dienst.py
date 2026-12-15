"""HTTP-Dienst: Lieder annehmen, Fortschritt zeigen, fertige Spuren ausliefern, Bibliothek abgleichen."""
import contextlib
import json
import logging
import secrets
import shutil
from pathlib import Path
from urllib.parse import unquote

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from . import SPUREN, VERSION
from .bibliothek import MAX_META, Bibliothek, Voll
from .einstellungen import laden
from .geraet import temperatur
from .lager import Lager, Unbekannt
from .passwort import Pruefer
from .warteschlange import Warteschlange

log = logging.getLogger("lofi_stems")
GB = 1e9
FELDER = ("id", "name", "status", "fortschritt", "restzeit", "hinweis", "fehler", "dauer", "angelegt", "beendet")


class Schranke:
    """Lässt nur die App (Origin) mit richtigem Schlüssel durch; gilt für jede Adresse, auch unbekannte."""

    def __init__(self, app, pruefer, herkunft):
        self._app, self._pruefer, self._herkunft = app, pruefer, frozenset(herkunft)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self._app(scope, receive, send)
        kopf = Headers(scope=scope)
        herkunft = kopf.get("origin")
        if herkunft is not None and herkunft not in self._herkunft:
            return await _fehler(403, "Diese Seite darf den Spurtrenner nicht benutzen")(scope, receive, send)

        async def senden(nachricht):
            if nachricht["type"] == "http.response.start":
                h = MutableHeaders(scope=nachricht)
                h.append("Vary", "Origin")
                h["Cache-Control"] = "no-store"
                h["X-Content-Type-Options"] = "nosniff"
                if herkunft:
                    h["Access-Control-Allow-Origin"] = herkunft
                    h["Access-Control-Expose-Headers"] = "Content-Length, Content-Disposition"
            await send(nachricht)

        if scope["method"] == "OPTIONS":
            antwort = Response(status_code=204, headers={
                "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE",
                "Access-Control-Allow-Headers": "X-Lofi-Key, X-Lofi-Name, Content-Type, Range",
                "Access-Control-Max-Age": "600"})
            # Von Chrome inzwischen durch eine Abfrage beim Nutzer ersetzt, schadet aber nicht.
            if kopf.get("access-control-request-private-network") == "true":
                antwort.headers["Access-Control-Allow-Private-Network"] = "true"
            return await antwort(scope, receive, senden)
        if not await run_in_threadpool(self._pruefer.stimmt, unquote(kopf.get("x-lofi-key", ""))):
            antwort = (_fehler(429, "Zu viele falsche Versuche, bitte eine Minute warten") if self._pruefer.gesperrt()
                       else _fehler(401, "Passwort stimmt nicht"))
            return await antwort(scope, receive, senden)
        await self._app(scope, receive, senden)


def _fehler(code, text):
    return JSONResponse({"fehler": text}, status_code=code)


def _sicht(a):
    return {**{f: a.get(f) for f in FELDER},
            "spuren": [{"name": s["name"], "empty": s["empty"], "bib": s.get("bib")} for s in a["spuren"]]}


def app_bauen(datei):
    einst = laden(datei)
    daten = Path(einst.daten)
    annahme = daten / "annahme"
    annahme.mkdir(parents=True, exist_ok=True)
    for rest in annahme.iterdir():  # halbe Uploads von vor einem Neustart
        rest.unlink()
    lager = Lager(daten, neustart=True)
    bibliothek = Bibliothek(daten, einst.bibliothek_gb * GB)
    schlange = Warteschlange(lager, einst, datei, bibliothek)

    def frei():
        return shutil.disk_usage(daten).free

    async def ping(request):
        t = temperatur()
        return JSONResponse({
            "version": VERSION, "modell": Path(einst.modell).name,
            "warteschlange": sum(a["status"] in ("wartet", "läuft") for a in lager.alle()),
            "temperatur": None if t is None else round(t, 1),
            "frei_gb": round(frei() / GB, 1), "belegt_gb": round(lager.belegt() / GB, 2),
            "speicher_gb": einst.speicher_gb, "max_mb": einst.max_mb, "max_minuten": einst.max_minuten,
            "aufraeumen_tage": einst.aufraeumen_tage,
            "bibliothek": {"eintraege": sum(not e["geloescht"] for e in bibliothek.seit(0)[1]),
                           "belegt_gb": round(bibliothek.belegt() / GB, 2), "grenze_gb": einst.bibliothek_gb}})

    @contextlib.asynccontextmanager
    async def empfangen(request, grenze):
        """Anfrage in eine Datei schreiben. Wer sie behalten will, verschiebt sie; sonst verschwindet sie wieder."""
        zu_gross = f"Datei ist größer als {grenze / 1e6:g} MB"
        angesagt = request.headers.get("content-length", "")
        if angesagt.isdigit() and int(angesagt) > grenze:
            raise HTTPException(413, zu_gross)
        ablage, groesse = annahme / secrets.token_hex(8), 0
        try:
            with open(ablage, "wb") as f:
                async for stueck in request.stream():
                    groesse += len(stueck)
                    if groesse > grenze:
                        raise HTTPException(413, zu_gross)
                    f.write(stueck)
            if not groesse:
                raise HTTPException(400, "Die Datei ist leer")
            yield ablage
        finally:
            ablage.unlink(missing_ok=True)

    async def auflisten(request):
        return JSONResponse({"jobs": [_sicht(a) for a in lager.alle()]})

    async def annehmen(request):
        if lager.belegt() >= einst.speicher_gb * GB or frei() < einst.reserve_gb * GB:
            raise HTTPException(507, "Speicher auf dem Pi ist voll, bitte alte Aufträge löschen")
        async with empfangen(request, int(einst.max_mb * 1e6)) as ablage:
            a = lager.anlegen(unquote(request.headers.get("x-lofi-name", "")), ablage)
        schlange.wecken()
        return JSONResponse(_sicht(a), status_code=201)

    async def zeigen(request):
        return JSONResponse(_sicht(lager.holen(request.path_params["kennung"])))

    async def spur(request):
        a, name = lager.holen(request.path_params["kennung"]), request.path_params["name"]
        fmt = request.query_params.get("fmt", "app")
        if name not in SPUREN:
            raise Unbekannt(name)
        if fmt not in ("app", "full"):
            raise HTTPException(400, "fmt muss app oder full sein")
        if a["status"] != "fertig":
            raise HTTPException(409, "Dieser Auftrag ist noch nicht fertig")
        return FileResponse(lager.ordner(a["id"]) / f"{name}.{fmt}.wav", media_type="audio/wav",
                            filename=f"{Path(a['name']).stem}_{name}.wav")

    async def loeschen(request):
        kennung = request.path_params["kennung"]
        await run_in_threadpool(schlange.loeschen, kennung)
        log.info("Auftrag %s auf Wunsch gelöscht", kennung)
        return JSONResponse({"geloescht": kennung})

    # ---------- Bibliothek ----------

    async def bib_liste(request):
        seit = request.query_params.get("seit", "0")
        if not seit.isascii() or not seit.isdigit() or len(seit) > 15:
            raise HTTPException(400, "seit muss eine Zahl sein")
        rev, eintraege = bibliothek.seit(int(seit))
        alles = not int(seit) or int(seit) > rev or request.query_params.get("bib") != bibliothek.kennung
        if alles:
            rev, eintraege = bibliothek.seit(0)
        return JSONResponse({"bib": bibliothek.kennung, "rev": rev, "alles": alles, "eintraege": eintraege})

    def stelle(request):
        return request.path_params["art"], request.path_params["kennung"]

    async def bib_sichern(request):
        async with empfangen(request, MAX_META + 100_000) as ablage:
            try:
                roh = json.loads(ablage.read_text(encoding="utf-8"))
                e = bibliothek.sichern(*stelle(request), roh["geaendert"], roh["meta"])
            except (ValueError, KeyError, TypeError) as fehler:
                if isinstance(fehler, Unbekannt):
                    raise
                raise HTTPException(400, "Angaben fehlen oder sind nicht lesbar")
        return JSONResponse(e)

    async def bib_ton_annehmen(request):
        bibliothek.holen(*stelle(request))
        if frei() < einst.reserve_gb * GB:
            raise HTTPException(507, "Speicher auf dem Pi ist voll")
        async with empfangen(request, int(einst.max_mb * 1e6)) as ablage:
            return JSONResponse(bibliothek.ton_ablegen(*stelle(request), ablage))

    async def bib_ton(request):
        return FileResponse(bibliothek.ton(*stelle(request)), media_type="application/octet-stream")

    async def bib_loeschen(request):
        e = bibliothek.loeschen(*stelle(request))
        log.info("Bibliothek: %s/%s auf Wunsch gelöscht", e["art"], e["id"])
        return JSONResponse(e)

    async def voll(request, e):
        return _fehler(507, str(e))

    async def unbekannt(request, e):
        return _fehler(404, "Das gibt es hier nicht")

    async def http_fehler(request, e):
        return _fehler(e.status_code, "Das gibt es hier nicht" if e.status_code == 404 else e.detail)

    @contextlib.asynccontextmanager
    async def laufzeit(app):
        schlange.start()
        yield
        await run_in_threadpool(schlange.beenden)

    app = Starlette(lifespan=laufzeit, exception_handlers={Unbekannt: unbekannt, Voll: voll, HTTPException: http_fehler}, routes=[
        Route("/ping", ping), Route("/jobs", auflisten), Route("/jobs", annehmen, methods=["POST"]),
        Route("/jobs/{kennung}", zeigen), Route("/jobs/{kennung}", loeschen, methods=["DELETE"]),
        Route("/jobs/{kennung}/stems/{name}", spur),
        Route("/bib", bib_liste),
        Route("/bib/{art}/{kennung}", bib_sichern, methods=["PUT"]),
        Route("/bib/{art}/{kennung}", bib_loeschen, methods=["DELETE"]),
        Route("/bib/{art}/{kennung}/ton", bib_ton), Route("/bib/{art}/{kennung}/ton", bib_ton_annehmen, methods=["PUT"])])
    app.add_middleware(Schranke, pruefer=Pruefer(einst.key_hash), herkunft=einst.herkunft)
    return app
