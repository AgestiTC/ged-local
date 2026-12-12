"""
Fixtures pytest partagées — DocFlow AI Backend
===============================================
Fournit une DB de test en mémoire (SQLite async) et des mocks
pour les services externes (Tika, Ollama).
"""

import asyncio
import os
import uuid as _uuid

# Tests HERMÉTIQUES vis-à-vis d'Ollama : sans cela, `ollama_url` vaut http://localhost:11434 et, sur un
# poste où un vrai Ollama tourne, les tests qui supposent « Ollama injoignable » recevaient la VRAIE liste
# de modèles (ex. « Le modèle « m » n'est pas installé » → 400). Port 9 local = refus immédiat. Imposé
# (pas setdefault) : une variable OLLAMA_URL du poste ne doit pas non plus fuir dans les tests.
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"
from unittest.mock import AsyncMock, MagicMock

import pgvector.sqlalchemy as _pgvec
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON, Text
from sqlalchemy.dialects import postgresql as _pg
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.types import CHAR, TypeDecorator

_PG_UUID = _pg.UUID  # le vrai type, gardé avant le remplacement ci-dessous


class _GUID(TypeDecorator):
    """UUID multi-dialecte pour les tests SQLite.

    Le type `postgresql.UUID` n'existe pas sous SQLite ; un simple `Text()` ne suffit
    pas car SQLite ne sait pas **binder** un objet `uuid.UUID` (« type 'UUID' is not
    supported »), or les modèles génèrent des UUID via `default=uuid.uuid4`. Ce
    décorateur stocke en `CHAR(36)` et convertit `uuid.UUID ↔ str` au bind/lecture,
    en rendant des `uuid.UUID` (comme le fait `UUID(as_uuid=True)` en production).
    """

    impl = CHAR(36)
    cache_ok = True

    def __init__(self, as_uuid: bool = True, **_kw):
        self.as_uuid = as_uuid
        super().__init__()

    def load_dialect_impl(self, dialect):
        # Tests sur un VRAI PostgreSQL (PG_TEST_DATABASE_URL) : le vrai type uuid, sinon les
        # fonctions et politiques SQL comparent du `character` à de l'uuid.
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value if isinstance(value, _uuid.UUID) else _uuid.UUID(str(value))
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if self.as_uuid and not isinstance(value, _uuid.UUID):
            return _uuid.UUID(str(value))
        return value


# Patch des types PostgreSQL → types SQLite-compatibles
# Doit être fait AVANT tout import de modèle SQLAlchemy
_pgvec.Vector = lambda dim=None: Text()   # pgvector → Text
_pgvec.HALFVEC = lambda dim=None: Text()  # demi-précision (colonnes d'embeddings) → Text
_pg.JSONB = JSON                          # type: ignore[assignment]
_pg.UUID = lambda as_uuid=True, **kw: _GUID(as_uuid=as_uuid)  # type: ignore[assignment]
_pg.ARRAY = lambda item_type, **kw: JSON()  # type: ignore[assignment]

# DB de test en mémoire — évite de toucher PostgreSQL
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Boucle asyncio partagée pour toute la session de tests."""
    policy = asyncio.get_event_loop_policy()
    loop = policy.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Moteur SQLite en mémoire pour les tests."""
    # SQLite n'a pas pgvector — on patch les types vector pour les tests
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        connect_args={"check_same_thread": False},
    )

    # Créer les tables (en mockant pgvector)
    from models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(test_engine):
    """Session de DB de test."""
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    async with session_factory() as session:
        yield session


@pytest.fixture(autouse=True)
def config_runtime_vierge():
    """
    Repart d'une configuration runtime vide à chaque test.

    Les surcharges de `runtime_config` vivent dans un dictionnaire de MODULE : un test qui
    règle la date du terme la laisse en place pour tous les suivants, et un test qui vérifie
    le comportement « sans terme » passe ou échoue selon son rang d'exécution. Le bug est
    invisible tant qu'on lance le fichier entier, et incompréhensible quand il sort.
    """
    from services import runtime_config

    sauvegarde = dict(runtime_config._overrides)
    drapeau = runtime_config._charge_reussi
    runtime_config._overrides.clear()
    # Les tests n'ont pas de vraie base : on pose « réglages chargés » (sinon le contrôle d'accès
    # répondrait 503 « Réglages indisponibles »). test_auth_protection.py le remet à faux pour tester la règle.
    runtime_config._charge_reussi = True
    yield
    runtime_config._overrides.clear()
    runtime_config._overrides.update(sauvegarde)
    runtime_config._charge_reussi = drapeau


