"""
Modules ouvrables ou fermables par personne — plan docs/plan-menus-par-personne.md, étape 1 (25/12/2026)
======================================================================================================
Donnée pure, sans dépendance : la liste des MODULES (une entrée du menu ouverte aux non-administrateurs,
décision D1) et, pour chacun, les préfixes d'API qui lui sont PROPRES. S'y ajoutent :

- `FOYER`    : routes réservées aux adultes (rôle enfant fermé) qui n'appartiennent à aucun menu — elles
               servent plusieurs pages (lecture à voix haute, comptes DAV, briefing, corbeille) ;
- `COMMUNES` : routes dont plusieurs modules ont besoin (documents, recherche, envoi, export…). Elles ne
               se ferment jamais avec un module (D4) : ce qu'elles montrent reste filtré par « Ce qu'elle voit ».

Toute route ouverte au rôle « utilisateur » appartient à UNE et une seule de ces cases : un test le vérifie
(tests/test_modules_acces.py), si bien qu'une route nouvelle oubliée fait échouer la CI.

Les identifiants des modules sont ceux des entrées de `frontend/src/components/layout/menuDefinition.ts`
(un test compare les deux listes). `FERME_AUX_ENFANTS` (services/acces.py) est DÉDUIT d'ici : modules
`adulte` + `FOYER` — une seule liste à tenir.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    id: str
    libelle: str
    theme: str
    #: Fermé au rôle « enfant » (décision D5 du plan accès par dossier).
    adulte: bool
    #: Préfixes d'API propres au module (« /* » final = tout ce qui est dessous).
    prefixes: tuple[str, ...]
    #: Types de notification qu'il produit : cachés de la cloche (et du mail d'alertes) quand il est fermé.
    notifications: tuple[str, ...] = ()


MODULES: tuple[Module, ...] = (
    Module("creer", "Créer", "Créer", False, (
        "/api/generate/*", "/api/projets", "/api/projets/*", "/api/templates", "/api/templates/*",
        "/api/prompts", "/api/prompts/*", "/api/consignes/*", "/api/rapports", "/api/rapports/*",
        "/api/musique", "/api/musique/*", "/api/video", "/api/video/*",
        "/api/journal-questions", "/api/journal-questions/*",
    )),
    # La GED vit des routes COMMUNES (documents, recherche) : la fermer cache la page, pas les documents (D4).
    Module("ged", "GED", "Documents", False, ("/api/presentations", "/api/presentations/*")),
    Module("scans", "Scans", "Documents", False, ("/api/scan/*",)),
    Module("regroupements", "Regroupements", "Documents", False, ("/api/regroupements", "/api/regroupements/*")),
    Module("liens", "Liens", "Documents", False, ("/api/links", "/api/links/*")),
    Module("mails", "Mails", "Communication", True, ("/api/mail/*",), ("mail_traitement_resume",)),
    # Les rappels vocaux se règlent depuis l'agenda.
    Module("agenda", "Agenda", "Communication", True, ("/api/agenda/*", "/api/rappels/*")),
    Module("taches", "Tâches", "Communication", True, ("/api/taches", "/api/taches/*"), ("taches_echeance",)),
    Module("contacts", "Contacts", "Communication", True, ("/api/contacts", "/api/contacts/*")),
    Module("dossiers", "Dossiers", "Personnel & foyer", True, (
        "/api/dossiers", "/api/dossiers/*", "/api/emploi-domicile/*", "/api/conges/*",
    ), ("jalons_echeance", "veille_nouveautes")),
    Module("wiki", "Wiki", "Intégrations", False, (
        "/api/wiki/*", "/api/bookstack/*", "/api/doc-applications", "/api/doc-applications/*",
    )),
    # Page Administration ouverte au rôle utilisateur : elle porte l'aide à la déclaration (v1.147.0).
    Module("admin", "Administration (aide à la déclaration)", "Administration", True, ("/api/fiscalite/*",),
           ("fiscalite_campagne",)),
)

#: Réservé aux adultes, sans menu propre : lecture à voix haute et diffusion (GED, Dossiers), comptes DAV
#: (agenda ET contacts), briefing (agenda, mails, tâches), corbeille (retire un document pour tout le monde).
FOYER: tuple[str, ...] = (
    "/api/maison/*", "/api/dav/*", "/api/assistant/briefing", "/api/assistant/briefing/*",
    "/api/corbeille", "/api/corbeille/*",
)

#: Partagées entre modules : jamais fermées avec un module (D4).
COMMUNES: tuple[str, ...] = (
    "/api/documents", "/api/documents/*", "/api/search", "/api/search/*",
    "/api/upload", "/api/upload/*", "/api/extract/*", "/api/export/*",
    "/api/jobs", "/api/jobs/*", "/api/notifications", "/api/notifications/*",
    "/api/apparence", "/api/apparence/*",
    "/api/auth/*",                 # ses propres clés d'accès et adresse de secours
    "/api/system/*",               # état de l'IA, destination LOCAL/GECO, préchauffage
    "/api/rag/*",                  # questions des applis locales (jeton à périmètre)
    # Questions à l'IA : depuis Créer ET depuis la GED (le briefing, lui, est dans FOYER).
    "/api/assistant/liste", "/api/assistant/pieces", "/api/assistant/question",
)

MODULES_PAR_ID: dict[str, Module] = {m.id: m for m in MODULES}

#: Le briefing lit l'agenda, les mails et les tâches : il est refusé dès que l'un des trois est fermé (D5).
BRIEFING: tuple[str, ...] = ("/api/assistant/briefing", "/api/assistant/briefing/*")
BRIEFING_EXIGE: tuple[str, ...] = ("mails", "agenda", "taches")

#: Rôles (mêmes valeurs que services/acces.py, sans l'importer : ce module reste sans dépendance).
_ADMIN, _ENFANT = "admin", "enfant"


def correspond(motif: str, chemin: str) -> bool:
    """Le modèle de route `chemin` tombe-t-il sous `motif` ? (« /* » final = la base et tout ce qui est dessous)."""
    if motif.endswith("/*"):
        base = motif[:-2]
        return chemin == base or chemin.startswith(base + "/")
    return motif == chemin


def modules_de(chemin: str) -> list[str]:
    """Identifiants des modules dont `chemin` relève (normalement un seul ; vide = commune, foyer ou admin)."""
    return [m.id for m in MODULES if any(correspond(p, chemin) for p in m.prefixes)]


def ferme_aux_enfants() -> tuple[str, ...]:
    """Préfixes refusés au rôle enfant : ceux des modules `adulte`, puis ceux du FOYER."""
    return tuple(p for m in MODULES if m.adulte for p in m.prefixes) + FOYER


# ─── Fermetures par personne (étape 2) ────────────────────────────────────────

def raison_indisponible(module: Module, role: str) -> str | None:
    """Pourquoi ce module ne se règle pas pour ce rôle (case grisée), ou None s'il se règle (D3 : plafond = le rôle)."""
    if role == _ADMIN:
        return "Un administrateur a toujours tous les menus."
    if role == _ENFANT and module.adulte:
        return "Déjà fermé par le rôle enfant."
    return None


def fermables(role: str) -> tuple[str, ...]:
    """Identifiants des modules qu'on peut fermer à une personne de ce rôle."""
    return tuple(m.id for m in MODULES if raison_indisponible(m, role) is None)


def module_ferme(chemin: str, fermes: frozenset[str]) -> str | None:
    """Le module fermé qui interdit `chemin` (modèle de route) à la personne, ou None. Les COMMUNES ne le sont jamais."""
    if not fermes:
        return None
    for mid in modules_de(chemin):
        if mid in fermes:
            return mid
    if any(correspond(m, chemin) for m in BRIEFING):
        return next((mid for mid in BRIEFING_EXIGE if mid in fermes), None)
    return None


def notifications_fermees(fermes: frozenset[str]) -> tuple[str, ...]:
    """Types de notification à ne plus montrer à la personne."""
    return tuple(t for m in MODULES if m.id in fermes for t in m.notifications)
