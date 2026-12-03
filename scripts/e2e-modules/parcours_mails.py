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

print(f"MAILS : {compteur} contrôles verts.")
