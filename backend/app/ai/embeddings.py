"""Semantic embedding helper (Ollama /api/embeddings with deterministic hashing fallback)."""

import hashlib
import math
import re

import httpx

from app.core.config import get_settings

DIM = 64


def _deterministic_vector(text: str, dim: int = DIM) -> list[float]:
    """Deterministic feature-hashed token vector when embedding LLM is unavailable."""
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_+#.-]{2,}", (text or "").lower())
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity in [-1.0, 1.0] between two vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return round(dot / (na * nb), 4)


async def compute_embedding(text: str, *, allow_remote: bool = True) -> tuple[list[float], str]:
    """Return (embedding_vector, mode) using Ollama if available else deterministic vector."""
    settings = get_settings()
    if allow_remote and settings.ai_provider == "ollama" and settings.environment != "test":
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.post(
                    f"{settings.ollama_base_url.rstrip('/')}/api/embeddings",
                    json={"model": settings.ollama_model, "prompt": text[:2000]},
                )
                if resp.status_code == 200:
                    emb = resp.json().get("embedding")
                    if isinstance(emb, list) and emb:
                        return [float(x) for x in emb], "ollama"
        except Exception:
            pass
    return _deterministic_vector(text), "deterministic"
