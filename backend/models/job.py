"""
Modèle Job — File d'attente des tâches asynchrones
====================================================
Gère l'ordre et le statut des tâches : extraction, enrichissement,
génération de rapports, calcul d'embeddings.

Évite le parallélisme LLM (Mixtral 26 GB = 1 tâche à la fois).
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from models.document import Base
from services.acces_base import personne_courante

if TYPE_CHECKING:
    from models.document import Document


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(
        String(30), nullable=False,
        comment="extraction | enrichissement | rapport | embedding"
    )
    statut: Mapped[str] = mapped_column(
        String(20), default="pending",
        comment="pending | running | completed | failed | cancelled"
    )
    progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0", comment="Progression 0-100")
    progress_message: Mapped[str | None] = mapped_column(Text, comment="Message de progression courant")
    # Annulation demandée : écrite par l'API, relue par le WORKER (processus séparé). Un simple
    # `set` en mémoire ne traversait pas la frontière de process → « Annuler » restait sans effet.
    annulation_demandee: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # « Continuer » (02/11/2026, docs/plan-file-ia-priorites.md) : la tâche part au prochain créneau
    # GPU libre, devant tout le reste. Ne coupe jamais une tâche en cours (préemption coopérative).
    priorite_forcee: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Nombre de fois où ce job a été repris (running→pending) après un crash. Au-delà d'un seuil,
    # on le déclare `failed` au lieu de le relancer indéfiniment (jobs fantômes).
    reprises: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Reprise différée (plan lots IA, étape 5) : un job de la chaîne IA dont l'appel échoue sur un
    # incident PASSAGER (délai dépassé, 504, passerelle indisponible) retourne en `pending` avec un
    # « pas avant » croissant, au lieu de `failed` + relance immédiate. `essais` = incidents déjà
    # subis (borné par `job_worker.ESSAIS_MAX`) ; `pas_avant` = heure avant laquelle le worker ne
    # le prend pas (NULL = tout de suite). Distinct de `reprises` (reprise après crash du worker).
    essais: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pas_avant: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL")
    )
    parametres: Mapped[dict | None] = mapped_column(JSONB, comment="Paramètres du job")
    resultat: Mapped[dict | None] = mapped_column(JSONB, comment="Résultat du job")
    erreur: Mapped[str | None] = mapped_column(Text)
    # À qui c'est (plan accès par dossier, étapes 4-5) : rempli seul à l'insertion ; NULL = administrateur.
    proprietaire_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), default=personne_courante, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relations
    document: Mapped["Document"] = relationship(back_populates="jobs")

    __table_args__ = (
        Index("idx_jobs_statut", "statut"),
        Index("idx_jobs_type", "type"),
        # Filtres réels : jobs d'un document (anti-double-clic, historique, échecs répétés) et
        # file du worker (pending triés par date). Aussi créés à chaud par database.py.
        Index("idx_jobs_doc_type_statut", "document_id", "type", "statut"),
        Index("idx_jobs_statut_type_created", "statut", "type", "created_at"),
    )
