"""
Tests — écrire dans la boîte, étape 3 (plan mails-ecrire-boite) : déplacer un mail, gérer les dossiers.

- `UID MOVE` quand le serveur l'annonce, sinon `COPY` + `\\Deleted` + `UID EXPUNGE` (ou `EXPUNGE`) ; `COPYUID` lu ;
- un UIDVALIDITY qui a changé refuse le geste ; le cache suit (dossier, UID), la ligne garde son `Message-ID` ;
- journal `mail_actions` (`classer_dossier`, mode manuel, état faite) ; Annuler = retour au même endroit ;
- le dossier cible devient suivi ; un mail d'une autre boîte ou un dossier `\\Noselect` sont refusés ;
- dossiers : créer (UTF-7 modifié, sous-dossier avec le délimiteur), renommer (cache et enfants suivent, jamais un
  usage spécial), supprimer (vide seulement) ; routes : mes boîtes seulement.
"""
# ruff: noqa: F811
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from models.mail import MailAction, MailDossier, MailMessage
from services.mail import deplacement, dossiers, execution, lecture, releve
from tests.test_mail_dossiers import LISTE, QUAND
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture


# ─── Purs ─────────────────────────────────────────────────────────────────────────────

def test_ensemble_uids_et_copyuid():
    assert deplacement._ensemble_uids("1:3,7") == [1, 2, 3, 7]
    assert deplacement._ensemble_uids("9:7") == [7, 8, 9] and deplacement._ensemble_uids("") == []
    assert deplacement.analyser_copyuid([b"42 1:3,7 10:13"]) == (42, {1: 10, 2: 11, 3: 12, 7: 13})
    assert deplacement.analyser_copyuid([None]) == (None, {}) and deplacement.analyser_copyuid(None) == (None, {})
    assert deplacement.analyser_copyuid([b"42 1:3 10"]) == (42, {}), "tailles différentes : rien n'est deviné"


def test_nom_serveur_et_nom_cache():
    class C:
        spam_dossier = "Junk E-mail"
    assert deplacement.nom_serveur(C(), "INBOX") == "INBOX" and deplacement.nom_serveur(C(), "Spam") == "Junk E-mail"
    assert deplacement.nom_serveur(C(), "Factures/2026") == "Factures/2026"
    assert deplacement.nom_cache_de(C(), "inbox") == "INBOX" and deplacement.nom_cache_de(C(), "Junk E-mail") == "Spam"
    assert deplacement.nom_cache_de(C(), "Factures") == "Factures"
    C.spam_dossier = None
    with pytest.raises(deplacement.ErreurDeplacement):
        deplacement.nom_serveur(C(), "Spam")


def test_encoder_utf7_et_valider_libelle():
    assert dossiers.encoder_utf7("Reçu & vu") == "Re&AOc-u &- vu"
    assert dossiers.decoder_utf7(dossiers.encoder_utf7("日本語 / été")) == "日本語 / été"
    assert dossiers.encoder_utf7("Factures") == "Factures"
    assert dossiers.valider_libelle("  Devis 2026 ", "/") == "Devis 2026"
    for mauvais in ("", "   ", "a/b", 'x"y', "x%y", "..", "a" * 101, "tab\tx"):
        with pytest.raises(ValueError):
            dossiers.valider_libelle(mauvais, "/")
    assert dossiers.valider_libelle("a/b", ".") == "a/b", "le délimiteur seul est interdit"


def test_dossier_imap_connait_les_dossiers_suivis():
    class C:
        spam_dossier = "Junk"

    class M:
        def __init__(self, d):
            self.dossier = d
    assert lecture.dossier_imap(C(), M("INBOX")) == "INBOX" and lecture.dossier_imap(C(), M("Spam")) == "Junk"
    assert lecture.dossier_imap(C(), M("Factures/2026")) == "Factures/2026"


# ─── Faux serveur qui écrit ───────────────────────────────────────────────────────────

