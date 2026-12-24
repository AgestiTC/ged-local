"""
Parcours de bout en bout des MAILS — étape 19 (docs/plan-integration-rangement-mails.md)
=====================================================================================
Compte mail → relève → lecture → brouillon → envoi SMTP → pièce jointe vers la GED, joué en HTTP
contre le backend (2 processus) et le worker séparé, avec un VRAI serveur IMAP/SMTP jetable
(GreenMail, TLS auto-signé). Comptes et contenus FICTIFS.

Les boîtes sont personnelles : il faut une session. lancer.sh en crée une en base (comme
`tests/test_acces_modules_rangement_mails.py`) et passe le jeton du cookie dans COOKIE. Toute
écriture porte l'Origin du backend (contrôle CSRF).

L'IA n'est pas appelée : le brouillon est écrit à la main (« ✨ Rédiger » demande Ollama, et
n'envoie rien de toute façon). Sort en erreur au premier contrôle faux.
Variables : API (défaut http://backend:8000), COOKIE, IMAP_HOTE (défaut greenmail).
"""

import email
import email.policy
import email.utils
import imaplib
import os
import re
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage

import httpx

API = os.environ.get("API", "http://backend:8000")
COOKIE = os.environ["COOKIE"]
HOTE = os.environ.get("IMAP_HOTE", "greenmail")
MOI, BOB = "e2e@mato.test", "bob@mato.test"
SECRET = "secret-e2e"
PDF = b"%PDF-1.4\n% facture fictive e2e\n" + b"0" * 4000 + b"\n%%EOF\n"
compteur = 0

http = httpx.Client(base_url=API, timeout=60,
                    headers={"Cookie": f"matotheque_session={COOKIE}", "Origin": API})
anonyme = httpx.Client(base_url=API, timeout=30)


def ok(condition: bool, quoi: str, detail: object = "") -> None:
    global compteur
    if not condition:
        print(f"[ÉCHEC] {quoi} {detail}")
        sys.exit(1)
    compteur += 1
    print(f"[OK] {quoi}")


def attendre(quoi: str, test, delai: int = 90):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        valeur = test()
        if valeur:
            return valeur
        time.sleep(1)
    ok(False, f"{quoi} : délai dépassé")


def job_fini(job_id: str) -> dict:
    def fini():
        j = http.get(f"/api/jobs/{job_id}").json()
        return j if j["statut"] in ("completed", "failed", "cancelled") else None
    j = attendre(f"job {job_id}", fini)
    ok(j["statut"] == "completed", f"job {job_id[:8]} terminé", j.get("erreur"))
    return j.get("resultat") or {}


def imap(login: str) -> imaplib.IMAP4_SSL:
    """Accès direct au serveur, pour contrôler ce que Matothèque y a vraiment fait."""
    c = imaplib.IMAP4_SSL(HOTE, 3993, ssl_context=ssl._create_unverified_context())
    c.login(login, SECRET)
    return c


def messages(login: str, dossier: str = "INBOX") -> list[EmailMessage]:
    c = imap(login)
    typ, _ = c.select(f'"{dossier}"', readonly=True)
    if typ != "OK":
        c.logout()
        return []
    _, data = c.search(None, "ALL")
    rendus = []
    for num in data[0].split():
        _, corps = c.fetch(num, "(BODY.PEEK[])")  # PEEK : ne pas marquer lu en contrôlant
        rendus.append(email.message_from_bytes(corps[0][1], policy=email.policy.default))
    c.logout()
    return rendus


def texte_de(m: EmailMessage) -> str:
    corps = m.get_body(preferencelist=("plain",))
    return corps.get_content() if corps else ""


# ─── 0. Préparation côté serveur : Bob écrit à e2e, avec une facture en PDF ─────────────────────
c = imap("e2e")
c.create('"Sent"')          # GreenMail n'a pas de dossier Envoyés : la copie de l'envoi doit y arriver
# Dossiers du serveur (plan mails-ecrire-boite, étape 1) : un dossier, un sous-dossier (avec le délimiteur que le
# serveur annonce), une corbeille ; un mail est déposé directement dans « Factures ».
_t, lignes_list = c.list()
DELIM = (re.search(rb'\)\s+"(.)"\s+', lignes_list[0] or b"") or [None, b"/"])[1]
DELIM = DELIM.decode() if isinstance(DELIM, bytes) else "/"
SOUS_DOSSIER = f"Factures{DELIM}2026"
for nom in ("Factures", SOUS_DOSSIER, "Trash"):
    c.create(f'"{nom}"')
classe = EmailMessage()
classe["From"], classe["To"], classe["Subject"] = BOB, MOI, "Facture classée"
classe["Message-ID"] = "<classee-e2e@mato.test>"
classe["Date"] = email.utils.formatdate(localtime=True)
classe.set_content("Déjà rangée dans Factures par la personne.")
c.append('"Factures"', "", None, classe.as_bytes())
c.logout()
m = EmailMessage()
m["From"], m["To"], m["Subject"] = BOB, MOI, "Facture de novembre"
m["Message-ID"] = "<facture-e2e@mato.test>"
m["Date"] = email.utils.formatdate(localtime=True)
m.set_content("Bonjour,\nVoici la facture de novembre.\nBob")
m.add_attachment(PDF, maintype="application", subtype="pdf", filename="facture-novembre.pdf")
with smtplib.SMTP(HOTE, 3025) as s:
    s.send_message(m)
