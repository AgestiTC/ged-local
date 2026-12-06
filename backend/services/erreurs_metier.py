"""Exceptions métier — ce que la logique (services) lève, sans rien savoir de HTTP.

Un service ne lève jamais `HTTPException` (règle de `tests/test_architecture.py`) : il lève une
`ErreurMetier` dont le `statut` est le code HTTP à restituer. UN gestionnaire dans `main.py` la
traduit en réponse JSON `{"detail": ...}` — même corps, même code qu'avec `HTTPException`.

`ErreurMetier` n'hérite PAS d'`HTTPException` : un `except HTTPException` d'un routeur ne l'attrape
donc plus, il doit nommer `ErreurMetier` explicitement.
"""
from __future__ import annotations


class ErreurMetier(Exception):
    """Base : `statut` = code HTTP, `detail` = message français montré à l'utilisateur."""

    statut_defaut = 400

    def __init__(self, detail: str, statut: int | None = None, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.statut = statut if statut is not None else self.statut_defaut
        self.headers = headers

    @property
    def status_code(self) -> int:
        """Alias de `statut`, au nom que portent les erreurs HTTP (lecture par les appelants et les tests)."""
        return self.statut


class NonAuthentifie(ErreurMetier):
    statut_defaut = 401


class Interdit(ErreurMetier):
    statut_defaut = 403


class Introuvable(ErreurMetier):
    statut_defaut = 404


class Conflit(ErreurMetier):
    statut_defaut = 409


class TropVolumineux(ErreurMetier):
    statut_defaut = 413


class TropDeDemandes(ErreurMetier):
    statut_defaut = 429


class Invalide(ErreurMetier):
    statut_defaut = 422


class ServiceAmont(ErreurMetier):
    """Un service en amont (serveur IMAP, passerelle…) a échoué : 502."""

    statut_defaut = 502


class Indisponible(ErreurMetier):
    statut_defaut = 503
