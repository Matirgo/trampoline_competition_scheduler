"""
The scheduler's app: a simple page in the browser for organisers.

Start it with:

    python -m trampoline_scheduler.app

or by double-clicking "Start Scheduler.bat". It runs only on this computer:
the page is served to this computer alone (localhost), Streamlit's usage
statistics are switched off, and uploaded files never leave the machine.
"""

import sys
from pathlib import Path

# Settings that keep everything on this computer, passed every time the app starts.
LOCAL_ONLY = {
    "server.address": "localhost",
    "browser.gatherUsageStats": "false",
    "client.toolbarMode": "minimal",
}

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data"


def launch():
    """Start the app on this computer and open it in the browser."""
    from streamlit.web import cli

    sys.argv = ["streamlit", "run", str(Path(__file__).resolve())]
    for name, value in LOCAL_ONLY.items():
        sys.argv += [f"--{name}", value]
    sys.exit(cli.main())


def _key(name):
    """A widget's key. Opening a saved plan changes every key, so each widget starts from the plan."""
    import streamlit as st

    version = st.session_state.get("form_version", 0)
    return name if not version else f"{name}@{version}"


def _signature(*files):
    """Something that changes when any of the uploaded files does."""
    import hashlib

    return tuple((f.name, hashlib.sha256(f.getvalue()).hexdigest()) for f in files if f is not None)


