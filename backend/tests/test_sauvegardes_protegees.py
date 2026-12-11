"""
Sauvegardes chiffrées et suppression protégée (ROADMAP « Sauvegarde », points 1 et 2 — 09/12/2026).

Critères d'acceptation :
  - une sauvegarde chiffrée se relit avec la phrase, et SEULEMENT avec elle ;
  - un fichier tronqué ou retouché est refusé (jamais restauré à moitié) ;
  - le worker chiffre sans connaître la phrase (clé publique seule), le clair ne touche pas le disque ;
  - changer la phrase garde les anciennes sauvegardes lisibles (avec l'ancienne phrase) ;
  - supprimer une sauvegarde exige la phrase ; couper le chiffrement aussi ;
  - ni la phrase ni les clés ne sortent par /system/config.
"""
import asyncio
import io

import pytest

from outils import dechiffrer_sauvegarde
from services import backup, backup_chiffrement as bc, runtime_config

PHRASE = "cheval correct batterie agrafe"


@pytest.fixture(scope="module")
def cles():
    return bc.generer_cles(PHRASE)


def _chiffrer(cles, donnees: bytes) -> bytes:
    sortie = io.BytesIO()
    c = bc.Chiffreur(cles[0], cles[1], sortie)
    c.ecrire(donnees)
    c.terminer()
    return sortie.getvalue()


def _relire(blob: bytes, phrase: str = PHRASE) -> bytes:
    sortie = io.BytesIO()
    bc.dechiffrer(io.BytesIO(blob), sortie, phrase)
    return sortie.getvalue()


# ─── Format ──────────────────────────────────────────────────────────────────

def test_aller_retour_sur_plusieurs_blocs(cles, monkeypatch):
    monkeypatch.setattr(bc, "TAILLE_BLOC", 1000)
    donnees = bytes(range(256)) * 50                     # 12 800 octets = 13 blocs
    blob = _chiffrer(cles, donnees)
    assert donnees not in blob and b"PGDMP" not in blob
    assert _relire(blob) == donnees


def test_un_dump_vide_se_relit(cles):
    assert _relire(_chiffrer(cles, b"")) == b""


def test_mauvaise_phrase_refusee(cles):
    with pytest.raises(bc.PhraseIncorrecte):
        _relire(_chiffrer(cles, b"PGDMP secret"), "pas la bonne phrase")


def test_un_fichier_tronque_est_refuse(cles, monkeypatch):
    monkeypatch.setattr(bc, "TAILLE_BLOC", 100)
    blob = _chiffrer(cles, b"x" * 1000)
    # Coupé pile entre deux blocs : chaque bloc restant est valide, seul le bloc FINAL manque.
    fin = len(blob) - (1 + 4 + 0 + 16)                   # dernier bloc (vide) retiré
    with pytest.raises(bc.SauvegardeIllisible, match="tronquée"):
        _relire(blob[:fin])


def test_un_octet_retouche_est_refuse(cles):
    blob = bytearray(_chiffrer(cles, b"PGDMP " * 100))
    blob[-20] ^= 0x01
    with pytest.raises(bc.SauvegardeIllisible):
        _relire(bytes(blob))


def test_un_dump_ordinaire_n_est_pas_pris_pour_chiffre(tmp_path, cles):
    clair, chiffre = tmp_path / "a.dump", tmp_path / "b.dump"
    clair.write_bytes(b"PGDMP...")
    chiffre.write_bytes(_chiffrer(cles, b"PGDMP"))
    assert not bc.est_chiffree(clair) and bc.est_chiffree(chiffre)
    with pytest.raises(bc.SauvegardeIllisible):
        _relire(b"PGDMP...")


def test_changer_la_phrase_garde_les_anciennes_sauvegardes(cles):
    ancien = _chiffrer(cles, b"avant")
    nouvelle_privee = bc.changer_phrase(cles[1], PHRASE, "une toute nouvelle phrase")
    recent = _chiffrer((cles[0], nouvelle_privee), b"apres")
    assert _relire(ancien) == b"avant"                   # l'ancienne enveloppe voyage avec le fichier
    assert _relire(recent, "une toute nouvelle phrase") == b"apres"
    with pytest.raises(bc.PhraseIncorrecte):
        bc.changer_phrase(cles[1], "mauvaise ancienne", "une toute nouvelle phrase")


