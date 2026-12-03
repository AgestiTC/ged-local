"""
Tests — pièces jointes lues dans la structure IMAP (plan mails-tri-pj, M1). Structures fictives, au
format des réponses réelles (Gmail, Dovecot). Ce qui compte : une vraie PJ est vue avec son nom ;
le corps, les images intégrées (cid:) et les signatures ne sont pas des PJ ; rien ne casse la relève.
"""
from services.mail import releve
from services.mail import structure as st

MIXTE = (b'41 (UID 41 BODYSTRUCTURE ((("TEXT" "PLAIN" ("CHARSET" "UTF-8") NIL NIL "QUOTED-PRINTABLE" 1200 30 NIL NIL NIL)'
         b'("TEXT" "HTML" ("CHARSET" "UTF-8") NIL NIL "QUOTED-PRINTABLE" 5400 120 NIL NIL NIL) "ALTERNATIVE" '
         b'("BOUNDARY" "b1") NIL NIL)("APPLICATION" "PDF" ("NAME" "facture-octobre.pdf") "<f_1>" NIL "BASE64" 84210 '
         b'NIL ("ATTACHMENT" ("FILENAME" "facture-octobre.pdf")) NIL) "MIXED" ("BOUNDARY" "b0") NIL NIL))')
IMAGE_INTEGREE = (b'42 (UID 42 BODYSTRUCTURE (("TEXT" "HTML" ("CHARSET" "UTF-8") NIL NIL "7BIT" 900 20 NIL NIL NIL)'
                  b'("IMAGE" "PNG" ("NAME" "logo.png") "<logo@exemple>" NIL "BASE64" 3000 NIL '
                  b'("INLINE" ("FILENAME" "logo.png")) NIL) "RELATED" ("BOUNDARY" "r") NIL NIL))')
SIGNE = (b'43 (UID 43 BODYSTRUCTURE (("TEXT" "PLAIN" ("CHARSET" "UTF-8") NIL NIL "7BIT" 100 3 NIL NIL NIL)'
         b'("APPLICATION" "PKCS7-SIGNATURE" ("NAME" "smime.p7s") NIL NIL "BASE64" 4000 NIL '
         b'("ATTACHMENT" ("FILENAME" "smime.p7s")) NIL) "SIGNED" ("PROTOCOL" "application/pkcs7-signature") NIL NIL))')


def _pieces(ligne: bytes):
    (structure,) = st.structures_par_uid([ligne]).values()
    return st.pieces_jointes(structure)


def test_facture_en_piece_jointe_avec_son_nom_et_sa_partie():
    assert _pieces(MIXTE) == [{"partie": "2", "type": "application/pdf", "nom": "facture-octobre.pdf", "taille": 84210}]


def test_image_integree_et_corps_ne_sont_pas_des_pj():
    assert _pieces(IMAGE_INTEGREE) == []


def test_signature_ecartee():
    assert _pieces(SIGNE) == []


def test_nom_rfc2231_et_rfc2047():
    rfc2231 = (b'1 (UID 1 BODYSTRUCTURE ("APPLICATION" "PDF" NIL NIL NIL "BASE64" 100 NIL '
               b'("ATTACHMENT" ("FILENAME*" "utf-8\'\'relev%C3%A9-bancaire.pdf")) NIL))')
    assert _pieces(rfc2231) == [{"partie": "1", "type": "application/pdf", "nom": "relevé-bancaire.pdf", "taille": 100}]
    rfc2047 = (b'2 (UID 2 BODYSTRUCTURE (("TEXT" "PLAIN" NIL NIL NIL "7BIT" 5 1 NIL NIL NIL)'
               b'("APPLICATION" "PDF" ("NAME" "=?UTF-8?B?Y29udHJhdC5wZGY=?=") NIL NIL "BASE64" 77 NIL NIL NIL)'
               b' "MIXED" NIL NIL NIL))')
    assert _pieces(rfc2047)[0]["nom"] == "contrat.pdf"      # sans disposition, mais nommée et non texte


