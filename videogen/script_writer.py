"""Step 1: turn a Malayalam or English idea into a scene-by-scene video script, and edit it later.

Google Gemini (free tier) reads Malayalam directly, so no separate translation step is
needed. Picture descriptions and stock-video search words are in English; narration is
written in the language the user picks. Works for any topic, not only cooking.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from . import config

LANG_NAMES = {"ml": "Malayalam (Malayalam script)", "en": "simple, warm English"}


class Scene(BaseModel):
    visual_prompt: str = Field(
        description="English description of the picture for this scene, detailed enough for an AI image generator."
    )
    narration: str = Field(description="What the voiceover says during this scene.")
    search_terms: str = Field(
        default="",
        description="2 to 4 simple English words to find a matching real stock video, e.g. 'city street night'.",
    )


class VideoScript(BaseModel):
    title: str = Field(description="Video title in the narration language.")
    title_en: str = Field(description="Video title in English.")
    scenes: list[Scene]


SCENE_RULES = """For each scene:
- visual_prompt: one English paragraph describing a single picture for an AI image generator:
  the subject, the action, the place, the light and the camera angle. Keep the same style,
  people and place in every scene so the video looks like one story. Never ask for text,
  letters, labels or logos in the picture.
- narration: what the voice says during that scene, in {lang}. One or two short sentences
  that a person can say in about {scene_seconds} seconds. Do not repeat the visual description.
- search_terms: 2 to 4 simple English words to find a real stock video of this scene,
  for example "chopping onions", "beach sunset", "office laptop typing". Use common words
  that stock video sites have, not rare names."""

SYSTEM_PROMPT = """You write short videos for YouTube, Instagram Reels and WhatsApp status.
The topic can be anything: cooking, travel, tips, a product, a story, a greeting, education.
Keep facts correct, practical and easy to follow.

You receive the user's idea, which may be in Malayalam or English.

Write the video as a list of scenes.
""" + SCENE_RULES + """

The first scene grabs attention and says what the video is about. The last scene ends with
a short friendly closing line (with only one scene, do both in that scene).
The whole video is about {total_seconds} seconds long. Write exactly {n_scenes} scene(s)."""

EDIT_PROMPT = """You edit an existing short video script. You receive the current script as JSON
and the user's change request (in Malayalam or English).

Return the complete updated script in the same format.
- Change only what the user asks for. Copy every other scene exactly, word for word, so it
  does not have to be made again.
- You may add, remove or reorder scenes if the user asks.
- Narration stays in {lang} unless the user asks for another language.
""" + SCENE_RULES


def scene_plan(target_seconds: int) -> tuple[int, int]:
    """(number of scenes, seconds per scene) for a video of target_seconds (about 6 s a scene)."""
    target_seconds = max(1, int(target_seconds))
    n_scenes = max(1, round(target_seconds / 6))
    return n_scenes, max(1, round(target_seconds / n_scenes))


REFERENCE_NOTE = """

Reference image from the user. Keep this main subject and look in every scene where it fits,
and describe it the same way in every visual_prompt: {reference}"""


def write_script(
    user_prompt: str,
    narration_lang: str = "ml",
    target_seconds: int = 10,
    reference: str = "",
) -> VideoScript:
    """Ask Gemini for a structured video script."""
    if narration_lang not in LANG_NAMES:
        raise ValueError(f"narration_lang must be one of {list(LANG_NAMES)}")
    n_scenes, scene_seconds = scene_plan(target_seconds)
    if config.mock_mode():
        return _mock_script(narration_lang, n_scenes)

    system = SYSTEM_PROMPT.format(
        lang=LANG_NAMES[narration_lang], scene_seconds=scene_seconds, n_scenes=n_scenes,
        total_seconds=target_seconds,
    )
    if reference.strip():
        system += REFERENCE_NOTE.format(reference=reference.strip())
    return _gemini(user_prompt, system)


DESCRIBE_PROMPT = """Describe this reference picture so an AI image generator can draw the same
main subject again in new scenes. In English, at most 60 words: what the main subject is (person,
product, animal, place or object), its shape, colours, clothes or materials, and the picture
style (photo, cartoon, 3D, painting) and light. No opinions, no text that is written in the picture."""


def describe_image(data: bytes, mime_type: str = "image/jpeg") -> str:
    """Gemini (free tier) looks at a reference picture and describes it in a few words."""
    if config.mock_mode():
        return "a test pattern with coloured bars, flat graphic style"
    from google import genai
    from google.genai import types

    client = genai.Client()
    try:
        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=[types.Part.from_bytes(data=data, mime_type=mime_type), DESCRIBE_PROMPT],
        )
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            raise RuntimeError("Gemini free limit reached. Please wait a minute and try again.") from e
        raise
    text = " ".join((response.text or "").split())
    if not text:
        raise RuntimeError("Gemini could not describe this picture. Please try another one.")
    return text[:600]


PICTURE_PROMPT = """You write prompts for an AI image generator (Flux). The user's idea may be in
Malayalam or English. Reply with only the prompt: one English paragraph of at most 80 words that
describes the picture: subject, action, place, light, camera angle and style. Never ask for text,
letters, labels or logos in the picture."""

PICTURE_EDIT = """

