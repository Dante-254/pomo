#!/usr/bin/env python3

import argparse
import curses
import csv
import fcntl
import json
import math
import os
import select
import shutil
import signal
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
FOCUS_LOG = BASE / "focus_log.csv"
IMPORT_MARKER = BASE / ".history_imported"
FOCUS_LOG_HEADER = ["date", "start", "end", "task", "focused_seconds", "outcome"]
SOUND = "/usr/share/sounds/freedesktop/stereo/complete.oga"
LONG_BREAK_EVERY = 3  # completed focus rounds before a long break

BASE.mkdir(parents=True, exist_ok=True)


def safe_print(text=""):
    try:
        print(text, flush=True)
    except (BrokenPipeError, OSError, ValueError):
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
            os.close(devnull)
        except (OSError, ValueError):
            pass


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
        safe_print(f"{bell}{title} {message}")


def load_queue():
    if not QUEUE.exists():
        return []
    return [x.strip() for x in QUEUE.read_text().splitlines() if x.strip()]


def save_state(data):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2))
    temp.replace(STATE)


def append_focus_rows(rows):
    with FOCUS_LOG.open("a", newline="") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0, os.SEEK_END)
            write_header = f.tell() == 0
            writer = csv.writer(f)
            if write_header:
                writer.writerow(FOCUS_LOG_HEADER)
            writer.writerows(rows)
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def log_focus(task, start_dt, end_dt, focused_seconds, outcome):
    append_focus_rows([[
        end_dt.date().isoformat(),
        start_dt.isoformat(timespec="seconds"),
        end_dt.isoformat(timespec="seconds"),
        task,
        max(0, int(focused_seconds)),
        outcome,
    ]])


