"""
Parcours de bout en bout du RANGEMENT — étape 19 (docs/plan-integration-rangement-mails.md)
==========================================================================================
Carte → plan → lot rangé → annulé, joué en HTTP contre le backend (2 processus) et un worker
séparé (topologie de la prod), sur un bac à sable JETABLE monté en /mnt/media (volume docker).
Le client voit le même volume : chaque déplacement est contrôlé sur le disque, pas seulement en base.

Sans IA : le plan est calculé par les règles (`ia=false`), comme quand l'IA est en pause.
Sort en erreur au premier contrôle faux. Variables : API (défaut http://backend:8000).
"""

import os
import sys
import time

import httpx

API = os.environ.get("API", "http://backend:8000")
RACINE = "/mnt/media/media"
INV = "/api/inventaire"
http = httpx.Client(base_url=API, timeout=30)
compteur = 0

# Le bac à sable (créé par lancer.sh) et ce que les règles de départ doivent en faire.
ATTENDU = {
    "Films/Dark.S01E01.mkv": "Series/Dark/S01/Dark.S01E01.mkv",
    "roman.epub": "Ebook/roman.epub",
    "setup.exe": "00-A-TRIER/setup.exe",
}
IMMOBILES = ["Films/Le Film (2020)/film.mkv", "Series/Autre/e.mkv", "Ebook/livre.epub"]


def ok(condition: bool, quoi: str, detail: object = "") -> None:
    global compteur
    if not condition:
        print(f"[ÉCHEC] {quoi} {detail}")
        sys.exit(1)
    compteur += 1
    print(f"[OK] {quoi}")


def present(relatif: str) -> bool:
    return os.path.isfile(os.path.join(RACINE, relatif))


def attendre(quoi: str, test, delai: int = 120):
    """Rejoue `test()` jusqu'à une valeur vraie ; échoue au bout du délai."""
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        valeur = test()
        if valeur:
            return valeur
        time.sleep(1)
    ok(False, f"{quoi} : délai dépassé")


def job_fini(job_id: str) -> dict:
    """Attend la fin d'un job. ⚠️ `completed` ne veut pas dire réussi : on rend le résultat."""
    def fini():
        j = http.get(f"/api/jobs/{job_id}").json()
        return j if j["statut"] in ("completed", "failed", "cancelled") else None
    j = attendre(f"job {job_id}", fini, delai=180)
    ok(j["statut"] == "completed", f"job {job_id[:8]} terminé", j.get("erreur"))
    return j.get("resultat") or {}


def dernier_scan(emp_id: int) -> dict:
    for e in http.get(f"{INV}/etat").json()["emplacements"]:
        if e["id"] == emp_id:
            return e.get("dernier_scan") or {}
    return {}


def lot(emp_id: int, lot_id: str) -> dict:
    return next(x for x in http.get(f"{INV}/rangement/lots", params={"emplacement_id": emp_id}).json()["lots"]
                if x["id"] == lot_id)


# ─── 0. Réglages : racine autorisée, pas de ronde de nuit qui prendrait la file « fond » ─────────
r = http.put(f"{INV}/reglages", json={"inventaire_racine_autorisee": "/mnt/media", "inventaire_intervalle_min": "0"})
ok(r.status_code == 200, "réglages du rangement enregistrés", r.text[:200])
ok(http.post(f"{INV}/emplacements", json={"libelle": "hors", "racine": "/etc"}).status_code >= 400,
   "un emplacement hors de la racine autorisée est refusé")

# ─── 1. Emplacement + carte ─────────────────────────────────────────────────────────────────────
r = http.post(f"{INV}/emplacements", json={"libelle": "Média e2e", "racine": RACINE})
ok(r.status_code == 201, "emplacement déclaré", r.text[:200])
emp = r.json()["id"]
ok(http.post(f"{INV}/emplacements", json={"libelle": "bis", "racine": RACINE}).status_code == 409,
   "le même emplacement déclaré deux fois est refusé (409)")

r = http.post(f"{INV}/emplacements/{emp}/scan")
ok(r.status_code == 202, "scan lancé (job du worker)", r.text[:200])
job_fini(r.json()["job_id"])
ok(dernier_scan(emp).get("statut") == "termine", "scan terminé", dernier_scan(emp))
ok(dernier_scan(emp).get("nb_fichiers") == 6, "la carte compte les 6 fichiers du bac", dernier_scan(emp))

carte = http.get(f"{INV}/emplacements/{emp}/carte").json()
noms = {ligne["nom"] for ligne in carte["lignes"]}
ok({"Films", "Series", "Ebook", "roman.epub", "setup.exe"} <= noms, "carte : dossiers et fichiers de la racine", noms)
ok(carte["taille"] == 500 + 300 + 300 + 50 + 40 + 70, "carte : taille totale exacte", carte["taille"])
films = http.get(f"{INV}/emplacements/{emp}/carte", params={"chemin": "Films"}).json()
ok({ligne["nom"] for ligne in films["lignes"]} == {"Le Film (2020)", "Dark.S01E01.mkv"}, "carte : descente dans Films",
   films.get("lignes"))