ok(len(attendre("mail de Bob livré", lambda: messages("e2e"))) == 1,
   "serveur : le mail de Bob est dans la boîte de réception")

# ─── 1. Accès : les boîtes sont personnelles ────────────────────────────────────────────────────
ok(anonyme.get("/api/mail/comptes").status_code == 401, "sans session : les mails sont fermés (401)")
r = httpx.post(f"{API}/api/mail/comptes", json={}, headers={"Cookie": f"matotheque_session={COOKIE}"})
ok(r.status_code == 403, "écriture sans Origin : refusée (CSRF)", r.status_code)

# ─── 2. Compte mail ────────────────────────────────────────────────────────────────────────────
compte = {
    "libelle": "Boîte e2e", "adresse": MOI, "identifiant": "e2e", "secret": SECRET,
    "imap_hote": HOTE, "imap_port": 3993, "imap_chiffrement": "ssl", "imap_verifier_tls": False,
    "smtp_hote": HOTE, "smtp_port": 3465, "smtp_chiffrement": "ssl", "fenetre_jours": 7,
}
r = http.post("/api/mail/comptes", json={**compte, "secret": "mauvais"})
ok(r.status_code == 422, "mauvais mot de passe : refusé", r.text[:200])
ok(http.get("/api/mail/comptes").json()["comptes"] == [], "rien n'est enregistré après l'échec")
r = http.post("/api/mail/comptes", json=compte)
ok(r.status_code == 201, "boîte ajoutée (IMAP et SMTP testés avant l'enregistrement)", r.text[:300])
cid = r.json()["id"]
ok(r.json()["secret_defini"] and "secret" not in r.json(), "le mot de passe n'est jamais renvoyé")
ok(http.post(f"/api/mail/comptes/{cid}/tester").json()["ok"] is True, "test de connexion de la boîte : vert")

# ─── 3. Relève ─────────────────────────────────────────────────────────────────────────────────
r = http.post(f"/api/mail/comptes/{cid}/relever")
ok(r.status_code == 200 and r.json().get("en_file"), "relève mise en file (worker)", r.text[:200])
if r.json().get("job_id"):
    job_fini(r.json()["job_id"])
liste = attendre("mail relevé", lambda: http.get("/api/mail/messages", params={"compte_id": cid}).json()["messages"])
ok(len(liste) == 1, "un mail relevé", liste)
mail = liste[0]
ok(mail["objet"] == "Facture de novembre" and BOB in mail["expediteur"], "en-têtes relevés", mail)
ok(mail["a_pj"] and not mail["lu"], "pièce jointe signalée, mail non lu", mail)
# Structure lue (BODYSTRUCTURE) : sans elle, la PJ n'est jamais proposée au rangement (défaut du 03/12).
ok(mail["nb_pj"] == 1, "structure du mail lue : une pièce jointe comptée", mail)

# ─── 4. Lecture ────────────────────────────────────────────────────────────────────────────────
r = http.get(f"/api/mail/messages/{mail['id']}")
ok(r.status_code == 200, "mail ouvert", r.text[:200])
contenu = r.json()["contenu"]
ok("Voici la facture de novembre" in (contenu.get("texte") or ""), "corps relu depuis le serveur", contenu.get("texte"))
ok([p["nom"] for p in contenu["pieces"]] == ["facture-novembre.pdf"], "pièce jointe listée", contenu["pieces"])
c = imap("e2e")
c.select("INBOX", readonly=True)
_, drapeaux = c.fetch(b"1", "(FLAGS)")
c.logout()
ok(b"\\Seen" in drapeaux[0], "serveur : le mail est marqué lu après ouverture", drapeaux)

# ─── 5. Réponse : préparation, brouillon, envoi ────────────────────────────────────────────────
prep = http.get(f"/api/mail/messages/{mail['id']}/reponse", params={"mode": "repondre"}).json()
ok(BOB in prep["a"] and prep["objet"].lower().startswith("re"), "réponse préparée : destinataire et objet", prep)
ok(prep["envoi_possible"] is True, "envoi possible (SMTP réglé)", prep)
texte = "Bonjour Bob,\nBien reçu, merci.\n— e2e"
formulaire = {"a": prep["a"], "objet": prep["objet"], "texte": texte, "mode": "repondre"}

r = http.post(f"/api/mail/messages/{mail['id']}/reponse/brouillon", data={**formulaire, "texte": ""})
ok(r.status_code == 422, "brouillon vide : refusé", r.status_code)
r = http.post(f"/api/mail/messages/{mail['id']}/reponse/brouillon", data=formulaire)
ok(r.status_code == 200, "brouillon enregistré", r.text[:200])
dossier_brouillons = r.json()["dossier"]
brouillons = messages("e2e", dossier_brouillons)
ok(len(brouillons) == 1 and "Bien reçu" in texte_de(brouillons[0]),
   f"serveur : le brouillon est dans « {dossier_brouillons} »", len(brouillons))
ok(len(messages("bob")) == 0, "un brouillon n'envoie rien")

r = http.post(f"/api/mail/messages/{mail['id']}/reponse/envoyer", data=formulaire)
ok(r.status_code == 200 and r.json()["envoye"] is True, "réponse ENVOYÉE", r.text[:300])
ok(r.json()["copie"] == "Sent", "copie déposée dans Envoyés", r.json())
reponse = attendre("réponse reçue par Bob", lambda: messages("bob"))[0]
ok(reponse["In-Reply-To"] == "<facture-e2e@mato.test>", "la réponse suit la conversation (In-Reply-To)",
   reponse["In-Reply-To"])