def page():
    import streamlit as st

    from trampoline_scheduler.pipeline import COMPETITORS_EXPORT, JUDGES_EXPORT
    from trampoline_scheduler.plan_file import read_plan
    from trampoline_scheduler.settings import SettingsError
    from trampoline_scheduler.ui import DOWNLOAD_LABELS, MAIN_DOWNLOADS, form_defaults, read_sample, \
        read_uploads, run_folder, run_uploads, settings_data_from_form, settings_from_form

    st.set_page_config(page_title="Trampoline Competition Scheduler", page_icon="🤸", layout="centered")
    st.title("Trampoline Competition Scheduler")
    st.caption("Runs on this computer only. Your files are never sent anywhere.")

    # A saved plan fills in the whole form, with its judge preferences and links.
    with st.expander("Open a saved plan"):
        saved = st.file_uploader("Saved plan (.toml)", type=["toml"], key="plan_file",
                                 help="Saved with Save this plan at the bottom of the page.")
        if saved is not None and _signature(saved) != st.session_state.get("plan_signature"):
            try:
                data, preferences, links = read_plan(saved.getvalue())
                form_defaults(data)  # Checks it can fill the form.
            except Exception as error:  # Shown, not raised: it's the organiser's file.
                st.error(f"That file can't be opened as a plan: {error}")
            else:
                st.session_state.update(plan_signature=_signature(saved), plan_data=data,
                                        plan_preferences=preferences, links=links,
                                        form_version=st.session_state.get("form_version", 0) + 1)
                st.session_state.pop("judge_tables", None)
                st.session_state.pop("display_seed", None)
                st.rerun()
        if st.session_state.get("plan_data") is not None:
            st.caption("The form below starts from the saved plan.")
    plan_data = st.session_state.get("plan_data")
    defaults = form_defaults(plan_data)
    # The organisers' fixes for particular classes, from the settings or the saved plan to start with.
    if st.session_state.get("fixes_version") != st.session_state.get("form_version", 0):
        st.session_state.update(fixes=defaults["fixed"], fixes_version=st.session_state.get("form_version", 0))

    # 1. Files ---------------------------------------------------------------
    st.subheader("1. TrampOnline Exports")
    use_sample = st.toggle("Try it with the sample data", value=False, key="use_sample")
    competitors = judges = None
    if not use_sample:
        competitors = st.file_uploader("Competitor list (.xls)", type=["xls", "xlsx"], key="competitors_file")
        judges = st.file_uploader("Judge list (.xls)", type=["xls", "xlsx"], key="judges_file")
    files_signature = ("sample",) if use_sample else (
        _signature(competitors, judges) if competitors is not None and judges is not None else None)

    # 2. Competition ---------------------------------------------------------
    st.subheader("2. The Competition")
    days, first_date, not_consecutive, day_problem = _days_section(st, defaults)
    setdown_minutes = _setup_and_setdown_section(st, days, defaults, not_consecutive)

    left, right = st.columns(2)
    trampolines = left.number_input("Trampolines", min_value=1, max_value=8, value=defaults["trampolines"],
                                    key=_key("trampolines"))
    ultimates = right.multiselect("Ultimates", options=list(range(1, trampolines + 1)),
                                  default=[n for n in defaults["ultimates"] if n <= trampolines],
                                  key=_key(f"ultimates_{trampolines}"),
                                  help="The best trampolines. Elite and Elite-Pro go on these first.")
    dmt_panels = left.number_input("DMT panels", min_value=0, max_value=4, value=defaults["dmt_panels"],
                                   key=_key("dmt_panels"))
    tumbling_panels = right.number_input("Tumbling panels", min_value=0, max_value=4,
                                         value=defaults["tumbling_panels"], key=_key("tumbling_panels"))

    left, right = st.columns(2)
    break_minutes = left.select_slider("Lunch break (min)", options=[30, 35, 40, 45, 50, 55, 60],
                                       value=_nearest(defaults["break_minutes"], 30, 60), key=_key("break"))
    ceremony_minutes = right.select_slider("Medal ceremony (min)", options=[30, 35, 40, 45, 50, 55, 60],
                                           value=_nearest(defaults["medal_ceremony_minutes"], 30, 60),
                                           key=_key("ceremony"),
                                           help="Ends when the last day ends, straight after set-down.")
    left, right = st.columns(2)
    walkout_on = left.toggle("Elite Walkout", value=defaults["elite_walkout_minutes"] > 0, key=_key("walkout_on"),
                             help="On a day with Elite or Elite-Pro and a lunch break, every elite competitor walks "
                                  "out straight after lunch.")
    walkout_minutes = 0
    if walkout_on:
        walkout_minutes = right.select_slider("Elite Walkout (min)", options=[5, 10, 15], key=_key("walkout"),
                                              value=_nearest(defaults["elite_walkout_minutes"] or 5, 5, 15))

    with st.expander("More options"):
        goal = st.radio("Aim for", options=["fewest_judges", "finish_earliest"],
                        index=0 if defaults["goal"] == "fewest_judges" else 1, horizontal=True, key=_key("goal"),
                        format_func=lambda g: "Fewest judges" if g == "fewest_judges" else "Finish earliest")
        left, right = st.columns(2)
        preferred = left.number_input("Minutes per competitor", min_value=2.0, max_value=5.0, step=0.5,
                                      value=float(defaults["preferred_minutes_per_competitor"]),
                                      key=_key("preferred"), help="The time aimed for, covering both routines.")
        warmup = right.select_slider("Warm-up per flight (min)", options=[10, 15, 20],
                                     value=_nearest(defaults["warmup_minutes"], 10, 20), key=_key("warmup"))
        below_level = st.checkbox(
            "Allow judges below the level needed, as a last resort", value=defaults["allow_below_level"],
            key=_key("below_level"),
            help="For CJP, DD and Execution. Untick to use only judges at the level each class needs: a place "
                 "nobody qualified can take is left empty, and Things to check compares what allowing them "
                 "would give.")
        st.caption("Everything else comes from config/competition.toml, or the saved plan.")

    form = {"days": days, "trampolines": trampolines, "ultimates": ultimates, "dmt_panels": dmt_panels,
            "tumbling_panels": tumbling_panels, "break_minutes": break_minutes,
            "elite_walkout_minutes": walkout_minutes, "allow_below_level": below_level,
            "setdown_minutes": setdown_minutes, "medal_ceremony_minutes": ceremony_minutes,
            "goal": goal, "preferred_minutes_per_competitor": preferred, "warmup_minutes": warmup,
            "first_date": first_date, "days_not_consecutive": not_consecutive,
            "fixed": st.session_state.get("fixes", [])}
    settings, settings_problem = None, None
    if not day_problem:
        try:
            settings = settings_from_form(form, plan_data)
        except SettingsError as error:
            settings_problem = f"A setting needs changing: {error}"
            st.error(settings_problem)

    # 3. Judges --------------------------------------------------------------
    st.subheader("3. Judges")
    people, judge_preferences, links = None, None, st.session_state.get("links") or {}
    if files_signature is None:
        st.info("Add both TrampOnline files to check who is who, mark judge preferences and see who is "
                "available each day.")
    elif settings is not None:
        if st.session_state.get("files_signature") != files_signature:
            try:
                with st.spinner("Reading the files..."):
                    frames = (read_sample(SAMPLE_DIR, COMPETITORS_EXPORT, JUDGES_EXPORT, settings) if use_sample
                              else read_uploads((competitors.name, competitors.getvalue()),
                                                (judges.name, judges.getvalue()), settings))
            except Exception as error:  # Shown to the organiser rather than crashing the page.
                st.error("These files can't be read. Check they are the TrampOnline exports.")
                with st.expander("Details"):
                    st.exception(error)
                frames = None
            st.session_state.update(files_signature=files_signature if frames is not None else None,
                                    frames=frames)
            st.session_state.pop("judge_tables", None)
        frames = st.session_state.get("frames")
        if frames is not None:
            people, judge_preferences, links = _judges_section(st, frames, settings)

    # 4. Medals --------------------------------------------------------------
    st.subheader("4. Medals")
    form["medals"] = _medals_section(st, defaults, people)

    # 5. Display -------------------------------------------------------------
    st.subheader("5. Display")
    form["display"] = _display_section(st, defaults, days, people, settings)
    if settings is not None:
        try:
            settings = settings_from_form(form, plan_data)
        except SettingsError as error:
            settings, settings_problem = None, f"A setting needs changing: {error}"
            st.error(settings_problem)

    # 6. Run -----------------------------------------------------------------
    st.subheader("6. Make the Timetable")
    left, right = st.columns([3, 2])
    clicked = left.button("Make the timetable", type="primary", width="stretch")
    clicked = clicked or st.session_state.pop("run_again", False)
    _save_button(right, form, plan_data, people, judge_preferences, links, settings_data_from_form)
    if clicked:
        st.session_state.pop("outcome", None)
        if day_problem:
            st.error(day_problem)
        elif files_signature is None:
            st.error("Add both the competitor list and the judge list first.")
        elif settings is None:
            st.error(settings_problem or "Check the form above.")
        else:
            try:
                with st.spinner("Making the timetable and filling the panels. This takes a few seconds..."):
                    if use_sample:
                        outcome = run_folder(SAMPLE_DIR, COMPETITORS_EXPORT, JUDGES_EXPORT, settings,
                                             judge_preferences=judge_preferences, links=links)
                    else:
                        outcome = run_uploads(
                            (competitors.name, competitors.getvalue()), (judges.name, judges.getvalue()),
                            settings, judge_preferences=judge_preferences, links=links)
                st.session_state["outcome"] = outcome
            except SettingsError as error:
                st.error(f"A setting needs changing: {error}")
            except Exception as error:  # Shown to the organiser rather than crashing the page.
                st.error("Something went wrong making the timetable. Check the two files are TrampOnline "
                         "exports.")
                with st.expander("Details"):
                    st.exception(error)

    outcome = st.session_state.get("outcome")
    if outcome is not None:
        _results(st, outcome, DOWNLOAD_LABELS, MAIN_DOWNLOADS)
        _changes_section(st, outcome, settings)
    elif st.session_state.get("fixes"):
        _fixes_list(st)


