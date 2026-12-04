# UltraVideo

**One idea. Unlimited creative possibilities.**

Type any idea in **Malayalam or English** (cooking, travel, nature, products, stories, education,
anything). The app writes the video scene by scene, and you can change each scene before you join
them into the final video: a Malayalam or English voiceover, pictures or video clips, and subtitles.

## How it works (all free)

| Step | What happens | Service (free) |
|---|---|---|
| 1. Script | Reads your idea and writes the video as scenes. | Google Gemini free tier |
| 2. Scenes | Each scene has its own card. Edit the words, choose the picture source, make or remake only that scene. | — |
| 3. Pictures | Per scene: a **stock video**, an **AI picture** (made in the app), or **your own photo**. Pictures get a slow zoom or pan. | Pixabay or Pexels, Pollinations (Flux) |
| 4. Voice | Pick any free voice for the language: Malayalam (Sobhana / Midhun) or English with every accent (USA, UK, Australia, India...), male or female, with a sample to listen to. If the Edge voice fails it is tried again, then the Google voice is used. | Microsoft Edge voices, Google Translate voice, no key |
| 5. Final video | Joins the finished scenes, with subtitles (Noto Sans Malayalam), saves MP4 and `.srt`. | ffmpeg |
| 6. Change it | After the video is made, type a new prompt ("make scene 2 shorter", "add a tip at the end"). Only the scenes that change are made again. | Gemini |
| Reference picture | Add a picture of a person, product or place. Gemini describes it, and every AI picture follows that description (it is not an exact copy). | Gemini |
| AI video (beta) | A scene can be real AI video from Pollinations (needs the free `POLLINATIONS_KEY`; free credit is limited and may run out). If it fails, a moving AI picture is used and the scene says why. | Pollinations |
| Pictures tab | Make AI pictures on their own (Malayalam or English idea, aspect ratio, style, reference), change them with a prompt, download them, or use one in a new video. | Gemini, Pollinations |

Aspect ratios: **9:16**, **16:9**, **1:1**. Video length: 1 to 20 seconds.
The Android app remembers the server address and password. If the server is off, it waits and opens by itself when the server is on.

Text AI with automatic fallbacks: the app tries several free Gemini models (`GEMINI_API_KEY`), then Groq (`GROQ_API_KEY`, optional), then Pollinations with `POLLINATIONS_KEY`, then Pollinations without a key. The model that answered is shown in the app. `GEMINI_API_KEY` is recommended (free, no credit card) and is needed for reference pictures.
For stock videos (optional): a free `PIXABAY_API_KEY` (log in at https://pixabay.com/api/docs/, the key is shown there). A `PEXELS_API_KEY` also works if you already have one; Pexels has paused new keys. Without a stock key, use **AI pictures**.
Recommended: a free `POLLINATIONS_KEY` from https://enter.pollinations.ai for reliable AI pictures.

Honest limits:
- There is no free AI **video** model. AI pictures are still images with a slow camera move, not real motion.
- Stock videos are real footage, but **not always your exact subject**. Change the search words, or use an AI picture or your own photo for that scene.
- Gemini free tier has daily limits (Google decides them) and Google may use free-tier prompts to improve its products.
- Pixabay: 100 searches per minute; Pexels: 200 per hour. Searches are kept for 24 hours. The app shows where stock videos come from.
- Pollinations without a key may be slow or stop working. The voice uses Microsoft Edge's online voice service, which has no official guarantee.

## The parts

- **Android app (APK)** in `android/`: install it on your phone. It opens the server and saves finished videos to the phone's **Movies** folder.
- **Server** (`server.py`): does the AI work and keeps your API keys secret. The phone app asks for a **password** (`APP_PASSWORD`), so nobody else can use your free limits.
- The same app also works in any phone browser at the server address.

## Step 1: start the server

**Option A, on your own Windows PC (free).** The phone must be on the same Wi-Fi as the PC, and the PC must stay on.

1. Unzip this project to a folder, for example `C:\VideoStudio`.
2. Double-click **`start-server.bat`** in that folder. It checks everything:
   - If **Python** is missing, it tells you to run `winget install Python.Python.3.12` in PowerShell.
   - If **ffmpeg** is missing, it tells you to run `winget install Gyan.FFmpeg`.
   - The first time, it installs the packages and opens the `.env` settings file in Notepad.
     Paste your free `GEMINI_API_KEY` and, for stock videos, `PIXABAY_API_KEY` (links are in the file), choose an `APP_PASSWORD`, save and close.
3. It then shows the address to type in the phone app, for example `http://192.168.1.20:8000`.
   On the PC itself, open `http://localhost:8000`. Keep the window open while you use the app.
   If Windows asks about the firewall, allow **Private networks**.

Mac/Linux: install Python and ffmpeg, then run `./start-server.sh` (see the commands inside it).

**Option B, in the cloud (works anywhere, usually $7 a month or more).** Deploy this repo with the `Dockerfile` on Render, Railway or Fly.io, and set the same values as `.env` (keys and `APP_PASSWORD`) in its settings. Choose a plan with at least 1 GB memory. Use the https address it gives you.

## Step 2: install the app on your Android phone

1. Open the repo's **Releases** page on the phone and download `UltraVideo.apk`
   (each change also builds the APK under **Actions → Build Android APK → Artifacts**).
2. Open the file. If Android asks, allow **Install unknown apps** for your browser or Files app.
3. Open **UltraVideo** (if you have the old Cook Video app, you can uninstall it; the new app installs separately), type the server address, then the password.

## Step 3: make a video

Type the idea, choose the aspect ratio and pictures, and press **Write scenes**. Check each scene,
press **Make scene** to preview one, or **Make all scenes and join** for the full video.
A 60-second video takes a few minutes. Press **Download video**: it goes to the Movies folder,
ready to share on WhatsApp, Instagram or YouTube.

**Test without keys and without cost:** set `MOCK_MODE=1` in `.env`. The app then uses test
pictures and tones, so you can check everything works first.

## Tips

- Voice: set `EDGE_VOICE_ML=ml-IN-MidhunNeural` in `.env` for a male Malayalam voice.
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
