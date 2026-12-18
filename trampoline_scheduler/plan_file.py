"""
Saving and loading a plan: everything on the app's form, with the
organisers' judge preferences and who-is-who links, in one TOML file.

The file is laid out like config/competition.toml, so it can also be used as
the settings file. The preferences and links go in a [plan] section, which
the settings ignore:

    [[plan.links]]          # A judge who is a competitor with another name,
    judge_id = 10071        # or someone else with the same name and club.
    name = "Ann Byrne"
    club = "DCU"
    number = 2              # The second Ann Byrne of DCU. Default 1.

    [[plan.links]]
    judge_id = 10072
    not_competing = true    # This judge isn't any of the competitors.

    [[plan.preferences]]
    judge_id = 10071
    name = "Ann Byrne"      # For reading the file; the judge ID is what counts.
    club = "DCU"
    pref_judging = "Last resort"   # Always choose first if possible, Prefer,
                                   # Normal, Last resort or Never.
"""

import json
import re
import tomllib

from .people import numbered_key, person_key
from .preferences import ALL_DAY, YES, mark_text, row_values

PLAN = "plan"


def to_toml(data):
    """`data` (dicts, lists and plain values, as tomllib gives) written as TOML."""
    lines = []
    _table(lines, data, [])
    return "\n".join(lines).strip() + "\n"


def _table(lines, data, path):
    plain = {k: v for k, v in data.items() if not _is_table(v) and not _is_table_list(v)}
    if path and (plain or not data):
        lines += ["", f"[{_dotted(path)}]"]
    lines += [f"{_key(k)} = {_value(v)}" for k, v in plain.items() if v is not None]
    for key, value in data.items():
        if _is_table(value):
            _table(lines, value, path + [key])
        elif _is_table_list(value):
            for item in value:
                lines += ["", f"[[{_dotted(path + [key])}]]"]
                lines += [f"{_key(k)} = {_value(v)}" for k, v in item.items()
                          if v is not None and not _is_table(v)]
                for sub, table in ((k, v) for k, v in item.items() if _is_table(v)):
                    _table(lines, table, path + [key, sub])


def _is_table(value):
    return isinstance(value, dict)


def _is_table_list(value):
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)


def _key(key):
    key = str(key)
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key, ensure_ascii=False)


def _dotted(path):
    return ".".join(_key(k) for k in path)


def _value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_value(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def plan_data(settings_data, people=None, preferences=None, links=None):
    """
    The settings data with the preferences and links added under [plan].
    `people` gives each preference's judge ID, name and club.
    """
    data = {k: v for k, v in settings_data.items() if k != PLAN}
    plan = {}
    people = people or {}
    if links:
        rows = []
        for judge_id, key in links.items():
            if key is None:
                rows.append({"judge_id": int(judge_id), "not_competing": True})
            else:
                person = people.get(tuple(key))
                name, club = (person.name, person.club) if person else (key[0], key[1])
                row = {"judge_id": int(judge_id), "name": name, "club": club}
                if len(key) > 2:
                    row["number"] = int(key[2])
                rows.append(row)
        plan["links"] = rows
    if preferences:
        rows = []
        by_id = {p.judging.judge_id: p for p in people.values() if p.judging is not None}
        for key, values in preferences.items():
            person = by_id.get(key[1]) if key[0] == "judge_id" else people.get(tuple(key))
            row = {}
            if person is not None and person.judging is not None:
                row = {"judge_id": person.judging.judge_id, "name": person.name, "club": person.club}
            elif key[0] == "judge_id":
                row = {"judge_id": int(key[1])}
            else:
                row = {"name": key[0], "club": key[1]}
            for column, value in values.items():
                row[column] = (YES if value else "") if column == ALL_DAY else mark_text(value)
            rows.append(row)
        plan["preferences"] = rows
    if plan:
        data[PLAN] = plan
    return data


def plan_toml(settings_data, people=None, preferences=None, links=None):
    """The whole plan as TOML text, for saving."""
    return to_toml(plan_data(settings_data, people, preferences, links))


def read_plan(text):
    """
    (settings data, preferences, links) from a saved plan's text. Raises
    ValueError for a file that isn't TOML.
    """
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"This isn't a saved plan: {error}") from error
    plan = data.pop(PLAN, {})
    links = {}
    for row in plan.get("links", []):
        if "judge_id" not in row:
            continue
        if row.get("not_competing"):
            links[int(row["judge_id"])] = None
        elif row.get("name"):
            links[int(row["judge_id"])] = numbered_key(person_key(row["name"], row.get("club", "")),
                                                       int(row.get("number", 1)))
    preferences = {}
    for row in plan.get("preferences", []):
        values = row_values({k: v for k, v in row.items() if k.startswith("pref_")})
        if not values:
            continue
        if "judge_id" in row:
            preferences[("judge_id", int(row["judge_id"]))] = values
        elif row.get("name"):
            preferences[person_key(row["name"], row.get("club", ""))] = values
    return data, preferences, links