def _medals_section(st, defaults, people):
    """Medals for guests, and an open or closed competition with its ceremonies. Returns its [medals] table."""
    saved = defaults["medals"]
    medals = {"guests_get_medals": st.checkbox(
        "Guests get medals too", value=bool(saved.get("guests_get_medals")), key=_key("guest_medals"),
        help="Usually guests don't count and don't take a medal. Tick to count them, so a class may need more.")}
    kind = st.radio("The competition is", ["open", "closed"], horizontal=True, key=_key("competition_kind"),
                    index=1 if saved.get("competition") == "closed" else 0,
                    format_func=lambda k: "Fully open: every club can medal" if k == "open"
                    else "Closed: only some clubs can medal in the closed category")
    medals["competition"] = kind
    if kind == "open":
        return medals
    clubs = sorted({p.club for p in (people or {}).values()} | set(saved.get("closed_clubs", [])), key=str.casefold)
    if not clubs:
        st.info("Add the TrampOnline files to choose the clubs in the closed category.")
    medals["closed_clubs"] = st.multiselect("Clubs in the closed category", clubs, key=_key("closed_clubs"),
                                            default=[c for c in saved.get("closed_clubs", []) if c in clubs])
    ceremonies = {"open": "One per class, open: every club can medal",
                  "closed": "One per class, closed: only the closed clubs can medal",
                  "both": "Two per class: one open and one closed"}
    medals["ceremonies"] = st.radio("Medal ceremonies", list(ceremonies), format_func=ceremonies.get,
                                    key=_key("ceremonies"),
                                    index=list(ceremonies).index(saved.get("ceremonies", "open")),
                                    help="The closed results only count the closed clubs' entries, so a class "
                                         "may give fewer closed medals. Two ceremonies can double the medals.")
    if medals["ceremonies"] == "both":
        given = {"both": "Both ceremonies", "open": "Only the open ceremony", "closed": "Only the closed ceremony"}
        medals["medals_for"] = st.radio("Which ceremonies give medals", list(given), format_func=given.get,
                                        horizontal=True, key=_key("medals_for"),
                                        index=list(given).index(saved.get("medals_for", "both")),
                                        help="The other may present something else instead of medals.")
    return medals