ok(MOI in reponse["From"] and "Bien reçu" in texte_de(reponse), "expéditeur et texte conformes", reponse["From"])
ok(len(messages("e2e", "Sent")) == 1, "serveur : une copie dans Envoyés")
statut = http.get("/api/mail/messages", params={"compte_id": cid}).json()["messages"][0]["statut"]
ok(statut == "traite", "le mail d'origine passe « traité »", statut)

journal = http.get("/api/audit", params={"action": "mail_envoi"})
ok(journal.status_code == 200 and BOB in journal.text, "journal : l'envoi est tracé", journal.text[:300])
ok("Bien reçu" not in journal.text, "journal : jamais le corps du mail")

# ─── 6. Pièce jointe vers la GED ───────────────────────────────────────────────────────────────
r = http.post("/api/scan/profils", json={"nom": "Mails e2e", "destination": "/docs/mails", "prive": False})
ok(r.status_code in (200, 201), "profil de rangement créé", r.text[:200])
profil = r.json()["id"]
pieces = attendre("pièce inventoriée", lambda: http.get(
    "/api/mail/pieces", params={"mail_id": mail["id"]}).json()["pieces"])
ok(len(pieces) == 1 and pieces[0]["nom"] == "facture-novembre.pdf", "pièce jointe inventoriée", pieces)
r = http.post(f"/api/mail/pieces/{pieces[0]['id']}/ranger", json={})
ok(r.status_code == 400, "ranger sans profil (et sans proposition IA) : refusé", r.status_code)
r = http.post(f"/api/mail/pieces/{pieces[0]['id']}/ranger", json={"profil_id": profil})
ok(r.status_code == 202, "rangement de la pièce lancé", r.text[:200])
job_fini(r.json()["job_id"])
piece = attendre("pièce rangée", lambda: next(
    (p for p in http.get("/api/mail/pieces", params={"mail_id": mail["id"]}).json()["pieces"]
     if p["statut"] == "range"), None))
ok(piece["document_id"], "la pièce est un document de la GED", piece)
ok((piece["chemin"] or "").startswith("/docs/mails/") and piece["chemin"].endswith(".pdf"),
   "fichier rangé sous le profil", piece["chemin"])
doc = http.get(f"/api/documents/{piece['document_id']}")
ok(doc.status_code == 200 and doc.json().get("source") == "mail", "fiche GED créée, source « mail »", doc.text[:300])

# ─── 7. Dossiers du serveur, en lecture (plan mails-ecrire-boite, étape 1) ─────────────────────
dossiers = http.get("/api/mail/dossiers", params={"compte_id": cid}).json()["dossiers"]
par_nom = {d["nom"]: d for d in dossiers}
ok({"INBOX", "Factures", SOUS_DOSSIER, "Trash", "Sent"} <= set(par_nom), "l'arbre du serveur est relevé", sorted(par_nom))
ok(par_nom["INBOX"]["suivi"] and par_nom["INBOX"]["toujours_suivi"] and par_nom["INBOX"]["usage"] == "inbox",
   "la réception est toujours suivie", par_nom["INBOX"])
ok(par_nom[SOUS_DOSSIER]["parent_nom"] == "Factures" and par_nom[SOUS_DOSSIER]["libelle"] == "2026",
   "le sous-dossier est sous son parent", par_nom[SOUS_DOSSIER])
ok(not par_nom["Factures"]["suivi"] and par_nom["Factures"]["nb"] == 0, "un dossier non coché n'est pas relevé", par_nom["Factures"])
print(f"   (attribut de la corbeille annoncé par le serveur : {par_nom['Trash']['usage']!r})")
ok(http.get("/api/mail/messages", params={"dossier": par_nom["Factures"]["id"]}).json()["total"] == 0,
   "le filtre sur un dossier non suivi ne montre rien")
r = http.patch(f"/api/mail/dossiers/{par_nom['INBOX']['id']}", json={"suivi": False})
ok(r.status_code == 400, "la réception ne se décoche pas", r.status_code)
r = http.patch(f"/api/mail/dossiers/{par_nom['Factures']['id']}", json={"suivi": True})
ok(r.status_code == 200 and r.json()["dossier"]["suivi"] is True and r.json()["releve_lancee"] is True,
   "« suivre Factures » : coché, relève lancée", r.text[:200])
classes = attendre("mails de Factures relevés", lambda: http.get(
    "/api/mail/messages", params={"dossier": par_nom["Factures"]["id"]}).json()["messages"])
ok([m["objet"] for m in classes] == ["Facture classée"], "le mail du dossier est relevé, sous ce dossier", classes)
principale = http.get("/api/mail/messages", params={"compte_id": cid}).json()
ok([m["objet"] for m in principale["messages"]] == ["Facture de novembre"],
   "la vue principale reste la réception", [m["objet"] for m in principale["messages"]])
ok(http.get("/api/mail/tableau", params={"compte_id": cid}).json()["compteurs"]["total"] == 1,
   "les tuiles ne comptent pas le dossier suivi")
