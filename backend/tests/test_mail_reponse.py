"""Tests — fenêtre « Répondre » (plan mails, étapes 16 et 18) : en-têtes de la réponse, signature, citation,
dossiers Brouillons / Envoyés, dépôt IMAP et envoi SMTP simulés, IA locale (jamais GECO), routes. Données fictives."""
from email.message import EmailMessage
from unittest.mock import AsyncMock, patch

import pytest

from models.mail import MailMessage
from services.mail import reponse
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture


def _origine(**k) -> bytes:
    m = EmailMessage()
    m["From"] = k.get("de", "Dominique Martin <dominique@exemple.test>")
    m["To"] = "camille@exemple.test"
    m["Subject"] = k.get("objet", "Devis cuisine")
    m["Date"] = "Thu, 26 Nov 2026 10:00:00 +0100"
    m["Message-ID"] = "<abc@exemple.test>"
    if k.get("reply_to"):
        m["Reply-To"] = k["reply_to"]
    if k.get("references"):
        m["References"] = k["references"]
    if k.get("cc"):
        m["Cc"] = k["cc"]
    m.set_content(k.get("texte", "Bonjour,\nPouvez-vous confirmer le rendez-vous de mardi ?\nMerci"))
    for nom, contenu in k.get("pj", []):
        m.add_attachment(contenu, maintype="application", subtype="pdf", filename=nom)
    return m.as_bytes()


ENTETES = reponse.lire_entetes(_origine(references="<debut@exemple.test>"))


# ─── Pur ───────────────────────────────────────────────────────────────────────────────

def test_entetes_destinataire_et_objet():
    assert ENTETES["message_id"] == "<abc@exemple.test>" and "confirmer le rendez-vous" in ENTETES["texte"]
    assert reponse.destinataire(ENTETES) == "dominique@exemple.test"
    assert reponse.destinataire(reponse.lire_entetes(_origine(reply_to="devis@exemple.test"))) == "devis@exemple.test"
    assert reponse.objet_reponse("Devis cuisine") == "Re: Devis cuisine"
    assert reponse.objet_reponse("RE: Devis") == "RE: Devis" and reponse.objet_reponse("Réf : x") == "Réf : x"


@pytest.mark.parametrize("texte", ["", "pas-une-adresse", "a@b.fr\nBcc: x@y.fr",
                                   ", ".join(f"a{i}@b.fr" for i in range(11))])
def test_adresses_refusees(texte):
    with pytest.raises(reponse.ErreurReponse):
        reponse.adresses_valides(texte)


def test_adresses_acceptees():
    assert reponse.adresses_valides("Dominique <dominique@exemple.test>, devis@exemple.test") == \
        ["dominique@exemple.test", "devis@exemple.test"]


def test_construire_conversation_signature_citation():
    msg = reponse.construire(de_nom="Camille Durand", de_adresse="camille@exemple.test", a=["dominique@exemple.test"],
                             objet="Re: Devis cuisine", texte="Bonjour Dominique,\nC'est confirmé.",
                             signature="Camille Durand\n06 00 00 00 00", entetes=ENTETES)
    assert msg["In-Reply-To"] == "<abc@exemple.test>"
    assert msg["References"] == "<debut@exemple.test> <abc@exemple.test>"
    assert msg["From"] == "Camille Durand <camille@exemple.test>" and msg["To"] == "dominique@exemple.test"
    corps = msg.get_content()
    assert corps.index("C'est confirmé.") < corps.index("-- \nCamille Durand") < corps.index("> Pouvez-vous confirmer")
    with pytest.raises(reponse.ErreurReponse):
        reponse.construire(de_nom=None, de_adresse="c@e.test", a=["d@e.test"], objet="Re:", texte="  ",
                           signature=None, entetes=ENTETES)