def test_mail_transfere_en_piece_jointe():
    eml = (b'3 (UID 3 BODYSTRUCTURE (("TEXT" "PLAIN" NIL NIL NIL "7BIT" 5 1 NIL NIL NIL)'
           b'("MESSAGE" "RFC822" NIL NIL NIL "7BIT" 500 NIL ("TEXT" "PLAIN" NIL NIL NIL "7BIT" 10 1 NIL NIL NIL) 20 '
           b'NIL ("ATTACHMENT" ("FILENAME" "transfert.eml")) NIL) "MIXED" NIL NIL NIL))')
    assert _pieces(eml) == [{"partie": "2", "type": "message/rfc822", "nom": "transfert.eml", "taille": 500}]


def test_litteral_imaplib_dans_le_nom():
    # Un nom avec guillemets arrive en littéral : imaplib le découpe en tuple.
    rep = [(b'4 (UID 4 BODYSTRUCTURE ("APPLICATION" "PDF" ("NAME" {9}', b'a "b".pdf'),
           b') NIL NIL "BASE64" 10 NIL ("ATTACHMENT" NIL) NIL))']
    (structure,) = st.structures_par_uid(rep).values()
    assert st.pieces_jointes(structure)[0]["nom"] == 'a "b".pdf'


def test_plusieurs_mails_dans_une_reponse_et_structure_illisible():
    structures = st.structures_par_uid([MIXTE, IMAGE_INTEGREE, b'44 (UID 44 BODYSTRUCTURE (("TEXT" "PLAIN"'])
    assert set(structures) == {41, 42}               # la structure tronquée est ignorée, pas une erreur
    assert st.pieces_jointes(None) is None and st.pieces_jointes([]) is None


def test_uid_apres_la_structure_greenmail():
    # Réponse RÉELLE de GreenMail 2.1 (banc e2e du 03/12/2026) : l'UID vient APRÈS la structure. La RFC 3501
    # (§7.4.2) n'impose aucun ordre aux attributs d'un FETCH ; la regex « UID n BODYSTRUCTURE » ne voyait
    # rien, le mail était relevé sans structure, donc sa facture jamais proposée au rangement.
    greenmail = (b'1 (BODYSTRUCTURE (("text" "plain" ("charset" "utf-8") NIL NIL "7bit" 44 3 NIL NIL NIL)'
                 b'("APPLICATION" "PDF" NIL NIL NIL "base64" 5524 NIL ("attachment" ("filename" '
                 b'"facture-novembre.pdf")) NIL) "mixed" ("boundary" "===============60==") NIL NIL) UID 1)')
    assert _pieces(greenmail) == [{"partie": "2", "type": "application/pdf", "nom": "facture-novembre.pdf",
                                   "taille": 5524}]
    # Les deux ordres dans la même réponse, avec FLAGS en plus : chaque mail garde SA structure.
    melange = st.structures_par_uid([greenmail.replace(b"UID 1)", b"UID 7 FLAGS (\\Seen))"), MIXTE])
    assert set(melange) == {7, 41}
    assert st.pieces_jointes(melange[7])[0]["nom"] == "facture-novembre.pdf"
    assert st.pieces_jointes(melange[41])[0]["nom"] == "facture-octobre.pdf"


def test_nombre_de_pieces_borne():
    parties = b"".join(b'("APPLICATION" "PDF" ("NAME" "p%d.pdf") NIL NIL "BASE64" 1 NIL NIL NIL)' % i for i in range(80))
    ligne = b'5 (UID 5 BODYSTRUCTURE (' + parties + b' "MIXED" NIL NIL NIL))'
    assert len(_pieces(ligne)) == st.PIECES_MAX