d = {d["nom"]: d for d in http.get("/api/mail/dossiers", params={"compte_id": cid}).json()["dossiers"]}
ok(d["Factures"]["nb"] == 1 and d["Factures"]["non_lus"] == 1, "compteur du dossier suivi", d["Factures"])
r = http.patch(f"/api/mail/dossiers/{par_nom['Factures']['id']}", json={"suivi": False})
ok(r.status_code == 200 and r.json()["dossier"]["nb"] == 0, "décoché : ses mails quittent Matothèque", r.text[:200])
ok(len(messages("e2e", "Factures")) == 1, "serveur : le mail est toujours dans Factures (rien n'est écrit sur la boîte)")

# ─── 8. Écrire dans la boîte : déplacer un mail, gérer les dossiers (plan mails-ecrire-boite, étape 3) ───
def message_ids(dossier: str) -> set[str]:
    return {m["Message-ID"] for m in messages("e2e", dossier)}


ok(message_ids("INBOX") == {"<facture-e2e@mato.test>"}, "serveur, avant : la facture est dans la réception")
r = http.post("/api/mail/messages/deplacer", json={"ids": [mail["id"]], "dossier_id": par_nom["Factures"]["id"]})
ok(r.status_code == 200 and r.json()["deplaces"] == 1, "« Déplacer vers Factures » : fait", r.text[:300])
ok(r.json()["dossier"]["suivi"] is True, "le dossier cible devient suivi (B5)", r.json()["dossier"])
suite = r.json()["actions"][0]
ok(suite["action"] == "classer_dossier" and suite["etat"] == "faite" and suite["mode"] == "manuel",
   "journalisé : classer_dossier, faite, manuel", suite)
ok(message_ids("INBOX") == set() and "<facture-e2e@mato.test>" in message_ids("Factures"),
   "serveur : le mail est passé de la réception à Factures, même Message-ID")
dans_factures = http.get("/api/mail/messages", params={"dossier": par_nom["Factures"]["id"]}).json()["messages"]
ok(any(m["id"] == mail["id"] for m in dans_factures), "le cache suit (même ligne, nouveau dossier) grâce à COPYUID",
   [(m["objet"], m["id"] == mail["id"]) for m in dans_factures])
ok(http.get("/api/mail/messages", params={"compte_id": cid}).json()["total"] == 0, "la vue principale ne le montre plus")
r = http.post(f"/api/mail/actions/{suite['id']}/annuler")
ok(r.status_code == 200 and r.json()["etat"] == "annulee", "Annuler le classement", r.text[:300])
ok(message_ids("INBOX") == {"<facture-e2e@mato.test>"} and "<facture-e2e@mato.test>" not in message_ids("Factures"),
   "serveur : le mail est revenu dans la réception, même Message-ID")
principale = http.get("/api/mail/messages", params={"compte_id": cid}).json()["messages"]
ok([m["id"] for m in principale] == [mail["id"]], "la vue principale le montre à nouveau, même ligne", [m["objet"] for m in principale])
ok(http.post(f"/api/mail/actions/{suite['id']}/annuler").status_code == 409, "annuler deux fois : refusé")
# Une relève après l'aller-retour ne double rien (le mail a changé d'UID, sa ligne est déjà en cache).
r = http.post(f"/api/mail/comptes/{cid}/relever")
job_fini(r.json()["job_id"])
ok(http.get("/api/mail/messages", params={"compte_id": cid}).json()["total"] == 1, "après relève : toujours un seul mail dans la réception")
ok([m["objet"] for m in http.get("/api/mail/messages", params={"dossier": par_nom["Factures"]["id"]}).json()["messages"]] == ["Facture classée"],
   "après relève : Factures (suivi) ne contient que sa facture classée")
# Dossiers : créer un sous-dossier (nom accentué → UTF-7 modifié sur le serveur), renommer, supprimer.
r = http.post("/api/mail/dossiers", json={"compte_id": cid, "libelle": "Devis", "parent_id": par_nom["Factures"]["id"]})
ok(r.status_code == 201 and r.json()["dossier"]["nom"] == f"Factures{DELIM}Devis", "sous-dossier créé", r.text[:300])
devis = r.json()["dossier"]
_t, lignes_list = imap("e2e").list()
ok(any(f'"Factures{DELIM}Devis"'.encode() in (ligne or b"") for ligne in lignes_list), "serveur : le sous-dossier existe", lignes_list)
r = http.patch(f"/api/mail/dossiers/{devis['id']}", json={"libelle": "Devis signés"})
ok(r.status_code == 200 and r.json()["dossier"]["nom"] == f"Factures{DELIM}Devis sign&AOk-s"
   and r.json()["dossier"]["libelle"] == "Devis signés", "renommé, accent en UTF-7 modifié", r.text[:300])
_t, lignes_list = imap("e2e").list()
ok(any(f'"Factures{DELIM}Devis sign&AOk-s"'.encode() in (ligne or b"") for ligne in lignes_list), "serveur : renommé", lignes_list)
ok(http.patch(f"/api/mail/dossiers/{par_nom['INBOX']['id']}", json={"libelle": "Boîte"}).status_code == 400, "la réception ne se renomme pas")
ok(http.delete(f"/api/mail/dossiers/{par_nom['Factures']['id']}").status_code == 409, "un dossier non vide ne se supprime pas")
ok(http.delete(f"/api/mail/dossiers/{par_nom['INBOX']['id']}").status_code == 400, "la réception ne se supprime pas")
r = http.delete(f"/api/mail/dossiers/{devis['id']}")
ok(r.status_code == 200, "le sous-dossier vide est supprimé", r.text[:300])
_t, lignes_list = imap("e2e").list()
ok(not any(b"Devis" in (ligne or b"") for ligne in lignes_list), "serveur : le sous-dossier n'existe plus", lignes_list)
ok(len(messages("e2e", "Factures")) == 1 and len(messages("e2e", "INBOX")) == 1, "serveur, à la fin : rien d'autre n'a bougé")

