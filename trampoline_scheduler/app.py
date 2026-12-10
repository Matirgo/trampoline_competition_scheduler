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


def page():
    import streamlit as st

    from trampoline_scheduler.pipeline import COMPETITORS_EXPORT, JUDGES_EXPORT
    from trampoline_scheduler.settings import SettingsError
    from trampoline_scheduler.ui import DOWNLOAD_LABELS, MAIN_DOWNLOADS, form_defaults, run_folder, \
        run_uploads, settings_from_form

    st.set_page_config(page_title="Trampoline Competition Scheduler", page_icon="🤸", layout="centered")
    st.title("Trampoline Competition Scheduler")
    st.caption("Runs on this computer only. Your files are never sent anywhere.")

    defaults = form_defaults()

    # 1. Files ---------------------------------------------------------------
    st.subheader("1. TrampOnline Exports")
    use_sample = st.toggle("Try it with the sample data", value=False)
    competitors = judges = preferences = None
    if not use_sample:
        competitors = st.file_uploader("Competitor list (.xls)", type=["xls", "xlsx"])
        judges = st.file_uploader("Judge list (.xls)", type=["xls", "xlsx"])
        with st.expander("Judge preferences (optional)"):
            st.caption("A copy of 07_People.csv with the pref_ columns filled in: 1 to prefer, 0 to avoid.")
            preferences = st.file_uploader("Preferences (.csv)", type=["csv"])

    # 2. Competition ---------------------------------------------------------
    st.subheader("2. The Competition")
    st.caption("Times are HH:MM on a 5-minute mark, such as 09:00. Add a row for each day, in order.")
    days = st.data_editor(
        defaults["days"], num_rows="dynamic", width="stretch", key="days",
        column_config={
            "name": st.column_config.TextColumn("Day", required=True, help="Matched to judges' availability."),
            "start": st.column_config.TextColumn("Start", help="When the venue opens, set-up included."),
            "end": st.column_config.TextColumn("End", help="When the venue closes, set-down included."),
            "has_break": st.column_config.CheckboxColumn("Lunch break", help="Off for a Friday evening."),
        })

    named = [str(d.get("name") or "").strip() for d in days if str(d.get("name") or "").strip()]
    first_day_setup = st.checkbox(
        f"Set-up at the start of {named[0] if named else 'the first day'}", value=defaults["first_day_setup"],
        help="Untick if the trampolines are put up the day before, so the day starts with the general warm-up.")
    between_days = {}
    if len(named) > 1:
        needed = st.toggle("The trampolines need setting down between days", value=bool(defaults["between_days"]),
                           help="Usually not needed. The last day always ends with set-down.")
        if needed:
            for today, tomorrow in zip(named, named[1:]):
                left, right = st.columns([2, 3])
                chosen = left.checkbox(f"{today} to {tomorrow}", value=today in defaults["between_days"],
                                       key=f"setdown_{today}",
                                       help=f"{tomorrow} then starts with set-up. Otherwise it starts with "
                                            "the general warm-up, as the trampolines stay up.")
                if chosen:
                    between_days[today] = right.select_slider(
                        f"Set-down after {today} (min)", options=[5, 10, 15, 20, 25, 30], key=f"minutes_{today}",
                        value=_nearest(defaults["between_days"].get(today, defaults["setdown_minutes"]), 5, 30),
                        help="It can be a smaller job than the set-down at the end of the competition.")

    left, right = st.columns(2)
    trampolines = left.number_input("Trampolines", min_value=1, max_value=8, value=defaults["trampolines"])
    ultimates = right.multiselect("Ultimates", options=list(range(1, trampolines + 1)),
                                  default=[n for n in defaults["ultimates"] if n <= trampolines],
                                  help="The best trampolines. Elite and Elite-Pro go on these first.")
    dmt_panels = left.number_input("DMT panels", min_value=0, max_value=4, value=defaults["dmt_panels"])
    tumbling_panels = right.number_input("Tumbling panels", min_value=0, max_value=4,
                                         value=defaults["tumbling_panels"])

    left, middle, right = st.columns(3)
    break_minutes = left.select_slider("Lunch break (min)", options=[30, 35, 40, 45, 50, 55, 60],
                                       value=_nearest(defaults["break_minutes"], 30, 60))
    setdown_minutes = middle.select_slider("Final set-down (min)", options=[15, 20, 25, 30],
                                           value=_nearest(defaults["setdown_minutes"], 15, 30),
                                           help="At the end of the last day, before the medal ceremony.")
    ceremony_minutes = right.select_slider("Medal ceremony (min)", options=[30, 35, 40, 45, 50, 55, 60],
                                           value=_nearest(defaults["medal_ceremony_minutes"], 30, 60),
                                           help="Ends when the last day ends, straight after set-down.")

    with st.expander("More options"):
        goal = st.radio("Aim for", options=["fewest_judges", "finish_earliest"],
                        index=0 if defaults["goal"] == "fewest_judges" else 1, horizontal=True,
                        format_func=lambda g: "Fewest judges" if g == "fewest_judges" else "Finish earliest")
        left, right = st.columns(2)
        preferred = left.number_input("Minutes per competitor", min_value=2.0, max_value=5.0, step=0.5,
                                      value=float(defaults["preferred_minutes_per_competitor"]),
                                      help="The time aimed for, covering both routines.")
        warmup = right.select_slider("Warm-up per flight (min)", options=[10, 15, 20],
                                     value=_nearest(defaults["warmup_minutes"], 10, 20))
        st.caption("Everything else comes from config/competition.toml.")

    # 3. Run -----------------------------------------------------------------
    st.subheader("3. Make the Timetable")
    if st.button("Make the timetable", type="primary", width="stretch"):
        form = {"days": days, "trampolines": trampolines, "ultimates": ultimates, "dmt_panels": dmt_panels,
                "tumbling_panels": tumbling_panels, "break_minutes": break_minutes,
                "setdown_minutes": setdown_minutes, "medal_ceremony_minutes": ceremony_minutes,
                "goal": goal, "preferred_minutes_per_competitor": preferred, "warmup_minutes": warmup,
                "between_days": between_days, "first_day_setup": first_day_setup}
        st.session_state.pop("outcome", None)
        if not use_sample and (competitors is None or judges is None):
            st.error("Add both the competitor list and the judge list first.")
        else:
            try:
                settings = settings_from_form(form)
                with st.spinner("Making the timetable and filling the panels. This takes a few seconds..."):
                    if use_sample:
                        outcome = run_folder(SAMPLE_DIR, COMPETITORS_EXPORT, JUDGES_EXPORT, settings)
                    else:
                        outcome = run_uploads(
                            (competitors.name, competitors.getvalue()), (judges.name, judges.getvalue()),
                            settings, (preferences.name, preferences.getvalue()) if preferences else None)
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


def _results(st, outcome, labels, main_downloads):
    st.success("Done. Download the files below.")
    for day, finish, judging in outcome.days:
        st.markdown(f"**{day}:** competing finishes at {finish}, with {judging} people judging (paid lunches).")
    if outcome.ceremony:
        st.markdown(f"**Medal ceremony:** {outcome.ceremony}")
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
