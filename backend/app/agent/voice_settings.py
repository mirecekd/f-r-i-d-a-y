# backend/app/agent/voice_settings.py
"""Language, voice and thinking pinning: validation of `set_language` / `set_voice` / `set_thinking` and the extra fields of the `models` message."""

from typing import Any

from app.agent import prefs, thinking, thinking_levels
from app.voice.language import LANGUAGES, current_language, language_list
from app.voice.voices import current_voice, is_valid, voices_for

NEXT_SESSION_NOTICE = "The change takes effect in the next voice session"


def models_fields(chat_model: str, agent_model: str) -> dict[str, Any]:
    """language, languages, voice, voices (of the pinned chat model) and thinking fields for the `models` message.

    `thinking` and `thinking_levels` are the old global fields (older clients); `thinking_by_role` is per model."""
    return {
        "language": current_language(),
        "languages": language_list(),
        "voice": current_voice(chat_model),
        "voices": voices_for(chat_model),
        "thinking": thinking.current(chat_model),
        "thinking_levels": list(thinking.LEVELS),
        "thinking_by_role": thinking_levels.by_role(agent_model, chat_model),
    }


def apply_language(msg: dict) -> str | None:
    """Pin the language; returns an error text for an unknown code."""
    code = msg.get("language")
    if not isinstance(code, str) or code not in LANGUAGES:
        return f"set_language: unknown language {code}"
    prefs.save_language(code)
    return None


def apply_voice(chat_model: str, msg: dict) -> str | None:
    """Pin the voice for the current chat model; returns an error text for a voice the model does not offer."""
    voice = msg.get("voice")
    if not isinstance(voice, str) or not is_valid(chat_model, voice):
        return f"set_voice: voice {voice} is not available for model {chat_model}"
    prefs.save_voice(chat_model, voice)
    return None


def apply_thinking(agent_model: str, chat_model: str, msg: dict) -> str | None:
    """Pin a thinking level. With a `role` ('agent' | 'chat') the level must be one that role's model offers;
    without a role (older clients) any known level is stored for both pinned models.

    Returns an error text for an unknown role or a level that is not offered."""
    level, role = msg.get("level"), msg.get("role")
    models = {"agent": agent_model, "chat": chat_model}
    if role is not None and role not in models:
        return f"set_thinking: unknown role {role}"
    if role is None:
        if not isinstance(level, str) or level not in thinking.LEVELS:
            return f"set_thinking: unknown level {level}"
        for model in set(models.values()):
            prefs.save_thinking_for(model, level)
        return None
    offered = thinking_levels.levels_for(models[role], role)
    if not isinstance(level, str) or level not in offered:
        return f"set_thinking: level {level} is not offered for {models[role]}, allowed: {', '.join(offered) or 'none'}"
    prefs.save_thinking_for(models[role], level)
    return None
