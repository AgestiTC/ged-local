"""
Parcours de bout en bout TÉLÉCHARGEMENTS — étape 8 (docs/plan-integration-lycostorrent-seedmover.md)
===================================================================================================
SeedMover : réglage → Tester → file/historique/règles → pause/reprise → annulation → règle (couper, essai, lancer) →
relève du worker vers la cloche (une seule fois) → 401 = reconnexion transparente → limite de connexions.
lycostorrent : clé refusée → bonne clé → recherche (sans adulte, sans lien d'indexeur au navigateur) → envoi au client
torrent (corps exact) → adulte refusé → recherche expirée (410).
Étape 7b : Nouveautés (lues, envoi par identifiant, repli sans guid), Découvrir, Veille (lue, vérifier, pause/reprise,
envoi d'une proposition puis 409 au second).
Joué en HTTP contre le backend (2 processus) et le worker, sur de faux services. Données FICTIVES.
Sort en erreur au premier contrôle faux. Variables : API, COOKIE (admin), COOKIE_MEMBRE (utilisateur).
"""
import os
import sys
import time

import httpx

API = os.environ.get("API", "http://backend:8000")
SM, LY = "http://seedmover:8780", "http://lyco:5002"
SECRET_SM, CLE_LYCO = "mdp-banc-fictif", "lyco_banc_fictif"
LIEN_INDEXEUR = "http://indexeur.fictif:9117/dl/fictif/?jackett_apikey=CLEINDEXEURFICTIVE&apikey=CLEINDEXEURFICTIVE&file=Serie"
compteur = 0


def client(cookie: str | None) -> httpx.Client:
    entetes = {"Origin": API}
    if cookie:
        entetes["Cookie"] = f"matotheque_session={cookie}"
    return httpx.Client(base_url=API, timeout=60, headers=entetes)


http, membre, anonyme = client(os.environ["COOKIE"]), client(os.environ["COOKIE_MEMBRE"]), client(None)


def ok(condition, quoi: str, detail: object = "") -> None:
    global compteur
    if not condition:
        print(f"[ÉCHEC] {quoi} {detail}")
        sys.exit(1)
    compteur += 1
    print(f"[OK] {quoi}")


def attendre(quoi: str, test, delai: int = 60):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if valeur := test():
            return valeur
        time.sleep(0.5)
    ok(False, f"{quoi} : délai dépassé")


def sm_etat() -> dict:
    return httpx.get(f"{SM}/banc/etat").json()


def ly_etat() -> dict:
    return httpx.get(f"{LY}/banc/etat").json()


def cloche() -> dict[str, list[dict]]:
    par_type: dict[str, list[dict]] = {}
    for n in http.get("/api/notifications", params={"limite": 200}).json()["notifications"]:
        par_type.setdefault(n["type"], []).append(n)
    return par_type


# ═══ SeedMover ═════════════════════════════════════════════════════════════════════════════════════
print("== SeedMover ==")
ok(anonyme.get("/api/telechargements/etat").status_code == 401, "sans session : refusé (401)")
ok(membre.get("/api/telechargements/etat").status_code == 403, "session d'un non-administrateur : refusée (403)")
r = http.put("/api/telechargements/reglages", json={"url": "http://93.184.216.34:8780", "compte": "banc", "secret": "x"})
ok(r.status_code == 400 and "réseau local" in r.text, "adresse publique refusée", r.text)
r = http.put("/api/telechargements/reglages", json={"url": SM, "compte": "banc", "secret": "mauvais-mdp"})
ok(r.status_code == 200 and "mauvais-mdp" not in r.text, "réglage enregistré, secret jamais renvoyé", r.text)
t = http.post("/api/telechargements/reglages/tester").json()
ok(not t["ok"] and t["reglages"]["dernier_etat"] == "refuse" and "mot de passe" in t["message"],
   "mauvais mot de passe : dit clairement", t)
r = http.put("/api/telechargements/reglages", json={"url": SM, "compte": "banc", "secret": SECRET_SM})
ok(r.status_code == 200 and SECRET_SM not in r.text, "bon mot de passe enregistré")
t = http.post("/api/telechargements/reglages/tester").json()
ok(t["ok"] and t["reglages"]["version"] == "0.10.0-banc" and t["reglages"]["session_ouverte"], "Tester : connexion réussie", t)

