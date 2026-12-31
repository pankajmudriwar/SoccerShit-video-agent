"""Shared pure-Python TTS pronunciation normalizer (spoken text ONLY).

Never mutate on-screen captions, headlines, or source excerpts with this module.
All rules are zero-dependency, case-aware, word-boundary safe, URL/path safe,
and idempotent across repeated calls.
"""

from __future__ import annotations

import re
from typing import List, Tuple

# Protect URLs and file paths/config filenames containing extensions so we do not
# corrupt spoken references or slash-delimited URLs before normalizing prose terms.
_PROTECTED_SPAN_RE = re.compile(
    r"(?:"
    r"https?://[^\s<>\"'\)\]]+"
    r"|www\.[^\s<>\"'\)\]]+"
    r"|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+"
    r"|\b[A-Za-z0-9_./-]+\.(?:json|ya?ml|sql|css|py|js|ts|tsx|md|toml|ini|env|sh)\b"
    r")",
    re.IGNORECASE,
)

# Order matters: longer multi-word command phrases run before standalone tokens.
_PHRASE_AND_TERM_RULES: Tuple[Tuple[re.Pattern[str], str], ...] = (
    # Git commands (must precede any shorter words)
    (re.compile(r"\bgit\s+stash\s+-u\b", re.IGNORECASE), "git stash dash u"),
    (re.compile(r"\bgit\s+stash\s+apply\b", re.IGNORECASE), "git stash apply"),
    (re.compile(r"\bgit\s+stash\s+pop\b", re.IGNORECASE), "git stash pop"),
    # Versioned & compound product/tech names
    (re.compile(r"\bGodot\s+4\b", re.IGNORECASE), "go-doh four"),
    (re.compile(r"\bCI/CD\b", re.IGNORECASE), "C I C D"),
    # Technical vocabulary frequently mispronounced by neural TTS voices
    (re.compile(r"\bidempotency\b", re.IGNORECASE), "eye-dem-poe-ten-see"),
    (re.compile(r"\battestations\b", re.IGNORECASE), "at-tess-tay-shuns"),
    (re.compile(r"\battestation\b", re.IGNORECASE), "at-tess-tay-shun"),
    (re.compile(r"\bdistros\b", re.IGNORECASE), "diss-trohs"),
    (re.compile(r"\bdistro\b", re.IGNORECASE), "diss-troh"),
    (re.compile(r"\bKimi\b", re.IGNORECASE), "kee-mee"),
    (re.compile(r"\bPostgreSQL\b", re.IGNORECASE), "Post-gress Q L"),
    (re.compile(r"\bOllama\b", re.IGNORECASE), "oh-lah-mah"),
    (re.compile(r"\bn8n\b", re.IGNORECASE), "en-eight-en"),
    (re.compile(r"\bSupabase\b", re.IGNORECASE), "soo-puh-base"),
    (re.compile(r"\bCoolify\b", re.IGNORECASE), "koo-lih-fie"),
    (re.compile(r"\bAppFlowy\b", re.IGNORECASE), "app-flow-ee"),
    (re.compile(r"\bSaaS\b", re.IGNORECASE), "sass"),
    (re.compile(r"\bVRAM\b", re.IGNORECASE), "vee-ram"),
    (re.compile(r"\bJSON\b", re.IGNORECASE), "jay-sawn"),
    (re.compile(r"\bYAML\b", re.IGNORECASE), "yam-ul"),
    # Acronyms (preserve plural suffixes naturally; keep API uppercase per channel convention)
    (re.compile(r"\bLLMs\b", re.IGNORECASE), "L L Ms"),
    (re.compile(r"\bLLM\b", re.IGNORECASE), "L L M"),
    (re.compile(r"\bMCPs\b", re.IGNORECASE), "M C Ps"),
    (re.compile(r"\bMCP\b", re.IGNORECASE), "M C P"),
    (re.compile(r"\bCLIs\b", re.IGNORECASE), "C L Is"),
    (re.compile(r"\bCLI\b", re.IGNORECASE), "C L I"),
    (re.compile(r"\bAPIs\b", re.IGNORECASE), "APIs"),
    (re.compile(r"\bAPI\b", re.IGNORECASE), "API"),
    (re.compile(r"\bSQL\b", re.IGNORECASE), "sequel"),
    (re.compile(r"\bTPMs\b", re.IGNORECASE), "T P Ms"),
    (re.compile(r"\bTPM\b", re.IGNORECASE), "T P M"),
    (re.compile(r"\bCSS\b", re.IGNORECASE), "C S S"),
    (re.compile(r"\bJWTs\b", re.IGNORECASE), "J W Ts"),
    (re.compile(r"\bJWT\b", re.IGNORECASE), "J W T"),
    (re.compile(r"\bLWCs\b", re.IGNORECASE), "L W Cs"),
    (re.compile(r"\bLWC\b", re.IGNORECASE), "L W C"),
    (re.compile(r"\bSDKs\b", re.IGNORECASE), "S D Ks"),
    (re.compile(r"\bSDK\b", re.IGNORECASE), "S D K"),
)

# Match GiB attached to a number (e.g., "16GiB", "1 GiB") or standalone "GiB"/"GIB".
# Case-sensitive on bare "gib" so uncommon English words are not altered unnecessarily.
_GIB_WITH_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(\d+(?:\.\d+)?)\s*GiB\b", re.IGNORECASE)
_GIB_STANDALONE_RE = re.compile(r"\b(?:GiB|GIB)\b")

# All 30 canonical terms tracked by this shared normalizer (useful for tests/audits).
COVERED_DEV_TERMS: Tuple[str, ...] = (
    "idempotency",
    "attestation",
    "distro",
    "git stash -u",
    "git stash apply",
    "git stash pop",
    "Godot 4",
    "Kimi",
    "PostgreSQL",
    "Ollama",
    "n8n",
    "Supabase",
    "Coolify",
    "AppFlowy",
    "SaaS",
    "VRAM",
    "GiB",
    "LLM",
    "MCP",
    "CLI",
    "API",
    "SQL",
    "TPM",
    "CSS",
    "JWT",
    "JSON",
    "YAML",
    "LWC",
    "SDK",
    "CI/CD",
)


def _replace_gib_with_num(match: re.Match[str]) -> str:
    num = match.group(1)
    unit = "gibibyte" if num in ("1", "1.0") else "gibibytes"
    return f"{num} {unit}"


def normalize_for_tts(text: str) -> str:
    """Normalize developer terms strictly for spoken TTS audio.

    Safe to call multiple times (idempotent) and preserves URLs, Unix-style multi-segment
    paths, config filenames, and unrelated English words containing term substrings.
    """
    if not text:
        return ""

    protected: List[str] = []

    def _mask(match: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(match.group(0))
        return f"\x00TTSP{idx}\x00"

    out = _PROTECTED_SPAN_RE.sub(_mask, text)

    out = _GIB_WITH_NUM_RE.sub(_replace_gib_with_num, out)
    out = _GIB_STANDALONE_RE.sub("gibibytes", out)

    for pattern, replacement in _PHRASE_AND_TERM_RULES:
        out = pattern.sub(replacement, out)

    if protected:
        for idx, original in enumerate(protected):
            out = out.replace(f"\x00TTSP{idx}\x00", original)

    return out
