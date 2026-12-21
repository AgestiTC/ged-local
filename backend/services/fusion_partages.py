"""
Fusion de deux partages indexés deux fois (plan partages NAS, étape 5)
======================================================================
Sur un Synology, le partage `home` est le dossier personnel du compte connecté : avec le compte
« Tom », `smb://nas/home/x` et `smb://nas/homes/Tom/x` sont le MÊME fichier. Les deux ont été
indexés : environ 69 900 fiches en double, dont une sur deux seulement a été traitée (texte, fiche
IA, vecteurs) — d'un côté ou de l'autre.

La fusion garde la fiche de `homes/Tom` (l'adresse qui restera suivie), y reporte ce que l'autre a
de plus, rattache ce qui pointait vers l'ancienne (copies, liens, jobs, pièces de mail, scans…),
puis retire l'ancienne de l'index. Aucun fichier n'est touché sur le NAS ; aucun appel à l'IA.

Deux temps, toujours :
  - simulation (défaut) : lecture seule, ne rend que des compteurs ;
  - application : par lots, UNE transaction par lot. Interrompue, elle se reprend là où elle en
    était (les fiches déjà fusionnées ne sont plus sous `home`). Chaque fiche retirée laisse une
    ligne dans `fusion_fiches`. Le retour arrière complet passe par la sauvegarde de la base prise
    juste avant : c'est la consigne de l'outil en ligne de commande (`outils.fusion_partages`).

Règles de report (fonction pure `a_reporter`) — on ne remplace JAMAIS ce que la fiche gardée a déjà,
sauf une fiche IA corrigée à la main qui l'emporte sur une fiche IA automatique :
  - texte (avec empreinte, métadonnées Tika, type, date d'extraction) si la gardée n'en a pas ;
  - fiche IA si la gardée n'en a pas, ou si seule l'ancienne a été corrigée à la main ;
  - vecteurs si la gardée n'en a aucun ; historique des versions si la gardée n'en a aucun ;
  - le statut suit (`statut_au_retour`), et seulement à la hausse.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from models.document_link import DocumentLink
from models.embedding import Embedding
from models.emploi_domicile import Contrat
from models.document_infos import CHAMPS as CHAMPS_INFOS, DocumentInfos, DocumentInfosChangement
from models.fait_document import FaitDocument
from models.fusion import FusionFiche
from models.job import Job
from models.mail import MailPiece
from models.metadata import MetadonneeIA
from models.presentation import Presentation
from models.regroupement import Regroupement
from models.reorg import ReorgMove, ReorgPlan
from models.scan import Scan
from models.source import Source, SourcePartage
from models.version import Version
from services.sync_service import RANG_STATUT, statut_au_retour

log = get_logger(__name__)

LOT_DEFAUT = 200
# Tables dont la référence à une fiche se reporte telle quelle (aucune contrainte d'unicité).
REPOINTS_SIMPLES = (Job, MailPiece, Scan, Contrat, ReorgMove)


# ── Fonctions pures ──────────────────────────────────────────────────────────────────────────

def prefixe(hote: str, partage: str) -> str:
    """`smb://nas/homes/Tom/` pour (nas, « homes/Tom ») : le partage peut porter un sous-dossier."""
    return f"smb://{hote}/{partage.strip('/')}/"


def apparier(anciens: list[tuple], nouveaux: list[tuple], p_ancien: str, p_nouveau: str):
    """
    Associe chaque fiche de l'ancien partage à celle du nouveau qui a le même chemin relatif. Le NAS
    ignore la casse (SMB) : la comparaison aussi. `anciens`/`nouveaux` : (id, chemin).
    Rend (paires [(ancien, nouveau)], seules [ancien], collisions [ancien]) — une collision est une
    clé portée par deux fiches d'un même côté : on n'y touche pas, on la signale.
    """
    def cle(chemin: str, p: str) -> str:
        return chemin[len(p):].casefold()

    index: dict[str, list] = {}
    for n in nouveaux:
        index.setdefault(cle(n[1], p_nouveau), []).append(n)
    vus: dict[str, int] = {}
    for a in anciens:
        k = cle(a[1], p_ancien)
        vus[k] = vus.get(k, 0) + 1
    paires, seules, collisions = [], [], []
    for a in sorted(anciens, key=lambda x: x[1]):
        k = cle(a[1], p_ancien)
        cibles = index.get(k, [])
        if vus[k] > 1 or len(cibles) > 1:
            collisions.append(a)
        elif cibles:
            paires.append((a, cibles[0]))
        else:
            seules.append(a)
    return paires, seules, collisions


def nouvelle_adresse(chemin: str, p_ancien: str, p_nouveau: str) -> str:
    """Adresse d'une fiche sans jumelle, réécrite sous le nouveau partage (casse du fichier gardée)."""
    return p_nouveau + chemin[len(p_ancien):]


