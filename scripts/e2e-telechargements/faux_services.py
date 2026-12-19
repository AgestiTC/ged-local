"""
Faux services du banc Téléchargements (lancer.sh) — données FICTIVES, en mémoire, bibliothèque standard seulement.

  :8780  faux SeedMover (Flask dans la vraie vie) : formulaire /login avec jeton CSRF, cookie de session, jeton CSRF
         de la session dans la page (balise meta), 401 sur l'API sans session, 5 connexions par minute, réponses
         enveloppées {"ok": true, "data": …} ; file, historique, règles, pause, annulation, essai à blanc, lancer.
  :5002  faux lycostorrent : en-tête X-Api-Key (sinon 302 vers /login), trackers, clients, recherche en deux temps
         (running puis done), envoi au client torrent (corps reçu gardé).

Pilotage par le parcours (aucune clé exigée) :
  GET  :8780/banc/etat        connexions, écritures reçues (avec CSRF valide), lectures de l'historique
  POST :8780/banc/expirer     toutes les sessions oubliées (le prochain appel reçoit un 401)
  POST :8780/banc/limite      {"limite": n} connexions par minute
  POST :8780/banc/transferts  ajoute à l'historique un transfert « terminé » et un « en échec »
  GET  :5002/banc/etat        envois reçus, recherches lancées, propositions envoyées, actions sur les veilles
  POST :5002/banc/expirer     {"key": …} la recherche devient inconnue (expirée chez lycostorrent)
"""
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

# ─── SeedMover ──────────────────────────────────────────────────────────────────────────────────────
COMPTE, MDP = "banc", "mdp-banc-fictif"
verrou = threading.Lock()
sm = {
    "sessions": {},            # sid → {"csrf", "user"?}
    "connexions": [],          # instants des POST /login
    "limite": 5,
    "ecritures": [],           # (méthode, chemin, corps) acceptés
    "lectures_releve": 0,      # GET /api/history?limit=100 (la relève ; l'écran lit 50)
    "pause": False,
    "file": [{"id": 7, "name": "Film.Fictif.2024.mkv", "status": "running", "src_conn": "seedbox", "dst_conn": "nas",
              "dst_path": "/video/Films", "bytes_done": 400, "bytes_total": 1000,
              "enqueued_at": "2026-12-16T08:00:00Z", "started_at": "2026-12-16T08:01:00Z"}],
    "historique": [{"id": i, "name": f"Ancien.Fictif.{i}.mkv", "status": "done", "src_conn": "seedbox",
                    "dst_conn": "nas", "dst_path": "/video/Films", "bytes_done": 10, "bytes_total": 10,
                    "finished_at": "2026-12-15T10:00:00Z"} for i in (3, 2, 1)],
    "regles": [{"id": 1, "name": "Séries fictives", "enabled": True, "source_conn": "seedbox",
                "source_subfolder": "done", "name_regex": r".*S\d\dE\d\d.*", "dest_conn": "nas",
                "dest_root": "/video/Series", "strategy": "series", "on_existing": "skip", "seen_count": 3}],
}
CONNEXIONS = [{"id": "seedbox", "name": "Seedbox fictive", "kind": "sftp", "readonly": True, "root_path": "/home/fictif",
               "extra": {"host": "seedbox.fictif", "user": "secret-a-ne-pas-relayer"}},
              {"id": "nas", "name": "NAS fictif", "kind": "local", "readonly": False, "root_path": "/volume1"}]


class Base(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _rendre(self, statut, corps=b"", genre="application/json", **entetes):
        corps = corps if isinstance(corps, bytes) else (corps.encode() if isinstance(corps, str) else json.dumps(corps).encode())
        self.send_response(statut)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        for k, v in entetes.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(corps)

    def _corps(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))