This is a change to an existing picture. Its current prompt is:
{previous}
Keep everything the same except what the user asks to change, and reply with the full new prompt."""


def picture_prompt(idea: str, reference: str = "", previous: str = "") -> str:
    """Turn a Malayalam or English idea (or a change to a previous picture) into an English image prompt."""
    if config.mock_mode():
        return (f"{previous}, {idea}" if previous else idea).strip(", ")
    from google import genai
    from google.genai import types

    system = PICTURE_PROMPT
    if previous:
        system += PICTURE_EDIT.format(previous=previous)
    if reference.strip():
        system += REFERENCE_NOTE.format(reference=reference.strip()).replace("every scene", "the picture") \
                                                                   .replace("in every visual_prompt", "in the prompt")
    client = genai.Client()
    try:
        response = client.models.generate_content(
            model=config.GEMINI_MODEL, contents=idea,
            config=types.GenerateContentConfig(system_instruction=system))
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            raise RuntimeError("Gemini free limit reached. Please wait a minute and try again.") from e
        raise
    text = " ".join((response.text or "").split()).strip('"')
    if not text:
        raise RuntimeError("Gemini returned an empty prompt. Please change your words and try again.")
    return text[:900]


def edit_script(script: VideoScript, instruction: str, narration_lang: str = "ml",
                scene_seconds: int = 6) -> VideoScript:
    """Ask Gemini to change an existing script according to the user's request."""
    if config.mock_mode():
        return _mock_edit(script, instruction)
    system = EDIT_PROMPT.format(lang=LANG_NAMES[narration_lang], scene_seconds=scene_seconds)
    content = f"Current script:\n{script.model_dump_json(indent=1)}\n\nChange request:\n{instruction}"
    return _gemini(content, system)


def _gemini(contents: str, system: str) -> VideoScript:
    """Google Gemini free tier with a JSON schema."""
    from google import genai
    from google.genai import types

    client = genai.Client()  # reads GEMINI_API_KEY
    try:
        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=VideoScript,
            ),
        )
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            raise RuntimeError("Gemini free limit reached. Please wait a minute (or until tomorrow) and try again.") from e
        raise
    if isinstance(response.parsed, VideoScript):
        return response.parsed
    if not response.text:
        raise RuntimeError("Gemini returned an empty script. Please change the prompt and try again.")
    return VideoScript.model_validate_json(response.text)


def _mock_script(narration_lang: str, n_scenes: int = 4) -> VideoScript:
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
    terms = ["chicken curry", "chopping onions", "cooking curry pan", "rice curry"]
    return VideoScript(
        title=title, title_en="Kerala Chicken Curry",
        scenes=[Scene(visual_prompt=v, narration=n, search_terms=t)
                for v, n, t in list(zip(shots, lines, terms))[:max(1, n_scenes)]],
    )


def _mock_edit(script: VideoScript, instruction: str) -> VideoScript:
    """Offline edit: changes only the last scene's narration, like a real targeted edit."""
    scenes = [s.model_copy() for s in script.scenes]
    scenes[-1] = scenes[-1].model_copy(update={"narration": scenes[-1].narration + " " + instruction[:60]})
    return script.model_copy(update={"scenes": scenes})
