# ParakhMaan — SIH 2026 Product Pitch Video (`SIH26034`)

**Project:** ParakhMaan (`परखमान`)  
**Event:** Smart India Hackathon 2026 — Problem Statement `SIH26034`  
**Team:** Code Blood (`Group 2`)

---

## Deliverables Included
- **Rendered Master Video:** `out/ParakhMaan_SIH2026_Pitch.mp4` (`1920x1080`, 16:9, `30 FPS`, H.264 + AAC `48 kHz` `192 kbps`)
- **Editable Remotion Source Code:** `src/Root.tsx`, `src/ParakhMaanPitch.tsx`, `src/theme.ts`
- **Reusable Motion Components:** `src/components/CinematicStage.tsx`, `ParakhMaanLogo.tsx`, `GlassCard.tsx`, `ScreenshotFrame.tsx`
- **Individual Scene Components:** `src/scenes/Scene01Intro.tsx` through `Scene09Outro.tsx`
- **Voiceover & Mixed Audio:** `audio/scenes/*.wav`, `audio/voiceover_master.wav`, `audio/bgm_ambient.wav`, `audio/master_mix.wav`
- **Real Project Assets:** `public/assets/*.png` (`docs/screenshots/`) and sample retail/control images (`IMG_5414`, `IMG_5415`, `demo_blurry`, `damaged_carton`)

---

## Configuring Narration, Timings, and Re-Rendering

1. **Edit Spoken Script or Rate:** Edit `src/config/narration.json` (voice `en-IN-NeerjaNeural`, default `+5%`).
2. **Regenerate Voiceover, Music & `timeline.json`:**
   ```bash
   python scripts/generate_audio.py
   ```
   Every scene duration (`duration_frames`) in `src/config/timeline.json` auto-calculates cleanly from exact spoken length + padding (`30 FPS`), consumed by `src/config/scenes.ts`.
3. **Preview Interactively in Remotion Studio:**
   ```bash
   npm run studio
   ```
4. **Render Complete Video (`MP4`) + Mix Audio via FFmpeg:**
   ```bash
   python scripts/render_all.py
   ```
   *(Pass `--regen-audio` to re-synthesize voiceover + background music before rendering.)*

