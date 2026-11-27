"""Tests — pièces jointes rangées (plan mails-tri-pj, M5) : quelles PJ valent un rangement, lecture d'une
partie du mail, inventaire à la relève, proposition de l'IA LOCALE (contrat des scans), copie exacte liée,
antivirus, rangement au clic, routes. Données fictives ; ni IMAP, ni Tika, ni Ollama, ni NAS."""
import json
from datetime import datetime, timezone
from email.message import EmailMessage
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, text

from models.document import Document
from models.mail import MailMessage, MailPiece
from models.metadata import MetadonneeIA
from models.scan import ScanProfil
from services import scan_proposition
from services.mail import pieces
from tests.test_mail_releve import CAMILLE, DOMINIQUE, _boite, _en_tant_que, client  # noqa: F401 — fixture

PDF = b"%PDF-1.4 facture EDF 2026"
MAINTENANT = datetime(2026, 11, 27, tzinfo=timezone.utc)


# ─── Quelles PJ (pur) ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("piece, attendu", [
    ({"partie": "2", "type": "application/pdf", "nom": "facture.pdf", "taille": 80_000}, True),
    ({"partie": "2", "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "nom": "devis.docx", "taille": 20_000}, True),
    ({"partie": "3", "type": "application/octet-stream", "nom": "releve.PDF", "taille": 50_000}, True),
    ({"partie": "2", "type": "image/jpeg", "nom": "ordonnance.jpg", "taille": 900_000}, True),
    ({"partie": "2", "type": "image/png", "nom": "logo.png", "taille": 900_000}, False),       # décoration
    ({"partie": "2", "type": "image/png", "nom": "image001.png", "taille": 120_000}, False),   # signature Outlook
    ({"partie": "2", "type": "image/jpeg", "nom": "photo.jpg", "taille": 8_000}, False),      # trop petite
    ({"partie": "2", "type": "text/calendar", "nom": "invite.ics", "taille": 2_000}, False),
    ({"partie": "2", "type": "application/pdf", "nom": "enorme.pdf", "taille": 30 * 1024 * 1024}, False),
    ({"partie": "../2", "type": "application/pdf", "nom": "x.pdf", "taille": 1}, False),
])
def test_utile(piece, attendu):
    assert pieces.utile(piece) is attendu


def test_a_proposer_une_fois_par_partie():
    p = {"partie": "2", "type": "application/pdf", "nom": "a.pdf", "taille": 1}
    assert pieces.a_proposer([p, dict(p), None, {"partie": "3", "type": "text/plain", "nom": "t.txt"}]) == [p]
    assert pieces.a_proposer(None) == []


def _mail_brut() -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "EDF <factures@edf.test>", "camille@exemple.test", "Votre facture"
    m.set_content("Bonjour, voici votre facture.")
    m.add_attachment(PDF, maintype="application", subtype="pdf", filename="facture.pdf")
    m.add_attachment(b"col1;col2", maintype="text", subtype="csv", filename="conso.csv")
    return m.as_bytes()


def test_extraire_partie():
    brut = _mail_brut()
    assert pieces.extraire_partie(brut, "2", "facture.pdf") == PDF
    assert pieces.extraire_partie(brut, "3").replace(b"\r\n", b"\n").strip() == b"col1;col2"
    # Numéro périmé (structure relue entre-temps) : le nom retrouve la pièce.
    assert pieces.extraire_partie(brut, "3", "facture.pdf") == PDF
    assert pieces.extraire_partie(brut, "9") is None and pieces.extraire_partie(brut, "2;rm") is None
    seul = EmailMessage()
    seul.set_content(PDF, maintype="application", subtype="pdf", filename="seul.pdf")
    assert pieces.extraire_partie(seul.as_bytes(), "1") == PDF


# ─── Inventaire ────────────────────────────────────────────────────────────────────────

FACTURE = {"partie": "2", "type": "application/pdf", "nom": "facture.pdf", "taille": 80_000}
LOGO = {"partie": "3", "type": "image/png", "nom": "logo.png", "taille": 5_000}


