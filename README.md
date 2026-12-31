# tts-extra-speech

Finds speech in a synthesised recording that is not in its script.

Text-to-speech models sometimes add words that nobody wrote. Comparing the script with a transcript is not enough, because Whisper may skip the added phrase in a long track. This tool looks from the other side: every loud stretch of the recording must be explained by a word of the script.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and `ffmpeg`.

```bash
uv run tts-extra-speech voice.wav --text "Two plus two is four."
uv run tts-extra-speech voice.wav --script voice.txt --lang ru
```

The first run downloads the Whisper model `small`. `--model large-v3` is slower and more exact.

| Exit code | Meaning |
|---|---|
| 0 | nothing extra found |
| 1 | extra speech, with times |
| 2 | could not be checked |

## How it works

1. Recognise the recording with word times and align it with the script.
2. Mark the time of every matched word as explained.
3. Recognise each remaining loud stretch on its own and compare it with the nearby script.

## Limits

- I checked this version on a synthetic English voice: a clean file passed, and an inserted phrase was found with its time. The Russian mode has unit tests only.
- It finds added speech. It does not judge pronunciation or stress, and a missing word is not its main target.
- Very short sounds under about 0.15 s are ignored.

## Tests

`uv run pytest`

## Licence

[MIT](LICENSE). The speech recognition is [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Much of the code was written by AI coding agents (Claude Code and Codex) under my direction.

## По-русски

Проверяет озвучку, сделанную нейросетью: нет ли в записи слов, которых нет в тексте. Русский включается ключом `--lang ru`; на настоящих русских записях эта версия ещё не проверена.