# ─── Lecture ───────────────────────────────────────────────────────────────────────────────────────
r = http.get("/api/telechargements/etat")
e = r.json()
ok(r.status_code == 200 and e["erreur"] is None, "écran Téléchargements lu", e)
ok([(x["id"], x["nom"], x["source"], x["destination"]) for x in e["file"]]
   == [(7, "Film.Fictif.2024.mkv", "Seedbox fictive", "NAS fictif")], "file : le transfert en cours, connexions nommées", e["file"])
ok([x["id"] for x in e["historique"]] == [3, 2, 1] and e["en_pause"] is False, "historique lu", e["historique"])
ok([(x["id"], x["nom"], x["active"]) for x in e["regles"]] == [(1, "Séries fictives", True)]
   and e["regles"][0]["destination"] == "NAS fictif › /video/Series", "règles lues", e["regles"])
ok("secret-a-ne-pas-relayer" not in r.text and "seedbox.fictif" not in r.text, "rien de « extra » des connexions relayé")

# La relève (worker, toutes les 3 s ici) a noté où en est l'historique : elle ne déverse pas le passé.
avant = sm_etat()["lectures_releve"]
attendre("première relève du worker", lambda: sm_etat()["lectures_releve"] >= avant + 2)
ok(not {"telechargements_termines", "telechargements_echecs"} & set(cloche()), "première relève : l'historique n'est pas déversé")

# ─── Actions ───────────────────────────────────────────────────────────────────────────────────────
ok(http.post("/api/telechargements/pause", json={"en_pause": True}).json() == {"en_pause": True}
   and sm_etat()["pause"] is True, "file mise en pause")
ok(http.get("/api/telechargements/etat").json()["en_pause"] is True, "l'écran voit la pause")
ok(http.post("/api/telechargements/pause", json={"en_pause": False}).json() == {"en_pause": False}
   and sm_etat()["pause"] is False, "file reprise")
r = http.post("/api/telechargements/transferts/7/annuler")
ok(r.status_code == 200 and r.json()["statut"] == "cancelled" and sm_etat()["file"] == [], "transfert annulé", r.text)
r = http.post("/api/telechargements/transferts/7/annuler")
ok(r.status_code == 502 and "Introuvable" in r.json()["detail"], "annuler un transfert disparu : refus lisible", r.text)
r = http.put("/api/telechargements/regles/1/active", json={"active": False})
ok(r.json() == {"id": 1, "active": False} and sm_etat()["regles"][0]["enabled"] is False, "règle coupée", r.text)
ok(http.get("/api/telechargements/etat").json()["regles"][0]["active"] is False, "l'écran voit la règle coupée")
r = http.post("/api/telechargements/regles/1/essai").json()
ok(r["erreur"] is None and [x["nom"] for x in r["elements"]] == ["Serie.Fictive.S01E02.mkv"], "essai à blanc", r)
r = http.post("/api/telechargements/regles/1/lancer").json()
ok(r == {"trouves": 1, "ajoutes": 1, "deja_vus": 0, "deja_presents": 0, "erreurs": []}, "lancer maintenant", r)
ecritures = [(m, c) for m, c, _ in sm_etat()["ecritures"]]
ok(ecritures == [("POST", "/api/transfer/pause"), ("POST", "/api/transfer/pause"), ("POST", "/api/transfer/7/cancel"),
                 ("POST", "/api/transfer/7/cancel"), ("PUT", "/api/auto-download/rules/1"),
                 ("POST", "/api/auto-download/rules/1/dry-run"), ("POST", "/api/auto-download/rules/1/run-now")],
   "chaque écriture portait le jeton CSRF de la session", ecritures)
ok(sm_etat()["ecritures"][4][2] == {"enabled": False}, "couper la règle n'envoie que « enabled »")
ok(sm_etat()["connexions"] == 2, "une seule session partagée (2 processus d'API + worker) : 2 connexions en tout",
   sm_etat()["connexions"])

# ─── Relève → cloche, une seule fois ───────────────────────────────────────────────────────────────
httpx.post(f"{SM}/banc/transferts")
n = attendre("cloche", lambda: (c := cloche()) and "telechargements_termines" in c and "telechargements_echecs" in c and c)
fini, echec = n["telechargements_termines"], n["telechargements_echecs"]
ok(len(fini) == 1 and fini[0]["titre"] == "1 téléchargement terminé" and "Serie.Fictive.S01E01.mkv" in fini[0]["contenu"]
   and fini[0]["lien"] == "/telechargements", "la cloche reçoit le terminé", fini)
