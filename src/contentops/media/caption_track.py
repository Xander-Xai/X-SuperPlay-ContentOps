"""Caption track builder for the HyperFrames v2 master render chain (pure functions).

Turns MiniMax ``asr-1.0`` word-level segments into a grouped, non-overlapping
cue track that is owned by the HyperFrames captions layer (HTML + GSAP), never
by a burned ASS/SRT subtitle. No I/O here: callers pass the segments in and
render the returned structure wherever they need it.

Founder chain rule 2026-12-31: the only caption lane is the HyperFrames
captions track; its data comes from ``asr-1.0`` word timestamps.
"""

from __future__ import annotations

__all__ = ["SCHEMA", "build_caption_track"]

SCHEMA = "contentops.caption-track/v1"

#: Sentence-ending punctuation: finishing one of these closes the current group.
_SENTENCE_END = frozenset("。！？!?；;")

#: Characters that make a token "pure punctuation" (merged into cue text tail).
_PUNCT = frozenset("。，！？,.!?；;、：:—…·~－-")

_GLYPHS_PER_SECOND_FLOOR = 0.3


def _is_pure_punct(token: str) -> bool:
    return bool(token) and all(ch in _PUNCT for ch in token)


def build_caption_track(
    words: list[dict],
    *,
    max_chars_per_line: int = 14,
    gap_break_s: float = 0.15,
    bottom_px: int = 680,
    font_size_px: int = 76,
) -> dict:
    """Group word-level ASR segments into display cues.

    ``words`` items are ``{id, start, end, speaker, text}`` in seconds. Pure
    whitespace tokens are dropped; pure punctuation tokens merge into the
    current cue's text tail without becoming their own timed item (and are
    discarded when no timed token precedes them). A group closes on ① a
    sentence-ending punctuation merge, ② a silence gap
    (``token.start - prev.end >= gap_break_s``) or ③ the per-line character
    budget.

    Cue timing: ``start = max(prev_cue_end, first_token.start - 0.06)`` (first
    cue clamped into ``[0.05, 0.25]`` so it never hugs frame zero),
    ``end = max(last_token.end, start + 0.3)``, and adjacent cues never
    overlap.
    """
    groups: list[list[tuple[str, float, float]]] = []
    text_parts: list[list[str]] = []
    current: list[tuple[str, float, float]] = []
    current_text: list[str] = []
    current_chars = 0
    prev_end: float | None = None

    def _close() -> None:
        nonlocal current, current_text, current_chars
        if current:
            groups.append(current)
            text_parts.append(current_text)
        current = []
        current_text = []
        current_chars = 0

    for word in words or []:
        raw = str(word.get("text") or word.get("word") or "")
        token = raw.strip()
        if not token:
            continue
        try:
            start = float(word.get("start"))
            end = float(word.get("end"))
        except (TypeError, ValueError):
            continue
        if _is_pure_punct(token):
            if current:
                current_text.append(token)
                prev_end = end if prev_end is None else max(prev_end, end)
                if any(ch in _SENTENCE_END for ch in token):
                    _close()
            # no timed token before it: the punctuation is dropped entirely
            continue
        if current and prev_end is not None and (start - prev_end) >= gap_break_s:
            _close()
        if current and current_chars + len(token) > max_chars_per_line:
            _close()
        current.append((token, start, end))
        current_text.append(token)
        current_chars += len(token)
        prev_end = end if prev_end is None else max(prev_end, end)
    _close()

    cues: list[dict] = []
    prev_cue_end: float | None = None
    index = 0
    for tokens, parts in zip(groups, text_parts):
        if not tokens:
            continue
        index += 1
        first_start = tokens[0][1]
        last_end = tokens[-1][2]
        if index == 1:
            start = max(0.05, min(0.25, first_start))
        else:
            start = max(prev_cue_end or 0.0, first_start - 0.06)
        end = max(last_end, start + _GLYPHS_PER_SECOND_FLOOR)
        start = round(start, 3)
        end = round(max(end, start + 0.05), 3)
        prev_cue_end = end
        cues.append({
            "id": f"cue-{index:03d}",
            "start": start,
            "end": end,
            "text": "".join(parts),
            "tokens": [
                {"text": tok, "from": round(ts, 3), "to": round(te, 3)}
                for tok, ts, te in tokens
            ],
        })

    return {
        "schema": SCHEMA,
        "clock": {"source": "minimax-asr-1.0", "time_unit": "second"},
        "cue_count": len(cues),
        "cues": cues,
        "layout": {"bottom_px": bottom_px, "font_size_px": font_size_px},
        "render": {"owner": "hyperframes-captions-track"},
    }
