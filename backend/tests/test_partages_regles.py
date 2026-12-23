"""Partages & droits, étape 4 — les règles, puis l'IA locale, sur le relevé NetSight (jeu de test du NAS MATO)."""
import copy
import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible
from services.carte_occupee import CarteOccupee
from services.netsight import releves
from services.partages import gabarit, proposer, regles, taches

JEU = Path(__file__).parent / "donnees" / "nas_mato_audit_2026_11.json"
URL = "/api/rangement/partages"


def _audit() -> dict:
    return json.loads(JEU.read_text(encoding="utf-8"))


def _releve(audit: dict | None = None) -> dict:
    """L'audit de NetSight enveloppé dans un relevé de schéma 1 (ce que `export-droits` rend)."""
    a = audit or _audit()
    return {"schema": 1, "site": {"id": 1, "nom": "MATO", "identifiant": "mato"}, "releve_le": "2026-11-30T10:00:00+00:00",
            "hostname": a["hostname"], "actif": True, "raison": None, "comptes": a["comptes"], "groupes": a["groupes"],
            "shares": a["shares"], "erreurs": {},
            "diagnostic": {"actif": True, "criteres": [], "par_partage": {}, "comptes": [], "resume": {"alerte": 0, "ok": 0, "non_mesure": 0}}}


async def _tous(db, modele) -> list:
    return list((await db.execute(select(modele).execution_options(populate_existing=True))).scalars())


def _share(audit: dict, nom: str) -> dict:
    return next(s for s in audit["shares"] if s["name"] == nom)


def _nom_groupe(groupes: dict, gid) -> str | None:
    return next((g.nom for g in groupes.values() if g.id == gid), None)


# ─── Les règles, à sec ──────────────────────────────────────────────────────────────────────────────────

def test_les_regles_seules_sur_le_jeu_netsight():
    audit = _audit()
    audit["shares"].append({"name": "Vrac 2019", "comment": "", "hidden": False, "acl": []})
    audit["shares"].append({"name": "FAM-COMMUN", "comment": "", "hidden": False, "acl": []})   # déjà préfixé, en majuscules
    p = regles.calculer(audit, ctx=regles.Contexte(dossiers_par_partage={"Partage-Nas-Mato": ["[MaTo]", "[Sophie]", "Photos"]}))

    # R2 : les 6 everyone de docker partent ; administrators garde son écriture
    assert p.droits[("docker", None, "everyone")]["droit"] == "-"
    assert "6 ACE everyone" in p.droits[("docker", None, "everyone")]["raison"]
    assert p.droits[("docker", "administrators", None)]["droit"] == "E"
    assert p.droits[("fam-associations", None, "everyone")]["droit"] == "-"
    assert p.droits[("fam-associations", "grp-famille", None)]["droit"] == "E"       # Tom y écrit (R1) : le groupe aussi
    # R1 : grp-famille à la place des ACE Tom / MLB de Partage-Nas-Mato
    d = p.droits[("fam-documents", "grp-famille", None)]
    assert d["droit"] == "E" and "Tom" in d["raison"] and "MLB" in d["raison"]
    assert p.partages["fam-documents"]["reprend"] == [{"partage": "Partage-Nas-Mato", "dossier": None}]
    assert p.groupes["grp-famille"]["membres"] == ["Tom", "MLB"]
    assert ("homes", "grp-famille", None) not in p.droits          # la racine de homes n'est pas R1
    # R3 : les comptes de service dans grp-services, pas les personnes
    services = set(p.groupes["grp-services"]["membres"])
    assert {"netsight", "ServiceHA", "HA", "srv-ha-reva", "srvbck", "proxmoxback", "srvplex", "geco-depot", "licitis"} <= services
    assert not services & {"Tom", "MLB", "tclement", "admin", "guest"}
    # R4 : netsight et ServiceHA hors de administrators, admin (désactivé) ignoré
    a = p.groupes["administrators"]
    assert a["membres"] == ["tclement"] and "netsight" in a["raison"] and "ServiceHA" in a["raison"] and "admin," not in a["raison"]
    # R5 : la correspondance du plan, et un préfixe à confirmer pour l'inconnu
    assert p.partages["bkp-divers"]["reprend"][0]["partage"] == "Bkp" and p.partages["bkp-divers"]["action"] == "renommer"
    assert p.partages["pro-rapports"]["reprend"][0]["partage"] == "Rapport-PDF"
    assert p.partages["fam-vrac-2019"]["confiance"] == 0.4 and "à confirmer" in p.partages["fam-vrac-2019"]["raison"]
    # R5 : FAM-COMMUN est déjà préfixé → la casse seulement, jamais « fam-fam-commun » (vu en prod le 23/12)
    assert "fam-fam-commun" not in p.partages and p.partages["fam-commun"]["reprend"] == [{"partage": "FAM-COMMUN", "dossier": None}]
    assert p.partages["fam-commun"]["action"] == "renommer" and "minuscules" in p.partages["fam-commun"]["raison"]
    assert p.partages["docker"]["action"] == "garder" and "homes" not in p.partages
    assert p.partages["Scan"]["action"] == "garder" and p.droits[("Scan", "grp-famille", None)]["droit"] == "E"   # R1, pas R5
    assert {"grp-pro", "grp-medias", "grp-logitheque"} <= set(p.groupes)      # Tom nommément sur Partage-Geco, media, Applications
    # R7 : une description d'après la Carte
    assert p.descriptions["fam-documents"].startswith("Contient : [MaTo], [Sophie], Photos")


