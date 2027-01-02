"""Shared Verified Evidence Object & Pre-Render Grounding Validator (Priority 5).

Decouples structured fact extraction from WordPress publishing and ensures the
script writer, fact checker, visual director, and micro-beat compiler all read
the exact same canonical evidence bundle.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


GENERIC_EXCERPT_MARKERS = frozenset({
    "google news",
    "news",
    "n/a",
    "na",
    "none",
    "loading",
    "preview only",
    "placeholder",
    "tbd",
    "todo",
})

_PLACEHOLDER_RE = re.compile(
    r"(?i)\b(?:"
    r"tbd|todo|preview\s+only|lorem(?:\s+ipsum)?|placeholder|sample\s+text|"
    r"legacy\s+input|core\s+engine|verified\s+output|margin\s+pressure|"
    r"legacy\s+friction|structural\s+winner|new\s+equilibrium|"
    r"direct\s+leverage|legacy\s+tax|your_api_key|your_api_token|"
    r"your_telegram_bot_token"
    r")\b"
)

_MEANINGLESS_NODE_RE = re.compile(
    r"(?i)^\s*(?:node|step|item|stage|phase|pillar|metric|track|box|card|panel)\s*\d+\s*$"
)

_LABEL_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "for", "so", "yet", "from", "to", "of",
    "in", "on", "at", "by", "with", "into", "over", "if", "when", "while", "because",
    "until", "than", "that", "this", "these", "those", "is", "are", "was", "were",
    "be", "been", "being", "it", "its", "also", "just", "very", "here", "there",
    "your", "you", "our", "we", "they", "their", "them", "how", "what", "then",
    "can", "will", "would", "should", "could", "has", "have", "had", "not", "without",
    "one", "some", "any", "all",
})

_NUMBER_WORD_CORE = (
    r"(?:(?:one|two|three|four|five|six|seven|eight|nine)[\s-]+hundred(?:[\s-]+(?:and[\s-]+)?)?)?"
    r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[\s-]+(?:one|two|three|four|five|six|seven|eight|nine))?"
    r"|(?:one|two|three|four|five|six|seven|eight|nine)[\s-]+hundred"
    r"|(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
)
_NUMBER_WORD_RE = re.compile(rf"(?i)\b({_NUMBER_WORD_CORE})\b")

_UNIT_TOKEN_RE = re.compile(
    r"(?i)(?:[KMGT]i?B|gibibytes?|gigabytes?|mebibytes?|megabytes?|kilobytes?|terabytes?|"
    r"ms|milliseconds?|sec(?:onds?)?|s|min(?:utes?)?|hrs?|hours?|days?|"
    r"%|percent|\$|usd|tokens?|context|edits/s|req/s|fps|hz|ghz|mhz|kw|mah|w|"
    r"gb/s|tb/s|cores?|layers?|nodes?|users?|k|m|b|x|×)\b"
)

_QTY_WITH_UNIT_RE = re.compile(
    r"(?i)(?P<prefix>\$|usd\s*)?(?<![\w.$])(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
    r"\s*(?P<unit>"
    r"GiB|GB|MiB|MB|KiB|KB|TiB|TB|gibibytes?|gigabytes?|mebibytes?|megabytes?|"
    r"GB/s|TB/s|edits/s|req/s|ms|milliseconds?|seconds?|sec|minutes?|min|hours?|hr|"
    r"%|percent|tokens?|k|M|B|GHz|MHz|Hz|fps|mAh|kW|W|x|×|s(?=\b|[^A-Za-z])"
    r")?"
    r"(?P<after_unit>/\s*(?:mo|month|yr|year|hr|hour|day|sec|s))?"
)

_UNIT_SYNONYMS: Dict[str, str] = {
    "gib": "gib",
    "gibibyte": "gib",
    "gibibytes": "gib",
    "gb": "gb",
    "gigabyte": "gb",
    "gigabytes": "gb",
    "mib": "mib",
    "mebibyte": "mib",
    "mebibytes": "mib",
    "mb": "mb",
    "megabyte": "mb",
    "megabytes": "mb",
    "kib": "kib",
    "kb": "kb",
    "kilobyte": "kb",
    "kilobytes": "kb",
    "tib": "tib",
    "tb": "tb",
    "terabyte": "tb",
    "terabytes": "tb",
    "ms": "ms",
    "millisecond": "ms",
    "milliseconds": "ms",
    "s": "s",
    "sec": "s",
    "second": "s",
    "seconds": "s",
    "min": "min",
    "minute": "min",
    "minutes": "min",
    "hr": "hr",
    "hour": "hr",
    "hours": "hr",
    "%": "%",
    "percent": "%",
    "$": "$",
    "usd": "$",
    "x": "x",
    "×": "x",
    "k": "k",
    "m": "m",
    "b": "b",
    "token": "tokens",
    "tokens": "tokens",
    "edits/s": "edits/s",
    "req/s": "req/s",
    "gb/s": "gb/s",
    "tb/s": "tb/s",
    "fps": "fps",
    "hz": "hz",
    "mhz": "mhz",
    "ghz": "ghz",
    "w": "w",
    "kw": "kw",
    "mah": "mah",
}

_CLI_VERB_LINE_RE = re.compile(
    r"^\s*(?:\$\s+)?(?:"
    r"docker|ollama|curl|wget|kubectl|helm|terraform|ffmpeg|ffprobe|python3?|node|npm|npx|pnpm|yarn|"
    r"pip3?|uv|cargo|rustc|go|git|gh|brew|apt(?:-get)?|make|pytest|vllm|llama-(?:server|cli)|"
    r"hf|huggingface-cli|bash|sh|\./\S+"
    r")\s+\S+",
    re.IGNORECASE,
)
_FLAG_TOKEN_RE = re.compile(r"(?<!\w)--[a-z][a-z0-9-]{2,}\b", re.IGNORECASE)
_ENV_ASSIGN_RE = re.compile(r"\b[A-Z][A-Z0-9_]{2,}=[^\s,;\"'`]+")
_API_ENDPOINT_RE = re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE)\s+/[A-Za-z0-9_./:-]+")
_CODE_BLOCK_RE = re.compile(r"```[a-zA-Z0-9_-]*\n(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]{4,140})`")
_TREE_PATH_RE = re.compile(
    r"(?<![/\w:])(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,8}\b"
    r"|\b(?:Dockerfile|Makefile|docker-compose\.ya?ml|package\.json|pyproject\.toml|requirements\.txt|Cargo\.toml)\b"
)
_CONDITION_RE = re.compile(
    r"((?:<=|>=|<|>|under|over|below|above|at\s+least)?\s*\d+(?:\.\d+)?\s*(?:-\s*\d+(?:\.\d+)?)?\s*"
    r"(?:GiB|GB|MiB|MB|KiB|KB|TiB|TB|ms|s|%|k|M|B)\s*(?:VRAM|RAM|memory|GPU|context)?)",
    re.IGNORECASE,
)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _norm_unit(raw_unit: str, prefix: str = "") -> str:
    if prefix and ("$" in prefix or "usd" in prefix.lower()):
        return "$"
    u = re.sub(r"\s+", "", str(raw_unit or "").lower())
    return _UNIT_SYNONYMS.get(u, u)


def _is_usable_excerpt(text: str, min_chars: int = 120) -> bool:
    clean = _norm_ws(text)
    if not clean:
        return False
    low = clean.lower().strip(".:;,|-— ")
    if low in GENERIC_EXCERPT_MARKERS:
        return False
    return len(clean) >= min_chars


def _parse_qty_pairs(text: str) -> List[Tuple[float, str, str]]:
    """Extract (numeric_value, normalized_unit, raw_match) pairs from text."""
    out: List[Tuple[float, str, str]] = []
    for m in _QTY_WITH_UNIT_RE.finditer(str(text or "")):
        raw = m.group(0).strip()
        prefix = (m.group("prefix") or "").strip()
        raw_num = (m.group("num") or "").replace(",", "")
        raw_unit = (m.group("unit") or "").strip()
        after_unit = (m.group("after_unit") or "").strip()
        if not raw_num:
            continue
        # Skip plain 4-digit years when no unit is attached.
        if not prefix and not raw_unit and re.fullmatch(r"(?:19|20)\d{2}", raw_num):
            continue
        try:
            val = float(raw_num)
        except ValueError:
            continue
        unit = _norm_unit(raw_unit + after_unit if (raw_unit or after_unit) else "", prefix=prefix)
        out.append((val, unit, raw))
    return out


def _units_compatible(unit_a: str, unit_b: str) -> bool:
    if unit_a == unit_b:
        return True
    # Only allow exact synonyms (already normalized in _norm_unit).
    # Distinct units like GiB vs GB vs MB vs tokens vs % must NOT match.
    return False


@dataclass
class VerifiedMetric:
    label: str
    value: float
    unit: str
    condition: str = ""
    source_quote: str = ""

    @property
    def display(self) -> str:
        num = str(int(self.value)) if float(self.value).is_integer() else f"{self.value:g}"
        if self.unit == "$":
            return f"${num}"
        if self.unit in ("%", "k", "M", "B", "x"):
            return f"{num}{self.unit}"
        return f"{num} {self.unit}".strip()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VerifiedMetric":
        return cls(
            label=str(data.get("label") or ""),
            value=float(data.get("value") or 0.0),
            unit=str(data.get("unit") or ""),
            condition=str(data.get("condition") or ""),
            source_quote=str(data.get("source_quote") or ""),
        )


@dataclass
class VerifiedCommand:
    command: str
    output: str = ""
    source_quote: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VerifiedCommand":
        return cls(
            command=str(data.get("command") or ""),
            output=str(data.get("output") or ""),
            source_quote=str(data.get("source_quote") or ""),
        )


@dataclass
class VerifiedPassage:
    text: str
    url: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VerifiedPassage":
        return cls(
            text=str(data.get("text") or ""),
            url=str(data.get("url") or ""),
        )


@dataclass
class VerifiedEvidenceBundle:
    source_text: str = ""
    primary_url: str = ""
    raw_excerpt: str = ""
    verbatim_passages: List[VerifiedPassage] = field(default_factory=list)
    verified_commands: List[VerifiedCommand] = field(default_factory=list)
    verified_diffs: List[List[str]] = field(default_factory=list)
    verified_tree_items: List[str] = field(default_factory=list)
    verified_metrics: List[VerifiedMetric] = field(default_factory=list)
    captured_screenshots: List[Dict[str, Any]] = field(default_factory=list)
    source_sha256: str = ""
    dossier_attempted: bool = False

    def combined_source_text(self, max_chars: int = 20000) -> str:
        """Return canonical full merged evidence text without truncating facts at 3800 chars."""
        parts: List[str] = []
        seen_blobs: List[str] = []

        def _append(raw: str) -> None:
            clean = str(raw or "").strip()
            if not clean:
                return
            norm = _norm_ws(clean)
            if not norm:
                return
            if any(norm in s for s in seen_blobs):
                return
            if seen_blobs and any(s in norm for s in seen_blobs):
                # Replace shorter subsumed blob in-place
                kept_parts = []
                kept_blobs = []
                for p, sb in zip(parts, seen_blobs):
                    if sb not in norm:
                        kept_parts.append(p)
                        kept_blobs.append(sb)
                parts[:] = kept_parts
                seen_blobs[:] = kept_blobs
            parts.append(clean)
            seen_blobs.append(norm)

        _append(self.source_text)
        if _is_usable_excerpt(self.raw_excerpt, min_chars=120):
            _append(self.raw_excerpt)
        for passage in self.verbatim_passages:
            txt = passage.text if isinstance(passage, VerifiedPassage) else str(passage)
            if _norm_ws(txt).lower().strip(".:;,|-— ") not in GENERIC_EXCERPT_MARKERS and len(_norm_ws(txt)) >= 15:
                _append(txt)

        merged = "\n\n".join(parts)
        return merged[:max_chars] if max_chars and max_chars > 0 else merged

    def to_facts_dict(self) -> Dict[str, Any]:
        """Convert into legacy `fetchup_motion.plan` facts dictionary."""
        excerpt = self.combined_source_text()
        same_unit_metrics: List[Dict[str, Any]] = []
        if self.verified_metrics:
            first_unit = self.verified_metrics[0].unit
            same_unit_metrics = [
                {"label": m.label, "value": m.value, "unit": m.unit, "display": m.display}
                for m in self.verified_metrics
                if m.unit and m.unit == first_unit and m.label and m.label in excerpt
            ][:3]
        return {
            "commands": [c.command for c in self.verified_commands if c.command],
            "excerpt": excerpt,
            "source": self.primary_url,
            "diffs": list(self.verified_diffs[0]) if self.verified_diffs else [],
            "tree_items": list(self.verified_tree_items),
            "metrics": same_unit_metrics,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_text": self.source_text,
            "primary_url": self.primary_url,
            "raw_excerpt": self.raw_excerpt,
            "verbatim_passages": [p.to_dict() for p in self.verbatim_passages],
            "verified_commands": [c.to_dict() for c in self.verified_commands],
            "verified_diffs": [list(d) for d in self.verified_diffs],
            "verified_tree_items": list(self.verified_tree_items),
            "verified_metrics": [m.to_dict() for m in self.verified_metrics],
            "captured_screenshots": [dict(s) for s in self.captured_screenshots],
            "source_sha256": self.source_sha256,
            "dossier_attempted": bool(self.dossier_attempted),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VerifiedEvidenceBundle":
        return cls(
            source_text=str(data.get("source_text") or ""),
            primary_url=str(data.get("primary_url") or ""),
            raw_excerpt=str(data.get("raw_excerpt") or ""),
            verbatim_passages=[
                VerifiedPassage.from_dict(p) if isinstance(p, dict) else VerifiedPassage(text=str(p))
                for p in (data.get("verbatim_passages") or [])
            ],
            verified_commands=[
                VerifiedCommand.from_dict(c) if isinstance(c, dict) else VerifiedCommand(command=str(c))
                for c in (data.get("verified_commands") or [])
            ],
            verified_diffs=[
                [str(x) for x in d[:2]]
                for d in (data.get("verified_diffs") or [])
                if isinstance(d, (list, tuple)) and len(d) >= 2
            ],
            verified_tree_items=[str(x) for x in (data.get("verified_tree_items") or []) if str(x).strip()],
            verified_metrics=[
                VerifiedMetric.from_dict(m)
                for m in (data.get("verified_metrics") or [])
                if isinstance(m, dict)
            ],
            captured_screenshots=[
                dict(s) for s in (data.get("captured_screenshots") or []) if isinstance(s, dict)
            ],
            source_sha256=str(data.get("source_sha256") or ""),
            dossier_attempted=bool(data.get("dossier_attempted")),
        )


def _extract_commands(text: str, research_data: Dict[str, Any]) -> List[VerifiedCommand]:
    found: List[VerifiedCommand] = []
    seen: set[str] = set()

    def _add(cmd: str, output: str = "", quote: str = "") -> None:
        cleaned = _norm_ws(str(cmd or "")).lstrip("$ ").strip()
        if len(cleaned) < 4:
            return
        key = cleaned.lower()
        if key in seen:
            return
        seen.add(key)
        found.append(VerifiedCommand(command=cleaned[:160], output=_norm_ws(output)[:160], source_quote=_norm_ws(quote or cleaned)[:240]))

    for block in _CODE_BLOCK_RE.findall(text):
        raw_lines = [ln.strip() for ln in block.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        for idx, ln in enumerate(raw_lines):
            if _CLI_VERB_LINE_RE.match(ln) or _ENV_ASSIGN_RE.match(ln):
                next_out = ""
                if idx + 1 < len(raw_lines):
                    nxt = raw_lines[idx + 1]
                    if not _CLI_VERB_LINE_RE.match(nxt) and not _ENV_ASSIGN_RE.match(nxt):
                        next_out = nxt
                _add(ln, output=next_out, quote=ln)
            elif len(ln) >= 4 and not ln.startswith(("-", "+")):
                _add(ln, quote=ln)

    for ln in text.splitlines():
        if _CLI_VERB_LINE_RE.match(ln):
            _add(ln, quote=ln)

    for inline in _INLINE_CODE_RE.findall(text):
        s = inline.strip()
        if _CLI_VERB_LINE_RE.match(s) or _FLAG_TOKEN_RE.search(s) or _ENV_ASSIGN_RE.search(s) or _API_ENDPOINT_RE.search(s):
            _add(s, quote=s)

    for pat in (_ENV_ASSIGN_RE, _FLAG_TOKEN_RE, _API_ENDPOINT_RE):
        for m in pat.finditer(text):
            _add(m.group(0), quote=m.group(0))

    norm_text_low = _norm_ws(text).lower()
    for key in ("install_commands", "commands"):
        for item in research_data.get(key) or []:
            if isinstance(item, dict):
                cmd_s = str(item.get("command") or "").strip()
                out_s = str(item.get("output") or "").strip()
            else:
                cmd_s = str(item or "").strip()
                out_s = ""
            if not cmd_s or _PLACEHOLDER_RE.search(cmd_s):
                continue
            if not norm_text_low or _norm_ws(cmd_s).lower() in norm_text_low or not text.strip():
                _add(cmd_s, output=out_s, quote=cmd_s)

    return found


def _extract_diffs(text: str, research_data: Dict[str, Any]) -> List[List[str]]:
    diffs: List[List[str]] = []
    seen: set[Tuple[str, str]] = set()
    norm_text = _norm_ws(text)

    def _add(before: str, after: str) -> None:
        b = before.strip()
        a = after.strip()
        if not b or not a or b == a:
            return
        if _PLACEHOLDER_RE.search(b) or _PLACEHOLDER_RE.search(a):
            return
        if (b, a) not in seen:
            seen.add((b, a))
            diffs.append([b[:140], a[:140]])

    raw_diffs = research_data.get("diffs") or []
    if isinstance(raw_diffs, list):
        if len(raw_diffs) == 2 and all(isinstance(x, str) for x in raw_diffs):
            if all(_norm_ws(x) in norm_text for x in raw_diffs if _norm_ws(x)):
                _add(raw_diffs[0], raw_diffs[1])
        else:
            for item in raw_diffs:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    if all(_norm_ws(str(x)) in norm_text for x in item[:2] if _norm_ws(str(x))):
                        _add(str(item[0]), str(item[1]))

    lines = text.splitlines()
    for i in range(len(lines) - 1):
        cur = lines[i].rstrip()
        nxt = lines[i + 1].rstrip()
        if cur.startswith("- ") and nxt.startswith("+ ") and not cur.startswith("--- ") and not nxt.startswith("+++ "):
            _add(cur[2:], nxt[2:])

    return diffs


def _extract_tree_items(text: str, research_data: Dict[str, Any]) -> List[str]:
    items: List[str] = []
    seen: set[str] = set()
    norm_text = _norm_ws(text)

    def _add(val: str) -> None:
        clean = str(val or "").strip().strip("`'\"(),;")
        if not clean or len(clean) > 80 or _PLACEHOLDER_RE.search(clean):
            return
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            items.append(clean)

    for item in research_data.get("tree_items") or []:
        s = str(item or "").strip()
        if s and (not norm_text or s in norm_text):
            _add(s)
    for m in _TREE_PATH_RE.finditer(text):
        _add(m.group(0))
    return items[:24]


def _extract_metrics(text: str, research_data: Dict[str, Any]) -> List[VerifiedMetric]:
    metrics: List[VerifiedMetric] = []
    seen: set[Tuple[float, str, str]] = set()
    norm_text = _norm_ws(text)

    # Split into logical clauses (preserving comma-separated tier mappings like "< 24 GiB VRAM: 4k context, >= 48 GiB VRAM: 256k context").
    segments: List[str] = []
    for raw_ln in re.split(r"\n+|(?<=[.!?])\s+", text):
        ln = _norm_ws(raw_ln)
        if not ln:
            continue
        if ":" in ln and "," in ln:
            sub = [s.strip() for s in ln.split(",") if ":" in s]
            if len(sub) >= 2:
                segments.extend(sub)
                continue
        segments.append(ln)

    for seg in segments:
        if len(seg) < 4 or _PLACEHOLDER_RE.search(seg):
            continue
        # Remove URLs so numbers inside paths/ports aren't misparsed as metrics.
        clean_seg = re.sub(r"https?://\S+", " ", seg)
        qty_pairs = _parse_qty_pairs(clean_seg)
        unit_pairs = [p for p in qty_pairs if p[1]]
        if not unit_pairs:
            continue

        condition = ""
        if ":" in clean_seg:
            left, right = clean_seg.split(":", 1)
            if _CONDITION_RE.search(left) and right.strip():
                condition = _norm_ws(left)[:60]
                target_pairs = [p for p in _parse_qty_pairs(right) if p[1]] or unit_pairs
            else:
                target_pairs = unit_pairs
        else:
            cond_m = _CONDITION_RE.search(clean_seg)
            if cond_m and len(unit_pairs) >= 2:
                condition = _norm_ws(cond_m.group(1))[:60]
            target_pairs = unit_pairs

        for val, unit, raw in target_pairs:
            lbl = condition if condition else _norm_ws(clean_seg.split(raw, 1)[0])[-28:].strip(" :,-")
            if not lbl or lbl.lower() in _LABEL_STOPWORDS:
                tail = _norm_ws(clean_seg.split(raw, 1)[1] if raw in clean_seg else "")[:24].strip(" :,-.")
                lbl = f"{raw} {tail}".strip() if tail else raw
            key = (val, unit, condition.lower())
            if key in seen:
                continue
            seen.add(key)
            metrics.append(
                VerifiedMetric(
                    label=lbl[:40],
                    value=val,
                    unit=unit,
                    condition=condition,
                    source_quote=seg[:240],
                )
            )

    for item in research_data.get("metrics") or []:
        if not isinstance(item, dict):
            continue
        lbl = _norm_ws(str(item.get("label") or ""))
        raw_unit = str(item.get("unit") or "").strip()
        try:
            val = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        unit = _norm_unit(raw_unit)
        if not unit or not math.isfinite(val):
            continue
        # Require match in combined source text
        disp = str(item.get("display") or "").strip()
        if disp and norm_text and _norm_ws(disp).lower() not in norm_text.lower():
            continue
        cond = _norm_ws(str(item.get("condition") or ""))
        key = (val, unit, cond.lower())
        if key not in seen:
            seen.add(key)
            metrics.append(
                VerifiedMetric(
                    label=lbl[:40] or f"{val:g} {unit}",
                    value=val,
                    unit=unit,
                    condition=cond,
                    source_quote=_norm_ws(str(item.get("source_quote") or disp))[:240],
                )
            )

    return metrics


def _extract_passages(
    source_text: str,
    raw_excerpt: str,
    primary_url: str,
    extra_passages: Optional[Sequence[str]],
) -> List[VerifiedPassage]:
    passages: List[VerifiedPassage] = []
    seen: set[str] = set()

    def _add(txt: str, url: str = "") -> None:
        clean = _norm_ws(txt)
        if len(clean) < 15:
            return
        low = clean.lower().strip(".:;,|-— ")
        if low in GENERIC_EXCERPT_MARKERS or low in seen:
            return
        seen.add(low)
        passages.append(VerifiedPassage(text=clean[:500], url=str(url or primary_url or "")))

    for p in extra_passages or []:
        _add(str(p), url=primary_url)

    for chunk in re.split(r"\n+|(?<=[.!?])\s+", str(raw_excerpt or "")):
        if _is_usable_excerpt(raw_excerpt, min_chars=120):
            _add(chunk, url=primary_url)

    for chunk in re.split(r"\n+|(?<=[.!?])\s+", str(source_text or "")):
        _add(chunk, url=primary_url)

    return passages[:80]


def build_verified_evidence_bundle(
    source_text: str,
    research_data: Optional[dict] = None,
    primary_url: str = "",
    extra_passages: Optional[List[str]] = None,
) -> VerifiedEvidenceBundle:
    """Deterministically build one shared `VerifiedEvidenceBundle` completely decoupled from WP publishing."""
    research = research_data if isinstance(research_data, dict) else {}
    src = str(source_text or "").strip()
    raw_exc = str(research.get("raw_excerpt") or research.get("excerpt") or "").strip()
    usable_exc = raw_exc if _is_usable_excerpt(raw_exc, min_chars=120) else ""
    resolved_url = str(primary_url or research.get("evidence_url") or research.get("primary_url") or "").strip()

    extra_list = [str(p) for p in (extra_passages or []) if str(p or "").strip()]
    for kf in research.get("key_facts") or []:
        if isinstance(kf, str) and len(_norm_ws(kf)) >= 15:
            extra_list.append(kf)
    for rp in research.get("passages") or []:
        if isinstance(rp, dict) and rp.get("text"):
            extra_list.append(str(rp["text"]))
        elif isinstance(rp, str) and rp.strip():
            extra_list.append(rp)

    passages = _extract_passages(src, usable_exc, resolved_url, extra_list)
    draft = VerifiedEvidenceBundle(
        source_text=src,
        primary_url=resolved_url,
        raw_excerpt=usable_exc,
        verbatim_passages=passages,
        dossier_attempted=bool(research.get("dossier_attempted")) if "dossier_attempted" in research else bool(research),
    )
    combined = draft.combined_source_text(max_chars=25000)

    draft.verified_commands = _extract_commands(combined, research)
    draft.verified_diffs = _extract_diffs(combined, research)
    draft.verified_tree_items = _extract_tree_items(combined, research)
    draft.verified_metrics = _extract_metrics(combined, research)
    draft.captured_screenshots = [
        dict(s)
        for s in (research.get("captured_screenshots") or research.get("screenshots") or [])
        if isinstance(s, dict)
    ]
    draft.source_sha256 = hashlib.sha256(combined.encode("utf-8", errors="replace")).hexdigest()
    return draft


def _check_unitless_numeric_word_or_stopword(text: str, field_name: str, combined_low: str, bundle: VerifiedEvidenceBundle) -> List[str]:
    issues: List[str] = []
    clean = _norm_ws(text)
    if not clean:
        return issues
    if clean.endswith(("...", "…")):
        issues.append(f"fragment_ellipsis:{field_name}:{clean}")
    low = clean.lower()
    if low in _LABEL_STOPWORDS:
        issues.append(f"stopword_label:{field_name}:{clean}")
    if low == "tokens" and any(m.unit in ("gib", "gb", "k", "tokens") for m in bundle.verified_metrics):
        issues.append(f"unitless_bare_label:{field_name}:{clean}")
    for m in _NUMBER_WORD_RE.finditer(clean):
        phrase = m.group(1)
        if not _UNIT_TOKEN_RE.search(clean):
            issues.append(f"unitless_numeric_word_label:{field_name}:{phrase}")
    return issues


def _iter_scene_strings(scene: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Collect (field_name, value) for visual-facing copy and diagram fields."""
    out: List[Tuple[str, str]] = []
    for k in (
        "headline", "sublabel", "badge_text", "emphasis_text", "quote_text",
        "highlight_phrase", "verdict_text", "alert_callout", "peak_label",
        "peak_value", "callout_label", "metric_before", "metric_after",
        "metaphor_caption", "left_title", "right_title", "start_num", "end_num",
        "unit", "code", "beforeLabel", "afterLabel", "kicker",
    ):
        v = scene.get(k)
        if isinstance(v, str) and v.strip():
            out.append((k, v))

    visual = scene.get("visual")
    if isinstance(visual, dict):
        if isinstance(visual.get("concept"), str) and visual["concept"].strip():
            out.append(("visual.concept", visual["concept"]))
        for idx, row in enumerate(visual.get("rows") or []):
            if isinstance(row, dict):
                if row.get("label") is not None:
                    out.append((f"visual.rows[{idx}].label", str(row.get("label") or "")))
                if row.get("detail") is not None:
                    out.append((f"visual.rows[{idx}].detail", str(row.get("detail") or "")))

    for idx, node in enumerate(scene.get("nodes") or []):
        if isinstance(node, dict):
            out.append((f"nodes[{idx}].label", str(node.get("label") or "")))
            if node.get("sub"):
                out.append((f"nodes[{idx}].sub", str(node.get("sub") or "")))

    for idx, row in enumerate(scene.get("rows") or []):
        if isinstance(row, dict):
            out.append((f"rows[{idx}].label", str(row.get("label") or "")))
            out.append((f"rows[{idx}].left_val", str(row.get("left_val") or "")))
            out.append((f"rows[{idx}].right_val", str(row.get("right_val") or "")))

    for idx, ms in enumerate(scene.get("milestones") or []):
        if isinstance(ms, dict):
            out.append((f"milestones[{idx}].title", str(ms.get("title") or "")))
            if ms.get("stage_label"):
                out.append((f"milestones[{idx}].stage_label", str(ms.get("stage_label") or "")))
            if ms.get("detail"):
                out.append((f"milestones[{idx}].detail", str(ms.get("detail") or "")))

    for idx, ser in enumerate(scene.get("series") or []):
        if isinstance(ser, dict) and ser.get("label"):
            out.append((f"series[{idx}].label", str(ser.get("label") or "")))

    for idx, item in enumerate(scene.get("items") or []):
        if item is not None:
            out.append((f"items[{idx}]", str(item)))

    for idx, entry in enumerate(scene.get("entries") or []):
        if isinstance(entry, dict) and entry.get("label") is not None:
            out.append((f"entries[{idx}].label", str(entry.get("label") or "")))

    for idx, tr in enumerate(scene.get("tracks") or []):
        if isinstance(tr, dict) and tr.get("label") is not None:
            out.append((f"tracks[{idx}].label", str(tr.get("label") or "")))

    if isinstance(scene.get("svg_markup"), str) and scene["svg_markup"].strip():
        out.append(("svg_markup", scene["svg_markup"]))

    return out