def a_reporter(ancienne: dict, gardee: dict) -> list[str]:
    """
    Ce qui passe de l'ancienne fiche à la gardée. Clés attendues : texte (bool), ia (bool),
    ia_manuelle (bool), vecteurs (int), versions (int). Ne remplace jamais ce que la gardée a déjà,
    sauf une fiche IA corrigée à la main face à une fiche IA automatique.
    """
    out = []
    if ancienne["texte"] and not gardee["texte"]:
        out.append("texte")
    if ancienne["ia"] and (not gardee["ia"] or (ancienne["ia_manuelle"] and not gardee["ia_manuelle"])):
        out.append("ia")
    if ancienne["vecteurs"] and not gardee["vecteurs"]:
        out.append("vecteurs")
    if ancienne["versions"] and not gardee["versions"]:
        out.append("versions")
    return out


def statut_apres(gardee: dict, reports: list[str]) -> str | None:
    """
    Statut de la fiche gardée après report, ou None s'il ne change pas : seulement si du texte ou une
    fiche IA a été reporté, jamais à la baisse, jamais pour une fiche « absente » (le fichier n'est plus
    là : c'est la synchronisation qui en décide, pas la fusion).
    """
    if gardee["statut"] == "absent" or not ({"texte", "ia"} & set(reports)):
        return None
    nouveau = statut_au_retour(gardee["texte"] or "texte" in reports, gardee["ia"] or "ia" in reports)
    return nouveau if RANG_STATUT.get(nouveau, 0) > RANG_STATUT.get(gardee["statut"], 0) else None


def remplacer_ids(liste: list, correspondance: dict[str, str]) -> list | None:
    """Liste d'identifiants (JSON) réécrite, doublons retirés, ordre gardé ; None si rien ne change."""
    if not liste:
        return None
    out, vus = [], set()
    for x in liste:
        y = correspondance.get(str(x), str(x))
        if y not in vus:
            vus.add(y)
            out.append(y)
    return out if out != [str(x) for x in liste] else None


# ── Lecture ──────────────────────────────────────────────────────────────────────────────────

@dataclass
class Bilan:
    operation: str
    applique: bool
    anciennes: int = 0
    paires: int = 0
    seules: int = 0
    collisions: int = 0
    reports: dict = field(default_factory=lambda: {"texte": 0, "ia": 0, "vecteurs": 0, "versions": 0})
    vecteurs_reportes: int = 0
    statuts_releves: int = 0
    copies_rattachees: int = 0
    retirees: int = 0
    reecrites: int = 0
    lots: int = 0
    exemples_collisions: list = field(default_factory=list)

    def dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


from utils.sql_like import motif_like as _like  # noqa: E402 — une seule définition (étape 15)

async def _sous(db: AsyncSession, p: str) -> list[tuple]:
    """(id, chemin) des fiches sous un préfixe, casse ignorée (le NAS l'ignore aussi)."""
    rows = (await db.execute(
        select(Document.id, Document.chemin).where(func.lower(Document.chemin).like(_like(p.lower()), escape="\\"))
    )).all()
    return [(r[0], r[1]) for r in rows]


