"""
Router Dossiers thématiques — planning : jalons, rétroplanning, export .ics, analyse d'un événement.

Découpé de routers/dossiers.py (plan cohérence-structure, étape 14, lot D) : chemins inchangés.
"""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.jalon import Jalon
from services.jalon_ia import analyser_evenement
from services.jalon_seed import AVERTISSEMENT, CATEGORIES
from services.agenda.vevent import (
    ics_echapper as _ics_echapper, ics_ligne as _ics_ligne, vevent as _vevent,
)
from services.dossiers_thematiques import get_dossier as _get_dossier, slugifier
from services.jalons_planning import (
    ajouter_mois as _ajouter_mois, ancre_courante as _ancre_courante,
    libelle_mois as _libelle_mois, mois_depuis_date as _mois_depuis_date, serialiser_jalon as _serialiser_jalon,
)


log = get_logger(__name__)
router = APIRouter()


# « HH:MM » sur 24 heures. Le format est contraint ici pour que le stockage, l'affichage et
# l'export iCalendar parlent tous la même langue — cf. `models/jalon` pour le choix du texte.
HEURE = r"^([01]\d|2[0-3]):[0-5]\d$"


class _JalonBase(BaseModel):
    """Champs communs à la création et à la modification, avec leurs nettoyages."""

    @field_validator("heure_debut", "heure_fin", "echeance", "url", "detail", "titre", "concerne",
                     mode="before", check_fields=False)
    @classmethod
    def _vider(cls, v):
        """Un champ effacé dans un formulaire arrive en chaîne vide : c'est un `null`."""
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("date_reelle", mode="before", check_fields=False)
    @classmethod
    def _vider_date(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class JalonIn(_JalonBase):
    # `mois` devient FACULTATIF dès qu'une date réelle est fournie : on le déduit alors de
    # la date et du terme (`_mois_depuis_date`). Demander les deux, c'est demander à
    # l'utilisateur de calculer lui-même ce que le serveur sait faire — et de se tromper.
    mois: int | None = Field(default=None, ge=-12, le=216,
                             description="Négatif = avant la date d'ancrage. Déduit si absent.")
    titre: str = Field(..., min_length=1, max_length=300)
    detail: str | None = None
    categorie: str = "preparation"
    echeance: str | None = None
    url: str | None = None
    sa: int | None = Field(default=None, ge=0, le=45)
    date_reelle: date | None = None
    heure_debut: str | None = Field(default=None, pattern=HEURE)
    heure_fin: str | None = Field(default=None, pattern=HEURE)
    obligatoire: bool = False
    concerne: str | None = Field(default=None, max_length=80, description="Personne concernée ; vide = le foyer")


class JalonPatch(_JalonBase):
    """Tout est optionnel : la même route sert à cocher un jalon et à le réécrire."""
    mois: int | None = Field(default=None, ge=-12, le=216)
    titre: str | None = Field(default=None, min_length=1, max_length=300)
    detail: str | None = None
    categorie: str | None = None
    echeance: str | None = None
    url: str | None = None
    sa: int | None = Field(default=None, ge=0, le=45)
    date_reelle: date | None = None
    heure_debut: str | None = Field(default=None, pattern=HEURE)
    heure_fin: str | None = Field(default=None, pattern=HEURE)
    obligatoire: bool | None = None
    fait: bool | None = None
    note_perso: str | None = None
    concerne: str | None = Field(default=None, max_length=80)


class AnalyseJalonIn(BaseModel):
    """Texte libre à transformer en événement (bouton IA). Rien n'est enregistré."""
    texte: str = Field(..., min_length=3, max_length=4000)


async def _get_jalon(db: AsyncSession, jid: str) -> Jalon:
    try:
        j = await db.get(Jalon, uuid.UUID(jid))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")
    if not j:
        raise HTTPException(status_code=404, detail="Jalon introuvable")
    return j


@router.get("/dossiers/{ref}/planning", tags=["Dossiers"])
async def planning(ref: str, date_terme: str | None = None,
                   db: AsyncSession = Depends(get_db)) -> dict:
    """
    Rétroplanning du dossier, groupé par mois.

    La date d'ancrage vient du paramètre `date_terme` s'il est fourni, sinon de la
    configuration (`parents_date_terme`, saisie dans Paramètres › Dossiers — Parents).
    **Sans elle, le planning reste utilisable** : les mois s'affichent avec leur rang
    (« 5ᵉ mois de grossesse ») mais sans dates. C'est volontaire — un rétroplanning
    qui refuse de s'ouvrir tant qu'on n'a pas saisi une date ne sert à rien pour
    quelqu'un qui vient d'abord voir de quoi il retourne.
    """
    d = await _get_dossier(db, ref)

    ancre = _ancre_courante(date_terme)

    jalons = (await db.execute(
        select(Jalon).where(Jalon.dossier_id == d.id)
        .order_by(Jalon.mois, Jalon.position, Jalon.titre)
    )).scalars().all()

    mois: list[dict] = []
    for j in jalons:
        if not mois or mois[-1]["index"] != j.mois:
            mois.append({
                "index": j.mois,
                "phase": "grossesse" if j.mois < 0 else "enfant",
                "libelle": _libelle_mois(j.mois),
                # Fenêtre du mois : [ancre + m mois, ancre + (m+1) mois[. La formule est la
                # même avant et après la naissance — c'est tout l'intérêt d'un index signé.
                "debut": _ajouter_mois(ancre, j.mois).isoformat() if ancre else None,
                "fin": _ajouter_mois(ancre, j.mois + 1).isoformat() if ancre else None,
                "jalons": [],
            })
        mois[-1]["jalons"].append(_serialiser_jalon(j, ancre))

    obligatoires = [j for j in jalons if j.obligatoire]
    return {
        "dossier": {"id": str(d.id), "slug": d.slug, "titre": d.titre},
        "date_terme": ancre.isoformat() if ancre else None,
        "avertissement": AVERTISSEMENT,
        "categories": CATEGORIES,
        "stats": {
            "total": len(jalons),
            "faits": sum(1 for j in jalons if j.fait),
            "obligatoires": len(obligatoires),
            "obligatoires_faits": sum(1 for j in obligatoires if j.fait),
        },
        "mois": mois,
    }


def _reponse_ics(nom_calendrier: str, evenements: list[str], fichier: str) -> Response:
    """
    Enveloppe VCALENDAR autour d'événements déjà fabriqués, en réponse téléchargeable.

    CRLF obligatoire (RFC 5545) : un LF seul fait échouer l'import chez plusieurs clients.
    """
    lignes = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Matotheque//Retroplanning//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        _ics_ligne("X-WR-CALNAME", _ics_echapper(nom_calendrier)),
        _ics_ligne("X-WR-CALDESC", _ics_echapper(AVERTISSEMENT)),
        *evenements,
        "END:VCALENDAR",
    ]
    return Response(
        content=("\r\n".join(lignes) + "\r\n").encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fichier}"'},
    )