def validate_visual_matches_evidence(
    scene: Dict[str, Any],
    bundle: VerifiedEvidenceBundle,
) -> List[str]:
    """Validate visual payloads against `bundle` BEFORE rendering. Returns list of violations."""
    issues: List[str] = []
    combined = bundle.combined_source_text(max_chars=25000)
    combined_low = combined.lower()
    src_qty_pairs = _parse_qty_pairs(combined)
    src_numbers = {p[0] for p in src_qty_pairs}
    src_cmds_low = {_norm_ws(c.command).lower() for c in bundle.verified_commands if c.command}
    norm_combined_ws = _norm_ws(combined).lower()

    # 1. Placeholders, empty labels, meaningless node names
    for field_name, val in _iter_scene_strings(scene):
        stripped = _norm_ws(val)
        is_label_field = field_name.endswith((".label", ".title")) or field_name.startswith("items[")
        if is_label_field and not stripped:
            issues.append(f"empty_label:{field_name}")
            continue
        if _PLACEHOLDER_RE.search(stripped):
            m = _PLACEHOLDER_RE.search(stripped)
            issues.append(f"placeholder_text:{field_name}:{m.group(0) if m else stripped[:24]}")
        if is_label_field and _MEANINGLESS_NODE_RE.fullmatch(stripped):
            issues.append(f"meaningless_diagram_label:{field_name}:{stripped}")

    # 2. Unitless numeric words & bare stopword/narration-fragment labels
    label_check_fields: List[Tuple[str, str]] = []
    visual = scene.get("visual") if isinstance(scene.get("visual"), dict) else {}
    v_kind = str(visual.get("kind") or "")
    for idx, row in enumerate(visual.get("rows") or []):
        if isinstance(row, dict):
            label_check_fields.append((f"visual.rows[{idx}].label", str(row.get("label") or "")))
            if v_kind in ("metric", "comparison", "architecture"):
                label_check_fields.append((f"visual.rows[{idx}].detail", str(row.get("detail") or "")))
    for idx, node in enumerate(scene.get("nodes") or []):
        if isinstance(node, dict):
            label_check_fields.append((f"nodes[{idx}].label", str(node.get("label") or "")))
    for idx, row in enumerate(scene.get("rows") or []):
        if isinstance(row, dict):
            label_check_fields.append((f"rows[{idx}].label", str(row.get("label") or "")))
            label_check_fields.append((f"rows[{idx}].left_val", str(row.get("left_val") or "")))
            label_check_fields.append((f"rows[{idx}].right_val", str(row.get("right_val") or "")))
    for idx, item in enumerate(scene.get("items") or []):
        label_check_fields.append((f"items[{idx}]", str(item or "")))
    for idx, entry in enumerate(scene.get("entries") or []):
        if isinstance(entry, dict):
            label_check_fields.append((f"entries[{idx}].label", str(entry.get("label") or "")))

    for field_name, val in label_check_fields:
        issues.extend(_check_unitless_numeric_word_or_stopword(val, field_name, combined_low, bundle))

    # 3. Duplicate before/after comparisons
    if scene.get("before") is not None and scene.get("after") is not None:
        if scene.get("before") == scene.get("after"):
            issues.append(f"duplicate_before_after:{scene.get('before')}")
    mb = _norm_ws(str(scene.get("metric_before") or "")).lower()
    ma = _norm_ws(str(scene.get("metric_after") or "")).lower()
    if mb and ma and mb == ma:
        issues.append(f"duplicate_metric_before_after:{mb}")
    for idx, row in enumerate(scene.get("rows") or []):
        if isinstance(row, dict):
            lv = _norm_ws(str(row.get("left_val") or "")).lower()
            rv = _norm_ws(str(row.get("right_val") or "")).lower()
            if lv and rv and lv == rv:
                issues.append(f"duplicate_row_comparison:rows[{idx}]:{lv}")

    # 4. Fake code / commands absent from bundle
    code_candidates: List[Tuple[str, str]] = []
    if isinstance(scene.get("code"), str) and scene["code"].strip():
        for ln in scene["code"].splitlines():
            if ln.strip():
                code_candidates.append(("code", ln.strip()))
    if v_kind in ("code", "terminal"):
        for idx, row in enumerate(visual.get("rows") or []):
            if isinstance(row, dict) and str(row.get("detail") or "").strip():
                code_candidates.append((f"visual.rows[{idx}].detail", str(row["detail"]).strip()))
    if scene.get("archetype") == "live_code_tdd":
        for idx, entry in enumerate(scene.get("entries") or []):
            if isinstance(entry, dict) and str(entry.get("label") or "").strip():
                code_candidates.append((f"entries[{idx}].label", str(entry["label"]).strip()))

    if combined:
        for field_name, snippet in code_candidates:
            norm_snip = _norm_ws(snippet).lstrip("$ ").strip().lower()
            if not norm_snip:
                continue
            in_cmds = any(norm_snip == c or norm_snip in c or c in norm_snip for c in src_cmds_low)
            in_src = norm_snip in norm_combined_ws
            if not in_cmds and not in_src:
                issues.append(f"unverified_code_or_command:{field_name}:{snippet[:48]}")

    # 5. Numeric values, units, and condition checks against bundle
    if combined:
        qty_fields: List[Tuple[str, str]] = []
        for k in ("metric_before", "metric_after", "peak_value", "badge_text"):
            if scene.get(k):
                qty_fields.append((k, str(scene[k])))
        if scene.get("start_num") not in (None, "") or scene.get("end_num") not in (None, ""):
            u = str(scene.get("unit") or "").strip()
            if str(scene.get("start_num") or "").strip():
                qty_fields.append(("start_num", f"{scene['start_num']} {u}".strip()))
            if str(scene.get("end_num") or "").strip():
                qty_fields.append(("end_num", f"{scene['end_num']} {u}".strip()))
        for idx, row in enumerate(visual.get("rows") or []):
            if isinstance(row, dict) and v_kind in ("metric", "comparison", "architecture"):
                qty_fields.append((f"visual.rows[{idx}]", f"{row.get('label', '')} {row.get('detail', '')}"))
        for idx, row in enumerate(scene.get("rows") or []):
            if isinstance(row, dict):
                qty_fields.append((f"rows[{idx}].left_val", str(row.get("left_val") or "")))
                qty_fields.append((f"rows[{idx}].right_val", str(row.get("right_val") or "")))
        for idx, entry in enumerate(scene.get("entries") or []):
            if isinstance(entry, dict) and entry.get("value") is not None:
                qty_fields.append((f"entries[{idx}].value", str(entry["value"])))

        for field_name, blob in qty_fields:
            for val, unit, raw in _parse_qty_pairs(blob):
                if unit:
                    matched = any(
                        math.isclose(val, sv, rel_tol=1e-6, abs_tol=1e-6) and _units_compatible(unit, su)
                        for sv, su, _ in src_qty_pairs
                    )
                    if not matched:
                        issues.append(f"unverified_value_unit:{field_name}:{raw}")
                elif v_kind == "metric" or field_name.startswith(("start_num", "end_num", "entries[")):
                    if val not in src_numbers:
                        issues.append(f"unverified_value:{field_name}:{raw}")

        # Chart series grounding
        series_list = scene.get("series") or []
        if series_list:
            y_unit_norm = _norm_unit(str(scene.get("y_unit") or ""))
            for s_idx, ser in enumerate(series_list):
                if not isinstance(ser, dict):
                    continue
                pts = ser.get("raw_points") if ser.get("raw_points") else ser.get("points")
                if not isinstance(pts, list) or not pts:
                    issues.append(f"empty_chart_series:series[{s_idx}]")
                    continue
                for pt in pts:
                    try:
                        fpt = float(pt)
                    except (TypeError, ValueError):
                        issues.append(f"non_numeric_chart_point:series[{s_idx}]:{pt}")
                        continue
                    if not math.isfinite(fpt):
                        issues.append(f"non_finite_chart_point:series[{s_idx}]")
                        continue
                    if y_unit_norm:
                        ok = any(
                            math.isclose(fpt, sv, rel_tol=1e-6, abs_tol=1e-6) and _units_compatible(y_unit_norm, su)
                            for sv, su, _ in src_qty_pairs
                        )
                    else:
                        ok = any(math.isclose(fpt, sv, rel_tol=1e-6, abs_tol=1e-6) for sv in src_numbers)
                    if not ok:
                        issues.append(f"unverified_chart_point:series[{s_idx}]:{pt}{scene.get('y_unit') or ''}")

        # Condition pairing consistency check (e.g. pairing "< 24 GiB" with "256k" when source pairs ">= 48 GiB" with "256k")
        cond_metrics = [m for m in bundle.verified_metrics if m.condition and m.unit]
        if len(cond_metrics) >= 2:
            rows_to_check: List[Tuple[str, str]] = []
            for idx, row in enumerate(visual.get("rows") or []):
                if isinstance(row, dict):
                    rows_to_check.append((f"visual.rows[{idx}]", f"{row.get('label', '')} {row.get('detail', '')}"))
            for idx, row in enumerate(scene.get("rows") or []):
                if isinstance(row, dict):
                    rows_to_check.append((f"rows[{idx}]", f"{row.get('label', '')} {row.get('left_val', '')} {row.get('right_val', '')}"))

            for field_name, blob in rows_to_check:
                blob_norm = _norm_ws(blob).lower()
                pairs = [(v, u) for v, u, _ in _parse_qty_pairs(blob) if u]
                if len(pairs) < 2:
                    continue
                matched_exact_pair = any(
                    _norm_ws(m.condition).lower() in blob_norm
                    and any(
                        math.isclose(pv, m.value, rel_tol=1e-6, abs_tol=1e-6) and pu == m.unit
                        for pv, pu in pairs
                    )
                    for m in cond_metrics
                )
                if matched_exact_pair:
                    continue
                for m_idx, m in enumerate(cond_metrics):
                    cond_norm = _norm_ws(m.condition).lower()
                    cond_pairs = [(v, u) for v, u, _ in _parse_qty_pairs(m.condition) if u]
                    if not cond_pairs:
                        continue
                    has_cond_pair = (cond_norm in blob_norm) or (
                        not re.search(r"\d\s*-\s*\d", cond_norm)
                        and any(
                            math.isclose(pv, cv, rel_tol=1e-6, abs_tol=1e-6) and pu == cu
                            for pv, pu in pairs
                            for cv, cu in cond_pairs
                        )
                    )
                    if not has_cond_pair:
                        continue
                    for o_idx, other in enumerate(cond_metrics):
                        if o_idx == m_idx:
                            continue
                        if math.isclose(other.value, m.value, rel_tol=1e-6, abs_tol=1e-6) and other.unit == m.unit:
                            continue
                        other_val_in_blob = any(
                            math.isclose(pv, other.value, rel_tol=1e-6, abs_tol=1e-6) and pu == other.unit
                            for pv, pu in pairs
                        )
                        if other_val_in_blob:
                            m_quote_pairs = [(v, u) for v, u, _ in _parse_qty_pairs(m.source_quote) if u]
                            actually_cooccurs = any(
                                math.isclose(qv, other.value, rel_tol=1e-6, abs_tol=1e-6) and qu == other.unit
                                for qv, qu in m_quote_pairs
                            )
                            if not actually_cooccurs:
                                issues.append(
                                    f"mismatched_condition_value:{field_name}:{m.condition}!={other.display}"
                                )

    # Deduplicate preserving order
    return list(dict.fromkeys(issues))


def save_evidence_bundle(bundle: VerifiedEvidenceBundle, path: Union[str, Path]) -> Path:
    """Persist `VerifiedEvidenceBundle` as canonical JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bundle.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def load_evidence_bundle(path: Union[str, Path]) -> VerifiedEvidenceBundle:
    """Load `VerifiedEvidenceBundle` from JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid evidence bundle JSON at {path}")
    return VerifiedEvidenceBundle.from_dict(raw)
