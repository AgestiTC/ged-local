"""Envoyer un document sur la reMarkable (plan reMarkable, étape 8) — fausse tablette : un vrai serveur SSH local
dont les commandes passent dans un vrai `sh`, sur un dossier temporaire. Documents fictifs."""
import asyncio
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import fitz
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.document import Document
from models.job import Job
from models.remarkable import RemarkableAppareil
from services import classement_echecs, crypto
from services.job_worker import JobContext
from services.remarkable import envoi, tablette, xochitl

SH = shutil.which("sh")
besoin_de_sh = pytest.mark.skipif(not SH, reason="pas de `sh` ici")


def _pdf(chemin: Path, texte: str = "Bonjour", **options) -> Path:
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50, 50), texte)
        pdf.save(chemin, **options)
    return chemin


# ─── Fonctions pures ────────────────────────────────────────────────────────────────────────────────

def test_la_fiche_ecrite_est_relue_par_notre_propre_lecteur():
    uid = envoi.identifiant("a" * 64)
    assert xochitl.UUID_TABLETTE.match(uid) and uid == envoi.identifiant("a" * 64) != envoi.identifiant("a" * 64, 1)
    meta, content = envoi.fiche_tablette("Notice d'été\n.PDF", "pdf", datetime(2026, 12, 14, tzinfo=timezone.utc))
    (note,) = xochitl.lire_catalogue({f"{uid}.metadata": meta, f"{uid}.content": content})
    assert (note.nom, note.type, note.dossier, note.modifie.year) == ("Notice d'été", "pdf", "", 2026)
    assert envoi.nom_visible(".pdf") == "Document"


