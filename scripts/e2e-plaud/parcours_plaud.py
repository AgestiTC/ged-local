"""
Parcours de bout en bout PLAUD — étape 6 (docs/plan-connecteur-plaud.md)
=========================================================================
Réglage → synchro → document trouvé par la recherche → écoute → action → tâche → mise à jour à la source → transcription
locale → suppression à la source. Joué en HTTP contre le backend (2 processus) et le worker, sur de faux services.
Réunions FICTIVES. Sort en erreur au premier contrôle faux. Variables : API, FAUX, COOKIE.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

API, FAUX = os.environ.get("API", "http://backend:8000"), os.environ.get("FAUX", "http://faux:3002")
CLE = "op_banc_fictif"
compteur = 0
http = httpx.Client(base_url=API, timeout=60, headers={"Cookie": f"matotheque_session={os.environ['COOKIE']}", "Origin": API})


def ok(condition, quoi: str, detail: object = "") -> None:
    global compteur
    if not condition:
        print(f"[ÉCHEC] {quoi} {detail}")
        sys.exit(1)
    compteur += 1
    print(f"[OK] {quoi}")


def attendre(quoi: str, test, delai: int = 90):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if valeur := test():
            return valeur
        time.sleep(1)
    ok(False, f"{quoi} : délai dépassé")


def job_fini(job_id: str) -> dict:
    def fini():
        j = http.get(f"/api/jobs/{job_id}").json()
        return j if j["statut"] in ("completed", "failed", "cancelled") else None
    j = attendre(f"job {job_id}", fini)
    ok(j["statut"] == "completed", "tâche terminée", j.get("erreur"))
    return j.get("resultat") or {}


def synchroniser() -> dict:
    return job_fini(http.post("/api/plaud/synchroniser").json()["job_id"])


def poser(ident: str, titre: str, texte: str | None, maj: str, actions=("Commander le pluviometre",)) -> None:
    t = {"source": "riffado", "language": "fr", "text": texte, "provider": "x", "model": "y"} if texte else None
    httpx.post(f"{FAUX}/banc/fiche", json={
        "id": ident, "title": titre, "created_at": "2026-12-01T09:00:00.000Z", "updated_at": maj,
        "recorded_at": "2026-12-01T09:00:00.000Z", "duration_ms": 600_000, "filesize_bytes": 1, "device": None,
        "has_transcription": bool(t), "has_summary": bool(t), "links": {}, "transcript": t, "transcripts": [t] if t else [],
        "summary": {"text": "Le pluviometre est choisi.", "action_items": list(actions), "key_points": ["Budget"]} if t else None})


def reunions() -> dict[str, dict]:
    return {e["titre"]: e for e in http.get("/api/plaud/enregistrements").json()["enregistrements"]}


def trouves(q: str) -> list[str]:
    return [x["id"] for x in http.get("/api/search", params={"q": q, "type": "text"}).json()["resultats"]]


# ─── Réglage ───────────────────────────────────────────────────────────────────────────────────────
ok(httpx.get(f"{API}/api/plaud/enregistrements").status_code == 401, "sans session : refusé")
r = http.put("/api/plaud/reglages", json={"url": "http://93.184.216.34", "cle": CLE})
ok(r.status_code == 400, "adresse publique refusée", r.text)
r = http.put("/api/plaud/reglages", json={"url": FAUX, "cle": "op_fausse", "intervalle_minutes": 0})
ok(r.status_code == 200 and "op_fausse" not in r.text, "réglage enregistré, clé jamais renvoyée", r.text)
t = http.post("/api/plaud/reglages/tester").json()
ok(not t["ok"] and t["reglages"]["dernier_etat"] == "cle_refusee", "mauvaise clé : dite clairement", t)
http.put("/api/plaud/reglages", json={"url": FAUX, "cle": CLE, "intervalle_minutes": 0})
for i in range(3):
    poser(f"r{i}", f"Réunion {i}", f"On parle du pluviometre numero{i}.", "v1")
ok(http.post("/api/plaud/reglages/tester").json()["ok"], "bonne clé : connexion réussie")

# ─── Synchronisation ───────────────────────────────────────────────────────────────────────────────
with ThreadPoolExecutor(8) as ex:
    rs = list(ex.map(lambda _: http.post("/api/plaud/synchroniser"), range(8)))
codes = sorted(r.status_code for r in rs)
ok(codes == [202] + [409] * 7, "huit clics sur deux processus : une seule synchronisation", codes)
bilan = job_fini(next(r for r in rs if r.status_code == 202).json()["job_id"])
ok(bilan.get("lus") == 3 and all(e["document_id"] for e in reunions().values()), "trois réunions, trois documents (pages suivies)", bilan)
doc = reunions()["Réunion 1"]["document_id"]
attendre("recherche", lambda: doc in trouves("numero1"))
ok(trouves("numero1") == [doc], "la recherche trouve la bonne réunion", trouves("numero1"))
d = http.get(f"/api/documents/{doc}").json()
ok(d["nom"] == "2026-12-01 Réunion 1.pdf", "document nommé par date et titre", d.get("nom"))
ok(synchroniser().get("lus") == 0, "rejouée : rien à relire")

# ─── Écoute ────────────────────────────────────────────────────────────────────────────────────────
eid = reunions()["Réunion 1"]["id"]
r = http.get(f"/api/plaud/enregistrements/{eid}/audio", headers={"Range": "bytes=44-299"})
ok(r.status_code == 206 and r.content == bytes(range(256)), "le son se lit par portions", r.status_code)

# ─── Action → tâche ────────────────────────────────────────────────────────────────────────────────
a = http.get(f"/api/plaud/enregistrements/{eid}").json()["actions"][0]
ok(httpx.get(f"{FAUX}/banc/etat").json()["taches"] == [], "aucune tâche sans clic")
with ThreadPoolExecutor(4) as ex:
    rs = list(ex.map(lambda _: http.post(f"/api/plaud/actions/{a['id']}/tache"), range(4)))
ok(all(x.status_code == 200 and x.json()["etat"] == "creee" for x in rs), "quatre clics en même temps acceptés", [x.text for x in rs])
taches = httpx.get(f"{FAUX}/banc/etat").json()["taches"]
ok(len(taches) == 1 and "SUMMARY:Commander le pluviometre" in taches[0], "une seule tâche sur le serveur", taches)
ok([x["titre"] for x in http.get("/api/taches").json()["taches"]] == ["Commander le pluviometre"], "une seule dans l'écran Tâches")

# ─── Mise à jour et suppression à la source ────────────────────────────────────────────────────────
poser("r1", "Réunion 1", "Finalement on prend un anemometre.", "v2")
ok(synchroniser().get("lus") == 1, "seule la réunion modifiée est relue")
attendre("recherche à jour", lambda: doc in trouves("anemometre"))
ok(len(reunions()) == 3 and reunions()["Réunion 1"]["document_id"] == doc, "document mis à jour, pas doublé")
ok(http.get("/api/documents").json()["total"] == 3, "trois documents dans la GED")
ok(http.get(f"/api/plaud/enregistrements/{eid}").json()["actions"][0]["etat"] == "creee", "l'action déjà traitée le reste")
httpx.post(f"{FAUX}/banc/supprimer", json={"id": "r0"})
synchroniser()
e = reunions()["Réunion 0"]
ok(e["presente"] is False and e["document_id"], "supprimée à la source : gardée ici, et signalée", e)

# ─── Sans transcription : Voxtral ──────────────────────────────────────────────────────────────────
poser("r9", "Sans texte", None, "v1")
synchroniser()
e = reunions()["Sans texte"]
ok(e["statut"] == "a_transcrire" and e["document_id"] is None, "sans transcription : pas de document vide", e)
job_fini(http.post(f"/api/plaud/enregistrements/{e['id']}/transcrire").json()["job_id"])
f = http.get(f"/api/plaud/enregistrements/{e['id']}").json()
ok(f["origine_texte"] == "voxtral" and "transcription locale" in f["transcription"] and f["document_id"], "Voxtral a transcrit", f)

print(f"PLAUD : {compteur} contrôles verts.")