class FauxSeedMover(Base):
    def _session(self) -> tuple[str, dict]:
        sid = (self.headers.get("Cookie") or "").partition("session=")[2].split(";")[0]
        if sid not in sm["sessions"]:
            sid = secrets.token_hex(8)
            sm["sessions"][sid] = {"csrf": secrets.token_hex(8)}
        return sid, sm["sessions"][sid]

    def _ok(self, data, statut=200):
        return self._rendre(statut, {"ok": True, "data": data})

    def _traiter(self, methode: str) -> None:
        corps = self._corps() if methode != "GET" else b""
        u = urlsplit(self.path)
        with verrou:
            if u.path.startswith("/banc/"):
                return self._banc(methode, u.path, corps)
            sid, s = self._session()
            cookie = f"session={sid}; HttpOnly; Path=/"
            if u.path == "/login" and methode == "GET":
                return self._rendre(200, f'<form method="post"><input type="hidden" name="csrf" value="{s["csrf"]}">'
                                         '<input name="username"><input name="password"></form>', "text/html", Set_Cookie=cookie)
            if u.path == "/login" and methode == "POST":
                maintenant = time.monotonic()
                sm["connexions"] = [t for t in sm["connexions"] if maintenant - t < 60]
                if len(sm["connexions"]) >= sm["limite"]:
                    return self._rendre(429, "Trop de tentatives", "text/html", Set_Cookie=cookie)
                sm["connexions"].append(maintenant)
                form = {k: v[0] for k, v in parse_qs(corps.decode()).items()}
                if form.get("csrf") != s["csrf"]:
                    return self._rendre(400, "CSRF token invalide", "text/html", Set_Cookie=cookie)
                if form.get("username") != COMPTE or form.get("password") != MDP:
                    return self._rendre(401, "Identifiants invalides", "text/html", Set_Cookie=cookie)
                nouveau = secrets.token_hex(8)                  # session.clear() puis nouveau jeton CSRF
                sm["sessions"][nouveau] = {"csrf": secrets.token_hex(8), "user": COMPTE}
                return self._rendre(302, b"", "text/html", Location="/", Set_Cookie=f"session={nouveau}; HttpOnly; Path=/")
            if u.path == "/":
                return self._rendre(302, b"", "text/html", Location="/transferts" if s.get("user") else "/login?next=/")
            if u.path == "/transferts":
                if not s.get("user"):
                    return self._rendre(302, b"", "text/html", Location="/login?next=/transferts")
                return self._rendre(200, f'<html><head><meta name="csrf-token" content="{s["csrf"]}"></head></html>', "text/html")
            if not u.path.startswith("/api/"):
                return self._rendre(404, {"ok": False, "error": "introuvable"})
            if not s.get("user"):
                return self._rendre(401, {"ok": False, "error": "Non authentifié."})
            if methode != "GET":
                if self.headers.get("X-CSRF-Token") != s["csrf"]:
                    return self._rendre(400, {"ok": False, "error": "CSRF token invalide"})
                sm["ecritures"].append([methode, u.path, json.loads(corps or b"null")])
            return self._api(methode, u.path, parse_qs(u.query), json.loads(corps or b"null"))

    def _api(self, methode, chemin, params, corps):
        if chemin == "/api/version":
            return self._ok({"version": "0.10.0-banc"})
        if chemin == "/api/connections":
            return self._ok(CONNEXIONS)
        if chemin == "/api/queue":
            return self._ok({"paused": sm["pause"], "transfers": sm["file"]})
        if chemin == "/api/history":
            limite = int(params.get("limit", ["50"])[0])
            if limite == 100:
                sm["lectures_releve"] += 1
            return self._ok({"transfers": sm["historique"][:limite]})
        if chemin == "/api/auto-download/rules" and methode == "GET":
            return self._ok(sm["regles"])
        if chemin == "/api/transfer/pause":
            sm["pause"] = bool((corps or {}).get("paused"))
            return self._ok({"paused": sm["pause"]})
        morceaux = chemin.strip("/").split("/")
        if chemin.startswith("/api/transfer/") and morceaux[-1] == "cancel":
            ident = int(morceaux[2])
            if not any(t["id"] == ident for t in sm["file"]):
                return self._rendre(404, {"ok": False, "error": "Transfert introuvable"})
            sm["file"] = [t for t in sm["file"] if t["id"] != ident]
            return self._ok({"id": ident, "status": "cancelled"})
        if chemin.startswith("/api/auto-download/rules/"):
            ident = int(morceaux[3])
            regle = next((r for r in sm["regles"] if r["id"] == ident), None)
            if regle is None:
                return self._rendre(404, {"ok": False, "error": "Règle introuvable"})
            if methode == "PUT" and len(morceaux) == 4:
                regle.update(corps or {})
                return self._ok(regle)
            if morceaux[-1] == "dry-run":
                return self._ok({"matches": [{"name": "Serie.Fictive.S01E02.mkv", "size": 123456,
                                              "dst_path": "/video/Series/Serie Fictive/S01", "placement": {"is_fallback": False}}],
                                 "error": None})
            if morceaux[-1] == "run-now":
                return self._ok({"matched": 1, "enqueued": 1, "skipped_seen": 0, "skipped_exists": 0, "errors": []})
        return self._rendre(404, {"ok": False, "error": "introuvable"})

    def _banc(self, methode, chemin, corps):
        if chemin == "/banc/etat":
            return self._rendre(200, {"connexions": len(sm["connexions"]), "ecritures": sm["ecritures"],
                                      "lectures_releve": sm["lectures_releve"], "pause": sm["pause"],
                                      "regles": sm["regles"], "file": [t["id"] for t in sm["file"]]})
        if chemin == "/banc/expirer":
            sm["sessions"].clear()
            return self._rendre(200, {})
        if chemin == "/banc/limite":
            sm["limite"] = int(json.loads(corps)["limite"])
            sm["connexions"].clear()
            return self._rendre(200, {})
        if chemin == "/banc/transferts":
            sm["historique"][:0] = [
                {"id": 5, "name": "Documentaire.Fictif.mkv", "status": "error", "error": "Disque plein (fictif)",
                 "src_conn": "seedbox", "dst_conn": "nas", "finished_at": "2026-12-16T09:05:00Z"},
                {"id": 4, "name": "Serie.Fictive.S01E01.mkv", "status": "done", "src_conn": "seedbox", "dst_conn": "nas",
                 "dst_path": "/video/Series", "bytes_done": 99, "bytes_total": 99, "finished_at": "2026-12-16T09:00:00Z"}]
            return self._rendre(200, {})
        return self._rendre(404, {})

    def do_GET(self):
        self._traiter("GET")

    def do_POST(self):
        self._traiter("POST")

    def do_PUT(self):
        self._traiter("PUT")

    def do_DELETE(self):
        self._traiter("DELETE")


