"""
Tests — traitement automatique des mails, étape 4 : le BROUILLON DE RÉPONSE préparé par Matothèque seule
(plan mails-traitement-automatique, § 5, décision A3).

Acceptation du plan : aucun appel SMTP (ni dépôt IMAP) dans tout le chemin ; une lettre d'info n'a jamais de
brouillon ; le brouillon s'ouvre dans l'écran de réponse existant (la route rend le texte, modifiable) ; il est dit
dépassé si un nouveau mail arrive dans le fil. Et : IA muette → à décider ; statut posé à la main → annulée ;
« Oublier » retire le texte et garde le refus ; `executer_lot` met un job par ligne ; rejouer ne refait rien.
"""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import text

from models.mail import MailAction, MailMessage
from services.mail import brouillons, execution, reponse, traitement
from tests.test_mail_objets import MAIL, _brut, _jeu
from tests.test_mail_releve import CAMILLE, _en_tant_que, client  # noqa: F401 — fixture
from tests.test_taches import faux  # noqa: F401 — fixture

TEXTE_IA = "Bonjour,\n\nMerci pour l'information : nous serons présents mardi à 18h30.\n\nBonne journée,\nCamille"


def _ia(texte: str = TEXTE_IA):
    async def appel(prompt, _modele):
        assert "18h30" in prompt, "le mail relu est bien montré à l'IA"
        assert "Camille" in prompt, "l'IA écrit au nom de la personne"
        return texte
    return appel


def _jamais(*_a, **_k):
    raise AssertionError("ni dépôt dans la boîte ni envoi : le brouillon reste dans Matothèque (A3)")


async def _ligne(db, **champs):
    """Un mail « à répondre » (Famille) et sa ligne `preparer_reponse` en cours, pour Camille (qui a un nom)."""
    from models.auth import Utilisateur
    if await db.get(Utilisateur, CAMILLE.id) is None:
        db.add(Utilisateur(id=CAMILLE.id, emetteur="test", sub="camille-fictive", identifiant="camille", nom="Camille",
                           role="utilisateur"))
        await db.flush()
    boite, m, a = await _jeu(db, categorie=champs.pop("categorie", "famille"), action="preparer_reponse",
                             avec_agenda=False, avec_liste=False)
    m.statut_propose = "a_repondre"
    for k, v in champs.items():
        setattr(m, k, v)
    await db.commit()
    return boite, m, a


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def test_cle_fil_ignore_les_prefixes_et_la_casse():
    assert brouillons.cle_fil("Re: RE : Réunion  de rentrée") == "réunion de rentrée"
    assert brouillons.cle_fil("TR: Fwd: Facture") == brouillons.cle_fil("facture")
    assert brouillons.cle_fil(None) == "" and brouillons.cle_fil("Réponse rapide") == "réponse rapide"


def test_apercu_tient_sur_une_ligne_bornee():
    assert brouillons.apercu("Bonjour,\n\nMerci.") == "Bonjour, Merci."
    long = brouillons.apercu("mot " * 100)
    assert len(long) <= brouillons.APERCU_MAX and long.endswith("…")


def test_le_module_ne_depose_ni_n_envoie_jamais():
    """Garde structurelle : le chemin automatique ne touche ni IMAP ni SMTP (A3, « rien ne sort seul »)."""
    source = Path(brouillons.__file__).read_text(encoding="utf-8")
    for interdit in ("deposer_brouillon(", "envoyer(", "envoyer_seul", "smtplib", "imaplib", "_deposer_sync"):
        assert interdit not in source, interdit


def test_une_lettre_d_info_n_a_jamais_de_brouillon():
    assert all(s["action"] != "preparer_reponse"
               for s in traitement.suite_prevue("lettres_info", "a_repondre", None, 1.0))
    assert all(s["action"] != "preparer_reponse"
               for s in traitement.suite_prevue("information", "a_repondre", None, 1.0))


# ─── Le job ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_brouillon_prepare_garde_dans_matotheque_sans_rien_ecrire(db_session):
    _b, m, a = await _ligne(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"), \
            patch("services.mail.reponse._deposer_sync", _jamais), patch("services.mail.reponse._envoyer_sync", _jamais), \
            patch("services.mail.epinglage.ouvrir_smtp", _jamais):
        etat = await brouillons.executer(db_session, a, appel=_ia())
    await db_session.commit()
    assert etat == "faite" and a.faite_le
    lie = a.objet_lie
    assert lie["quoi"] == "brouillon" and lie["texte"].startswith("Bonjour,") and lie["modele"] == "llama3.1:latest"
    assert lie["au_nom_de"] == "Camille" and lie["a"] == "direction@lutins.test" and lie["objet"] == "Re: Reunion de rentree"
    assert "Camille" not in lie["texte"].splitlines()[-1], "la signature est ajoutée par la fenêtre, pas par l'IA"
    d = traitement.action_dict(a)
    assert d["objet"] is None and d["brouillon"]["apercu"].startswith("Bonjour, Merci pour l'information")
    # La fenêtre « Répondre » : le texte, et pas dépassé (aucun autre mail du fil).
    b = await brouillons.lire(db_session, a)
    assert b["texte"] == lie["texte"] and b["depasse"] is None and b["mail_id"] == str(m.id)
    # Rejouer le job : la ligne est faite, rien de plus.
    assert await brouillons.executer(db_session, a, appel=_ia("autre texte")) == "faite"
    assert a.objet_lie["texte"] == lie["texte"]


@pytest.mark.asyncio
async def test_ia_muette_ou_geco_laisse_decider(db_session):
    _b, _m, a = await _ligne(db_session)

    async def muette(_p, _m):
        raise TimeoutError("ollama")
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        assert await brouillons.executer(db_session, a, appel=muette) == "a_decider"
    assert "n'a pas répondu" in a.raison
    _b, _m, a2 = await _ligne(db_session, categorie="prioritaire")
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="geco/mistral"):
        assert await brouillons.executer(db_session, a2, appel=_ia()) == "a_decider"
    assert "GECO" in a2.raison