def _display_section(st, defaults, days, people, settings):
    """The display: whether there is one, its clubs, times and judges. Returns its [display] table."""
    from datetime import timedelta

    from trampoline_scheduler.ui import JOB_MINUTES

    saved = defaults["display"]
    on = st.toggle("There is a display", value=bool(saved.get("enabled")), key=_key("display_on"),
                   help=DISPLAY_HINT + " It takes the whole floor, usually at the end of the competition, just "
                                       "before set-down.")
    if not on:
        return {"enabled": False}
    display = {"enabled": True}
    clubs = sorted({p.club for p in (people or {}).values()} | set(saved.get("clubs", [])), key=str.casefold)
    if not clubs:
        st.info("Add the TrampOnline files to choose the clubs in the display.")
    display["clubs"] = st.multiselect("Clubs in the display", clubs, key=_key("display_clubs"),
                                      default=[c for c in saved.get("clubs", []) if c in clubs],
                                      help="Each club has at most one entry.")
    names = [d["name"] for d in days]
    left, right = st.columns(2)
    day = left.selectbox("Day", names, key=_key("display_day"),
                         index=names.index(saved["day"]) if saved.get("day") in names else len(names) - 1)
    display["day"] = day if day != names[-1] else None
    start = right.time_input("Display starts (optional)", step=timedelta(minutes=5), key=_key("display_start"),
                             value=_time(saved["start"]) if saved.get("start") else None,
                             help="Leave empty for the end of the day, just before set-down.")
    display["start"] = _clock_text(start)

    count = max(len(display["clubs"]), 1)
    left, right = st.columns(2)
    length_kind = left.radio("Display length", ["fixed", "per_club"], horizontal=True, key=_key("display_length"),
                             index=1 if saved.get("minutes_per_club") or not saved.get("minutes") else 0,
                             format_func=lambda k: "Fixed" if k == "fixed" else "Per club")
    if length_kind == "fixed":
        display["minutes"] = right.select_slider("Minutes", list(range(5, 245, 5)), key=_key("display_minutes"),
                                                 value=_nearest(saved.get("minutes", 60), 5, 240))
    else:
        display["minutes_per_club"] = right.select_slider(
            "Minutes per club", [5, 10, 15], key=_key("display_per_club"),
            value=_nearest(saved.get("minutes_per_club", 10), 5, 15))
    left, right = st.columns(2)
    warmup_kind = left.radio(
        "Display warm-up", ["none", "fixed", "per_club"], horizontal=True, key=_key("display_warmup_kind"),
        index=2 if saved.get("warmup_minutes_per_club") else 1 if saved.get("warmup_minutes") else 0,
        format_func={"none": "None", "fixed": "Fixed", "per_club": "Per club"}.get)
    if warmup_kind == "fixed":
        display["warmup_minutes"] = right.select_slider(
            "Warm-up minutes", JOB_MINUTES[:12], key=_key("display_warmup"),
            value=_nearest(saved.get("warmup_minutes", 15), 5, 60))
    elif warmup_kind == "per_club":
        display["warmup_minutes_per_club"] = right.select_slider(
            "Warm-up minutes per club", list(range(1, 16)), key=_key("display_warmup_per_club"),
            value=min(max(int(saved.get("warmup_minutes_per_club", 3)), 1), 15))
    left, right = st.columns(2)
    display["setup_minutes"] = left.select_slider("Display set-up (min)", list(range(0, 65, 5)),
                                                  key=_key("display_setup"),
                                                  value=_nearest(saved.get("setup_minutes", 0), 0, 60))
    display["setdown_minutes"] = right.select_slider("Display set-down (min)", list(range(0, 65, 5)),
                                                     key=_key("display_setdown"),
                                                     value=_nearest(saved.get("setdown_minutes", 0), 0, 60))

    trampolines = list(range(1, (settings.venue.trampolines if settings else 1) + 1))
    floors = {"closed": "Nothing else", "free_bouncing": "Free bouncing", "competing": "Competing carries on"}
    for part, label, on_part in (("setup", "set-up", display["setup_minutes"]),
                                 ("warmup", "warm-up", warmup_kind != "none"),
                                 ("setdown", "set-down", display["setdown_minutes"])):
        if not on_part:
            continue
        left, right = st.columns(2)
        floor = left.radio(f"During the display {label}", list(floors), format_func=floors.get,
                           key=_key(f"display_{part}_floor"),
                           index=list(floors).index(saved.get(f"{part}_floor", "closed")))
        display[f"{part}_floor"] = floor
        if floor == "free_bouncing":
            display[f"{part}_trampolines"] = right.multiselect(
                "On trampolines", trampolines, key=_key(f"display_{part}_trampolines"),
                default=[n for n in saved.get(f"{part}_trampolines", trampolines) if n in trampolines])

    st.markdown("**Display judges**")
    st.caption("Anyone in the judge file can judge the display, apart from people from the clubs performing, "
               "unless there's nobody else. It's a separate panel, so it doesn't count towards using fewer judges.")
    left, right = st.columns(2)
    display["judges"] = left.number_input("How many judges, head judge included", min_value=1, max_value=15,
                                          value=int(saved.get("judges", 3)), key=_key("display_judges"))
    display["judge_choice"] = right.radio(
        "Choose them", ["random", "blank"], key=_key("display_choice"),
        index=1 if saved.get("judge_choice") == "blank" else 0,
        format_func=lambda c: "Pick a varied panel for me" if c == "random" else "Leave blank to fill in by hand")
    from trampoline_scheduler.people import judge_order

    judges = [p.label for p in judge_order(people or {})[0]]
    auto = "Most experienced (picked for me)"
    head = saved.get("head_judge", "auto")
    head_options = [auto, *judges] + ([head] if head not in ("auto", *judges) else [])
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    chosen = left.selectbox("Head judge", head_options, key=_key("display_head"),
                            index=head_options.index(head) if head != "auto" else 0,
                            help="The most experienced competes or judges at the highest level.")
    display["head_judge"] = "auto" if chosen == auto else chosen
    seed = st.session_state.setdefault("display_seed", int(saved.get("judge_seed", 0)))
    if display["judge_choice"] == "random" and right.button("Pick again", width="stretch", key="display_pick_again",
                                                             help="A different varied panel, next time the "
                                                                  "timetable is made."):
        st.session_state["display_seed"] = seed + 1
        st.session_state["run_again"] = st.session_state.get("outcome") is not None
        st.rerun()
    display["judge_seed"] = seed
    return display


