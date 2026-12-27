#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""把 promo/promo.html 逐帧录制为 MP4，并用 numpy 合成配套音效。

用法:  python promo\export_video.py
输出:  promo\deskbox-rapoo-promo.mp4
"""
import asyncio, io, math, os, subprocess, tempfile, time, wave
import numpy as np
from PIL import Image
from playwright.async_api import async_playwright
import imageio_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_URL = 'file:///' + os.path.join(HERE, 'promo.html').replace('\\', '/') + '?manual=1'
OUT_MP4 = os.path.join(HERE, 'deskbox-rapoo-promo.mp4')
W, H, FPS = 1280, 720, 30
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
SR = 44100
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


# ---------------- 音效合成 ----------------
def _env(t, a, d):
    a = max(a, 1e-4)
    return np.where(t < a, t / a, np.exp(-(t - a) / d))


def _tone(freq, dur=0.25, decay=0.12, attack=0.004, amp=0.4, partials=((1.0, 1.0),)):
    t = np.arange(int(dur * SR)) / SR
    s = np.zeros_like(t)
    for k, g in partials:
        s = s + g * np.sin(2 * np.pi * freq * k * t)
    return s * amp * _env(t, attack, decay)


def _blip(f0, f1, dur=0.09, amp=0.3):
    t = np.arange(int(dur * SR)) / SR
    f = f0 + (f1 - f0) * (t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.8
    return np.sin(ph) * amp * e


def _whoosh(rng, dur=0.4, amp=0.2, smooth=48):
    m = int(dur * SR)
    t = np.arange(m) / SR
    x = rng.standard_normal(m + smooth)
    x = np.convolve(x, np.ones(smooth) / smooth, mode='same')[smooth // 2: smooth // 2 + m]
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.6
    return x * amp * e * 6.0


def _bell(freq, amp=0.22, decay=0.22, dur=0.9):
    return _tone(freq, dur, decay, 0.002, amp, ((1.0, 1.0), (2.76, 0.32), (5.4, 0.1)))


def synthesize(ev):
    dur = ev['duration'] / 1000.0
    n = int((dur + 1.0) * SR)
    mix = np.zeros((n, 2), dtype=np.float64)
    rng = np.random.default_rng(20261227)

    def add(sig, t0, gain=1.0, pan=0.0):
        i0 = int(round(t0 * SR))
        if i0 < 0 or i0 >= n or len(sig) == 0:
            return
        m = min(len(sig), n - i0)
        gl = gain * math.sqrt(0.5 * (1.0 - pan))
        gr = gain * math.sqrt(0.5 * (1.0 + pan))
        mix[i0:i0 + m, 0] += sig[:m] * gl
        mix[i0:i0 + m, 1] += sig[:m] * gr

    # 氛围垫音：柔和和弦，低音量铺底
    tt = np.arange(n) / SR
    pad = np.zeros(n)
    for f, a in ((110.0, 0.5), (164.81, 0.35), (220.0, 0.3), (261.63, 0.22), (329.63, 0.18)):
        pad += a * np.sin(2 * np.pi * f * tt + f)
    swell = 0.62 + 0.38 * np.sin(2 * np.pi * tt / 9.0)
    pad_env = np.clip(tt / 1.8, 0, 1) * np.clip((dur - tt) / 1.4, 0, 1)
    pad = pad * pad_env * swell * 0.055
    mix[:, 0] += pad
    mix[:, 1] += np.roll(pad, 140)

    # 开场
    add(_bell(523.25, 0.16, 0.35), 0.35)
    add(_bell(659.25, 0.15, 0.35), 0.52)
    add(_bell(783.99, 0.16, 0.40), 0.69)
    add(_bell(1046.5, 0.10, 0.50), 0.90)

    for m in ev.get('models', []):
        t = m['t'] / 1000.0
        add(_blip(560, 760, 0.08, 0.10), t)

    for c in ev.get('clicks', []):
        t = c['t'] / 1000.0
        add(_tone(1500, 0.06, 0.014, 0.0005, 0.34, ((1.0, 1.0), (2.0, 0.3))), t)
        add(_whoosh(rng, 0.05, 0.10, 6), t, 0.8)

    for o in ev.get('opens', []):
        add(_blip(620, 900, 0.10, 0.20), o['t'] / 1000.0 - 0.01)
    for c in ev.get('closes', []):
        add(_blip(900, 640, 0.07, 0.10), c['t'] / 1000.0 + 0.04)

    for v in ev.get('vals', []):
        t = v['t'] / 1000.0
        add(_blip(880, 1320, 0.11, 0.18), t)
        add(_bell(1318.5, 0.15, 0.16, 0.7), t + 0.02)

    for tst in ev.get('toasts', []):
        add(_bell(987.77, 0.12, 0.20, 0.7), tst['t0'] / 1000.0 + 0.02)

    spin = ev.get('spin', 0) / 1000.0
    ok = ev.get('ok', 0) / 1000.0
    k = 0.0
    while spin + k < ok - 0.05:
        add(_blip(1250, 1050, 0.035, 0.075), spin + k)
        k += 0.13
    for i, f in enumerate((783.99, 987.77, 1174.66, 1567.98)):
        add(_bell(f, 0.18, 0.28, 1.0), ok + i * 0.085)

    b = ev.get('banner', 0) / 1000.0
    add(_bell(1567.98, 0.14, 0.35, 0.9), b + 0.02)

    # 结尾（淡出，无尾页）
    fade_n = int(1.0 * SR)
    mix[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.86
    return mix.astype(np.float32)


def write_wav(path, mix):
    pcm = np.clip(mix, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


async def record(events, out_silent):
    enc = subprocess.run([FFMPEG, '-hide_banner', '-encoders'], capture_output=True).stdout
    vcodec = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18'] if b'libx264' in enc else ['-c:v', 'mpeg4', '-q:v', '3']
    proc = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
         '-r', str(FPS), '-i', '-'] + vcodec + ['-pix_fmt', 'yuv420p', '-movflags', '+faststart', out_silent],
        stdin=subprocess.PIPE)

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(channel='msedge', headless=True)
        except Exception:
            browser = await pw.chromium.launch(executable_path=EDGE, headless=True)
        page = await browser.new_page(viewport={'width': W, 'height': H}, device_scale_factor=1)
        await page.goto(PAGE_URL)
        await page.wait_for_function('window.PROMO !== undefined')
        await page.evaluate("""async () => {
            await PROMO.ready;
            const srcs = ['../images/vt3_max_v2.png', '../images/vt9_max_master_v2.png', '../images/vt3s_max_v2.png', '../images/vt2_ultra_v2.png'];
            await Promise.all(srcs.map(s => new Promise(r => { const im = new Image(); im.onload = im.onerror = r; im.src = s; })));
        }""")
        ev2 = await page.evaluate('PROMO.events()')
        total = int(round(ev2['duration'] / 1000.0 * FPS))
        t0 = time.time()
        for i in range(total):
            await page.evaluate('ms => window.PROMO.seek(ms)', i * 1000.0 / FPS)
            jpg = await page.screenshot(type='jpeg', quality=94)
            img = Image.open(io.BytesIO(jpg)).convert('RGB')
            if img.size != (W, H):
                img = img.resize((W, H))
            proc.stdin.write(img.tobytes())
            if i % 150 == 0:
                print('frame %d/%d  (%.1fs)' % (i, total, time.time() - t0), flush=True)
        await browser.close()
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit('ffmpeg video encode failed')


async def main():
    tmp = tempfile.mkdtemp(prefix='rapoo_promo_')
    silent = os.path.join(tmp, 'video.mp4')
    wav_path = os.path.join(tmp, 'audio.wav')

    # 先在页面里拿到事件时间轴
    async with async_playwright() as pw:
        try:
            br = await pw.chromium.launch(channel='msedge', headless=True)
        except Exception:
            br = await pw.chromium.launch(executable_path=EDGE, headless=True)
        pg = await br.new_page(viewport={'width': W, 'height': H})
        await pg.goto(PAGE_URL)
        await pg.wait_for_function('window.PROMO !== undefined')
        ev = await pg.evaluate('PROMO.events()')
        await br.close()

    print('recording %d frames...' % int(round(ev['duration'] / 1000.0 * FPS)), flush=True)
    await record(ev, silent)

    mix = synthesize(ev)
    write_wav(wav_path, mix)
    subprocess.run(
        [FFMPEG, '-y', '-loglevel', 'error', '-i', silent, '-i', wav_path, '-c:v', 'copy', '-c:a', 'aac',
         '-b:a', '192k', '-shortest', '-movflags', '+faststart', OUT_MP4], check=True)
    print('OK -> ' + OUT_MP4, flush=True)


if __name__ == '__main__':
    asyncio.run(main())
