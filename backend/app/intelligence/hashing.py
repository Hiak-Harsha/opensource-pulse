"""Deterministic content hashing and change-detection helpers."""

import hashlib
import re

WHITESPACE_RE = re.compile(r"\s+")
HTML_TAG_RE = re.compile(r"<[^>]+>")


def normalize_text_for_hash(text: str) -> str:
    """Strip transient whitespace and basic HTML tags for stable content hashing."""
    cleaned = HTML_TAG_RE.sub(" ", text or "")
    return WHITESPACE_RE.sub(" ", cleaned).strip()


def compute_content_hash(title: str, body: str, source_url: str = "") -> str:
    """Compute SHA-256 hash over normalized event content."""
    norm_title = normalize_text_for_hash(title)
    norm_body = normalize_text_for_hash(body)
    payload = f"{norm_title}\n{norm_body}\n{source_url.strip()}".encode()
    return hashlib.sha256(payload).hexdigest()


def summarize_change(old_title: str, new_title: str, old_len: int, new_len: int) -> str:
    """Produce a concise deterministic diff summary."""
    parts: list[str] = []
    if old_title != new_title:
        parts.append("Title updated")
    delta = new_len - old_len
    if delta != 0:
        sign = "+" if delta > 0 else ""
        parts.append(f"Body length changed ({sign}{delta} chars)")
    return "; ".join(parts) if parts else "Content metadata updated"
