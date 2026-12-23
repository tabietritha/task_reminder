import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
import streamlit as st
from zoneinfo import ZoneInfo
import io
import math
import struct
import wave

DATA_FILE = Path(__file__).with_name("tasks.json")

def local_now():
    return datetime.now(ZoneInfo("Africa/Kampala")).replace(tzinfo=None)

def load_tasks():
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_tasks(tasks):
    DATA_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def update_task(task_id, **changes):
    tasks = load_tasks()
    for task in tasks:
        if task["id"] == task_id:
            task.update(changes)
    save_tasks(tasks)


def delete_task(task_id):
    save_tasks([t for t in load_tasks() if t["id"] != task_id])


def snooze(task_id, minutes=10):
    """Restart the task 10 minutes from now, keeping the same duration."""
    new_time = datetime.now() + timedelta(minutes=minutes)
    update_task(task_id, when=new_time.isoformat(), notified=[])


def vibrate():
    """Buzz the device that has the app open (Android browsers)."""
    # The random ID makes the browser run the script again each time
    st.html(
        f"<script>/* {uuid.uuid4().hex} */ "
        "if (navigator.vibrate) navigator.vibrate([500, 200, 500, 200, 500]);</script>",
        unsafe_allow_javascript=True,
    )

def ring():
    rate = 22050
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        for i in range(rate * 3):  # 3 seconds
            on = (i // (rate // 4)) % 2 == 0  # beep, pause, beep
            value = int(16000 * math.sin(2 * math.pi * 880 * i / rate)) if on else 0
            f.writeframes(struct.pack("<h", value))
    st.audio(buffer.getvalue(), format="audio/wav", autoplay=True)

st.set_page_config(page_title="My planner", page_icon="⏰")
st.html("""
<style>
.hero {background: #12545c; color: #fff; padding: 1.4rem 1.6rem; border-radius: 18px;}
.hero h1 {color: #fff; margin: 0; padding: 0; font-size: 2rem;}
.hero p {margin: .3rem 0 0; opacity: .85;}
[data-testid="stForm"] {border-radius: 18px; background: rgba(18,84,92,.07);}
[class*="st-key-card-"] {border-radius: 14px; border-left: 7px solid #1f8a8a;}
[class*="st-key-card-active"] {border-left-color: #e9a21b; background: rgba(233,162,27,.10);}
[class*="st-key-card-over"] {border-left-color: #d64545; background: rgba(214,69,69,.09);}
[class*="st-key-card-done"] {border-left-color: #8a9499; opacity: .65;}
.stButton button, .stFormSubmitButton button {border-radius: 999px;}
.stFormSubmitButton button {background: #12545c; color: #fff; border: none;}
</style>
""")
st.html(
    f'<div class="hero"><h1>⏰ My planner</h1>'
    f'<p>{datetime.now():%A, %d %B}. Plan it, start it, finish it.</p></div>'
)

# Set the default date and time once, so they don't reset on each rerun
if "default_when" not in st.session_state:
    st.session_state.default_when = datetime.now() + timedelta(minutes=5)
default = st.session_state.default_when

with st.form("add_task", clear_on_submit=True):
    title = st.text_input("What do you need to do?")
    col1, col2 = st.columns(2)
    date = col1.date_input("Date", value=default.date())
    time = col2.time_input("Start time", value=default.time().replace(second=0, microsecond=0), step=60)
    duration = st.number_input("Duration (minutes)", min_value=2, max_value=1440, value=30, step=5)

    if st.form_submit_button("Add task"):
        if title.strip():
            tasks = load_tasks()
            tasks.append({
                "id": uuid.uuid4().hex,
                "title": title.strip(),
                "when": datetime.combine(date, time).isoformat(),
                "done": False,
                "duration": int(duration),
                "notified": [],
            })
            save_tasks(tasks)
            st.success("Task added")
        else:
            st.error("Type a task name first")


@st.fragment(run_every="5s")  # checks for due tasks every 5 seconds
def task_list():
    now = datetime.now()
    tasks = sorted(load_tasks(), key=lambda t: t["when"])

    if not tasks:
        st.info("No tasks yet. Add your first one above.")
        return

    for task in tasks:
        start = datetime.fromisoformat(task["when"])
        length = timedelta(minutes=task.get("duration", 30))
        half = start + length / 2
        stop = start + length

        # Which stages have been reached, in order
        stages = [
            (name, message)
            for name, at, message in [
                ("start", start, "Time to start"),
                ("half", half, "Halfway through"),
                ("stop", stop, "Time to stop"),
            ]
            if not task["done"] and now >= at
        ]

        # Pop up only the latest stage, and only once
        notified = task.get("notified", [])
        if stages and stages[-1][0] not in notified:
            name, message = stages[-1]
            st.toast(f"{message}: {task['title']}", icon="⏰")
            update_task(task["id"], notified=notified + [name])

        if task["done"]:
            status = "done"
        elif now >= stop:
            status = "over"
        elif now >= start:
            status = "active"
        else:
            status = "upcoming"

        with st.container(border=True, key=f"card-{status}-{task['id']}"):
            info, b1, b2, b3 = st.columns([5, 1, 1, 1])
            label = f"~~{task['title']}~~" if task["done"] else f"**{task['title']}**"
            info.markdown(label)
            info.caption(
                f"{start:%a %d %b} · Start {start:%H:%M} · "
                f"Half {half:%H:%M} · Stop {stop:%H:%M}"
            )
            if stages:
                elapsed = min((now - start) / length, 1.0)
                info.progress(elapsed, text=stages[-1][1])

            b1.button("✅", key=f"done_{task['id']}", help="Done / undo",
                      on_click=update_task, args=(task["id"],),
                      kwargs={"done": not task["done"]})
            b2.button("💤", key=f"snooze_{task['id']}", help="Restart in 10 minutes",
                      on_click=snooze, args=(task["id"],), disabled=task["done"])
            b3.button("🗑️", key=f"del_{task['id']}", help="Delete",
                      on_click=delete_task, args=(task["id"],))


st.subheader("Your tasks")
task_list()