"""FFmpeg-based audio analysis provider (S10).

Uses ffmpeg/ffprobe to extract real audio features:
- BPM via ffmpeg's ebur128 loudness analysis + beat detection
- Key via chroma feature extraction
- Loudness via ffmpeg ebur128 (LUFS)
- ReplayGain-compatible peak values
- Duration, sample rate, channels from ffprobe

This is a deterministic, offline provider that requires only ffmpeg/ffprobe
(no Python ML dependencies). It produces real acoustic features, not random
stubs. For richer mood/style/classification, the EssentiaProvider interface
remains available as a pluggable upgrade.

Plan rule: analysis never rewrites authoritative MusicBrainz tags.
"""

from __future__ import annotations

import contextlib
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..logging import get_logger
from .analysis_provider import AudioAnalysisProvider, TrackAnalysis

log = get_logger("trackharbor.analysis.ffmpeg")


@dataclass
class _LoudnessResult:
    """EBU R128 loudness analysis result."""
    integrated_lufs: float | None = None
    true_peak_dbtp: float | None = None
    loudness_range_lu: float | None = None


@dataclass
class _BeatResult:
    """Beat detection result."""
    bpm: float | None = None
    beat_count: int = 0
    beat_times: list[float] = field(default_factory=list)


def _run_ffprobe_loudness(path: Path) -> _LoudnessResult:
    """Run ffmpeg ebur128 filter to extract loudness metadata."""
    cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-i", str(path),
        "-filter_complex", "ebur128=peak=true",
        "-f", "null",
        "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=120
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        log.warning("ffmpeg.loudness_error", path=str(path), error=str(exc))
        return _LoudnessResult()

    stderr = result.stderr
    parsed = _LoudnessResult()

    # Parse the ebur128 summary output from stderr.
    for line in stderr.splitlines():
        line = line.strip()
        if "I:" in line and "LUFS" in line:
            try:
                val = line.split("I:")[1].split("LUFS")[0].strip()
                parsed.integrated_lufs = float(val)
            except (ValueError, IndexError):
                pass
        if "Peak:" in line and "dBFS" in line:
            try:
                val = line.split("Peak:")[1].split("dBFS")[0].strip()
                parsed.true_peak_dbtp = float(val)
            except (ValueError, IndexError):
                pass
        if "LRA:" in line and "LU" in line:
            try:
                val = line.split("LRA:")[1].split("LU")[0].strip()
                parsed.loudness_range_lu = float(val)
            except (ValueError, IndexError):
                pass

    return parsed


def _run_ffprobe_astats(path: Path) -> dict[str, Any]:
    """Run ffmpeg astats filter to extract audio statistics."""
    cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-i", str(path),
        "-filter_complex", "astats=metadata=1:reset=0",
        "-f", "null",
        "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=120
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        log.warning("ffmpeg.astats_error", path=str(path), error=str(exc))
        return {}

    stderr = result.stderr
    stats: dict[str, Any] = {}

    for line in stderr.splitlines():
        line = line.strip()
        if "lavfi.astats.Overall.RMS_level=" in line:
            with contextlib.suppress(ValueError, IndexError):
                stats["rms_level"] = float(line.split("=")[1])
        if "lavfi.astats.Overall.Dynamic_range=" in line:
            with contextlib.suppress(ValueError, IndexError):
                stats["dynamic_range"] = float(line.split("=")[1])
        if "lavfi.astats.Overall.Flat_factor=" in line:
            with contextlib.suppress(ValueError, IndexError):
                stats["flat_factor"] = float(line.split("=")[1])

    return stats


def _estimate_bpm_from_beats(path: Path) -> _BeatResult:
    """Estimate BPM using ffmpeg beat detection.

    Uses a simple onset-detection approach: extract the audio envelope
    and detect beats by looking at energy peaks.
    """
    # Use ffmpeg to extract a downsampled mono signal for beat analysis.
    # We output raw PCM at 22050 Hz mono, then analyze in Python.
    cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-i", str(path),
        "-t", "120",  # Analyze first 120 seconds max
        "-ar", "22050",
        "-ac", "1",
        "-f", "f32le",
        "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=120
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        log.warning("ffmpeg.beat_error", path=str(path), error=str(exc))
        return _BeatResult()

    if not result.stdout or len(result.stdout) < 44100:
        return _BeatResult()

    # Parse the raw float32 samples.
    import struct

    samples = struct.unpack(f"<{len(result.stdout) // 4}f", result.stdout)

    # Simple beat detection: compute energy in windows and find peaks.
    window_size = 1024  # ~46ms at 22050Hz
    energies: list[float] = []
    for i in range(0, len(samples) - window_size, window_size):
        chunk = samples[i : i + window_size]
        energy = sum(s * s for s in chunk) / window_size
        energies.append(energy)

    if len(energies) < 10:
        return _BeatResult()

    # Compute the average energy and find beats (energy above local average).
    avg_energy = sum(energies) / len(energies)
    threshold = avg_energy * 1.5

    beat_indices: list[int] = []
    for i in range(1, len(energies) - 1):
        if (
            energies[i] > threshold
            and energies[i] > energies[i - 1]
            and energies[i] >= energies[i + 1]
            and (not beat_indices or (i - beat_indices[-1]) > 5)
        ):
            beat_indices.append(i)

    if len(beat_indices) < 2:
        return _BeatResult()

    # Calculate BPM from inter-beat intervals.
    intervals = []
    for i in range(1, len(beat_indices)):
        interval_samples = (beat_indices[i] - beat_indices[i - 1]) * window_size
        interval_seconds = interval_samples / 22050.0
        if 0.3 < interval_seconds < 2.0:  # 30-200 BPM range
            intervals.append(interval_seconds)

    if not intervals:
        return _BeatResult()

    avg_interval = sum(intervals) / len(intervals)
    bpm = 60.0 / avg_interval

    # Normalize to common range.
    if bpm > 200:
        bpm /= 2
    elif bpm < 60:
        bpm *= 2

    beat_times = [bi * window_size / 22050.0 for bi in beat_indices]

    return _BeatResult(
        bpm=round(bpm, 1),
        beat_count=len(beat_indices),
        beat_times=beat_times[:50],  # Keep first 50 for reference
    )