class ServeurEcriture:
    """Dossiers → liste d'UID ; UIDVALIDITY par dossier ; MOVE / UIDPLUS / COPYUID réglables. Note chaque commande."""

    def __init__(self, uids=None, validites=None, move=True, uidplus=True, copyuid=True, liste=None):
        self.uids = uids if uids is not None else {"INBOX": [1, 2, 3], "Spam": [7], "Factures": [11, 12], "Factures/2026": [21],
                                                   "Corbeille": [], "Archives/Courrier ind&AOk-sirable": []}
        self.validites = validites if validites is not None else {d: 1 for d in self.uids}
        self.capabilities = tuple(c for c, ok in (("IMAP4REV1", True), ("MOVE", move), ("UIDPLUS", uidplus)) if ok)
        self.copyuid, self.liste = copyuid, list(liste if liste is not None else LISTE)
        self.ouvert, self.commandes, self.dernier_copyuid, self.prochain = None, [], None, 100

    def select(self, dossier, readonly=False):
        dossier = dossier.strip('"')
        self.commandes.append(("SELECT", dossier, readonly))
        if dossier not in self.uids:
            return "NO", [b"inconnu"]
        self.ouvert, self.dernier_copyuid = dossier, None
        return "OK", [str(len(self.uids[dossier])).encode()]

    def response(self, cle):
        if cle == "UIDVALIDITY":
            return cle, [str(self.validites[self.ouvert]).encode()]
        if cle == "COPYUID":
            return cle, [self.dernier_copyuid]
        return cle, [None]

    def _copier(self, ensemble, cible):
        cible = cible.strip('"')
        if cible not in self.uids:
            return "NO", [b"[TRYCREATE] inconnu"]
        sources = [int(x) for x in ensemble.split(",")]
        nouveaux = []
        for u in sources:
            self.uids[cible].append(self.prochain)
            nouveaux.append(self.prochain)
            self.prochain += 1
        if self.copyuid:
            self.dernier_copyuid = f"{self.validites[cible]} {ensemble} {','.join(map(str, nouveaux))}".encode()
        return "OK", [b"done"]

    def uid(self, commande, *args):
        self.commandes.append(("UID " + commande, *args))
        if commande == "MOVE":
            typ, rep = self._copier(args[0], args[1])
            if typ == "OK":
                self.uids[self.ouvert] = [u for u in self.uids[self.ouvert] if str(u) not in args[0].split(",")]
            return typ, rep
        if commande == "COPY":
            return self._copier(args[0], args[1])
        if commande == "STORE":
            self.marques = [int(x) for x in args[0].split(",")]
            return "OK", [b""]
        if commande == "EXPUNGE":
            self.uids[self.ouvert] = [u for u in self.uids[self.ouvert] if u not in self.marques]
            return "OK", [b""]
        raise AssertionError(commande)

    def expunge(self):
        self.commandes.append(("EXPUNGE",))
        self.uids[self.ouvert] = [u for u in self.uids[self.ouvert] if u not in getattr(self, "marques", [])]
        return "OK", [b""]

    def list(self, *args):
        self.commandes.append(("LIST",))
        return "OK", list(self.liste)

    def create(self, nom):
        nom = nom.strip('"')
        self.commandes.append(("CREATE", nom))
        if nom in self.uids:
            return "NO", [b"existe"]
        self.uids[nom], self.validites[nom] = [], 9
        self.liste.append(f'(\\HasNoChildren) "/" "{nom}"'.encode())
        return "OK", [b""]

    def rename(self, de, vers):
        de, vers = de.strip('"'), vers.strip('"')
        self.commandes.append(("RENAME", de, vers))
        if de not in self.uids:
            return "NO", [b"inconnu"]
        for nom in [n for n in self.uids if n == de or n.startswith(de + "/")]:
            apres = vers + nom[len(de):]
            self.uids[apres], self.validites[apres] = self.uids.pop(nom), self.validites.pop(nom)
            self.liste = [ligne.replace(f'"{nom}"'.encode(), f'"{apres}"'.encode()) for ligne in self.liste]
        return "OK", [b""]

    def delete(self, nom):
        nom = nom.strip('"')
        self.commandes.append(("DELETE", nom))
        if nom not in self.uids:
            return "NO", [b"inconnu"]
        del self.uids[nom]
        self.liste = [ligne for ligne in self.liste if f'"{nom}"'.encode() not in ligne]
        return "OK", [b""]

    def close(self):
        self.commandes.append(("CLOSE",))
        return "OK", [b""]

    def logout(self):
        pass


def _sync(serveur, source="INBOX", validite=1, uids=(1, 2), cible="Factures"):
    with patch.object(releve, "_connecter", return_value=serveur):
        return deplacement._deplacer_sync(("h", 993, "ssl"), True, "u", "p", source, validite, list(uids), cible)


