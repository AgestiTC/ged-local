"""Résolution de la clé Fernet : SECRET_KEY_FILE > SECRET_KEY > storage/.secret.key (0600)."""
import os
import stat

import pytest
from cryptography.fernet import Fernet

from services import crypto


@pytest.fixture
def isole(tmp_path, monkeypatch):
    """Remet le module à zéro et pointe le repli fichier vers un dossier jetable."""
    monkeypatch.setattr(crypto, "_fernet", None)
    monkeypatch.setattr(crypto, "_cle_maitre", b"")
    monkeypatch.setattr(crypto, "_KEY_FILE", tmp_path / ".secret.key")
    monkeypatch.setattr(crypto.settings, "secret_key", None, raising=False)
    monkeypatch.setattr(crypto.settings, "secret_key_file", None, raising=False)
    return tmp_path


def _mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def test_sans_cle_genere_fichier_0600(isole):
    jeton = crypto.encrypt("secret")
    f = isole / ".secret.key"
    assert f.exists()
    if os.name != "nt":
        assert _mode(f) == 0o600
    assert crypto.decrypt(jeton) == "secret"


def test_fichier_existant_relu_et_rechmod(isole):
    cle = Fernet.generate_key().decode()
    f = isole / ".secret.key"
    f.write_text(cle)
    os.chmod(f, 0o644)
    jeton = crypto.encrypt("x")
    assert Fernet(cle.encode()).decrypt(jeton[len("enc::"):].encode()) == b"x"
    if os.name != "nt":
        assert _mode(f) == 0o600


def test_env_prioritaire_sur_fichier_de_repli(isole, monkeypatch):
    cle = Fernet.generate_key().decode()
    monkeypatch.setattr(crypto.settings, "secret_key", cle, raising=False)
    jeton = crypto.encrypt("x")
    assert Fernet(cle.encode()).decrypt(jeton[5:].encode()) == b"x"
    assert not (isole / ".secret.key").exists()


def test_secret_key_file_prioritaire_sur_env(isole, monkeypatch):
    cle_fichier = Fernet.generate_key().decode()
    cle_env = Fernet.generate_key().decode()
    sk = isole / "secret_key"
    sk.write_text(cle_fichier + "\n")
    monkeypatch.setattr(crypto.settings, "secret_key", cle_env, raising=False)
    monkeypatch.setattr(crypto.settings, "secret_key_file", str(sk), raising=False)
    jeton = crypto.encrypt("x")
    assert Fernet(cle_fichier.encode()).decrypt(jeton[5:].encode()) == b"x"


def test_secret_key_file_absent_erreur_franche(isole, monkeypatch):
    """Source configurée mais fichier absent : jamais de clé neuve en silence."""
    monkeypatch.setattr(crypto.settings, "secret_key_file", str(isole / "inexistant"), raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY_FILE"):
        crypto.encrypt("x")
    assert not (isole / ".secret.key").exists()


def test_secret_key_file_vide_erreur_franche(isole, monkeypatch):
    sk = isole / "vide"
    sk.write_text("  \n")
    monkeypatch.setattr(crypto.settings, "secret_key_file", str(sk), raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY_FILE"):
        crypto.encrypt("x")
    assert not (isole / ".secret.key").exists()


def test_secret_key_vide_erreur_franche(isole, monkeypatch):
    monkeypatch.setattr(crypto.settings, "secret_key", "  ", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        crypto.encrypt("x")
    assert not (isole / ".secret.key").exists()


def test_secret_key_file_valide_utilise(isole, monkeypatch):
    cle = Fernet.generate_key().decode()
    sk = isole / "ok"
    sk.write_text(cle + "\n")
    monkeypatch.setattr(crypto.settings, "secret_key_file", str(sk), raising=False)
    jeton = crypto.encrypt("x")
    assert Fernet(cle.encode()).decrypt(jeton[5:].encode()) == b"x"
    assert not (isole / ".secret.key").exists()


def _capter(monkeypatch):
    msgs = []
    monkeypatch.setattr(crypto.log, "warning", lambda *a, **k: msgs.append((a, k)))
    monkeypatch.setattr(crypto.log, "error", lambda *a, **k: msgs.append((a, k)))
    return msgs


def test_decrypt_cle_changee_leve_cle_changee_et_journalise_sans_valeur(isole, monkeypatch):
    jeton = crypto.encrypt("tres-secret")
    monkeypatch.setattr(crypto, "_fernet", Fernet(Fernet.generate_key()))
    msgs = _capter(monkeypatch)
    with pytest.raises(crypto.CleChangee):
        crypto.decrypt(jeton)
    assert msgs
    assert "tres-secret" not in repr(msgs) and jeton not in repr(msgs)


def test_decrypt_clair_sans_prefixe_avertit_et_rend_tel_quel(isole, monkeypatch):
    msgs = _capter(monkeypatch)
    assert crypto.decrypt("motdepasse-en-clair") == "motdepasse-en-clair"
    assert msgs
    assert "motdepasse-en-clair" not in repr(msgs)


def test_decrypt_vide_sans_avertissement(isole, monkeypatch):
    msgs = _capter(monkeypatch)
    assert crypto.decrypt("") == ""
    assert not msgs