ok(http.get(f"{INV}/emplacements/{emp}/carte", params={"chemin": "Inconnu"}).status_code == 404,
   "carte : un sous-dossier inconnu répond 404")

# ─── 2. Plan : modèle de départ, calcul par les règles, validation ──────────────────────────────
r = http.post(f"{INV}/plan/modele/{emp}")
ok(r.status_code == 200 and r.json()["regles_creees"] == 3, "plan de départ : dossiers + 3 règles", r.text[:300])

r = http.post(f"{INV}/plan/calcul/{emp}", params={"ia": "false"})
ok(r.status_code == 202, "calcul du plan lancé, sans IA", r.text[:200])
if r.json().get("job_id"):
    job_fini(r.json()["job_id"])


def proposees():
    p = http.get(f"{INV}/plan/propositions", params={"emplacement_id": emp, "statut": "proposee"}).json()
    return p["propositions"] if len(p["propositions"]) >= 3 else None


props = attendre("propositions du plan", proposees)
par_chemin = {p["chemin"]: p for p in props}
ok(set(ATTENDU) <= set(par_chemin), "le plan propose les 3 rangements attendus", sorted(par_chemin))
ok(par_chemin["Films/Dark.S01E01.mkv"]["destination"].startswith("Series"), "l'épisode part vers Series",
   par_chemin["Films/Dark.S01E01.mkv"])

# Rien n'a bougé tant que personne n'a validé ni rangé.
ok(all(present(k) for k in ATTENDU) and all(present(k) for k in IMMOBILES), "proposer ne déplace rien")

ids = [par_chemin[k]["id"] for k in ATTENDU]
r = http.post(f"{INV}/plan/propositions/valider", json={"emplacement_id": emp, "ids": ids})
ok(r.status_code == 200 and r.json()["validees"] == 3, "les 3 propositions validées", r.text[:200])

# ─── 3. Lot : aperçu, création, rangement ───────────────────────────────────────────────────────
r = http.post(f"{INV}/rangement/apercu", json={"emplacement_id": emp})
ok(r.status_code == 200 and r.json()["nb"] == 3, "aperçu : 3 opérations", r.text[:300])

r = http.post(f"{INV}/rangement/lots", json={"emplacement_id": emp, "libelle": "e2e"})
ok(r.status_code == 201 and r.json()["statut"] == "pret", "lot créé, prêt", r.text[:300])
lot_id = r.json()["id"]
ok(http.post(f"{INV}/rangement/lots/{lot_id}/annuler").status_code == 409, "annuler un lot pas encore rangé : 409")
ok(http.post(f"{INV}/rangement/lots/pas-un-uuid/appliquer").status_code in (404, 422), "lot inconnu : refusé")
ok(all(present(k) for k in ATTENDU), "créer le lot ne déplace rien")

r = http.post(f"{INV}/rangement/lots/{lot_id}/appliquer")
ok(r.status_code == 202, "rangement du lot lancé", r.text[:200])
job_fini(r.json()["job_id"])
attendre("lot rangé", lambda: lot(emp, lot_id)["statut"] in ("range", "partiel", "refuse"))
ok(lot(emp, lot_id)["statut"] == "range", "lot RANGÉ en entier", lot(emp, lot_id))
for avant, apres in ATTENDU.items():
    ok(not present(avant) and present(apres), f"disque : {avant} → {apres}")
ok(all(present(k) for k in IMMOBILES), "disque : les fichiers hors lot n'ont pas bougé")
ok(http.post(f"{INV}/rangement/lots/{lot_id}/appliquer").status_code == 409, "ranger deux fois le même lot : 409")

# ─── 4. Annulation ─────────────────────────────────────────────────────────────────────────────
# Le rangement relance un scan (file « fond », un job à la fois) : l'annulation passe derrière.
r = http.post(f"{INV}/rangement/lots/{lot_id}/annuler")
ok(r.status_code == 202, "annulation du lot lancée", r.text[:200])
job_fini(r.json()["job_id"])
attendre("lot annulé", lambda: lot(emp, lot_id)["statut"] in ("annule", "annule_partiel"), delai=180)
ok(lot(emp, lot_id)["statut"] == "annule", "lot ANNULÉ en entier", lot(emp, lot_id))
for avant, apres in ATTENDU.items():
    ok(present(avant) and not present(apres), f"disque : {apres} revenu en {avant}")
ok(all(present(k) for k in IMMOBILES), "disque : les fichiers hors lot sont intacts")

# ─── 5. L'ancien chemin d'application reste fermé ───────────────────────────────────────────────
ok(http.post("/api/organize/apply", json={}).status_code in (404, 405), "/api/organize/apply reste coupé")

print(f"RANGEMENT : {compteur} contrôles verts.")
