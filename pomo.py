#!/usr/bin/env python3

import argparse
import curses
import csv
import json
import math
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from collections import defaultdict
from pathlib import Path

BASE = Path.home() / ".local/state/pomo"
STATE = BASE / "session.json"
QUEUE = BASE / "queue.txt"
HISTORY = BASE / "history.csv"
SOUND = "/usr/share/sounds/freedesktop/stereo/complete.oga"

BASE.mkdir(parents=True, exist_ok=True)


def notify(title, message):
    notified = False
    notifier = shutil.which("notify-send")
    if notifier:
        try:
            subprocess.Popen(
                [notifier, "-u", "critical", title, message],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            notified = True
        except OSError:
            notified = False

    played = False
    player = shutil.which("paplay")
    if player and Path(SOUND).is_file():
        try:
            subprocess.Popen(
                [player, SOUND],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            played = True
        except OSError:
            played = False

    if not notified or not played:
        bell = "\a" if not played else ""
        print(f"{bell}{title} {message}", flush=True)


def load_queue():
    if not QUEUE.exists():
        return []
    return [x.strip() for x in QUEUE.read_text().splitlines() if x.strip()]


def save_state(data):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2))
    temp.replace(STATE)


def dashboard(stdscr, data):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)

    paused = False
    remaining = data["remaining"]
    deadline = time.monotonic() + remaining
    message = "Stay focused. One task at a time."

    while True:
        h, w = stdscr.getmaxyx()
        stdscr.erase()

        def put(y, x, text, attr=0):
            if 0 <= y < h - 1 and 0 <= x < w:
                try:
                    stdscr.addnstr(y, x, str(text), max(0, w - x - 1), attr)
                except curses.error:
                    pass

        def center(y, text, attr=0):
            put(y, max(0, (w - len(text)) // 2), text, attr)

        def panel(y, x, height, width):
            try:
                win = curses.newwin(height, width, y, x)
                win.box()
                win.refresh()
            except curses.error:
                pass

        stdscr.timeout(200)

        # Keep the dashboard usable in smaller terminals.
        if h < 20 or w < 55:
            center(1, "POMO 2.0")
            center(3, "Please resize your terminal.")
            center(5, "Recommended: at least 80 x 24.")
            center(7, "Press Q to save and quit.")
            stdscr.refresh()
            key = stdscr.getch()
            if key in (ord("q"), ord("Q")):
                data["remaining"] = max(1, remaining)
                save_state(data)
                return "saved"
            continue

        round_no = data["round"]
        rounds = data["rounds"]
        phase = data["phase"]
        task = data["task"]

        if not paused:
            remaining = max(0, math.ceil(deadline - time.monotonic()))

        elapsed = data["work"] * 60 - remaining if phase == "focus" else 0
        total = data["work"] * 60 if phase == "focus" else (
            data["long"] * 60 if phase == "long break"
            else data["short"] * 60
        )
        progress = min(1, max(0, 1 - remaining / max(1, total)))

        panel(1, 2, h - 3, w - 4)

        center(3, "P O M O   2 . 0", curses.A_BOLD)
        center(4, "FOCUS MANAGEMENT SYSTEM", curses.A_DIM)

        status = "PAUSED" if paused else phase.upper()
        center(6, f"[ {status} ]", curses.A_REVERSE if paused else curses.A_BOLD)

        center(8, "CURRENT TASK", curses.A_DIM)
        center(9, task[:w - 12], curses.A_BOLD)

        center(11, f"{remaining // 60:02d}:{remaining % 60:02d}",
               curses.A_BOLD)

        center(12, f"ROUND {round_no} OF {rounds}")

        # Progress bar
        bar_width = min(w - 20, 60)
        filled = int(bar_width * progress)
        bar = "[" + "#" * filled + "-" * (bar_width - filled) + "]"
        center(14, bar, curses.A_BOLD)
        center(15, f"{int(progress * 100)}%")

        center(17, f"Completed focus rounds: {data['completed']}")
        center(18, f"Planned focus time: {rounds * data['work']} minutes")
        center(19, message[:w - 12], curses.A_DIM)

        center(h - 5, "P  PAUSE / RESUME     S  SKIP     Q  SAVE & QUIT",
               curses.A_BOLD)
        center(h - 4, "ESC also saves and quits", curses.A_DIM)

        stdscr.refresh()

        if remaining <= 0:
            return "finished"

        key = stdscr.getch()

        if key in (ord("p"), ord("P")):
            if paused:
                paused = False
                deadline = time.monotonic() + remaining
                message = "Back to work!"
            else:
                paused = True
                message = "Timer paused."
            continue

        if key in (ord("s"), ord("S")):
            return "skipped"

        if key in (ord("q"), ord("Q"), 27):
            data["remaining"] = remaining
            save_state(data)
            return "saved"


def run_session(data):
    while data["round"] <= data["rounds"]:

        while True:
            result = curses.wrapper(dashboard, data)

            if result == "saved":
                print("\nSession saved. Resume using: pomo resume")
                return

            if result == "skipped":
                if data["phase"] == "focus":
                    print("\nFocus phase skipped.")
                    data["round"] += 1
                else:
                    print("\nBreak skipped.")
                    data["round"] += 1

                if data["round"] > data["rounds"]:
                    break

                data["phase"] = "focus"
                data["remaining"] = data["work"] * 60
                save_state(data)
                continue

            # A phase has completed naturally.
            if data["phase"] == "focus":
                data["completed"] += 1
                notify("Focus completed!", f"Round {data['round']} finished.")

                if data["round"] >= data["rounds"]:
                    data["round"] += 1
                    break

                if data["completed"] % 4 == 0:
                    data["phase"] = "long break"
                    data["remaining"] = data["long"] * 60
                else:
                    data["phase"] = "short break"
                    data["remaining"] = data["short"] * 60

            else:
                notify("Break finished!", "Time to get back to work.")
                data["round"] += 1
                data["phase"] = "focus"
                data["remaining"] = data["work"] * 60

            save_state(data)
            break

        if data["round"] > data["rounds"]:
            break

    # Record completed session
    if data["completed"] == 0:
        STATE.unlink(missing_ok=True)
        print("\nNo focus rounds completed. Task kept in queue.")
        return
    minutes = data["completed"] * data["work"]

    new_file = not HISTORY.exists()
    with HISTORY.open("a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["date", "task", "rounds", "focus_minutes"])
        writer.writerow([
            date.today().isoformat(),
            data["task"],
            data["completed"],
            minutes
        ])

    tasks = load_queue()
    if tasks and tasks[0] == data["task"]:
        QUEUE.write_text("\n".join(tasks[1:]) + ("\n" if len(tasks) > 1 else ""))

    STATE.unlink(missing_ok=True)
    notify("Pomodoro complete!", f"{data['completed']} rounds. {minutes} focused minutes.")
    print(f"\nCompleted: {data['task']}")
    print(f"Focus time: {minutes} minutes")


def add_task(args):
    tasks = load_queue()
    tasks.append(args.task)
    QUEUE.write_text("\n".join(tasks) + "\n")
    print(f"Added: {args.task}")


def show_queue(args):
    tasks = load_queue()
    if not tasks:
        print("Your task queue is empty.")
    else:
        for i, task in enumerate(tasks, 1):
            print(f"{i}. {task}")



def show_stats(args):
    if not HISTORY.exists():
        print("No productivity history yet.")
        return

    records = []

    with HISTORY.open(newline="") as f:
        for row in csv.DictReader(f):
            try:
                record_date = date.fromisoformat(row["date"])
                task = row["task"]
                rounds = int(row["rounds"])
                minutes = int(row["focus_minutes"])

                records.append({
                    "date": record_date,
                    "task": task,
                    "rounds": rounds,
                    "minutes": minutes
                })
            except (ValueError, KeyError):
                continue

    if not records:
        print("No valid productivity records found.")
        return

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    total_minutes = sum(r["minutes"] for r in records)
    total_rounds = sum(r["rounds"] for r in records)
    total_sessions = len(records)

    today_records = [r for r in records if r["date"] == today]
    week_records = [r for r in records if week_start <= r["date"] <= today]
    month_records = [r for r in records if month_start <= r["date"] <= today]

    today_minutes = sum(r["minutes"] for r in today_records)
    week_minutes = sum(r["minutes"] for r in week_records)
    month_minutes = sum(r["minutes"] for r in month_records)

    today_rounds = sum(r["rounds"] for r in today_records)
    week_rounds = sum(r["rounds"] for r in week_records)
    month_rounds = sum(r["rounds"] for r in month_records)

    daily_totals = defaultdict(int)
    task_totals = defaultdict(int)
    task_rounds = defaultdict(int)

    for r in records:
        daily_totals[r["date"]] += r["minutes"]
        task_totals[r["task"]] += r["minutes"]
        task_rounds[r["task"]] += r["rounds"]

    active_days = sorted(daily_totals.keys(), reverse=True)

    # Current streak
    current_streak = 0
    if active_days and (active_days[0] == today or
                        active_days[0] == today - timedelta(days=1)):
        expected = active_days[0]
        for day in active_days:
            if day == expected:
                current_streak += 1
                expected -= timedelta(days=1)
            elif day < expected:
                break

    # Longest streak
    longest_streak = 0
    streak = 0
    previous = None

    for day in sorted(active_days):
        if previous is not None and day == previous + timedelta(days=1):
            streak += 1
        else:
            streak = 1

        longest_streak = max(longest_streak, streak)
        previous = day

    best_day = max(daily_totals, key=daily_totals.get)
    best_task = max(task_totals, key=task_totals.get)

    average_session = total_minutes / total_sessions
    average_round = total_minutes / total_rounds if total_rounds else 0

    print("\n" + "=" * 48)
    print("             POMO PRODUCTIVITY REPORT")
    print("=" * 48)

    print("\nTODAY")
    print("-" * 48)
    print(f"Focus time:          {today_minutes} minutes "
          f"({today_minutes / 60:.2f} hours)")
    print(f"Sessions completed:  {len(today_records)}")
    print(f"Focus rounds:        {today_rounds}")

    print("\nTHIS WEEK")
    print("-" * 48)
    print(f"Focus time:          {week_minutes} minutes "
          f"({week_minutes / 60:.2f} hours)")
    print(f"Sessions completed:  {len(week_records)}")
    print(f"Focus rounds:        {week_rounds}")

    print("\nTHIS MONTH")
    print("-" * 48)
    print(f"Focus time:          {month_minutes} minutes "
          f"({month_minutes / 60:.2f} hours)")
    print(f"Sessions completed:  {len(month_records)}")
    print(f"Focus rounds:        {month_rounds}")

    print("\nALL-TIME PERFORMANCE")
    print("-" * 48)
    print(f"Total focus time:    {total_minutes} minutes")
    print(f"Total focus hours:   {total_minutes / 60:.2f} hours")
    print(f"Total sessions:      {total_sessions}")
    print(f"Completed rounds:    {total_rounds}")
    print(f"Average session:     {average_session:.1f} minutes")
    print(f"Average round:       {average_round:.1f} minutes")

    print("\nPRODUCTIVITY RECORDS")
    print("-" * 48)
    print(f"Best day:            {best_day} "
          f"({daily_totals[best_day]} minutes)")
    print(f"Most productive task:{' '}{best_task}")
    print(f"Task focus time:     {task_totals[best_task]} minutes")
    print(f"Current streak:      {current_streak} days")
    print(f"Longest streak:      {longest_streak} days")
    print(f"Active days:         {len(active_days)}")

    print("\nLAST 7 DAYS")
    print("-" * 48)

    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        minutes = daily_totals[day]
        bar = "#" * min(minutes // 5, 30)
        print(f"{day.strftime('%a %d')}: {minutes:4} min  {bar}")

    print("\nTOP TASKS")
    print("-" * 48)

    for task, minutes in sorted(
        task_totals.items(), key=lambda item: item[1], reverse=True
    )[:5]:
        print(f"{task[:28]:28} {minutes:5} min")

    print("\nRECENT SESSIONS")
    print("-" * 48)

    for r in sorted(records, key=lambda x: x["date"], reverse=True)[:5]:
        print(
            f"{r['date']} | {r['task'][:20]:20} | "
            f"{r['rounds']} rounds | {r['minutes']} min"
        )

    print("\n" + "=" * 48)



def main():
    parser = argparse.ArgumentParser(
        description="Pomo 2.0 - terminal Pomodoro timer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  pomo                              ask for a task and start with defaults\n"
            "  pomo 2                            start 2 focus rounds\n"
            "  pomo --quick                      25 min focus / 5 min break\n"
            "  pomo --deep                       50 min focus / 10 min break\n"
            "  pomo start 2 --task Study --work 30 --break 5\n"
        )
    )
    sub = parser.add_subparsers(dest="command")

    add = sub.add_parser("add")
    add.add_argument("task", nargs="+")

    sub.add_parser("queue")
    sub.add_parser("stats")
    sub.add_parser("resume")
    sub.add_parser("status")
    sub.add_parser("stop")
    sub.add_parser("clear")

    start = sub.add_parser("start")
    start.add_argument("rounds", nargs="?", type=int, default=4)
    start.add_argument("--work", type=int)
    start.add_argument("--break", dest="short", type=int)
    start.add_argument("--long-break", type=int)
    start.add_argument("--task")
    presets = start.add_mutually_exclusive_group()
    presets.add_argument("--quick", action="store_true",
                         help="25 min focus and 5 min break")
    presets.add_argument("--deep", action="store_true",
                         help="50 min focus and 10 min break")

    raw_argv = sys.argv[1:]
    bare = not raw_argv
    start_options = {
        "--quick", "--deep", "--task", "--work", "--break", "--long-break",
    }
    if not raw_argv or raw_argv[0].isdigit() or raw_argv[0] in start_options:
        raw_argv = ["start"] + raw_argv

    args = parser.parse_args(raw_argv)

    if args.command == "add":
        args.task = " ".join(args.task)
        add_task(args)

    elif args.command == "queue":
        show_queue(args)

    elif args.command == "clear":
        QUEUE.unlink(missing_ok=True)
        print("Task queue cleared.")

    elif args.command == "stats":
        show_stats(args)

    elif args.command == "stop":
        STATE.unlink(missing_ok=True)
        print("Saved session discarded.")

    elif args.command == "status":
        if STATE.exists():
            data = json.loads(STATE.read_text())
            print(f"Task: {data['task']}")
            print(f"Round: {data['round']}/{data['rounds']}")
            print(f"Phase: {data['phase']}")
            print(f"Remaining: {data['remaining']} seconds")
        else:
            print("No saved session.")

    elif args.command == "resume":
        if not STATE.exists():
            print("No saved session to resume.")
            return
        data = json.loads(STATE.read_text())
        run_session(data)

    elif args.command == "start":
        if STATE.exists():
            print("A saved session exists. Run: pomo resume (or 'pomo stop' to discard it).")
            return

        if args.quick:
            default_work, default_short = 25, 5
        elif args.deep:
            default_work, default_short = 50, 10
        else:
            default_work, default_short = 40, 10

        work = args.work if args.work is not None else default_work
        short = args.short if args.short is not None else default_short
        long_break = args.long_break if args.long_break is not None else 30

        if min(args.rounds, work, short, long_break) < 1:
            parser.error("Rounds and durations must be positive.")

        tasks = load_queue()
        task = args.task.strip() if args.task else None
        if not task:
            if bare or not tasks:
                prompt = "What are you working on? "
                if bare and tasks:
                    prompt = f"What are you working on? [{tasks[0]}] "
                try:
                    answer = input(prompt).strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nNo task entered. Nothing started.")
                    return
                task = answer or (tasks[0] if bare and tasks else "")
            else:
                task = tasks[0]

        if not task:
            print("A task name is required.")
            return

        data = {
            "task": task,
            "rounds": args.rounds,
            "work": work,
            "short": short,
            "long": long_break,
            "round": 1,
            "completed": 0,
            "phase": "focus",
            "remaining": work * 60
        }
        save_state(data)
        run_session(data)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
