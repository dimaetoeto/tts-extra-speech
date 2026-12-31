"""The logic is tested with a stand-in for speech recognition, so no model is needed."""
import array
import wave

import pytest

from tts_extra_speech import check, norm_words
from tts_extra_speech.cli import main, read_script

SAID = [("we", 0.0, 0.2), ("take", 0.25, 0.45), ("the", 0.5, 0.6), ("derivative", 0.65, 1.0)]


@pytest.fixture
def run(tmp_path, monkeypatch):
    def go(script, burst=True, said=SAID, stretch="", **options):
        path = tmp_path / "a.wav"
        data = array.array("h", [0]) * int(2.2 * check.RATE)
        for start, end in [(0.0, 1.0)] + [(1.2, 1.9)] * burst:
            for i in range(int(start * check.RATE), int(end * check.RATE)):
                data[i] = 6000 if (i // 8) % 2 else -6000
        with wave.open(str(path), "w") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(check.RATE)
            f.writeframes(data.tobytes())
        monkeypatch.setattr(check, "recognise_words", lambda *a: [{"w": w, "s": s, "e": e} for w, s, e in said])
        monkeypatch.setattr(check, "recognise_stretch", lambda *a: stretch)
        report = check.analyse(str(path), script, **options)
        assert path.exists()
        return report
    return go


def test_extra_speech_is_found_with_its_time(run):
    r = run("we take the derivative", stretch="five plus ten")
    assert r["status"] == "extra"
    assert 1.0 <= r["extra"][0]["start"] <= 1.3 and 1.8 <= r["extra"][0]["end"] <= 2.1


def test_ordered_speech_passes(run):
    r = run("we take the derivative and simplify", said=SAID + [("and", 1.2, 1.45), ("simplify", 1.5, 1.9)])
    assert r["status"] == "ok" and not r["missing"]


def test_missing_word_is_only_a_warning(run):
    r = run("we take the derivative and simplify", burst=False)
    assert r["status"] == "ok" and r["missing"] == ["and simplify"]


def test_script_word_without_a_time_is_not_extra(run):
    assert run("we take the derivative and simplify", stretch="and simplify")["status"] == "ok"


def test_poor_recognition_is_marked_unreliable(run):
    r = run("we take the derivative and then simplify the whole expression carefully step by step", stretch="five plus ten")
    assert r["status"] == "unreliable"


def test_strict_reports_any_stretch(run):
    assert run("we take the derivative and simplify", stretch="and simplify", strict=True)["extra"]


def test_words():
    assert norm_words("Don't add 25!", "en") == ["dont", "add", "twenty", "five"]
    assert norm_words("не больше ста восьми", "ru") == norm_words("не больше 108", "ru")
    assert norm_words("логар+ифм", "ru") == ["логарифм"]


def test_subtitles(tmp_path):
    p = tmp_path / "a.srt"
    p.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello there\n\n2\n00:00:01,000 --> 00:00:02,000\nfriend\n", encoding="utf-8")
    assert read_script(p) == "Hello there friend"


def test_no_file():
    assert main(["nothing.wav", "--text", "a"]) == 2
