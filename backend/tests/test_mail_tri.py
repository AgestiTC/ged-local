"""
Tests — tri des mails : catégorie et statut proposés (plan mails-tri-pj, M4). Mails, serveurs et IA fictifs.

Acceptation du plan : sur un jeu fictif, chaque mail reçoit une catégorie de la liste ; un mail couvert par
une règle n'appelle pas l'IA ; une correction manuelle survit à un nouveau tri. Et : GECO jamais, une
lettre d'info n'est jamais « à traiter » (T-4), le statut proposé reste distinct du statut posé à la main.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mail import MailCompte, MailMessage, MailTriExemple
from services.mail import tri
from tests.test_mail_releve import CAMILLE, _boite, _en_tant_que, client  # noqa: F401 — fixture

# ─── Règles (pur) ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("entetes, expediteur, objet, pieces, attendu", [
    # Lettre d'info : ses en-têtes de liste l'emportent sur tout le reste (M3), jamais « à traiter » (T-4).
    ({"list-unsubscribe": "<https://x.test/u>"}, "news@amazon.fr", "Votre facture du mois", None, ("lettres_info", None)),
    # Domaine connu ; une facture d'un organisme connu demande une action.
    ({}, "conseiller@mail.credit-agricole.fr", "Votre relevé", None, ("banque", None)),
    ({}, "ne-pas-repondre@dgfip.finances.gouv.fr", "Avis disponible", None, ("administratif", None)),
    ({}, "contact@education.gouv.fr", "Réunion", None, ("ecole", None)),           # le suffixe le plus long gagne
    ({}, "x@ac-lyon.fr", "Sortie scolaire", None, ("ecole", None)),
    ({}, "no-reply@ameli.fr", "Votre facture de soins", None, ("sante", "a_traiter")),
    # Objet ou pièce explicite.
    ({}, "compta@edf.test", "Votre facture d'électricité", None, ("factures", "a_traiter")),
    ({}, "a@x.test", "Document", [{"nom": "Facture-2026-11.pdf", "type": "application/pdf"}], ("factures", "a_traiter")),
    ({}, "a@x.test", "Réunion parents", [{"nom": "invite.ics", "type": "text/calendar"}], ("rendez_vous", "a_traiter")),
    ({}, "a@x.test", "Invitation : point mensuel", None, ("rendez_vous", "a_traiter")),
    ({}, "boutique@shop.test", "Votre commande n°1234 a été expédiée", None, ("commandes", None)),
    ({}, "zabbix@srv.test", "Problem: disque plein sur nas", None, ("supervision", None)),
    # Message automatique sans autre indice : Information (M3).
    ({"auto-submitted": "auto-generated"}, "robot@x.test", "Accusé", None, ("information", None)),
    # Rien de sûr : l'IA verra.
    ({}, "camille@exemple.test", "On se voit samedi ?", None, None),
])
def test_classer(entetes, expediteur, objet, pieces, attendu):
    r = tri.classer(entetes, expediteur, objet, pieces)
    if attendu is None:
        assert r is None
    else:
        assert (r[0], r[2]) == attendu


def _m(**k):
    base = dict(categorie=None, categorie_par=None, tri_raison=None, statut_propose=None, abonnement=None,
                expediteur="compta@edf.test", objet="Votre facture", pieces=None)
    return SimpleNamespace(**{**base, **k})


def test_poser_ne_reecrit_ni_l_ia_ni_l_utilisateur_et_rejoue_les_regles():
    m = _m()
    assert tri.poser(m, {}) is True and (m.categorie, m.categorie_par, m.statut_propose) == ("factures", "regle", "a_traiter")
    assert tri.poser(m, {}) is False, "rejouer la même règle n'écrit rien"
    # Une règle d'avant (M3 : information) est rejouée avec les règles d'aujourd'hui.
    vieux = _m(categorie="information", categorie_par="regle", expediteur="no-reply@ameli.fr", objet="Remboursement")
    assert tri.poser(vieux, {}) is True and vieux.categorie == "sante"
    for par in ("ia", "utilisateur", "ia_echec"):
        fige = _m(categorie="famille" if par != "ia_echec" else None, categorie_par=par)
        assert tri.poser(fige, {}) is False and fige.categorie_par == par
    sans = _m(expediteur="camille@exemple.test", objet="Coucou")
    assert tri.poser(sans, {}) is False and sans.categorie is None, "sans règle : l'IA verra"


def test_lettre_d_info_garde_son_lien_de_desinscription():
    m = _m(expediteur="news@x.test", objet="Promo")
    tri.poser(m, {"list-unsubscribe": "<https://x.test/u>"})
    assert m.categorie == "lettres_info" and m.abonnement["url"] == "https://x.test/u"


def test_lire_tri_ia():
    assert tri.lire_tri_ia({"categorie": "factures", "statut": "a_traiter", "confiance": 0.9, "raison": "facture EDF"}) \
        == ("factures", "a_traiter", "IA locale : facture EDF")
    assert tri.lire_tri_ia({"categorie": "Crèche / école", "statut": "à répondre", "confiance": 0.8})[:2] == ("ecole", "a_repondre")
    assert tri.lire_tri_ia({"categorie": "Famille", "statut": "a_repondre", "confiance": 0.4})[:2] == ("famille", None), \
        "statut peu sûr : pas proposé, la catégorie reste"
    assert tri.lire_tri_ia({"categorie": "lettres_info", "statut": "a_traiter", "confiance": 0.99})[1] is None   # T-4
    assert tri.lire_tri_ia({"categorie": "voyages", "statut": None}) is None, "hors de la liste fermée : refusé"
    assert tri.lire_tri_ia({"categorie": "indesirable"}) is None, "l'indésirable est le verdict de M2, pas du tri"
    assert tri.lire_tri_ia(None) is None and tri.lire_tri_ia({"statut": "a_traiter"}) is None


def test_correction_de_statut():
    ia = _m(categorie="famille", categorie_par="ia", statut_propose="a_repondre")
    assert tri.est_correction_statut(ia, "a_repondre") is False, "confirmer n'est pas corriger"
    assert tri.est_correction_statut(ia, "traite") is False, "traité = avancement"
    assert tri.est_correction_statut(ia, "a_traiter") is True
    assert tri.est_correction_statut(ia, None) is True, "retirer une proposition = « rien à faire »"
    assert tri.est_correction_statut(_m(categorie="famille", categorie_par="ia"), None) is False
    assert tri.est_correction_statut(_m(categorie="famille", categorie_par="ia"), "a_repondre") is True
    assert tri.est_correction_statut(_m(), "a_traiter") is False, "un mail jamais trié n'a rien à corriger"


def test_texte_exemples():
    assert tri.texte_exemples([]) == ""
    ex = SimpleNamespace(expediteur="ecole@x.test", objet="Sortie au musée",
                         propose={"categorie": "information", "statut": None, "par": "ia"},
                         choisi={"categorie": "ecole", "statut": "a_repondre"})
    t = tri.texte_exemples([ex])
    assert "fais comme elle" in t and "proposé Information / rien à faire" in t and "Crèche / école / à répondre" in t


def test_consigne_au_registre():
    from services import prompts
    rendu = prompts.rendre(tri.CLE_PROMPT, categories=tri.texte_categories(), exemples="", mail="Objet : x", texte="y")
    assert "rendez_vous" in rendu and '"categorie"' in rendu and "indesirable" not in tri.texte_categories()


# ─── Relève : règles posées, l'IA en file seulement pour le reste ─────────────────────

class Serveur:
    """Réception : 1 facture (règle), 2 lettre d'info (règle), 3 question d'une amie (IA). Écritures notées."""

    def __init__(self):
        self.ecritures = []

    def select(self, dossier, readonly=False):
        if not readonly:
            self.ecritures.append(("SELECT rw", dossier))
        return "OK", [b"1"]

    def response(self, cle):
        return cle, [b"5"]

    def list(self, *args):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"']

    def uid(self, commande, *args):
        if commande.upper() not in ("SEARCH", "FETCH"):
            self.ecritures.append((commande, args))
        if commande == "SEARCH":
            return "OK", [b"1 2 3"]
        ensemble, quoi = args
        entetes = {1: b"From: EDF <compta@edf.test>\r\nSubject: Votre facture\r\n\r\n",
                   2: b"From: news@x.test\r\nSubject: Les nouveautes\r\nList-Unsubscribe: <https://x.test/u>\r\n\r\n",
                   3: b"From: Camille <camille@exemple.test>\r\nSubject: On se voit samedi ?\r\n\r\n"}
        rep = []
        for u in (int(x) for x in ensemble.split(",") if x):
            if "HEADER" in quoi:
                rep += [(b"%d (UID %d FLAGS () RFC822.SIZE 50 BODY[...] {1}" % (u, u), entetes[u]), b")"]
            elif "FLAGS" in quoi:
                rep.append(b"%d (UID %d FLAGS ())" % (u, u))
        return "OK", rep

    def logout(self):
        pass


@pytest.mark.asyncio
async def test_releve_trie_par_regle_et_enfile_l_ia_pour_le_reste(test_engine):
    from services.mail import releve
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="imap", libelle="Perso", adresse="x@exemple.test",
                       imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.commit()
        cid = c.id
    serveur = Serveur()
    with patch.object(releve, "AsyncSessionLocal", fabrique), patch.object(releve, "_connecter", return_value=serveur), \
            patch.object(releve, "secret_de", AsyncMock(return_value="p")):
        assert (await releve.relever(cid))["tri_en_file"] is True
        assert (await releve.relever(cid))["tri_en_file"] is False       # une tâche attend déjà : pas deux
    assert serveur.ecritures == [], "rien n'est écrit dans la boîte"
    async with fabrique() as db:
        tris = {m.uid: (m.categorie, m.categorie_par, m.statut_propose)
                for m in (await db.execute(select(MailMessage))).scalars().all()}
        assert tris == {1: ("factures", "regle", "a_traiter"), 2: ("lettres_info", "regle", None), 3: (None, None, None)}
        assert (await db.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_tri'"))).scalar() == 1


# ─── IA locale ─────────────────────────────────────────────────────────────────────────

async def _compte_et_mails(fabrique, *specs, utilisateur_id=None):
    """specs : (objet, categorie, categorie_par, indesirable_par)."""
    async with fabrique() as db:
        c = MailCompte(utilisateur_id=utilisateur_id or uuid.uuid4(), fournisseur="imap", libelle="Perso",
                       adresse="x@exemple.test", imap_hote="imap.exemple.test", identifiant="x@exemple.test")
        db.add(c)
        await db.flush()
        for i, (objet, cat, par, ind_par) in enumerate(specs):
            db.add(MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, objet=objet,
                               expediteur=f"e{i}@x.test", categorie=cat, categorie_par=par,
                               indesirable_par=ind_par, indesirable=False if ind_par == "regle" else None))
        await db.commit()
        return c.id, c.utilisateur_id


def _patchs(fabrique, modele="llama3.1:latest"):
    from services.mail import lecture
    return (patch.object(tri, "AsyncSessionLocal", fabrique),
            patch.object(lecture, "debuts_textes", AsyncMock(return_value={})),
            patch("services.runtime_config.model_for", return_value=modele))


@pytest.mark.asyncio
async def test_l_ia_ne_trie_que_ce_qu_aucune_regle_ne_couvre(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, uid = await _compte_et_mails(
        fabrique, ("On se voit samedi ?", None, None, "regle"), ("Sortie au musée", None, None, "regle"),
        ("Votre facture", "factures", "regle", "regle"), ("Compte suspendu", None, None, "douteux"))
    async with fabrique() as db:     # une correction passée de la personne : montrée en exemple
        db.add(MailTriExemple(utilisateur_id=uid, expediteur="ecole@x.test", objet="Kermesse",
                              propose={"categorie": "information", "statut": None, "par": "ia"},
                              choisi={"categorie": "ecole", "statut": "a_repondre"}))
        await db.commit()
    vus = []

    async def appel(prompt, modele):
        vus.append(prompt)
        if "samedi" in prompt:
            return '{"categorie": "famille", "statut": "a_repondre", "confiance": 0.9, "raison": "question d\'une amie"}'
        return '{"categorie": "ecole", "statut": "a_traiter", "confiance": 0.8, "raison": "autorisation à signer"}'

    p1, p2, p3 = _patchs(fabrique)
    with p1, p2, p3:
        bilan = await tri.trier(cid, appel=appel)
    assert bilan == {"tries": 2, "proposes": 2, "echecs": 0} and len(vus) == 2
    assert all("Votre facture" not in p and "suspendu" not in p for p in vus), \
        "ni un mail couvert par une règle, ni un douteux de M2 n'appellent l'IA"
    assert all("Kermesse" in p for p in vus), "les corrections de la personne sont montrées en exemple"
    async with fabrique() as db:
        tris = {m.objet: (m.categorie, m.categorie_par, m.statut_propose, m.statut)
                for m in (await db.execute(select(MailMessage))).scalars().all()}
    assert tris["On se voit samedi ?"] == ("famille", "ia", "a_repondre", None), "proposé, jamais posé à la main"
    assert tris["Sortie au musée"] == ("ecole", "ia", "a_traiter", None)
    assert tris["Votre facture"][:2] == ("factures", "regle")


@pytest.mark.asyncio
async def test_ia_muette_ou_hors_liste_pas_de_boucle(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ = await _compte_et_mails(fabrique, ("a", None, None, "regle"), ("b", None, None, "regle"))
    reponses = iter(['{"categorie": "voyages"}', RuntimeError("Ollama injoignable")])

    async def appel(prompt, modele):
        r = next(reponses)
        if isinstance(r, Exception):
            raise r
        return r

    p1, p2, p3 = _patchs(fabrique)
    with p1, p2, p3:
        assert (await tri.trier(cid, appel=appel))["echecs"] == 2
        assert await tri.trier(cid, appel=AsyncMock()) == {"tries": 0}, "un échec n'est pas retenté en boucle"
    async with fabrique() as db:
        assert {(m.categorie, m.categorie_par) for m in (await db.execute(select(MailMessage))).scalars().all()} \
            == {(None, "ia_echec")}


@pytest.mark.asyncio
async def test_jamais_geco(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ = await _compte_et_mails(fabrique, ("a", None, None, "regle"))
    appel = AsyncMock()
    p1, p2, p3 = _patchs(fabrique, modele="geco/gpt-x")
    with p1, p2, p3:
        assert (await tri.trier(cid, appel=appel))["refuse_geco"] == 1
    appel.assert_not_called()


@pytest.mark.asyncio
async def test_un_choix_pendant_l_ia_l_emporte(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    cid, _ = await _compte_et_mails(fabrique, ("a", None, None, "regle"))

    async def appel(prompt, modele):
        async with fabrique() as db:     # la personne choisit « Famille » pendant que l'IA réfléchit
            m = (await db.execute(select(MailMessage))).scalar_one()
            m.categorie, m.categorie_par = "famille", "utilisateur"
            await db.commit()
        return '{"categorie": "banque", "statut": "a_traiter", "confiance": 0.99}'

    p1, p2, p3 = _patchs(fabrique)
    with p1, p2, p3:
        await tri.trier(cid, appel=appel)
    async with fabrique() as db:
        m = (await db.execute(select(MailMessage))).scalar_one()
        assert (m.categorie, m.categorie_par, m.statut_propose) == ("famille", "utilisateur", None)


# ─── Routes : statut affiché, tuile « Proposés », corrections ──────────────────────────

@pytest.mark.asyncio
async def test_statut_propose_tuiles_et_corrections(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    specs = [("Votre facture", "factures", "regle", "a_traiter", None),
             ("On se voit samedi ?", "famille", "ia", "a_repondre", None),
             ("Devis", "administratif", "ia", "a_traiter", "a_repondre"),     # statut posé à la main : il l'emporte
             ("Les nouveautés", "lettres_info", "regle", None, None),
             ("Sans tri", None, None, None, None)]
    ms = []
    for i, (objet, cat, par, propose, statut) in enumerate(specs):
        m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=i + 1, expediteur=f"e{i}@x.test",
                        objet=objet, lu=False, categorie=cat, categorie_par=par, statut_propose=propose,
                        statut=statut, indesirable=False, indesirable_par="regle")
        db_session.add(m)
        ms.append(m)
    await db_session.flush()

    compteurs = (await http.get("/api/mail/tableau")).json()["compteurs"]
    assert (compteurs["a_traiter"], compteurs["a_repondre"], compteurs["proposes"], compteurs["a_trier"]) == (1, 2, 2, 1)

    async def liste(params):
        return sorted(m["objet"] for m in (await http.get("/api/mail/messages", params=params)).json()["messages"])

    assert await liste({"statut": "a_traiter"}) == ["Votre facture"]
    assert await liste({"statut": "a_repondre"}) == ["Devis", "On se voit samedi ?"]
    assert await liste({"statut": "proposes"}) == ["On se voit samedi ?", "Votre facture"]
    assert await liste({"statut": "sans"}) == ["Les nouveautés", "Sans tri"]
    dico = (await http.get("/api/mail/messages", params={"statut": "a_traiter"})).json()["messages"][0]
    assert (dico["statut"], dico["statut_propose"], dico["categorie_par"]) == (None, "a_traiter", "regle")

    # Confirmer la proposition : pas une correction, aucun exemple.
    assert (await http.patch(f"/api/mail/messages/{ms[0].id}", json={"statut": "a_traiter"})).status_code == 200
    assert (await db_session.execute(select(MailTriExemple))).scalars().all() == []

    # Corriger le statut proposé (« à répondre » → rien à faire) : le tri est figé, l'exemple gardé.
    r = (await http.patch(f"/api/mail/messages/{ms[1].id}", json={"statut": None})).json()
    assert (r["statut"], r["statut_propose"], r["categorie_par"]) == (None, None, "utilisateur")

    # Changer la catégorie : figée aussi, et un nouveau tri par règle ne la réécrit pas.
    r = await http.patch(f"/api/mail/messages/{ms[3].id}/categorie", json={"categorie": "famille"})
    assert r.status_code == 200 and (r.json()["categorie"], r.json()["categorie_par"]) == ("famille", "utilisateur")
    assert (await http.patch(f"/api/mail/messages/{ms[3].id}/categorie", json={"categorie": "voyages"})).status_code == 422
    await db_session.refresh(ms[3])
    assert tri.poser(ms[3], {"list-unsubscribe": "<https://x.test/u>"}) is False and ms[3].categorie == "famille"

    exemples = (await db_session.execute(select(MailTriExemple))).scalars().all()
    assert sorted((e.propose["categorie"], e.propose["statut"], e.choisi["categorie"], e.choisi["statut"]) for e in exemples) \
        == [("famille", "a_repondre", "famille", None), ("lettres_info", None, "famille", None)]
    compteurs = (await http.get("/api/mail/tableau")).json()["compteurs"]
    assert (compteurs["a_repondre"], compteurs["proposes"]) == (1, 0)


@pytest.mark.asyncio
async def test_categorie_du_mail_d_un_autre_refusee(client, db_session):
    app, http = client
    autre = SimpleNamespace(id=uuid.uuid4(), nom="Autre", identifiant="autre", role="utilisateur")
    c = await _boite(db_session, autre)
    m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, expediteur="a@x.test", objet="x")
    db_session.add(m)
    await db_session.flush()
    _en_tant_que(app, CAMILLE)
    assert (await http.patch(f"/api/mail/messages/{m.id}/categorie", json={"categorie": "famille"})).status_code == 404