def test_trouver_dossier():
    lignes = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Drafts) "/" "Brouillons perso"',
              b'(\\HasNoChildren) "/" "Sent"']
    assert reponse.trouver_dossier(lignes, b"\\drafts", reponse.NOMS_BROUILLONS) == "Brouillons perso"
    assert reponse.trouver_dossier(lignes, b"\\sent", reponse.NOMS_ENVOYES) == "Sent"
    assert reponse.trouver_dossier([b'(\\HasNoChildren) "/" "INBOX"'], b"\\drafts", reponse.NOMS_BROUILLONS) is None


def test_nettoyer_redaction():
    assert reponse.nettoyer_redaction("```\nObjet : Re: x\n\nBonjour,\nOui.\n```") == "Bonjour,\nOui."


# ─── IMAP et SMTP simulés ──────────────────────────────────────────────────────────────

class FauxIMAP:
    def __init__(self):
        self.depots = []

    def list(self, *a):
        return "OK", [b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Brouillons"', b'(\\Sent) "/" "[Gmail]/Sent Mail"']

    def append(self, dossier, drapeaux, date, octets):
        self.depots.append((dossier, drapeaux, octets))
        return "OK", [b"APPEND completed"]

    def logout(self):
        pass


def test_deposer_dans_brouillons_avec_le_drapeau():
    faux = FauxIMAP()
    msg = reponse.construire(de_nom=None, de_adresse="c@e.test", a=["d@e.test"], objet="Re: x", texte="Oui.",
                             signature=None, entetes=ENTETES)
    with patch("services.mail.releve._connecter", return_value=faux):
        dossier = reponse._deposer_sync(("h", 993, "ssl"), True, "c@e.test", "mdp", bytes(msg), b"\\drafts",
                                        reponse.NOMS_BROUILLONS, "(\\Draft \\Seen)")
    assert dossier == "[Gmail]/Brouillons" and faux.depots[0][0] == "[Gmail]/Brouillons"
    assert faux.depots[0][1] == "(\\Draft \\Seen)" and b"In-Reply-To: <abc@exemple.test>" in faux.depots[0][2]


def test_envoyer_par_le_smtp_de_la_boite():
    envois = []

    class FauxSMTP:
        def __init__(self, *a, **k):
            pass

        def starttls(self, **k):
            pass

        def login(self, ident, secret):
            envois.append(("login", ident))

        def send_message(self, msg, from_addr=None):
            envois.append(("envoi", from_addr, msg["To"]))

        def quit(self):
            pass

    msg = reponse.construire(de_nom=None, de_adresse="c@e.test", a=["d@e.test"], objet="Re: x", texte="Oui.",
                             signature=None, entetes=ENTETES)
    from services import runtime_config
    runtime_config._overrides["reseau_hotes_autorises"] = "smtp.e.test"   # hôte autorisé : pas d'IP épinglée, le faux SMTP sert
    with patch.object(reponse.smtplib, "SMTP", FauxSMTP):
        reponse._envoyer_sync(("smtp.e.test", 587, "starttls"), True, "c@e.test", "mdp", msg, "c@e.test")
    assert envois == [("login", "c@e.test"), ("envoi", "c@e.test", "d@e.test")]


# ─── IA locale ─────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rediger_avec_la_consigne_et_jamais_geco():
    vus = []

    async def appel(prompt, modele):
        vus.append(prompt)
        return "Bonjour Dominique,\nC'est confirmé pour mardi.\nBien à toi"

    r = await reponse.rediger(ENTETES, personne="Camille", consigne="tutoie-la", appel=appel)
    assert r["texte"].startswith("Bonjour Dominique") and "tutoie-la" in vus[0] and "Camille" in vus[0]
    assert "confirmer le rendez-vous" in vus[0]
    with patch("services.ollama_service.est_geco", return_value=True), pytest.raises(reponse.ErreurReponse):
        await reponse.rediger(ENTETES, personne="Camille", consigne=None, appel=appel)
    assert len(vus) == 1

    async def muette(prompt, modele):
        raise RuntimeError("Ollama injoignable")

    with pytest.raises(reponse.ErreurReponse):
        await reponse.rediger(ENTETES, personne="Camille", consigne=None, appel=muette)


# ─── Routes ────────────────────────────────────────────────────────────────────────────

async def _mail(db, c):
    m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, objet="Devis cuisine",
                    expediteur="dominique@exemple.test", lu=True)
    db.add(m)
    await db.flush()
    return m


