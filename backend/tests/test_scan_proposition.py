"""
Tests — proposition de rangement d'un scan par l'IA : contrat et validation (plan scans, 5.1)
===========================================================================================
Sans modèle ni NAS. Ce qui compte : une réponse d'IA ne peut RIEN imposer —

- une destination hors de la liste fermée du profil est rejetée (on garde le dossier du profil) ;
- un profil inconnu ou inactif n'est pas proposé ;
- la date est relue par le code, le nom vient du gabarit du profil (jamais de l'IA) ;
- la liste des dossiers est bornée (profondeur, nombre), ignore les dossiers système, survit à
  un NAS muet, et n'est pas relue à chaque scan.
"""
import asyncio
import uuid
from datetime import datetime, timezone

import pytest

from models.scan import Scan, ScanProfil
from services import prompts, scan_service
from services import scan_proposition as sp

MAINTENANT = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
BASE = "smb://nas/Documents/Factures/2026"


def _profil(nom="Facture", destination="smb://nas/Documents/Factures/{annee}", actif=True, modele=None, mots=None):
    return ScanProfil(id=uuid.uuid4(), nom=nom, destination=destination, actif=actif, tags=[],
                      mots_cles=mots or [], modele_nom=modele, position=0)


@pytest.fixture(autouse=True)
def _cache_vide():
    sp.vider_cache()
    yield
    sp.vider_cache()


def _dest(p):
    return {str(p.id): [BASE, f"{BASE}/Énergie", f"{BASE}/Énergie/EDF", f"{BASE}/Téléphone"]}


# ─── Validation ────────────────────────────────────────────────────────────────────────

def test_proposition_complete():
    p = _profil(modele="{date}_{emetteur}_{type}")
    brut = {"type": "Facture", "emetteur": "EDF", "date": "2026-11-12", "objet": "électricité octobre",
            "profil": "facture", "destination": f"{BASE}/Énergie/EDF", "tags": ["énergie", "Énergie", "edf"],
            "confiance": 0.86, "raison": "En-tête EDF, montant TTC"}
    r = sp.valider_proposition(brut, [p], _dest(p), nom_origine="scan001.pdf", maintenant=MAINTENANT)
    assert r["profil_id"] == str(p.id) and r["profil_nom"] == "Facture"
    assert r["destination"] == f"{BASE}/Énergie/EDF" and r["destination_rejetee"] is None
    assert r["nom"] == "2026-11-12_edf_facture.pdf"
    assert r["tags"] == ["énergie", "edf"]            # doublon (accents/casse) retiré
    assert r["reconnaissance"] == {"type": "Facture", "emetteur": "EDF", "objet": "électricité octobre",
                                   "date": "2026-11-12"}
    assert r["confiance"] == 0.86


def test_destination_hors_liste_rejetee():
    p = _profil()
    for demandee in ("smb://nas/Documents/Secret", f"{BASE}/../../Autre", "/etc"):
        r = sp.valider_proposition({"profil": "Facture", "destination": demandee}, [p], _dest(p),
                                   nom_origine="a.pdf", maintenant=MAINTENANT)
        assert r["destination"] == BASE, demandee
        assert r["destination_rejetee"] == demandee