def test_r6_retire_un_lecteur_sur_homes():
    lecteurs = [LecteurCible(personne="Tom", lettre="L:", chemin=r"\\NAS-MATO\homes\Tom", action="garder"),
                LecteurCible(personne="Tom", lettre="T:", chemin=r"\\NAS-MATO\fam-documents", action="garder")]
    p = regles.calculer({"shares": [], "comptes": [], "groupes": []}, lecteurs)
    assert list(p.lecteurs) == [("Tom", "L:")] and p.lecteurs[("Tom", "L:")]["action"] == "retirer"


# ─── Les règles, en base ─────────────────────────────────────────────────────────────────────────────────

async def test_regles_en_base_recalculees_a_chaque_passage(db_session):
    audit = _audit()
    bilan = await regles.appliquer(db_session, audit)
    await db_session.commit()
    assert bilan["droits"]["ajoutes"] >= 4 and bilan["groupes"]["ajoutes"] == 6 and bilan["partages"]["ajoutes"] >= 8
    assert all(x.par == "regle" and x.statut == "proposee" for x in await _tous(db_session, DroitCible))
    # rejouer ne change rien
    bilan = await regles.appliquer(db_session, audit)
    await db_session.commit()
    assert bilan["droits"]["ajoutes"] == 0 and bilan["droits"]["retires"] == 0 and bilan["groupes"]["ajoutes"] == 0
    # un relevé où docker n'a plus d'everyone : la ligne « - » disparaît
    sans = copy.deepcopy(audit)
    _share(sans, "docker")["acl"] = [a for a in _share(sans, "docker")["acl"] if a["titulaire"] != "everyone"]
    bilan = await regles.appliquer(db_session, sans)
    await db_session.commit()
    assert bilan["partages"]["retires"] == 1            # plus rien à dire sur docker : sa ligne part, ses droits avec
    partages = {x.nom: x for x in await _tous(db_session, PartageCible)}
    assert "docker" not in partages
    assert not [d for d in await _tous(db_session, DroitCible) if d.compte == "everyone" and d.partage_id not in {p.id for p in partages.values()}]


