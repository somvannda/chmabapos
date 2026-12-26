"""Film the one-minute guide videos from the real app.

    pip install playwright opencv-python-headless kokoro-onnx soundfile numpy
    python apps/web/scripts/guide-videos/film.py ring-up-your-first-sale

Add ``--dry`` to run a scene and save one checking sheet instead of filming, or
``--time`` to print its length.

Needs the local API and web dev server plus the demo seed
(``chmabapos_api/scripts/seed_guides_demo.py``) and ffmpeg. The voice is the
open Kokoro model; set KOKORO_DIR to the folder holding ``kokoro-v1.0.onnx`` and
``voices-v1.0.bin`` (github.com/thewh1teagle/kokoro-onnx releases).

Each video is a list of beats in ``scenes.py``. A beat says one sentence, points
at one real control and does one thing. The screen is captured before and after,
so nothing is mocked up: when a screen changes, film the guide again.

Every action happens just after its sentence ends, and where it happens is written
to ``<slug>.json``. That is what "Try it yourself" uses: the player stops there and
waits for the viewer to tap the same spot.

Output, in ``apps/web/public/guide-videos/``: ``<slug>.mp4``, ``.jpg`` (poster),
``.json`` (where to tap, and when), ``.en.vtt`` and ``.km.vtt``.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

import cv2
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro
from playwright.async_api import Page, async_playwright

APP = os.environ.get("GUIDE_APP", "http://localhost:5173")
API = os.environ.get("GUIDE_API", "http://127.0.0.1:8001/api/v1")
OUT = Path(__file__).resolve().parents[2] / "public" / "guide-videos"
FPS = 30
SCREEN = (1280, 720)  # CSS pixels the app is laid out in
W, H = 1600, 900  # video size
SCALE = 2  # captured at 2560x1440 so a zoomed shot stays sharp
RATE = 24000
LEAD, TAIL = 0.15, 0.35  # silence around each sentence
ACT = 0.75  # time to see the result of a click


@dataclass
class Beat:
    say: str
    km: str
    # The control to point at, and what to do with it.
    target: Callable[[Page], Any] | None = None
    act: Callable[[Page], Awaitable[None]] | None = None
    click: bool = True
    zoom: float = 1.0
    typed: str | Callable[[], str] | None = None
    settle: int = 700
    card: str | None = None  # HTML title card instead of the app
    hold: float = 0.0  # extra seconds after the sentence


@dataclass
class Scene:
    email: str
    password: str
    beats: list[Beat]
    start: str = "dashboard"
    prepare: Callable[[Callable], None] | None = None
    signed_out: bool = False
    watch: Callable[[Page], None] | None = None  # attach listeners before the first beat


@dataclass
class Shot:
    before: np.ndarray
    frames: list[np.ndarray] = field(default_factory=list)
    box: tuple[float, float, float, float] | None = None
    typed: str | None = None

    @property
    def pace(self) -> int:
        """Video frames per typed character: readable for a price, brisk for an address."""
        return max(1, min(4, 44 // max(1, len(self.typed or ""))))


def call(method: str, path: str, token: str | None = None, store: str | None = None, body: Any = None) -> Any:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if store:
        headers["X-Store-ID"] = store
    request = urllib.request.Request(API + path, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request) as response:
        data = response.read()
    return json.loads(data) if data else None


async def picture(page: Page) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(await page.screenshot(type="png"), np.uint8), cv2.IMREAD_COLOR)


async def perform(scene: Scene) -> list[Shot]:
    token = None
    if not scene.signed_out:
        token = call("POST", "/auth/login", body={"email": scene.email, "password": scene.password})["access_token"]
        call("PATCH", "/auth/me/preferences", token, body={"preferences": {"setup_journey_dismissed": True}})
    if scene.prepare:
        store = call("GET", "/workspaces/current", token)["store"]["id"]
        scene.prepare(lambda method, path, body=None: call(method, path, token, store, body))
    shots: list[Shot] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        context = await browser.new_context(viewport={"width": SCREEN[0], "height": SCREEN[1]}, device_scale_factor=SCALE, timezone_id="Asia/Phnom_Penh")
        if token:
            await context.add_init_script(f"localStorage.setItem('chmaba.access_token', {json.dumps(token)})")
        page = await context.new_page()
        page.set_default_timeout(6000)
        if scene.watch:
            scene.watch(page)
        await page.goto(f"{APP}/{scene.start}" if scene.signed_out else f"{APP}/{scene.email.split('@')[0]}/{scene.start}")
        await page.wait_for_timeout(2500)
        # The help button floats over the page and is not part of any lesson. The app is
        # one page, so the rule lasts for the whole film.
        await page.add_style_tag(content="[data-coach-overlay], [data-coach-pill] { display: none !important } button:has(> svg) { caret-color: transparent } [aria-label='Ask the assistant'] { visibility: hidden !important } [data-setup-reminder], .animate-fade-up.fixed { display: none !important }")
        card_page = await context.new_page()
        await card_page.goto(f"{APP}/guides")
        await card_page.wait_for_timeout(1200)
        for number, beat in enumerate(scene.beats, 1):
            try:
                await one(page, card_page, number, beat, shots)
            except Exception as error:
                await page.screenshot(path="/tmp/guide-video-error.png")
                raise SystemExit(f"beat {number} ({beat.say}): {str(error).splitlines()[0]}")
        await browser.close()
    return shots


async def one(page: Page, card_page: Page, number: int, beat: Beat, shots: list[Shot]) -> None:
    if beat.card:
        await card_page.evaluate("html => { document.body.innerHTML = html }", beat.card)
        await card_page.evaluate("document.fonts.ready")
        await card_page.wait_for_timeout(300)
        shots.append(Shot(before=await picture(card_page)))
        return
    await page.bring_to_front()
    shot = Shot(before=await picture(page))
    if beat.target:
        locator = beat.target(page)
        await locator.scroll_into_view_if_needed()
        await page.wait_for_timeout(200)
        shot.before = await picture(page)
        area = await locator.bounding_box()
        assert area, f"beat {number}: nothing to point at"
        shot.box = (area["x"], area["y"], area["width"], area["height"])
        if beat.typed is not None:
            shot.typed = beat.typed() if callable(beat.typed) else beat.typed
            if await locator.get_attribute("type") == "date":
                await locator.click(position={"x": 14, "y": area["height"] / 2})  # month, day, year: digits only
            else:
                await locator.click(click_count=3)
            for character in shot.typed:
                await page.keyboard.type(character)
                await page.wait_for_timeout(40)
                shot.frames.append(await picture(page))
            if beat.settle != 700:
                await page.wait_for_timeout(beat.settle)
                shot.frames.append(await picture(page))
        elif beat.click and not beat.act:
            await locator.click()
    if beat.act:
        await beat.act(page)
    if beat.act or (beat.target and beat.click and beat.typed is None):
        await page.wait_for_timeout(beat.settle)
        # Move the real pointer away so no hover style is filmed.
        await page.mouse.move(2, 2)
        await page.wait_for_timeout(120)
        shot.frames.append(await picture(page))
    shots.append(shot)


def ease(value: float) -> float:
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def view_for(shot: Shot, zoom: float) -> tuple[float, float, float]:
    """(zoom, centre x, centre y) in CSS pixels, kept inside the screen."""
    if not shot.box or zoom <= 1:
        return 1.0, SCREEN[0] / 2, SCREEN[1] / 2
    x, y, width, height = shot.box
    half_w, half_h = SCREEN[0] / zoom / 2, SCREEN[1] / zoom / 2
    return zoom, min(max(x + width / 2, half_w), SCREEN[0] - half_w), min(max(y + height / 2, half_h), SCREEN[1] - half_h)


def matrix(view: tuple[float, float, float]) -> np.ndarray:
    zoom, cx, cy = view
    scale = W / SCREEN[0] * zoom / SCALE
    return np.float32([[scale, 0, W / 2 - cx * SCALE * scale], [0, scale, H / 2 - cy * SCALE * scale]])


ARROW = np.array([[0, 0], [0, 34], [8, 27], [14, 41], [20, 38.5], [14.5, 25], [25, 25]], np.float32)


def draw_pointer(frame: np.ndarray, x: float, y: float) -> None:
    points = np.round((ARROW * 1.25 + [x, y]) * 16).astype(np.int32)
    cv2.fillPoly(frame, [points], (28, 24, 23), cv2.LINE_AA, 4)
    cv2.polylines(frame, [points], True, (255, 255, 255), 3, cv2.LINE_AA, 4)


def draw_ring(frame: np.ndarray, box: tuple[float, float, float, float], strength: float) -> None:
    if strength <= 0:
        return
    pad, radius = 9, 16
    x0, y0, x1, y1 = int(box[0] - pad), int(box[1] - pad), int(box[0] + box[2] + pad), int(box[1] + box[3] + pad)
    radius = min(radius, (x1 - x0) // 2, (y1 - y0) // 2)
    top, bottom, left, right = max(0, y0 - 8), min(H, y1 + 8), max(0, x0 - 8), min(W, x1 + 8)
    if bottom <= top or right <= left:
        return  # still outside the picture while the view moves
    patch = frame[top:bottom, left:right].copy()
    colour, shift = (245, 87, 105), np.array([left, top])
    outline = np.concatenate([
        cv2.ellipse2Poly((int(cx), int(cy)), (radius, radius), 0, start, start + 90, 6)
        for cx, cy, start in [(x1 - radius, y0 + radius, 270), (x1 - radius, y1 - radius, 0), (x0 + radius, y1 - radius, 90), (x0 + radius, y0 + radius, 180)]
    ]) - shift
    cv2.polylines(patch, [outline.astype(np.int32)], True, colour, 6, cv2.LINE_AA)
    frame[top:bottom, left:right] = cv2.addWeighted(patch, strength, frame[top:bottom, left:right], 1 - strength, 0)


def press_frame(samples: int) -> int:
    return max(34, round((LEAD + samples / RATE + 0.08) * FPS))


# A soft mouse click: a short, quickly fading tap.
CLICK = (np.exp(-np.arange(int(RATE * 0.035)) / (RATE * 0.004)) * np.sin(2 * np.pi * 1900 * np.arange(int(RATE * 0.035)) / RATE) * 0.22).astype(np.float32)


def proof(slug: str, scene: Scene, shots: list[Shot]) -> None:
    """One sheet with every beat, its control marked, to check a scene without filming it."""
    tiles = []
    for number, (beat, shot) in enumerate(zip(scene.beats, shots), 1):
        frame = cv2.warpAffine(shot.before, matrix(view_for(shot, beat.zoom)), (W, H), flags=cv2.INTER_AREA)
        if shot.box:
            zoom, cx, cy = view_for(shot, beat.zoom)
            factor = W / SCREEN[0] * zoom
            left, top = int((shot.box[0] - cx) * factor + W / 2), int((shot.box[1] - cy) * factor + H / 2)
            cv2.rectangle(frame, (left, top), (left + int(shot.box[2] * factor), top + int(shot.box[3] * factor)), (0, 0, 255), 6)
        frame = cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA)
        cv2.putText(frame, f"{number} {beat.say[:52]}", (6, 262), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 255), 1, cv2.LINE_AA)
        tiles.append(frame)
    tiles.append(cv2.resize(shots[-2].frames[-1] if len(shots) > 1 and shots[-2].frames else shots[-1].before, (480, 270)))
    while len(tiles) % 5:
        tiles.append(np.zeros_like(tiles[0]))
    folder = Path(os.environ.get("GUIDE_PROOFS", "/tmp/guide-proofs"))
    folder.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(folder / f"{slug}.png"), np.vstack([np.hstack(tiles[i:i + 5]) for i in range(0, len(tiles), 5)]))
    print(f"{slug}: ok, {len(scene.beats)} beats")


def stamp(seconds: float) -> str:
    return f"{int(seconds // 3600):02d}:{int(seconds // 60 % 60):02d}:{seconds % 60:06.3f}"


def captions(cues: list[tuple[float, float, str]]) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{stamp(start)} --> {stamp(end)}\n{text}\n" for start, end, text in cues)


def film(slug: str, scene: Scene) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if "--dry" in sys.argv:
        proof(slug, scene, asyncio.run(perform(scene)))
        return
    folder = Path(os.environ.get("KOKORO_DIR", "."))
    voice = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))
    speech = []
    for beat in scene.beats:
        samples, rate = voice.create(beat.say, voice=os.environ.get("GUIDE_VOICE", "af_heart"), speed=0.88, lang="en-us")
        assert rate == RATE
        speech.append(samples)
    acts = [bool(beat.act or (beat.target and beat.click)) for beat in scene.beats]
    if "--time" in sys.argv:
        print(f"{slug}: about {sum(LEAD + len(samples) / RATE + (ACT + 0.3 if act else TAIL) + beat.hold for samples, beat, act in zip(speech, scene.beats, acts)):.0f} s")
        return
    shots = asyncio.run(perform(scene))
    lengths = [
        LEAD + len(samples) / RATE + (ACT + len(shot.typed or "") * shot.pace / FPS if act else TAIL) + beat.hold
        for samples, beat, act, shot in zip(speech, scene.beats, acts, shots)
    ]
    print(f"{slug}: {sum(lengths):.1f} s, {sum(acts)} taps")

    with tempfile.TemporaryDirectory() as work:
        track, cues_en, cues_km, clock, taps = [], [], [], 0.0, []
        for beat, samples, length, act, shot in zip(scene.beats, speech, lengths, acts, shots):
            count = round(length * FPS) * RATE // FPS
            part = np.zeros(count, np.float32)
            lead = int(LEAD * RATE)
            part[lead:lead + len(samples)] = samples[: count - lead]
            if act:
                moment = press_frame(len(samples))
                for click in range(len(shot.typed or " ")):
                    at = (moment + click * shot.pace) * RATE // FPS
                    tick = CLICK if shot.typed is None else CLICK * 0.4
                    part[at:at + len(tick)] += tick[: max(0, count - at)]
                scale, cx, cy = view_for(shot, beat.zoom)
                left = (shot.box[0] - cx) * scale / SCREEN[0] + 0.5
                top = (shot.box[1] - cy) * scale / SCREEN[1] + 0.5
                taps.append({
                    # One frame before the click, so a paused picture still shows the control.
                    "at": round(clock + (moment - 1) / FPS, 3),
                    "x": round(left * 100, 2), "y": round(top * 100, 2),
                    "w": round(shot.box[2] * scale / SCREEN[0] * 100, 2), "h": round(shot.box[3] * scale / SCREEN[1] * 100, 2),
                    # Only a short amount is worth typing by hand; the film types the rest.
                    **({"type": shot.typed} if shot.typed and len(shot.typed) <= 4 else {}),
                    "en": beat.say, "km": beat.km,
                })
            track.append(part)
            cues_en.append((clock + 0.05, clock + count / RATE - 0.05, beat.say))
            cues_km.append((clock + 0.05, clock + count / RATE - 0.05, beat.km))
            clock += count / RATE
        sf.write(f"{work}/voice.wav", np.concatenate(track), RATE)
        target = OUT / f"{slug}.tmp.mp4"
        encoder = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", f"{work}/voice.wav",
             "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:v", "libx264", "-preset", "slow", "-crf", "28", "-tune", "animation", "-g", "150",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "56k", "-ac", "1", "-movflags", "+faststart", str(target)],
            stdin=subprocess.PIPE,
        )
        view = (1.0, SCREEN[0] / 2, SCREEN[1] / 2)
        pointer = (SCREEN[0] * 0.62, SCREEN[1] * 0.62)
        previous: np.ndarray | None = None
        for beat, shot, length, samples in zip(scene.beats, shots, lengths, speech):
            total = round(length * FPS)
            goal = view_for(shot, beat.zoom)
            x, y, width, height = shot.box or (*pointer, 0, 0)
            # On a tall tile aim above its label, so the pointer does not cover the name.
            aim = (x + width / 2, y + (height * 0.36 if height > 90 else height * 0.62)) if shot.box else pointer
            # Look first, then act: the click lands once the sentence has been heard.
            press = press_frame(len(samples)) if shot.frames else total + 1
            for index in range(total):
                move = ease(index / 20)
                now = tuple(a + (b - a) * move for a, b in zip(view, goal))
                source = shot.before
                fade = None
                if index >= press and shot.frames:
                    step = (index - press) / shot.pace if beat.typed is not None else index - press
                    source = shot.frames[min(len(shot.frames) - 1, int(step))] if beat.typed is not None else shot.frames[-1]
                    if beat.typed is None and index - press < 5:
                        fade = (shot.before, (index - press + 1) / 6)
                elif previous is not None and index < 8 and (beat.card or previous is not shot.before):
                    fade = (previous, (index + 1) / 9)
                if fade is not None:
                    source = cv2.addWeighted(source, fade[1], fade[0], 1 - fade[1], 0)
                transform = matrix(now)
                frame = cv2.warpAffine(source, transform, (W, H), flags=cv2.INTER_AREA if now[0] <= 1.34 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                if not beat.card:
                    place = lambda px, py: (transform[0, 0] * px * SCALE + transform[0, 2], transform[1, 1] * py * SCALE + transform[1, 2])
                    if shot.box:
                        left, top = place(x, y)
                        factor = transform[0, 0] * SCALE
                        shown = ease((index - 10) / 10) * (1 - ease((index - press - 2) / 8) if shot.frames else 1)
                        draw_ring(frame, (left, top, width * factor, height * factor), shown)
                    travel = ease((index - 8) / 22) if shot.box else 0
                    here = tuple(a + (b - a) * travel for a, b in zip(pointer, aim))
                    px, py = place(*here)
                    since = index - press
                    if 0 <= since < 14 and shot.box and beat.click:
                        patch = frame.copy()
                        cv2.circle(patch, (int(px), int(py)), 14 + since * 4, (245, 87, 105), 5, cv2.LINE_AA)
                        frame = cv2.addWeighted(patch, 1 - since / 14, frame, since / 14, 0)
                    draw_pointer(frame, px, py)
                encoder.stdin.write(frame.tobytes())
            view, pointer = (goal, aim) if not beat.card else ((1.0, SCREEN[0] / 2, SCREEN[1] / 2), pointer)
            previous = shot.frames[-1] if shot.frames else shot.before
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise SystemExit("ffmpeg failed")
    target.rename(OUT / f"{slug}.mp4")
    cv2.imwrite(str(OUT / f"{slug}.jpg"), cv2.resize(shots[0].before, (1280, 720), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
    (OUT / f"{slug}.json").write_text(json.dumps({"seconds": round(sum(lengths)), "taps": taps}, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{slug}.en.vtt").write_text(captions(cues_en), encoding="utf-8")
    (OUT / f"{slug}.km.vtt").write_text(captions(cues_km), encoding="utf-8")


if __name__ == "__main__":
    from scenes import SCENES

    wanted = [name for name in sys.argv[1:] if not name.startswith("--")] or list(SCENES)
    for name in wanted:
        film(name, SCENES[name]())