def _changes_section(st, outcome, settings):
    """
    Fix a class's day, time, panel or place in the order, then make the
    timetable again around it.
    """
    from datetime import timedelta

    from trampoline_scheduler.settings import panel_name
    from trampoline_scheduler.ui import fix_block

    st.subheader("7. Change the Timetable")
    st.caption("Fix a class where you want it, then make the timetable again. Everything else is planned around "
               "it. If a fixed time can't work, the class goes at the nearest time that does, and it's flagged.")
    rows = outcome.schedule
    if not rows or settings is None:
        return
    names = [c for row in rows for c in row["classes"]]
    where = {c: row for row in rows for c in row["classes"]}
    fixes = {block["class"]: block for block in st.session_state.get("fixes", [])}
    with st.container(border=True):
        chosen = st.selectbox(
            "Class", names, key="change_class",
            format_func=lambda c: (f"{c}: {where[c]['day']}, {where[c]['panel']}, competing "
                                   f"{where[c]['start']} - {where[c]['end']}"
                                   + (f" (in {where[c]['name']})" if where[c]["name"] != c else "")))
        current = fixes.get(chosen, {})
        key = f"change_{chosen}"
        days = [d.name for d in settings.days]
        left, right = st.columns(2)
        day = left.selectbox("Day", ["Any", *days], key=f"{key}_day",
                             index=(["Any", *days].index(current["day"]) if current.get("day") in days else 0))
        panels = [panel_name(kind, n) for kind, count in (("Trampoline", settings.venue.trampolines),
                                                          ("DMT", settings.venue.dmt_panels),
                                                          ("Tumbling", settings.venue.tumbling_panels))
                  for n in range(1, count + 1)]
        panel = right.selectbox("Panel", ["Any", *panels], key=f"{key}_panel",
                                index=(["Any", *panels].index(current["panel"]) if current.get("panel") in panels
                                       else 0))
        timing_options = ["Scheduler decides", "Exact time", "Between times"]
        timing = st.radio("When", timing_options, horizontal=True, key=f"{key}_timing",
                          index=1 if current.get("start") else 2 if (current.get("not_before") or
                                                                    current.get("not_after")) else 0)
        start = not_before = not_after = None
        time_is = current.get("time_is", "competing")
        if timing != "Scheduler decides":
            time_is = st.radio("The time is when it starts", ["competing", "warmup"], horizontal=True,
                               key=f"{key}_time_is", index=0 if time_is == "competing" else 1,
                               format_func=lambda t: "Competing" if t == "competing" else "Warming up")
            step = timedelta(minutes=5)
            if timing == "Exact time":
                start = st.time_input("Starts at", value=_time(current.get("start") or where[chosen]["start"]),
                                      step=step, key=f"{key}_start")
            else:
                left, right = st.columns(2)
                not_before = left.time_input("No sooner than", step=step, key=f"{key}_not_before",
                                             value=_time(current["not_before"]) if current.get("not_before")
                                             else None)
                not_after = right.time_input("No later than", step=step, key=f"{key}_not_after",
                                             value=_time(current["not_after"]) if current.get("not_after") else None)
        others = [c for c in names if c != chosen]
        left, right = st.columns(2)
        after = left.selectbox("Runs after", ["Nothing in particular", *others], key=f"{key}_after",
                               index=(["Nothing in particular", *others].index(current["after"])
                                      if current.get("after") in others else 0))
        after_how = current.get("after_how", "later")
        if after != "Nothing in particular":
            after_how = right.radio("How", ["next", "later"], key=f"{key}_after_how",
                                    index=0 if after_how == "next" else 1,
                                    format_func=lambda h: ("Straight after, same trampoline" if h == "next"
                                                           else "Once it finishes, any trampoline"))
        block = fix_block(chosen, None if day == "Any" else day, _clock_text(start), _clock_text(not_before),
                          _clock_text(not_after), time_is, None if panel == "Any" else panel,
                          None if after == "Nothing in particular" else after, after_how)
        left, right = st.columns(2)
        if left.button("Keep this change", width="stretch", key=f"{key}_keep"):
            kept = [b for b in st.session_state.get("fixes", []) if b["class"] != chosen]
            if len(block) > 1:
                kept.append(block)
            st.session_state["fixes"] = kept
            st.rerun()
        if chosen in fixes and right.button("Remove this class's change", width="stretch", key=f"{key}_remove"):
            st.session_state["fixes"] = [b for b in st.session_state.get("fixes", []) if b["class"] != chosen]
            st.rerun()
    _fixes_list(st)


def _fixes_list(st):
    """The changes kept so far, and a button to make the timetable again with them."""
    from trampoline_scheduler.ui import describe_block

    fixes = st.session_state.get("fixes", [])
    if not fixes:
        return
    st.markdown("**Changes kept**")
    for block in fixes:
        st.markdown(f"- {describe_block(block)}")
    left, right = st.columns(2)
    if left.button("Make the timetable again", type="primary", width="stretch", key="run_again_button"):
        st.session_state["run_again"] = True
        st.rerun()
    if right.button("Clear every change", width="stretch", key="clear_fixes"):
        st.session_state["fixes"] = []
        st.rerun()


def _save_button(container, form, plan_data, people, preferences, links, data_from_form):
    """A download of everything on the page, to open again later."""
    from trampoline_scheduler.plan_file import plan_toml

    preferences = preferences if preferences is not None else _pending_preferences()
    try:
        text = plan_toml(data_from_form(form, plan_data), people, preferences, links)
    except Exception:  # Something on the form can't be saved yet, such as an empty time.
        container.button("Save this plan", disabled=True, width="stretch", help="Finish the form first.")
        return
    container.download_button("Save this plan", text, file_name="Competition_Plan.toml", mime="text/plain",
                               width="stretch", help="Everything on this page, including judge preferences and "
                                                     "who is who, to open again with Open a saved plan.")


def _pending_preferences():
    import streamlit as st

    return st.session_state.get("plan_preferences") or {}