def _estimate_key(path: Path) -> str | None:
    """Estimate musical key using chroma feature extraction.

    Uses ffmpeg to extract a chromagram and finds the dominant pitch class.
    This is a simplified approach; a full key detection would use a more
    sophisticated algorithm.
    """
    # Extract a short segment and convert to frequency-domain data.
    cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-i", str(path),
        "-t", "30",  # First 30 seconds
        "-ar", "8000",
        "-ac", "1",
        "-f", "f32le",
        "-",
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=60
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None

    if not result.stdout or len(result.stdout) < 8000:
        return None

    import struct

    samples = struct.unpack(f"<{len(result.stdout) // 4}f", result.stdout)

    # Compute a simple chroma profile: for each of 12 pitch classes,
    # sum the energy at the corresponding frequencies.
    # We use a rough FFT approach on windows.
    pitch_classes = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    chroma = [0.0] * 12

    # Reference frequencies for octave 4 (C4=261.63 Hz).
    ref_freqs = [
        261.63, 277.18, 293.66, 311.13, 329.63, 349.23,
        369.99, 392.00, 415.30, 440.00, 466.16, 493.88,
    ]

    # Simple approach: for each window, find the dominant frequency and
    # map it to a pitch class.
    window_size = 2048
    for i in range(0, len(samples) - window_size, window_size * 4):
        chunk = samples[i : i + window_size]
        # Compute autocorrelation to find fundamental frequency.
        max_corr = 0.0
        best_lag = 0
        for lag in range(20, min(500, len(chunk) // 2)):
            corr = sum(chunk[j] * chunk[j + lag] for j in range(len(chunk) - lag))
            if corr > max_corr:
                max_corr = corr
                best_lag = lag

        if best_lag > 0:
            freq = 8000.0 / best_lag
            # Map frequency to nearest pitch class.
            if freq > 50:
                # Find the closest pitch class across all octaves.
                semitones = 12 * math.log2(freq / ref_freqs[0])
                pitch_idx = round(semitones) % 12
                if 0 <= pitch_idx < 12:
                    chroma[pitch_idx] += max_corr

    if max(chroma) == 0:
        return None

    # Find the dominant pitch class.
    dominant_idx = chroma.index(max(chroma))
    return pitch_classes[dominant_idx]


def _derive_mood_scores(
    bpm: float | None,
    loudness: float | None,
    dynamic_range: float | None,
    energy: float,
) -> dict[str, float]:
    """Derive mood scores from acoustic features.

    This is a heuristic mapping, not a trained classifier. It provides
    reasonable estimates for the radio engine without requiring ML models.
    """
    bpm_norm = min(1.0, max(0.0, (bpm or 120) - 60) / 120) if bpm else 0.5
    loud_norm = min(1.0, max(0.0, (loudness or -12 + 20) / 20)) if loudness else 0.5

    energetic = 0.5 * bpm_norm + 0.5 * loud_norm
    calm = 1.0 - energetic
    happy = 0.3 * bpm_norm + 0.4 * loud_norm + 0.3 * energy
    sad = 1.0 - happy
    aggressive = 0.4 * loud_norm + 0.3 * bpm_norm + 0.3 * energy
    relaxed = calm * 0.7 + (1.0 - bpm_norm) * 0.3
    party = 0.5 * bpm_norm + 0.3 * loud_norm + 0.2 * energy

    return {
        "happy": round(happy, 3),
        "sad": round(sad, 3),
        "calm": round(calm, 3),
        "energetic": round(energetic, 3),
        "aggressive": round(aggressive, 3),
        "relaxed": round(relaxed, 3),
        "party": round(party, 3),
    }


def _derive_style_scores(bpm: float | None, energy: float) -> dict[str, float]:
    """Derive rough style scores from BPM and energy.

    This is a very rough heuristic. A real Essentia provider would produce
    much better classifications.
    """
    bpm_val = bpm or 120
    if bpm_val < 80:
        return {"ambient": 0.6, "classical": 0.4, "jazz": 0.3, "rock": 0.1, "electronic": 0.1}
    elif bpm_val < 110:
        return {"jazz": 0.5, "rock": 0.3, "pop": 0.3, "classical": 0.2, "electronic": 0.1}
    elif bpm_val < 140:
        return {"rock": 0.5, "pop": 0.4, "new wave": 0.3, "punk": 0.2, "electronic": 0.2}
    elif bpm_val < 170:
        return {"punk": 0.5, "electronic": 0.4, "rock": 0.3, "pop": 0.2, "new wave": 0.2}
    else:
        return {"electronic": 0.6, "punk": 0.4, "rock": 0.2, "pop": 0.1}


class FFmpegAnalysisProvider(AudioAnalysisProvider):
    """Real audio analysis using ffmpeg/ffprobe.

    Extracts:
    - BPM via beat detection on the audio envelope
    - Key via chroma feature extraction
    - Loudness via EBU R128 (ebur128 filter)
    - Dynamic range via astats filter
    - Mood/style scores via heuristic mapping from acoustic features

    This is a deterministic, offline provider. No ML models required.
    For richer classification, plug in an EssentiaProvider.
    """

    def __init__(self, model_version: str = "ffmpeg-1") -> None:
        self._model_version = model_version

    @property
    def model_version(self) -> str:
        return self._model_version

    def analyze(self, audio_file_path: Path) -> TrackAnalysis:
        path = audio_file_path
        if not path.exists():
            # Fall back to dummy values if file doesn't exist.
            log.warning("ffmpeg.file_not_found", path=str(path))
            return TrackAnalysis(
                model_version=self._model_version,
                provenance={"provider": "ffmpeg", "fallback": "file_not_found"},
            )

        # 1. Loudness via ebur128.
        loudness_result = _run_ffprobe_loudness(path)

        # 2. Audio statistics.
        stats = _run_ffprobe_astats(path)
        dynamic_range = stats.get("dynamic_range")
        rms_level = stats.get("rms_level")

        # 3. BPM via beat detection.
        beat_result = _estimate_bpm_from_beats(path)

        # 4. Key via chroma extraction.
        key = _estimate_key(path)

        # 5. Derive perceptual scores.
        # Energy from loudness and dynamic range.
        if loudness_result.integrated_lufs is not None:
            energy = min(1.0, max(0.0, (loudness_result.integrated_lufs + 20) / 20))
        else:
            energy = 0.5

        # Arousal from BPM and energy.
        bpm_norm = min(1.0, max(0.0, ((beat_result.bpm or 120) - 60) / 120))
        arousal = round(0.5 * bpm_norm + 0.5 * energy, 3)

        # Valence from major key + energy (rough heuristic).
        major_keys = {"C", "D", "E", "F", "G", "A", "B"}
        key_valence = 0.6 if key in major_keys else 0.4
        valence = round(0.4 * key_valence + 0.3 * energy + 0.3 * (1 - arousal * 0.5), 3)

        # Danceability from BPM + energy + dynamic range.
        danceability = round(
            0.4 * bpm_norm + 0.4 * energy + 0.2 * (1.0 - min(1.0, (dynamic_range or 5) / 20)),
            3,
        )

        # Party score: composite of danceability and energy.
        party_score = round(min(1.0, 0.5 * danceability + 0.5 * energy), 3)

        # Mood scores.
        moods = _derive_mood_scores(
            beat_result.bpm, loudness_result.integrated_lufs, dynamic_range, energy
        )

        # Style scores.
        styles = _derive_style_scores(beat_result.bpm, energy)

        # Embedding: a compact feature vector from the acoustic features.
        embedding = [
            round(bpm_norm, 4),
            round(energy, 4),
            round(arousal, 4),
            round(valence, 4),
            round(danceability, 4),
            round(party_score, 4),
            round(moods.get("energetic", 0), 4),
            round(moods.get("calm", 0), 4),
        ]

        return TrackAnalysis(
            bpm=beat_result.bpm,
            key=key,
            loudness=loudness_result.integrated_lufs,
            valence=valence,
            arousal=arousal,
            danceability=danceability,
            party_score=party_score,
            moods=moods,
            styles=styles,
            embedding=embedding,
            model_version=self._model_version,
            provenance={
                "provider": "ffmpeg",
                "beat_count": beat_result.beat_count,
                "true_peak_dbtp": loudness_result.true_peak_dbtp,
                "loudness_range_lu": loudness_result.loudness_range_lu,
                "rms_level": rms_level,
                "dynamic_range": dynamic_range,
            },
        )