def _nom_de_fichier(titre: str) -> str:
    """Titre → nom de fichier sûr : accents et ponctuation ne survivent pas au transport."""
    return slugifier(titre)[:60]


@router.get("/dossiers/{ref}/planning.ics", tags=["Dossiers"])
async def planning_ics(ref: str, date_terme: str | None = None,
                       db: AsyncSession = Depends(get_db)) -> Response:
    """
    Rétroplanning au format **iCalendar**, à importer dans n'importe quel agenda.

    Export **hors ligne et sans compte** : un fichier que l'on télécharge et que l'on importe
    où l'on veut. Pas d'abonnement, pas d'URL à publier — donc rien à exposer de Matothèque.

    Deux choix qui comptent :

    - **des événements « journée entière »**, jamais une heure : aucun de ces jalons n'a
      d'horaire, et en inventer un ferait croire à un rendez-vous pris ;
    - **`UID` stable** (l'identifiant du jalon) : réimporter le fichier **met à jour** les
      événements au lieu de les dupliquer. C'est la différence entre un export utilisable
      deux fois et un export qui pollue l'agenda dès la seconde.

    Les jalons sans date précise (sans semaines d'aménorrhée) portent la mention dans leur
    description : ils marquent une période, pas un rendez-vous.
    """
    d = await _get_dossier(db, ref)

    ancre = _ancre_courante(date_terme)

    jalons = (await db.execute(
        select(Jalon).where(Jalon.dossier_id == d.id)
        .order_by(Jalon.mois, Jalon.position, Jalon.titre)
    )).scalars().all()

    # Sans terme, seuls les rendez-vous DATÉS ont une date : on exporte ceux-là plutôt que
    # de refuser. Ce n'est que si l'export serait vide qu'on explique pourquoi.
    if not ancre and not any(j.date_reelle for j in jalons):
        raise HTTPException(
            status_code=400,
            detail="Aucune date de terme et aucun rendez-vous daté : rien à exporter. "
                   "Saisir le terme dans Paramètres › Dossiers — Parents, ou dater un événement.",
        )

    horodatage = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    evenements: list[str] = []
    for j in jalons:
        evenements += _vevent(j, ancre, horodatage)

    log.info("Export ICS du planning", dossier=d.slug,
             nb_evenements=evenements.count("BEGIN:VEVENT"))
    return _reponse_ics(f"{d.titre} — rétroplanning", evenements, f"{d.slug}-planning.ics")


