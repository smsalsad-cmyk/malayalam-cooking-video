"""Web page: type a cooking idea in Malayalam or English, check the script, get a video.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from videogen import config
from videogen.pipeline import estimate_cost, make_video
from videogen.script_writer import CookingScript, Scene, write_script

st.set_page_config(page_title="Cooking Video Maker", page_icon="🍛", layout="centered")
st.title("🍛 Cooking Video Maker")
st.caption("Malayalam / English · AI video · voiceover · subtitles")

if config.mock_mode():
    st.info("Test mode is ON (MOCK_MODE=1). Videos use test pictures and tones. No API cost.")
elif missing := config.missing_keys():
    st.error("Missing API keys in .env: " + ", ".join(missing))
    st.stop()

# ---- Step 1: idea ----------------------------------------------------------
prompt = st.text_area(
    "What should the video show? (Malayalam or English)",
    placeholder="ഉദാ: നാടൻ ചിക്കൻ കറി ഉണ്ടാക്കുന്ന വിധം  /  e.g. Kerala fish curry with coconut milk",
    height=100,
)
c1, c2, c3 = st.columns(3)
lang_label = c1.radio("Voice and subtitles", ["Malayalam", "English"])
narration_lang = "ml" if lang_label == "Malayalam" else "en"
aspect_label = c2.radio("Format", ["Reels / Shorts (9:16)", "YouTube (16:9)", "Square (1:1)"])
aspect_ratio = {"Reels": "9:16", "YouTube": "16:9", "Square": "1:1"}[aspect_label.split()[0]]
target_seconds = c3.slider("Length (seconds)", 20, 120, 60, step=10)
subtitles = st.checkbox("Add subtitles", value=True)

st.caption(f"Estimated cost: about ${estimate_cost(target_seconds):.2f} for a {target_seconds}-second video.")

if st.button("1. Write script", type="primary", disabled=not prompt.strip()):
    with st.spinner("Writing the script..."):
        try:
            st.session_state.script = write_script(prompt, narration_lang, target_seconds)
            st.session_state.lang = narration_lang
        except Exception as e:  # show any API error on the page
            st.error(str(e))

# ---- Step 2: check and edit the script --------------------------------------
script: CookingScript | None = st.session_state.get("script")
if script:
    st.subheader(script.title)
    st.write("Check the script. You can edit any line before making the video.")
    rows = [{"Narration": s.narration, "Scene (English, for the video AI)": s.visual_prompt}
            for s in script.scenes]
    edited = st.data_editor(pd.DataFrame(rows), num_rows="dynamic", use_container_width=True, key="editor")

    if st.button("2. Make video", type="primary"):
        scenes = [Scene(narration=r["Narration"], visual_prompt=r["Scene (English, for the video AI)"])
                  for r in edited.fillna("").to_dict("records") if r.get("Narration") and r.get("Scene (English, for the video AI)")]
        final_script = CookingScript(title=script.title, title_en=script.title_en, scenes=scenes)
        bar = st.progress(0.0, text="Starting")
        try:
            path = make_video(final_script, st.session_state.lang, aspect_ratio, subtitles,
                              progress=lambda msg, frac: bar.progress(min(frac, 1.0), text=msg))
            st.session_state.video = str(path)
        except Exception as e:
            st.error(str(e))

if video := st.session_state.get("video"):
    st.video(video)
    with open(video, "rb") as f:
        st.download_button("Download MP4", f, file_name="cooking-video.mp4", mime="video/mp4")
    st.caption(f"Saved at: {video}")
