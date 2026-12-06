"""Generate a generic, non-sensitive spoken notification using gTTS."""

import os
import uuid

from . import config


VOICE_NOTICE = "WellWish Health Assistant has sent a message in this chat."


def synthesize_reply() -> str | None:
    """Return an MP3 path, or None when gTTS is missing or offline.

    Only a fixed generic notification is sent to the speech service; patient
    summaries and other health information are never submitted to gTTS.
    """
    try:
        from gtts import gTTS
        from gtts.tts import gTTSError
    except ImportError:
        return None

    os.makedirs(config.SCRATCH_DIR, exist_ok=True)
    output_path = os.path.join(config.SCRATCH_DIR, f"tts_{uuid.uuid4().hex}.mp3")
    try:
        gTTS(text=VOICE_NOTICE, lang="en").save(output_path)
    except (gTTSError, OSError):
        if os.path.exists(output_path):
            os.remove(output_path)
        return None
    return output_path
