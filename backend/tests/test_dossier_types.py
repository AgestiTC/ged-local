"""Les listes de types de ressource (API, import, résumé, prompt, seeds) doivent rester d'accord."""
from routers.dossiers import TYPES_RESSOURCE
from services import dossier_import, dossier_resume, dossier_seed, prompts


def _types_des_seeds(noeud) -> set[str]:
    """Types posés sur les ressources (titre + type), à n'importe quelle profondeur."""
    if isinstance(noeud, dict):
        ici = {noeud["type"]} if "type" in noeud and "titre" in noeud else set()
        return ici.union(*(_types_des_seeds(v) for v in noeud.values()))
    if isinstance(noeud, (list, tuple)):
        return set().union(*(_types_des_seeds(v) for v in noeud))
    return set()


def test_site_est_un_type_officiel():
    assert "site" in TYPES_RESSOURCE


def test_import_et_resume_connaissent_les_memes_types():
    assert dossier_import._TYPES == set(TYPES_RESSOURCE)
    assert set(dossier_resume._LABELS) == set(TYPES_RESSOURCE)


def test_le_prompt_d_import_cite_tous_les_types():
    texte = prompts.rendre("dossier.import_ressources.utilisateur", texte="x")
    ligne = next(l for l in texte.splitlines() if l.startswith('- "type" parmi'))
    cites = {t.strip() for t in ligne.split(":", 1)[1].split(".")[0].split(",")}
    assert cites == set(TYPES_RESSOURCE)


def test_les_seeds_n_emploient_que_des_types_officiels():
    types = _types_des_seeds(dossier_seed.SEEDS)
    assert "site" in types
    # Exception connue : la convention collective (« Employer chez soi ») porte « reference ».
    assert types - set(TYPES_RESSOURCE) <= {"reference"}


def test_l_import_garde_le_type_site():
    assert dossier_import._nettoyer({"titre": "Un blog", "type": "Site"})["type"] == "site"
