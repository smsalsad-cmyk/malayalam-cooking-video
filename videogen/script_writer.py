"""Step 1: turn a Malayalam or English prompt into a scene-by-scene cooking script.

Claude reads Malayalam directly, so no separate translation step is needed.
Scene descriptions for the video model are always written in English (video
models follow English best). Narration is written in the language the user picks.
"""

from __future__ import annotations

import anthropic
from pydantic import BaseModel, Field

from . import config

LANG_NAMES = {"ml": "Malayalam (Malayalam script)", "en": "simple, warm English"}


class Scene(BaseModel):
    visual_prompt: str = Field(
        description="English description of what the camera shows in this shot, for an AI video model."
    )
    narration: str = Field(description="What the voiceover says during this shot.")


class CookingScript(BaseModel):
    title: str = Field(description="Video title in the narration language.")
    title_en: str = Field(description="Video title in English.")
    scenes: list[Scene]


SYSTEM_PROMPT = """You write short cooking videos for YouTube Shorts, Instagram Reels and YouTube.
The viewer is a home cook. Keep the recipe correct, practical and easy to follow.

You receive the user's idea, which may be in Malayalam or English.

Write the video as a list of scenes. For each scene:
- visual_prompt: one English paragraph for an AI video generator. Describe one continuous shot:
  the food, the action (chopping, frying, pouring), the utensils, camera angle and movement,
  and light. Keep the same kitchen, the same pan and the same style in every scene so the
  clips look like one video. Show hands only, no faces. Never ask for text, letters, labels
  or logos in the picture, because video models write text badly.
- narration: what the voice says during that shot, in {lang}. One or two short sentences
  that a person can say in about {scene_seconds} seconds. Mention quantities and times
  where they matter. Do not repeat the visual description word for word.

The first scene shows the finished dish and says what we are making. The last scene shows
the dish served and ends with a short friendly line.
Write about {n_scenes} scenes."""


def write_script(
    user_prompt: str,
    narration_lang: str = "ml",
    target_seconds: int = 60,
    scene_seconds: int = 7,
) -> CookingScript:
    """Ask Claude for a structured cooking script."""
    if narration_lang not in LANG_NAMES:
        raise ValueError(f"narration_lang must be one of {list(LANG_NAMES)}")

    if config.mock_mode():
        return _mock_script(user_prompt, narration_lang)

    n_scenes = max(3, round(target_seconds / scene_seconds))
    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        system=SYSTEM_PROMPT.format(
            lang=LANG_NAMES[narration_lang], scene_seconds=scene_seconds, n_scenes=n_scenes
        ),
        messages=[{"role": "user", "content": user_prompt}],
        output_format=CookingScript,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request. Please change the prompt and try again.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise RuntimeError("The script came back incomplete. Please try again with a shorter video.")
    return response.parsed_output


def _mock_script(user_prompt: str, narration_lang: str) -> CookingScript:
    """Fixed script used when MOCK_MODE=1, so the app can be tested without API keys."""
    if narration_lang == "ml":
        lines = [
            "ഇന്ന് നമുക്ക് നാടൻ ചിക്കൻ കറി ഉണ്ടാക്കാം.",
            "ആദ്യം ഉള്ളി ചെറുതായി അരിഞ്ഞ് എണ്ണയിൽ വഴറ്റുക.",
            "ഇനി ചിക്കനും മസാലയും ചേർത്ത് പത്ത് മിനിറ്റ് വേവിക്കുക.",
            "ചോറിനോടൊപ്പം ചൂടോടെ വിളമ്പാം. കഴിച്ചു നോക്കൂ!",
        ]
        title = "നാടൻ ചിക്കൻ കറി"
    else:
        lines = [
            "Today we are making a simple Kerala chicken curry.",
            "First, slice the onions and fry them in coconut oil until golden.",
            "Now add the chicken and the masala, and cook for ten minutes.",
            "Serve hot with rice. Enjoy your meal!",
        ]
        title = "Kerala Chicken Curry"
    shots = [
        "Close-up of a finished Kerala chicken curry in a clay pot, steam rising, warm light.",
        "Hands slicing red onions on a wooden board, then frying them in a black pan.",
        "Chicken pieces and red masala stirred in the pan with a wooden spoon, bubbling.",
        "Curry served on a banana leaf with white rice, slow camera push in.",
    ]
    return CookingScript(
        title=title,
        title_en="Kerala Chicken Curry",
        scenes=[Scene(visual_prompt=v, narration=n) for v, n in zip(shots, lines)],
    )