def test_phrase_trop_courte():
    with pytest.raises(ValueError):
        bc.generer_cles("court")


# ─── Sauvegarde par le worker (pg_dump simulé) ───────────────────────────────

class _FauxFlux:
    def __init__(self, donnees: bytes):
        self._b = io.BytesIO(donnees)

    async def read(self, n: int = -1) -> bytes:
        await asyncio.sleep(0)
        return self._b.read() if n < 0 else self._b.read(n)


class _FauxPgDumpFlux:
    """pg_dump sur la sortie standard (pas de -f) : ce qu'on écrirait chiffré."""

    def __init__(self, contenu: bytes, code: int = 0):
        self.contenu, self.code, self.args = contenu, code, None

    async def __call__(self, *args, **_kw):
        self.args = args
        faux = self

        class _Proc:
            returncode = None
            stdout = _FauxFlux(faux.contenu)
            stderr = _FauxFlux(b"" if faux.code == 0 else b"pg_dump: erreur")

            async def wait(self):
                self.returncode = faux.code
                return faux.code

            async def communicate(self):
                self.returncode = faux.code
                return faux.contenu, b""

            def kill(self):
                pass
        return _Proc()


@pytest.fixture
def dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(backup, "_conn", lambda: ("u", "p", "h", "5432", "d"))
    return tmp_path


def _activer(cles):
    runtime_config._overrides.update({"backup_chiffre": "true", "backup_cle_publique": cles[0],
                                      "backup_cle_privee": cles[1]})


async def test_le_worker_chiffre_sans_la_phrase(dossier, cles, monkeypatch):
    _activer(cles)
    faux = _FauxPgDumpFlux(b"PGDMP contenu de la base " * 1000)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", faux)
    info = await backup.dump()
    assert "-f" not in faux.args                         # le clair ne passe JAMAIS par le disque
    assert info["chiffree"] and info["fichier"].endswith("-chiffree.dump")
    fichier = dossier / info["fichier"]
    assert b"PGDMP" not in fichier.read_bytes()
    assert _relire(fichier.read_bytes()) == faux.contenu
    assert [b["chiffree"] for b in backup.liste()] == [True]


async def test_un_dump_chiffre_rate_ne_laisse_rien(dossier, cles, monkeypatch):
    _activer(cles)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _FauxPgDumpFlux(b"PGDMP", code=1))
    with pytest.raises(RuntimeError, match="pg_dump"):
        await backup.dump()
    assert [f.name for f in dossier.iterdir() if f.name != ".verrou"] == []


def test_sans_chiffrement_actif_rien_ne_change(cles):
    runtime_config._overrides.update({"backup_cle_publique": cles[0], "backup_cle_privee": cles[1]})
    assert backup.cles_chiffrement() is None             # phrase définie, chiffrement pas activé
    assert "-f" in backup.arguments_pg_dump("h", "1", "u", "d", "/x.dump")


def test_l_outil_dechiffre_vers_un_fichier(tmp_path, cles, monkeypatch):
    source, cible = tmp_path / "s-chiffree.dump", tmp_path / "clair.dump"
    source.write_bytes(_chiffrer(cles, b"PGDMP restaurable"))
    monkeypatch.setattr(dechiffrer_sauvegarde.getpass, "getpass", lambda _invite: "mauvaise phrase !!")
    assert dechiffrer_sauvegarde.main([str(source), "-o", str(cible)]) == 1
    assert not cible.exists() and not list(tmp_path.glob("*.partial"))
    monkeypatch.setattr(dechiffrer_sauvegarde.getpass, "getpass", lambda _invite: PHRASE)
    assert dechiffrer_sauvegarde.main([str(source), "-o", str(cible)]) == 0
    assert cible.read_bytes() == b"PGDMP restaurable"
    assert dechiffrer_sauvegarde.main([str(source), "-o", str(cible)]) == 2   # n'écrase jamais