# ─── 9. Corbeille et suppression définitive (plan mails-ecrire-boite, étape 4, B1) ─────────────
def envoyer(objet: str, message_id: str, pj: bool, *, de: str = BOB, quand: float | None = None,
            entetes: dict[str, str] | None = None) -> None:
    e = EmailMessage()
    e["From"], e["To"], e["Subject"], e["Message-ID"] = de, MOI, objet, message_id
    e["Date"] = email.utils.formatdate(quand, localtime=True)
    for nom, valeur in (entetes or {}).items():
        e[nom] = valeur
    e.set_content(f"{objet}, de Bob.")
    if pj:
        e.add_attachment(PDF, maintype="application", subtype="pdf", filename="devis.pdf")
    with smtplib.SMTP(HOTE, 3025) as s:
        s.send_message(e)


d = {d["nom"]: d for d in http.get("/api/mail/dossiers", params={"compte_id": cid}).json()["dossiers"]}
ok(d["Trash"]["usage"] == "trash", "la corbeille est reconnue par son NOM (GreenMail n'annonce pas \\Trash)", d["Trash"])
corbeille = d["Trash"]
# « Supprimer » = corbeille du serveur, journalisé, visible sous la corbeille (suivie), annulable.
r = http.post("/api/mail/messages/supprimer", json={"ids": [mail["id"]]})
ok(r.status_code == 200 and r.json()["supprimes"] == 1 and r.json()["dossier"]["usage"] == "trash", "« Supprimer » : mis à la corbeille du serveur", r.text[:300])
suite = r.json()["actions"][0]
ok(suite["action"] == "supprimer" and suite["etat"] == "faite" and suite["mode"] == "manuel", "journalisé : supprimer, faite, manuel", suite)
ok(message_ids("INBOX") == set() and message_ids("Trash") == {"<facture-e2e@mato.test>"}, "serveur : le mail est dans Trash, même Message-ID")
ok(http.get("/api/mail/messages", params={"compte_id": cid}).json()["total"] == 0, "la vue principale ne le montre plus")
ok([m["id"] for m in http.get("/api/mail/messages", params={"dossier": corbeille["id"]}).json()["messages"]] == [mail["id"]],
   "la corbeille (devenue suivie) le montre, même ligne")
r = http.post("/api/mail/messages/restaurer", json={"ids": [mail["id"]]})
ok(r.status_code == 200 and r.json() == {"restaures": 1}, "« Restaurer »", r.text[:300])
ok(message_ids("INBOX") == {"<facture-e2e@mato.test>"} and message_ids("Trash") == set(), "serveur : revenu dans la réception")
# Deux mails de plus : un devis avec une pièce jointe (jamais rangée) et une pub sans pièce.
envoyer("Devis de Bob", "<devis-e2e@mato.test>", pj=True)
envoyer("Pub de Bob", "<pub-e2e@mato.test>", pj=False)
attendre("mails livrés", lambda: len(messages("e2e")) == 3)
job_fini(http.post(f"/api/mail/comptes/{cid}/relever").json()["job_id"])
par_objet = {m["objet"]: m for m in http.get("/api/mail/messages", params={"compte_id": cid}).json()["messages"]}
ok(set(par_objet) == {"Facture de novembre", "Devis de Bob", "Pub de Bob"}, "les trois mails sont relevés", sorted(par_objet))
devis, pub = par_objet["Devis de Bob"], par_objet["Pub de Bob"]
r = http.post("/api/mail/messages/supprimer", json={"ids": [mail["id"], devis["id"], pub["id"]]})
ok(r.status_code == 200 and r.json()["supprimes"] == 3, "la sélection part à la corbeille", r.text[:200])
ok(len(message_ids("Trash")) == 3 and message_ids("INBOX") == set(), "serveur : les trois sont dans Trash")
# Définitif : jamais hors de la corbeille ; texte SUPPRIMER dès deux ; une pièce jointe non rangée (et pas d'archive) bloque.
# « Facture classée » a une nouvelle ligne de cache depuis que Factures est redevenu suivi (étape 3) : la relire.
classee = http.get("/api/mail/messages", params={"dossier": par_nom["Factures"]["id"]}).json()["messages"][0]
r = http.post("/api/mail/messages/supprimer-definitivement", json={"ids": [classee["id"]], "confirmation": "SUPPRIMER"})
ok(r.status_code == 409 and "corbeille" in r.json()["detail"], "hors de la corbeille : refusé", r.text[:200])
ok(http.post("/api/mail/messages/supprimer-definitivement", json={"ids": [devis["id"], pub["id"]]}).status_code == 400, "deux mails sans le texte : refusé (400)")
r = http.post("/api/mail/messages/supprimer-definitivement", json={"ids": [devis["id"], pub["id"]], "confirmation": "SUPPRIMER"})
ok(r.status_code == 409 and "devis.pdf" in r.json()["detail"], "pièce jointe non rangée : rien n'est supprimé, le mail est nommé", r.text[:300])
ok(len(message_ids("Trash")) == 3, "serveur : rien n'a été expurgé")
r = http.post("/api/mail/messages/supprimer-definitivement", json={"ids": [pub["id"]]})
ok(r.status_code == 200 and r.json()["supprimes"] == 1 and r.json()["traces"][0]["objet"] == "Pub de Bob", "un mail sans pièce : supprimé définitivement (pas de texte à 1)", r.text[:300])
ok(message_ids("Trash") == {"<facture-e2e@mato.test>", "<devis-e2e@mato.test>"}, "serveur : la pub n'existe plus")
ok(http.get("/api/mail/messages", params={"dossier": corbeille["id"]}).json()["total"] == 2, "le cache suit : deux mails dans la corbeille")
# Vider la corbeille : tout, depuis le serveur ; le devis (pièce non rangée) est gardé et nommé.
ok(http.post(f"/api/mail/dossiers/{corbeille['id']}/vider", json={}).status_code == 400, "vider sans le texte : refusé (400)")
ok(http.post(f"/api/mail/dossiers/{par_nom['Factures']['id']}/vider", json={"confirmation": "SUPPRIMER"}).status_code == 409, "vider un dossier qui n'est pas la corbeille : refusé")
r = http.post(f"/api/mail/dossiers/{corbeille['id']}/vider", json={"confirmation": "SUPPRIMER", "jours": 365})
ok(r.status_code == 200 and r.json()["supprimes"] == 0, "« plus vieux que 365 jours » : rien d'assez vieux", r.text[:200])
r = http.post(f"/api/mail/dossiers/{corbeille['id']}/vider", json={"confirmation": "SUPPRIMER"})
ok(r.status_code == 200 and (r.json()["supprimes"], r.json()["gardes"]) == (1, 1) and "devis.pdf" in r.json()["motifs"],
   "vidée : la facture (pièce rangée) part, le devis (pièce non rangée) est gardé et nommé", r.text[:300])