async def _etat(db: AsyncSession, ids: list) -> dict:
    """Pour chaque fiche : texte ?, fiche IA ? (corrigée à la main ?), nb de vecteurs, de versions."""
    etat = {i: {"texte": False, "ia": False, "ia_manuelle": False, "vecteurs": 0, "versions": 0,
                "statut": None, "doublon_de": None} for i in ids}
    # `texte_len` quand il est connu, sinon la taille lue dans l'en-tête TOAST (jamais le texte décompressé).
    a_texte = func.coalesce(Document.texte_len, func.octet_length(Document.texte_extrait), 0) > 0
    for i, statut, dd, t in (await db.execute(
            select(Document.id, Document.statut, Document.doublon_de, a_texte).where(Document.id.in_(ids)))).all():
        etat[i].update(statut=statut, doublon_de=dd, texte=bool(t))
    for i, cm, champs, corr in (await db.execute(
            select(MetadonneeIA.document_id, MetadonneeIA.categorie_manuelle, MetadonneeIA.champs_manuels,
                   MetadonneeIA.corrige_le).where(MetadonneeIA.document_id.in_(ids)))).all():
        etat[i].update(ia=True, ia_manuelle=bool(cm or champs or corr))
    for modele, cle in ((Embedding, "vecteurs"), (Version, "versions")):
        for i, n in (await db.execute(select(modele.document_id, func.count()).where(
                modele.document_id.in_(ids)).group_by(modele.document_id))).all():
            etat[i][cle] = n
    return etat


def _json(v):
    if v is None or isinstance(v, (str, int, float, bool, list, dict)):
        return v
    return str(v)


async def _instantane(db: AsyncSession, ancien_id) -> dict:
    """L'ancienne fiche telle qu'elle était (sans texte ni vecteurs), pour le journal."""
    d = (await db.execute(select(Document).where(Document.id == ancien_id))).scalar_one()
    garder = ("chemin", "nom", "extension", "type_mime", "hash_sha256", "taille_octets", "statut", "erreur",
              "source", "antivirus", "annee_fiscale", "doublon_de", "date_import", "date_modification_fichier")
    out = {k: _json(getattr(d, k, None)) for k in garder}
    ia = (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == ancien_id))).scalar_one_or_none()
    if ia:
        out["ia"] = {k: _json(getattr(ia, k, None)) for k in (
            "categorie", "sous_categorie", "tags", "resume", "langue", "mots_cles", "modele_utilise",
            "categorie_manuelle", "champs_manuels")}
    return out


async def _copies_vers(db: AsyncSession, ids: list) -> int:
    n = 0
    for debut in range(0, len(ids), 5000):
        n += (await db.execute(select(func.count()).select_from(Document).where(
            Document.doublon_de.in_(ids[debut:debut + 5000])))).scalar() or 0
    return n


# ── Écriture (un lot = une transaction) ─────────────────────────────────────────────────────

