"""
Banc RAG applis — préparation de la pile jetable (plan docs/plan-rag-applis.md, étape 4).
======================================================================================
Lancé DANS l'image du backend (code de la branche monté, DATABASE_URL de la pile) : écrit en base ce qu'un
administrateur ferait dans l'interface, sans SSO : active l'authentification, crée une source SMB fictive,
trois documents (deux dans le partage `docker`, un dans `homes/tom`) et trois jetons de lecture :
  A  périmètre = partage docker            B  périmètre = partage homes/tom (personnel, coché exprès)
  C  sans périmètre (refus attendu)
Imprime les jetons en clair, une ligne `NOM=valeur` chacun, pour `lancer.sh`. Données 100 % fictives.
"""
import asyncio
import uuid

from sqlalchemy import text

from database import AsyncSessionLocal
from models.auth import JetonApi, JetonPerimetre
from models.config import Config
from models.source import Source
from services import jetons_api

SRC = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000001")
DOCS = [
    ("smb://nas-banc/docker/matotheque/compose.yml", "compose.yml", "yml",
     "services: backend: image docflow-backend ports 8008:8000 ; frontend ports 3003:80. Le service backend publie le port 8008."),
    ("smb://nas-banc/docker/foulee/README.md", "README.md", "md",
     "Foulée tourne sur le LXC docker. Le backend de Foulée écoute sur le port 8010."),
    ("smb://nas-banc/homes/tom/paie-novembre.txt", "paie-novembre.txt", "txt",
     "Bulletin de paie fictif de novembre : salaire net 1234 euros, port 8008 mentionné pour le banc."),
]


async def main() -> None:
    async with AsyncSessionLocal() as db:
        for cle, valeur in (("auth_active", "true"), ("oidc_issuer", "https://sso.banc.invalid/webman/sso"),
                            ("oidc_client_id", "banc"), ("oidc_redirect_uri", "https://ged.banc.invalid/api/auth/callback")):
            await db.merge(Config(cle=cle, valeur=valeur))
        db.add(Source(id=SRC, libelle="NAS banc", type="smb", hote="nas-banc", chemin_base=None, actif=True))
        for chemin, nom, ext, texte in DOCS:
            await db.execute(text(
                "INSERT INTO documents (id, chemin, nom, extension, hash_sha256, texte_extrait, statut, source) "
                "VALUES (gen_random_uuid(), :chemin, :nom, :ext, :h, :texte, 'enriched', 'upload')"),
                {"chemin": chemin, "nom": nom, "ext": ext, "h": uuid.uuid4().hex, "texte": texte})
        clairs = {}
        for nom, perimetre in (("A-docker", f"{SRC}:docker"), ("B-homes", f"{SRC}:homes/tom"), ("C-vide", None)):
            clair = jetons_api.nouveau_jeton()
            j = JetonApi(nom=nom, empreinte=jetons_api.empreinte(clair), role="utilisateur", portee="lecture")
            db.add(j)
            await db.flush()
            if perimetre:
                db.add(JetonPerimetre(jeton_id=j.id, type="partage", valeur=perimetre, cree_par="banc"))
            clairs[nom] = clair
        await db.commit()
    for nom, clair in clairs.items():
        print(f"JETON_{nom.split('-')[0]}={clair}")


if __name__ == "__main__":
    asyncio.run(main())