ok(message_ids("Trash") == {"<devis-e2e@mato.test>"}, "serveur : seul le devis reste dans Trash")
traces = http.get("/api/mail/corbeille/traces", params={"compte_id": cid}).json()
ok(sorted(t["objet"] for t in traces["traces"]) == ["Facture de novembre", "Pub de Bob"] and all(t["faite_le"] for t in traces["traces"]),
   "la trace dit quels mails ont été supprimés définitivement, et quand", traces)
ok(http.post(f"/api/mail/actions/{suite['id']}/annuler").status_code == 409,
   "la mise à la corbeille de la facture ne s'annule plus : le mail n'existe plus sur le serveur")
r = http.post("/api/mail/messages/restaurer", json={"ids": [devis["id"]]})
ok(r.status_code == 200 and r.json()["restaures"] == 1, "le devis est restauré")
ok(message_ids("INBOX") == {"<devis-e2e@mato.test>"} and message_ids("Trash") == set() and len(messages("e2e", "Factures")) == 1,
   "serveur, à la fin : le devis dans la réception, la corbeille vide, Factures intact")

# ─── 10. Suites automatiques qui écrivent (plan mails-ecrire-boite, étape 5) ────────────────────
# Mode actif, catégorie « factures » ouverte, interrupteur « écrire dans la boîte » allumé (classer les factures),
# archivage éteint, purge jamais. Le worker relit ses réglages toutes les ~10 s.
PUB = "pub@mato.test"
r = http.put("/api/system/config", json={"mail_auto_mode": "actif", "mail_auto_categories": "factures", "mail_auto_seuil": "0.8",
                                         "mail_auto_ecrire_boite": "1", "mail_auto_classer_categories": "factures",
                                         "mail_auto_archiver": "0", "mail_auto_corbeille_jours": "0"})
ok(r.status_code == 200, "réglages : actif sur « factures », écrire dans la boîte (classer les factures), archivage éteint", r.text[:300])
r = http.patch(f"/api/mail/comptes/{cid}", json={"traitement_auto": True})
ok(r.status_code == 200 and r.json()["traitement_auto"] is True, "la boîte est ouverte au traitement automatique", r.text[:200])
# B3 : Matothèque n'apprend un dossier que d'un classement fait À LA MAIN — le devis, en « factures », va dans Factures.
ok(http.patch(f"/api/mail/messages/{devis['id']}/categorie", json={"categorie": "factures"}).status_code == 200, "le devis est en « factures »")
r = http.post("/api/mail/messages/deplacer", json={"ids": [devis["id"]], "dossier_id": par_nom["Factures"]["id"]})
ok(r.status_code == 200 and r.json()["deplaces"] == 1, "classé à la main dans Factures : « factures → Factures » est appris", r.text[:200])
time.sleep(12)
# Deux mails de plus : une facture de Bob, et une pub d'il y a cent jours d'un autre expéditeur.
envoyer("Facture de décembre", "<facture-dec-e2e@mato.test>", pj=False)
envoyer("Pub d'il y a cent jours", "<pub-vieille-e2e@mato.test>", pj=False, de=PUB, quand=time.time() - 100 * 86400)
attendre("mails livrés", lambda: len(messages("e2e")) == 2)
job_fini(http.post(f"/api/mail/comptes/{cid}/relever").json()["job_id"])