# ─── lycostorrent (formes reprises de lycostorrent/app/lyco/blueprints : trackers activés seulement, etc.) ───────────────────────────────────────────────────────────────────────────────────
CLE_LYCO = "lyco_banc_fictif"
LIEN_INDEXEUR = "http://indexeur.fictif:9117/dl/fictif/?jackett_apikey=CLEINDEXEURFICTIVE&apikey=CLEINDEXEURFICTIVE&file=Serie"
RESULTATS = [
    {"title": "Film Fictif 2024 1080p", "download": "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=Film",
     "guid": "g-magnet", "category": 2040, "size": 4_000_000_000, "seeders": 50, "leechers": 3,
     "pub_ts": 1765000000, "pub_display": "2026-12-01", "indexer": "Indexeur fictif",
     "info_url": "http://indexeur.fictif/details/1"},
    {"title": "Serie Fictive S01 1080p", "download": LIEN_INDEXEUR, "guid": "g-http", "categories": [5040],
     "size": 9_000_000_000, "seeders": 20, "leechers": 1, "pub_ts": 1765000100, "indexer": "Indexeur fictif",
     "info_url": "http://indexeur.fictif:9117/details/2?apikey=CLEINDEXEURFICTIVE"},
    {"title": "Contenu adulte fictif", "download": "magnet:?xt=urn:btih:ffffffffffffffffffffffffffffffffffffffff",
     "guid": "g-adulte", "categories": [6000], "size": 1, "seeders": 999, "leechers": 0, "indexer": "Indexeur fictif"},
]
lyco = {"recherches": {}, "envois": [], "demarrages": [], "propositions_envoyees": [], "veille_actions": []}
MAGNET_NOUV = "magnet:?xt=urn:btih:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa&dn=Nouveaute"
# Étape 7b — Nouveautés / Découvrir / Veille, aux formes de lycostorrent 0.74.0 (torrent_view, watches, match/send).
LIEN_NOUV = "http://indexeur.fictif:9117/dl/nouv/?apikey=CLEINDEXEURFICTIVE&file=Nouv"
NOUVEAUTES = [
    {"clean_title": "Nouveaute Fictive", "year": 2026, "media_type": "movie", "tmdb_id": 77, "title": "Nouveauté Fictive", "seeders": 30,
     "poster_url": "https://image.tmdb.org/t/p/w342/fictive.jpg",
     "torrents": [{"guid": "n-magnet", "adult": False, "title": "Nouveaute.Fictive.2026.1080p", "download": MAGNET_NOUV,
                   "info_url": "http://indexeur.fictif/details/10", "size": 3_000_000_000, "seeders": 30, "leechers": 1,
                   "indexer": "Indexeur fictif", "provider": "jackett", "pub_display": "il y a 1 j", "pub_ts": 1765100000, "badges": ["1080p"]},
                  # Sans guid propre : lycostorrent 0.74 y met le lien (qui porte une clé d'indexeur).
                  {"guid": LIEN_NOUV, "adult": False, "title": "Nouveaute.Fictive.2026.720p", "download": LIEN_NOUV,
                   "info_url": "http://indexeur.fictif:9117/details/11?apikey=CLEINDEXEURFICTIVE", "size": 1_500_000_000, "seeders": 10,
                   "leechers": 0, "indexer": "Indexeur fictif", "provider": "jackett", "pub_display": "il y a 1 j", "pub_ts": 1765100100, "badges": ["720p"]},
                  {"guid": "n-adulte", "adult": True, "title": "Adulte.Fictif", "download": "magnet:?xt=urn:btih:ffffffffffffffffffffffffffffffffffffffff",
                   "size": 1, "seeders": 99, "leechers": 0, "indexer": "Indexeur fictif", "pub_ts": 1, "badges": []}]},
]
VEILLES = [{"id": 5, "title": "Veille Fictive", "year": 2026, "media_type": "movie", "status": "active", "continuous": False,
            "last_checked_at": "2026-12-16 10:00:00", "matched_at": "2026-12-16 09:00:00", "download_client_id": 1,
            "matches": [{"id": 51, "matched_at": "2026-12-16 09:00:00", "title": "Veille.Fictive.2026.2160p", "info_url": "http://indexeur.fictif/details/20",
                         "indexer": "Indexeur fictif", "seeders": 8, "size": 8_000_000_000, "send_state": "pending"}]}]


