"""
Tests — écrire dans la boîte, étape 4 (plan mails-ecrire-boite, B1) : corbeille et suppression définitive, à la main.

- « Supprimer » = déplacement vers la corbeille du serveur (`\\Trash`, ou un nom connu quand le serveur ne la marque
  pas), journalisé `supprimer` ; « Restaurer » = retour d'origine, sinon réception ;
- « Supprimer définitivement » : mails de la corbeille seulement, texte « SUPPRIMER » dès deux mails, refus quand une
  pièce jointe n'est pas rangée ET que le mail n'est pas archivé ; `\\Deleted` + `UID EXPUNGE` (ou `EXPUNGE`) ;
  trace sans mail (30 jours), jamais annulable ;
- « Vider la corbeille » : tout ou plus vieux que N jours, depuis le SERVEUR (mails inconnus du cache compris), les
  mails bloqués gardés ; purge des traces ; routes : mes boîtes, une seule à la fois.
"""
# ruff: noqa: F811
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import select

from models.mail import MailAction, MailArchive, MailMessage, MailPiece
from services.mail import corbeille, dossiers, execution, releve
from tests.test_mail_deplacement import ServeurEcriture, _jeu, _serveur
from tests.test_mail_dossiers import LISTE, QUAND
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture

# Relatif à l'heure réelle : « vider ce qui a plus d'un jour » compare avec l'horloge du serveur ; une date
# figée (24/12/2026) faisait échouer le test dès le 26/12.
MAINTENANT = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)


class ServeurCorbeille(ServeurEcriture):
    """Le faux serveur de l'étape 3, qui sait aussi `UID SEARCH ALL` / `BEFORE` (dates par UID, sinon « récent »)."""

    def __init__(self, *a, dates=None, **k):
        super().__init__(*a, **k)
        self.dates = dates or {}

    def uid(self, commande, *args):
        if commande != "SEARCH":
            return super().uid(commande, *args)
        self.commandes.append(("UID SEARCH", *args))
        uids = list(self.uids[self.ouvert])
        if args[0] == "BEFORE":
            borne = datetime.strptime(args[1], "%d-%b-%Y").replace(tzinfo=timezone.utc)
            uids = [u for u in uids if self.dates.get(u, MAINTENANT) < borne]
        return "OK", [" ".join(map(str, uids)).encode()]


# ─── Purs ─────────────────────────────────────────────────────────────────────────────

def test_uids_de_confirmation_et_bloques():
    assert corbeille.uids_de([b"3 7 12"]) == [3, 7, 12] and corbeille.uids_de([b""]) == [] and corbeille.uids_de([None]) == []
    corbeille.verifier_confirmation(1, None)                       # un seul mail : pas de texte
    corbeille.verifier_confirmation(2, " supprimer ")              # casse et espaces indifférents
    with pytest.raises(corbeille.ErreurConfirmation, match="SUPPRIMER"):
        corbeille.verifier_confirmation(2, "oui")
    with pytest.raises(corbeille.ErreurConfirmation):
        corbeille.verifier_confirmation(1, None, toujours=True)

    class M:
        def __init__(self, i):
            self.id = i
    a, b, c = M("a"), M("b"), M("c")
    out = corbeille.bloques([a, b, c], {"a": ["f.pdf", "g.pdf"], "b": ["h.pdf"]}, archives={"b"})
    assert out == {"a": "pièce jointe « f.pdf » (+1) non rangée"}, "b est archivé : sa pièce ne bloque plus"


def test_corbeille_par_nom():
    sans = dossiers.analyser_liste([b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Factures"',
                                    b'(\\HasNoChildren) "/" "Trash"', b'(\\Noselect) "/" "Deleted Items"'])
    assert dossiers.corbeille_par_nom(sans) == "Trash"
    assert dossiers.corbeille_par_nom(dossiers.analyser_liste(LISTE)) is None, "le serveur marque déjà \\Trash"
    assert dossiers.corbeille_par_nom(dossiers.analyser_liste([b'(\\HasNoChildren) "." "INBOX.Corbeille"'])) == "INBOX.Corbeille"
    assert dossiers.corbeille_par_nom(dossiers.analyser_liste([b'(\\HasNoChildren) "/" "Divers"'])) is None


