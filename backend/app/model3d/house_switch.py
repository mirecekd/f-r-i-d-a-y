# backend/app/model3d/house_switch.py
"""The one switch for the house: FRIDAY_HOUSE_TOOLS=1 offers the house and building tools and prompt lines to the model again."""

import os


def house_tools_enabled() -> bool:
    return os.getenv("FRIDAY_HOUSE_TOOLS", "").strip() == "1"