def trouver(objet: str) -> dict | None:
    """Le mail par son objet, où qu'il soit : vue principale, indésirables, puis chaque dossier suivi (l'automate
    a pu le classer dès la première passe, la facture étant triée « factures » par les règles)."""
    vues = [{"compte_id": cid, "indesirables": False}, {"compte_id": cid, "indesirables": True}]
    vues += [{"dossier": d["id"]} for d in http.get("/api/mail/dossiers", params={"compte_id": cid}).json()["dossiers"] if d["suivi"]]
    for params in vues:
        for m in http.get("/api/mail/messages", params=params).json()["messages"]:
            if m["objet"] == objet:
                return m
    return None


def passe_de_traitement() -> dict:
    """La relève enfile une passe de calcul des suites (worker) : on attend qu'elle soit finie."""
    jobs = http.get("/api/jobs", params={"type": "mail_traitement", "limit": 1}).json()["jobs"]
    ok(bool(jobs), "la relève a enfilé la passe du traitement automatique")
    return job_fini(jobs[0]["id"])


passe_de_traitement()
facture_dec, vieille_pub = trouver("Facture de décembre"), trouver("Pub d'il y a cent jours")
ok(facture_dec is not None and vieille_pub is not None, "les deux mails sont relevés", (facture_dec, vieille_pub))
ok(http.patch(f"/api/mail/messages/{facture_dec['id']}/categorie", json={"categorie": "factures"}).status_code == 200, "la facture est en « factures »")
r = http.post(f"/api/mail/messages/{vieille_pub['id']}/indesirable", json={"indesirable": True})
ok(r.status_code == 200, "la vieille pub est marquée indésirable par la personne (confirmé)", r.text[:200])
job_fini(http.post(f"/api/mail/comptes/{cid}/relever").json()["job_id"])
passe_de_traitement()
facture_dec = trouver("Facture de décembre")
suites = {s["action"]: s for s in facture_dec["suite"]}
ok("classer_dossier" in suites and (suites["classer_dossier"]["etat"], suites["classer_dossier"]["mode"], suites["classer_dossier"]["cible"])
   == ("faite", "actif", "Factures"), "suite « classer dans un dossier → Factures » faite seule (dossier appris)", suites)
ok("<facture-dec-e2e@mato.test>" in message_ids("Factures") and "<facture-dec-e2e@mato.test>" not in message_ids("INBOX"),
   "serveur : la facture a été classée dans Factures par l'automate")
vieille_pub = trouver("Pub d'il y a cent jours")
sp = {s["action"]: s for s in vieille_pub["suite"]}
ok("supprimer" in sp and (sp["supprimer"]["etat"], sp["supprimer"]["mode"]) == ("faite", "actif"),
   "l'indésirable confirmé de cent jours : mis à la corbeille seul", sp)
ok(message_ids("Trash") == {"<pub-vieille-e2e@mato.test>"}, "serveur : la pub est dans Trash", message_ids("Trash"))
# Annuler le geste de l'automate : le mail revient dans la réception, sur le serveur.
r = http.post(f"/api/mail/actions/{suites['classer_dossier']['id']}/annuler")
ok(r.status_code == 200, "annuler le classement automatique", r.text[:200])
ok("<facture-dec-e2e@mato.test>" in message_ids("INBOX"), "serveur : la facture est revenue dans la réception")
ok(len(messages("e2e", "Factures")) == 2, "serveur : Factures garde « Facture classée » et le devis classé à la main")
ok(http.put("/api/system/config", json={"mail_auto_mode": "eteint", "mail_auto_ecrire_boite": "0"}).status_code == 200, "réglages remis : éteint")

# ─── 11. Désabonnement proposé, jamais automatique (plan mails-ecrire-boite, étape 6, B4) ───────
# Mode actif sur « lettres_info », écriture dans la boîte éteinte : la seule suite nouvelle est « se désinscrire »,
# TOUJOURS à décider. Cinq lettres de news@mato.test, jamais ouvertes, dans la fenêtre de 60 jours, avec un
# `List-Unsubscribe: <mailto:bob@…>` — le mail de désinscription doit arriver chez Bob, envoyé depuis la boîte e2e.
NEWS = "news@mato.test"
r = http.put("/api/system/config", json={"mail_auto_mode": "actif", "mail_auto_categories": "lettres_info", "mail_auto_ecrire_boite": "0"})
ok(r.status_code == 200, "réglages : actif sur « lettres_info », écriture dans la boîte éteinte", r.text[:300])
time.sleep(12)
for i in range(5):
    envoyer(f"Lettre {i}", f"<lettre-{i}-e2e@mato.test>", pj=False, de=NEWS, quand=time.time() - i * 5 * 86400,
            entetes={"List-Unsubscribe": "<mailto:bob@mato.test?subject=unsubscribe-e2e>"})
attendre("lettres livrées", lambda: len([m for m in messages("e2e") if (m["From"] or "").endswith(NEWS)]) == 5)
job_fini(http.post(f"/api/mail/comptes/{cid}/relever").json()["job_id"])
passe_de_traitement()
lettre = trouver("Lettre 0")
ok(lettre is not None and lettre["categorie"] == "lettres_info", "la lettre est reconnue « lettre d'info » à ses en-têtes (sans IA)", lettre)
sd = {s["action"]: s for s in lettre["suite"]}
ok("desinscrire" in sd and (sd["desinscrire"]["etat"], sd["desinscrire"]["cible"]) == ("a_decider", NEWS)
   and "aucune ouverte" in (sd["desinscrire"]["raison"] or ""), "suite « se désinscrire » proposée, À DÉCIDER (jamais faite seule)", sd)
