"""End-to-end test of index.html in headless Chrome with a fake microphone.

Checks: full listen/record/compare cycle (three takes), take length and pitch median
match the reference when the "mic" plays the reference back, A-B and A-B-A playback
order, a silent mic, a denied mic, keyboard navigation and no page errors.
Screenshots go to tests/out/.

Needs: pip install playwright numpy; ffmpeg; Chrome (set CHROME if not /usr/bin/google-chrome).
Usage: python3 build.py && python3 tests/e2e.py
"""
import asyncio, os, pathlib, subprocess, sys

import numpy as np
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
PAGE = (ROOT / "index.html").as_uri()
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")
SR = 48000
ITEM = 18  # "¿Tienes hambre?" (Martin): the fake mic plays this clip back
failures = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok: failures.append(what)


def fake_mic(path, clip=None):
    rng = np.random.default_rng(1)
    sil = lambda s: rng.normal(0, 0.0008, int(SR * s)).astype(np.float32)
    parts = [sil(4.0)]
    if clip:
        b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                           capture_output=True, check=True).stdout
        x = np.frombuffer(b, np.int16).astype(np.float32) / 32768 * 0.4
        # The page's 880 Hz "speak now" beep leaking into the mic 0.6 s before speech, as on a phone speaker.
        # The loop is mostly pre-beep silence, so most takes start recording before the beep.
        t = np.arange(int(SR * 0.08)) / SR
        beep = (0.3 * np.sin(2 * np.pi * 880 * t) * np.minimum(1, np.minimum(t, 0.08 - t) / 0.01)).astype(np.float32)
        parts = [sil(3.5), beep + sil(0.08)[:len(beep)], sil(0.6), x + sil(len(x) / SR)[:len(x)], sil(1.2)]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s16le", str(path)],
                   input=np.concatenate(parts).tobytes(), check=True)


async def launch(p, wav=None, allow=True):
    args = ["--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"]
    if allow: args.append("--use-fake-ui-for-media-stream")
    if wav: args.append(f"--use-file-for-fake-audio-capture={wav}")
    return await p.chromium.launch(executable_path=CHROME, args=args)


async def open_page(br, errs, **kw):
    pg = await br.new_page(viewport={"width": 1000, "height": 1000}, **kw)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.add_init_script("window.__starts=[];const o=AudioBufferSourceNode.prototype.start;"
                             "AudioBufferSourceNode.prototype.start=function(...a){window.__starts.push(+this.buffer.duration.toFixed(2));return o.apply(this,a)}")
    await pg.goto(PAGE)
    return pg


async def ref_ready(pg):
    await pg.wait_for_function("document.querySelector('#refInfo').textContent.includes(' s')", timeout=15000)


async def main():
    speech, silence = OUT / "fakemic_speech.wav", OUT / "fakemic_silence.wav"
    fake_mic(speech, ROOT / "clips" / f"Martin_{ITEM:02d}.mp3"); fake_mic(silence)
    async with async_playwright() as p:
        # 1. full cycle with the reference played into the mic
        br = await launch(p, speech); errs = []
        pg = await open_page(br, errs)
        await pg.select_option("#item", str(ITEM)); await ref_ready(pg)
        check(await pg.is_disabled("#ab"), "A-B disabled before any take")
        ref = float((await pg.text_content("#refInfo")).split("·")[1].split()[0])
        for k in range(3):
            await pg.click("#go"); await asyncio.sleep(0.3)
            await pg.wait_for_function("['done','idle'].includes(document.body.dataset.phase)", timeout=30000)
            info = await pg.text_content("#youInfo")
            take = float(info.split("·")[1].split()[0]) if "·" in info else 0
            check(abs(take - ref) < 0.1, f"take {k + 1} length {take:.2f} s vs reference {ref:.2f} s")
        check(not await pg.is_disabled("#ab"), "A-B enabled after a take")
        for sel, n in [("#ab", 2), ("#bAba", 3)]:
            await pg.evaluate("window.__starts=[]"); await pg.click(sel); await asyncio.sleep(1.2 * n + 0.5)
            s = await pg.evaluate("window.__starts")
            check(len(s) == n and s[0] == s[-1] if n == 3 else len(s) == 2, f"{sel} plays {n} clips: {s}")
        await pg.screenshot(path=str(OUT / "spectrogram.png"), full_page=True)
        await pg.click("#tPitch"); await asyncio.sleep(0.3)
        meds = [int(t.split("median ")[1].split()[0]) for t in (await pg.text_content("#legend")).split("Hz")[:2]]
        check(abs(meds[0] - meds[1]) <= 3, f"pitch medians match: {meds}")
        await pg.screenshot(path=str(OUT / "pitch.png"))
        await pg.keyboard.press("ArrowRight"); await asyncio.sleep(0.2)
        check(await pg.eval_on_selector("#item", "e => +e.value") == ITEM + 1, "right arrow moves to the next item")
        await pg.set_viewport_size({"width": 380, "height": 900}); await asyncio.sleep(0.3)
        await pg.screenshot(path=str(OUT / "narrow.png"), full_page=True)
        check(not errs, f"no page errors {errs}"); await br.close()
        # 2. silent mic
        br = await launch(p, silence); errs = []
        pg = await open_page(br, errs); await ref_ready(pg)
        await pg.keyboard.press("Space")
        await pg.wait_for_function("document.querySelector('#status').classList.contains('err')", timeout=20000)
        check("hear anything" in await pg.text_content("#status"), "silent mic reports nothing heard")
        await br.close()
        # 3. microphone permission denied
        br = await launch(p, allow=False)
        cx = await br.new_context(permissions=[]); pg = await cx.new_page(); await pg.goto(PAGE); await ref_ready(pg)
        await pg.click("#go")
        await pg.wait_for_function("document.querySelector('#status').classList.contains('err')", timeout=10000)
        check("blocked" in await pg.text_content("#status"), "denied mic shows the blocked message")
        await br.close()
    print(f"\n{len(failures)} failure(s)" if failures else "\nall passed")
    sys.exit(1 if failures else 0)


asyncio.run(main())
