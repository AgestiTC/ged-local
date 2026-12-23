"""
Tests — traitement automatique des mails, étape 1 : la SUITE PRÉVUE, à blanc (plan mails-traitement-automatique).

Acceptation du plan : sur un jeu de mails fictifs, chaque catégorie produit la suite du tableau (§ 4) ; le mode
`eteint` n'écrit rien ; aucun appel à `ranger`, `lier` ni `deposer_brouillon` en mode `a_blanc`. Et : le calcul
est rejouable (pas de doublon), une suite sous le seuil est « à décider », l'écran reçoit la suite, le filtre et
le compteur « À décider », les réglages sont validés, la boîte s'ouvre par sa personne (A4).
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailAction, MailCompte, MailMessage, MailPiece
from services.mail import traitement
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture


def _piece(statut="a_ranger", confiance=0.95, destination="/Factures/EDF", **extra):
    prop = None if confiance is None else {"profil_id": "p1", "destination": destination, "confiance": confiance, **extra}
    return SimpleNamespace(id=uuid.uuid4(), nom="facture.pdf", statut=statut, proposition=prop)


def _actions(suites):
    return [(s["action"], s["etat"]) for s in suites]


# ─── Pur : le tableau du plan ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("categorie, statut, attendu", [
    ("factures", "a_traiter", [("creer_tache", "prevue")]),
    ("banque", None, [("creer_tache", "prevue")]),
    ("sante", "a_traiter", [("creer_tache", "prevue")]),
    ("administratif", "a_traiter", [("creer_tache", "prevue")]),
    ("rendez_vous", "a_traiter", [("proposer_rdv", "prevue")]),
    ("commandes", None, [("marquer_traite", "prevue"), ("creer_tache", "prevue")]),
    ("famille", "a_repondre", [("preparer_reponse", "prevue")]),
    ("prioritaire", "a_repondre", [("preparer_reponse", "prevue")]),
    ("information", None, [("marquer_traite", "prevue")]),
    ("lettres_info", None, [("marquer_traite", "prevue")]),
    ("supervision", None, [("marquer_traite", "prevue")]),
    # Prioritaire ou Famille sans question : la personne décide, rien d'automatique.
    ("prioritaire", "a_traiter", []),
    ("famille", None, []),
    # Pas encore trié, ou catégorie inconnue : rien.
    (None, None, []),
    ("voyages", None, []),
])
def test_suite_par_categorie(categorie, statut, attendu):
    assert _actions(traitement.suite_prevue(categorie, statut, None, 1.0)) == attendu


def test_une_information_n_a_jamais_de_reponse_a_preparer():
    """T-4 : même si un statut « à répondre » traînait, une lettre d'info est seulement marquée traitée."""
    assert _actions(traitement.suite_prevue("lettres_info", "a_repondre", None, 1.0)) == [("marquer_traite", "prevue")]


def test_pieces_jointes_sures_ou_a_decider():
    sure, douteuse, proche, sans_prop = (_piece(), _piece(confiance=0.5), _piece(proche=True), _piece(confiance=None))
    pas_encore, rangee = _piece(statut="a_proposer"), _piece(statut="range")
    s = traitement.suite_prevue("factures", "a_traiter", [sure, douteuse, proche, sans_prop, pas_encore, rangee], 1.0)
    par_cible = {x["cible"]: x for x in s if x["action"] == "ranger_piece"}
    assert set(par_cible) == {str(sure.id), str(douteuse.id), str(proche.id), str(sans_prop.id)}, \
        "une pièce pas encore proposée attend ; une pièce rangée n'a rien"
    assert par_cible[str(sure.id)]["etat"] == "prevue" and "/Factures/EDF" in par_cible[str(sure.id)]["raison"]
    assert par_cible[str(douteuse.id)]["etat"] == "a_decider" and "peu sûre" in par_cible[str(douteuse.id)]["raison"]
    assert par_cible[str(proche.id)]["etat"] == "a_decider" and "presque identique" in par_cible[str(proche.id)]["raison"]
    assert par_cible[str(sans_prop.id)]["etat"] == "a_decider" and par_cible[str(sans_prop.id)]["confiance"] is None
    assert s[-1]["action"] == "creer_tache", "la tâche vient après les pièces"