async def test_les_regles_respectent_le_gabarit_et_les_decisions(db_session):
    await gabarit.charger(db_session)
    await db_session.commit()
    g = (await db_session.execute(select(GroupeCible).where(GroupeCible.nom == "administrators"))).scalar_one()
    g.statut, g.membres, g.decide_par = "validee", ["tclement", "netsight"], "tclement"      # exception validée (R4)
    t = (await db_session.execute(select(LecteurCible).where(LecteurCible.lettre == "T:"))).scalar_one()
    t.chemin = r"\\NAS-MATO\homes\Tom"                                                          # une proposition du gabarit sur homes
    db_session.add(LecteurCible(personne="MLB", lettre="H:", chemin=r"\\NAS-MATO\homes\MLB", action="garder", par="humain", statut="validee"))
    await db_session.commit()
    avant = {x.nom for x in await _tous(db_session, PartageCible)}

    bilan = await regles.appliquer(db_session, _audit())
    await db_session.commit()
    assert bilan["partages"]["ajoutes"] == 0 and bilan["groupes"]["ajoutes"] == 0       # tout est déjà dans le gabarit
    assert {x.nom for x in await _tous(db_session, PartageCible)} == avant
    groupes = {x.nom: x for x in await _tous(db_session, GroupeCible)}
    assert groupes["administrators"].membres == ["tclement", "netsight"] and groupes["administrators"].statut == "validee"
    assert groupes["grp-famille"].par == "gabarit"
    lecteurs = {(x.personne, x.lettre): x for x in await _tous(db_session, LecteurCible)}
    assert lecteurs[("Tom", "T:")].action == "retirer" and lecteurs[("Tom", "T:")].par == "regle"        # R6 corrige la proposition
    assert lecteurs[("MLB", "H:")].action == "garder" and lecteurs[("MLB", "H:")].par == "humain"        # jamais une ligne humaine
    # le gabarit avait déjà docker × administrators = E : la règle ne la double pas
    partages = {x.nom: x for x in await _tous(db_session, PartageCible)}
    docker = [d for d in await _tous(db_session, DroitCible) if d.partage_id == partages["docker"].id]
    assert sorted((d.compte or _nom_groupe(groupes, d.groupe_id), d.droit, d.par) for d in docker) == \
        [("administrators", "E", "gabarit"), ("everyone", "-", "regle")]


# ─── L'IA : contrôle des noms, écriture, local seulement ─────────────────────────────────────────────────

REPONSE_IA = {
    "partages": [{"nom": "fam-documents", "domaine": "fam", "action": "renommer", "reprend": [{"partage": "Partage-Nas-Mato", "dossier": None}],
                  "description": "les documents de la famille", "raison": "nom par domaine", "confiance": 0.9},
                 {"nom": "pro-archives", "domaine": "pro", "action": "creer", "reprend": [{"partage": "Inexistant", "dossier": None}], "raison": "…"}],
    "groupes": [{"nom": "grp-invites", "genre": "grp", "membres": ["MLB"], "raison": "lecture seule pour les invités", "confiance": 0.5},
                {"nom": "grp-fantome", "genre": "grp", "membres": ["bob"], "raison": "…", "confiance": 0.9}],
    "droits": [{"partage": "fam-documents", "groupe": "grp-invites", "droit": "L", "raison": "…", "confiance": 0.5},
               {"partage": "fam-documents", "groupe": "grp-fantome", "droit": "L", "raison": "…"},
               {"partage": "nulle-part", "groupe": "grp-invites", "droit": "L"},
               {"partage": "fam-documents", "compte": "bob", "droit": "E"},
               {"partage": "fam-documents", "compte": "srvplex", "droit": "RW"}],
    "lecteurs": [{"personne": "MLB", "lettre": "m:", "chemin": r"\\NAS-MATO\fam-documents", "action": "monter", "raison": "…", "confiance": 0.6},
                 {"personne": "bob", "lettre": "B:", "chemin": "x", "action": "monter"},
                 {"personne": "Tom", "lettre": "TT", "chemin": "x", "action": "monter"}],
}