BRUT = _origine(references="<debut@exemple.test>", cc="Sacha <sacha@exemple.test>, camille@exemple.test",
                pj=[("devis.pdf", b"%PDF-1.4 devis")])


@pytest.fixture
def original():
    with patch("routers.mail_reponse._brut", AsyncMock(return_value=BRUT)):
        yield


@pytest.mark.asyncio
async def test_routes_preparer_et_signature_de_la_boite(client, db_session, original):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    r = (await http.get(f"/api/mail/messages/{m.id}/reponse")).json()
    assert (r["a"], r["objet"], r["envoi_possible"], r["signature_de_la_boite"]) == \
        ("dominique@exemple.test", "Re: Devis cuisine", False, False)
    patch_ = await http.patch(f"/api/mail/comptes/{c.id}", json={"signature": "Camille\nMicro Info"})
    assert patch_.json()["signature"] == "Camille\nMicro Info"
    r = (await http.get(f"/api/mail/messages/{m.id}/reponse")).json()
    assert r["signature"] == "Camille\nMicro Info" and r["signature_de_la_boite"] is True
    _en_tant_que(app, DOMINIQUE)
    assert (await http.get(f"/api/mail/messages/{m.id}/reponse")).status_code == 404


@pytest.mark.asyncio
async def test_routes_rediger_brouillon_envoyer(client, db_session, original):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    with patch.object(reponse, "_appel_ollama", AsyncMock(return_value="Bonjour,\nC'est noté.")):
        r = await http.post(f"/api/mail/messages/{m.id}/reponse/rediger", json={"consigne": "bref"})
    assert r.status_code == 200 and r.json()["texte"] == "Bonjour,\nC'est noté." and r.json()["le"]

    corps = {"a": "dominique@exemple.test", "texte": "Bonjour,\nC'est noté."}
    with patch.object(reponse, "deposer_brouillon", AsyncMock(return_value="Drafts")) as depot:
        r = await http.post(f"/api/mail/messages/{m.id}/reponse/brouillon", data=corps)
    assert r.json() == {"dossier": "Drafts"} and depot.await_count == 1
    assert (await http.post(f"/api/mail/messages/{m.id}/reponse/brouillon",
                            data={**corps, "a": "x@y.fr\nBcc: z@w.fr"})).status_code == 422

    # Sans SMTP : pas d'envoi, rien au journal.
    with patch("services.audit.emit_strict", AsyncMock()) as journal, \
            patch.object(reponse, "envoyer", AsyncMock(return_value=None)) as envoi:
        assert (await http.post(f"/api/mail/messages/{m.id}/reponse/envoyer", data=corps)).status_code == 409
        assert not journal.await_count and not envoi.await_count
        c.smtp_hote = "smtp.exemple.test"
        await db_session.flush()
        r = await http.post(f"/api/mail/messages/{m.id}/reponse/envoyer", data=corps)
    assert r.status_code == 200 and r.json()["mail"]["statut"] == "traite"
    assert journal.await_count == 1 and "texte" not in journal.await_args.kwargs["detail"], "jamais le corps au journal"
    assert envoi.await_count == 1


# ─── Répondre à tous, transférer, nouveau mail, pièces jointes (étape 16, 29/11/2026) ───

def test_repondre_a_tous_sans_moi_ni_doublon():
    e = reponse.lire_entetes(_origine(cc="Sacha <sacha@exemple.test>, Camille@Exemple.test, dominique@exemple.test"))
    # À = l'expéditeur ; Cc = les autres (le « To » d'origine était moi, retiré ; l'expéditeur pas en double).
    assert reponse.destinataires_tous(e, "camille@exemple.test") == ("dominique@exemple.test", "sacha@exemple.test")