def test_seuil_de_confiance_et_tri_par_l_ia():
    # Le tri par une règle vaut 1.0 ; l'IA locale 0.8 (le seuil par défaut) : un seuil plus haut l'envoie « à décider ».
    assert (traitement.confiance_du_tri("regle"), traitement.confiance_du_tri("ia"), traitement.confiance_du_tri(None)) == (1.0, 0.8, None)
    assert _actions(traitement.suite_prevue("lettres_info", None, None, 0.8, seuil=0.85)) == [("marquer_traite", "a_decider")]
    assert _actions(traitement.suite_prevue("lettres_info", None, None, 0.7, seuil=0.8)) == [("marquer_traite", "a_decider")]
    assert _actions(traitement.suite_prevue("lettres_info", None, None, 0.7, seuil=0.6)) == [("marquer_traite", "prevue")]
    assert _actions(traitement.suite_prevue("lettres_info", None, None, None, seuil=0.8)) == [("marquer_traite", "prevue")], \
        "confiance inconnue : pas un motif de blocage"
    # Commandes (étape 3) : la tâche de suivi est toujours prévue ; c'est le job qui lit la date de livraison.
    s = traitement.suite_prevue("commandes", None, None, 1.0)
    assert _actions(s) == [("marquer_traite", "prevue"), ("creer_tache", "prevue")] and s[1]["cible"] == "livraison"


def test_mode_effectif_et_categories():
    assert traitement.mode_effectif("actif", "factures", ("factures",), True) == "actif"
    assert traitement.mode_effectif("actif", "factures", ("factures",), False) == "a_blanc", "boîte non ouverte (A4)"
    assert traitement.mode_effectif("actif", "banque", ("factures",), True) == "a_blanc", "catégorie fermée (A1)"
    assert traitement.mode_effectif("a_blanc", "factures", ("factures",), True) == "a_blanc"
    assert traitement.lire_categories(" Factures, banque,factures, voyages ,") == ("factures", "banque")
    assert traitement.categories_inconnues("factures, voyages") == ["voyages"]
    for a in traitement.ACTIONS:
        assert traitement.ACTIONS[a]


# ─── Lot de fond : écrit, n'exécute rien ───────────────────────────────────────────────────────────

async def _jeu(fabrique, *, traitement_auto=False):
    """Une boîte et des mails triés : facture avec PJ sûre et PJ douteuse, rendez-vous, lettre d'info,
    commande triée par l'IA, mail déjà traité à la main, mail pas encore trié, indésirable."""
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=CAMILLE.id, fournisseur="imap", libelle="Perso", adresse="c@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="c@exemple.test", traitement_auto=traitement_auto)
        db.add(c)
        await db.flush()
        specs = [("Votre facture EDF", "factures", "regle", "a_traiter", None, False),
                 ("Invitation : réunion", "rendez_vous", "regle", "a_traiter", None, False),
                 ("Les nouveautés", "lettres_info", "regle", None, None, False),
                 ("Commande expédiée", "commandes", "ia", None, None, False),   # tri par l'IA : confiance 0.8
                 ("Devis signé", "administratif", "ia", "a_traiter", "traite", False),
                 ("Sans tri", None, None, None, None, False),
                 ("Gagnez un iPhone", "lettres_info", "regle", None, None, True)]
        ms = []
        for i, (objet, cat, par, propose, statut, ind) in enumerate(specs):
            m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=objet,
                            expediteur=f"e{i}@x.test", categorie=cat, categorie_par=par, statut_propose=propose,
                            statut=statut, indesirable=ind, indesirable_par="regle")
            db.add(m)
            ms.append(m)
        await db.flush()
        db.add(MailPiece(compte_id=c.id, mail_id=ms[0].id, partie="2", nom="facture.pdf", statut="a_ranger",
                         proposition={"profil_id": "p1", "destination": "/Factures/EDF", "confiance": 0.95}))
        db.add(MailPiece(compte_id=c.id, mail_id=ms[0].id, partie="3", nom="cgv.pdf", statut="a_ranger",
                         proposition={"profil_id": "p1", "destination": "/Divers", "confiance": 0.4}))
        await db.commit()
        return c.id, [m.id for m in ms]