def test_entetes_de_tri_releves_decodes_et_bornes():
    brut = (b"From: Lettre <news@exemple.test>\r\nSubject: Promo\r\n"
            b"List-Unsubscribe: <https://exemple.test/desabo?u=1>, <mailto:desabo@exemple.test>\r\n"
            b"List-Unsubscribe-Post: List-Unsubscribe=One-Click\r\nList-Id: Lettre fictive <lettre.exemple.test>\r\n"
            b"Precedence: bulk\r\nX-Spam-Flag: NO\r\n"
            b"Authentication-Results: mx.exemple.test; spf=pass smtp.mailfrom=exemple.test;\r\n dkim=pass\r\n"
            b"X-Inconnu: rien\r\n\r\n")
    e = releve.analyser_entetes(brut)
    tri = e["entetes_tri"]
    assert tri["list-unsubscribe"].startswith("<https://exemple.test/desabo")
    assert tri["list-unsubscribe-post"] == "List-Unsubscribe=One-Click" and tri["precedence"] == "bulk"
    assert tri["authentication-results"] == "mx.exemple.test; spf=pass smtp.mailfrom=exemple.test; dkim=pass"
    assert "x-inconnu" not in tri
    assert releve.analyser_entetes(b"Subject: x\r\n\r\n")["entetes_tri"] is None
    long = releve.analyser_entetes(b"List-Id: " + b"x" * 5000 + b"\r\n\r\n")["entetes_tri"]["list-id"]
    assert len(long) == releve.ENTETE_TRI_MAX
    assert "LIST-UNSUBSCRIBE" in releve.CHAMPS and "AUTHENTICATION-RESULTS" in releve.CHAMPS


# ─── Bout en bout : relève → base ──────────────────────────────────────────────────────

import uuid  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from unittest.mock import AsyncMock, patch  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from models.mail import MailCompte, MailMessage  # noqa: E402


class FauxServeur:
    """Deux mails : une lettre d'info avec une image intégrée (pas de PJ), une facture avec un PDF."""

    def select(self, dossier, readonly=False):
        assert readonly is True
        return "OK", [b"2"]

    def response(self, cle):
        return cle, [b"9"]

    def uid(self, commande, *args):
        if commande == "SEARCH":
            return "OK", [b"1 2"]
        _ensemble, quoi = args
        if "HEADER" in quoi:
            return "OK", [
                (b"1 (UID 1 FLAGS () RFC822.SIZE 900 BODY[...] {1}",
                 b"From: Lettre <news@exemple.test>\r\nSubject: Promo\r\nList-Unsubscribe: <mailto:d@exemple.test>\r\n"
                 b"Content-Type: multipart/mixed; boundary=x\r\n\r\n"), b")",
                (b"2 (UID 2 FLAGS (\Seen) RFC822.SIZE 90000 BODY[...] {1}",
                 b"From: Energie <factures@exemple.test>\r\nSubject: Facture\r\n"
                 b"Content-Type: multipart/mixed; boundary=y\r\n\r\n"), b")"]
        if "BODYSTRUCTURE" in quoi:
            return "OK", [IMAGE_INTEGREE.replace(b"42 (UID 42", b"1 (UID 1"), MIXTE.replace(b"41 (UID 41", b"2 (UID 2")]
        return "OK", []

    def logout(self):
        pass


@pytest.mark.asyncio
async def test_releve_ecrit_pieces_et_entetes_de_tri(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="imap", libelle="Perso", adresse="x@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.commit()
        cid = c.id
    with patch.object(releve, "AsyncSessionLocal", fabrique), patch.object(releve, "_connecter", return_value=FauxServeur()), \
            patch.object(releve, "secret_de", AsyncMock(return_value="p")):
        stats = await releve.relever(cid)
    assert stats["nouveaux"] == 2
    async with fabrique() as db:
        lettre, facture = (await db.execute(select(MailMessage).order_by(MailMessage.uid))).scalars().all()
    # multipart/mixed mais seulement une image intégrée : la structure dit « pas de PJ ».
    assert lettre.a_pj is False and lettre.pieces == []
    assert lettre.entetes_tri == {"list-unsubscribe": "<mailto:d@exemple.test>"}
    assert facture.a_pj is True and facture.pieces[0]["nom"] == "facture-octobre.pdf"
    assert facture.entetes_tri is None
    _ = SimpleNamespace