def _judges_section(st, frames, settings):
    """
    Who is who, the judges' P and X marks and who is available each day.
    Returns (people, preferences, links).
    """
    from trampoline_scheduler.preferences import CHOICES, SHEET_COLUMNS, TIP, YES
    from trampoline_scheduler.ui import NOT_COMPETING, availability_check, competitor_choices, judging_shortages, \
        links_from_table, links_of, links_table, match_people, preference_sheet_bytes, preferences_from_table, \
        preferences_from_upload

    automatic, report = match_people(frames, settings)
    links = st.session_state.get("links") or {}
    people, report = match_people(frames, settings, links) if links else (automatic, report)
    competing = sum(p.is_competing for p in people.values())
    both = sum(p.is_competing and p.judging is not None for p in people.values())
    judging = sum(p.judging is not None for p in people.values())
    st.markdown(f"Read **{competing}** competitors and **{judging}** judges. **{both}** do both.")

    # The tables keep the rows they started with, so edits stay put.
    tables = st.session_state.get("judge_tables")
    if tables is None:
        from trampoline_scheduler.preferences import preference_sheet

        from trampoline_scheduler.ui import tie_warnings

        tables = {"links": links_table(people, report), "ties": tie_warnings(people),
                  "preferences": preference_sheet(people, st.session_state.get("plan_preferences") or {}),
                  "version": st.session_state.get("judge_tables_version", 0) + 1}
        st.session_state.update(judge_tables=tables, judge_tables_version=tables["version"])

    # Who is who.
    choices = competitor_choices(automatic)
    flagged = int(tables["links"]["Please check"].sum())
    with st.expander(f"Who is who ({flagged} to check)" if flagged else "Who is who", expanded=bool(flagged)):
        st.markdown(
            "The competitor list and the judge list don't share an ID, so the scheduler works out **which judge is "
            "which competitor** from their name and club. It matters because nobody can judge their own class, "
            "or judge while they're competing.\n"
            "- Each row is one person from the judge list. **Same person as** shows the competitor they are, or "
            f"*{NOT_COMPETING}*.\n"
            "- **Please check** is ticked where the scheduler had to guess: two people with the same name and "
            "club (matched by level, highest with highest), or a judge whose name is spelled a little differently "
            "from a competitor in the same club. It's only a reminder to look at that row.\n"
            f"- If a row is wrong, choose the right competitor under **Same person as**, or *{NOT_COMPETING}*.")
        for detail in tables.get("ties", []):
            st.warning(detail)
        edited = st.data_editor(
            tables["links"], key=_key(f"links_{tables['version']}"), hide_index=True, width="stretch",
            disabled=["Please check", "Judge ID", "Judge file name", "Club", "Can judge"],
            column_config={
                "Please check": st.column_config.CheckboxColumn(
                    "Please check", help="Ticked where the scheduler had to guess who this is. Look at this row."),
                "Same person as": st.column_config.SelectboxColumn(
                    "Same person as", options=[NOT_COMPETING, *choices], required=True, width="large"),
            })
        new_links = links_from_table(edited, choices, links_of(automatic))
        if new_links != links:
            st.session_state["links"] = new_links
            st.rerun()
        for issue in report.links_not_used:
            st.warning(f"{issue[0]} ({issue[1]}): {issue[2]}")

    # Preferences.
    with st.expander("Judge preferences"):
        st.caption(TIP)
        marks = {title: st.column_config.SelectboxColumn(
                     title, options=[YES] if title == "All day" else list(CHOICES.values()), width="medium")
                 for title in SHEET_COLUMNS}
        order = ["Name", "Club", "Competes in", "Can judge", *SHEET_COLUMNS]
        table = tables["preferences"].replace({"": None})
        edited_preferences = st.data_editor(
            table, key=_key(f"preferences_{tables['version']}"), hide_index=True, width="stretch",
            column_order=order, disabled=["Name", "Club", "Judge ID", "Competes in", "Can judge", "Availability"],
            column_config=marks)
        preferences = preferences_from_table(edited_preferences)

        st.caption("Or use Excel: download the sheet, choose from the list in each cell, then add it here.")
        left, right = st.columns(2)
        left.download_button("Download the preferences sheet", preference_sheet_bytes(people, preferences),
                             file_name="Judge_Preferences.xlsx", width="stretch")
        sheet = right.file_uploader("Add a filled-in sheet", type=["xlsx", "csv"], key="preferences_file",
                                    label_visibility="collapsed")
        if sheet is not None and _signature(sheet) != st.session_state.get("preferences_signature"):
            try:
                loaded = preferences_from_upload(sheet.name, sheet.getvalue())
            except Exception as error:  # Shown, not raised: it's the organiser's file.
                st.error(f"That sheet can't be read: {error}")
            else:
                st.session_state.update(preferences_signature=_signature(sheet), plan_preferences=loaded)
                st.session_state.pop("judge_tables", None)
                st.rerun()

    # Who can come each day.
    days, notes = availability_check(people, settings)
    short = [d for d in days if d.short]
    with st.expander("Judges available each day", expanded=bool(short)):
        st.dataframe([{"Day": d.day, "Judges available": d.available, "Every panel at once needs": d.at_once,
                       "": "Short" if d.short else "OK"} for d in days], hide_index=True, width="stretch")
        for day in short:
            st.warning(f"{day.day}: {day.available} judges are available, but running every panel at once needs "
                       f"{day.at_once}. Some panels may have to wait, or the day may not fit.")
        for note in notes:
            st.markdown(f"- {note}")
        shortages = judging_shortages(people, settings)
        if shortages:
            st.warning(f"{len(shortages)} class roles are short of qualified judges.")
            st.dataframe([{"Class": c, "Role": r, "Needed": n, "Qualified": q} for c, r, n, q in shortages],
                         hide_index=True, width="stretch")
    return people, preferences, st.session_state.get("links") or {}


DISPLAY_HINT = ("A 'Display' is an inter-club competition where clubs create gymnastics routines to music that combine elements of various other disciplines. The 'Display' is most commonly seen in the Irish Student Trampoline Open (ISTO) and other such large competitions.")

SETUP_LABELS = {"during": "Set-up on the day", "before": "Done before the day", "none": "Not needed"}
END_OF_DAY_LABELS = {None: "Nothing: the trampolines stay up", "full": "Full set-down",
                     "partial": "Partial set-down", "move": "Move the trampolines"}
WHEN_LABELS = {"during": "On the competition day", "after": "After competing is over"}


