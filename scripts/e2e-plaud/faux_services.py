"""
Faux services du banc PLAUD (lancer.sh) — données FICTIVES, en mémoire, bibliothèque standard seulement.
  /api/v1/recordings…            OpenPlaud (image riffado 0.6.4), clé exigée
  /v1/audio/transcriptions       Voxtral
  /caldav/…                      un serveur CalDAV réduit à ce que Matothèque utilise
  POST /banc/fiche · /banc/supprimer · GET /banc/etat    pilotage par le parcours
"""
import json
import struct
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import escape

CLE = "op_banc_fictif"
_ONDE = bytes(range(256)) * 200
# Un vrai WAV (8 kHz, mono, 8 bits, 6,4 s) : il se lit aussi dans le navigateur (GARDER=1).
SON = (b"RIFF" + struct.pack("<I", 36 + len(_ONDE)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8)
       + b"data" + struct.pack("<I", len(_ONDE)) + _ONDE)
fiches: dict[str, dict] = {}
taches: dict[str, tuple[str, str]] = {}
compteurs = {"transcriptions": 0}
LONGS = ("transcript", "transcripts", "summary")


class Faux(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _rendre(self, statut, corps=b"", genre="application/json", **entetes):
        corps = corps if isinstance(corps, bytes) else json.dumps(corps).encode()
        self.send_response(statut)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        for k, v in entetes.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(corps)

    def _corps(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/banc/etat":
            return self._rendre(200, {**compteurs, "taches": [t for _e, t in taches.values()]})
        if u.path in taches:
            return self._rendre(200, taches[u.path][1].encode(), "text/calendar", ETag=taches[u.path][0])
        if not u.path.startswith("/api/v1/recordings"):
            return self._rendre(404, {})
        if self.headers.get("Authorization") != f"Bearer {CLE}":
            return self._rendre(401, {"error": "unauthorized"})
        morceaux = [m for m in u.path.removeprefix("/api/v1/recordings").split("/") if m]
        if not morceaux:
            debut = int(parse_qs(u.query).get("cursor", ["0"])[0])
            tout = list(fiches.values())
            fin = debut + 2   # petites pages : le curseur est vraiment suivi
            return self._rendre(200, {"data": [{k: v for k, v in f.items() if k not in LONGS} for f in tout[debut:fin]],
                                      "next_cursor": str(fin) if fin < len(tout) else None, "has_more": fin < len(tout)})
        if morceaux[0] not in fiches:
            return self._rendre(404, {"error": "not_found"})
        if morceaux[1:] == ["audio"]:
            portion = self.headers.get("Range")
            if portion:
                a, b = portion.removeprefix("bytes=").split("-")
                a, b = int(a), int(b or len(SON) - 1)
                return self._rendre(206, SON[a:b + 1], "audio/wav", Accept_Ranges="bytes",
                                    Content_Range=f"bytes {a}-{b}/{len(SON)}")
            return self._rendre(200, SON, "audio/wav", Accept_Ranges="bytes")
        return self._rendre(200, fiches[morceaux[0]])

    def do_POST(self):
        corps = self._corps()
        if self.path == "/banc/fiche":
            f = json.loads(corps)
            fiches[f["id"]] = f
            return self._rendre(200, {})
        if self.path == "/banc/supprimer":
            fiches.pop(json.loads(corps)["id"], None)
            return self._rendre(200, {})
        if self.path == "/v1/audio/transcriptions":
            compteurs["transcriptions"] += 1
            return self._rendre(200, {"text": "Bonjour, ici la transcription locale du pluviometre."} if SON in corps
                                else {"text": ""})
        return self._rendre(404, {})

    def do_PUT(self):
        corps = self._corps().decode()
        if self.headers.get("If-None-Match") == "*" and self.path in taches:
            return self._rendre(412)
        taches[self.path] = (f'"{len(corps)}"', corps)
        return self._rendre(201, ETag=taches[self.path][0])

    def do_REPORT(self):
        self._corps()
        reps = "".join(
            f"<d:response><d:href>{escape(h)}</d:href><d:propstat><d:prop><d:getetag>{escape(e)}</d:getetag>"
            f"<c:calendar-data>{escape(v)}</c:calendar-data></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
            for h, (e, v) in taches.items())
        self._rendre(207, ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                           f"{reps}</d:multistatus>").encode(), "application/xml")


ThreadingHTTPServer(("0.0.0.0", 3002), Faux).serve_forever()
