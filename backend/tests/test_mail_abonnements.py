"""
Tests — abonnements (plan mails-tri-pj, M3). En-têtes et serveurs fictifs.

- une lettre d'info est reconnue SANS IA par ses en-têtes ; une notification aussi ;
- une règle n'écrase jamais une catégorie déjà posée ;
- la désinscription : jamais sans accord ; en un clic, seulement vers une adresse publique, et la
  ligne de journal est écrite AVANT l'envoi ; sinon le lien est rendu au navigateur, rien n'est appelé.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from models.mail import MailMessage
from services.mail import abonnements as ab
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture

UN_CLIC = {"list-unsubscribe": "<https://lettre.exemple.test/desabo?u=42>, <mailto:desabo@exemple.test>",
           "list-unsubscribe-post": "List-Unsubscribe=One-Click"}


# ─── Règles (pur) ──────────────────────────────────────────────────────────────────────

def test_lettre_d_info_reconnue_par_ses_en_tetes():
    assert ab.classer(UN_CLIC, "news@exemple.test")[0] == ab.LETTRES_INFO
    assert ab.classer({"list-id": "Lettre <l.exemple.test>"}, "a@b.test")[0] == ab.LETTRES_INFO
    assert ab.classer({"precedence": "Bulk"}, "a@b.test")[0] == ab.LETTRES_INFO
    assert ab.classer({"precedence": "junk"}, "a@b.test") is None


def test_notification_automatique_ou_ne_pas_repondre():
    assert ab.classer({"auto-submitted": "auto-generated"}, "a@b.test")[0] == ab.INFORMATION
    assert ab.classer({"auto-submitted": "no"}, "a@b.test") is None
    for adresse in ("no-reply@colis.test", "noreply+suivi@banque.test", "ne-pas-repondre@impots.test",
                    "notifications@service.test"):
        assert ab.classer({}, adresse)[0] == ab.INFORMATION, adresse
    assert ab.classer({}, "camille@exemple.test") is None
    assert ab.classer(None, None) is None


def test_lire_desabonnement():
    assert ab.lire_desabonnement(UN_CLIC) == {"url": "https://lettre.exemple.test/desabo?u=42",
                                              "mailto": "mailto:desabo@exemple.test", "un_clic": True}
    assert ab.lire_desabonnement({"list-unsubscribe": "<https://x.test/d>"})["un_clic"] is False
    http = {"list-unsubscribe": "<http://x.test/d>", "list-unsubscribe-post": "List-Unsubscribe=One-Click"}
    assert ab.lire_desabonnement(http)["un_clic"] is False        # un clic : https seulement
    assert ab.lire_desabonnement({"list-unsubscribe": "<mailto:d@x.test>"}) == {
        "url": None, "mailto": "mailto:d@x.test", "un_clic": False}
    assert ab.lire_desabonnement({"list-unsubscribe": "n'importe quoi"}) is None and ab.lire_desabonnement(None) is None


def test_une_regle_n_ecrase_jamais_une_categorie_posee():
    m = SimpleNamespace(categorie="factures", expediteur="news@exemple.test")
    assert ab.poser(m, UN_CLIC) is False and m.categorie == "factures"
    m2 = SimpleNamespace(categorie=None, expediteur="news@exemple.test")
    assert ab.poser(m2, UN_CLIC) is True
    assert (m2.categorie, m2.categorie_par) == (ab.LETTRES_INFO, "regle") and m2.abonnement["un_clic"] is True


# ─── Routes ────────────────────────────────────────────────────────────────────────────

async def _mails(db, c, *specs):
    out = []
    for i, (expediteur, entetes, lu) in enumerate(specs):
        m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, expediteur=expediteur,
                        objet=f"objet {i}", lu=lu, entetes_tri=entetes)
        ab.poser(m, entetes)
        db.add(m)
        out.append(m)
    await db.flush()
    return out


@pytest.mark.asyncio
async def test_mes_abonnements_un_expediteur_par_ligne(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    await _mails(db_session, c, ("news@exemple.test", UN_CLIC, False), ("news@exemple.test", UN_CLIC, True),
                 ("promo@boutique.test", {"precedence": "bulk"}, False), ("ami@exemple.test", None, False))
    r = (await http.get("/api/mail/abonnements")).json()
    assert r["total"] == 2
    premier = r["abonnements"][0]
    assert premier["expediteur"] == "news@exemple.test" and premier["nb"] == 2 and premier["non_lus"] == 1
    assert premier["desinscription"] == {"un_clic": True, "lien": True, "mailto": True} and len(premier["ids"]) == 2
    assert r["abonnements"][1]["desinscription"] is None            # Precedence: bulk, sans lien de désinscription
    assert (await http.get("/api/mail/tableau")).json()["compteurs"]["lettres_info"] == 3
    liste = (await http.get("/api/mail/messages")).json()["messages"]
    assert {m["categorie"] for m in liste} == {ab.LETTRES_INFO, None}


@pytest.mark.asyncio
async def test_desinscription_jamais_sans_accord(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    (m,) = await _mails(db_session, c, ("news@exemple.test", UN_CLIC, False))
    r = await http.post("/api/mail/abonnements/desinscrire", json={"message_id": str(m.id)})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_sans_un_clic_le_lien_est_rendu_au_navigateur(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    (m,) = await _mails(db_session, c, ("news@exemple.test", {"list-unsubscribe": "<https://x.test/page>"}, False))
    journal = AsyncMock()
    with patch("services.audit.emit_strict", journal):
        r = (await http.post("/api/mail/abonnements/desinscrire",
                             json={"message_id": str(m.id), "confirme": True})).json()
    assert r == {"mode": "lien", "fait": False, "url": "https://x.test/page", "mailto": None}
    journal.assert_not_called()                     # rien n'est envoyé par le serveur : rien à journaliser


@pytest.mark.asyncio
async def test_un_clic_journal_avant_envoi_puis_post_rfc8058(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    (m,) = await _mails(db_session, c, ("news@exemple.test", UN_CLIC, False))
    ordre: list = []

    async def journal(*a, **k):
        ordre.append(("journal", a[0]))

    def repondre(request):
        ordre.append(("post", str(request.url), request.content))
        return httpx.Response(200)
    vrai = httpx.AsyncClient

    def fabrique(*a, **k):
        k.pop("transport", None)
        k["event_hooks"] = {}        # la vérification réseau est simulée à part (verifier_url)
        return vrai(*a, transport=httpx.MockTransport(repondre), **k)
    with patch("services.audit.emit_strict", journal), patch("httpx.AsyncClient", side_effect=fabrique), \
            patch("services.destination_publique.verifier_url", AsyncMock()):
        r = (await http.post("/api/mail/abonnements/desinscrire",
                             json={"message_id": str(m.id), "confirme": True})).json()
    assert r == {"mode": "un_clic", "fait": True, "statut_http": 200}
    assert ordre[0] == ("journal", "mail_desinscription")
    assert ordre[1] == ("post", "https://lettre.exemple.test/desabo?u=42", b"List-Unsubscribe=One-Click")


@pytest.mark.asyncio
async def test_un_clic_vers_le_reseau_local_refuse_sans_envoi(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    lan = {"list-unsubscribe": "<https://192.168.42.83/desabo>", "list-unsubscribe-post": "List-Unsubscribe=One-Click"}
    (m,) = await _mails(db_session, c, ("news@exemple.test", lan, False))
    journal = AsyncMock()
    with patch("services.audit.emit_strict", journal):
        r = await http.post("/api/mail/abonnements/desinscrire", json={"message_id": str(m.id), "confirme": True})
    assert r.status_code == 400 and "réseau local" in r.json()["detail"]
    journal.assert_not_called()


@pytest.mark.asyncio
async def test_desinscription_d_un_mail_d_un_autre_utilisateur(client, db_session):
    app, http = client
    c = await _boite(db_session, SimpleNamespace(id=uuid.uuid4()))
    (m,) = await _mails(db_session, c, ("news@exemple.test", UN_CLIC, False))
    _en_tant_que(app, CAMILLE)
    r = await http.post("/api/mail/abonnements/desinscrire", json={"message_id": str(m.id), "confirme": True})
    assert r.status_code == 404


# ─── Relève : rattrapage des mails relevés avant M3 ───────────────────────────────────

@pytest.mark.asyncio
async def test_rattrapage_des_mails_releves_avant_m3(db_session):
    from services.mail import releve
    c = await _boite(db_session, CAMILLE)
    anciens = [MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, expediteur=e, entetes_tri=t)
               for i, (e, t) in enumerate([("news@exemple.test", UN_CLIC), ("ami@exemple.test", {"reply-to": "x"}),
                                           ("no-reply@colis.test", None)])]
    db_session.add_all(anciens)
    await db_session.flush()
    # entetes_tri=None depuis l'ORM = JSON null (mail relevé APRÈS M1, sans en-tête de tri) : repris, et
    # l'adresse « no-reply » suffit. Seuls les mails d'avant M1 (colonne SQL NULL) ne sont pas repris.
    assert await releve.rattraper_classement(db_session, MailMessage, c.id) == 2
    assert [m.categorie for m in anciens] == [ab.LETTRES_INFO, None, ab.INFORMATION]
    assert await releve.rattraper_classement(db_session, MailMessage, c.id) == 0   # idempotent