def test_deplacer_sync_avec_move_lit_copyuid():
    s = ServeurEcriture()
    r = _sync(s)
    assert r == {"uidvalidity_cible": 1, "correspondance": {1: 100, 2: 101}}
    assert s.uids["INBOX"] == [3] and s.uids["Factures"] == [11, 12, 100, 101]
    assert [c[0] for c in s.commandes] == ["SELECT", "UID MOVE"]
    assert s.commandes[1] == ("UID MOVE", "1,2", "Factures")


def test_deplacer_sync_sans_move_copie_puis_efface():
    s = ServeurEcriture(move=False)
    r = _sync(s)
    assert r["correspondance"] == {1: 100, 2: 101} and s.uids["INBOX"] == [3]
    assert [c[0] for c in s.commandes] == ["SELECT", "UID COPY", "UID STORE", "UID EXPUNGE"]
    assert s.commandes[2] == ("UID STORE", "1,2", "+FLAGS.SILENT", "(\\Deleted)")
    s = ServeurEcriture(move=False, uidplus=False)
    _sync(s)
    assert [c[0] for c in s.commandes] == ["SELECT", "UID COPY", "UID STORE", "EXPUNGE"] and s.uids["INBOX"] == [3]


def test_deplacer_sync_refuse_uidvalidity_change_et_dossier_inconnu():
    s = ServeurEcriture()
    with pytest.raises(deplacement.ErreurDeplacement, match="a changé"):
        _sync(s, validite=99)
    assert s.uids["INBOX"] == [1, 2, 3], "rien n'a bougé"
    with pytest.raises(deplacement.ErreurDeplacement, match="introuvable"):
        _sync(s, source="Nulle part")
    with pytest.raises(deplacement.ErreurDeplacement, match="refuse"):
        _sync(s, cible="Nulle part")
    assert _sync(ServeurEcriture(copyuid=False)) == {"uidvalidity_cible": None, "correspondance": {}}


# ─── Service et routes, en base ───────────────────────────────────────────────────────

async def _jeu(db, c, serveur=None):
    """L'arbre LISTE en base ; trois mails dans INBOX, un dans Factures."""
    await dossiers.synchroniser(db, c, dossiers.analyser_liste(LISTE))
    mails = []
    for uid, objet in ((1, "Facture EDF"), (2, "Devis toiture"), (3, "Lettre d'info")):
        m = MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=1, uid=uid, objet=objet, date=QUAND,
                        message_id=f"<m{uid}@exemple.test>", expediteur="edf@exemple.test", categorie="factures")
        db.add(m)
        mails.append(m)
    f = MailMessage(compte_id=c.id, dossier="Factures", uidvalidity=1, uid=11, objet="Facture classée", date=QUAND)
    db.add(f)
    await db.flush()
    arbre = {d.nom: d for d in (await db.execute(select(MailDossier).where(MailDossier.compte_id == c.id))).scalars().all()}
    return mails, f, arbre


def _serveur(s):
    return (patch.object(releve, "_connecter", return_value=s), patch.object(releve, "secret_de", AsyncMock(return_value="p")))