@pytest.mark.asyncio
async def test_statut_pose_ou_lettre_d_info_annule(db_session):
    _b, _m, a = await _ligne(db_session, statut="traite")
    assert await brouillons.executer(db_session, a, appel=_ia()) == "annulee"
    assert execution.MOTIF_MAIN in a.raison
    _b, _m, a2 = await _ligne(db_session, categorie="lettres_info")
    assert await brouillons.executer(db_session, a2, appel=_ia()) == "annulee"
    assert brouillons.MOTIF_SANS_REPONSE in a2.raison


@pytest.mark.asyncio
async def test_mail_illisible_laisse_decider(db_session):
    _b, _m, a = await _ligne(db_session)

    async def parti(_db, _c, _m):
        raise RuntimeError("mail parti de la boîte")
    with patch("services.mail.originaux.lire_original", parti):
        assert await brouillons.executer(db_session, a, appel=_ia()) == "a_decider"
    assert brouillons.MOTIF_ILLISIBLE in a.raison


@pytest.mark.asyncio
async def test_depasse_quand_un_mail_plus_recent_arrive_dans_le_fil(db_session):
    boite, m, a = await _ligne(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await brouillons.executer(db_session, a, appel=_ia())
    # Un autre sujet du même expéditeur : pas dépassé.
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=8, expediteur="direction@lutins.test",
                               objet="Photos de la fête", lu=False, a_pj=False, date=datetime(2026, 12, 3, 8, tzinfo=timezone.utc)))
    await db_session.commit()
    assert (await brouillons.lire(db_session, a))["depasse"] is None
    # Une réponse dans le fil, plus récente : dépassé, avec la date du nouveau mail.
    db_session.add(MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=9, expediteur="Direction@Lutins.test",
                               objet="RE: Réunion de rentrée", lu=False, a_pj=False,
                               date=datetime(2026, 12, 4, 9, tzinfo=timezone.utc)))
    await db_session.commit()
    b = await brouillons.lire(db_session, a)
    assert b["depasse"]["objet"] == "RE: Réunion de rentrée" and b["depasse"]["date"].startswith("2026-12-04T09:00:00")


@pytest.mark.asyncio
async def test_executer_lot_met_un_job_par_ligne_et_respecte_le_statut_pose(db_session):
    boite, m, a = await _ligne(db_session)
    a.etat = "prevue"
    m2 = MailMessage(compte_id=boite.id, dossier="INBOX", uidvalidity=1, uid=8, objet="Déjà répondu", statut="traite",
                     categorie="famille", categorie_par="regle", statut_propose="a_repondre")
    db_session.add(m2)
    await db_session.flush()
    a2 = MailAction(compte_id=boite.id, mail_id=m2.id, action="preparer_reponse", cible="", raison="t", etat="prevue",
                    mode="actif", categorie="famille")
    db_session.add(a2)
    await db_session.flush()
    bilan = await execution.executer_lot(db_session, boite, [a, a2], {m.id: m, m2.id: m2}, {})
    await db_session.commit()
    assert bilan == {"executees": 1, "a_decider": 0}
    assert a.etat == "en_cours" and a.objet_lie["job_id"]
    assert a2.etat == "annulee" and execution.MOTIF_MAIN in a2.raison
    jobs = (await db_session.execute(text("SELECT parametres FROM jobs WHERE type = 'mail_suite_brouillon'"))).scalars().all()
    assert len(jobs) == 1 and str(a.id) in str(jobs[0])
    with pytest.raises(execution.ErreurAnnulation):
        await execution.annuler(db_session, a)


@pytest.mark.asyncio
async def test_route_lit_le_brouillon_puis_oublier(client, db_session):  # noqa: F811
    app, c = client
    _b, _m, a = await _ligne(db_session)
    with patch("services.mail.originaux.lire_original", _brut), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        await brouillons.executer(db_session, a, appel=_ia())
    await db_session.commit()
    _en_tant_que(app, CAMILLE)
    r = await c.get(f"/api/mail/actions/{a.id}/brouillon")
    assert r.status_code == 200, r.text
    assert r.json()["texte"].startswith("Bonjour,") and r.json()["au_nom_de"] == "Camille" and r.json()["depasse"] is None
    # « Oublier » : le texte part, le refus reste, la boîte n'a jamais été touchée.
    with patch("services.mail.reponse._deposer_sync", _jamais), patch("services.mail.reponse._envoyer_sync", _jamais):
        r = await c.post(f"/api/mail/actions/{a.id}/annuler")
    assert r.status_code == 200, r.text
    assert r.json()["etat"] == "annulee" and r.json()["brouillon"] is None
    await db_session.refresh(a)
    assert "texte" not in a.objet_lie and a.objet_lie["oublie"] is True and a.decide_par == CAMILLE.id
    assert (await c.get(f"/api/mail/actions/{a.id}/brouillon")).status_code == 404


def test_les_entetes_relus_servent_la_fenetre_comme_le_job():
    """Le job et la route « Rédiger » lisent les mêmes en-têtes : à qui répondre, objet, texte."""
    e = reponse.lire_entetes(MAIL)
    assert reponse.destinataire(e) == "direction@lutins.test" and reponse.objet_reponse(e["objet"]) == "Re: Reunion de rentree"
