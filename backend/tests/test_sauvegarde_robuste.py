"""
Sauvegarde robuste aux redémarrages (28/11/2026) — `services/backup.py`.

Constat en prod : chaque déploiement tuait le pg_dump en cours et laissait un `.dump` tronqué
(2,2 Go sur 4,3), listé et compté dans la rétention comme une vraie sauvegarde ; et chaque
redémarrage du worker relançait un dump.

Critères d'acceptation :
  - un `.dump` n'existe QUE complet (écrit en `.dump.partial`, renommé au succès) ;
  - le reste d'un dump interrompu est retiré au dump suivant, jamais listé ni gardé ;
  - deux sauvegardes ne tournent pas en même temps ;
  - une sauvegarde récente reporte la suivante (pas de dump à chaque démarrage).
"""
import asyncio
import os
import sys

import pytest

from services import backup

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="verrou fcntl : Linux (conteneur) seulement")


@pytest.fixture
def dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(backup, "_conn", lambda: ("u", "p", "h", "5432", "d"))
    return tmp_path


class _FauxPgDump:
    """Remplace le sous-processus : écrit dans le fichier `-f`, puis réussit ou échoue."""

    def __init__(self, code: int, contenu: bytes = b"PGDMP" + b"x" * 100, attente: asyncio.Event | None = None):
        self.code, self.contenu, self.attente, self.cible = code, contenu, attente, None

    async def __call__(self, *args, **_kw):
        self.cible = args[args.index("-f") + 1]
        with open(self.cible, "wb") as f:
            f.write(self.contenu)
        faux = self

        class _Proc:
            returncode = faux.code

            async def communicate(self):
                if faux.attente is not None:
                    await faux.attente.wait()
                return b"", (b"" if faux.code == 0 else b"pg_dump: erreur")
        return _Proc()


async def test_un_dump_reussi_est_ecrit_en_partiel_puis_renomme(dossier, monkeypatch):
    faux = _FauxPgDump(0)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", faux)
    info = await backup.dump()
    assert faux.cible.endswith(backup.SUFFIXE_PARTIEL)           # pg_dump n'écrit jamais le .dump final
    assert [f.name for f in dossier.glob("*.dump")] == [info["fichier"]]
    assert not list(dossier.glob(f"*{backup.SUFFIXE_PARTIEL}"))
    assert [b["fichier"] for b in backup.liste()] == [info["fichier"]]


async def test_un_dump_rate_ne_laisse_rien(dossier, monkeypatch):
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _FauxPgDump(1))
    with pytest.raises(RuntimeError, match="pg_dump"):
        await backup.dump()
    assert [f.name for f in dossier.iterdir() if f.name != ".verrou"] == []


async def test_le_reste_d_un_dump_interrompu_n_est_ni_liste_ni_garde(dossier, monkeypatch):
    # Le conteneur a été arrêté en plein pg_dump : il reste un .partial tronqué.
    (dossier / f"matotheque-20261127-160747{backup.SUFFIXE_PARTIEL}").write_bytes(b"PGDMP tronque")
    assert backup.liste() == []                                   # jamais présenté comme une sauvegarde
    assert backup.prune(8) == 0
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _FauxPgDump(0))
    await backup.dump()                                           # le dump suivant fait le ménage
    assert not list(dossier.glob(f"*{backup.SUFFIXE_PARTIEL}"))
    assert len(list(dossier.glob("*.dump"))) == 1


async def test_deux_sauvegardes_ne_tournent_pas_en_meme_temps(dossier, monkeypatch):
    libere = asyncio.Event()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _FauxPgDump(0, attente=libere))
    premiere = asyncio.create_task(backup.dump())
    await asyncio.sleep(0.05)                                     # la première tient le verrou
    with pytest.raises(backup.SauvegardeEnCours):
        await backup.dump()
    # La seconde, refusée, n'a pas retiré le .partial de la première (toujours en cours).
    assert len(list(dossier.glob(f"*{backup.SUFFIXE_PARTIEL}"))) == 1
    libere.set()
    await premiere
    assert len(list(dossier.glob("*.dump"))) == 1


def test_une_sauvegarde_recente_reporte_la_suivante(dossier):
    assert backup.secondes_avant_prochaine(6) == 0                # aucune sauvegarde : due tout de suite
    f = dossier / "matotheque-20261128-071036.dump"
    f.write_bytes(b"PGDMP")
    maintenant = 1_000_000_000.0
    os.utime(f, (maintenant - 3600, maintenant - 3600))           # faite il y a 1 h
    assert backup.secondes_avant_prochaine(6, maintenant) == pytest.approx(5 * 3600)
    os.utime(f, (maintenant - 7 * 3600, maintenant - 7 * 3600))   # il y a 7 h : en retard → due
    assert backup.secondes_avant_prochaine(6, maintenant) == 0
    # Un reste de dump interrompu ne compte pas comme une sauvegarde faite.
    p = dossier / f"matotheque-20261128-100000{backup.SUFFIXE_PARTIEL}"
    p.write_bytes(b"x")
    os.utime(p, (maintenant, maintenant))
    assert backup.secondes_avant_prochaine(6, maintenant) == 0
    assert backup.secondes_avant_prochaine(0, maintenant) == 0    # auto désactivée : sans objet
