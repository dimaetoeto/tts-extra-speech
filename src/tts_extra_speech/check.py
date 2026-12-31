"""Finds audible speech in a recording that no word of the script accounts for.

A plain text comparison is not enough: inside a long track Whisper tends to skip an inserted phrase.
Loudness does not lie, so the search goes the other way round:

1. recognise the track with word times and align it with the script;
2. mark the time of every matched word as explained;
3. take each remaining audible stretch, recognise it on its own and compare it with the nearby script.
"""
from __future__ import annotations

import array
import contextlib
import math
import os
import subprocess
import tempfile
import wave
from difflib import SequenceMatcher
from typing import Any

import numpy as np

from .words import norm_words

RATE = 16000  # every input is converted to this sample rate
FRAME = 0.02  # step of the loudness curve, seconds
LOUD_DB = -42.0  # louder than this is audible
GUARD = 0.10  # margin around a matched word, seconds
MIN_LEN = 0.14  # shorter stretches are ignored, seconds
MIN_PEAK = -36.0  # quieter stretches are ignored, dBFS
PAD = 0.30  # margin when a stretch is recognised on its own, seconds
MERGE_GAP = 0.25  # a shorter pause joins two stretches, seconds
WINDOW = 8  # script words on both sides that a stretch is compared with
FUZZ = 0.86  # similarity at which a heard word counts as a script word
FUZZ_LONG = 0.80  # the same for words of nine letters and more
MIN_STRAY = 3  # shorter scraps are not evidence
MIN_SOLO = 0.45  # a single foreign word in a shorter stretch is a recognition slip
MIN_PER_WORD = 0.12  # nobody speaks faster than this, seconds per word
COVERAGE_MIN = 0.85  # below this share of matched script words the result is not reliable

DEFAULT_MODEL = "small"
_MODELS: dict[str, Any] = {}
_RU_PREPOSITIONS = ("от", "до", "на", "по", "за", "из", "под", "над", "при", "про", "без", "для", "через",
                    "перед", "около", "после", "в", "с", "к", "у", "о", "и", "не", "но", "а")


class SpeechCheckError(RuntimeError):
    """The check could not be carried out: no ffmpeg, unreadable file, empty script."""


def _is_ready(path: str) -> bool:
    try:
        with wave.open(path) as f:
            return (f.getnchannels(), f.getframerate(), f.getsampwidth(), f.getcomptype()) == (1, RATE, 2, "NONE")
    except (wave.Error, EOFError, OSError):
        return False


@contextlib.contextmanager
def _pcm(path: str):
    """The input as mono 16 kHz WAV: the file itself if it already is one, else a temporary copy."""
    if _is_ready(path):
        yield path
        return
    handle, copy = tempfile.mkstemp(suffix=".wav")
    os.close(handle)
    try:
        try:
            result = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", str(RATE), copy], capture_output=True, text=True)
        except FileNotFoundError as error:
            raise SpeechCheckError("ffmpeg is not installed") from error
        if result.returncode:
            raise SpeechCheckError(f"ffmpeg could not read {path}: {result.stderr.strip()[:200]}")
        yield copy
    finally:
        os.unlink(copy)


def _loudness(data: array.array) -> list[float]:
    step = int(RATE * FRAME)
    out = []
    for i in range(0, len(data) - step + 1, step):
        rms = math.sqrt(sum(float(x) * x for x in data[i:i + step]) / step) / 32768.0
        out.append(20 * math.log10(rms) if rms > 1e-9 else -120.0)
    return out


def _model(size: str) -> Any:
    if size not in _MODELS:
        from faster_whisper import WhisperModel

        _MODELS[size] = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=4)
    return _MODELS[size]


def _samples(data: array.array) -> np.ndarray:
    return np.asarray(data, dtype=np.float32) / 32768.0


def recognise_words(data: array.array, lang: str, size: str) -> list[dict]:
    segments, _ = _model(size).transcribe(_samples(data), language=lang, beam_size=5, word_timestamps=True, condition_on_previous_text=False, vad_filter=False)
    return [{"w": w.word.strip(), "s": w.start, "e": w.end} for s in segments for w in (s.words or [])]


