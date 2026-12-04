# Cooking Video Maker (Malayalam / English)

Type a cooking idea in **Malayalam or English**. The app makes a finished cooking video with
AI video clips, a Malayalam or English voiceover, and subtitles. Ready for Reels, Shorts or YouTube.

## Two video types

| | **Free** (default) | **Best** (paid) |
|---|---|---|
| Script (reads Malayalam or English) | Google Gemini free tier | Claude |
| Voice | Microsoft Edge voices (Malayalam: Sobhana / Midhun), free, no key | Sarvam Bulbul |
| Video clips | **Real stock cooking videos** from Pexels, free | AI video made for each scene (Kling 3.0) |
| Cost | **$0** | about $5 per 60 seconds |
| Keys needed | `GEMINI_API_KEY`, `PEXELS_API_KEY` (both free, no card) | `ANTHROPIC_API_KEY`, `FAL_KEY`, `SARVAM_API_KEY` |

Honest limits of Free mode:
- Stock videos show real cooking (onions frying, curry in a pan, rice on a plate), but **not always your
  exact dish**. You can change each scene's words on the script screen.
- Gemini free tier has daily limits (Google decides them; a few videos per day is fine) and Google may
  use free-tier prompts to improve its products.
- Pexels: 200 searches per hour. Videos are free to use; the app shows "Stock videos provided by Pexels".
- The free voice uses Microsoft Edge's online voice service, which has no official guarantee.

In both modes you check and edit the script first, and the final video gets burned-in Malayalam
or English subtitles (Noto Sans Malayalam font) plus an `.srt` caption file.

## The parts

- **Android app (APK)** in `android/`: install it on your phone. It opens the server and saves finished videos to the phone's **Movies** folder.
- **Server** (`server.py`): does the AI work and keeps your API keys secret. The phone app asks for a **password** (`APP_PASSWORD`), so nobody else can spend your money.
- The same app also works in any phone browser at the server address.

## Step 1: start the server

**Option A, on your own Windows PC (free).** The phone must be on the same Wi-Fi as the PC, and the PC must stay on.

1. Unzip this project to a folder, for example `C:\CookVideo`.
2. Double-click **`start-server.bat`** in that folder. It checks everything:
   - If **Python** is missing, it tells you to run `winget install Python.Python.3.12` in PowerShell.
   - If **ffmpeg** is missing, it tells you to run `winget install Gyan.FFmpeg`.
   - The first time, it installs the packages and opens the `.env` settings file in Notepad.
     For **Free** mode paste `GEMINI_API_KEY` and `PEXELS_API_KEY` (links are in the file), choose an `APP_PASSWORD`, save and close.
3. It then shows the address to type in the phone app, for example `http://192.168.1.20:8000`.
   On the PC itself, open `http://localhost:8000`. Keep the window open while you use the app.
   If Windows asks about the firewall, allow **Private networks**.

Mac/Linux: install Python and ffmpeg, then run `./start-server.sh` (see the commands inside it).

**Option B, in the cloud (works anywhere, about $7 to $25 a month).** Deploy this repo with the `Dockerfile` on Render, Railway or Fly.io, and set the same values as `.env` (keys and `APP_PASSWORD`) in its settings. Choose a plan with at least 1 GB memory. Use the https address it gives you.

## Step 2: install the app on your Android phone

1. Open the repo's **Releases** page on the phone and download `CookVideo.apk`
   (each change also builds the APK under **Actions → Build Android APK → Artifacts**).
2. Open the file. If Android asks, allow **Install unknown apps** for your browser or Files app.
3. Open **Cook Video**, type the server address, then the password.

## Step 3: make a video

Type the idea, press **1. Write script**, check the lines, then press **2. Make video**.
A 60-second video takes a few minutes. Press **Download video**: it goes to the Movies folder,
ready to share on WhatsApp, Instagram or YouTube.

**Test without keys and without cost:** set `MOCK_MODE=1` in `.env`. The app then uses test
pictures and tones, so you can check everything works first.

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