@pytest.mark.asyncio
async def test_deplacer_suit_le_cache_journalise_et_suit_le_dossier_cible(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        actions = await deplacement.deplacer(db_session, c, [mails[0], mails[1], deja], arbre["Factures"], par=CAMILLE.id)
    assert len(actions) == 2, "le mail déjà dans Factures est ignoré"
    assert (mails[0].dossier, mails[0].uidvalidity, mails[0].uid) == ("Factures", 1, 100)
    assert (mails[1].dossier, mails[1].uid) == ("Factures", 101) and mails[0].message_id == "<m1@exemple.test>"
    assert mails[2].dossier == "INBOX" and deja.uid == 11
    a = actions[0]
    assert (a.action, a.etat, a.mode, a.cible, a.raison) == ("classer_dossier", "faite", "manuel", "Factures", "déplacé par vous")
    assert a.objet_lie == {"de": "INBOX", "vers": "Factures", "uid_avant": 1, "uidvalidity_avant": 1,
                           "message_id": "<m1@exemple.test>"}
    assert a.decide_par == CAMILLE.id and a.faite_le is not None and a.categorie == "factures"
    assert arbre["Factures"].suivi is True, "B5 : le dossier cible devient suivi"
    assert s.uids["INBOX"] == [3] and sorted(s.uids["Factures"]) == [11, 12, 100, 101]
    # Deux fois le même déplacement (après un retour) : la ligne du journal est réutilisée, pas doublée.
    with p1, p2:
        await deplacement.defaire(db_session, a)
    assert (mails[0].dossier, mails[0].uid) == ("INBOX", 102) and a.objet_lie["retour"] is True
    with p1, p2:
        (a2,) = await deplacement.deplacer(db_session, c, [mails[0]], arbre["Factures"])
    assert a2.id == a.id and a2.objet_lie["uid_avant"] == 102 and "retour" not in a2.objet_lie
    assert len((await db_session.execute(select(MailAction).where(MailAction.mail_id == mails[0].id))).scalars().all()) == 1


@pytest.mark.asyncio
async def test_deplacer_sans_copyuid_met_la_ligne_hors_vue_et_la_releve_la_purge(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _deja, arbre = await _jeu(db_session, c)
    p1, p2 = _serveur(ServeurEcriture(copyuid=False))
    with p1, p2:
        (a,) = await deplacement.deplacer(db_session, c, [mails[0]], arbre["Factures"])
    assert mails[0].dossier == "Factures" + deplacement.PERDU and "\x00" not in mails[0].dossier
    with p1, p2, pytest.raises(deplacement.ErreurDeplacement, match="n'est plus"):
        await deplacement.defaire(db_session, a)
    # Hors de toute vue : ni la vue principale, ni le dossier.
    assert all(m.dossier != mails[0].dossier for m in mails[1:])


@pytest.mark.asyncio
async def test_deplacer_refuse_autre_boite_et_dossier_non_selectionnable(db_session):
    c = await _boite(db_session, CAMILLE)
    autre = await _boite(db_session, DOMINIQUE)
    mails, _deja, arbre = await _jeu(db_session, c)
    etranger = MailMessage(compte_id=autre.id, dossier="INBOX", uidvalidity=1, uid=1, objet="Pas à moi", date=QUAND)
    db_session.add(etranger)
    await db_session.flush()
    p1, p2 = _serveur(ServeurEcriture())
    with p1, p2, pytest.raises(deplacement.ErreurDeplacement, match="autre boîte"):
        await deplacement.deplacer(db_session, c, [mails[0], etranger], arbre["Factures"])
    with p1, p2, pytest.raises(deplacement.ErreurDeplacement, match="sous-dossiers"):
        await deplacement.deplacer(db_session, c, [mails[0]], arbre["Archives"])
    assert mails[0].dossier == "INBOX"


@pytest.mark.asyncio
async def test_defaire_refuse_si_le_mail_a_rebouge_ou_si_l_origine_a_disparu(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        (a,) = await deplacement.deplacer(db_session, c, [mails[0]], arbre["Factures"])
        (b,) = await deplacement.deplacer(db_session, c, [mails[0]], arbre["Factures/2026"])
    with p1, p2, pytest.raises(deplacement.ErreurDeplacement, match="de nouveau bougé"):
        await deplacement.defaire(db_session, a)
    assert mails[0].dossier == "Factures/2026"
    await db_session.delete(arbre["Factures"])
    await db_session.flush()
    b.objet_lie = {**b.objet_lie, "de": "Factures"}
    with p1, p2, pytest.raises(deplacement.ErreurDeplacement, match="n'existe plus"):
        await deplacement.defaire(db_session, b)


@pytest.mark.asyncio
async def test_annuler_par_execution_remet_le_mail_au_meme_endroit(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture(move=False)
    p1, p2 = _serveur(s)
    with p1, p2:
        (a,) = await deplacement.deplacer(db_session, c, [mails[2]], arbre["Corbeille"])
        await execution.annuler(db_session, a, par=CAMILLE.id)
    assert a.etat == "annulee" and a.annulee_le is not None
    assert (mails[2].dossier, mails[2].message_id) == ("INBOX", "<m3@exemple.test>") and mails[2].uid == 101
    assert s.uids["INBOX"] == [1, 2, 101] and s.uids["Corbeille"] == []
    # Une seconde annulation est refusée proprement ; un serveur qui refuse devient une ErreurAnnulation.
    with p1, p2, pytest.raises(execution.ErreurAnnulation):
        await execution.annuler(db_session, a)
    with p1, p2:
        (b,) = await deplacement.deplacer(db_session, c, [mails[2]], arbre["Corbeille"])
    s.validites["Corbeille"] = 5
    with p1, p2, pytest.raises(execution.ErreurAnnulation, match="a changé"):
        await execution.annuler(db_session, b)
    assert b.etat == "faite"


@pytest.mark.asyncio
async def test_route_deplacer_puis_annuler(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    mails, _deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        r = await http.post("/api/mail/messages/deplacer", json={"ids": [str(mails[0].id), str(mails[1].id)],
                                                                   "dossier_id": str(arbre["Factures"].id)})
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["deplaces"] == 2 and corps["dossier"]["nom"] == "Factures" and corps["dossier"]["suivi"] is True
    assert {a["action"] for a in corps["actions"]} == {"classer_dossier"}
    assert corps["actions"][0]["libelle"] == "classer dans un dossier" and corps["actions"][0]["etat"] == "faite"
    # Le filtre `dossier=` montre les mails arrivés ; la vue principale ne les montre plus.
    r = await http.get("/api/mail/messages", params={"dossier": str(arbre["Factures"].id)})
    assert sorted(m["objet"] for m in r.json()["messages"]) == ["Devis toiture", "Facture EDF", "Facture classée"]
    assert [m["objet"] for m in (await http.get("/api/mail/messages")).json()["messages"]] == ["Lettre d'info"]
    # Annuler depuis la route des suites : retour dans la réception, même Message-ID.
    aid = (await db_session.execute(select(MailAction.id).where(MailAction.mail_id == mails[0].id))).scalar_one()
    with p1, p2:
        r = await http.post(f"/api/mail/actions/{aid}/annuler")
    assert r.status_code == 200 and r.json()["etat"] == "annulee"
    await db_session.refresh(mails[0])
    assert (mails[0].dossier, mails[0].message_id) == ("INBOX", "<m1@exemple.test>")
    # Refus : UIDVALIDITY changé (409), mail inconnu (404), dossier d'un autre (404), id mal formé (404).
    s.validites["INBOX"] = 2
    with p1, p2:
        r = await http.post("/api/mail/messages/deplacer", json={"ids": [str(mails[0].id)], "dossier_id": str(arbre["Corbeille"].id)})
    assert r.status_code == 409 and "changé" in r.json()["detail"]
    assert (await http.post("/api/mail/messages/deplacer", json={"ids": [str(uuid.uuid4())], "dossier_id": str(arbre["Corbeille"].id)})).status_code == 404
    assert (await http.post("/api/mail/messages/deplacer", json={"ids": ["pas-un-uuid"], "dossier_id": str(arbre["Corbeille"].id)})).status_code == 404
    assert (await http.post("/api/mail/messages/deplacer", json={"ids": [], "dossier_id": str(arbre["Corbeille"].id)})).status_code == 422
    _en_tant_que(app, DOMINIQUE)
    assert (await http.post("/api/mail/messages/deplacer", json={"ids": [str(mails[0].id)], "dossier_id": str(arbre["Corbeille"].id)})).status_code == 404


# ─── Gestion des dossiers ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_creer_renommer_supprimer_un_dossier(db_session):
    c = await _boite(db_session, CAMILLE)
    mails, _deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        d = await dossiers.creer(db_session, c, "Reçus été")
        sous = await dossiers.creer(db_session, c, "2027", arbre["Factures"])
    assert d.nom == "Re&AOc-us &AOk-t&AOk-" and d.libelle == "Reçus été" and d.parent_nom is None
    assert (sous.nom, sous.parent_nom, sous.chemin) == ("Factures/2027", "Factures", "Factures / 2027")
    assert ("CREATE", "Factures/2027") in s.commandes and sous.suivi is False
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="déjà"):
        await dossiers.creer(db_session, c, "2027", arbre["Factures"])
    with p1, p2, pytest.raises(ValueError):
        await dossiers.creer(db_session, c, "a/b")
    # Renommer : le cache et les enfants suivent ; même nom = rien ; usage spécial refusé.
    with p1, p2:
        await deplacement.deplacer(db_session, c, [mails[0]], arbre["Factures/2026"])
        await dossiers.renommer(db_session, c, arbre["Factures"], "Compta")
    noms = {x.nom for x in (await db_session.execute(select(MailDossier).where(MailDossier.compte_id == c.id))).scalars().all()}
    assert {"Compta", "Compta/2026", "Compta/2027"} <= noms and not any(n.startswith("Factures") for n in noms)
    await db_session.refresh(mails[0])
    assert mails[0].dossier == "Compta/2026", "le cache des mails suit le renommage"
    assert arbre["Factures/2026"].parent_nom == "Compta" and ("RENAME", "Factures", "Compta") in s.commandes
    assert "Compta/2026" in s.uids and "Factures" not in s.uids
    nb = len(s.commandes)
    with p1, p2:
        assert await dossiers.renommer(db_session, c, arbre["Factures"], "Compta") is arbre["Factures"]
    assert len(s.commandes) == nb, "même nom : rien n'est envoyé"
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="usage spécial"):
        await dossiers.renommer(db_session, c, arbre["Corbeille"], "Poubelle")
    # Supprimer : sous-dossiers, mails en cache, mails sur le serveur, usage spécial → refus ; vide → OK.
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="sous-dossiers"):
        await dossiers.supprimer(db_session, c, arbre["Factures"])
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="pas vide"):
        await dossiers.supprimer(db_session, c, arbre["Factures/2026"])
    s.uids["Compta/2027"] = [500]
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="pas vide sur le serveur"):
        await dossiers.supprimer(db_session, c, sous)
    assert "Compta/2027" in s.uids, "le dossier n'a pas été supprimé"
    s.uids["Compta/2027"] = []
    with p1, p2, pytest.raises(dossiers.ErreurDossier, match="usage spécial"):
        await dossiers.supprimer(db_session, c, arbre["Spam"])
    with p1, p2:
        await dossiers.supprimer(db_session, c, sous)
    assert "Compta/2027" not in s.uids and ("CLOSE",) in s.commandes
    noms = {x.nom for x in (await db_session.execute(select(MailDossier).where(MailDossier.compte_id == c.id))).scalars().all()}
    assert "Compta/2027" not in noms and "Factures/2027" not in noms