def import_history_once():
    BASE.mkdir(parents=True, exist_ok=True)
    with IMPORT_MARKER.open("a+") as marker:
        fcntl.flock(marker.fileno(), fcntl.LOCK_EX)
        try:
            marker.seek(0)
            if marker.read().strip():
                return

            rows = []
            if HISTORY.exists():
                with HISTORY.open(newline="") as f:
                    for row in csv.DictReader(f):
                        try:
                            record_date = date.fromisoformat(row["date"])
                            task = row["task"]
                            rounds = int(row["rounds"])
                            minutes = int(row["focus_minutes"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        if rounds < 1 or minutes < 0 or not task:
                            continue
                        total_seconds = minutes * 60
                        base_s, rem_s = divmod(total_seconds, rounds)
                        for i in range(rounds):
                            secs = base_s + (1 if i < rem_s else 0)
                            rows.append([
                                record_date.isoformat(),
                                "",
                                "",
                                task,
                                secs,
                                "completed",
                            ])

            if rows:
                append_focus_rows(rows)

            marker.seek(0)
            marker.truncate()
            marker.write("imported\n")
            marker.flush()
        finally:
            fcntl.flock(marker.fileno(), fcntl.LOCK_UN)


class _TermSignal(Exception):
    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


def _signal_handler(signum, frame):
    raise _TermSignal(signum)


def dashboard(stdscr, data):
    paused = False
    phase = data["phase"]
    task = data["task"]
    segment_budget = max(1, int(data["remaining"]))
    remaining_exact = float(segment_budget)
    active_elapsed = 0.0
    last_tick = time.monotonic()
    wall_start = datetime.now()
    focus_logged = False
    saved_once = False
    message = "Stay focused. One task at a time."

    def ignore_signals():
        for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            try:
                signal.signal(sig, signal.SIG_IGN)
            except (ValueError, OSError):
                pass

    def log_segment(outcome, seconds):
        nonlocal focus_logged
        if phase != "focus" or focus_logged:
            return
        focus_logged = True
        seconds = min(segment_budget, max(0, int(seconds)))
        log_focus(task, wall_start, datetime.now(), seconds, outcome)

    def save_early():
        nonlocal saved_once
        if saved_once:
            return
        saved_once = True
        ignore_signals()
        if phase == "focus":
            logged = min(segment_budget - 1, max(0, int(round(active_elapsed))))
            data["remaining"] = segment_budget - logged
            save_state(data)
            log_segment("stopped", logged)
        else:
            data["remaining"] = max(1, math.ceil(remaining_exact))
            save_state(data)

    def read_key():
        try:
            key = stdscr.getch()
        except curses.error:
            raise _TermSignal(signal.SIGHUP)
        if key == -1:
            try:
                ready, _, _ = select.select([sys.stdin.fileno()], [], [], 0)
                if ready:
                    data_bytes = os.read(sys.stdin.fileno(), 1)
                    if data_bytes:
                        curses.ungetch(data_bytes[0])
                    else:
                        raise _TermSignal(signal.SIGHUP)
            except OSError:
                raise _TermSignal(signal.SIGHUP)
            except curses.error:
                pass
        return key

    signals = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)
    old_handlers = {}
    for sig in signals:
        try:
            old_handlers[sig] = signal.signal(sig, _signal_handler)
        except (ValueError, OSError):
            pass

    try:
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        stdscr.nodelay(True)
        stdscr.keypad(True)
        stdscr.timeout(200)

        while True:
            now = time.monotonic()
            dt = max(0.0, now - last_tick)
            last_tick = now
            if not paused:
                active_elapsed += dt
                remaining_exact = max(0.0, remaining_exact - dt)
            remaining = max(0, math.ceil(remaining_exact))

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

            # Keep the dashboard usable in smaller terminals.
            if h < 20 or w < 55:
                center(1, "POMO 2.0")
                center(3, "Please resize your terminal.")
                center(5, "Recommended: at least 80 x 24.")
                center(7, "Press Q to save and quit.")
                stdscr.refresh()
                if remaining <= 0:
                    ignore_signals()
                    if phase == "focus":
                        log_segment("completed", segment_budget)
                    data["remaining"] = 0
                    return "finished"
                key = read_key()
                if key in (ord("q"), ord("Q"), 27):
                    save_early()
                    return "saved"
                if key in (ord("p"), ord("P")):
                    paused = not paused
                continue

            round_no = data["round"]
            rounds = data["rounds"]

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
                ignore_signals()
                if phase == "focus":
                    log_segment("completed", segment_budget)
                data["remaining"] = 0
                return "finished"

            key = read_key()

            if key in (ord("p"), ord("P")):
                if paused:
                    paused = False
                    message = "Back to work!"
                else:
                    paused = True
                    message = "Timer paused."
                continue

            if key in (ord("s"), ord("S")):
                ignore_signals()
                log_segment("skipped", int(round(active_elapsed)))
                return "skipped"

            if key in (ord("q"), ord("Q"), 27):
                save_early()
                return "saved"

    except (KeyboardInterrupt, _TermSignal, curses.error):
        save_early()
        return "saved"
    finally:
        for sig, handler in old_handlers.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass


def run_session(data):
    while data["round"] <= data["rounds"]:

        while True:
            try:
                result = curses.wrapper(dashboard, data)
            except (curses.error, OSError):
                # curses teardown can fail if the terminal was closed.
                result = "saved"
            except KeyboardInterrupt:
                result = "saved"

            if result == "saved":
                safe_print("\nSession saved. Resume using: pomo resume")
                return

            if result == "skipped":
                if data["phase"] == "focus":
                    safe_print("\nFocus phase skipped. Focus time logged.")
                    data["round"] += 1
                else:
                    safe_print("\nBreak skipped.")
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

                long_due = data["completed"] % LONG_BREAK_EVERY == 0

                # The last round ends the session, unless a long break is due.
                if data["round"] >= data["rounds"] and not long_due:
                    data["round"] += 1
                    break

                if long_due:
                    data["phase"] = "long break"
                    data["remaining"] = data["long"] * 60
                else:
                    data["phase"] = "short break"
                    data["remaining"] = data["short"] * 60

            else:
                if data["round"] < data["rounds"]:
                    notify("Break finished!", "Time to get back to work.")
                data["round"] += 1
                data["phase"] = "focus"
                data["remaining"] = data["work"] * 60

            save_state(data)
            break

        if data["round"] > data["rounds"]:
            break

    # Finish or clear the saved session. Each focus period was already
    # written to focus_log.csv as it happened; history.csv is never modified.
    if data["completed"] == 0:
        STATE.unlink(missing_ok=True)
        safe_print("\nNo focus rounds completed. Task kept in queue.")
        return
    minutes = data["completed"] * data["work"]

    tasks = load_queue()
    if tasks and tasks[0] == data["task"]:
        QUEUE.write_text("\n".join(tasks[1:]) + ("\n" if len(tasks) > 1 else ""))

    STATE.unlink(missing_ok=True)
    notify("Pomodoro complete!", f"{data['completed']} rounds. {minutes} focused minutes.")
    safe_print(f"\nCompleted: {data['task']}")
    safe_print(f"Focus time: {minutes} minutes")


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



def format_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes or hours:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def show_stats(args):
    try:
        import_history_once()
    except OSError:
        pass

    records = []
    if FOCUS_LOG.exists():
        with FOCUS_LOG.open(newline="") as f:
            for row in csv.DictReader(f):
                try:
                    outcome = (row.get("outcome") or "").strip().lower()
                    if outcome not in ("completed", "skipped", "stopped"):
                        continue
                    seconds = int(row["focused_seconds"])
                    if seconds < 0:
                        continue
                    records.append({
                        "date": date.fromisoformat(row["date"]),
                        "task": row.get("task") or "",
                        "seconds": seconds,
                        "outcome": outcome,
                        "start": (row.get("start") or "").strip(),
                        "end": (row.get("end") or "").strip(),
                    })
                except (ValueError, KeyError, TypeError):
                    continue

    if not records:
        print("No focus data recorded yet. Start a session with: pomo")
        return

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    def window_rows(start_day):
        return [r for r in records if start_day <= r["date"] <= today]

    def print_window(title, rows):
        total_s = sum(r["seconds"] for r in rows)
        completed = sum(1 for r in rows if r["outcome"] == "completed")
        skipped = sum(1 for r in rows if r["outcome"] == "skipped")
        stopped = sum(1 for r in rows if r["outcome"] == "stopped")
        print(f"\n{title}")
        print("-" * 52)
        print(f"Actual focus time:    {format_duration(total_s)} ({total_s} seconds)")
        print(f"Completed rounds:     {completed}")
        print(f"Skipped periods:      {skipped}")
        print(f"Stopped periods:      {stopped}")

    total_seconds = sum(r["seconds"] for r in records)
    total_completed = sum(1 for r in records if r["outcome"] == "completed")
    total_skipped = sum(1 for r in records if r["outcome"] == "skipped")
    total_stopped = sum(1 for r in records if r["outcome"] == "stopped")
    completed_seconds = sum(
        r["seconds"] for r in records if r["outcome"] == "completed"
    )
    skipped_seconds = sum(
        r["seconds"] for r in records if r["outcome"] == "skipped"
    )
    stopped_seconds = sum(
        r["seconds"] for r in records if r["outcome"] == "stopped"
    )

    daily_totals = defaultdict(int)
    task_totals = defaultdict(int)
    for r in records:
        daily_totals[r["date"]] += r["seconds"]
        task_totals[r["task"]] += r["seconds"]

    active_days = sorted(
        (d for d, secs in daily_totals.items() if secs > 0), reverse=True
    )

    # Current streak (counts days with at least 1 second of actual focus)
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
    average_period = total_seconds / len(records) / 60

    print("\n" + "=" * 52)
    print("              POMO FOCUS REPORT")
    print("=" * 52)

    print_window("TODAY", window_rows(today))
    print_window("THIS WEEK", window_rows(week_start))
    print_window("THIS MONTH", window_rows(month_start))
    print_window("ALL-TIME PERFORMANCE", records)

    print("-" * 52)
    print(f"Completed focus time: {format_duration(completed_seconds)} ({completed_seconds} seconds)")
    print(f"Skipped focus time:   {format_duration(skipped_seconds)} ({skipped_seconds} seconds)")
    print(f"Stopped focus time:   {format_duration(stopped_seconds)} ({stopped_seconds} seconds)")
    print(f"Average per period:   {average_period:.1f} minutes")
    print("(Skipped and stopped periods add only their focused seconds, not a round.)")

    print("\nFOCUS RECORDS")
    print("-" * 52)
    print(f"Best day:            {best_day} "
          f"({format_duration(daily_totals[best_day])}, {daily_totals[best_day]} seconds)")
    print(f"Most focused task:   {best_task}")
    print(f"Task focus time:     {format_duration(task_totals[best_task])} ({task_totals[best_task]} seconds)")
    print(f"Current streak:      {current_streak} days")
    print(f"Longest streak:      {longest_streak} days")
    print(f"Active days:         {len(active_days)}")

    print("\nLAST 7 DAYS")
    print("-" * 52)
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        seconds = daily_totals[day]
        bar = "#" * min(seconds // 60, 30)
        print(f"{day.strftime('%a %d')}: {seconds:4}s ({format_duration(seconds)})  {bar}")

    print("\nTOP TASKS")
    print("-" * 52)
    for task, seconds in sorted(
        task_totals.items(), key=lambda item: item[1], reverse=True
    )[:5]:
        print(f"{task[:28]:28} {seconds:5}s ({format_duration(seconds)})")

    print("\nRECENT FOCUS PERIODS")
    print("-" * 52)
    ordered = sorted(
        records,
        key=lambda r: (r["start"] or r["date"].isoformat(), r["end"]),
        reverse=True,
    )
    for r in ordered[:8]:
        when = r["start"][5:16].replace("T", " ") if r["start"] else r["date"].isoformat()
        print(
            f"{when} | {r['task'][:20]:20} | "
            f"{r['seconds']:4}s | {r['outcome']}"
        )

    print("\n" + "=" * 52)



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

    try:
        import_history_once()
    except OSError:
        pass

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
        print("Saved session discarded. Focus time already logged is kept.")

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