def test_l_ia_ne_peut_pas_inventer_de_noms():
    p, rejets = proposer.controler(copy.deepcopy(REPONSE_IA), _audit(), {"partages": set(), "groupes": set()})
    assert set(p.partages) == {"fam-documents"} and p.partages["fam-documents"]["description"] == "les documents de la famille"
    assert set(p.groupes) == {"grp-invites"} and p.groupes["grp-invites"]["membres"] == ["MLB"]
    assert set(p.droits) == {("fam-documents", "grp-invites", None)}
    assert set(p.lecteurs) == {("MLB", "M:")}
    raisons = " | ".join(r["raison"] for r in rejets)
    assert len(rejets) == 8 and "bob" in raisons and "Inexistant" in raisons and "nulle-part" in raisons and "'RW'" in raisons
    assert all(r["volet"] in ("partages", "groupes", "droits", "lecteurs") for r in rejets)


def test_l_ia_ne_redouble_pas_une_source_deja_reprise_ni_un_autre_serveur():
    """Recette prod du 23/12 : l'IA redisait quatre partages du gabarit sous d'autres noms et montait des lecteurs
    vers `\\NAS` au lieu du NAS-MATO. Les deux sont rejetés dès le contrôle, avec la raison."""
    reponse = {
        "partages": [{"nom": "pro-documents", "domaine": "pro", "action": "renommer",
                      "reprend": [{"partage": "Partage-Nas-Mato", "dossier": None}], "raison": "…"},        # déjà fam-documents
                     {"nom": "fam-documents", "action": "renommer",
                      "reprend": [{"partage": "Partage-Nas-Mato", "dossier": None}], "raison": "…"},        # redite du même nom : admise
                     {"nom": "fam-tom", "action": "creer",
                      "reprend": [{"partage": "Partage-Nas-Mato", "dossier": "Tom"}], "raison": "…"}],      # un dossier : admis
        "lecteurs": [{"personne": "MLB", "lettre": "M:", "chemin": r"\\NAS\fam-documents", "action": "monter"},
                     {"personne": "MLB", "lettre": "N:", "chemin": r"\\nas-mato\fam-documents", "action": "monter"},
                     {"personne": "Tom", "lettre": "T:", "action": "retirer"}],
    }
    connus = {"partages": {"fam-documents"}, "groupes": set(),
              "reprises": {"Partage-Nas-Mato": "fam-documents"}, "hotes": {"NAS-MATO"}}
    p, rejets = proposer.controler(reponse, _audit(), connus)
    assert set(p.partages) == {"fam-documents", "fam-tom"}
    assert set(p.lecteurs) == {("MLB", "N:"), ("Tom", "T:")}
    raisons = [r["raison"] for r in rejets]
    assert len(rejets) == 2
    assert "déjà repris" in raisons[0] and "'fam-documents'" in raisons[0] and rejets[0]["volet"] == "partages"
    assert raisons[1] == "serveur inconnu dans le chemin : NAS (attendu NAS-MATO)" and rejets[1]["volet"] == "lecteurs"
    # sans ces listes (ancien appelant), rien ne change
    p, rejets = proposer.controler(reponse, _audit(), {"partages": set(), "groupes": set()})
    assert set(p.partages) == {"pro-documents", "fam-documents", "fam-tom"} and len(p.lecteurs) == 3 and not rejets