@pytest.mark.asyncio
async def test_synchroniser_reconnait_la_corbeille_par_son_nom(db_session):
    c = await _boite(db_session, CAMILLE)
    liste = dossiers.analyser_liste([b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Trash"'])
    await dossiers.synchroniser(db_session, c, liste)
    assert (await corbeille.corbeille_de(db_session, c)).nom == "Trash"


# ─── IMAP ─────────────────────────────────────────────────────────────────────────────

def _sync(s, dossier="Corbeille", validite=1, uids=None, avant=None, exclure=frozenset()):
    with patch.object(releve, "_connecter", return_value=s):
        return corbeille._expurger_sync(("h", 993, "ssl"), True, "u", "p", dossier, validite, uids, avant, set(exclure))


def test_expurger_sync_uids_donnes_avec_et_sans_uidplus():
    s = ServeurCorbeille(uids={"Corbeille": [5, 6, 7]})
    assert _sync(s, uids=[5, 7]) == {"uidvalidity": 1, "supprimes": [5, 7]} and s.uids["Corbeille"] == [6]
    assert [c[0] for c in s.commandes] == ["SELECT", "UID STORE", "UID EXPUNGE"]
    assert s.commandes[1] == ("UID STORE", "5,7", "+FLAGS.SILENT", "(\\Deleted)")
    s = ServeurCorbeille(uids={"Corbeille": [5, 6, 7]}, uidplus=False)
    _sync(s, uids=[6])
    assert [c[0] for c in s.commandes] == ["SELECT", "UID STORE", "EXPUNGE"] and s.uids["Corbeille"] == [5, 7]


def test_expurger_sync_tout_ou_plus_vieux_que_moins_les_gardes():
    vieux = MAINTENANT - timedelta(days=40)
    s = ServeurCorbeille(uids={"Corbeille": [1, 2, 3]}, dates={1: vieux, 2: vieux})
    assert _sync(s, exclure={2})["supprimes"] == [1, 3] and s.uids["Corbeille"] == [2]
    assert s.commandes[1] == ("UID SEARCH", "ALL")
    s = ServeurCorbeille(uids={"Corbeille": [1, 2, 3]}, dates={1: vieux, 2: vieux})
    assert _sync(s, avant=MAINTENANT - timedelta(days=30))["supprimes"] == [1, 2] and s.uids["Corbeille"] == [3]
    assert s.commandes[1][0:2] == ("UID SEARCH", "BEFORE")
    s = ServeurCorbeille(uids={"Corbeille": []})
    assert _sync(s) == {"uidvalidity": 1, "supprimes": []} and [c[0] for c in s.commandes] == ["SELECT", "UID SEARCH"]


def test_expurger_sync_refuse_uidvalidity_change_et_dossier_inconnu():
    s = ServeurCorbeille(uids={"Corbeille": [1]})
    with pytest.raises(corbeille.ErreurCorbeille, match="a changé"):
        _sync(s, validite=99, uids=[1])
    assert s.uids["Corbeille"] == [1]
    with pytest.raises(corbeille.ErreurCorbeille, match="introuvable"):
        _sync(s, dossier="Nulle part", uids=[1])
    assert _sync(ServeurCorbeille(uids={"Corbeille": [1]}), validite=None, uids=[1])["supprimes"] == [1], "sans UIDVALIDITY connu : pas de contrôle"


# ─── Service ──────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_mettre_a_la_corbeille_puis_restaurer(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _f, arbre = await _jeu(db_session, c)
    s = ServeurCorbeille()
    p1, p2 = _serveur(s)
    with p1, p2:
        actions, cible = await corbeille.mettre_a_la_corbeille(db_session, c, [mails[0]], par=CAMILLE.id)
    assert cible.nom == "Corbeille" and cible.suivi is True
    assert (actions[0].action, actions[0].etat, actions[0].mode, actions[0].raison) == ("supprimer", "faite", "manuel", "mis à la corbeille par vous")
    assert (mails[0].dossier, mails[0].uid) == ("Corbeille", 100) and s.uids["INBOX"] == [2, 3]
    # Un mail mis à la corbeille par le téléphone : connu du cache, sans trace.
    s.uids["Corbeille"].append(55)
    telephone = MailMessage(compte_id=c.id, dossier="Corbeille", uidvalidity=1, uid=55, objet="Du téléphone", date=QUAND)
    db_session.add(telephone)
    await db_session.flush()
    with p1, p2:
        n = await corbeille.restaurer(db_session, c, [mails[0], telephone, mails[1]], par=CAMILLE.id)
    assert n == 2, "mails[1] n'était pas dans la corbeille : ignoré"
    assert mails[0].dossier == "INBOX" and actions[0].etat == "annulee", "retour d'origine = annulation de la mise à la corbeille"
    assert telephone.dossier == "INBOX", "sans trace : vers la réception"
    retour = (await db_session.execute(select(MailAction).where(MailAction.mail_id == telephone.id))).scalar_one()
    assert (retour.action, retour.raison) == ("classer_dossier", "restauré par vous")
    assert s.uids["Corbeille"] == [] and sorted(s.uids["INBOX"]) == [2, 3, 101, 102]


@pytest.mark.asyncio
async def test_sans_corbeille_connue_rien_ne_se_supprime(db_session):
    c = await _boite(db_session, CAMILLE)
    await dossiers.synchroniser(db_session, c, dossiers.analyser_liste([b'(\\HasNoChildren) "/" "INBOX"']))
    m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=1, objet="x", date=QUAND)
    db_session.add(m)
    await db_session.flush()
    with pytest.raises(corbeille.ErreurCorbeille, match="Aucune corbeille"):
        await corbeille.mettre_a_la_corbeille(db_session, c, [m], par=CAMILLE.id)


async def _dans_la_corbeille(db, c, s, mails):
    p1, p2 = _serveur(s)
    with p1, p2:
        await corbeille.mettre_a_la_corbeille(db, c, mails, par=CAMILLE.id)
    return p1, p2


@pytest.mark.asyncio
async def test_supprimer_definitivement_refus_puis_fait_avec_trace(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _f, _arbre = await _jeu(db_session, c)
    s = ServeurCorbeille()
    p1, p2 = await _dans_la_corbeille(db_session, c, s, [mails[0], mails[1]])
    assert sorted(s.uids["Corbeille"]) == [100, 101]
    # Hors de la corbeille : refusé, rien ne bouge.
    with pytest.raises(corbeille.ErreurCorbeille, match="Seuls les mails de la corbeille"):
        await corbeille.supprimer_definitivement(db_session, c, [mails[2]], par=CAMILLE.id, confirmation="SUPPRIMER")
    # Deux mails sans le texte : refusé.
    with pytest.raises(corbeille.ErreurConfirmation):
        await corbeille.supprimer_definitivement(db_session, c, [mails[0], mails[1]], par=CAMILLE.id)
    # Une pièce jointe non rangée et pas d'archive : refusé, en nommant le mail.
    db_session.add(MailPiece(compte_id=c.id, mail_id=mails[0].id, partie="2", nom="facture.pdf", statut="a_ranger"))
    await db_session.flush()
    with pytest.raises(corbeille.ErreurCorbeille, match="« Facture EDF » : pièce jointe « facture.pdf » non rangée"):
        await corbeille.supprimer_definitivement(db_session, c, [mails[0], mails[1]], par=CAMILLE.id, confirmation="SUPPRIMER")
    assert sorted(s.uids["Corbeille"]) == [100, 101], "rien n'a été expurgé"
    # Archivé dans la GED : la pièce ne bloque plus. Fait : traces sans mail, lignes du cache effacées.
    db_session.add(MailArchive(compte_id=c.id, mail_id=mails[0].id, statut="archive"))
    await db_session.flush()
    with p1, p2:
        traces = await corbeille.supprimer_definitivement(db_session, c, [mails[0], mails[1]], par=CAMILLE.id, confirmation="supprimer")
    assert s.uids["Corbeille"] == [] and len(traces) == 2
    t = next(a for a in traces if a.objet == "Facture EDF")
    assert t.mail_id is None and t.action == "supprimer_definitivement" and t.etat == "faite" and t.decide_par == CAMILLE.id
    assert t.objet_lie == {"dossier": "Corbeille", "uid": 100, "uidvalidity": 1, "message_id": "<m1@exemple.test>", "date": QUAND.isoformat()}
    restants = set((await db_session.execute(select(MailMessage.objet).where(MailMessage.compte_id == c.id))).scalars().all())
    assert restants == {"Lettre d'info", "Facture classée"}
    with pytest.raises(execution.ErreurAnnulation, match="ne se défait pas"):
        await execution.annuler(db_session, t, par=CAMILLE.id)
    assert t.etat == "faite"
    d = corbeille.trace_dict(t, {CAMILLE.id: "Camille"})
    assert (d["objet"], d["par"], d["message_id"]) == ("Facture EDF", "Camille", "<m1@exemple.test>")


@pytest.mark.asyncio
async def test_vider_la_corbeille_depuis_le_serveur_en_gardant_les_bloques(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _f, arbre = await _jeu(db_session, c)
    vieux = MAINTENANT - timedelta(days=45)
    s = ServeurCorbeille(dates={100: vieux, 101: vieux, 77: vieux})
    await _dans_la_corbeille(db_session, c, s, [mails[0], mails[1]])
    s.uids["Corbeille"].append(77)       # mis là par le téléphone, inconnu du cache
    db_session.add(MailPiece(compte_id=c.id, mail_id=mails[1].id, partie="2", nom="devis.pdf", statut="a_proposer"))
    await db_session.flush()
    p1, p2 = _serveur(s)
    with pytest.raises(corbeille.ErreurConfirmation):
        await corbeille.vider(db_session, c, arbre["Corbeille"], par=CAMILLE.id)
    with pytest.raises(corbeille.ErreurCorbeille, match="n'est pas la corbeille"):
        await corbeille.vider(db_session, c, arbre["Factures"], par=CAMILLE.id, confirmation="SUPPRIMER")
    # Plus vieux que 60 jours : rien n'est assez vieux.
    with p1, p2, patch.object(corbeille, "_maintenant", return_value=MAINTENANT):
        bilan = await corbeille.vider(db_session, c, arbre["Corbeille"], par=CAMILLE.id, jours=60, confirmation="SUPPRIMER")
    assert bilan["supprimes"] == 0 and sorted(s.uids["Corbeille"]) == [77, 100, 101]
    # Plus vieux que 30 jours : tout sauf le mail à pièce non rangée (gardé et nommé).
    with p1, p2, patch.object(corbeille, "_maintenant", return_value=MAINTENANT):
        bilan = await corbeille.vider(db_session, c, arbre["Corbeille"], par=CAMILLE.id, jours=30, confirmation="SUPPRIMER")
    assert (bilan["supprimes"], bilan["gardes"], bilan["traces"]) == (2, 1, 1), bilan
    assert "« Devis toiture » : pièce jointe « devis.pdf » non rangée" in bilan["motifs"]
    assert s.uids["Corbeille"] == [101]
    restants = set((await db_session.execute(select(MailMessage.objet).where(MailMessage.dossier == "Corbeille"))).scalars().all())
    assert restants == {"Devis toiture"}
    traces = await corbeille.traces(db_session, [c.id])
    assert [t["objet"] for t in traces] == ["Facture EDF"] and traces[0]["faite_le"] is not None


@pytest.mark.asyncio
async def test_purger_traces_apres_trente_jours(db_session):
    c = await _boite(db_session, CAMILLE)
    for objet, il_y_a in (("récente", 2), ("ancienne", 31)):
        db_session.add(MailAction(compte_id=c.id, mail_id=None, action=corbeille.ACTION_DEFINITIF, cible="Corbeille",
                                  objet=objet, etat="faite", mode="manuel", faite_le=datetime.now(timezone.utc) - timedelta(days=il_y_a)))
    db_session.add(MailAction(compte_id=c.id, mail_id=None, action="classer_dossier", cible="Factures", objet="autre",
                              etat="faite", mode="manuel", faite_le=datetime.now(timezone.utc) - timedelta(days=90)))
    await db_session.flush()
    assert await corbeille.purger_traces(db_session, c.id) == 1
    restants = sorted((await db_session.execute(select(MailAction.objet).where(MailAction.compte_id == c.id))).scalars().all())
    assert restants == ["autre", "récente"], "seules les traces de suppression définitive sont purgées"
    assert [t["objet"] for t in await corbeille.traces(db_session, [c.id])] == ["récente"]


# ─── Routes ───────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_routes_corbeille(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    mails, _f, arbre = await _jeu(db_session, c)
    s = ServeurCorbeille()
    p1, p2 = _serveur(s)
    ids = [str(mails[0].id), str(mails[1].id)]
    with p1, p2:
        r = await http.post("/api/mail/messages/supprimer", json={"ids": ids})
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["supprimes"] == 2 and corps["dossier"]["usage"] == "trash" and corps["dossier"]["suivi"] is True
    assert {a["action"] for a in corps["actions"]} == {"supprimer"} and corps["actions"][0]["libelle"] == "mettre à la corbeille"
    r = await http.get("/api/mail/messages", params={"dossier": str(arbre["Corbeille"].id)})
    assert sorted(m["objet"] for m in r.json()["messages"]) == ["Devis toiture", "Facture EDF"]
    # Annuler depuis la suite = restaurer ; puis « Restaurer » sur l'autre.
    aid = (await db_session.execute(select(MailAction.id).where(MailAction.mail_id == mails[0].id))).scalar_one()
    with p1, p2:
        assert (await http.post(f"/api/mail/actions/{aid}/annuler")).status_code == 200
        r = await http.post("/api/mail/messages/restaurer", json={"ids": [str(mails[1].id)]})
    assert r.status_code == 200 and r.json() == {"restaures": 1}
    await db_session.refresh(mails[0])
    await db_session.refresh(mails[1])
    assert mails[0].dossier == "INBOX" and mails[1].dossier == "INBOX" and s.uids["Corbeille"] == []
    # Définitif : hors corbeille 409 ; dans la corbeille, deux mails sans texte 400, avec texte 200 + traces.
    assert (await http.post("/api/mail/messages/supprimer-definitivement", json={"ids": ids, "confirmation": "SUPPRIMER"})).status_code == 409
    with p1, p2:
        await http.post("/api/mail/messages/supprimer", json={"ids": ids})
        assert (await http.post("/api/mail/messages/supprimer-definitivement", json={"ids": ids})).status_code == 400
        r = await http.post("/api/mail/messages/supprimer-definitivement", json={"ids": ids, "confirmation": "SUPPRIMER"})
    assert r.status_code == 200, r.text
    assert r.json()["supprimes"] == 2 and {t["objet"] for t in r.json()["traces"]} == {"Devis toiture", "Facture EDF"}
    assert s.uids["Corbeille"] == []
    r = await http.get("/api/mail/corbeille/traces", params={"compte_id": str(c.id)})
    assert r.status_code == 200 and len(r.json()["traces"]) == 2 and r.json()["jours"] == 30
    # Vider : confirmation obligatoire (400), pas la corbeille (409), puis fait depuis le serveur.
    s.uids["Corbeille"].append(77)
    cid = str(arbre["Corbeille"].id)
    with p1, p2:
        assert (await http.post(f"/api/mail/dossiers/{cid}/vider", json={})).status_code == 400
        assert (await http.post(f"/api/mail/dossiers/{arbre['Factures'].id}/vider", json={"confirmation": "SUPPRIMER"})).status_code == 409
        r = await http.post(f"/api/mail/dossiers/{cid}/vider", json={"confirmation": "SUPPRIMER", "jours": 1})
    assert r.status_code == 200 and r.json()["supprimes"] == 0, "rien n'a plus d'un jour sur le faux serveur"
    with p1, p2:
        r = await http.post(f"/api/mail/dossiers/{cid}/vider", json={"confirmation": "SUPPRIMER"})
    assert r.status_code == 200 and r.json()["supprimes"] == 1 and s.uids["Corbeille"] == []
    # Refus : id inconnu (404), mal formé (404), vide (422), deux boîtes (409), un autre utilisateur (404).
    assert (await http.post("/api/mail/messages/supprimer", json={"ids": [str(uuid.uuid4())]})).status_code == 404
    assert (await http.post("/api/mail/messages/supprimer", json={"ids": ["pas-un-uuid"]})).status_code == 404
    assert (await http.post("/api/mail/messages/supprimer", json={"ids": []})).status_code == 422
    autre = await _boite(db_session, CAMILLE)
    m2 = MailMessage(compte_id=autre.id, dossier="INBOX", uidvalidity=1, uid=1, objet="autre boîte", date=QUAND)
    db_session.add(m2)
    await db_session.flush()
    assert (await http.post("/api/mail/messages/supprimer", json={"ids": [str(mails[2].id), str(m2.id)]})).status_code == 409
    _en_tant_que(app, DOMINIQUE)
    assert (await http.post("/api/mail/messages/supprimer", json={"ids": [str(mails[2].id)]})).status_code == 404
    assert (await http.post(f"/api/mail/dossiers/{cid}/vider", json={"confirmation": "SUPPRIMER"})).status_code == 404
    assert (await http.get("/api/mail/corbeille/traces")).json()["traces"] == []