@pytest.fixture(autouse=True)
def cache_session_coupe(monkeypatch):
    """
    Cache de session du contrôle d'accès (étape 16) COUPÉ par défaut : les tests modifient la base
    (blocage, rôle, session supprimée) et attendent l'effet à la requête suivante. Les tests du cache
    (test_cache_session.py) le rallument en posant `acces.TTL_SESSION_S`.
    """
    from services import acces
    monkeypatch.setattr(acces, "TTL_SESSION_S", 0.0)
    acces.vider_cache_sessions()
    yield
    acces.vider_cache_sessions()


@pytest.fixture(autouse=True)
def dns_public_simule(monkeypatch):
    """
    Aucune résolution DNS réelle dans les tests (100 % local) : tout NOM d'hôte « résout » vers une
    adresse publique de documentation. Un test du garde SSRF remplace `_resoudre` lui-même.
    """
    from services import destination_publique

    async def faux(hote, port):
        return {"93.184.216.34"}

    monkeypatch.setattr(destination_publique, "_resoudre", faux)
    monkeypatch.setattr(destination_publique, "_resoudre_sync", lambda hote, port: {"93.184.216.34"})


@pytest.fixture(autouse=True)
def prompts_systeme_d_origine():
    """
    Le cache des prompts modifiés (Paramètres › Prompts, A5) vit au niveau du MODULE : un test qui
    enregistre une version la laisserait servie aux suivants. On repart de l'origine du code.
    """
    from services import prompts

    prompts.vider_cache()
    yield
    prompts.vider_cache()


@pytest.fixture(autouse=True)
def archives_de_versions_temporaires(tmp_path, monkeypatch):
    """Les textes des versions remplacées (plan doc des applications, étape 2) vont dans un dossier
    temporaire : sinon tout test qui crée une version écrirait sous `storage/versions` du dépôt."""
    from config import get_settings
    monkeypatch.setattr(get_settings(), "storage_versions", str(tmp_path / "versions"))


@pytest.fixture
def mock_tika():
    """Mock du service Tika."""
    tika = MagicMock()

    # `extract_metadata` renvoie un dict NEUF à chaque appel (via side_effect). Le pipeline fait
    # `metadata.pop("X-TIKA:content")`, ce qui muterait un objet partagé : un 2ᵉ appel (mise à jour
    # de version) récupérerait alors un dict sans contenu → faux « texte vide ». En production Tika
    # renvoie un dict frais à chaque extraction ; on reproduit ce contrat ici.
    def _extract_metadata(*_a, **_k):
        return [{
            "X-TIKA:content": "Contenu test du document. Ceci est un texte d'exemple pour les tests.",
            "Content-Type": "application/pdf",
            "dc:title": "Document Test",
            "resourceName": "test.pdf",
        }]

    tika.extract_metadata = AsyncMock(side_effect=_extract_metadata)
    tika.extract_text = AsyncMock(return_value="Contenu test du document.")
    tika.check_health = AsyncMock(return_value=True)
    return tika


@pytest.fixture
def mock_ollama():
    """Mock du service Ollama."""
    ollama = MagicMock()
    ollama.generate = AsyncMock(return_value='''{
        "categorie": "rapport",
        "sous_categorie": "test",
        "tags": ["test", "unitaire", "docflow"],
        "resume": "Document de test pour les tests unitaires DocFlow AI.",
        "langue": "fr",
        "entites": {"personnes": [], "dates": [], "lieux": [], "organisations": []},
        "mots_cles": ["test", "docflow"],
        "niveau_confidentialite": "normal"
    }''')
    ollama.generate_stream = AsyncMock(return_value=iter(["Rapport ", "généré ", "avec succès."]))
    ollama.embed = AsyncMock(return_value=[0.1] * 10)  # Vecteur court pour les tests
    ollama.check_health = AsyncMock(return_value=True)
    return ollama


@pytest.fixture
def mock_embedding_service(mock_ollama):
    """Mock du service Embeddings."""
    from services.embedding_service import EmbeddingService
    service = EmbeddingService(mock_ollama)
    service.embed_document = AsyncMock(return_value=2)  # 2 chunks générés
    return service


@pytest_asyncio.fixture
async def test_app(db_session):
    """App FastAPI de test avec DB mockée."""
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(test_app):
    """Client HTTP de test."""
    async with AsyncClient(
        transport=ASGITransport(app=test_app),
        base_url="http://test",
    ) as c:
        yield c