def test_l_ia_ne_taille_pas_dans_un_partage_inchange_et_prefixe_ses_partages():
    """5ᵉ garde-fou (prod du 23/12, 15 h 52) : l'IA proposait « media-documents » pour media/Series, « photo-documents »
    pour photo/MaTo et « musique-documents » pour music/Livres Audio — sans préfixe de domaine, et taillés dans des
    partages que le plan garde inchangés. Un dossier d'un partage renommé reste admis, un partage actuel gardé aussi."""
    reponse = {
        "partages": [{"nom": "media-documents", "action": "renommer", "reprend": [{"partage": "media", "dossier": "Series"}]},
                     {"nom": "fam-series", "action": "creer", "reprend": [{"partage": "media", "dossier": "Series"}]},     # préfixé, mais media inchangé
                     {"nom": "pro-geco-vrac", "action": "creer", "reprend": [{"partage": "Partage-Geco", "dossier": "vrac"}]},  # dossier d'un partage renommé : admis
                     {"nom": "surveillance", "action": "garder", "reprend": [{"partage": "surveillance", "dossier": None}]},  # actuel gardé tel quel : admis
                     {"nom": "archives", "action": "creer", "reprend": []}],                                            # sans préfixe
        "droits": [{"partage": "media-documents", "groupe": "grp-medias", "droit": "E"},
                   {"partage": "pro-geco-vrac", "groupe": "grp-pro", "droit": "E"}],
    }
    connus = {"partages": set(), "groupes": {"grp-medias", "grp-pro"}, "inchanges": {"media", "photo", "music", "docker"}}
    p, rejets = proposer.controler(reponse, _audit(), connus)
    assert set(p.partages) == {"pro-geco-vrac", "surveillance"} and set(p.droits) == {("pro-geco-vrac", "grp-pro", None)}
    raisons = [r["raison"] for r in rejets]
    assert raisons[0] == "'media' est inchangé dans le plan : pas de nouveau partage taillé dans ses dossiers"
    assert raisons[1] == raisons[0]
    assert raisons[2] == "nom sans préfixe de domaine (attendu fam-, pro-, sys- ou bkp-) : archives"
    assert raisons[3] == "partage inconnu : media-documents" and len(rejets) == 4
    # sans la liste des inchangés, le préfixe reste exigé, le découpage passe
    p, rejets = proposer.controler(reponse, _audit(), {"partages": set(), "groupes": set()})
    assert set(p.partages) == {"fam-series", "pro-geco-vrac", "surveillance"} and [r["raison"][:7] for r in rejets] == ["nom san", "nom san", "partage", "groupe "]


async def test_la_base_dit_a_l_ia_quels_partages_sont_inchanges(db_session):
    await gabarit.charger(db_session)
    await db_session.commit()
    connus = await proposer.connus_depuis_base(db_session, _releve())
    assert {"media", "photo", "music", "docker", "homes", "Scan", "TimeMachine"} <= connus["inchanges"]
    assert not {"Partage-Nas-Mato", "Applications", "Bkp"} & connus["inchanges"]      # renommés / triés : découpables


async def test_l_ia_n_ecrase_pas_un_lecteur_du_gabarit(db_session):
    """23/12 : l'IA avait réécrit le T: du gabarit vers un autre serveur. Hors « retirer » (R6), une ligne d'une
    autre origine reste intacte ; et la base fournit à l'IA les sources reprises et les serveurs admis."""
    await gabarit.charger(db_session)
    await db_session.commit()
    async def modele(donnees, ctx):
        return {"lecteurs": [{"personne": "Tom", "lettre": "T:", "chemin": r"\\NAS-MATO\pro-documents", "action": "monter"}],
                "partages": [{"nom": "pro-documents", "action": "renommer", "reprend": [{"partage": "Partage-Nas-Mato", "dossier": None}]}]}

    # les propositions ouvertes de l'IA elle-même (recette du 23/12 : un lecteur `\\NAS` et `pro-documents` reprenant
    # Applications à la place de sys-logitheque) ne comptent ni comme serveur admis ni comme reprise
    db_session.add(LecteurCible(personne="MLB", lettre="Z:", chemin=r"\\NAS\fam-video", action="garder", par="ia", statut="proposee"))
    db_session.add(PartageCible(nom="pro-documents", domaine="pro", action="renommer", par="ia", statut="proposee",
                                reprend=[{"partage": "Applications", "dossier": None}], raison="…"))
    await db_session.commit()
    connus = await proposer.connus_depuis_base(db_session, _releve())
    assert connus["hotes"] == {"NAS-MATO"} and connus["reprises"]["Partage-Nas-Mato"] == "fam-documents"
    assert connus["reprises"]["Applications"] == "sys-logitheque" and "pro-documents" in connus["partages"]
    r = await proposer.executer(db_session, _releve(), modele)
    await db_session.commit()
    assert r.retenues == 1 and len(r.rejets) == 1 and "déjà repris" in r.rejets[0]["raison"]
    assert dict(r.bilan["lecteurs"]) == {"ajoutes": 0, "mis_a_jour": 0, "intacts": 1, "retires": 1}   # Z: périmé, T: intact
    tom = {(x.personne, x.lettre): x for x in await _tous(db_session, LecteurCible)}[("Tom", "T:")]
    assert tom.par == "gabarit" and tom.action == "garder" and tom.chemin == r"\\NAS-MATO\fam-documents"
    assert "pro-documents" not in {x.nom for x in await _tous(db_session, PartageCible)}    # rejetée, et l'ancienne retirée
    assert ("MLB", "Z:") not in {(x.personne, x.lettre) for x in await _tous(db_session, LecteurCible)}