async def _mail(db, c, objet="Votre facture", pj=(FACTURE, LOGO), uid=1, **k):
    m = MailMessage(compte_id=c.id, dossier=k.pop("dossier", "INBOX"), uidvalidity=1, uid=uid, objet=objet,
                    expediteur="factures@edf.test", expediteur_nom="EDF", date=MAINTENANT, lu=False,
                    pieces=list(pj) if pj is not None else None, a_pj=bool(pj), **k)
    db.add(m)
    await db.flush()
    return m


@pytest.mark.asyncio
async def test_inventaire_idempotent_hors_indesirables_et_oubli(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    await _mail(db_session, c, "Gagnez", uid=2, indesirable=True)
    await _mail(db_session, c, "Ancien", pj=None, uid=3)
    assert await pieces.inventorier(db_session, c.id) == 1
    assert await pieces.inventorier(db_session, c.id) == 0, "une relève sans nouveauté n'ajoute rien"
    p = (await db_session.execute(select(MailPiece))).scalar_one()
    assert (p.nom, p.partie, p.statut, p.expediteur, p.objet) == ("facture.pdf", "2", "a_proposer", "EDF", "Votre facture")
    # Le mail sort de la fenêtre : la PJ non rangée est oubliée ; une PJ rangée reste (son lien vaut).
    db_session.add(MailPiece(compte_id=c.id, mail_id=None, partie="2", nom="vieux.pdf", statut="range"))
    await db_session.delete(m)
    await db_session.flush()
    await pieces.inventorier(db_session, c.id)
    assert [x.nom for x in (await db_session.execute(select(MailPiece))).scalars().all()] == ["vieux.pdf"]


@pytest.mark.asyncio
async def test_enfiler_une_seule_tache(db_session):
    c = await _boite(db_session, CAMILLE)
    await _mail(db_session, c)
    await pieces.inventorier(db_session, c.id)
    assert await pieces.enfiler_si_besoin(db_session, c.id, "Perso") is True
    assert await pieces.enfiler_si_besoin(db_session, c.id, "Perso") is False
    assert (await db_session.execute(text("SELECT COUNT(*) FROM jobs WHERE type = 'mail_pj'"))).scalar() == 1


# ─── Proposition (IA locale) ───────────────────────────────────────────────────────────

async def faux_nas(chemin: str) -> list[str]:
    return {"smb://nas/Documents/Factures/2026": ["Énergie", "Téléphone"]}.get(chemin, [])


def _reponse(**k) -> str:
    base = {"type": "facture", "emetteur": "EDF", "date": "2026-11-12", "objet": "électricité", "nom":
            "2026-11-12_EDF_facture électricité", "profil": "Facture",
            "destination": "smb://nas/Documents/Factures/2026/Énergie", "tags": ["edf", "énergie"],
            "confiance": 0.92, "raison": "en-tête EDF, montant TTC"}
    return json.dumps({**base, **k})


class FausseIA:
    def __init__(self, reponse: str):
        self.reponse, self.prompts, self.modeles = reponse, [], []

    async def __call__(self, prompt, modele):
        self.prompts.append(prompt)
        self.modeles.append(modele)
        return self.reponse


async def _profil(db, **k) -> ScanProfil:
    p = ScanProfil(nom="Facture", destination="smb://nas/Documents/Factures/{annee}", mots_cles=["facture"],
                   tags=["mail"], actif=True, position=0, **k)
    db.add(p)
    await db.flush()
    return p


async def _piece(db, c, m, **k) -> MailPiece:
    p = MailPiece(compte_id=c.id, mail_id=m.id, partie="2", nom="facture.pdf", type="application/pdf",
                  taille=80_000, expediteur="EDF", objet="Votre facture", date_mail=MAINTENANT, **k)
    db.add(p)
    await db.flush()
    return p


async def _lecteur(compte, mail, piece):
    return PDF


async def _sain(chemin):
    return True, None


async def _texte(chemin):
    return "EDF — Facture n° 123456 — Montant TTC 84,20 €"


@pytest.fixture(autouse=True)
def _sans_cache_ni_antivirus():
    scan_proposition.vider_cache()
    with patch.object(pieces, "_antivirus", _sain), \
            patch("services.runtime_config.model_for", return_value="llama3.1:latest"):
        yield


@pytest.mark.asyncio
async def test_proposition_au_contrat_des_scans(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c, categorie="factures")
    facture = await _profil(db_session)
    p = await _piece(db_session, c, m)
    ia = FausseIA(_reponse())
    await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=ia, lister=faux_nas)
    assert p.statut == "a_ranger" and p.erreur is None and p.sha256
    prop = p.proposition
    assert prop["profil_id"] == str(facture.id) and prop["destination"] == "smb://nas/Documents/Factures/2026/Énergie"
    assert prop["nom"] == "2026-11-12_EDF_facture-electricite.pdf" and prop["par"] == "local"
    # Le prompt montre la liste fermée, d'où vient la pièce et son texte ; le modèle est celui de l'usage local.
    assert "Factures/2026/Téléphone" in ia.prompts[0] and "objet du mail : Votre facture" in ia.prompts[0]
    assert "Montant TTC" in ia.prompts[0] and ia.modeles == ["llama3.1:latest"]
    assert pieces.est_sure(p, 0.8)