def recognise_stretch(data: array.array, start: float, end: float, lang: str, size: str) -> str:
    """A short piece on its own: here Whisper reads what it skipped inside the long track."""
    piece = data[max(0, int((start - PAD) * RATE)):min(len(data), int((end + PAD) * RATE))]
    segments, _ = _model(size).transcribe(_samples(piece), language=lang, beam_size=5, condition_on_previous_text=False, vad_filter=False)
    return " ".join(s.text for s in segments).strip()


def _unexplained(loudness: list[float], explained: list[bool]) -> list[tuple[int, int]]:
    raw, start = [], None
    for i, db in enumerate(loudness + [-120.0]):
        hot = db > LOUD_DB and not (i < len(explained) and explained[i])
        if hot and start is None:
            start = i
        elif not hot and start is not None:
            raw.append((start, i))
            start = None
    merged: list[list[int]] = []
    for a, b in raw:
        if merged and (a - merged[-1][1]) * FRAME < MERGE_GAP and not any(explained[merged[-1][1]:a]):
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if (b - a) * FRAME >= MIN_LEN and max(loudness[a:b]) >= MIN_PEAK]


def _close(word: str, window: set[str]) -> bool:
    cutoff = FUZZ_LONG if len(word) >= 9 else FUZZ
    return word in window or any(SequenceMatcher(None, word, other).ratio() >= cutoff for other in window)


def _foreign_words(heard: str, window: set[str], lang: str) -> list[str]:
    out = []
    for word in norm_words(heard, lang):
        if len(word) < MIN_STRAY or _close(word, window):
            continue
        # Russian recognition often glues a preposition to the next word
        if lang == "ru" and any(len(word) > len(p) + 2 and word.startswith(p) and _close(word[len(p):], window) for p in _RU_PREPOSITIONS):
            continue
        out.append(word)
    return out


def analyse(audio: str, script_text: str, lang: str = "en", model: str = DEFAULT_MODEL, strict: bool = False) -> dict:
    """Compares a recording with its script. With `strict` every unexplained audible stretch is reported."""
    script = norm_words(script_text, lang)
    if not script:
        raise SpeechCheckError("the script has no words")
    with _pcm(audio) as path:
        with wave.open(path) as f:
            data = array.array("h", f.readframes(f.getnframes()))
    words = recognise_words(data, lang, model)

    heard = [(parts[0], w) for w in words if (parts := norm_words(w["w"], lang))]
    matched: list[tuple[dict, int]] = []
    missing, misheard = [], []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, script, [h for h, _ in heard], autojunk=False).get_opcodes():
        if tag == "equal":
            matched += [(heard[j1 + k][1], i1 + k) for k in range(j2 - j1)]
        elif tag == "delete":
            missing.append(" ".join(script[i1:i2]))
        else:
            misheard.append({"script": " ".join(script[i1:i2]), "heard": " ".join(h for h, _ in heard[j1:j2])})

    loudness = _loudness(data)
    explained = [False] * len(loudness)
    for w, _ in matched:
        for i in range(max(0, int((w["s"] - GUARD) / FRAME)), min(len(explained), int((w["e"] + GUARD) / FRAME) + 1)):
            explained[i] = True

    extra = []
    for a, b in _unexplained(loudness, explained):
        start, end = round(a * FRAME, 2), round(b * FRAME, 2)
        before = max((i for w, i in matched if w["e"] <= start), default=0)
        after = min((i for w, i in matched if w["s"] >= end), default=len(script))
        window = set(script[max(0, before - WINDOW):after + WINDOW])
        said = recognise_stretch(data, start, end, lang, model)
        foreign = _foreign_words(said, window, lang)
        if foreign and (end - start) / len(foreign) < MIN_PER_WORD or len(foreign) == 1 and end - start < MIN_SOLO:
            foreign = []
        if foreign or strict:
            extra.append({"start": start, "end": end, "peak_db": round(max(loudness[a:b]), 1), "heard": said, "foreign": foreign})

    coverage = round(len(matched) / len(script), 3)
    status = "ok" if not extra else "extra" if coverage >= COVERAGE_MIN else "unreliable"
    return {"audio": audio, "status": status, "coverage": coverage, "duration": round(len(data) / RATE, 2), "model": model,
            "extra": extra, "missing": missing, "misheard": misheard}