async def test_l_ia_ecrit_par_ia_sans_toucher_au_reste_et_se_recalcule(db_session):
    await gabarit.charger(db_session)
    await db_session.commit()

    async def modele(donnees, ctx):
        assert "Partage-Nas-Mato" in proposer.releve_en_clair(donnees, ctx) and isinstance(ctx.validees, list)
        return copy.deepcopy(REPONSE_IA)

    r = await proposer.executer(db_session, _releve(), modele)
    await db_session.commit()
    assert r.retenues == 4 and len(r.rejets) == 8
    assert r.bilan["groupes"]["ajoutes"] == 1 and r.bilan["partages"]["ajoutes"] == 0 and r.bilan["partages"]["intacts"] == 1
    groupes = {x.nom: x for x in await _tous(db_session, GroupeCible)}
    assert groupes["grp-invites"].par == "ia" and groupes["grp-invites"].confiance == 0.5
    partages = {x.nom: x for x in await _tous(db_session, PartageCible)}
    assert partages["fam-documents"].par == "gabarit" and partages["fam-documents"].description is None   # pas touché
    droit = next(d for d in await _tous(db_session, DroitCible) if d.groupe_id == groupes["grp-invites"].id)
    assert droit.par == "ia" and droit.droit == "L"
    lecteurs = {(x.personne, x.lettre): x for x in await _tous(db_session, LecteurCible)}
    assert lecteurs[("MLB", "M:")].par == "ia" and lecteurs[("MLB", "M:")].action == "monter"

    # un second passage où l'IA ne redit rien : ses propositions ouvertes disparaissent, le gabarit reste
    async def muet(donnees, ctx):
        return {}
    r = await proposer.executer(db_session, _releve(), muet)
    await db_session.commit()
    assert r.bilan["groupes"]["retires"] == 1 and r.bilan["lecteurs"]["retires"] == 1
    assert "grp-invites" not in {x.nom for x in await _tous(db_session, GroupeCible)}
    assert not [d for d in await _tous(db_session, DroitCible) if d.par == "ia"]
    assert len(await _tous(db_session, PartageCible)) == len(gabarit.PARTAGES)


async def test_l_ia_reste_locale_meme_bouton_geco(monkeypatch):
    from services import modeles_externes, runtime_config
    from services.ollama_service import OllamaService, est_geco
    appels = []

    async def generate(self, prompt, **kw):
        appels.append((prompt, kw))
        return json.dumps({"partages": [], "groupes": [], "droits": [], "lecteurs": []})

    async def geco():
        return "geco"
    monkeypatch.setattr(OllamaService, "generate", generate)
    monkeypatch.setattr(modeles_externes, "destination_en_base", geco)
    reponse = await proposer.proposer_par_ia(_releve(), proposer.Contexte(personnes={"Tom": "Thomas"}))
    assert reponse == {"partages": [], "groupes": [], "droits": [], "lecteurs": []}
    prompt, kw = appels[0]
    assert kw["model"] == runtime_config.model_for("classement_plan") and not est_geco(kw["model"]) and kw["format"] == "json"
    assert "<<<DEBUT_DONNEE" in prompt and "Partage-Nas-Mato" in prompt and "Tom : Thomas" in prompt
    assert proposer.proposer_par_ia.usage_ia == "analyse" and kw["num_predict"] == proposer.NUM_PREDICT

    async def coupe(self, prompt, **kw):
        return '{"partages": [{"nom": "fam-doc'           # coupé au plafond (prod du 23/12)
    monkeypatch.setattr(OllamaService, "generate", coupe)
    with pytest.raises(proposer.ReponseIllisible, match="illisible .* conservées"):
        await proposer.proposer_par_ia(_releve(), proposer.Contexte())