@pytest.mark.asyncio
async def test_destination_hors_liste_rejetee_et_profil_prive_d_un_autre_invisible(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    await _profil(db_session)
    db_session.add(ScanProfil(nom="Santé Dominique", destination="smb://nas/Santé", actif=True, position=1,
                              tags=[], proprietaire_id=DOMINIQUE.id))
    p = await _piece(db_session, c, m)
    ia = FausseIA(_reponse(destination="smb://nas/Documents/../Ailleurs", confiance=0.95))
    await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=ia, lister=faux_nas)
    assert "Santé Dominique" not in ia.prompts[0]
    assert p.proposition["destination"] == "smb://nas/Documents/Factures/2026"
    assert p.proposition["destination_rejetee"]


@pytest.mark.asyncio
async def test_copie_exacte_deja_dans_la_ged_sans_ia(db_session):
    import hashlib
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    doc = Document(chemin="smb://nas/Documents/Factures/2026/f.pdf", nom="f.pdf", extension="pdf",
                   hash_sha256=hashlib.sha256(PDF).hexdigest(), statut="enriched")
    db_session.add(doc)
    p = await _piece(db_session, c, m)
    ia = FausseIA(_reponse())
    await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=ia, lister=faux_nas)
    assert p.proposition == {"deja": {"document_id": str(doc.id), "nom": "f.pdf", "chemin": doc.chemin}}
    assert ia.prompts == [] and pieces.est_sure(p, 0.8)
    # La ranger = la lier, sans rien écrire.
    with patch("services.scan_service.deplacer", AsyncMock()) as deplacer:
        r = await pieces.ranger(db_session, p, c, m, lecteur=_lecteur)
    assert r["deja"] and p.statut == "range" and p.document_id == doc.id and not deplacer.called


@pytest.mark.asyncio
async def test_piece_infectee_refusee(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    await _profil(db_session)
    p = await _piece(db_session, c, m)
    ia = FausseIA(_reponse())

    async def infectee(chemin):
        return False, "Eicar-Test-Signature"

    with patch.object(pieces, "_antivirus", infectee):
        await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=ia, lister=faux_nas)
        assert p.statut == "refuse" and "Eicar" in p.erreur and ia.prompts == []
        with patch("services.scan_service.deplacer", AsyncMock()) as deplacer, pytest.raises(pieces.ErreurPiece):
            await pieces.ranger(db_session, p, c, m, dossier="smb://nas/Documents/Factures/2026", lecteur=_lecteur)
    assert not deplacer.called and not pieces.est_sure(p, 0.0)


@pytest.mark.asyncio
async def test_jamais_geco_et_ia_muette(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    await _profil(db_session)
    p = await _piece(db_session, c, m)
    ia = FausseIA(_reponse())
    with patch("services.ollama_service.est_geco", return_value=True):
        await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=ia, lister=faux_nas)
    assert ia.prompts == [] and p.statut == "a_ranger" and "GECO" in p.erreur
    muette = FausseIA("pas du json")
    await pieces.proposer(db_session, p, c, m, lecteur=_lecteur, extracteur=_texte, appel=muette, lister=faux_nas)
    assert p.statut == "a_ranger" and p.erreur and not pieces.est_sure(p, 0.0)