class FauxLyco(Base):
    def _api(self, statut, data):
        """Comme le vrai lycostorrent (`@json_api`) : succès = `{"ok": true, "data": …}`, refus = `{"ok": false, "error"}`."""
        return self._rendre(statut, {"ok": True, "data": data} if statut < 400 else {"ok": False, **data})

    def _traiter(self, methode: str) -> None:
        corps = self._corps() if methode != "GET" else b""
        u = urlsplit(self.path)
        with verrou:
            if u.path == "/banc/etat":
                return self._rendre(200, {"envois": lyco["envois"], "demarrages": lyco["demarrages"],
                                          "propositions_envoyees": lyco["propositions_envoyees"], "veille_actions": lyco["veille_actions"]})
            if u.path == "/banc/expirer":
                lyco["recherches"].pop(json.loads(corps)["key"], None)
                return self._rendre(200, {})
            if self.headers.get("X-Api-Key") != CLE_LYCO:
                return self._rendre(302, b"", "text/html", Location=f"/login?next={u.path}")
            if u.path == "/api/lyco/trackers":
                return self._api(200, {"trackers": [{"id": "yggfictif", "label": "Tracker fictif A", "enabled": True},
                                                       {"id": "tpbfictif", "label": "Tracker fictif B", "enabled": True}]})
            if u.path == "/api/lyco/clients":
                return self._api(200, {"clients": [{"id": 1, "label": "qBittorrent fictif", "provider": "qbittorrent"}]})
            if u.path == "/api/lyco/search/start" and methode == "POST":
                d = json.loads(corps or b"{}")
                lyco["demarrages"].append(d)
                cle = f"rech-{len(lyco['demarrages'])}"
                lyco["recherches"][cle] = 0
                return self._api(200, {"key": cle})
            if u.path == "/api/lyco/search/results":
                cle = parse_qs(u.query).get("key", [""])[0]
                if cle not in lyco["recherches"]:
                    return self._api(200, {"status": "unknown", "running": False, "count": 0, "results": []})
                lyco["recherches"][cle] += 1
                if lyco["recherches"][cle] == 1:
                    return self._api(200, {"status": "running", "results": []})
                return self._api(200, {"status": "done", "results": RESULTATS})
            if u.path == "/api/lyco/download" and methode == "POST":
                d = json.loads(corps or b"{}")
                lyco["envois"].append(d)
                if d.get("client_id") != 1:
                    return self._api(404, {"ok": False, "error": "client inconnu"})
                return self._api(200, {"client": "qBittorrent fictif"})   # comme le vrai : {"client": label}
            if u.path == "/api/lyco/latest/modules":
                return self._api(200, {"modules": [{"id": "movies", "label": "Films", "media_type": "movie"}]})
            if u.path == "/api/lyco/latest/movies":
                return self._api(200, {"groups": NOUVEAUTES, "errors": [], "fallback": False, "cached": True})
            if u.path == "/api/lyco/discover/movies":
                return self._api(200, {"items": [{"tmdb_id": 77, "media_type": "movie", "title": "Nouveauté Fictive", "year": "2026", "vote": 7.1,
                                                  "poster_url": None, "torrent_count": 2}], "cached": True})
            if u.path == "/api/lyco/discover/torrents/movie/77":
                return self._api(200, {"torrents": NOUVEAUTES[0]["torrents"]})
            if u.path == "/api/lyco/veille/watches":
                return self._api(200, {"watches": VEILLES})
            if u.path.startswith("/api/lyco/veille/match/") and u.path.endswith("/send") and methode == "POST":
                mid = int(u.path.split("/")[-2])
                d = json.loads(corps or b"{}")
                m = next((x for w in VEILLES for x in w["matches"] if x["id"] == mid), None)
                if m is None:
                    return self._api(404, {"error": "Proposition introuvable.", "code": "NOT_FOUND"})
                if m["send_state"] == "done":
                    return self._api(409, {"error": "Proposition déjà envoyée.", "code": "CONFLICT"})
                m["send_state"] = "done"
                lyco["propositions_envoyees"].append({"id": mid, **d})
                return self._api(200, {"client": "qBittorrent fictif"})
            if u.path.startswith("/api/lyco/veille/") and methode == "POST":
                wid, action = int(u.path.split("/")[-2]), u.path.split("/")[-1]
                if wid not in {w["id"] for w in VEILLES}:
                    return self._api(404, {"error": "Veille introuvable.", "code": "NOT_FOUND"})
                lyco["veille_actions"].append((wid, action))
                if action == "check":
                    return self._api(200, {"busy": False, "found": False})
                VEILLES[0]["status"] = "paused" if action == "pause" else "active"
                return self._api(200, {"status": VEILLES[0]["status"]})
            return self._api(404, {"error": "introuvable"})

    def do_GET(self):
        self._traiter("GET")

    def do_POST(self):
        self._traiter("POST")


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 5002), FauxLyco).serve_forever, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", 8780), FauxSeedMover).serve_forever()