# ─── La tâche du worker ─────────────────────────────────────────────────────────────────────────────────

async def _carte():
    return {"Partage-Nas-Mato": ["[MaTo]", "[Sophie]"]}


async def test_la_tache_regles_puis_ia_et_carte_occupee(db_session):
    with pytest.raises(taches.SansReleve):
        await taches.executer(db_session, ia=False, carte=_carte)
    await releves.enregistrer(db_session, _releve(), "import")
    await db_session.commit()
    progres = []

    async def noter(pct, message):
        progres.append((pct, message))

    r = await taches.executer(db_session, ia=False, carte=_carte, progres=noter)
    assert r["statut"] == "ok" and r["ia"] is None and r["regles"]["droits"]["ajoutes"] >= 4 and progres[-1][0] == 100
    partages = {x.nom: x for x in await _tous(db_session, PartageCible)}
    assert partages["fam-documents"].description.startswith("Contient : [MaTo], [Sophie]")       # R7 par la Carte

    async def modele(donnees, ctx):
        assert ctx.dossiers_par_partage == {"Partage-Nas-Mato": ["[MaTo]", "[Sophie]"]}
        return {"groupes": [{"nom": "grp-invites", "membres": ["MLB"], "raison": "x", "confiance": 0.4}]}
    r = await taches.executer(db_session, ia=True, modele=modele, carte=_carte)
    assert r["statut"] == "ok" and r["ia"]["retenues"] == 1 and r["ia"]["rejets"] == []
    assert "grp-invites" in {x.nom for x in await _tous(db_session, GroupeCible)}

    async def occupee(donnees, ctx):
        raise CarteOccupee()
    r = await taches.executer(db_session, ia=True, modele=occupee, carte=_carte, progres=noter)
    assert r["statut"] == "partiel" and "carte graphique" in r["message"] and r["ia"] is None
    assert r["regles"]["droits"]["ajoutes"] == 0 and "carte occupée" in progres[-1][1]
    assert "grp-invites" in {x.nom for x in await _tous(db_session, GroupeCible)}     # l'IA n'a pas tourné : rien de retiré

    async def illisible(donnees, ctx):
        raise proposer.ReponseIllisible(12804)
    r = await taches.executer(db_session, ia=True, modele=illisible, carte=_carte, progres=noter)
    assert r["statut"] == "partiel" and "12804" in r["message"] and r["ia"] is None and "illisible" in progres[-1][1]
    assert "grp-invites" in {x.nom for x in await _tous(db_session, GroupeCible)}     # réponse coupée : rien de retiré non plus


async def test_la_route_proposer_enfile_une_tache(client, db_session):
    from models.job import Job
    assert (await client.post(f"{URL}/proposer")).status_code == 409
    await releves.enregistrer(db_session, _releve(), "import")
    await db_session.commit()
    r = await client.post(f"{URL}/proposer")
    assert r.status_code == 202 and r.json()["statut"] == "demarre"
    job = await db_session.get(Job, uuid.UUID(r.json()["job_id"]))
    assert job.type == "partages_proposer" and job.parametres["ia"] is True and job.statut == "pending"
    assert (await client.post(f"{URL}/proposer")).json()["statut"] == "deja_en_file"
    r2 = await client.post(f"{URL}/proposer?ia=false")
    assert r2.json()["statut"] == "demarre"
    assert (await db_session.get(Job, uuid.UUID(r2.json()["job_id"]))).type == "partages_regles"
    d = (await client.get(URL)).json()
    assert d["proposition"]["en_cours"]["type"] in ("partages_proposer", "partages_regles") and d["proposition"]["derniere"] is None
    assert d["releve"]["nb_partages"] == len(_audit()["shares"])
