"""AI Intelligence Engine: provider selection, caching, and graceful fallback."""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import AIAnalysisResult, AIContext, BaseAIProvider
from app.ai.deterministic import DeterministicFallbackProvider
from app.ai.ollama_provider import OllamaProvider, OpenAICompatibleProvider
from app.connectors.base import NormalizedEvent
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.intelligence import AIAssessment

logger = get_logger(__name__)


def get_primary_ai_provider() -> BaseAIProvider:
    settings = get_settings()
    if settings.ai_provider == "ollama":
        return OllamaProvider()
    if settings.ai_provider == "openai_compatible":
        return OpenAICompatibleProvider()
    return DeterministicFallbackProvider()


class IntelligenceEngine:
    """Coordinates AI enrichment with caching and deterministic fallback."""

    def __init__(
        self,
        primary_provider: BaseAIProvider | None = None,
        fallback_provider: BaseAIProvider | None = None,
    ) -> None:
        self.primary_provider = primary_provider or get_primary_ai_provider()
        self.fallback_provider = fallback_provider or DeterministicFallbackProvider()

    async def assess_event(
        self,
        db: AsyncSession,
        *,
        event_id: int,
        content_hash: str,
        normalized: NormalizedEvent,
        context: AIContext,
    ) -> tuple[AIAnalysisResult, str, str]:
        """Return (AIAnalysisResult, processing_mode, provider_name)."""
        settings = get_settings()
        prompt_ver = settings.ai_prompt_version

        # 1. Check cache for identical content_hash + model + prompt_version
        cached_stmt = (
            select(AIAssessment)
            .where(
                AIAssessment.content_hash == content_hash,
                AIAssessment.prompt_version == prompt_ver,
                AIAssessment.processing_mode == "ai",
            )
            .order_by(AIAssessment.id.desc())
            .limit(1)
        )
        cached = (await db.execute(cached_stmt)).scalar_one_or_none()
        if cached and cached.structured_output:
            try:
                result = AIAnalysisResult.model_validate(cached.structured_output)
                return result, "ai", cached.provider_name
            except Exception:
                pass

        # 2. Deterministic pre-filter: avoid expensive LLM calls for low-signal general updates
        det_t0 = time.monotonic()
        det_result = await self.fallback_provider.analyze_event(normalized, context)
        det_latency_ms = int((time.monotonic() - det_t0) * 1000)

        # 3. Try primary AI provider for high-signal items if not already deterministic
        if (
            self.primary_provider.provider_name != "deterministic"
            and det_result.relevance_score >= 0.55
        ):
            t0 = time.monotonic()
            try:
                if await self.primary_provider.is_available():
                    result = await self.primary_provider.analyze_event(normalized, context)
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    db.add(
                        AIAssessment(
                            event_id=event_id,
                            content_hash=content_hash,
                            provider_name=self.primary_provider.provider_name,
                            model_name=self.primary_provider.model_name,
                            prompt_version=prompt_ver,
                            processing_mode="ai",
                            latency_ms=latency_ms,
                            structured_output=result.model_dump(mode="json"),
                        )
                    )
                    return result, "ai", self.primary_provider.provider_name
            except Exception as exc:
                logger.warning(f"Primary AI provider failed, falling back to deterministic: {exc}")
                db.add(
                    AIAssessment(
                        event_id=event_id,
                        content_hash=content_hash,
                        provider_name=self.primary_provider.provider_name,
                        model_name=self.primary_provider.model_name,
                        prompt_version=prompt_ver,
                        processing_mode="pending_ai",
                        error_message=str(exc)[:500],
                        structured_output={},
                    )
                )

        # 4. Deterministic fallback (always succeeds)
        db.add(
            AIAssessment(
                event_id=event_id,
                content_hash=content_hash,
                provider_name=self.fallback_provider.provider_name,
                model_name=self.fallback_provider.model_name,
                prompt_version=prompt_ver,
                processing_mode="deterministic",
                latency_ms=det_latency_ms,
                structured_output=det_result.model_dump(mode="json"),
            )
        )
        return det_result, "deterministic", self.fallback_provider.provider_name