def _days_section(st, defaults):
    """
    The number of days, the first day's date and each day's times. Returns
    (days, first date or None, days not consecutive allowed, problem or None).
    """
    from datetime import date, timedelta

    from trampoline_scheduler.settings import WEEKDAYS, day_dates, weekday_gaps
    from trampoline_scheduler.ui import DAY_END, DAY_START, MAX_DAYS, default_weekdays, weekdays_from

    in_file = {d["name"].casefold(): d for d in defaults["days"]}
    left, right = st.columns(2)
    count = left.number_input("Number of days", min_value=1, max_value=MAX_DAYS,
                              value=min(max(len(defaults["days"]), 1), MAX_DAYS), key=_key("day_count"),
                              help="Most competitions are 1 to 3 days.")
    first_date = right.date_input(
        "First competition day (optional)", format="DD/MM/YYYY", key=_key("first_date"),
        value=date.fromisoformat(defaults["first_date"]) if defaults["first_date"] else None,
        help="With a date, every day's date is written in the workbook.")

    if first_date is not None:
        suggested = weekdays_from(WEEKDAYS[first_date.weekday()], count)
    elif [d["name"] for d in defaults["days"]] and len(defaults["days"]) == count and all(
            d["name"] in WEEKDAYS for d in defaults["days"]):
        suggested = [d["name"] for d in defaults["days"]]
    else:
        suggested = default_weekdays(count)
    anchor = first_date.weekday() if first_date is not None else "any"

    st.caption("Pick each day of the week and the venue's hours, set-up and set-down included. Leave Break "
               "starts empty to let the scheduler place the lunch break.")
    names = []
    rows = []
    for number in range(count):
        day_column, start_column, end_column, break_column, when_column = st.columns(
            [3, 2, 2, 2, 2], vertical_alignment="bottom")
        # A new number of days, or a new first date, starts the days afresh.
        name = day_column.selectbox(
            f"Day {number + 1}", WEEKDAYS, index=WEEKDAYS.index(suggested[number]),
            key=_key(f"weekday_{count}_{anchor}_{number}"), disabled=number == 0 and first_date is not None,
            help="The first day follows the date." if number == 0 and first_date is not None else
            "Matched to the judges' availability in TrampOnline.")
        if number == 0 and first_date is not None:
            name = WEEKDAYS[first_date.weekday()]
        saved = in_file.get(name.casefold(), {})
        start = start_column.time_input("Start", value=_time(saved.get("start", DAY_START)), step=timedelta(minutes=5),
                                        key=_key(f"start_{number}_{name}"))
        end = end_column.time_input("End", value=_time(saved.get("end", DAY_END)), step=timedelta(minutes=5),
                                    key=_key(f"end_{number}_{name}"))
        has_break = break_column.checkbox("Lunch break", value=saved.get("has_break", True),
                                          key=_key(f"break_{number}_{name}"), help="Untick for a short session with no lunch break, such as a Friday evening.")
        break_start = None
        if has_break:
            break_start = when_column.time_input(
                "Break starts", value=_time(saved["break_start"]) if saved.get("break_start") else None,
                step=timedelta(minutes=5), key=_key(f"break_start_{number}_{name}"),
                help="Optional. Fixes when the lunch break starts on this day.")
        names.append(name)
        rows.append({"name": name, "start": _clock_text(start), "end": _clock_text(end), "has_break": has_break,
                     "break_start": _clock_text(break_start)})

    if first_date is not None:
        st.caption(" · ".join(f"{name} {when.day} {when:%b %Y}"
                              for name, when in zip(names, day_dates(names, first_date))))

    if len(set(names)) != len(names):
        return rows, first_date, False, "Each day needs a different day of the week."
    gaps = weekday_gaps(names)
    not_consecutive = False
    if gaps:
        st.warning("The competition days are not all consecutive: "
                   + ", ".join(f"nothing between {a} and {b}" for a, b in gaps) + ".")
        not_consecutive = st.checkbox("Competition days are not all consecutive",
                                      value=defaults["days_not_consecutive"], key=_key("not_consecutive"),
                                      help="Tick if this is right, to carry on.")
        if not not_consecutive:
            return rows, first_date, False, ("The competition days are not all consecutive. Tick the box under "
                                             "the days if that is right, or change the days.")
    return rows, first_date, not_consecutive, None


