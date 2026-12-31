"""tts-extra-speech AUDIO [--script FILE | --text TEXT] [--lang en|ru]"""
import argparse
import json
import pathlib
import re
import sys

from .check import DEFAULT_MODEL, SpeechCheckError, analyse


def read_script(path: pathlib.Path) -> str:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() != ".srt":
        return text
    return " ".join(line for line in text.splitlines() if line.strip() and "-->" not in line and not re.fullmatch(r"\s*\d+\s*", line))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tts-extra-speech", description="Finds speech in a recording that is not in its script.")
    parser.add_argument("audio", help="any audio or video file that ffmpeg can read")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--script", type=pathlib.Path, help=".txt or .srt; by default the file next to the audio with the same name")
    source.add_argument("--text", help="the script itself")
    parser.add_argument("--lang", choices=["en", "ru"], default="en")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Whisper model, {DEFAULT_MODEL} by default; large-v3 is slower and more exact")
    parser.add_argument("--strict", action="store_true", help="report every audible stretch without a matching script word")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    audio = pathlib.Path(args.audio)
    script = args.script or next((p for p in (audio.with_suffix(".srt"), audio.with_suffix(".txt")) if p.exists()), None)
    try:
        if not audio.exists():
            raise SpeechCheckError(f"no such file: {audio}")
        if args.text is None and script is None:
            raise SpeechCheckError("no script: use --text or --script")
        report = analyse(str(audio), args.text if args.text is not None else read_script(script), args.lang, args.model, args.strict)
    except (SpeechCheckError, OSError) as error:
        print(f"not checked: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{audio.name}: {report['status']}, {report['duration']} s, {report['coverage']:.0%} of the script recognised")
        for e in report["extra"]:
            print(f"  extra speech {e['start']:.2f}-{e['end']:.2f} s, peak {e['peak_db']} dB: {e['heard']!r}, not in the script: {' '.join(e['foreign']) or '-'}")
        for text in report["missing"][:6]:
            print(f"  warning, not heard: {text}")
        for pair in report["misheard"][:6]:
            print(f"  warning, heard differently: {pair['script']!r} -> {pair['heard']!r}")
    return 1 if report["status"] == "extra" else 0


if __name__ == "__main__":
    sys.exit(main())
