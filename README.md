# Pronunciation practice

A single-page tool for practising Spanish pronunciation. Pick a word or phrase, hear an ElevenLabs reference, say it yourself, then compare the two: by ear (reference, then you), on wideband spectrograms with pitch lines, and on a pitch chart where both voices are measured in semitones from their own median.

## Using it

Open the GitHub Pages site, or serve the folder locally:

```
python3 -m http.server 8000      # then open http://localhost:8000/
```

The microphone only works over HTTPS or on `localhost`. A file opened straight from disk usually can't get it.

Keys: Space start or try again · B reference then you · R reference · Y you · A reference–you–reference · ← → previous or next item.

## Files

| File | What it is |
|---|---|
| `app.html` | The page: HTML, CSS and JS. `__DATA__` is replaced by `build.py`. |
| `index.html` | The built page that Pages serves. Rebuild and commit it after every change. |
| `items.json` | The words and phrases, grouped, each with a note on what it practises. |
| `gen_audio.py` | Fetches each item from ElevenLabs (cached in `raw/`), trims and level-matches it into `clips/`, writes `manifest.json`. |
| `build.py` | Inlines every clip into `index.html` as a data URI. |
| `tests/e2e.py` | Headless Chrome test with a fake microphone. |

## Changing things

- **Words and phrases:** edit `items.json`, then `ELEVENLABS_API_KEY=… python3 gen_audio.py` and `python3 build.py`. Only items not already in `raw/` are fetched. Clip names follow the item order, so everything is regenerated from the cache each time.
- **The page:** edit `app.html`, then `python3 build.py` and `python3 tests/e2e.py`.
- Python needs `pip install -r requirements.txt` and ffmpeg on the path; the test also needs Chrome (`CHROME=/path/to/chrome` if it isn't at `/usr/bin/google-chrome`).

## How it works

- **Recording:** a ScriptProcessor on the raw microphone signal, with echo cancellation, noise suppression and automatic gain turned off so the spectrogram shows what was actually said. The noise floor is estimated from the first ~170 ms and then tracked as a running minimum. Speech starts after three 21 ms chunks above four times the noise floor, and recording stops after 0.9 s of quiet. It gives up after 6 s without speech, and caps a take at 2.5× the reference length plus 1.5 s, counted from when speech starts.
- **The "speak now" beep:** recording starts 130 ms after the beep plus the device's reported output latency (capped at 0.4 s). Phone speakers and Bluetooth can still deliver the beep into the recording, so any chunk before speech with more than 70% of its energy at the beep frequency (880 Hz, measured with a Goertzel filter) is dropped, along with the next 50 ms. The beep scores about 1.0 on this measure; speech in the reference clips never goes above 0.34. The e2e test's fake microphone includes a beep before the speech to cover this.
- **Trimming:** takes (in the page) and references (in `gen_audio.py`) use the same rule, so lengths and timing compare fairly: 10 ms frames, threshold = max(noise floor + 9 dB, peak − 42 dB), 100 ms kept before and 150 ms after. Both are then set to about −20 dBFS of active speech.
- **Spectrogram:** resampled to 16 kHz, 6 ms Gaussian window, 2 ms hop, 512-point FFT, 0.95 pre-emphasis, 50 dB range below each clip's maximum. Top frequency 5 or 8 kHz, with dotted guide lines at each kHz label, and fainter ones halfway between, for comparing formant heights between the two panels (the half-kHz lines matter most for F1, which mostly lies below 1 kHz).
- **Pitch:** YIN with a 25 ms window, 10 ms hop, 60–500 Hz and threshold 0.15. Octave errors are fixed by continuity within each voiced run. An earlier version corrected against the whole-utterance median, which flattened question rises, so don't go back to that. Runs shorter than 40 ms are dropped, then a 3-point median is applied.
- **Pitch tab:** semitones from each speaker's median pitch. By default each contour is stretched between its first and last voiced frame.
- **Why a plain page rather than a Claude artifact:** the artifact viewer blocks microphone access.

TTS references aren't always native-like. For example, Martin says *Tienes hambre.* at a higher pitch (≈154 Hz) than *¿Tienes hambre?* (≈108 Hz). That has been checked against an independent cepstral estimate, so it's the audio, not the tracker.