ok(len(echec) == 1 and echec[0]["titre"] == "1 téléchargement en échec" and "Disque plein (fictif)" in echec[0]["contenu"],
   "la cloche reçoit l'échec, avec sa cause", echec)
ok("Ancien.Fictif" not in fini[0]["contenu"], "les anciens transferts ne sont pas signalés")
avant = sm_etat()["lectures_releve"]
attendre("trois relèves de plus", lambda: sm_etat()["lectures_releve"] >= avant + 3)
n2 = cloche()
ok([x["id"] for x in n2["telechargements_termines"]] == [fini[0]["id"]]
   and [x["id"] for x in n2["telechargements_echecs"]] == [echec[0]["id"]]
   and n2["telechargements_termines"][0]["created_at"] == fini[0]["created_at"],
   "relèves suivantes : rien de doublé ni de réécrit", n2)

# ─── 401 : session expirée chez SeedMover → reconnexion transparente ───────────────────────────────
avant = sm_etat()["connexions"]
httpx.post(f"{SM}/banc/expirer")
r = http.get("/api/telechargements/etat").json()
ok(r["erreur"] is None and r["regles"], "après un 401 : reconnexion transparente, écran lu", r)
ok(sm_etat()["connexions"] > avant, "une nouvelle connexion a bien été ouverte", sm_etat()["connexions"])
ok(http.post("/api/telechargements/pause", json={"en_pause": True}).status_code == 200
   and http.post("/api/telechargements/pause", json={"en_pause": False}).status_code == 200,
   "écriture après reconnexion : le nouveau jeton CSRF est utilisé")

# ─── Limite de connexions ──────────────────────────────────────────────────────────────────────────
httpx.post(f"{SM}/banc/limite", json={"limite": 0})
httpx.post(f"{SM}/banc/expirer")
r = http.get("/api/telechargements/etat").json()
ok(r["erreur"] and r["etat_connexion"] == "trop_de_connexions" and "minute" in r["erreur"],
   "limite de connexions atteinte : dite clairement", r)
httpx.post(f"{SM}/banc/limite", json={"limite": 5})
ok(http.get("/api/telechargements/etat").json()["erreur"] is None, "limite levée : l'écran se relit")

# ═══ lycostorrent ═════════════════════════════════════════════════════════════════════════════════
print("== lycostorrent ==")
ok(anonyme.get("/api/medias/trackers").status_code == 401, "sans session : refusé (401)")
ok(membre.get("/api/medias/trackers").status_code == 403, "session d'un non-administrateur : refusée (403)")
ok(membre.post("/api/medias/envoi", json={"cle": "x", "guid": "g", "client_id": "1"}).status_code == 403,
   "envoi par un non-administrateur : refusé (403)")
r = http.put("/api/medias/reglages", json={"url": LY, "cle": "cle-fausse"})
ok(r.status_code == 200 and "cle-fausse" not in r.text, "réglage enregistré, clé jamais renvoyée", r.text)
t = http.post("/api/medias/reglages/tester").json()
ok(not t["ok"] and t["reglages"]["dernier_etat"] == "refuse" and "pas accepté la clé" in t["message"],
   "mauvaise clé : « clé refusée », dit clairement", t)
http.put("/api/medias/reglages", json={"url": LY, "cle": CLE_LYCO})
t = http.post("/api/medias/reglages/tester").json()
trackers = http.get("/api/medias/trackers").json()["trackers"]
ok([x["id"] for x in trackers] == ["yggfictif", "tpbfictif"], "trackers interrogeables lus", trackers)
ok(t["ok"] and t["reglages"]["nb_trackers"] == len(trackers), "Tester : nombre de trackers interrogeables", t)
ok(http.get("/api/medias/clients").json()["clients"] == [{"id": "1", "label": "qBittorrent fictif", "provider": "qbittorrent"}],
   "clients torrent lus")

# ─── Recherche ─────────────────────────────────────────────────────────────────────────────────────
n_dem = len(ly_etat()["demarrages"])
r = http.post("/api/medias/recherche", json={"q": "Fictif", "cat": "adult"})
ok(r.status_code == 422 and len(ly_etat()["demarrages"]) == n_dem, "catégorie « adult » refusée (422), rien demandé", r.status_code)
r = http.post("/api/medias/recherche", json={"q": "  Fictif ", "cat": "video", "trackers": ["yggfictif"]})
cle = r.json()["cle"]
ok(r.status_code == 200 and cle and ly_etat()["demarrages"][-1] == {"q": "Fictif", "cat": "video", "trackers": ["yggfictif"]},
   "recherche lancée chez lycostorrent", ly_etat()["demarrages"])