def test_transfert_recopie_le_mail_et_ses_pieces():
    brut = _origine(pj=[("devis.pdf", b"%PDF devis"), ("plan.pdf", b"%PDF plan")])
    e, pj = reponse.lire_entetes(brut), reponse.pieces_jointes(brut)
    assert [p["nom"] for p in pj] == ["devis.pdf", "plan.pdf"]
    assert reponse.objet_transfert("Devis cuisine") == "Tr: Devis cuisine" and reponse.objet_transfert("Fwd: x") == "Fwd: x"
    msg = reponse.construire(de_nom=None, de_adresse="c@e.test", a=["sacha@e.test"], objet="Tr: Devis cuisine",
                             texte="", signature=None, entetes=e, mode="transferer", pieces=pj)
    corps = msg.get_body(preferencelist=("plain",)).get_content()
    assert "---------- Message transféré ----------" in corps and "Objet : Devis cuisine" in corps
    assert "confirmer le rendez-vous" in corps and "> " not in corps          # recopié, pas cité
    assert msg["In-Reply-To"] is None                                          # pas dans la conversation
    assert [p.get_filename() for p in msg.iter_attachments()] == ["devis.pdf", "plan.pdf"]


def test_nouveau_mail_et_pieces_bornees():
    msg = reponse.construire(de_nom="Camille", de_adresse="c@e.test", a=["d@e.test"], cc=["s@e.test"],
                             objet="Facture", texte="Bonjour,\nCi-joint.", signature="Camille", entetes={},
                             mode="nouveau", pieces=[{"nom": "f.pdf", "type": "application/pdf", "contenu": b"%PDF"}])
    assert msg["Cc"] == "s@e.test" and msg["In-Reply-To"] is None and "a écrit" not in msg.as_string()
    with pytest.raises(reponse.ErreurReponse, match="vide"):
        reponse.construire(de_nom=None, de_adresse="c@e.test", a=["d@e.test"], objet="x", texte=" ",
                           signature=None, entetes={}, mode="nouveau")
    lourd = [{"nom": "a.bin", "type": "application/octet-stream", "contenu": b"0" * (reponse.PJ_TOTAL_MAX + 1)}]
    with pytest.raises(reponse.ErreurReponse, match="trop lourdes"):
        reponse.verifier_pieces(lourd)
    with pytest.raises(reponse.ErreurReponse, match="objet"):
        reponse.objet_libre("   ")
    assert reponse.adresses_valides("", obligatoire=False) == []


def test_piece_texte_accentuee_garde_son_charset():
    """Vu sur GreenMail le 29/11 : sans charset, « accentuée » se relisait de travers côté destinataire."""
    texte = "Note accentuée é".encode()
    msg = reponse.construire(de_nom=None, de_adresse="c@e.test", a=["d@e.test"], objet="x", texte="t", signature=None,
                             entetes={}, mode="nouveau",
                             pieces=[{"nom": "note.txt", "type": "text/plain", "contenu": texte},
                                     {"nom": "latin1.txt", "type": "text/plain", "contenu": "é".encode("latin-1")}])
    note, latin = list(msg.iter_attachments())
    assert note.get_content_charset() == "utf-8" and note.get_content() == "Note accentuée é"
    assert latin.get_payload(decode=True) == "é".encode("latin-1")     # pas d'UTF-8 : les octets, intacts


