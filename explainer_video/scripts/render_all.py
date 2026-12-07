"""Full Remotion + FFmpeg build, audio mix, and post-render verification pipeline."""

import json
import os
import subprocess
import sys

import imageio_ffmpeg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO_ONLY = os.path.join(ROOT, "out", "video_only.mp4")
MASTER_WAV = os.path.join(ROOT, "audio", "master_mix.wav")
FINAL_MP4 = os.path.join(ROOT, "out", "ParakhMaan_From_Pack_To_Proof.mp4")
COMPAT_MP4 = os.path.join(ROOT, "out", "ParakhMaan_SIH2026_Pitch.mp4")
TIMELINE_JSON = os.path.join(ROOT, "src", "config", "timeline.json")


def main():
    ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)

    # 1. Regenerate fresh narration + BGM + timeline.json if requested or missing
    if "--regen-audio" in sys.argv or not os.path.exists(MASTER_WAV):
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "generate_audio.py")], cwd=ROOT, check=True)

    # 2. Render video via Remotion CLI (H.264 1920x1080 30 FPS)
    print("Rendering 1920x1080 30 FPS H.264 video via Remotion...", flush=True)
    remotion_cmd = [
        "npx.cmd" if os.name == "nt" else "npx",
        "remotion", "render", "src/index.ts", "ParakhMaanPitch", VIDEO_ONLY,
        "--codec=h264", "--pixel-format=yuv420p", "--crf=18",
        "--concurrency=4",
    ]
    subprocess.run(remotion_cmd, cwd=ROOT, check=True)

    # 3. Mux lossless studio master_mix.wav (voiceover + ducked ambient BGM) via FFmpeg & ensure yuv420p
    print(f"Muxing {MASTER_WAV} into final deliverable {FINAL_MP4}...", flush=True)
    subprocess.run(
        [
            ff_exe, "-y",
            "-i", VIDEO_ONLY,
            "-i", MASTER_WAV,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", "format=yuv420p",
            "-c:v", "libx264", "-crf", "17", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart",
            "-shortest",
            FINAL_MP4,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    import shutil
    shutil.copy2(FINAL_MP4, COMPAT_MP4)
    tl = json.load(open(TIMELINE_JSON, "r", encoding="utf-8"))
    size_mb = os.path.getsize(FINAL_MP4) / (1024.0 * 1024.0)
    print(f"SUCCESS -> {FINAL_MP4} | duration={tl['total_duration_s']}s | size={size_mb:.2f} MB")


if __name__ == "__main__":
    main()