def test_les_documents_que_la_tablette_n_ouvrirait_pas_sont_refuses(tmp_path, monkeypatch):
    bon = _pdf(tmp_path / "bon.pdf")
    assert len(envoi.controler(bon, "pdf")) == 64
    protege = _pdf(tmp_path / "p.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    with pytest.raises(envoi.EnvoiRefuse, match="mot de passe"):
        envoi.controler(protege, "pdf")
    nul = tmp_path / "nul.pdf"
    nul.write_bytes(b"\0" * 500)
    for genre in ("pdf", "epub"):
        with pytest.raises(envoi.EnvoiRefuse, match="illisible"):
            envoi.controler(nul, genre)
    livre = tmp_path / "l.epub"
    with zipfile.ZipFile(livre, "w") as z:
        z.writestr("META-INF/container.xml", "<container/>")
    assert envoi.controler(livre, "epub")
    monkeypatch.setattr(envoi, "ENVOI_MAX", 10)
    with pytest.raises(envoi.EnvoiRefuse, match="trop gros"):
        envoi.controler(bon, "pdf")


# ─── Contre un vrai `sh` ────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def rm(tmp_path, monkeypatch):
    """(ouvrir(), dossier xochitl, commandes reçues)."""
    import asyncssh
    dossier, prep, outils = tmp_path / "xochitl", tmp_path / "envoi", tmp_path / "bin"
    dossier.mkdir()
    outils.mkdir()
    (outils / "systemctl").write_text('#!/bin/sh\necho "$@" >> "$(dirname "$0")/appels"\n', newline="\n")
    (outils / "systemctl").chmod(0o755)
    monkeypatch.setattr(tablette, "DOSSIER", dossier.as_posix())
    monkeypatch.setattr(tablette, "PREPARATION", prep.as_posix())
    monkeypatch.setattr(tablette, "RESERVE_OCTETS", 0)
    commandes: list[str] = []

    class Serveur(asyncssh.SSHServer):
        def begin_auth(self, username):
            return True

        def password_auth_supported(self):
            return True

        def validate_password(self, username, password):
            return password == "bon"

    async def traiter(proc):
        commandes.append(proc.command)
        entree = await proc.stdin.read()
        env = {**os.environ, "PATH": f"{outils}{os.pathsep}{Path(SH).parent}{os.pathsep}{os.environ['PATH']}"}
        p = await asyncio.create_subprocess_exec(SH, "-c", proc.command, env=env, stdin=asyncio.subprocess.PIPE,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        sortie, _ = await p.communicate(entree)
        proc.stdout.write(sortie)
        proc.exit(p.returncode)

    cle = asyncssh.generate_private_key("ssh-ed25519")
    srv = await asyncssh.create_server(Serveur, "127.0.0.1", 0, server_host_keys=[cle], process_factory=traiter, encoding=None)

    async def locale(adresse, port):
        return "127.0.0.1"

    monkeypatch.setattr(tablette, "adresse_locale", locale)
    port = srv.sockets[0].getsockname()[1]
    ouvrir = lambda: tablette.TabletteSSH("rm", port, "bon", cle.get_fingerprint())  # noqa: E731
    ouvrir.port, ouvrir.cle = port, cle.get_fingerprint()
    yield ouvrir, dossier, commandes
    srv.close()


def _contenu(dossier: Path) -> dict[str, bytes]:
    return {f.name: f.read_bytes() for f in dossier.iterdir()}


@besoin_de_sh
async def test_un_document_neuf_est_ajoute_sans_toucher_aux_autres(rm, tmp_path):
    ouvrir, dossier, commandes = rm
    (dossier / "autre.metadata").write_bytes(b"intact")
    fichier = _pdf(tmp_path / "a.pdf", "x" * 2000)
    async with ouvrir() as t:
        bilan = await envoi.envoyer(t, fichier, "Contrat $(reboot) 'été'.pdf", "pdf")
    assert bilan["statut"] == "ok" and bilan["recharge"] is True
    vu = _contenu(dossier)
    uid = next(n[:-4] for n in vu if n.endswith(".pdf"))
    assert set(vu) == {"autre.metadata", f"{uid}.pdf", f"{uid}.content", f"{uid}.metadata"}
    assert vu[f"{uid}.pdf"] == fichier.read_bytes() and vu["autre.metadata"] == b"intact"
    assert json.loads(vu[f"{uid}.metadata"])["visibleName"] == "Contrat $(reboot) 'été'"
    assert not any("reboot" in c for c in commandes), "le nom du document n'entre jamais dans une commande"
    assert not Path(tablette.PREPARATION).exists()
    appels = (tmp_path / "bin" / "appels").read_text().split("\n")
    assert appels[:2] == ["reset-failed xochitl", "restart xochitl"]


@besoin_de_sh
async def test_renvoyer_le_meme_document_ne_touche_pas_aux_annotations(rm, tmp_path):
    ouvrir, dossier, _ = rm
    fichier = _pdf(tmp_path / "a.pdf")
    appels = tmp_path / "bin" / "appels"
    async with ouvrir() as t:
        await envoi.envoyer(t, fichier, "a.pdf", "pdf")
        meta = next(dossier.glob("*.metadata"))
        # Jamais ouvert : rechargé (la liaison a pu se couper juste avant).
        assert (await envoi.envoyer(t, fichier, "a.pdf", "pdf"))["statut"] == "deja"
        assert appels.read_text().count("restart") == 2
        meta.write_text(json.dumps({**json.loads(meta.read_text()), "lastOpened": "1760000000000", "visibleName": "Mon nom"}))
        avant = _contenu(dossier)
        bilan = await envoi.envoyer(t, fichier, "a.pdf", "pdf")
        assert bilan["statut"] == "deja" and "Mon nom" in bilan["message"]
        assert _contenu(dossier) == avant and appels.read_text().count("restart") == 2
        # Mis à la corbeille sur la tablette : une copie neuve, sans toucher à l'ancienne.
        meta.write_text(json.dumps({**json.loads(meta.read_text()), "parent": "trash"}))
        assert (await envoi.envoyer(t, fichier, "a.pdf", "pdf"))["statut"] == "ok"
        assert len(list(dossier.glob("*.pdf"))) == 2 and "trash" in meta.read_text()


@besoin_de_sh
async def test_place_insuffisante_et_document_abime_n_ajoutent_rien(rm, tmp_path, monkeypatch):
    ouvrir, dossier, _ = rm
    fichier = _pdf(tmp_path / "a.pdf")
    async with ouvrir() as t:
        monkeypatch.setattr(tablette, "RESERVE_OCTETS", 10 ** 18)
        with pytest.raises(tablette.ErreurTablette, match="place"):
            await envoi.envoyer(t, fichier, "a.pdf", "pdf")
        monkeypatch.setattr(tablette, "RESERVE_OCTETS", 0)
        monkeypatch.setattr(tablette, "_sha256", lambda d: "0" * 64)
        with pytest.raises(tablette.ErreurTablette, match="mal arrivé"):
            await envoi.envoyer(t, fichier, "a.pdf", "pdf")
        for mauvais in ("../x", "x; reboot", envoi.identifiant("a") + "\n"):
            with pytest.raises(tablette.ErreurTablette, match="invalide"):
                await t.etat_document(mauvais)
    assert _contenu(dossier) == {}


# ─── Route et tâche ─────────────────────────────────────────────────────────────────────────────────

async def _document(db, chemin: Path, ext: str = "pdf") -> Document:
    d = Document(chemin=str(chemin), nom=chemin.name, extension=ext, hash_sha256="h" * 64, statut="enriched")
    db.add(d)
    await db.commit()
    return d


async def test_la_route_refuse_ce_qui_ne_peut_pas_partir(db_session, client, tmp_path):
    doc = await _document(db_session, _pdf(tmp_path / "a.pdf"))
    word = await _document(db_session, tmp_path / "b.docx", "docx")
    assert (await client.post("/api/remarkable/envoyer/nimporte")).status_code == 404
    assert (await client.post(f"/api/remarkable/envoyer/{word.id}")).status_code == 422
    assert (await client.post(f"/api/remarkable/envoyer/{doc.id}")).status_code == 409   # aucune tablette
    a = RemarkableAppareil(adresse="192.168.42.50", secret_chiffre=crypto.encrypt("bon"))
    db_session.add(a)
    await db_session.commit()
    assert (await client.post(f"/api/remarkable/envoyer/{doc.id}")).status_code == 409   # clé jamais vue
    a.cle_hote = "SHA256:x"
    await db_session.commit()
    assert (await client.post(f"/api/remarkable/envoyer/{doc.id}")).status_code == 202
    assert (await client.post(f"/api/remarkable/envoyer/{doc.id}")).status_code == 409   # déjà en cours
    (job,) = (await db_session.execute(select(Job))).scalars().all()
    assert job.type == envoi.TYPE and job.parametres["cible"] == "a.pdf"


@besoin_de_sh
async def test_la_tache_envoie_ou_dit_pourquoi(rm, test_engine, db_session, tmp_path, monkeypatch):
    ouvrir, dossier, _ = rm
    monkeypatch.setattr(envoi, "AsyncSessionLocal", async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False))
    doc = await _document(db_session, _pdf(tmp_path / "a.pdf"))
    app = RemarkableAppareil(adresse="rm", port=ouvrir.port, secret_chiffre=crypto.encrypt("bon"), cle_hote=ouvrir.cle)
    db_session.add(app)
    await db_session.commit()
    ctx = JobContext("00000000-0000-0000-0000-000000000000", envoi.TYPE, {"document_id": str(doc.id)}, None)

    async def muet(*a, **k):
        return None

    monkeypatch.setattr(ctx, "report", muet)
    assert (await envoi.handler_envoi(ctx))["statut"] == "ok"
    assert len(list(dossier.glob("*.pdf"))) == 1
    app.cle_hote = "SHA256:autre"
    await db_session.commit()
    with pytest.raises(classement_echecs.EchecAttendu, match="n'est pas la tablette connue"):
        await envoi.handler_envoi(ctx)
    (tmp_path / "a.pdf").unlink()
    with pytest.raises(classement_echecs.EchecAttendu, match="introuvable"):
        await envoi.handler_envoi(ctx)