@router.get("/dossiers/jalons/{jid}.ics", tags=["Dossiers"])
async def jalon_ics(jid: str, db: AsyncSession = Depends(get_db)) -> Response:
    """
    **Un seul** événement au format iCalendar — celui qu'on vient d'ajouter ou de modifier.

    Pourquoi séparer du planning complet : après avoir noté un rendez-vous, on veut le
    mettre dans SON agenda (Google, Outlook, Apple), pas réimporter soixante-sept repères
    de grossesse. Le fichier ne contient donc que cet événement.

    Il porte le **même `UID`** que dans l'export complet : si le planning entier a déjà été
    importé, réimporter cet événement seul **met à jour sa copie** au lieu d'en créer une
    seconde. C'est ce qui rend l'export utilisable après chaque modification.

    Comme l'export complet : fichier téléchargé, aucune donnée envoyée à un service tiers,
    rien à exposer de Matothèque sur Internet.
    """
    j = await _get_jalon(db, jid)
    ancre = _ancre_courante()

    evenement = _vevent(j, ancre, datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
    if not evenement:
        raise HTTPException(
            status_code=400,
            detail="Cet événement n'a pas de date : il ne peut pas être posé dans un agenda. "
                   "Lui donner une date, ou saisir le terme dans Paramètres › Dossiers — Parents.",
        )

    log.info("Export ICS d'un jalon", jalon=str(j.id), titre=j.titre)
    return _reponse_ics(j.titre, evenement, f"{_nom_de_fichier(j.titre)}.ics")


@router.post("/dossiers/{ref}/jalons", status_code=201, tags=["Dossiers"])
async def ajouter_jalon(ref: str, body: JalonIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Ajoute un événement au planning.

    `mois` peut être omis quand une `date_reelle` est fournie : il est alors déduit du
    terme. C'est ce qui permet au formulaire d'ajout de ne demander qu'une date — un
    utilisateur qui prend rendez-vous connaît le jour, pas l'index de mois du planning.
    """
    d = await _get_dossier(db, ref)
    ancre = _ancre_courante()

    mois = body.mois
    if mois is None:
        # Sans terme saisi, aucun index n'est calculable : on range l'événement au mois 0
        # (« Naissance — 1ᵉʳ mois »). Sa date réelle, elle, reste juste et le calendrier
        # l'affiche au bon jour ; seul son regroupement en vue Cartes est arbitraire.
        mois = _mois_depuis_date(body.date_reelle, ancre) if (body.date_reelle and ancre) else 0

    position = ((await db.execute(
        select(func.max(Jalon.position)).where(Jalon.dossier_id == d.id, Jalon.mois == mois)
    )).scalar() or 0) + 1

    j = Jalon(dossier_id=d.id, position=position, **{**body.model_dump(), "mois": mois})
    db.add(j)
    await db.commit()
    await db.refresh(j)
    log.info("Jalon ajouté", dossier=d.slug, mois=mois, titre=body.titre,
             date_reelle=str(body.date_reelle or ""))
    return _serialiser_jalon(j, ancre)


@router.patch("/dossiers/jalons/{jid}", tags=["Dossiers"])
async def modifier_jalon(jid: str, body: JalonPatch, db: AsyncSession = Depends(get_db)) -> dict:
    j = await _get_jalon(db, jid)
    champs = body.model_dump(exclude_unset=True)

    # Cocher horodate, décocher efface l'horodatage : une date de réalisation qui survit
    # au décochage est un mensonge silencieux.
    if "fait" in champs:
        j.fait_le = datetime.now(UTC) if champs["fait"] else None

    for champ, valeur in champs.items():
        setattr(j, champ, valeur)

    ancre = _ancre_courante()
    # Déplacer un rendez-vous, c'est parfois le changer de mois : on recale l'index, sauf
    # si l'appel le fixe lui-même. Sans ça, l'événement resterait affiché sous l'ancien
    # mois dans la vue Cartes tout en tombant au bon jour dans le calendrier.
    if "date_reelle" in champs and "mois" not in champs and j.date_reelle and ancre:
        j.mois = _mois_depuis_date(j.date_reelle, ancre)

    await db.commit()
    await db.refresh(j)
    return _serialiser_jalon(j, ancre)


@router.post("/dossiers/{ref}/jalons/analyser", tags=["Dossiers"])
async def analyser_jalon(ref: str, body: AnalyseJalonIn,
                         db: AsyncSession = Depends(get_db)) -> dict:
    """
    Transforme un texte libre en **proposition** d'événement — IA LOCALE, rien n'est écrit.

    « Entretien prénatal avec la maternité le vendredi 25 septembre de 13h à 14h » devient
    un titre, une catégorie, une date et un créneau, que l'utilisateur relit et corrige
    avant d'enregistrer. C'est une aide à la saisie, pas une écriture automatique : le
    modèle peut se tromper de jour, et un rendez-vous faux dans un agenda est pire qu'un
    rendez-vous absent.

    La date du jour et le terme sont donnés au modèle pour qu'il résolve « vendredi
    prochain » ou « le 25 septembre » sans avoir à deviner l'année.
    """
    await _get_dossier(db, ref)
    ancre = _ancre_courante()
    try:
        p = await analyser_evenement(body.texte, aujourdhui=date.today(), terme=ancre)
    except Exception as e:  # noqa: BLE001 — IA locale injoignable, réponse illisible : même issue
        raise HTTPException(status_code=502, detail=f"Analyse impossible (IA locale ?) : {e}")

    # Le mois est déduit ici et non par le modèle : c'est un calcul, pas une interprétation.
    if p.get("date_reelle") and ancre:
        p["mois"] = _mois_depuis_date(date.fromisoformat(p["date_reelle"]), ancre)
    return {"proposition": p}


@router.delete("/dossiers/jalons/{jid}", tags=["Dossiers"])
async def supprimer_jalon(jid: str, db: AsyncSession = Depends(get_db)) -> dict:
    j = await _get_jalon(db, jid)
    titre = j.titre
    await db.delete(j)
    await db.commit()
    return {"message": f"Jalon « {titre} » supprimé"}
