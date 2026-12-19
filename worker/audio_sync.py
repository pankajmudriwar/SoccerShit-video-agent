"""
Ground-Truth Script Aligner (`worker/audio_sync.py`).
Maps `faster-whisper` word-level timing intervals onto the exact canonical words
from `spoken_narration` / `script_en.md` using dynamic sequence alignment,
eliminating ASR hallucinations ("Halfway" -> "Hathaway", "superyots" -> "super yachts",
"cherry coax" -> "Cherry Cokes") while preserving exact spoken timings.
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List


def _norm_token(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", word.lower())


def _merge_whisper_fragments(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge split decimal/currency/hyphen fragments emitted by faster-whisper."""
    merged: List[Dict[str, Any]] = []
    i = 0
    while i < len(raw_words):
        curr = raw_words[i]
        w_text = str(curr.get("word", "")).strip()
        if not w_text:
            i += 1
            continue

        if i + 1 < len(raw_words):
            nxt = raw_words[i + 1]
            n_text = str(nxt.get("word", "")).strip()
            # Join ".95", ",000", "%", "-Cola", "-7" attached by Whisper as separate tokens
            if n_text.startswith((".", ",", "%", "-")) or n_text in ("%",):
                merged.append({
                    "word": f"{w_text}{n_text}",
                    "start": round(float(curr["start"]), 2),
                    "end": round(float(nxt["end"]), 2),
                })
                i += 2
                continue

        merged.append({
            "word": w_text,
            "start": round(float(curr["start"]), 2),
            "end": round(float(curr["end"]), 2),
        })
        i += 1
    return merged


def _tokenize_canonical_script(script_text: str) -> List[str]:
    """Split canonical script into clean display tokens while preserving em-dash breaks cleanly."""
    normalized = re.sub(r"--(?![a-zA-Z0-9])", "— ", script_text.replace("—", "— "))
    return [tok.strip() for tok in normalized.split() if tok.strip()]


def align_timestamps_to_script(
    timestamps_data: Dict[str, Any],
    canonical_script: str,
) -> Dict[str, Any]:
    """
    Align `faster-whisper` word intervals to the exact canonical words in `canonical_script`.
    Fixes proper nouns, currency formatting, and Whisper mishearings cleanly.
    """
    if not canonical_script or not canonical_script.strip():
        return timestamps_data

    raw_words: List[Dict[str, Any]] = []
    if timestamps_data.get("words"):
        raw_words = timestamps_data["words"]
    elif timestamps_data.get("segments"):
        for seg in timestamps_data["segments"]:
            raw_words.extend(seg.get("words", []))

    whisper_words = _merge_whisper_fragments(raw_words)
    if not whisper_words:
        return timestamps_data

    script_tokens = _tokenize_canonical_script(canonical_script)
    if not script_tokens:
        return timestamps_data

    w_norms = [_norm_token(w["word"]) for w in whisper_words]
    s_norms = [_norm_token(t) for t in script_tokens]

    sm = difflib.SequenceMatcher(None, w_norms, s_norms, autojunk=False)
    aligned_words: List[Dict[str, Any]] = []
    corrections: List[str] = []

    total_duration = float(timestamps_data.get("duration") or whisper_words[-1]["end"])

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for wi, sj in zip(range(i1, i2), range(j1, j2)):
                ww = whisper_words[wi]
                canon = script_tokens[sj]
                if ww["word"] != canon and _norm_token(ww["word"]) != _norm_token(canon):
                    corrections.append(f"'{ww['word']}' -> '{canon}'")
                aligned_words.append({
                    "word": canon,
                    "start": round(float(ww["start"]), 2),
                    "end": round(float(ww["end"]), 2),
                })

        elif tag == "replace":
            span_start = float(whisper_words[i1]["start"])
            span_end = float(whisper_words[i2 - 1]["end"])
            span_dur = max(0.08 * (j2 - j1), span_end - span_start)
            canon_slice = script_tokens[j1:j2]
            whisper_slice_txt = " ".join(w["word"] for w in whisper_words[i1:i2])
            canon_slice_txt = " ".join(canon_slice)
            corrections.append(f"'{whisper_slice_txt}' -> '{canon_slice_txt}'")

            total_chars = max(1, sum(max(1, len(_norm_token(t))) for t in canon_slice))
            cursor = span_start
            for k, canon in enumerate(canon_slice):
                weight = max(1, len(_norm_token(canon))) / total_chars
                dur = span_dur * weight
                w_st = round(cursor, 2)
                w_en = round(span_end if k == len(canon_slice) - 1 else min(span_end, cursor + dur), 2)
                if w_en <= w_st:
                    w_en = round(w_st + 0.08, 2)
                aligned_words.append({"word": canon, "start": w_st, "end": w_en})
                cursor = w_en

        elif tag == "insert":
            # Canonical word missing from Whisper output: interpolate safely between neighbors
            prev_end = aligned_words[-1]["end"] if aligned_words else 0.0
            next_start = float(whisper_words[i1]["start"]) if i1 < len(whisper_words) else min(total_duration, prev_end + 0.25 * (j2 - j1))
            gap = max(0.10 * (j2 - j1), next_start - prev_end)
            step = gap / max(1, j2 - j1)
            for k, canon in enumerate(script_tokens[j1:j2]):
                w_st = round(prev_end + k * step, 2)
                w_en = round(w_st + max(0.08, step * 0.9), 2)
                corrections.append(f"(inserted) -> '{canon}'")
                aligned_words.append({"word": canon, "start": w_st, "end": w_en})

        elif tag == "delete":
            # Extra hallucinated Whisper tokens not in canonical script
            deleted_txt = " ".join(w["word"] for w in whisper_words[i1:i2])
            corrections.append(f"'{deleted_txt}' -> (removed)")

    # Enforce strict monotonic non-overlapping timings
    for idx, w in enumerate(aligned_words):
        if idx > 0 and w["start"] < aligned_words[idx - 1]["end"]:
            w["start"] = round(aligned_words[idx - 1]["end"], 2)
        if w["end"] <= w["start"]:
            w["end"] = round(w["start"] + 0.08, 2)

    if corrections:
        print(f"[AudioSync] Ground-truth script alignment corrected {len(corrections)} token span(s): {', '.join(corrections[:10])}")
    else:
        print("[AudioSync] Ground-truth alignment verified: 0 Whisper discrepancies.")

    # Rebuild sentence-grouped segments from aligned_words
    rebuilt_segments: List[Dict[str, Any]] = []
    seg_words: List[Dict[str, Any]] = []
    seg_id = 1
    for w in aligned_words:
        seg_words.append(w)
        if w["word"].endswith((".", "!", "?")):
            rebuilt_segments.append({
                "id": seg_id,
                "start": seg_words[0]["start"],
                "end": seg_words[-1]["end"],
                "text": " ".join(x["word"] for x in seg_words),
                "words": list(seg_words),
            })
            seg_words = []
            seg_id += 1
    if seg_words:
        rebuilt_segments.append({
            "id": seg_id,
            "start": seg_words[0]["start"],
            "end": seg_words[-1]["end"],
            "text": " ".join(x["word"] for x in seg_words),
            "words": list(seg_words),
        })

    out = dict(timestamps_data)
    out["words"] = aligned_words
    out["segments"] = rebuilt_segments
    out["total_words"] = len(aligned_words)
    out["alignment_corrections"] = corrections
    return out
