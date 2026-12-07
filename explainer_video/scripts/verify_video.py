"""Verify rendered ParakhMaan_SIH2026_Pitch.mp4 video, audio streams, duration, and sample keyframes."""

import os
import re
import shutil
import subprocess
import sys
import wave

import imageio_ffmpeg
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINAL_MP4 = os.path.join(ROOT, "out", "ParakhMaan_From_Pack_To_Proof.mp4")
QA_DIR = os.path.join(ROOT, "out", "qa_frames")


def main():
    assert os.path.exists(FINAL_MP4), f"Missing rendered video: {FINAL_MP4}"
    ff = imageio_ffmpeg.get_ffmpeg_exe()

    info = subprocess.run([ff, "-i", FINAL_MP4], stderr=subprocess.PIPE, text=True).stderr
    print("=== FFMPEG STREAM INFO ===")
    for line in info.splitlines():
        if "Duration:" in line or "Stream #" in line:
            print(" ", line.strip())

    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", info)
    assert m_dur, "Could not parse duration"
    dur_s = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
    assert 120.0 <= dur_s <= 180.0, f"Duration {dur_s:.2f}s outside 120..180s (2-3 min)"
    assert "1920x1080" in info, "Resolution is not 1920x1080"
    assert "30 fps" in info, "Framerate is not 30 fps"
    assert "h264" in info.lower(), "Codec is not H.264"
    assert "yuv420p" in info.lower() or "yuvj420p" in info.lower(), "Pixel format is not 4:2:0 YUV"
    assert "aac" in info.lower() and "48000 Hz" in info, "Audio is not 48 kHz AAC"

    # Extract audio -> verify zero clipping and active loudness
    wav_tmp = os.path.join(ROOT, "out", "qa_audio.wav")
    subprocess.run(
        [ff, "-y", "-i", FINAL_MP4, "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", wav_tmp],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    with wave.open(wav_tmp, "rb") as wf:
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    os.remove(wav_tmp)
    peak = int(np.max(np.abs(pcm)))
    clipped = int(np.sum(np.abs(pcm) >= 32766))
    rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2)))
    size_mb = os.path.getsize(FINAL_MP4) / (1024.0 * 1024.0)
    print(f"Duration: {dur_s:.2f}s ({dur_s/60:.2f} min) | Size: {size_mb:.2f} MB")
    print(f"Audio: peak={peak}/32767 clipped_samples={clipped} overall_rms={rms:.1f}")
    assert clipped <= 10, f"Clipping detected: {clipped}"
    assert rms > 400.0, f"Audio RMS unexpectedly quiet: {rms}"

    # Extract representative frames across all 7 scenes for visual audit
    shutil.rmtree(QA_DIR, ignore_errors=True)
    os.makedirs(QA_DIR, exist_ok=True)
    stamps = [12, 28, 38, 56, 72, 82, 95, 107, 114, 124, 145, 161, 170]
    for idx, ts in enumerate(stamps, 1):
        out_png = os.path.join(QA_DIR, f"scene_{idx:02d}_t{ts}.png")
        subprocess.run(
            [ff, "-y", "-ss", str(ts), "-i", FINAL_MP4, "-frames:v", "1", out_png],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        assert os.path.exists(out_png) and os.path.getsize(out_png) > 20000, f"Empty frame at t={ts}"

    print(f"QA PASSED ALL CHECKS! Extracted {len(stamps)} verified frames in {QA_DIR}")


if __name__ == "__main__":
    main()