# ─── API ─────────────────────────────────────────────────────────────────────

async def test_definir_puis_changer_la_phrase(client, monkeypatch, cles):
    monkeypatch.setattr(bc, "generer_cles", lambda phrase: cles)
    r = await client.get("/api/system/backup-protection")
    assert r.json()["phrase_definie"] is False
    assert (await client.post("/api/system/backup-protection", json={"phrase": "court"})).status_code == 422
    assert (await client.post("/api/system/backup-protection", json={"phrase": PHRASE})).status_code == 200
    assert (await client.get("/api/system/backup-protection")).json()["phrase_definie"] is True
    # Redéfinir sans l'ancienne phrase : refusé (sinon n'importe qui la remplace).
    r = await client.post("/api/system/backup-protection", json={"phrase": "une autre phrase longue"})
    assert r.status_code == 403
    r = await client.post("/api/system/backup-protection",
                          json={"phrase": "une autre phrase longue", "ancienne": PHRASE})
    assert r.status_code == 200
    assert runtime_config.effective("backup_cle_publique") == cles[0]        # même paire de clés
    assert bc.verifier_phrase(runtime_config.effective("backup_cle_privee"), "une autre phrase longue")


async def test_activer_et_couper_le_chiffrement(client, cles):
    r = await client.post("/api/system/backup-protection/chiffrement", json={"actif": True})
    assert r.status_code == 409                          # pas de phrase : rien à chiffrer avec
    runtime_config._overrides.update({"backup_cle_publique": cles[0], "backup_cle_privee": cles[1]})
    assert (await client.post("/api/system/backup-protection/chiffrement", json={"actif": True})).status_code == 200
    assert backup.cles_chiffrement() is not None
    r = await client.post("/api/system/backup-protection/chiffrement", json={"actif": False, "phrase": "non non non non"})
    assert r.status_code == 403 and backup.cles_chiffrement() is not None
    r = await client.post("/api/system/backup-protection/chiffrement", json={"actif": False, "phrase": PHRASE})
    assert r.status_code == 200 and backup.cles_chiffrement() is None


async def test_supprimer_exige_la_phrase(client, dossier, cles):
    (dossier / "matotheque-20261209-010000.dump").write_bytes(b"PGDMP")
    url = "/api/system/backups/matotheque-20261209-010000.dump/supprimer"
    assert (await client.post(url, json={"phrase": PHRASE})).status_code == 409   # phrase pas définie
    runtime_config._overrides.update({"backup_cle_publique": cles[0], "backup_cle_privee": cles[1]})
    assert (await client.post(url, json={"phrase": "pas la bonne du tout"})).status_code == 403
    assert (dossier / "matotheque-20261209-010000.dump").exists()
    assert (await client.post(url, json={"phrase": PHRASE})).status_code == 200
    assert not (dossier / "matotheque-20261209-010000.dump").exists()
    assert (await client.post(url, json={"phrase": PHRASE})).status_code == 404
    r = await client.post("/api/system/backups/..%2Fconfig.dump/supprimer", json={"phrase": PHRASE})
    assert r.status_code in (400, 404)
    assert (await client.post("/api/system/backups/x.txt/supprimer", json={"phrase": PHRASE})).status_code == 400


async def test_les_cles_ne_sortent_pas_par_la_config(client, cles):
    runtime_config._overrides.update({"backup_cle_publique": cles[0], "backup_cle_privee": cles[1],
                                      "backup_chiffre": "true"})
    corps = (await client.get("/api/system/config")).text
    assert "backup_cle_privee" not in corps and "PRIVATE KEY" not in corps
    assert "backup_chiffre" not in corps
    r = await client.put("/api/system/config", json={"backup_cle_publique": "-----BEGIN PUBLIC KEY----- piégée"})
    assert runtime_config.effective("backup_cle_publique") == cles[0]
    assert r.status_code in (200, 422)