# ─── Rangement ─────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ranger_ecrit_indexe_et_lie(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    profil = await _profil(db_session)
    p = await _piece(db_session, c, m, statut="a_ranger",
                     proposition={"nom": "2026-11-12_EDF_facture.pdf", "tags": ["edf"]})
    ecrits = {}

    async def deplacer(db, source, dossier, nom):
        with open(source, "rb") as f:
            ecrits["contenu"] = f.read()
        return f"{dossier}/{nom}"

    async def indexer(lu, final):
        doc = Document(chemin=final, nom=final.rsplit("/", 1)[-1], extension="pdf", hash_sha256="x", statut="extracted")
        db_session.add(doc)
        await db_session.flush()
        return str(doc.id)

    with patch("services.scan_service.deplacer", deplacer):
        r = await pieces.ranger(db_session, p, c, m, profil=profil, dossier="smb://nas/Documents/Factures/2026/Énergie",
                                lecteur=_lecteur, indexer=indexer)
    assert ecrits["contenu"] == PDF
    assert r["chemin"] == "smb://nas/Documents/Factures/2026/Énergie/2026-11-12_EDF_facture.pdf"
    assert p.statut == "range" and str(p.document_id) == r["document_id"] and p.chemin == r["chemin"]
    meta = (await db_session.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == p.document_id))).scalar_one()
    assert meta.tags == ["edf", "mail"], "tags de la proposition puis du profil"


# ─── Routes ────────────────────────────────────────────────────────────────────────────

