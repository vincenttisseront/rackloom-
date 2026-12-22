"""Modèles persistés. Rien n'est supprimé. Le journal est en ajout seul."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Personne(Base):
    __tablename__ = "personne"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    identifiant: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    nom_affiche: Mapped[str] = mapped_column(String(200), nullable=False)
    secret_hash: Mapped[str] = mapped_column(Text, nullable=False)
    etat: Mapped[str] = mapped_column(String(32), nullable=False, default="actif")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    roles: Mapped[list[RoleGlobal]] = relationship(back_populates="personne")
    roles_projet: Mapped[list[RoleProjet]] = relationship(back_populates="personne")


class RoleGlobal(Base):
    __tablename__ = "role_global"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    personne_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("personne.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    attribue_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    personne: Mapped[Personne] = relationship(back_populates="roles")


class RoleProjet(Base):
    """Rôle de projet. I01 ne l'attribue pas : aucun projet n'existe encore."""

    __tablename__ = "role_projet"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    personne_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("personne.id"), nullable=False
    )
    projet_nom: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    attribue_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    personne: Mapped[Personne] = relationship(back_populates="roles_projet")


class SessionAuth(Base):
    __tablename__ = "session_auth"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    jeton_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    csrf_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    personne_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("personne.id"), nullable=False
    )
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    derniere_activite: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    close_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JetonCsrfAnonyme(Base):
    __tablename__ = "jeton_csrf_anonyme"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    jeton_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consomme_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JournalEntree(Base):
    __tablename__ = "journal_entree"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    personne_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    personne_nom: Mapped[str] = mapped_column(String(200), nullable=False)
    action_libelle: Mapped[str] = mapped_column(String(200), nullable=False)
    objet_libelle: Mapped[str] = mapped_column(String(300), nullable=False)
    perimetre_libelle: Mapped[str] = mapped_column(String(120), nullable=False)
    niveau_preuve: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    projet_nom: Mapped[str | None] = mapped_column(String(200), nullable=True)


class ReglageAppliance(Base):
    __tablename__ = "reglage_appliance"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    demonstration_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SituationMembreFixture(Base):
    """Fixture de test I01. Aucune API produit n'écrit cette table. Aucun projet réel."""

    __tablename__ = "situation_membre_fixture"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    personne_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("personne.id"), nullable=False, unique=True
    )
    cas: Mapped[str] = mapped_column(String(32), nullable=False)
    action_suivante: Mapped[str | None] = mapped_column(String(300), nullable=True)
    autre_nom: Mapped[str | None] = mapped_column(String(200), nullable=True)
    autre_role_libelle: Mapped[str | None] = mapped_column(String(120), nullable=True)
    posee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
