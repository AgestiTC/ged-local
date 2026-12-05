"""
Calculs d'un contrat d'emploi à domicile — plan cohérence-structure, étape 11, lot E
===================================================================================
Mensualisation, frais et alertes d'après les champs saisis (`calculer`), barème des Paramètres
(`bareme`) et décimaux tolérants, déplacés de `routers/emploi_domicile_contrats.py` : le journal ne
dépend plus d'un autre routeur. `bareme` lit `runtime_config` ; `db` est gardé pour compatibilité.
"""
from decimal import Decimal, InvalidOperation

from sqlalchemy.ext.asyncio import AsyncSession

from services import runtime_config
from services.emploi_domicile import calcul


def dec(valeur, defaut: Decimal | None = None) -> Decimal | None:
    """Décimal tolérant : « 4,20 » comme « 4.20 ». Un champ vide vaut `defaut`, pas zéro."""
    if valeur is None or str(valeur).strip() == "":
        return defaut
    try:
        return Decimal(str(valeur).strip().replace(",", ".").replace(" ", ""))
    except (InvalidOperation, ValueError):
        return defaut


def entier(valeur, defaut: int = 0) -> int:
    d = dec(valeur)
    return int(d) if d is not None else defaut


async def bareme(db: AsyncSession) -> dict:
    """Le barème saisi dans les Paramètres. Absent = contrôles désactivés, pas contrôles OK."""
    # Lu via runtime_config : les 3 clés y sont déclarées (sinon l'enregistrement les ignorait).
    return {
        "smic_horaire": dec(runtime_config.effective("bareme_smic_horaire")),
        "minimum_garanti": dec(runtime_config.effective("bareme_minimum_garanti")),
        "verifie_le": runtime_config.effective("bareme_verifie_le") or None,
    }


def calculer(champs: dict, bareme: dict) -> tuple:
    """
    Mensualisation, frais et alertes à partir des champs saisis.

    Un champ manquant ne fait pas échouer l'écran : on rend `None` pour le calcul concerné
    et une alerte qui dit **ce qui manque**. Un formulaire qui refuse de s'afficher tant
    qu'il n'est pas complet ne se remplit jamais.
    """
    taux = dec(champs.get("taux_horaire"))
    heures = dec(champs.get("heures_semaine"))
    annee_complete = bool(champs.get("annee_complete", True))
    semaines = entier(champs.get("semaines"), 0)
    majoration = dec(champs.get("majoration_pct"))
    alertes: list[calcul.Alerte] = []

    mensualisation = None
    if taux and heures:
        try:
            mensualisation = calcul.mensualiser(
                taux_horaire=taux, heures_semaine=heures, annee_complete=annee_complete,
                semaines=semaines or None,
                majoration=(majoration / 100) if majoration is not None else None,
            )
        except ValueError as e:
            alertes.append(calcul.Alerte(cle="calcul", message=str(e), bloquant=True))
    else:
        alertes.append(calcul.Alerte(
            cle="incomplet",
            message="Renseignez le taux horaire et la durée hebdomadaire pour obtenir le "
                    "salaire mensualisé.",
        ))

    frais = None
    if mensualisation is not None:
        frais = calcul.estimer_frais(
            jours_semaine=entier(champs.get("jours_semaine"), 0),
            semaines=mensualisation.semaines,
            entretien_jour=dec(champs.get("entretien_jour")),
            repas_jour=dec(champs.get("repas_jour")),
            km_semaine=dec(champs.get("km_semaine")),
            tarif_km=dec(champs.get("tarif_km")),
        )

    if taux:
        alertes += calcul.controler(
            taux_horaire=taux,
            heures_jour=dec(champs.get("heures_jour")),
            entretien_jour=dec(champs.get("entretien_jour")),
            smic_horaire=bareme["smic_horaire"],
            minimum_garanti=bareme["minimum_garanti"],
        )

    return mensualisation, frais, alertes