async def _jeu(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    m2 = await _mail(db_session, c, "Spam", uid=2, indesirable=True)
    profil = await _profil(db_session)
    sure = await _piece(db_session, c, m, statut="a_ranger", proposition={
        "profil_id": str(profil.id), "profil_nom": "Facture", "destination": "smb://nas/Documents/Factures/2026/Énergie",
        "nom": "2026-11-12_EDF_facture.pdf", "confiance": 0.95, "tags": []})
    douteuse = MailPiece(compte_id=c.id, mail_id=m.id, partie="3", nom="annexe.pdf", statut="a_ranger",
                         proposition={"profil_id": str(profil.id), "destination": "smb://nas/Documents/Factures/2026",
                                      "confiance": 0.4})
    cachee = MailPiece(compte_id=c.id, mail_id=m2.id, partie="2", nom="virus.pdf", statut="a_proposer")
    db_session.add_all([douteuse, cachee])
    await db_session.flush()
    return c, profil, sure, douteuse


@pytest.mark.asyncio
async def test_routes_liste_compteur_et_personnel(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    _c, _profil_, sure, _douteuse = await _jeu(db_session)
    r = (await http.get("/api/mail/pieces")).json()
    assert sorted(p["nom"] for p in r["pieces"]) == ["annexe.pdf", "facture.pdf"], "jamais la PJ d'un indésirable"
    assert r["sures"] == 1 and next(p for p in r["pieces"] if p["id"] == str(sure.id))["sure"]
    assert (await http.get("/api/mail/tableau")).json()["compteurs"]["pj_a_ranger"] == 2
    _en_tant_que(app, DOMINIQUE)
    assert (await http.get("/api/mail/pieces")).json()["pieces"] == []
    assert (await http.post(f"/api/mail/pieces/{sure.id}/ranger", json={})).status_code == 404


@pytest.mark.asyncio
async def test_routes_ranger_controle_le_dossier_et_garde_la_correction(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    _c, profil, _sure, douteuse = await _jeu(db_session)
    hors = await http.post(f"/api/mail/pieces/{douteuse.id}/ranger",
                           json={"profil_id": str(profil.id), "dossier": "smb://nas/Ailleurs"})
    assert hors.status_code == 400
    ok = await http.post(f"/api/mail/pieces/{douteuse.id}/ranger",
                         json={"profil_id": str(profil.id), "dossier": "smb://nas/Documents/Factures/2026/Téléphone",
                               "nom": "facture-mobile"})
    assert ok.status_code == 202 and ok.json()["job_id"]
    await db_session.refresh(douteuse)
    assert douteuse.statut == "en_cours"
    assert douteuse.correction["choix"]["dossier"] == "smb://nas/Documents/Factures/2026/Téléphone"
    job = (await db_session.execute(text("SELECT parametres FROM jobs WHERE type = 'mail_pj_ranger'"))).scalar_one()
    params = json.loads(job) if isinstance(job, str) else job
    assert params["piece_id"] == str(douteuse.id) and params["nom"] == "facture-mobile"
    assert (await http.post(f"/api/mail/pieces/{douteuse.id}/ranger", json={})).status_code == 409


@pytest.mark.asyncio
async def test_routes_valider_les_sures_ignorer_reproposer(client, db_session):
    app, http = client
    _en_tant_que(app, CAMILLE)
    _c, _p, sure, douteuse = await _jeu(db_session)
    r = (await http.post("/api/mail/pieces/ranger-sures", json={"ids": [str(sure.id), str(douteuse.id)]})).json()
    assert [j["piece_id"] for j in r["jobs"]] == [str(sure.id)] and r["ignorees"] == 1
    assert (await http.post(f"/api/mail/pieces/{douteuse.id}/ignorer", json={})).json()["statut"] == "ignore"
    assert (await http.get("/api/mail/tableau")).json()["compteurs"]["pj_a_ranger"] == 1   # la sûre, en cours
    repris = await http.post(f"/api/mail/pieces/{douteuse.id}/ignorer", json={"ignorer": False})
    assert repris.json()["statut"] == "a_ranger"
    rp = (await http.post(f"/api/mail/pieces/{douteuse.id}/proposer")).json()
    assert rp["job_id"] and not rp["deja_en_file"]
    assert (await http.post(f"/api/mail/pieces/{douteuse.id}/proposer")).json()["deja_en_file"] is True


@pytest.mark.asyncio
async def test_fiche_dit_de_quel_mail_vient_la_piece_a_sa_seule_proprietaire(db_session):
    from routers.documents import _mails_d_origine
    c = await _boite(db_session, CAMILLE)
    doc = Document(chemin="/docs/f.pdf", nom="f.pdf", extension="pdf", hash_sha256="h", statut="enriched")
    db_session.add(doc)
    await db_session.flush()
    db_session.add(MailPiece(compte_id=c.id, partie="2", nom="facture.pdf", statut="range", document_id=doc.id,
                             expediteur="EDF", objet="Votre facture", date_mail=MAINTENANT))
    await db_session.flush()
    assert (await _mails_d_origine(db_session, doc.id, CAMILLE))[0]["objet"] == "Votre facture"
    assert await _mails_d_origine(db_session, doc.id, DOMINIQUE) == []
    assert await _mails_d_origine(db_session, doc.id, None) == []


def test_classes_de_taches_et_consigne():
    from services import job_worker, prompts
    assert job_worker.classe_tache("mail_pj") == "gpu" and job_worker.classe_tache("mail_pj_ranger") == "io"
    assert "mail_pj" in job_worker.TIKA_FOND_TYPES and job_worker.priorite("mail_pj_ranger") == 0
    assert set(prompts._REGISTRE["mail.pj_rangement"].variables) >= {"profils", "destinations", "mail", "texte"}


@pytest.mark.asyncio
async def test_ecrite_mais_non_indexee_ne_se_range_pas_deux_fois(db_session):
    c = await _boite(db_session, CAMILLE)
    m = await _mail(db_session, c)
    p = await _piece(db_session, c, m, statut="a_ranger", proposition={"nom": "f.pdf"})
    await db_session.commit()

    async def deplacer(db, source, dossier, nom):
        return f"{dossier}/{nom}"

    async def indexer(lu, final):
        raise RuntimeError("base indisponible")

    with patch("services.scan_service.deplacer", deplacer):
        r = await pieces.ranger(db_session, p, c, m, dossier="smb://nas/Documents/Factures/2026", lecteur=_lecteur,
                                indexer=indexer)
    await db_session.commit()
    await db_session.refresh(p)
    assert r["indexee"] is False and p.statut == "range" and p.chemin == "smb://nas/Documents/Factures/2026/f.pdf"
    assert "synchronisation" in p.erreur and p.document_id is None
