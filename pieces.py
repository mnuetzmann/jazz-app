"""Song introductions built from reusable pieces.

A whole introduction ("That was X. Here's Y, from Z. Take your time.") almost never repeats, so saving it as one
clip saves almost nothing. Instead it is made of up to three short clips, each saved on its own and reused:

  lead-in   "That was X."                  a couple of wordings per previous song
  intro     "Here's Y, from Z."            a few wordings per song
  remark    "Take your time. ..."          seven in all

The clips are joined into one MP3 and sent as a single announcement, so the player does not know the difference.
Until a song has its few wordings, each play may add a new one (so it sounds as varied as before); after that the
saved wordings are reused and nothing new is generated. INTRO_PIECES=0 turns this off (whole clips, as before).
"""
import os
import random

import announcer
import tts

ENABLED = os.environ.get("INTRO_PIECES", "1") != "0"


def piece_of(entry):
    """'core' for a song's own introduction, 'combined' for an older whole clip with a lead-in or remark attached."""
    if entry.get("piece"):
        return entry["piece"]
    text = entry.get("text", "")
    return "combined" if announcer.has_lead(text) or announcer.has_remark(text) else "core"


def _saved(index, voice_id, match):
    """The wordings already saved (and still on disk) for this voice that match."""
    return [e["text"] for k, e in index.items()
            if e.get("voice") == voice_id and (tts.CACHE / f"{k}.mp3").is_file() and match(e)]


def intro_audio(body, categories):
    """The introduction as one MP3 (bytes). Raises LookupError for an unknown song, tts.TTSError if the voice
    is unavailable and no saved wording of the song's introduction exists."""
    ctx = announcer.intro_context(body, categories)
    if not ctx:
        raise LookupError("unknown song")
    track, cat, previous = ctx
    voice = body.get("voice")
    _, voice_id = tts.resolve_voice(voice)
    index = tts.load_index()
    url = track["url"]
    pools = {
        "core": _saved(index, voice_id, lambda e: e.get("kind") == "intro" and piece_of(e) == "core"
                       and url in (e.get("urls") or [e.get("url")])),
        "lead": _saved(index, voice_id, lambda e: e.get("kind") == "intro_lead" and e.get("prev") == previous["title"])
                if previous else [],
    }
    metas = {
        "core": {"kind": "intro", "piece": "core", "category": cat["id"], "url": url},
        "lead": {"kind": "intro_lead", "piece": "lead", "prev": previous["title"] if previous else ""},
        "remark": {"kind": "intro_remark", "piece": "remark"},
    }
    paths, spoken, all_saved = [], [], True
    for part in announcer.intro_parts(track, cat["label"], previous, pools):
        was_saved = tts.clip_path(part["text"], voice).is_file()
        try:
            paths.append(tts.speak(part["text"], voice, metas[part["piece"]]))
            spoken.append(part["text"])
            all_saved = all_saved and was_saved
        except tts.TTSError:
            if part["piece"] != "core":
                continue  # a missing lead-in or remark is not worth losing the introduction for
            for text in random.sample(part["fallbacks"], len(part["fallbacks"])):  # a saved wording costs nothing
                try:
                    paths.append(tts.speak(text, voice))
                    spoken.append(text)
                    break
                except tts.TTSError:
                    continue
            else:
                raise
    if spoken and all_saved:  # nothing new was needed: say so, as the "voiced ..." lines only show new clips
        said = " ".join(spoken)
        print(f'[announcer] intro (all saved, no cost): "{said if len(said) <= 90 else said[:87] + "..."}"', flush=True)
    return tts.join_mp3(paths)
