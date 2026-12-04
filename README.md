# Cooking Video Maker (Malayalam / English)

Type a cooking idea in **Malayalam or English**. The app makes a finished cooking video with
AI video clips, a Malayalam or English voiceover, and subtitles. Ready for Reels, Shorts or YouTube.

## How it works

| Step | What happens | Service |
|---|---|---|
| 1. Script | Reads your idea (Malayalam or English) and writes the recipe scene by scene. Scene descriptions are in English for the video AI, narration is in your language. | Claude (Anthropic) |
| 2. Check | You see the script on the page and can edit any line before spending money on video. | — |
| 3. Voice | Speaks each scene's narration in Malayalam or English. | Sarvam (Bulbul) |
| 4. Clips | Makes one AI video clip per scene, as long as its narration. | Fal.ai (Kling 3.0) |
| 5. Final video | Joins clips + voice, burns in subtitles (Noto Sans Malayalam font), saves MP4 and an `.srt` file. | ffmpeg (free) |

## Cost (December 2026 prices, please check before use)

- Video clips: Kling 3.0 Standard on Fal.ai, about **$0.084 per second** (no audio).
- Script and voice: a few cents per video.
- **About $5 for a 60-second video, about $2.60 for 30 seconds.**
- To try a cheaper or better video model, set `FAL_VIDEO_MODEL` in `.env` (any Fal text-to-video
  model that takes `prompt`, `duration`, `aspect_ratio`), and set `VIDEO_PRICE_PER_SECOND`.

## Setup (one time)

1. Install **Python 3.11 or newer** and **ffmpeg** (Windows: `winget install ffmpeg`, Mac: `brew install ffmpeg`).
2. In this folder:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and paste your 3 API keys:
   - `ANTHROPIC_API_KEY` from https://platform.claude.com
   - `FAL_KEY` from https://fal.ai/dashboard/keys
   - `SARVAM_API_KEY` from https://dashboard.sarvam.ai

## Use

```bash
streamlit run app.py
```

The page opens in your browser. Type the idea, press **1. Write script**, check the lines,
then press **2. Make video**. A 60-second video takes a few minutes. Videos are saved in `output/`.

**Test without keys and without cost:** set `MOCK_MODE=1` in `.env`. The app then uses test
pictures and tones, so you can check that everything works on your computer.

## Tips

- Voice: change `SARVAM_SPEAKER` (for example `anand`, `kavya`, `vijay`) and `SARVAM_PACE` (0.5 to 2.0).
- Video AI cannot write Malayalam letters in the picture, so all text comes from the subtitles.
- The `.srt` file next to each video can be uploaded to YouTube as captions.

## Tests

```bash
python -m pytest -q
```
Runs the whole pipeline offline in test mode.

## Font

`fonts/NotoSansMalayalam-Bold.ttf` is Noto Sans Malayalam by Google, under the SIL Open Font
License 1.1 (https://openfontlicense.org).