def test_destination_d_un_autre_profil_rejetee():
    facture, sante = _profil(), _profil(nom="Santé", destination="smb://nas/Documents/Santé")
    dest = {**_dest(facture), str(sante.id): ["smb://nas/Documents/Santé"]}
    r = sp.valider_proposition({"profil": "Facture", "destination": "smb://nas/Documents/Santé"},
                               [facture, sante], dest, nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["destination"] == BASE and r["destination_rejetee"]


def test_destination_recopiee_avec_puce_ou_explication_acceptee():
    p = _profil()
    for demandee in (f"- {BASE}/Téléphone", f"{BASE}/Téléphone/ : forfait mobile", f"{BASE}/telephone"):
        r = sp.valider_proposition({"profil": "Facture", "destination": demandee}, [p], _dest(p),
                                   nom_origine="a.pdf", maintenant=MAINTENANT)
        assert r["destination"] == f"{BASE}/Téléphone", demandee


def test_profil_inconnu_ou_inactif_non_propose():
    actif, inactif = _profil(), _profil(nom="Santé", actif=False)
    for nom in ("Santé", "Impôts", None, 42):
        r = sp.valider_proposition({"profil": nom, "type": "Ordonnance"}, [actif, inactif], _dest(actif),
                                   nom_origine="a.pdf", maintenant=MAINTENANT)
        assert r["profil_id"] is None and r["destination"] is None and r["nom"] is None
        assert r["confiance"] == 0.0


def test_reponse_vide_ou_illisible():
    p = _profil()
    for brut in (None, "texte", [], {}, {"profil": None, "type": "null", "emetteur": ""}):
        assert sp.valider_proposition(brut, [p], _dest(p), nom_origine="a.pdf", maintenant=MAINTENANT) is None


def test_date_relue_par_le_code():
    assert sp.lire_date("2026-11-12", maintenant=MAINTENANT).day == 12
    assert sp.lire_date("2026-11-12T08:00:00", maintenant=MAINTENANT).month == 11
    for faux in ("12/11/2026", "2026-13-01", "2026-02-30", "1850-01-01", "2031-01-01", None, 20261112):
        assert sp.lire_date(faux, maintenant=MAINTENANT) is None, faux


def test_sans_date_le_nom_prend_la_date_du_jour():
    p = _profil()
    r = sp.valider_proposition({"profil": "Facture", "date": "hier"}, [p], _dest(p),
                               nom_origine="scan.pdf", maintenant=MAINTENANT)
    assert r["nom"] == "2026-11-25_facture.pdf" and r["reconnaissance"]["date"] is None


def test_le_nom_ne_vient_jamais_de_l_ia():
    p = _profil(modele="{emetteur}_{objet}")
    r = sp.valider_proposition({"profil": "Facture", "nom": "../../evil.exe", "emetteur": "../EDF/..",
                                "objet": "a/b"}, [p], _dest(p), nom_origine="scan.pdf", maintenant=MAINTENANT)
    assert r["nom"] == "edf_a-b.pdf"
    assert "/" not in r["nom"] and ".." not in r["nom"]


def test_tags_bornes():
    tags = sp.lire_tags(["a", "b", "c", "d", "e", "f", 3, None, "x" * 100, ""])
    assert tags == ["a", "b", "c", "d", "e"]
    assert sp.lire_tags("pas une liste") == []
    assert len(sp.lire_tags(["y" * 100])[0]) == sp.TAG_LONGUEUR_MAX


def test_confiance_bornee():
    assert sp.lire_confiance(1.7) == 1.0 and sp.lire_confiance(-1) == 0.0
    assert sp.lire_confiance("0.456") == 0.46 and sp.lire_confiance("haute") == 0.0


def test_nouveau_profil_seulement_sans_profil():
    p = _profil()
    sugg = {"nom": "Impôts", "destination": "Administratif/Impôts/{annee}"}
    r = sp.valider_proposition({"profil": None, "nouveau_profil": sugg}, [p], _dest(p),
                               nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["nouveau_profil"] == sugg and r["profil_id"] is None
    r = sp.valider_proposition({"profil": "Facture", "nouveau_profil": sugg}, [p], _dest(p),
                               nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["nouveau_profil"] is None
    # Un « nouveau » profil qui existe déjà n'est pas suggéré ; une remontée de dossier est retirée.
    r = sp.valider_proposition({"nouveau_profil": {"nom": "facture", "destination": "x"}, "type": "Facture"},
                               [p], _dest(p), nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["nouveau_profil"] is None
    r = sp.valider_proposition({"nouveau_profil": {"nom": "Impôts", "destination": "../../etc"}},
                               [p], _dest(p), nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["nouveau_profil"] == {"nom": "Impôts", "destination": None}


def test_raison_et_champs_bornes_et_decodes():
    p = _profil()
    r = sp.valider_proposition({"profil": "Facture", "raison": "L&#39;en-tête " + "x" * 400, "emetteur": "E" * 500},
                               [p], _dest(p), nom_origine="a.pdf", maintenant=MAINTENANT)
    assert r["raison"].startswith("L'en-tête") and len(r["raison"]) == sp.RAISON_LONGUEUR_MAX
    assert len(r["reconnaissance"]["emetteur"]) == sp.CHAMP_LONGUEUR_MAX


# ─── Ce qu'on montre à l'IA ────────────────────────────────────────────────────────────

def test_textes_du_prompt():
    f = _profil(mots=["facture", " edf "])
    off = _profil(nom="Ancien", actif=False)
    assert sp.texte_profils([f, off]) == "- Facture — facture, edf"
    txt = sp.texte_destinations([f, off], {**_dest(f), str(off.id): ["smb://x"]})
    assert txt.startswith("[Facture]\n- smb://nas/Documents/Factures/2026\n") and "smb://x" not in txt
    assert sp.texte_profils([]) == "(aucun profil)"


def test_prompt_au_registre_avec_ses_garde_fous():
    p = prompts.prompt("scan.rangement")
    assert p.usage == "analyse" and p.sortie == "json"
    assert {g.nom for g in prompts.garde_fous_de("scan.rangement")} == {"json_strict", "ne_rien_inventer", "francais"}
    rendu = prompts.rendre("scan.rangement", profils="- Facture", destinations="[Facture]\n- x",
                           indices="", metadonnees="catégorie : facture", texte="EDF")
    assert '"destination": str|null' in rendu and "{profils}" not in rendu


# ─── Nom : placeholders de la reconnaissance ───────────────────────────────────────────

def test_placeholders_ia_vides_sans_reconnaissance():
    quand = datetime(2026, 11, 12, tzinfo=timezone.utc)
    assert scan_service.formater_nom("{date}_{emetteur}_{profil}", profil_nom="Facture", nom_origine="a.pdf",
                                     quand=quand) == "2026-11-12_facture.pdf"
    assert scan_service.formater_nom("{date}_{emetteur}_{profil}", profil_nom="Facture", nom_origine="a.pdf",
                                     quand=quand, extras={"emetteur": "Crédit Agricole"}) == \
        "2026-11-12_credit-agricole_facture.pdf"


# ─── Liste fermée des dossiers ─────────────────────────────────────────────────────────

def _faux_nas(arbre: dict[str, list[str]], appels: list[str] | None = None):
    async def lister(chemin: str) -> list[str]:
        if appels is not None:
            appels.append(chemin)
        if chemin not in arbre:
            raise FileNotFoundError(chemin)
        return arbre[chemin]
    return lister


async def test_destinations_profondeur_et_dossiers_systeme():
    p = _profil()
    arbre = {BASE: ["Téléphone", "@eaDir", "#recycle", ".cache", "Énergie"],
             f"{BASE}/Énergie": ["EDF"], f"{BASE}/Énergie/EDF": ["2026-T1"], f"{BASE}/Téléphone": []}
    d = await sp.destinations_candidates([p], _faux_nas(arbre), maintenant=MAINTENANT)
    assert d[str(p.id)] == [BASE, f"{BASE}/Énergie", f"{BASE}/Téléphone", f"{BASE}/Énergie/EDF"]   # pas le 3ᵉ niveau


async def test_destinations_bornees_en_nombre():
    p = _profil()
    arbre = {BASE: [f"D{i:03d}" for i in range(100)]}
    d = await sp.destinations_candidates([p], _faux_nas(arbre), maintenant=MAINTENANT)
    assert len(d[str(p.id)]) == sp.DOSSIERS_PAR_PROFIL_MAX and d[str(p.id)][0] == BASE


async def test_nas_muet_ou_dossier_absent_garde_le_dossier_du_profil(monkeypatch):
    p = _profil()
    d = await sp.destinations_candidates([p], _faux_nas({}), maintenant=MAINTENANT)
    assert d[str(p.id)] == [BASE]

    async def lent(_chemin):
        await asyncio.sleep(10)
        return ["X"]
    sp.vider_cache()
    monkeypatch.setattr(sp, "DELAI_LISTAGE_S", 0.05)
    d = await sp.destinations_candidates([p], lent, maintenant=MAINTENANT)
    assert d[str(p.id)] == [BASE]


async def test_profils_inactifs_ou_invalides_ignores_et_cache():
    ok, off, faux = _profil(), _profil(nom="Off", actif=False), _profil(nom="Faux", destination="../hors")
    appels: list[str] = []
    lister = _faux_nas({BASE: ["Énergie"], f"{BASE}/Énergie": []}, appels)
    d = await sp.destinations_candidates([ok, off, faux], lister, maintenant=MAINTENANT)
    assert set(d) == {str(ok.id)}
    n = len(appels)
    await sp.destinations_candidates([ok], lister, maintenant=MAINTENANT)
    assert len(appels) == n   # relu depuis le cache


async def test_lister_reel_local_reste_sous_la_racine(tmp_path, monkeypatch):
    from config import get_settings
    racine = tmp_path / "docs"
    (racine / "Factures" / "Énergie").mkdir(parents=True)
    (racine / "Factures" / "fichier.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(get_settings(), "documents_root", str(racine))
    lister = await sp.lister_reel(db=None)
    assert await lister(str(racine / "Factures")) == ["Énergie"]
    assert await lister(str(tmp_path)) == []          # hors racine : rien
    assert await lister(str(racine / "absent")) == []


# ─── Stockage et sérialisation ─────────────────────────────────────────────────────────

async def test_proposition_ia_stockee_et_serialisee(db_session):
    prop = {"local": {"profil_nom": "Facture", "confiance": 0.9}}
    s = Scan(statut="indexe", origine="boite", proposition_ia=prop)
    db_session.add(s)
    await db_session.flush()
    relu = await db_session.get(Scan, s.id)
    assert relu.proposition_ia == prop
    assert scan_service.serialiser(relu)["proposition_ia"] == prop
    assert scan_service.serialiser(Scan(statut="indexe"))["proposition_ia"] is None
