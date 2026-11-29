"""
Documents en erreur — Paramètres › Maintenance (28/11/2026). `services/documents_erreurs.py` + sa route.

Critères d'acceptation :
  - les erreurs sont regroupées par cause, puis par dossier (partage + premier dossier) ;
  - la liste et l'export CSV suivent le même filtre (cause, dossier) ;
  - « Relancer » remet en file l'analyse d'un groupe, sans doubler ce qui est déjà en file ;
  - les copies (doublon_de) ne sont pas comptées ; l'écran est réservé aux administrateurs.
Données fictives, aucun appel réseau.
"""
import pytest
from sqlalchemy import select

from models.document import Document
from models.job import Job
from services import acces, documents_erreurs as de

NAS = "smb://192.168.42.200"


@pytest.mark.parametrize("message, cause", [
    ("Fichier vide : il ne contient que des zéros (58 826 octets). Son contenu…", "fichier_nul"),
    ("Menace détectée par l'antivirus : Eicar-Test-Signature", "menace"),
    ("RetryError[<Future at 0x7f state=finished raised ReadTimeout>]", "delai"),
    ("RetryError[<Future at 0x7f state=finished raised ConnectError>]", "injoignable"),
    ("RetryError[<Future at 0x7f state=finished raised HTTPStatusError>]", "refus"),
    ("[Errno 2] No such file or directory: '/tmp/x.pdf'", "introuvable"),
    ("", "sans_message"),
    (None, "sans_message"),
    ("quelque chose d'inattendu", "autre"),
])
def test_chaque_message_trouve_sa_cause(message, cause):
    assert de.classer(message) == cause


def test_le_regroupement_se_fait_par_partage_et_premier_dossier():
    assert de.racine(f"{NAS}/home/[01.Agesti]/N26/statement-2021-01.pdf") == "home/[01.Agesti]"
    assert de.racine(f"{NAS}/home/[01.Agesti]/RCPRO-2023.pdf") == "home/[01.Agesti]"
    assert de.racine(f"{NAS}/music/x.mp3") == "music"
    assert de.racine("gdrive://a1618c1a/Dossier/fichier.pdf") == "gdrive:/a1618c1a"
    assert de.racine("/app/documents/a/b/c.pdf") == "app/documents"


def _doc(nom: str, chemin: str, erreur: str | None, **kw) -> Document:
    return Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1], hash_sha256=nom,
                    statut=kw.pop("statut", "error"), erreur=erreur, taille_octets=100, **kw)


@pytest.fixture
async def erreurs(db_session):
    nul = "Fichier vide : il ne contient que des zéros (100 octets)."
    docs = [
        _doc("a.pdf", f"{NAS}/home/[01.Agesti]/N26/a.pdf", nul),
        _doc("b.pdf", f"{NAS}/home/[01.Agesti]/b.pdf", nul),
        _doc("c.pdf", f"{NAS}/Partage-Nas-Mato/[MaTo]/c.pdf", nul),
        _doc("d.pdf", f"{NAS}/home/[02-données]/d.pdf", "RetryError[… raised ReadTimeout>]"),
        _doc("sain.pdf", f"{NAS}/home/[01.Agesti]/sain.pdf", None, statut="enriched"),
    ]
    db_session.add_all(docs)
    await db_session.flush()
    # Une copie d'un fichier en erreur : son original porte déjà l'erreur, elle n'est pas comptée.
    db_session.add(_doc("copie.pdf", f"{NAS}/home/[01.Agesti]/copie.pdf", nul, doublon_de=docs[0].id))
    await db_session.commit()
    return docs


async def test_le_resume_compte_par_cause_puis_par_dossier(db_session, erreurs):
    r = await de.resume(db_session)
    assert r["total"] == 4
    [nuls, delais] = r["causes"]                       # ordre des causes = ordre de CAUSES
    assert (nuls["cle"], nuls["nombre"]) == ("fichier_nul", 3)
    assert nuls["dossiers"] == [{"dossier": "home/[01.Agesti]", "nombre": 2},
                                {"dossier": "Partage-Nas-Mato/[MaTo]", "nombre": 1}]
    assert "Hyper Backup" in nuls["conseil"]
    assert (delais["cle"], delais["nombre"]) == ("delai", 1)


async def test_la_liste_et_le_csv_suivent_le_meme_filtre(db_session, erreurs):
    page = await de.lister(db_session, "fichier_nul", "home/[01.Agesti]", 0, 100)
    assert page["total"] == 2 and {i["nom"] for i in page["items"]} == {"a.pdf", "b.pdf"}
    assert (await de.lister(db_session, None, None, 0, 1))["total"] == 4          # pagination : total entier
    csv = await de.exporter_csv(db_session, "fichier_nul", None)
    assert csv.startswith("﻿Cause;Dossier;Fichier")                          # BOM : Excel lit les accents
    lignes = csv.strip().splitlines()
    assert len(lignes) == 1 + 3 and all(l.startswith("Fichier rempli de zéros;") for l in lignes[1:])


async def test_relancer_un_groupe_sans_doubler_la_file(db_session, erreurs):
    # b.pdf a déjà une analyse en attente : elle n'est pas doublée.
    db_session.add(Job(type="ia_contenu", statut="pending", document_id=erreurs[1].id, parametres={}))
    await db_session.commit()
    bilan = await de.relancer(db_session, "fichier_nul", "home/[01.Agesti]")
    await db_session.commit()
    assert bilan == {"relances": 1, "deja_en_file": 1}
    jobs = (await db_session.execute(select(Job).where(Job.type == "ia_contenu"))).scalars().all()
    assert sorted(str(j.document_id) for j in jobs) == sorted([str(erreurs[0].id), str(erreurs[1].id)])
    assert any(j.parametres.get("origine") == "documents_en_erreur" for j in jobs)


async def test_la_route_repond_et_refuse_une_cause_inconnue(client, erreurs):
    r = await client.get("/api/documents/maintenance/erreurs/resume")
    assert r.status_code == 200 and r.json()["total"] == 4
    r = await client.get("/api/documents/maintenance/erreurs.csv", params={"cause": "delai"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "d.pdf" in r.text and "a.pdf" not in r.text
    assert (await client.get("/api/documents/maintenance/erreurs", params={"cause": "nimporte"})).status_code == 422
    r = await client.post("/api/documents/maintenance/erreurs/relancer", json={"cause": "nimporte"},
                          headers={"Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 422


def test_l_ecran_est_reserve_aux_administrateurs():
    for m, p in (("GET", "/api/documents/maintenance/erreurs/resume"), ("GET", "/api/documents/maintenance/erreurs"),
                 ("GET", "/api/documents/maintenance/erreurs.csv"),
                 ("POST", "/api/documents/maintenance/erreurs/relancer")):
        assert acces.classer(m, p) == acces.ADMIN
