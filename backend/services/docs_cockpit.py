"""
Docs du cockpit → BookStack (16/11/2026, décision de Thomas)
=============================================================
Toute la documentation des applications passe par la Matothèque pour aller dans BookStack. Le cockpit
(`gestion-projet-appli`) ne parle jamais à BookStack : il DÉPOSE un manifeste sur NAS-MATO, la
Matothèque le relève, le publie par la passerelle (`publication_service.publier_manifeste`) et le RETIRE.

Contrat (docs/17-docs-ged.md du cockpit) :
- `Partage-Nas-Mato/[GED]/Docs-applications/<projet>/manifeste.json`, format `cockpit-docs/1` ;
  seul `manifeste.json` est lu (`manifeste.json.part` = écriture en cours, ignoré) ;
- après traitement, le manifeste est RETIRÉ (archivé côté Matothèque, puis supprimé du NAS) : c'est ce
  qui fait passer la fiche projet du cockpit de « en attente » à « pris en charge » ;
- compte rendu à côté (décision du 16/11) : `resultat.json` si publié, `erreur.json` si refusé ;
- limites v1 : 300 pages, 1 Mo par page, Markdown seul.

Accès au NAS : la Source SMB déclarée sur `Partage-Nas-Mato/[GED]/Docs-applications` (compte svc-ged,
mot de passe chiffré en base) — la même que l'indexation GED de ce dossier (v1.191.0). Les `.json` ne
sont pas des extensions indexées : la GED ne voit pas ces fichiers de contrôle.

Un refus définitif (projet inconnu, livre non autorisé, manifeste invalide) RETIRE le manifeste avec un
`erreur.json` : le cockpit corrige et redépose. Un échec passager (BookStack non configuré ou injoignable,
NAS coupé) LAISSE le manifeste : il est repris au relevé suivant.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from logger import get_logger

log = get_logger(__name__)

FORMAT = "cockpit-docs/1"
FORMAT_RESULTAT = "cockpit-docs-resultat/1"
MANIFESTE = "manifeste.json"
RESULTAT = "resultat.json"
ERREUR = "erreur.json"
#: Le dossier de dépôt, sous le partage (comparaison sans casse).
PARTAGE = "Partage-Nas-Mato"
DOSSIER = "[GED]/Docs-applications"
#: Le compte du contrat (lecture + suppression sur le dossier de dépôt).
COMPTE = "svc-ged"
MAX_PAGES = 300
MAX_OCTETS_PAGE = 1_000_000
JOB = "docs_cockpit"
#: Propositions de modification faites depuis le lecteur Wiki (16/11/2026), relues par le cockpit.
FORMAT_PROPOSITION = "cockpit-docs-proposition/1"
PROPOSITIONS = "propositions"
DECISIONS = "decisions"                                  # <projet>/propositions/decisions/<nom>.json
FORMAT_DECISION = "cockpit-docs-decision/1"
MAX_COMMENTAIRE = 2000
INTERVALLE_S = 15 * 60


class Refus(Exception):
    """Refus définitif d'un dépôt : `code` lisible par le cockpit, `message` pour l'humain."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _date(v: Any) -> datetime | None:
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _texte(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def valider(donnees: Any, dossier_projet: str) -> dict:
    """Le manifeste, contrôlé et normalisé (pages prêtes pour `publier_manifeste`). PURE.
    Lève `Refus` au premier défaut."""
    if not isinstance(donnees, dict):
        raise Refus("manifeste_invalide", "Le manifeste n'est pas un objet JSON.")
    if donnees.get("format") != FORMAT:
        raise Refus("format_inconnu", f"Format « {donnees.get('format')} » inconnu : attendu « {FORMAT} ».")
    projet = _texte(donnees.get("projet"))
    if projet is None:
        raise Refus("manifeste_invalide", "Champ « projet » absent.")
    if projet.casefold() != dossier_projet.casefold():
        raise Refus("projet_incoherent",
                    f"Le manifeste annonce le projet « {projet} » mais il est déposé dans « {dossier_projet} ».")
    pages = donnees.get("pages")
    if not isinstance(pages, list) or not pages:
        raise Refus("manifeste_invalide", "Aucune page dans le manifeste.")
    if len(pages) > MAX_PAGES:
        raise Refus("trop_de_pages", f"{len(pages)} pages : {MAX_PAGES} au plus par dépôt.")
    sortie, cles = [], set()
    for i, p in enumerate(pages, start=1):
        if not isinstance(p, dict):
            raise Refus("page_invalide", f"Page n° {i} : ce n'est pas un objet.")
        cle, livre, titre = _texte(p.get("cle")), _texte(p.get("livre")), _texte(p.get("titre"))
        markdown = p.get("markdown")
        manque = [n for n, v in (("cle", cle), ("livre", livre), ("titre", titre)) if v is None]
        if manque or not isinstance(markdown, str):
            raise Refus("page_invalide", f"Page n° {i} : champ(s) manquant(s) {', '.join(manque or ['markdown'])}.")
        if len(markdown.encode("utf-8")) > MAX_OCTETS_PAGE:
            raise Refus("page_trop_grande", f"Page « {cle} » : plus de 1 Mo de Markdown.")
        if cle in cles:
            raise Refus("cle_en_double", f"La clé « {cle} » apparaît deux fois.")
        cles.add(cle)
        chapitre = p.get("chapitre")
        sortie.append({"cle": cle, "livre": livre, "titre": titre, "markdown": markdown,
                       "chapitre": _texte(chapitre) if chapitre is not None else None,
                       "genere_le": _date(p.get("genere_le"))})
    return {"projet": projet, "nom": _texte(donnees.get("nom")), "version": _texte(donnees.get("version")),
            "etagere": _texte(donnees.get("etagere")), "depose_le": _texte(donnees.get("depose_le")),
            "pages": sortie}


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resultat_json(m: dict, r: dict) -> dict:
    """Le compte rendu d'une publication, pour le cockpit. PURE."""
    return {
        "format": FORMAT_RESULTAT, "statut": "publie" if not r["erreurs"] else "publie_avec_erreurs",
        "projet": m["projet"], "version": m["version"], "depose_le": m["depose_le"], "traite_le": _maintenant(),
        "etagere": r["etagere"], "livres": r["livres"],
        "pages": {"creees": len(r["creees"]), "mises_a_jour": len(r["mises_a_jour"]),
                  "inchangees": len(r["inchangees"]), "total": len(m["pages"])},
        "creees": r["creees"], "mises_a_jour": r["mises_a_jour"],
        "retraits_candidats": r["retraits_candidats"], "avertissements": r["avertissements"],
        "erreurs": r["erreurs"],
    }


def erreur_json(projet: str, code: str, message: str, *, definitif: bool) -> dict:
    """Le compte rendu d'un refus (définitif : manifeste retiré) ou d'un échec passager. PURE."""
    return {"format": FORMAT_RESULTAT, "statut": "refuse" if definitif else "en_attente",
            "projet": projet, "code": code, "message": message, "traite_le": _maintenant(),
            "manifeste_retire": definitif}


# --------------------------------------------------------------------------- #
# Accès au NAS                                                                 #
# --------------------------------------------------------------------------- #
def _normaliser(chemin: str | None) -> str:
    return (chemin or "").replace("\\", "/").strip("/")


def _cible() -> str:
    return f"{PARTAGE}/{DOSSIER}".casefold()


async def trouver_source(db) -> Any | None:
    """La Source SMB active déclarée sur le dossier de dépôt (ou sur un dossier qui le contient)."""
    from sqlalchemy import select

    from models.source import Source

    sources = (await db.execute(select(Source).where(Source.type == "smb", Source.actif.is_(True)))).scalars().all()
    cible = _cible()
    exacte = [s for s in sources if _normaliser(s.chemin_base).casefold() == cible]
    if exacte:
        return exacte[0]
    englobantes = [s for s in sources if _normaliser(s.chemin_base)
                   and cible.startswith(_normaliser(s.chemin_base).casefold() + "/")]
    if englobantes:
        return englobantes[0]
    # Une Source créée par l'écran couvre TOUT le serveur (pas de dossier de base) : celle du compte
    # svc-ged, que le contrat désigne (16/11/2026 : sans ce repli, la Source n'était jamais trouvée).
    serveur = [s for s in sources if not _normaliser(s.chemin_base)
               and (s.identifiant or "").strip().casefold() == COMPTE.casefold()]
    return serveur[0] if serveur else None


class AccesNas:
    """Lecture/écriture/suppression dans le dossier de dépôt, avec le compte de la Source."""

    def __init__(self, src: Any, secret: str | None) -> None:
        from services import smb_service

        self.smb = smb_service
        self.src = src
        self.secret = secret
        self.partage = PARTAGE
        self.base = DOSSIER

    def _args(self) -> tuple:
        return (self.src.identifiant, self.secret, self.src.domaine)

    def chemin(self, *morceaux: str) -> str:
        return posixpath.join(self.base, *morceaux)

    async def lister(self, relatif: str = "") -> list[dict]:
        return await self.smb.browse(self.src.hote, self.partage, self.chemin(relatif) if relatif else self.base,
                                     *self._args())

    async def lire(self, relatif: str) -> bytes:
        tmp = await self.smb.fetch_to_temp(self.src.hote, self.partage, self.chemin(relatif), *self._args())
        try:
            return Path(tmp).read_bytes()
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    async def ecrire(self, relatif: str, contenu: str) -> None:
        await self.smb.store_text(self.src.hote, self.partage, self.chemin(relatif), contenu, *self._args())

    async def supprimer(self, relatif: str) -> None:
        await self.smb.delete_file(self.src.hote, self.partage, self.chemin(relatif), *self._args())

    async def creer_dossier(self, relatif: str) -> None:
        await self.smb.ensure_dir(self.src.hote, self.partage, self.chemin(relatif), *self._args())


SANS_SOURCE = (f"Aucune Source SMB active sur « {PARTAGE}/{DOSSIER} » : la déclarer (Paramètres › Sources "
               "de fichiers, compte svc-ged).")


async def acces_nas(db) -> AccesNas | None:
    """L'accès au dossier de dépôt avec la Source trouvée ; None s'il n'y en a pas."""
    from services import crypto

    src = await trouver_source(db)
    if src is None:
        return None
    return AccesNas(src, crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None)


def _archiver(dossier_archives: Path, projet: str, brut: bytes) -> Path:
    """Garde une copie du manifeste traité côté Matothèque (le NAS n'en garde pas)."""
    d = dossier_archives / projet
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"manifeste-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json"
    f.write_bytes(brut)
    return f


def _dossier_archives() -> Path:
    """Sur un volume MONTÉ (`storage/exports`) : `/app/storage` lui-même ne l'est pas en prod, une archive
    posée à côté disparaissait au redéploiement (16/11/2026)."""
    from config import get_settings
    return Path(get_settings().storage_exports) / "docs-cockpit"


# --------------------------------------------------------------------------- #
# Le relevé                                                                    #
# --------------------------------------------------------------------------- #
async def traiter_projet(db, nas: Any, projet_dossier: str, *, publier=None, archives: Path | None = None) -> dict:
    """Traite le dépôt d'UN projet (son `manifeste.json` doit être présent). Rend un bilan court."""
    from sqlalchemy import select

    from models.publieur import ProjetPublieur
    from services import publication_service, publieur_auth

    publier = publier or publication_service.publier_manifeste
    archives = archives or _dossier_archives()
    brut = await nas.lire(posixpath.join(projet_dossier, MANIFESTE))

    async def retirer(compte_rendu: dict, nom: str) -> None:
        # Compte rendu D'ABORD (le cockpit le trouve dès qu'il voit le manifeste parti), puis l'autre
        # compte rendu, périmé, et enfin le manifeste — seulement s'il n'a pas été remplacé entre-temps.
        await nas.ecrire(posixpath.join(projet_dossier, nom), json.dumps(compte_rendu, ensure_ascii=False, indent=2))
        autre = ERREUR if nom == RESULTAT else RESULTAT
        if any(e["nom"] == autre for e in await nas.lister(projet_dossier)):
            await nas.supprimer(posixpath.join(projet_dossier, autre))
        _archiver(archives, projet_dossier, brut)
        if await nas.lire(posixpath.join(projet_dossier, MANIFESTE)) == brut:
            await nas.supprimer(posixpath.join(projet_dossier, MANIFESTE))
        else:
            log.info("Docs cockpit : nouveau dépôt arrivé pendant le traitement, gardé pour le relevé suivant",
                     projet=projet_dossier)

    try:
        try:
            donnees = json.loads(brut.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Refus("manifeste_illisible", f"Le manifeste n'est pas un JSON UTF-8 valide ({exc}).") from exc
        m = valider(donnees, projet_dossier)
        if publieur_auth.est_projet_exclu(m["projet"]):
            raise Refus("projet_exclu", f"« {m['projet']} » relève de MIS/Geco : jamais publié dans BookStack.")
        projet = (await db.execute(select(ProjetPublieur).where(ProjetPublieur.nom == m["projet"]))).scalar_one_or_none()
        if projet is None or not projet.actif:
            raise Refus("projet_inconnu",
                        f"Le projet « {m['projet']} » n'est pas déclaré (ou est désactivé) dans la passerelle "
                        "de la Matothèque : Paramètres › Passerelle BookStack, avec ses livres autorisés.")
        try:
            r = await publier(db, projet, m["pages"], m["etagere"])
        except publication_service.PublicationRefusee as exc:
            if exc.statut == 403:
                raise Refus("livre_non_autorise", exc.message) from exc
            await nas.ecrire(posixpath.join(projet_dossier, ERREUR),
                             json.dumps(erreur_json(m["projet"], "bookstack_indisponible", exc.message, definitif=False),
                                        ensure_ascii=False, indent=2))
            return {"projet": projet_dossier, "statut": "en_attente", "message": exc.message}
    except Refus as exc:
        await retirer(erreur_json(projet_dossier, exc.code, exc.message, definitif=True), ERREUR)
        log.warning("Docs cockpit : dépôt refusé", projet=projet_dossier, code=exc.code, message=exc.message)
        return {"projet": projet_dossier, "statut": "refuse", "code": exc.code, "message": exc.message}
    if not projet.depot_cockpit:   # ses pages se corrigent désormais par une proposition
        projet.depot_cockpit = True
        await db.commit()
    await retirer(resultat_json(m, r), RESULTAT)
    return {"projet": projet_dossier, "statut": "publie", "creees": len(r["creees"]),
            "mises_a_jour": len(r["mises_a_jour"]), "inchangees": len(r["inchangees"]), "erreurs": len(r["erreurs"])}


# --------------------------------------------------------------------------- #
# Dépôt simple : un `.md` déposé = une page BookStack (plan doc-applis, étape 1) #
# --------------------------------------------------------------------------- #
# Décision D2 b du 27/11/2026 : une petite appli (le Composeur Yealink) dépose seulement `<appli>/<nom>.md`,
# sans manifeste. La Matothèque en fabrique le manifeste implicite : une page par `.md`, dans le livre que
# la passerelle autorise pour `<appli>`. Le `.md` n'est JAMAIS retiré (l'appli redépose au même nom, et la
# GED l'indexe encore) ; `publier_manifeste` ne touche BookStack que si l'empreinte du texte a changé.
EXT_MD = (".md", ".markdown")
PREFIXE_CLE_MD = "depot:"        # espace de clés à part : jamais confondu avec les pages d'un manifeste


def manifeste_implicite(fichiers: list[tuple[str, str]], livres_autorises: list[str] | None) -> list[dict]:
    """`[(nom du fichier, texte)]` → pages prêtes pour `publier_manifeste`. PURE.
    Titre : celui de l'en-tête, sinon le premier `# Titre`, sinon le nom du fichier. L'en-tête est retiré."""
    from services import front_matter

    livres = [x for x in (livres_autorises or []) if x]
    if not livres:
        raise Refus("aucun_livre", "Aucun livre autorisé pour cette application dans la passerelle "
                                   "(Paramètres › Passerelle BookStack) : où publier ?")
    pages = []
    for nom, texte in sorted(fichiers, key=lambda f: f[0].casefold()):
        en_tete, corps = front_matter.lire(texte)
        base = nom.rsplit(".", 1)[0]
        h1 = next((ligne[2:].strip() for ligne in corps.splitlines() if ligne.startswith("# ") and ligne[2:].strip()), None)
        pages.append({"cle": PREFIXE_CLE_MD + base.casefold(), "livre": livres[0], "chapitre": None,
                      "titre": ((en_tete or {}).get("titre") or h1 or base)[:255], "markdown": corps.strip() + "\n",
                      "genere_le": None})
    return pages


async def traiter_depot_md(db, nas: Any, projet_dossier: str, contenu: list[dict], *, publier=None) -> dict:
    """Publie les `.md` d'un dossier SANS manifeste. Jamais destructif : en cas d'échec, `erreur.json`
    (réécrit seulement s'il change) et nouvel essai au relevé suivant ; le `.md` reste en place."""
    from sqlalchemy import select

    from models.publieur import ProjetPublieur
    from services import publication_service, publieur_auth

    publier = publier or publication_service.publier_manifeste
    noms = {e["nom"] for e in contenu if not e["dossier"]}

    async def signaler(code: str, message: str) -> dict:
        cr = erreur_json(projet_dossier, code, message, definitif=False)
        if ERREUR in noms:
            try:
                ancien = json.loads((await nas.lire(posixpath.join(projet_dossier, ERREUR))).decode("utf-8"))
            except Exception:  # noqa: BLE001 — illisible : on le remplace
                ancien = {}
            if (ancien.get("code"), ancien.get("message")) == (code, message):
                return {"projet": projet_dossier, "statut": "en_attente", "code": code, "message": message}
        await nas.ecrire(posixpath.join(projet_dossier, ERREUR), json.dumps(cr, ensure_ascii=False, indent=2))
        log.warning("Docs déposées : publication en attente", projet=projet_dossier, code=code, message=message)
        return {"projet": projet_dossier, "statut": "en_attente", "code": code, "message": message}

    if publieur_auth.est_projet_exclu(projet_dossier):
        return await signaler("projet_exclu", f"« {projet_dossier} » relève de MIS/Geco : jamais publié dans BookStack.")
    projet = (await db.execute(select(ProjetPublieur).where(
        ProjetPublieur.nom == projet_dossier))).scalar_one_or_none()
    if projet is None or not projet.actif:
        return await signaler("projet_inconnu",
                              f"L'application « {projet_dossier} » n'est pas déclarée (ou est désactivée) dans la "
                              "passerelle de la Matothèque : Paramètres › Passerelle BookStack, avec son livre.")
    fichiers, avertissements = [], []
    for e in contenu:
        if e["dossier"] or not e["nom"].casefold().endswith(EXT_MD):
            continue
        if (e.get("taille") or 0) > MAX_OCTETS_PAGE:
            avertissements.append(f"« {e['nom']} » dépasse 1 Mo : non publié.")
            continue
        brut = await nas.lire(posixpath.join(projet_dossier, e["nom"]))
        fichiers.append((e["nom"], brut.decode("utf-8", errors="replace")))
    try:
        pages = manifeste_implicite(fichiers, projet.livres_autorises)
        r = await publier(db, projet, pages, None)
    except Refus as exc:
        return await signaler(exc.code, exc.message)
    except publication_service.PublicationRefusee as exc:
        return await signaler("livre_non_autorise" if exc.statut == 403 else "bookstack_indisponible", exc.message)
    if r["creees"] or r["mises_a_jour"] or r["erreurs"]:
        m = {"projet": projet_dossier, "version": None, "depose_le": None, "pages": pages}
        cr = resultat_json(m, {**r, "avertissements": [*r["avertissements"], *avertissements]})
        await nas.ecrire(posixpath.join(projet_dossier, RESULTAT), json.dumps(cr, ensure_ascii=False, indent=2))
        log.info("Docs déposées : publiées dans BookStack", projet=projet_dossier,
                 creees=len(r["creees"]), mises_a_jour=len(r["mises_a_jour"]), erreurs=len(r["erreurs"]))
    if ERREUR in noms:
        await nas.supprimer(posixpath.join(projet_dossier, ERREUR))
    statut = "publie" if r["creees"] or r["mises_a_jour"] else "inchange"
    return {"projet": projet_dossier, "statut": statut, "creees": len(r["creees"]),
            "mises_a_jour": len(r["mises_a_jour"]), "inchangees": len(r["inchangees"]), "erreurs": len(r["erreurs"])}


async def noter_etat(db, appli: str, bilan: dict) -> None:
    """L'état du dépôt simple pour la page de supervision — écrit seulement s'il a changé."""
    from models.publication import DepotDocEtat

    statut = "en_attente" if bilan["statut"] == "en_attente" else "publie"
    code, message = bilan.get("code"), bilan.get("message")
    e = await db.get(DepotDocEtat, appli)
    if e is not None and (e.statut, e.code, e.message) == (statut, code, message):
        return
    if e is None:
        db.add(DepotDocEtat(appli=appli, statut=statut, code=code, message=message))
    else:
        e.statut, e.code, e.message, e.depuis = statut, code, message, datetime.now(timezone.utc)
    await db.commit()


async def relever(db, *, nas: Any = None, publier=None, archives: Path | None = None) -> dict:
    """Le relevé : chaque sous-dossier de projet qui contient un `manifeste.json` est traité."""
    if nas is None:
        nas = await acces_nas(db)
        if nas is None:
            return {"statut": "ignore", "message": SANS_SOURCE}
    try:
        dossiers = [e["nom"] for e in await nas.lister() if e["dossier"] and not e["nom"].startswith((".", "#", "@"))]
    except Exception as exc:  # noqa: BLE001 — NAS coupé, droits : on réessaie au relevé suivant
        log.warning("Docs cockpit : dossier de dépôt illisible", erreur=str(exc) or type(exc).__name__)
        return {"statut": "echec", "message": f"Dossier de dépôt illisible ({type(exc).__name__})."}
    bilans = []
    for d in sorted(dossiers):
        try:
            contenu = await nas.lister(d)
            if any(e["nom"] == PROPOSITIONS and e["dossier"] for e in contenu):
                bilans.extend(await relever_decisions(db, nas, d))
            if any(e["nom"] == MANIFESTE and not e["dossier"] for e in contenu):
                bilans.append(await traiter_projet(db, nas, d, publier=publier, archives=archives))
            elif any(not e["dossier"] and e["nom"].casefold().endswith(EXT_MD) for e in contenu):
                bilan = await traiter_depot_md(db, nas, d, contenu, publier=publier)
                await noter_etat(db, d, bilan)
                if bilan["statut"] != "inchange":      # rien de neuf : rien à dire toutes les 15 min
                    bilans.append(bilan)
        except Exception as exc:  # noqa: BLE001 — un projet en panne n'arrête pas les autres
            log.error("Docs cockpit : traitement échoué", projet=d, erreur=str(exc) or type(exc).__name__)
            bilans.append({"projet": d, "statut": "echec", "message": str(exc) or type(exc).__name__})
    if bilans:
        log.info("Docs cockpit : relevé", depots=len(bilans),
                 publies=sum(b["statut"] == "publie" for b in bilans),
                 refuses=sum(b["statut"] == "refuse" for b in bilans),
                 decisions=sum(b["statut"] == "decision" for b in bilans))
    return {"statut": "termine", "depots": bilans}


# --------------------------------------------------------------------------- #
# Compte rendu du cockpit sur une proposition (16/11/2026)                     #
# --------------------------------------------------------------------------- #
# Le cockpit applique ou refuse une proposition transmise, puis retire son fichier : seul, ce retrait ne
# dit pas LAQUELLE des deux. Il dépose donc `<projet>/propositions/decisions/<même nom>.json` (format
# `cockpit-docs-decision/1`) ; le relevé clôt la proposition en base (« Transmise » → « Appliquée » /
# « Refusée », avec qui et quand) puis retire le fichier — y compris s'il est illisible ou ne correspond
# à rien : il serait sinon relu toutes les 15 minutes. Sans ce fichier, rien ne change (contrat optionnel).
def lire_decision(donnees: Any) -> dict:
    """Valide une décision du cockpit. `Refus` lisible sinon. PURE."""
    if not isinstance(donnees, dict) or donnees.get("format") != FORMAT_DECISION:
        raise Refus("format_inconnu", f"Format attendu : {FORMAT_DECISION}.")
    nom = _texte(donnees.get("proposition"))
    if not nom or "/" in nom or "\\" in nom or not nom.endswith(".json"):
        raise Refus("proposition_absente", "Champ « proposition » : le nom du fichier de proposition (….json).")
    decision = donnees.get("decision")
    if decision not in ("appliquee", "refusee"):
        raise Refus("decision_inconnue", "Champ « decision » : appliquee ou refusee.")
    return {"proposition": nom, "decision": decision, "par": (_texte(donnees.get("par")) or "")[:200] or None,
            "le": _date(donnees.get("le")), "motif": (_texte(donnees.get("motif")) or "")[:500] or None}


async def relever_decisions(db, nas: Any, projet_dossier: str) -> list[dict]:
    """Clôt en base les propositions sur lesquelles le cockpit a statué. Rend un bilan par fichier."""
    from sqlalchemy import select

    from models.proposition_wiki import PropositionWiki

    dossier = posixpath.join(projet_dossier, PROPOSITIONS, DECISIONS)
    try:
        if not any(e["nom"] == DECISIONS and e["dossier"]
                   for e in await nas.lister(posixpath.join(projet_dossier, PROPOSITIONS))):
            return []
        fichiers = [e["nom"] for e in await nas.lister(dossier) if not e["dossier"] and e["nom"].endswith(".json")]
    except Exception as exc:  # noqa: BLE001 — repris au relevé suivant
        log.warning("Docs cockpit : décisions illisibles", projet=projet_dossier, erreur=str(exc) or type(exc).__name__)
        return []
    bilans = []
    for nom in sorted(fichiers):
        chemin = posixpath.join(dossier, nom)
        try:
            d = lire_decision(json.loads((await nas.lire(chemin)).decode("utf-8")))
        except (Refus, UnicodeDecodeError, json.JSONDecodeError) as exc:
            log.warning("Docs cockpit : décision illisible, retirée", fichier=chemin, erreur=str(exc))
            await nas.supprimer(chemin)
            bilans.append({"projet": projet_dossier, "statut": "decision", "fichier": nom, "resultat": "illisible"})
            continue
        fichier_nas = posixpath.join(projet_dossier, PROPOSITIONS, d["proposition"])
        p = (await db.execute(select(PropositionWiki).where(PropositionWiki.fichier_nas == fichier_nas))).scalars().first()
        if p is None:
            resultat = "inconnue"
        elif p.statut != "transmise":
            resultat = "deja_close"        # relu deux fois, ou clos à la main : on ne réécrit pas l'histoire
        else:
            p.statut = d["decision"]
            p.decide_par = f"{d['par']} (cockpit)" if d["par"] else "cockpit"
            p.decide_le = d["le"] or datetime.now(timezone.utc)
            p.motif = d["motif"]
            await db.commit()
            resultat = d["decision"]
        log.info("Docs cockpit : décision sur une proposition", fichier=fichier_nas, resultat=resultat)
        await nas.supprimer(chemin)        # APRÈS l'écriture en base : un échec entre les deux = relu, sans dégât
        bilans.append({"projet": projet_dossier, "statut": "decision", "fichier": nom, "resultat": resultat})
    return bilans


# --------------------------------------------------------------------------- #
# Tâche du worker + planification                                              #
# --------------------------------------------------------------------------- #
from services import job_worker  # noqa: E402 — après les définitions : aucune dépendance circulaire


@job_worker.register(JOB)
async def _handler(ctx: job_worker.JobContext) -> dict:
    """Relève les dépôts du cockpit. Classe `io` (SMB + BookStack, jamais Ollama) : à toute heure."""
    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        return await relever(db)


async def planifier() -> str | None:
    """Enfile un relevé s'il n'y en a pas déjà un en file ou en cours (verrou : un seul process)."""
    from sqlalchemy import text

    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(hashtext('docs_cockpit'))"))).scalar():
            return None
        deja = (await db.execute(text(
            "SELECT 1 FROM jobs WHERE type = :t AND statut IN ('pending','running') LIMIT 1"), {"t": JOB})).scalar()
        if deja:
            await db.commit()
            return None
        job_id = await job_worker.enqueue(db, JOB, {"cible": "docs-applications"})
        await db.commit()
        return job_id


# --------------------------------------------------------------------------- #
# Proposer une modification (16/11/2026)                                       #
# --------------------------------------------------------------------------- #
# Une page publiée par le cockpit ne se corrige PAS dans BookStack (le dépôt suivant l'écraserait) : la
# source est le `.md` du projet. Depuis le lecteur Wiki, tout utilisateur PROPOSE une modification ;
# elle est déposée à côté du manifeste (`<projet>/propositions/…json`), avec son AUTEUR (session SSO).
# Le cockpit la montre (avant / après) et l'applique — ou la refuse — dans le projet.
async def depose_par_cockpit(db, projet: str) -> bool:
    """Ce projet a-t-il déjà été publié par un dépôt du cockpit ? (marqué en base par le relevé)"""
    from sqlalchemy import select

    from models.publieur import ProjetPublieur

    return bool((await db.execute(select(ProjetPublieur.depot_cockpit).where(
        ProjetPublieur.nom == projet))).scalar())


def nom_proposition(cle: str, quand: datetime) -> str:
    """`docs-guide-usage-20261116T153650Z.json` — lisible, unique à la seconde. PURE."""
    slug = re.sub(r"[^a-z0-9]+", "-", cle.casefold()).strip("-")[:80] or "page"
    return f"{slug}-{quand:%Y%m%dT%H%M%S}Z.json"


def proposition_json(*, projet: str, cle: str, livre: str, chapitre: str | None, titre: str, page_id: int,
                     page_url: str | None, hash_publie: str | None, avant: str, propose: str,
                     commentaire: str, auteur: dict, quand: datetime) -> dict:
    """La proposition, telle que le cockpit la lit. PURE."""
    return {
        "format": FORMAT_PROPOSITION, "projet": projet, "cle": cle, "livre": livre, "chapitre": chapitre,
        "titre": titre, "page_id": page_id, "page_url": page_url,
        # Empreinte du contenu publié au moment de la proposition : si le `.md` a changé depuis, le
        # cockpit sait que « avant » n'est plus le texte du projet (proposition à revoir, pas à appliquer).
        "hash_publie": hash_publie,
        "auteur": auteur, "propose_le": quand.isoformat(timespec="seconds"),
        "commentaire": commentaire, "markdown_avant": avant, "markdown_propose": propose,
    }


async def deposer_proposition(db, pub: Any, *, titre: str, page_url: str | None, avant: str, propose: str,
                              commentaire: str, auteur: dict, nas: Any = None) -> str:
    """Dépose la proposition dans `<projet>/propositions/`. Rend son chemin (relatif au dossier de dépôt).
    `ValueError` lisible si elle est vide, trop grande, ou si le NAS n'est pas joignable par une Source."""
    propose = propose.replace("\r\n", "\n")
    commentaire = (commentaire or "").strip()
    if propose.strip() == (avant or "").strip():
        raise ValueError("Aucune modification : le texte proposé est identique à la page.")
    if not propose.strip():
        raise ValueError("Le texte proposé est vide.")
    if len(propose.encode("utf-8")) > MAX_OCTETS_PAGE:
        raise ValueError("Le texte proposé dépasse 1 Mo.")
    if len(commentaire) > MAX_COMMENTAIRE:
        raise ValueError(f"Le commentaire dépasse {MAX_COMMENTAIRE} caractères.")
    if nas is None:
        nas = await acces_nas(db)
        if nas is None:
            raise ValueError(SANS_SOURCE)
    quand = datetime.now(timezone.utc)
    dossier = posixpath.join(pub.projet, PROPOSITIONS)
    chemin = posixpath.join(dossier, nom_proposition(pub.cle, quand))
    contenu = proposition_json(projet=pub.projet, cle=pub.cle, livre=pub.livre, chapitre=pub.chapitre, titre=titre,
                               page_id=pub.page_id, page_url=page_url, hash_publie=pub.contenu_hash, avant=avant,
                               propose=propose, commentaire=commentaire, auteur=auteur, quand=quand)
    await nas.creer_dossier(dossier)
    await nas.ecrire(chemin, json.dumps(contenu, ensure_ascii=False, indent=2))
    log.info("Docs cockpit : modification proposée", projet=pub.projet, cle=pub.cle,
             auteur=auteur.get("identifiant") or auteur.get("nom"))
    return chemin
