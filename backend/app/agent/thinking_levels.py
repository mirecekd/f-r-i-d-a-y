# backend/app/agent/thinking_levels.py
"""Which thinking levels a model really accepts, derived from the tables in thinking.py / thinking_litellm.py and the catalog caps."""

from app.agent import thinking, thinking_litellm
from app.agent.catalog import catalog


def levels_for(model: str, role: str) -> list[str]:
    """Levels offered for `model` in `role` ('chat' = Live model, 'agent' = Gemini text or LiteLLM); [] when it takes none."""
    if role == "chat":
        return _gemini_levels(thinking.LIVE, model)
    provider = catalog.provider_of(model) or ("gemini" if model.startswith("gemini") else None)
    if provider == "gemini":
        return _gemini_levels(thinking.AGENT, model)
    if provider is None:
        return list(thinking.LEVELS)
    if model in thinking_litellm.REJECTED or not catalog.has_cap(model, "reasoning"):
        return []
    ceiling = thinking_litellm.CEILING.get(model) or catalog.max_effort(model)
    return list(thinking.LEVELS if ceiling in ("xhigh", "max") else thinking.GEMINI_LEVELS)


def _gemini_levels(table: thinking.Rejections, model: str) -> list[str]:
    if model in table.no_config:
        return []
    bad = table.bad_levels.get(model, set())
    return [x for x in thinking.GEMINI_LEVELS if x not in bad]


def effective_level(model: str, role: str) -> str:
    """The pinned level of `model` moved to the nearest offered one at or above it (else the strongest offered)."""
    level = thinking.current(model)
    offered = levels_for(model, role)
    if not offered or level in offered:
        return level
    start = thinking.LEVELS.index(level)
    return next((x for x in offered if thinking.LEVELS.index(x) >= start), offered[-1])


def by_role(agent_model: str, chat_model: str) -> dict[str, dict]:
    """`thinking_by_role` of the `models` message: model, level and offered levels for each role."""
    return {
        role: {"model": model, "level": effective_level(model, role), "levels": levels_for(model, role)}
        for role, model in (("agent", agent_model), ("chat", chat_model))
    }
