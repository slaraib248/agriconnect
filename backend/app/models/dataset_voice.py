"""Dataset import provenance, staging/quarantine, model registry, Test Lab, and 22-language voice models."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DatasetSource(Base):
    """Provenance and quality metadata for imported or seeded market datasets."""

    __tablename__ = "dataset_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # kaggle|upload|url|data_gov_in|seed
    url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    licence: Mapped[str] = mapped_column(String(120), nullable=False, default="Unknown / Open Demo")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="staged", index=True)
    column_mapping_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    profile_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    uploaded_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class DatasetStagingRow(Base):
    """Staged and normalized dataset rows awaiting admin approval."""

    __tablename__ = "dataset_staging_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("dataset_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    normalized_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DatasetQuarantineRow(Base):
    """Rejected rows from dataset validation with human-readable reasons."""

    __tablename__ = "dataset_quarantine_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("dataset_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)


class ModelRegistry(Base):
    """Retrained price-forecasting model versions, evaluation metrics, and promotion status."""

    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dataset_sources.id", ondelete="SET NULL"), nullable=True)
    baseline_mae: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_mae: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_rmse: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_mape: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_promoted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="evaluated")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TestLabRun(Base):
    """Automated Test Lab execution history across data, model, API, AI, and voice suites."""

    __tablename__ = "test_lab_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    triggered_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="all", index=True)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    results_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class LanguageCapability(Base):
    """Registry of all 22 scheduled Indian languages + English and their tested audio tiers."""

    __tablename__ = "language_capabilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    native_name: Mapped[str] = mapped_column(String(80), nullable=False)
    speech_locale: Mapped[str] = mapped_column(String(20), nullable=False)
    stt_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="browser")
    tts_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="browser")
    translation_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="glossary_llm")
    tier: Mapped[str] = mapped_column(String(20), nullable=False, default="text_only")  # production|beta|text_only
    last_tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AgriGlossary(Base):
    """Multilingual agricultural terms across Indian languages for voice & agent grounding."""

    __tablename__ = "agri_glossary"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    term_key: Mapped[str] = mapped_column(String(60), nullable=False)
    canonical_en: Mapped[str] = mapped_column(String(80), nullable=False)
    localized_term: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="crop")

    __table_args__ = (Index("ix_glossary_lang_key", "language_code", "term_key"),)


class VoiceAudioCache(Base):
    """Cached synthesized TTS audio metadata (never stores user voice recordings unless opted in)."""

    __tablename__ = "voice_audio_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