r = http.post(f"/api/mail/actions/{sd['desinscrire']['id']}/faire")
ok(r.status_code == 409 and "Mes abonnements" in r.text, "« Faire quand même » est REFUSÉ : sortie Internet, à confirmer depuis Mes abonnements", r.text[:300])
ok(len([m for m in messages("bob") if m["Subject"] == "unsubscribe-e2e"]) == 0, "serveur : aucun mail de désinscription n'est parti sans accord")
abos = {a["expediteur"]: a for a in http.get("/api/mail/abonnements", params={"compte_id": cid}).json()["abonnements"]}
ok(NEWS in abos and abos[NEWS]["a_decider"] is True and abos[NEWS]["desabonne_le"] is None and abos[NEWS]["nb"] == 5,
   "Mes abonnements : la ligne porte la proposition (5 lettres, à décider)", abos.get(NEWS))
porteur = abos[NEWS]["message_id"]
ok(http.post("/api/mail/abonnements/desinscrire-lot", json={"message_ids": [porteur]}).status_code == 400, "le lot sans accord est refusé (400)")
r = http.post("/api/mail/abonnements/desinscrire-lot", json={"message_ids": [porteur], "confirme": True})
ok(r.status_code == 200 and r.json()["faits"] == 1 and r.json()["resultats"][0]["mode"] == "mailto", "lot confirmé : désinscription par mail, faite", r.text[:300])
attendre("mail de désinscription chez Bob", lambda: any(m["Subject"] == "unsubscribe-e2e" and (m["From"] or "").endswith(MOI) for m in messages("bob")))
ok(True, "serveur : Bob a reçu « unsubscribe-e2e » envoyé depuis la boîte e2e")
abos = {a["expediteur"]: a for a in http.get("/api/mail/abonnements", params={"compte_id": cid}).json()["abonnements"]}
ok(abos[NEWS]["desabonne_le"] is not None and abos[NEWS]["desabonne_mode"] == "mailto" and abos[NEWS]["a_decider"] is False,
   "Mes abonnements : « désabonné le … », plus rien à décider", abos[NEWS])
sd = {s["action"]: s for s in trouver("Lettre 0")["suite"]}
ok(sd["desinscrire"]["etat"] == "faite", "la suite est passée à « faite »", sd["desinscrire"])
job_fini(http.post(f"/api/mail/comptes/{cid}/relever").json()["job_id"])
passe_de_traitement()
ok(len([s for s in trouver("Lettre 0")["suite"] if s["action"] == "desinscrire"]) == 1, "rejouable : un désabonné n'est pas reproposé")
ok(http.put("/api/system/config", json={"mail_auto_mode": "eteint"}).status_code == 200, "réglages remis : éteint")

# ─── 12. Archiver un mail (.eml) dans la GED, sur le NAS simulé (plan mails-ecrire-boite, étape 2) ─
# La facture de décembre est revenue dans la réception (section 10). Sans racine d'archivage ni pièce rangée, le dossier
# se choisit par un profil de rangement (celui de la section 6) ; le `.eml` est écrit, indexé, puis l'annulation le met
# en quarantaine et retire la fiche. Rien ne bouge dans la boîte.
facture_dec = trouver("Facture de décembre")
r = http.get(f"/api/mail/messages/{facture_dec['id']}/archivage")
ok(r.status_code == 200 and r.json()["archive"] is None and r.json()["nom_propose"].endswith(".eml"), "pas encore archivé ; un nom .eml est proposé", r.text[:300])
ok(http.post(f"/api/mail/messages/{facture_dec['id']}/archiver", json={}).status_code == 409, "sans racine ni pièce rangée : aucun dossier proposé (409)")
r = http.post(f"/api/mail/messages/{facture_dec['id']}/archiver", json={"profil_id": profil})
ok(r.status_code == 202 and r.json()["archive"]["statut"] == "en_cours", "archivage lancé via le profil de rangement", r.text[:300])
job_fini(r.json()["job_id"])
arch = attendre("mail archivé", lambda: (lambda a: a if a and a["statut"] == "archive" else None)(
    http.get(f"/api/mail/messages/{facture_dec['id']}/archivage").json()["archive"]))
ok((arch["chemin"] or "").startswith("/docs/mails/") and arch["chemin"].endswith(".eml") and arch["document_id"], "le .eml est écrit sous le profil et a une fiche GED", arch)
doc = http.get(f"/api/documents/{arch['document_id']}")
ok(doc.status_code == 200 and doc.json().get("source") == "mail", "fiche GED du mail archivé, source « mail »", doc.text[:200])
ok(http.post(f"/api/mail/messages/{facture_dec['id']}/archiver", json={"profil_id": profil}).status_code == 409, "deux fois = un seul fichier (409)")
ok("<facture-dec-e2e@mato.test>" in message_ids("INBOX"), "serveur : archiver n'a rien écrit ni effacé dans la boîte")
r = http.post(f"/api/mail/archives/{arch['id']}/annuler")
ok(r.status_code == 200 and r.json()["archive"]["statut"] == "annule", "annuler l'archivage : quarantaine, fiche retirée", r.text[:300])
ok(http.get(f"/api/documents/{arch['document_id']}").status_code == 404, "la fiche GED n'existe plus")
ok(http.get(f"/api/mail/messages/{facture_dec['id']}/archivage").json()["archive"] is None, "le mail est de nouveau archivable")

print(f"MAILS : {compteur} contrôles verts.")
