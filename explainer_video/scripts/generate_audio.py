"""Generate crisp edge-tts voiceover per scene, synthesize subtle ambient underscore,
compute configurable scene timings, and write src/config/timeline.json + master mix."""

import asyncio
import json
import os
import subprocess
import wave

import edge_tts
import imageio_ffmpeg
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NARRATION_JSON = os.path.join(ROOT, "src", "config", "narration.json")
TIMELINE_JSON = os.path.join(ROOT, "src", "config", "timeline.json")
AUDIO_DIR = os.path.join(ROOT, "audio")
SCENES_AUDIO_DIR = os.path.join(AUDIO_DIR, "scenes")

SR = 48000
LEAD_PAD_S = 0.28
TAIL_PAD_S = 0.45
SILENCE_THRESH = 220


async def synth_one(text: str, voice: str, rate: str, mp3_path: str) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await comm.save(mp3_path)


def trim_to_pcm(mp3_path: str, ff_exe: str) -> np.ndarray:
    tmp_wav = mp3_path + ".tmp.wav"
    subprocess.run(
        [ff_exe, "-y", "-i", mp3_path, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", tmp_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    with wave.open(tmp_wav, "rb") as wf:
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    os.remove(tmp_wav)
    nz = np.where(np.abs(pcm) > SILENCE_THRESH)[0]
    if len(nz) > 0:
        pad = int(SR * 0.04)
        pcm = pcm[max(0, int(nz[0]) - pad) : min(len(pcm), int(nz[-1]) + pad + 1)]
    return pcm


def generate_cinematic_ambient_pad(total_s: float, out_wav: str) -> None:
    """Synthesize a warm, non-fatiguing stereo electronic tech-pitch ambient underscore."""
    n = int(round(total_s * SR))
    t = np.linspace(0.0, total_s, n, endpoint=False, dtype=np.float64)

    # Smooth 4-bar chord cycle at 72 BPM (~13.33s cycle): Am9 -> Fmaj7 -> Cmaj9 -> G6
    chords_hz = [
        [110.00, 220.00, 261.63, 329.63, 392.00, 493.88],  # Am9
        [87.31,  174.61, 220.00, 261.63, 329.63, 440.00],  # Fmaj7
        [130.81, 261.63, 329.63, 392.00, 493.88, 587.33],  # Cmaj9
        [98.00,  196.00, 246.94, 293.66, 329.63, 440.00],  # G6
    ]
    bar_s = 3.6
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    n_bars = int(np.ceil(total_s / bar_s))
    rng = np.random.default_rng(2026)
    for b in range(n_bars):
        freqs = chords_hz[b % len(chords_hz)]
        i0 = int(b * bar_s * SR)
        i1 = min(n, int((b + 1) * bar_s * SR))
        if i1 <= i0:
            continue
        tb = np.linspace(0.0, (i1 - i0) / float(SR), i1 - i0, endpoint=False)
        # Soft cosine swell per bar so chord changes glue seamlessly
        env = np.sin(np.pi * np.clip(tb / bar_s, 0.0, 1.0)) ** 0.7
        pad_l = np.zeros_like(tb)
        pad_r = np.zeros_like(tb)
        for k, f in enumerate(freqs):
            detune = 1.0 + (0.0018 if k % 2 == 0 else -0.0018)
            w1 = np.sin(2.0 * np.pi * f * tb)
            w2 = np.sin(2.0 * np.pi * f * detune * tb + k * 0.7)
            amp = 0.09 if k == 0 else (0.045 / (1 + 0.18 * k))
            pad_l += amp * (0.65 * w1 + 0.35 * w2)
            pad_r += amp * (0.35 * w1 + 0.65 * w2)

        # Gentle sparse soft pluck pulse on beats inside each bar
        for beat in (0.0, 0.9, 1.8, 2.7):
            b0 = int(beat * SR)
            if b0 >= len(tb):
                continue
            b_len = min(len(tb) - b0, int(1.6 * SR))
            tt = np.linspace(0.0, b_len / float(SR), b_len, endpoint=False)
            pf = freqs[int(rng.integers(2, len(freqs)))] * 2.0
            pluck = 0.032 * np.exp(-tt * 3.8) * np.sin(2.0 * np.pi * pf * tt)
            pan = 0.35 + 0.3 * float(rng.random())
            pad_l[b0 : b0 + b_len] += pluck * (1.0 - pan)
            pad_r[b0 : b0 + b_len] += pluck * pan

        left[i0:i1] += pad_l * env
        right[i0:i1] += pad_r * env

    # Gentle warm stereo drift + fade in/out
    lfo = 0.90 + 0.10 * np.sin(2.0 * np.pi * 0.07 * t)
    left *= lfo
    right *= (1.8 - lfo)
    fade_in = np.minimum(1.0, t / 2.2)
    fade_out = np.minimum(1.0, np.maximum(0.0, (total_s - t) / 3.0))
    stereo = np.stack([left * fade_in * fade_out, right * fade_in * fade_out], axis=1)
    peak = np.max(np.abs(stereo)) or 1.0
    stereo = (stereo / peak) * 0.28  # gentle headroom for mixing
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype(np.int16)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


async def main_async():
    os.makedirs(SCENES_AUDIO_DIR, exist_ok=True)
    cfg = json.load(open(NARRATION_JSON, "r", encoding="utf-8"))
    ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
    voice = cfg["voice"]
    rate = cfg["rate"]
    fps = int(cfg["fps"])

    async def build_cue(sc):
        mp3_p = os.path.join(SCENES_AUDIO_DIR, f"{sc['index']:02d}_{sc['id']}.mp3")
        await synth_one(sc["speech"], voice, rate, mp3_p)
        pcm = trim_to_pcm(mp3_p, ff_exe)
        wav_p = os.path.join(SCENES_AUDIO_DIR, f"{sc['index']:02d}_{sc['id']}.wav")
        with wave.open(wav_p, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(pcm.tobytes())
        os.remove(mp3_p)
        return sc, pcm, wav_p

    results = await asyncio.gather(*(build_cue(s) for s in cfg["scenes"]))

    # Assemble voiceover track + exact frame-aligned scene config
    voice_chunks = []
    timeline_scenes = []
    cur_frame = 0
    for sc, pcm, wav_p in results:
        speech_s = len(pcm) / float(SR)
        lead_s = 0.70 if sc["id"] in ("intro", "hook") else LEAD_PAD_S
        tail_s = 1.25 if sc["id"] in ("outro", "closing") else TAIL_PAD_S
        raw_dur = lead_s + speech_s + tail_s
        duration_frames = int(np.ceil(raw_dur * fps))
        duration_s = duration_frames / float(fps)

        # Build exact scene audio padded to duration_s
        n_sc = int(round(duration_s * SR))
        sc_buf = np.zeros(n_sc, dtype=np.int16)
        s0 = int(round(lead_s * SR))
        s1 = min(n_sc, s0 + len(pcm))
        sc_buf[s0:s1] = pcm[: s1 - s0]
        voice_chunks.append(sc_buf)

        timeline_scenes.append({
            "id": sc["id"],
            "index": sc["index"],
            "title": sc["title"],
            "speech": sc["speech"],
            "speech_duration_s": round(speech_s, 3),
            "voice_offset_s": round(lead_s, 3),
            "start_frame": cur_frame,
            "duration_frames": duration_frames,
            "start_s": round(cur_frame / float(fps), 3),
            "duration_s": round(duration_s, 3),
            "wav_path": wav_p,
        })
        cur_frame += duration_frames

    full_voice = np.concatenate(voice_chunks)
    total_s = len(full_voice) / float(SR)
    voice_wav = os.path.join(AUDIO_DIR, "voiceover_raw.wav")
    with wave.open(voice_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(full_voice.tobytes())

    # Normalize voiceover cleanly to broadcast -16 LUFS
    voice_norm_wav = os.path.join(AUDIO_DIR, "voiceover_master.wav")
    subprocess.run(
        [
            ff_exe, "-y", "-i", voice_wav,
            "-af", "highpass=f=85,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=120,loudnorm=I=-16:TP=-1.5:LRA=9",
            "-ac", "2", "-ar", str(SR), voice_norm_wav,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    music_wav = os.path.join(AUDIO_DIR, "bgm_ambient.wav")
    generate_cinematic_ambient_pad(total_s + 0.5, music_wav)

    # Mix voice + sidechain-ducked ambient music via FFmpeg
    final_mix_wav = os.path.join(AUDIO_DIR, "master_mix.wav")
    filter_complex = (
        "[1:a]volume=0.38[bg];"
        "[0:a]asplit=2[vo_sc][vo_mix];"
        "[bg][vo_sc]sidechaincompress=threshold=0.015:ratio=6:attack=35:release=380:makeup=1[bg_duck];"
        "[vo_mix][bg_duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.92[out]"
    )
    subprocess.run(
        [
            ff_exe, "-y",
            "-i", voice_norm_wav,
            "-i", music_wav,
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-t", f"{total_s:.4f}",
            "-ac", "2", "-ar", str(SR), final_mix_wav,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    # Also copy voiceover_master.wav + master_mix.wav to public/assets/audio/ for Remotion preview
    pub_aud = os.path.join(ROOT, "public", "assets", "audio")
    os.makedirs(pub_aud, exist_ok=True)
    subprocess.run(
        [ff_exe, "-y", "-i", final_mix_wav, "-c:a", "aac", "-b:a", "192k", os.path.join(pub_aud, "master_mix.m4a")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    tl = {
        "fps": fps,
        "width": 1920,
        "height": 1080,
        "total_frames": cur_frame,
        "total_duration_s": round(total_s, 3),
        "scenes": timeline_scenes,
    }
    with open(TIMELINE_JSON, "w", encoding="utf-8") as fh:
        json.dump(tl, fh, indent=2, ensure_ascii=False)
    print(f"Generated voiceover & BGM: total={total_s:.2f}s ({cur_frame} frames @ {fps} fps)")
    for s in timeline_scenes:
        print(f"  Scene {s['index']} ({s['id']:12s}): {s['start_s']:6.2f}s -> {s['start_s']+s['duration_s']:6.2f}s ({s['duration_s']:5.2f}s, speech={s['speech_duration_s']:.2f}s)")


if __name__ == "__main__":
    asyncio.run(main_async())