def _reglages(mode="a_blanc", categories=(), seuil=0.8):
    return patch.object(traitement, "reglages", return_value={"mode": mode, "seuil": seuil, "categories": tuple(categories)})


@pytest.mark.asyncio
async def test_mode_eteint_n_ecrit_rien(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("eteint"):
        async with fabrique() as db:
            assert await traitement.enfiler_si_besoin(db, cid) is False
        assert (await traitement.calculer(cid))["ignore"] is True
    async with fabrique() as db:
        assert (await db.execute(select(MailAction))).scalars().all() == []
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs"))).scalar() == 0


@pytest.mark.asyncio
async def test_a_blanc_ecrit_les_suites_sans_rien_faire_et_reste_rejouable(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids = await _jeu(fabrique)
    from services.mail import depuis_mail, pieces, reponse
    ranger, lier, deposer = AsyncMock(), AsyncMock(), AsyncMock()
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("a_blanc"), \
            patch.object(pieces, "ranger", ranger), patch.object(depuis_mail, "lier", lier), \
            patch.object(reponse, "deposer_brouillon", deposer):
        async with fabrique() as db:
            assert await traitement.enfiler_si_besoin(db, cid, "Perso") is True
            assert await traitement.enfiler_si_besoin(db, cid) is False, "une passe attend déjà : pas deux"
            await db.commit()
        bilan = await traitement.calculer(cid)
        assert (bilan["examines"], bilan["ecrites"], bilan["a_decider"]) == (4, 7, 1)
        assert await traitement.calculer(cid) == {**bilan, "ecrites": 0, "a_decider": 0}, "rejouer n'écrit rien de plus"
    assert not ranger.called and not lier.called and not deposer.called, "à blanc : rien n'est exécuté"
    async with fabrique() as db:
        actions = (await db.execute(select(MailAction))).scalars().all()
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_traitement'"))).scalar() == 1
    par_mail = {}
    for a in actions:
        par_mail.setdefault(a.mail_id, []).append((a.action, a.etat, a.mode))
    facture, rdv, lettre, commande = (sorted(par_mail[ids[i]]) for i in range(4))
    assert facture == [("creer_tache", "prevue", "a_blanc"), ("ranger_piece", "a_decider", "a_blanc"),
                       ("ranger_piece", "prevue", "a_blanc")]
    assert rdv == [("proposer_rdv", "prevue", "a_blanc")] and lettre == [("marquer_traite", "prevue", "a_blanc")]
    assert commande == [("creer_tache", "prevue", "a_blanc"), ("marquer_traite", "prevue", "a_blanc")], \
        "tri par l'IA (0.8) au seuil 0.8 : prévue"
    assert set(par_mail) == set(ids[:4]), "statut posé à la main, non trié, indésirable : aucune suite"
    assert all(a.categorie and a.objet and a.expediteur for a in actions), "le journal se lit sans le mail"


@pytest.mark.asyncio
async def test_actif_seulement_pour_une_categorie_ouverte_et_une_boite_ouverte(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, ids = await _jeu(fabrique, traitement_auto=True)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("actif", ("factures",), seuil=0.6):
        await traitement.calculer(cid)
    async with fabrique() as db:
        modes = {(a.mail_id, a.action): a.mode for a in (await db.execute(select(MailAction))).scalars().all()}
    assert modes[(ids[0], "creer_tache")] == "actif" and modes[(ids[0], "ranger_piece")] == "actif"
    assert modes[(ids[1], "proposer_rdv")] == "a_blanc" and modes[(ids[3], "marquer_traite")] == "a_blanc"


@pytest.mark.asyncio
async def test_handler_enregistre(test_engine):
    from services.job_worker import JobContext, _HANDLERS
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ = await _jeu(fabrique)
    with patch.object(traitement, "AsyncSessionLocal", fabrique), _reglages("a_blanc"):
        r = await _HANDLERS[traitement.TYPE_JOB](JobContext("j", traitement.TYPE_JOB, {"compte_id": str(cid)}, None))
    assert r["ecrites"] == 7


# ─── Écran : suite, filtre et compteur « À décider », interrupteur de la boîte ─────────────────────

@pytest.mark.asyncio
async def test_liste_filtre_compteur_et_boite(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    m1 = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, objet="Votre facture", expediteur="a@x.test",
                     categorie="factures", categorie_par="regle", statut_propose="a_traiter", indesirable=False)
    m2 = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=2, objet="Nouveautés", expediteur="b@x.test",
                     categorie="lettres_info", categorie_par="regle", indesirable=False)
    db_session.add_all([m1, m2])
    await db_session.flush()
    db_session.add_all([
        MailAction(compte_id=c.id, mail_id=m1.id, action="ranger_piece", cible="p1", raison="cgv.pdf : peu sûre",
                   confiance=0.4, etat="a_decider", mode="a_blanc", categorie="factures"),
        MailAction(compte_id=c.id, mail_id=m1.id, action="creer_tache", raison="Factures : à payer", confiance=1.0,
                   etat="prevue", mode="a_blanc", categorie="factures"),
        MailAction(compte_id=c.id, mail_id=m2.id, action="marquer_traite", raison="Lettre d'info", confiance=1.0,
                   etat="prevue", mode="a_blanc", categorie="lettres_info")])
    await db_session.flush()

    with _reglages("a_blanc"):
        tableau = (await http.get("/api/mail/tableau")).json()
    assert tableau["compteurs"]["a_decider"] == 1 and tableau["traitement_auto"] == {"mode": "a_blanc", "boites_ouvertes": []}

    tous = (await http.get("/api/mail/messages")).json()["messages"]
    suite = {m["objet"]: sorted((s["action"], s["libelle"], s["etat"]) for s in m["suite"]) for m in tous}
    assert suite == {"Votre facture": [("creer_tache", "créer une tâche", "prevue"),
                                       ("ranger_piece", "ranger la pièce jointe", "a_decider")],
                     "Nouveautés": [("marquer_traite", "marquer traité", "prevue")]}
    a_decider = (await http.get("/api/mail/messages", params={"a_decider": "true"})).json()["messages"]
    assert [m["objet"] for m in a_decider] == ["Votre facture"]

    # A4 : la personne ouvre SA boîte ; la réponse et le tableau le disent.
    r = await http.patch(f"/api/mail/comptes/{c.id}", json={"traitement_auto": True})
    assert r.status_code == 200 and r.json()["traitement_auto"] is True
    with _reglages("a_blanc"):
        assert (await http.get("/api/mail/tableau")).json()["traitement_auto"]["boites_ouvertes"] == [str(c.id)]
    assert (await http.get("/api/mail/comptes")).json()["comptes"][0]["traitement_auto"] is True


@pytest.mark.asyncio
async def test_reglages_valides(client):
    _, http = client
    put = lambda corps: http.put("/api/system/config", json=corps)  # noqa: E731
    assert (await put({"mail_auto_mode": "turbo"})).status_code == 422
    assert (await put({"mail_auto_seuil": "1.5"})).status_code == 422
    assert (await put({"mail_auto_seuil": "abc"})).status_code == 422
    assert (await put({"mail_auto_categories": "factures, voyages"})).status_code == 422
    r = await put({"mail_auto_mode": "a_blanc", "mail_auto_seuil": "0,75", "mail_auto_categories": "factures, banque"})
    assert r.status_code == 200
    try:
        assert traitement.reglages() == {"mode": "a_blanc", "seuil": 0.75, "categories": ("factures", "banque")}
    finally:
        await put({"mail_auto_mode": "eteint", "mail_auto_seuil": "", "mail_auto_categories": ""})
    assert traitement.reglages() == {"mode": "eteint", "seuil": 0.8, "categories": ()}
