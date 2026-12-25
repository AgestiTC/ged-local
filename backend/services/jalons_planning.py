"""
Planning des jalons — plan cohérence-structure, étape 11, lot E
===============================================================
Calcul des mois et des dates du planning d'un dossier thématique (naissance, parents…), déplacé tel
quel de `routers/dossiers.py` : les congés, les visites, les alertes et l'agenda ne dépendent plus d'un routeur.
"""
import calendar
from datetime import date, timedelta

from logger import get_logger
from models.jalon import Jalon
from services.runtime_config import effective

log = get_logger(__name__)


def ajouter_mois(base: date, n: int) -> date:
    """
    `base` décalée de `n` mois calendaires, le jour étant ramené au dernier jour du mois
    quand il n'existe pas (31 janvier + 1 mois = 28 ou 29 février).

    On raisonne en mois calendaires et non en tranches de 30 jours : un planning qui
    affiche « mars » doit tomber sur mars, pas glisser d'un jour et demi par mois.
    """
    total = base.month - 1 + n
    annee = base.year + total // 12
    mois = total % 12 + 1
    jour = min(base.day, calendar.monthrange(annee, mois)[1])
    return date(annee, mois, jour)


def libelle_mois(m: int) -> str:
    """Nom lisible d'un mois du planning. `m` négatif = mois de grossesse."""
    if m < 0:
        rang = 10 + m          # -9 → 1ᵉʳ mois de grossesse, -1 → 9ᵉ
        return f"{rang}{'ᵉʳ' if rang == 1 else 'ᵉ'} mois de grossesse"
    if m == 0:
        return "Naissance — 1ᵉʳ mois"
    if m == 1:
        return "1 mois"
    if m < 24:
        return f"{m} mois"
    annees, reste = divmod(m, 12)
    return f"{annees} ans" if reste == 0 else f"{annees} ans et {reste} mois"


def mois_depuis_date(cible: date, ancre: date) -> int:
    """
    Index de mois du planning contenant `cible` — l'inverse de `ajouter_mois`.

    Sert quand l'utilisateur saisit une DATE (un rendez-vous pris) : le mois n'a plus à
    être demandé, il se déduit. On part de l'écart en mois calendaires puis on corrige d'un
    cran, parce que le jour d'ancrage compte : avec un terme au 15, le 3 du mois suivant
    appartient encore à la fenêtre précédente.

    Le résultat est BORNÉ à la plage acceptée par le modèle : une date fantaisiste ne doit
    pas faire échouer l'enregistrement d'un rendez-vous par ailleurs valable.
    """
    m = (cible.year - ancre.year) * 12 + (cible.month - ancre.month)
    if cible < ajouter_mois(ancre, m):
        m -= 1
    elif cible >= ajouter_mois(ancre, m + 1):
        m += 1
    return max(-12, min(216, m))


def ancre_courante(date_terme: str | None = None) -> date | None:
    """
    Date d'ancrage effective : le paramètre s'il est fourni, sinon la configuration.

    Une date illisible en base ne doit jamais rendre le planning inaccessible — on la
    signale et on rend un planning sans dates.
    """
    brut = (date_terme or "").strip() or effective("parents_date_terme")
    if not brut:
        return None
    try:
        return date.fromisoformat(brut.strip()[:10])
    except ValueError:
        log.warning("Date de terme illisible — planning rendu sans dates", valeur=brut)
        return None


# Le terme est posé à 41 SA : c'est la convention française de la date présumée
# d'accouchement (9 mois de grossesse = 39 semaines de gestation = 41 semaines d'aménorrhée).
# C'est ce qui permet de dater au jour près un jalon exprimé en SA.
TERME_SA = 41


def date_prevue(j: Jalon, ancre: date | None) -> tuple[str | None, bool]:
    """
    Date à laquelle poser le jalon sur un calendrier, et si elle est **précise**.

    Trois qualités de date, et il faut les distinguer plutôt que de faire semblant :

    - le jalon porte une **date réelle** (rendez-vous pris) → c'est elle, sans discussion,
      et **même sans terme saisi** : elle ne se calcule pas, elle est connue ;
    - il porte des **semaines d'aménorrhée** → date au jour près
      (`terme - (41 - SA) semaines`). C'est le cas des examens et dépistages ;
    - sinon, on ne sait rien de plus fin que son mois → on le pose au **premier jour de sa
      fenêtre**, et on le signale comme approximatif. Prétendre le contraire ferait croire
      à un rendez-vous là où il n'y a qu'une période.
    """
    if j.date_reelle is not None:
        return j.date_reelle.isoformat(), True
    if not ancre:
        return None, False
    if j.sa is not None:
        return (ancre - timedelta(weeks=TERME_SA - j.sa)).isoformat(), True
    return ajouter_mois(ancre, j.mois).isoformat(), False


def serialiser_jalon(j: Jalon, ancre: date | None = None) -> dict:
    prevue, precise = date_prevue(j, ancre)
    return {
        "id": str(j.id), "dossier_id": str(j.dossier_id),
        "mois": j.mois, "sa": j.sa, "titre": j.titre, "detail": j.detail,
        "date_reelle": j.date_reelle.isoformat() if j.date_reelle else None,
        "date_fin": j.date_fin.isoformat() if j.date_fin else None,
        "heure_debut": j.heure_debut, "heure_fin": j.heure_fin,
        "categorie": j.categorie, "echeance": j.echeance, "url": j.url,
        "obligatoire": j.obligatoire, "position": j.position, "origine": j.origine,
        "fait": j.fait,
        "fait_le": j.fait_le.isoformat() if j.fait_le else None,
        "note_perso": j.note_perso,
        "concerne": j.concerne,
        # Pour la vue calendrier. `date_precise=False` = « quelque part dans ce mois ».
        "date_prevue": prevue,
        "date_precise": precise,
    }