def _setup_and_setdown_section(st, days, defaults, not_consecutive):
    """
    Each day's set-up and end-of-day job, written into `days`. A gap between
    days is asked about first. Returns the final set-down's length.
    """
    from trampoline_scheduler.settings import weekday_gaps
    from trampoline_scheduler.ui import JOB_MINUTES

    in_file = {d["name"].casefold(): d for d in defaults["days"]}
    names = [d["name"] for d in days]
    asked = set()  # ("job", day) and ("setup", day) already asked about a gap.

    def ask_setup(container, number):
        day = days[number]
        previous = days[number - 1] if number else None
        after_job = bool(previous and previous.get("end_of_day"))
        saved = in_file.get(day["name"].casefold())
        choices = ["during", "before"] if previous is None else ["during", "before", "none"]
        usual = "during" if previous is None or after_job else "none"
        # The settings file's choice for this day, unless the day before has changed.
        if saved is not None and saved.get("setup") in choices and number < len(defaults["days"]) and (
                defaults["days"][number]["name"] == day["name"]):
            usual = saved["setup"]
        choice = container.radio(
            "Set-up at the start of the day", choices, index=choices.index(usual), horizontal=True,
            format_func=SETUP_LABELS.get, key=_key(f"setup_{number}_{day['name']}_{after_job}"),
            help="'Done before the day' is shown as a note, as it takes no competition time.")
        day["setup"] = choice
        if choice == "during":
            day["setup_minutes"] = container.select_slider(
                "Set-up (min)", JOB_MINUTES, key=_key(f"setup_minutes_{number}_{day['name']}"),
                value=_nearest((saved or {}).get("setup_minutes", 30), 5, 180))

    def ask_job(container, number):
        day = days[number]
        saved = (in_file.get(day["name"].casefold()) or {}).get("end_of_day") or {}
        kinds = list(END_OF_DAY_LABELS)
        kind = container.selectbox("At the end of the day", kinds, index=kinds.index(saved.get("kind")),
                                   format_func=END_OF_DAY_LABELS.get, key=_key(f"job_{number}_{day['name']}"),
                                   help="Usually nothing: the trampolines stay up overnight.")
        if kind is None:
            day["end_of_day"] = None
            return
        from trampoline_scheduler.settings import SETDOWN_KINDS
        left, right = container.columns(2)
        label = left.text_input("Wording on the timetable", key=_key(f"job_label_{number}_{day['name']}_{kind}"),
                                value=saved.get("label") if saved.get("kind") == kind else SETDOWN_KINDS[kind])
        when = right.radio("When", list(WHEN_LABELS), format_func=WHEN_LABELS.get,
                           index=list(WHEN_LABELS).index(saved.get("when", "during")),
                           key=_key(f"job_when_{number}_{day['name']}"),
                           help="After competing is over, it is only a note, as it takes no competition time.")
        job = {"kind": kind, "label": label, "when": when}
        if when == "during":
            job["minutes"] = container.select_slider(
                "How long (min)", JOB_MINUTES, key=_key(f"job_minutes_{number}_{day['name']}"),
                value=_nearest(saved.get("minutes", defaults["setdown_minutes"]), 5, 180),
                help="Straight after the day's last flight.")
        day["end_of_day"] = job

    for day in days:
        day.setdefault("end_of_day", None)
    if not_consecutive:
        for before, after in weekday_gaps(names):
            a, b = names.index(before), names.index(after)
            with st.container(border=True):
                st.markdown(f"**Between {before} and {after}**")
                st.caption("No competing in between. Does the equipment need setting down and up again?")
                ask_job(st, a)
                ask_setup(st, b)
            asked |= {("job", a), ("setup", b)}

    st.markdown("**Set-up and set-down**")
    final_setdown = defaults["setdown_minutes"]
    for number, day in enumerate(days):
        last = number == len(days) - 1
        with st.container(border=True):
            st.markdown(f"**{day['name']}**")
            if ("setup", number) not in asked:
                ask_setup(st, number)
            if last:
                final_setdown = st.select_slider(
                    "Final set-down (min)", JOB_MINUTES, key=_key("final_setdown"), value=_nearest(defaults["setdown_minutes"], 5, 180),
                    help="The competition ends with set-down, then the medal ceremony.")
            elif ("job", number) not in asked:
                ask_job(st, number)
    return final_setdown


def _time(text):
    from datetime import time

    hours, minutes = str(text).split(":")
    return time(int(hours), int(minutes))


def _clock_text(value):
    return None if value is None else f"{value.hour:02d}:{value.minute:02d}"


def _results(st, outcome, labels, main_downloads):
    st.success("Done. Download the files below.")
    for day, finish, judging in outcome.days:
        st.markdown(f"**{day}:** competing finishes at {finish}, with {judging} people judging (paid lunches).")
    if outcome.ceremony:
        st.markdown(f"**Medal ceremony:** {outcome.ceremony}")
    if outcome.display_time:
        st.markdown(f"**Display:** {outcome.display_time}")
    if outcome.display:
        st.markdown("**Display judges**")
        st.dataframe([{"Role": role, "Name": name or "To fill in", "Club": club, "Note": note}
                      for role, name, club, note in outcome.display], hide_index=True, width="stretch")
    medals = outcome.medals
    columns = st.columns(4)
    for column, name in zip(columns, ("Gold", "Silver", "Bronze", "Total")):
        column.metric(f"{name} medals" if name != "Total" else "Medals in all", medals.get(name, 0))

    if outcome.checks:
        with st.expander(f"Things to check ({len(outcome.checks)})", expanded=True):
            for issue, detail in outcome.checks:
                st.markdown(f"- **{issue}:** {detail}")
    else:
        st.info("Nothing to check on the timetable or the judging panels.")
    if outcome.match_issues:
        st.warning(f"{outcome.match_issues} records in the TrampOnline files need checking. "
                   "See the match report.")

    st.subheader("Downloads")
    columns = st.columns(len(main_downloads))
    for column, name in zip(columns, main_downloads):
        if name in outcome.files:
            file_name, content = outcome.files[name]
            column.download_button(labels[name], content, file_name=file_name, width="stretch")
    st.download_button("All files (.zip)", outcome.zip_bytes(), file_name="Competition_Files.zip",
                       width="stretch", type="primary")


def _nearest(value, low, high, step=5):
    """`value` kept within low and high, on a `step` mark, for a slider."""
    value = int(round(float(value) / step) * step)
    return min(max(value, low), high)


def _inside_streamlit():
    """Whether Streamlit is running this file as its page, rather than it being started by hand."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
    except ImportError:
        return False
    return get_script_run_ctx() is not None


if __name__ == "__main__":
    if _inside_streamlit():
        page()
    else:
        launch()