async def _fusionner_paire(db: AsyncSession, a_id, g_id, reports: list[str], etat_g: dict, etat_a: dict) -> dict:
    """Reporte, rattache, retire. Rend ce qui a bougé (compteurs). Ne valide pas la transaction."""
    bouge = {"vecteurs": 0, "statut": False, "copies": 0}
    if "texte" in reports:
        champs = ("texte_extrait", "texte_len", "tika_metadata", "type_mime", "date_derniere_extraction", "hash_sha256")
        vals = (await db.execute(select(*[getattr(Document, c) for c in champs]).where(Document.id == a_id))).one()
        await db.execute(update(Document).where(Document.id == g_id).values(dict(zip(champs, vals))))
    if "ia" in reports:
        await db.execute(delete(MetadonneeIA).where(MetadonneeIA.document_id == g_id))
        await db.execute(update(MetadonneeIA).where(MetadonneeIA.document_id == a_id).values(document_id=g_id))
    if "vecteurs" in reports:
        r = await db.execute(update(Embedding).where(Embedding.document_id == a_id).values(document_id=g_id))
        bouge["vecteurs"] = r.rowcount or 0
    if "versions" in reports:
        await db.execute(update(Version).where(Version.document_id == a_id).values(document_id=g_id))
    # Année fiscale confirmée : reprise si la gardée n'en a pas.
    annee = (await db.execute(select(Document.annee_fiscale).where(Document.id == a_id))).scalar()
    if annee is not None:
        await db.execute(update(Document).where(Document.id == g_id, Document.annee_fiscale.is_(None))
                         .values(annee_fiscale=annee))

    statut = statut_apres(etat_g, reports)
    if statut:
        await db.execute(update(Document).where(Document.id == g_id).values(statut=statut, erreur=None))
        bouge["statut"] = True

    # Copies : la gardée ne peut pas rester la copie de celle qu'on retire — elle prend sa place.
    if etat_g["doublon_de"] == a_id:
        racine = etat_a["doublon_de"] if etat_a["doublon_de"] not in (None, g_id) else None
        await db.execute(update(Document).where(Document.id == g_id).values(doublon_de=racine))
        etat_g["doublon_de"] = racine
    racine = etat_g["doublon_de"] or g_id
    r = await db.execute(update(Document).where(Document.doublon_de == a_id, Document.id != racine)
                         .values(doublon_de=racine))
    bouge["copies"] = r.rowcount or 0
    await db.execute(update(Document).where(Document.id == racine, Document.doublon_de == a_id).values(doublon_de=None))

    for modele in REPOINTS_SIMPLES:
        await db.execute(update(modele).where(modele.document_id == a_id).values(document_id=g_id))
    # Tables à clé unique : on ne rattache que ce qui n'existe pas déjà côté gardée.
    deja = [x for (x,) in (await db.execute(
        select(FaitDocument.extraction).where(FaitDocument.document_id == g_id))).all()]
    await db.execute(update(FaitDocument).where(FaitDocument.document_id == a_id,
                                                FaitDocument.extraction.notin_(deja)).values(document_id=g_id))
    if not (await db.execute(select(ReorgPlan.document_id).where(ReorgPlan.document_id == g_id))).first():
        await db.execute(update(ReorgPlan).where(ReorgPlan.document_id == a_id).values(document_id=g_id))
    await _reporter_infos(db, a_id, g_id)
    await _rattacher_liens(db, a_id, g_id)

    # Ce qui n'a pas été rattaché part avec l'ancienne fiche (explicitement : SQLite ne cascade pas).
    for modele in (Embedding, MetadonneeIA, Version, FaitDocument, ReorgPlan, DocumentInfosChangement, DocumentInfos):
        await db.execute(delete(modele).where(modele.document_id == a_id))
    await db.execute(delete(DocumentLink).where(or_(DocumentLink.source_document_id == a_id,
                                                    DocumentLink.cible_document_id == a_id)))
    await db.execute(delete(Document).where(Document.id == a_id))
    return bouge


async def _reporter_infos(db: AsyncSession, a_id, g_id) -> None:
    """Date, lieu, évènement : la ligne entière si la gardée n'en a pas ; sinon, champ par champ, une saisie
    à la main là où la gardée n'en a pas (le reste se recalcule)."""
    ancienne = await db.get(DocumentInfos, a_id)
    if ancienne is None:
        return
    gardee = await db.get(DocumentInfos, g_id)
    if gardee is None:
        await db.execute(update(DocumentInfos).where(DocumentInfos.document_id == a_id).values(document_id=g_id)
                         .execution_options(synchronize_session=False))
        db.expunge(ancienne)   # sa clé vient de changer en SQL : la session ne doit plus la suivre
        return
    for champ in CHAMPS_INFOS:
        if getattr(ancienne, f"{champ}_source") == "main" and getattr(gardee, f"{champ}_source") != "main":
            for col in DocumentInfos.__table__.columns.keys():
                if col.startswith(f"{champ}_"):
                    setattr(gardee, col, getattr(ancienne, col))
    await db.flush()
    db.expunge(ancienne)


async def _rattacher_liens(db: AsyncSession, a_id, g_id) -> None:
    """Liens entre documents : rattachés à la gardée, sauf boucle sur elle-même ou lien déjà présent."""
    for col, autre in ((DocumentLink.source_document_id, DocumentLink.cible_document_id),
                       (DocumentLink.cible_document_id, DocumentLink.source_document_id)):
        for lid, x in (await db.execute(select(DocumentLink.id, autre).where(col == a_id))).all():
            if x in (g_id, a_id):
                continue
            s, c = (g_id, x) if col is DocumentLink.source_document_id else (x, g_id)
            existe = (await db.execute(select(DocumentLink.id).where(
                DocumentLink.source_document_id == s, DocumentLink.cible_document_id == c))).first()
            if not existe:
                await db.execute(update(DocumentLink).where(DocumentLink.id == lid).values({col.key: g_id}))