@pytest.mark.asyncio
async def test_routes_dossiers_creer_renommer_supprimer(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    c = await _boite(db_session, CAMILLE)
    _mails, _deja, arbre = await _jeu(db_session, c)
    s = ServeurEcriture()
    p1, p2 = _serveur(s)
    with p1, p2:
        r = await http.post("/api/mail/dossiers", json={"compte_id": str(c.id), "libelle": "Devis", "parent_id": str(arbre["Factures"].id)})
    assert r.status_code == 201, r.text
    d = r.json()["dossier"]
    assert (d["nom"], d["chemin"], d["suivi"]) == ("Factures/Devis", "Factures / Devis", False)
    with p1, p2:
        assert (await http.post("/api/mail/dossiers", json={"compte_id": str(c.id), "libelle": "Devis", "parent_id": str(arbre["Factures"].id)})).status_code == 400
        assert (await http.post("/api/mail/dossiers", json={"compte_id": str(c.id), "libelle": "a/b"})).status_code == 400
        assert (await http.post("/api/mail/dossiers", json={"compte_id": str(uuid.uuid4()), "libelle": "X"})).status_code == 404
        assert (await http.post("/api/mail/dossiers", json={"compte_id": str(c.id), "libelle": "X", "parent_id": str(uuid.uuid4())})).status_code == 404
        r = await http.patch(f"/api/mail/dossiers/{d['id']}", json={"libelle": "Devis signés"})
        assert r.status_code == 200 and r.json()["dossier"]["nom"] == "Factures/Devis sign&AOk-s", r.text
        assert r.json()["dossier"]["libelle"] == "Devis signés"
        assert (await http.patch(f"/api/mail/dossiers/{arbre['Corbeille'].id}", json={"libelle": "Poubelle"})).status_code == 400
        # Supprimer : non vide → 409, spécial → 400, vide → 200, autre → 404.
        assert (await http.delete(f"/api/mail/dossiers/{arbre['Factures'].id}")).status_code == 409
        assert (await http.delete(f"/api/mail/dossiers/{arbre['Spam'].id}")).status_code == 400
        r = await http.delete(f"/api/mail/dossiers/{d['id']}")
        assert r.status_code == 200 and r.json() == {"supprime": "Factures/Devis sign&AOk-s"}
        assert (await http.delete(f"/api/mail/dossiers/{d['id']}")).status_code == 404
        _en_tant_que(app, DOMINIQUE)
        assert (await http.delete(f"/api/mail/dossiers/{arbre['Factures/2026'].id}")).status_code == 404
        assert (await http.post("/api/mail/dossiers", json={"compte_id": str(c.id), "libelle": "X"})).status_code == 404
    assert "Factures/2026" in s.uids