ok(http.get(f"/api/medias/recherche/{cle}").json()["statut"] == "en_cours", "recherche en cours")
r = http.get(f"/api/medias/recherche/{cle}")
res = r.json()
ok(res["statut"] == "terminee" and [x["titre"] for x in res["resultats"]] == ["Film Fictif 2024 1080p", "Serie Fictive S01 1080p"],
   "résultats triés par sources, sans l'adulte", res)
ok(res["adultes_masques"] == 1, "un résultat adulte masqué")
ok("CLEINDEXEURFICTIVE" not in r.text and "/dl/fictif" not in r.text and "apikey" not in r.text.lower(),
   "le lien d'indexeur (et sa clé) n'atteint pas le navigateur", r.text)
par_guid = {x["guid"]: x for x in res["resultats"]}
ok(par_guid["g-magnet"]["lien"].startswith("magnet:") and par_guid["g-http"]["lien"] is None, "seul le magnet est relayé")

# ─── Envoi au client torrent ───────────────────────────────────────────────────────────────────────
r = http.post("/api/medias/envoi", json={"cle": cle, "guid": "g-http", "client_id": "1", "categorie": "Series"})
ok(r.status_code == 200 and r.json() == {"envoye": True, "client": "qBittorrent fictif"}, "résultat envoyé", r.text)
ok(ly_etat()["envois"] == [{"url": LIEN_INDEXEUR, "client_id": 1, "category": "Series"}],
   "lycostorrent reçoit exactement {url, client_id, category}", ly_etat()["envois"])
ok("CLEINDEXEURFICTIVE" not in r.text, "la réponse de l'envoi ne porte pas le lien")
r = http.post("/api/medias/envoi", json={"cle": cle, "guid": "g-adulte", "client_id": "1"})
ok(r.status_code == 422 and len(ly_etat()["envois"]) == 1, "envoi d'un résultat adulte refusé (422), rien envoyé", r.text)
r = http.post("/api/medias/envoi", json={"cle": cle, "guid": "g-http", "client_id": "1", "categorie": "../etc"})
ok(r.status_code == 422 and len(ly_etat()["envois"]) == 1, "catégorie illisible refusée (422)", r.status_code)
httpx.post(f"{LY}/banc/expirer", json={"key": cle})
r = http.post("/api/medias/envoi", json={"cle": cle, "guid": "g-http", "client_id": "1"})
ok(r.status_code == 410 and "expiré" in r.json()["detail"] and len(ly_etat()["envois"]) == 1,
   "recherche expirée : 410, rien envoyé", r.text)
ok(http.get("/api/medias/reglages").json()["reglages"]["dernier_etat"] == "ok", "lycostorrent reste « ok » après un refus fonctionnel")

# ═══ Nouveautés, Découvrir, Veille (étape 7b) ════════════════════════════════════════════════════
print("== Nouveautés, Découvrir, Veille ==")
SECRETS = ("CLEINDEXEURFICTIVE", "/dl/nouv", "apikey")
for chemin in ("/api/medias/nouveautes/modules", "/api/medias/nouveautes/movies", "/api/medias/decouvrir/movies", "/api/medias/veille"):
    ok(anonyme.get(chemin).status_code == 401, f"{chemin} : sans session refusé (401)")
    ok(membre.get(chemin).status_code == 403, f"{chemin} : non-administrateur refusé (403)")
ok(membre.post("/api/medias/veille/5/verifier").status_code == 403, "vérifier une veille : non-administrateur refusé (403)")
ok(http.get("/api/medias/nouveautes/modules").json()["modules"] == [{"id": "movies", "label": "Films", "media_type": "movie"}],
   "modules de Nouveautés lus")