@pytest.mark.asyncio
async def test_routes_tous_transfert_et_nouveau(client, db_session, original):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    c.smtp_hote = "smtp.exemple.test"
    m = await _mail(db_session, c)
    await db_session.flush()
    r = (await http.get(f"/api/mail/messages/{m.id}/reponse", params={"mode": "tous"})).json()
    assert r["cc"] == "sacha@exemple.test" and r["objet"] == "Re: Devis cuisine"
    r = (await http.get(f"/api/mail/messages/{m.id}/reponse", params={"mode": "transferer"})).json()
    assert (r["a"], r["objet"]) == ("", "Tr: Devis cuisine") and r["pieces_origine"][0]["nom"] == "devis.pdf"

    # Transférer avec une pièce ajoutée : les deux partent, le mail d'origine ne passe PAS « traité ».
    with patch("services.audit.emit_strict", AsyncMock()) as journal, \
            patch.object(reponse, "envoyer", AsyncMock(return_value=None)) as envoi:
        r = await http.post(f"/api/mail/messages/{m.id}/reponse/envoyer",
                            data={"a": "sacha@exemple.test", "texte": "Pour info", "mode": "transferer",
                                  "objet": "Tr: Devis cuisine"},
                            files={"fichiers": ("note.txt", b"bonjour", "text/plain")})
    assert r.status_code == 200, r.text
    assert r.json()["mail"]["statut"] is None
    envoye = envoi.await_args.args[2]
    assert [p.get_filename() for p in envoye.iter_attachments()] == ["devis.pdf", "note.txt"]
    assert journal.await_args.kwargs["detail"]["pieces"] == ["devis.pdf", "note.txt"]
    assert journal.await_args.kwargs["detail"]["mode"] == "transferer"

    # Nouveau mail depuis la boîte : sans objet, refusé ; complet, envoyé et journalisé.
    assert (await http.get(f"/api/mail/comptes/{c.id}/nouveau")).json()["envoi_possible"] is True
    corps = {"a": "dominique@exemple.test", "texte": "Bonjour", "objet": ""}
    assert (await http.post(f"/api/mail/comptes/{c.id}/nouveau/envoyer", data=corps)).status_code == 422
    with patch("services.audit.emit_strict", AsyncMock()) as journal, \
            patch.object(reponse, "envoyer", AsyncMock(return_value="Sent")):
        r = await http.post(f"/api/mail/comptes/{c.id}/nouveau/envoyer", data={**corps, "objet": "Bonjour"})
    assert r.json() == {"envoye": True, "copie": "Sent"} and journal.await_args.kwargs["detail"]["mode"] == "nouveau"
    # La boîte d'une autre personne : 404.
    _en_tant_que(app, DOMINIQUE)
    assert (await http.get(f"/api/mail/comptes/{c.id}/nouveau")).status_code == 404


def test_consigne_au_registre():
    from services import prompts
    p = prompts._REGISTRE["mail.reponse"]
    assert set(p.variables) == {"personne", "mail", "consigne"} and p.usage == "rapport"


def test_brouillons_absent_est_cree():
    class SansBrouillons(FauxIMAP):
        def __init__(self):
            super().__init__()
            self.crees = []

        def list(self, *a):
            return "OK", [b'(\HasNoChildren) "." "INBOX"']

        def create(self, nom):
            self.crees.append(nom)
            return "OK", [b"CREATE completed"]

    faux = SansBrouillons()
    with patch("services.mail.releve._connecter", return_value=faux):
        dossier = reponse._deposer_sync(("h", 993, "ssl"), True, "c@e.test", "mdp", b"x", b"\drafts",
                                        reponse.NOMS_BROUILLONS, "(\Draft \Seen)")
    assert dossier == "Drafts" and faux.crees == ["Drafts"] and faux.depots[0][0] == "Drafts"


def test_le_nom_signe_par_l_ia_est_retire():
    texte = "Bonjour Dominique,\n\nC'est noté.\n\nCordialement,\nCamille"
    assert reponse.nettoyer_redaction(texte, "Camille Durand") == "Bonjour Dominique,\n\nC'est noté.\n\nCordialement,"
    assert reponse.nettoyer_redaction(texte + "\n\nCamille Durand", "Camille Durand").endswith("Cordialement,")
    assert reponse.nettoyer_redaction("Bonjour,\nMerci Camille", "Camille Durand") == "Bonjour,\nMerci Camille"
