"""Forced alignment for plain lyrics (plan §13.3).

Aligns plain-text lyrics to audio by detecting vocal energy segments
and distributing lyrics lines across them. This is a lightweight,
deterministic approach that doesn't require a trained ASR model.

For high-quality alignment, a future EssentiaProvider can plug in a
proper forced alignment backend (e.g., Montreal Forced Aligner).

The algorithm:
1. Detect vocal segments using ffmpeg's silencedetect filter (inverted).
2. Distribute lyric lines proportionally across the vocal segments.
3. Assign each line a start time based on its position in the lyrics.
4. Optionally split lines into words with estimated timestamps.

Plan rule: deterministic operation must work without an LLM.
"""

from __future__ import annotations

import contextlib
import subprocess
from pathlib import Path

from ..logging import get_logger
from .schema import LyricLine, LyricWord

log = get_logger("trackharbor.lyrics.alignment")


def _detect_vocal_segments(path: Path, duration: float) -> list[tuple[float, float]]:
    """Detect non-silent segments in the audio using ffmpeg.

    Returns a list of (start, end) tuples for vocal segments.
    """
    cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-i", str(path),
        "-af", "silencedetect=noise=-30dB:d=0.5",
        "-f", "null",
        "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        log.warning("alignment.ffmpeg_error", error=str(exc))
        # Fall back to a single segment spanning the whole track.
        return [(0.0, duration)]

    stderr = result.stderr
    silences: list[tuple[float, float]] = []
    current_start: float | None = None

    for line in stderr.splitlines():
        line = line.strip()
        if "silence_start:" in line:
            with contextlib.suppress(ValueError, IndexError):
                current_start = float(line.split("silence_start:")[1].strip())
        elif "silence_end:" in line and current_start is not None:
            with contextlib.suppress(ValueError, IndexError):
                end = float(line.split("silence_end:")[1].strip().split()[0])
                silences.append((current_start, end))
                current_start = None

    # Convert silences to vocal segments.
    segments: list[tuple[float, float]] = []
    last_end = 0.0
    for s_start, s_end in silences:
        if s_start > last_end:
            segments.append((last_end, s_start))
        last_end = s_end
    if last_end < duration:
        segments.append((last_end, duration))

    if not segments:
        segments = [(0.0, duration)]

    return segments


def _distribute_lines(
    lines: list[LyricLine],
    segments: list[tuple[float, float]],
    duration: float,
) -> list[LyricLine]:
    """Distribute lyric lines across vocal segments proportionally.

    Lines are assigned timestamps based on their relative position in
    the lyrics, mapped to the vocal segments.
    """
    if not lines:
        return lines

    # Calculate total "weight" (character count) for proportional distribution.
    total_chars = sum(len(line.text) for line in lines) or 1
    total_vocal_duration = sum(end - start for start, end in segments) or duration

    aligned: list[LyricLine] = []
    char_offset = 0

    for line in lines:
        line_chars = len(line.text)
        # Proportional position in the vocal timeline.
        pos_start = (char_offset / total_chars) * total_vocal_duration
        pos_end = ((char_offset + line_chars) / total_chars) * total_vocal_duration

        # Map vocal timeline position to actual time using segments.
        actual_start = _vocal_pos_to_time(pos_start, segments)
        actual_end = _vocal_pos_to_time(pos_end, segments)

        # Set the line timestamp.
        line.time = round(actual_start, 3)

        # If the line has words, distribute word timestamps within the line.
        if line.words:
            word_duration = actual_end - actual_start
            word_chars = sum(len(w.text) for w in line.words) or 1
            word_offset = 0
            for word in line.words:
                word.time = round(
                    actual_start + (word_offset / word_chars) * word_duration, 3
                )
                word_offset += len(word.text)
        else:
            # Create word-level timestamps from the line text.
            words_text = line.text.split()
            if words_text:
                word_duration = actual_end - actual_start
                word_chars = sum(len(w) for w in words_text) or 1
                word_offset = 0
                line.words = []
                for w in words_text:
                    line.words.append(
                        LyricWord(
                            text=w,
                            time=round(
                                actual_start + (word_offset / word_chars) * word_duration,
                                3,
                            ),
                        )
                    )
                    word_offset += len(w)

        aligned.append(line)
        char_offset += line_chars

    return aligned


def _vocal_pos_to_time(pos: float, segments: list[tuple[float, float]]) -> float:
    """Map a position in the vocal timeline to actual time."""
    for start, end in segments:
        seg_duration = end - start
        if pos <= seg_duration:
            return start + pos
        pos -= seg_duration
    # If we've gone past all segments, return the end of the last one.
    return segments[-1][1] if segments else 0.0


def align_lyrics(
    lines: list[LyricLine],
    audio_path: Path,
    duration: float,
) -> list[LyricLine]:
    """Align plain lyrics to audio using forced alignment.

    Takes a list of LyricLine objects (without timestamps) and returns
    them with estimated timestamps based on vocal segment detection.

    Plan §13.3: forced alignment for plain lyrics.
    """
    if not lines or duration <= 0:
        return lines

    if not audio_path.exists():
        log.warning("alignment.file_not_found", path=str(audio_path))
        return lines

    # Detect vocal segments.
    segments = _detect_vocal_segments(audio_path, duration)

    # Distribute lines across segments.
    aligned = _distribute_lines(lines, segments, duration)

    log.info(
        "alignment.complete",
        lines=len(aligned),
        segments=len(segments),
        duration=duration,
    )

    return aligned
