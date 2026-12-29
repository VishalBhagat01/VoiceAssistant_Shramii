import re

from backend.models.schemas import Details


def period(text):
    for key, pattern in [
        ("midday", r"\b(midday|noon|11 am|11 to 1)\b|दोपहर से पहले"),
        ("morning", r"\b(morning|subah|9 am|9 to 11)\b|सुबह"),
        ("afternoon", r"\b(afternoon|after lunch|dopahar|2 pm|2 to 4)\b|दोपहर"),
        ("evening", r"\b(evening|shaam|sham|5 pm|5 to 7)\b|शाम")
    ]:
        if re.search(pattern, text.lower()):
            return key


def extract(text, field):
    # Local fallback for a single answer or comma-separated details.
    result = {"period": period(text)}
    for part in re.split("[,;।]", text):
        part = part.strip(" .")
        if not part or period(part):
            continue
        if re.search(r"near|next to|beside|opposite|landmark|पास|सामने|paas", part, re.I):
            result["landmark"] = part
        elif field == "problem" or re.search("leak|drain|cool|heat|चल|पानी|ठंड", part, re.I):
            result["problem"] = part
        elif field == "landmark":
            result["landmark"] = part
    return Details.model_validate(result)