async def _listes_json(db: AsyncSession, correspondance: dict[str, str]) -> None:
    """Présentations et regroupements gardent leurs documents sous leur nouvel identifiant."""
    if not correspondance:
        return
    for modele in (Presentation, Regroupement):
        for obj in (await db.execute(select(modele))).scalars():
            nouveau = remplacer_ids(obj.document_ids or [], correspondance)
            if nouveau is not None:
                obj.document_ids = nouveau


async def fusionner(db: AsyncSession, hote: str, ancien: str, nouveau: str, *, appliquer: bool = False,
                    lot: int = LOT_DEFAUT, limite: int | None = None) -> Bilan:
    """
    Simule (par défaut) ou applique la fusion de `ancien` (« home ») dans `nouveau` (« homes/Tom »)
    sur l'hôte donné. En application, valide chaque lot (`db.commit()`). `limite` borne le nombre de
    paires traitées — pour un essai sur quelques lots avant le reste ; les fiches sans jumelle ne
    sont réécrites qu'au passage complet (sans limite).
    """
    operation = f"{ancien}→{nouveau}"
    bilan = Bilan(operation=operation, applique=appliquer)
    p_a, p_n = prefixe(hote, ancien), prefixe(hote, nouveau)
    anciens, nouveaux = await _sous(db, p_a), await _sous(db, p_n)
    bilan.anciennes = len(anciens)
    paires, seules, collisions = apparier(anciens, nouveaux, p_a, p_n)
    bilan.paires, bilan.seules, bilan.collisions = len(paires), len(seules), len(collisions)
    bilan.exemples_collisions = [c[1] for c in collisions[:10]]
    if limite is not None:
        paires, seules = paires[:limite], []

    numero = 0
    for debut in range(0, len(paires), lot):
        tranche = paires[debut:debut + lot]
        numero += 1
        etat = await _etat(db, [a[0] for a, _ in tranche] + [g[0] for _, g in tranche])
        correspondance = {}
        for a, g in tranche:
            reports = a_reporter(etat[a[0]], etat[g[0]])
            for r in reports:
                bilan.reports[r] += 1
            if not appliquer:
                bilan.vecteurs_reportes += etat[a[0]]["vecteurs"] if "vecteurs" in reports else 0
                if statut_apres(etat[g[0]], reports):
                    bilan.statuts_releves += 1
                continue
            instantane = await _instantane(db, a[0])
            bouge = await _fusionner_paire(db, a[0], g[0], reports, etat[g[0]], etat[a[0]])
            bilan.vecteurs_reportes += bouge["vecteurs"]
            bilan.statuts_releves += int(bouge["statut"])
            bilan.copies_rattachees += bouge["copies"]
            bilan.retirees += 1
            correspondance[str(a[0])] = str(g[0])
            db.add(FusionFiche(operation=operation, lot=numero, ancien_id=a[0], ancien_chemin=a[1],
                               garde_id=g[0], garde_chemin=g[1], reporte=reports, instantane=instantane))
        if appliquer:
            await _listes_json(db, correspondance)
            await db.commit()
            log.info("Fusion : lot validé", operation=operation, lot=numero, fiches=len(tranche))
    bilan.lots = numero

    if not appliquer:
        bilan.copies_rattachees = await _copies_vers(db, [a[0] for a, _ in paires])
        bilan.reecrites = len(seules)
        return bilan

    # Fiches sans jumelle : simple réécriture d'adresse (comme un déplacement, rien n'est retraité).
    for a in seules:
        neuf = nouvelle_adresse(a[1], p_a, p_n)
        await db.execute(update(Document).where(Document.id == a[0]).values(chemin=neuf))
        db.add(FusionFiche(operation=operation, lot=numero + 1, ancien_id=a[0], ancien_chemin=a[1],
                           garde_id=a[0], garde_chemin=neuf, reporte=["adresse"], instantane={}))
        bilan.reecrites += 1
    # Plus rien sous l'ancien partage : on cesse de le suivre (la découverte ne le recréera pas).
    if limite is None and not collisions:
        de_l_hote = select(Source.id).where(func.lower(Source.hote) == hote.lower())
        await db.execute(update(SourcePartage).where(func.lower(SourcePartage.partage) == ancien.lower(),
                                                     SourcePartage.source_id.in_(de_l_hote)).values(suivi=False))
    await db.commit()
    return bilan