r = http.get("/api/medias/nouveautes/movies")
g = r.json()["groupes"][0]
ok(r.status_code == 200 and g["titre"] == "Nouveauté Fictive" and len(g["torrents"]) == 2, "Nouveautés lues, adulte écarté", r.text)
ok(not any(sec in r.text.lower() or sec in r.text for sec in SECRETS), "aucun lien d'indexeur ni clé vers le navigateur (Nouveautés)")
ok("affiche" not in g and "image.tmdb.org" not in r.text, "aucune affiche relayée")
ok(g["torrents"][0]["guid"].startswith("i-"), "identifiant = empreinte « indexeur|guid »", g["torrents"][0]["guid"])
ok(g["torrents"][0]["lien"].startswith("magnet:") and g["torrents"][1]["lien"] is None and g["torrents"][1]["guid"].startswith("h-"),
   "magnet relayé, lien d'indexeur remplacé par une empreinte", g["torrents"])
avant = len(ly_etat()["envois"])
r = http.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": g["torrents"][1]["guid"], "client_id": "1", "categorie": "Films"})
ok(r.status_code == 200 and r.json() == {"envoye": True, "client": "qBittorrent fictif"}, "torrent des Nouveautés envoyé (identifiant = empreinte)", r.text)
ok(ly_etat()["envois"][avant:] == [{"url": "http://indexeur.fictif:9117/dl/nouv/?apikey=CLEINDEXEURFICTIVE&file=Nouv", "client_id": 1, "category": "Films"}],
   "lycostorrent reçoit le vrai lien, relu côté serveur", ly_etat()["envois"][avant:])
ok(not any(sec in r.text for sec in SECRETS), "la réponse de l'envoi ne porte pas le lien")
r = http.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "n-adulte", "client_id": "1"})
ok(r.status_code in (404, 422) and len(ly_etat()["envois"]) == avant + 1, "torrent adulte : refusé, rien envoyé", r.text)
r = http.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "inconnu", "client_id": "1"})
ok(r.status_code == 404 and len(ly_etat()["envois"]) == avant + 1, "torrent introuvable : 404, rien envoyé", r.text)
r = http.get("/api/medias/decouvrir/movies")
ok(r.status_code == 200 and r.json()["items"][0]["tmdb_id"] == 77 and r.json()["en_cache"] is True, "Découvrir : grille lue", r.text)
r = http.get("/api/medias/decouvrir/torrents/movie/77")
ok(r.status_code == 200 and len(r.json()["torrents"]) == 2 and not any(sec in r.text for sec in SECRETS), "Découvrir : torrents lus, sans lien d'indexeur")

r = http.get("/api/medias/veille")
v = r.json()["veilles"][0]
ok(r.status_code == 200 and v["titre"] == "Veille Fictive" and [(p["id"], p["envoyee"]) for p in v["propositions"]] == [(51, False)],
   "veille lue avec sa proposition", r.text)
ok(http.post("/api/medias/veille/5/verifier").json() == {"occupe": False, "trouve": False}, "vérifier maintenant")
ok(http.post("/api/medias/veille/5/pause").json() == {"statut": "paused"}
   and http.post("/api/medias/veille/5/reprise").json() == {"statut": "active"}
   and ly_etat()["veille_actions"] == [[5, "check"], [5, "pause"], [5, "resume"]], "pause puis reprise", ly_etat()["veille_actions"])
ok(http.post("/api/medias/veille/99/pause").status_code == 404, "veille inconnue : 404")
r = http.post("/api/medias/veille/propositions/51/envoi", json={"client_id": "1", "categorie": "Films"})
ok(r.status_code == 200 and r.json() == {"envoye": True, "client": "qBittorrent fictif"}
   and ly_etat()["propositions_envoyees"] == [{"id": 51, "client_id": 1, "category": "Films"}], "proposition envoyée", r.text)
r = http.post("/api/medias/veille/propositions/51/envoi", json={"client_id": "1"})
ok(r.status_code == 409 and "déjà" in r.json()["detail"] and len(ly_etat()["propositions_envoyees"]) == 1,
   "second envoi : 409 lisible, rien de plus envoyé", r.text)
ok(http.get("/api/medias/veille").json()["veilles"][0]["propositions"][0]["envoyee"] is True, "la proposition apparaît « envoyée »")
r = http.post("/api/medias/veille/propositions/999/envoi", json={"client_id": "1"})
ok(r.status_code == 404, "proposition inconnue : 404", r.text)
ok(http.get("/api/medias/reglages").json()["reglages"]["dernier_etat"] == "ok", "lycostorrent reste « ok » après les refus fonctionnels")

print(f"TÉLÉCHARGEMENTS : {compteur} contrôles verts.")
