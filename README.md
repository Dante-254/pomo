# Pomo

Pomo is a simple Pomodoro timer that runs full-screen in your terminal. Type what you are working on, focus until the timer rings, and take a break. It records every second you actually focus, keeps a task queue, and saves unfinished sessions so you can pick them up later.

It works in **bash, zsh, and fish** on **Arch Linux** and **Debian-based distros** (Ubuntu, Kali, etc.). You only need **Python 3** to run it. Desktop notifications (`notify-send`) and sound (`paplay` plus the freedesktop sound theme) are recommended—if they are missing, Pomo still works and shows a message and/or rings the terminal bell instead.

## Install (3 commands)

```sh
git clone https://github.com/Dante-254/pomo.git
cd pomo
./install.sh
```

What the installer does:

- Checks for `python3`, `notify-send`, `paplay`, and the freedesktop sound theme.
- If anything is missing, lists the exact packages and **asks before installing anything** (uses `pacman` on Arch, `apt-get` on Debian/Ubuntu/Kali; `sudo` may ask for your password). If you say no, Pomo still installs and uses terminal fallbacks.
- Installs Pomo as `~/.local/bin/pomo` (and a small fish helper function if you use fish).
- Adds `~/.local/bin` to `PATH` in your shell's startup file **only if it is not already set up**. Running `./install.sh` again is safe and will not duplicate entries.

Already downloaded or unzipped this folder instead of cloning? Open a terminal in that folder and run `./install.sh` (if needed, run `chmod +x install.sh` first).

## Your first session

Open a **new terminal** after installing (so `PATH` changes load), then run:

```sh
pomo
```

Pomo asks `What are you working on?`—type a task name, press Enter, and your timer starts with the defaults:

- **4 focus rounds** of **40 minutes**
- **10-minute** short breaks (and a **30-minute** long break after every 3 completed rounds, including when the third is your last)

Want a quicker start?

```sh
pomo --quick            # 25 min focus, 5 min break
pomo --deep             # 50 min focus, 10 min break
pomo 2                  # 2 rounds (asks for a task if needed)
pomo start 2 --task "Study"
```

When a focus phase or break finishes naturally, Pomo alerts you and moves to the next phase. Every focus period you finish is written to `focus_log.csv` automatically with its actual focused seconds (breaks are not counted as focus time). When all focus rounds finish, Pomo celebrates and clears the saved session.

### Default durations at a glance

| Setting | Default | `--quick` | `--deep` |
| --- | --- | --- | --- |
| Focus time | 40 min | 25 min | 50 min |
| Short break | 10 min | 5 min | 10 min |
| Long break | 30 min | 30 min | 30 min |
| Rounds | 4 | 4 | 4 |

## Keys during a session

The dashboard recommends a terminal at least **80 x 24** characters (minimum 55 x 20).

| Key | Action | What gets logged to `focus_log.csv` |
| --- | --- | --- |
| `P` | Pause or resume the timer | Nothing immediately. Time spent paused is **never** counted as focused time. |
| `S` | Skip the current focus phase or break | On focus: logs the seconds actually focused so far with outcome `skipped`, then moves on (a skipped round does **not** count as completed). On break: no focus row. |
| `Q` or `Esc` | Save your place and quit | Logs the seconds actually focused so far with outcome `stopped` and saves the remaining focus seconds to `session.json` for `pomo resume`. |

Notes:

- If you skip focus rounds so zero rounds complete, the session ends, the task stays in your queue, and your focused seconds from that skip are **still kept** in `focus_log.csv` and `pomo stats`.
- Press `Q` (or `Esc`) whenever you need to step away—`pomo resume` continues from the remaining seconds. Seconds already logged when you quit are **not** counted a second time after resuming.
- Pressing **Ctrl+C**, **closing your terminal window**, or receiving **SIGHUP**/**SIGTERM** during a timer works just like `Q`: Pomo logs the focused seconds so far as `stopped`, saves the remaining session so `pomo resume` works, restores your terminal, and exits cleanly.
- `pomo stop` discards only the saved session (`session.json`). Focus time already logged in `focus_log.csv` is **never** removed by `pomo stop`.

## All commands

Running `pomo` with no arguments starts a session right away. Existing explicit commands also keep working:

| Command | What it does |
| --- | --- |
| `pomo` | Ask for a task and start with defaults (4 rounds, 40/10/30 min). Suggests the first queued task on Enter if the queue is non-empty. |
| `pomo 2` (or any number) | Start that many focus rounds with defaults. |
| `pomo --quick` | 25 min focus, 5 min short break. |
| `pomo --deep` | 50 min focus, 10 min short break. |
| `pomo start [rounds]` | Start a session (default 4 rounds; asks for a task if none is given or queued). |
| `pomo start [rounds] [options]` | Full form; also works as `pomo [rounds] [options]`. |
| `pomo resume` | Continue a session you saved with `Q`/`Esc`, Ctrl+C, `S` on a break, or closing the terminal. |
| `pomo status` | Show the saved session's task, round, phase, and remaining seconds. |
| `pomo stop` | Discard the saved session (`Q`/Ctrl+C saves; `stop` throws the save away). Focus time already logged in `focus_log.csv` is kept. |
| `pomo add TASK` | Add a task to the queue, e.g. `pomo add Read chapter 3`. |
| `pomo queue` | List queued tasks. `pomo start` uses the first queued task automatically. |
| `pomo clear` | Empty the task queue. |
| `pomo stats` | Show actual focus time today/this week/this month/all time, separate completed / skipped / stopped counts, streaks, top tasks, and recent focus periods. |
| `pomo --help` / `pomo start --help` | Show built-in help. |

Options for `pomo start` (and bare `pomo ...` starts):

- `--task "Name"` — set the task without being prompted.
- `--work N` — focus minutes per round (overrides preset).
- `--break N` — short break minutes (overrides preset).
- `--long-break N` — long break minutes (default 30).
- `--quick` / `--deep` — friendly presets (cannot be combined with each other).
- Rounds and all durations must be positive whole numbers.

Completing all rounds of a session (or skipping its remaining rounds after completing at least one) also pops the first matching queued task off `queue.txt`.

## `pomo stats` and your focus log

`pomo stats` reads **only** `focus_log.csv`. For **Today**, **This week**, **This month**, and **All time** it shows:

- **Actual focus time** — sum of `focused_seconds` across every logged focus period (completed + skipped + stopped), so partial work you really did is never thrown away.
- **Completed rounds** — focus periods finished naturally (`completed`).
- **Skipped periods** — focus periods ended early with `S` (`skipped`).
- **Stopped periods** — focus periods ended early with `Q`/`Esc`, Ctrl+C, or terminal close (`stopped`).

Skipped and stopped periods add only the seconds you actually focused—they never inflate your completed round count. Streaks count days with at least 1 second of actual focus.

### Where your data lives

Everything is stored locally in `~/.local/state/pomo/` (all of these filenames are in `.gitignore`):

- `session.json` — your currently saved session (for `pomo resume` / `pomo status`). Uses the same keys as older versions, so saved sessions from before upgrading still resume.
- `queue.txt` — your task queue, one task per line.
- `focus_log.csv` — one row per finished or ended focus period, written as each period ends (even if you quit right after, the row is already on disk). Columns:
  - `date` — date the focus period ended (`YYYY-MM-DD`).
  - `start` — wall-clock start time of this focus segment (ISO 8601 with seconds). Empty for imported legacy rows.
  - `end` — wall-clock end time of this focus period (ISO 8601 with seconds). Empty for imported legacy rows.
  - `task` — task name you were focusing on.
  - `focused_seconds` — whole seconds actually focused. **Paused time is excluded**, so `end - start` can be longer than `focused_seconds` if you paused. If you quit and later resume, each segment logs its own seconds and their sum equals the total active focus time (no double counting).
  - `outcome` — `completed` (finished naturally), `skipped` (`S`), or `stopped` (`Q`/`Esc`, Ctrl+C, SIGHUP, SIGTERM, or terminal closed).
- `.history_imported` — tiny marker file showing the one-time legacy import has run (do not delete it unless you want to re-import `history.csv` again).
- `history.csv` — **legacy file from older Pomo versions.** The new version **never appends to it, never changes it, and never deletes it.** On the first run of the new version (any command, including `pomo stats`), Pomo imports it **once** into `focus_log.csv` under a file lock:
  - Each legacy row (`date,task,rounds,focus_minutes`) becomes `rounds` rows with outcome `completed` and `start`/`end` left blank (exact timestamps were not recorded, so Pomo does not invent them).
  - `focus_minutes * 60` seconds are split as evenly as possible across those `rounds` rows (leftover seconds go 1 each to the earliest rows). That way **total historical focus seconds and total historical completed rounds match `history.csv` exactly**.
  - No `skipped` or `stopped` rows are invented during import, and nothing is imported again on later runs (even if you run `pomo stats` repeatedly).

## Troubleshooting

### `pomo: command not found` right after installing

`~/.local/bin` is probably not loaded in your current terminal yet.

1. Close and reopen your terminal (or start a new shell with `bash`, `zsh`, or `fish`).
2. If it is still not found, run this once in your current terminal and try `pomo` again:
   - bash / zsh: `export PATH="$HOME/.local/bin:$PATH"`
   - fish: `set -gx PATH $HOME/.local/bin $PATH`
3. Confirm the file exists with `ls -l ~/.local/bin/pomo`, then rerun `./install.sh` if missing.

### `python3: command not found` or Pomo will not start

Install Python 3 and rerun `./install.sh`:

- Arch: `sudo pacman -S python`
- Debian / Ubuntu / Kali: `sudo apt install python3`

### No desktop notifications or no sound

Pomo **does not crash** without `notify-send` or `paplay`. Instead, it prints a message in the terminal and rings the terminal bell (`\a`). Check these if you want pop-ups and sound:

- Test notifications: `notify-send "Pomo test" "It works"`
- Test sound: `paplay /usr/share/sounds/freedesktop/stereo/complete.oga`
- If those commands fail, install the missing packages (or rerun `./install.sh` and answer `y`):

| Dependency | Arch | Debian / Ubuntu / Kali |
| --- | --- | --- |
| `python3` | `python` | `python3` |
| `notify-send` | `libnotify` | `libnotify-bin` |
| `paplay` | `libpulse` | `pulseaudio-utils` |
| freedesktop sound theme | `sound-theme-freedesktop` | `sound-theme-freedesktop` |

Notes:

- On PipeWire systems, `paplay` talks through `pipewire-pulse` (usually already running on desktop Arch/Debian/Kali).
- Many terminals mute the bell by default; enable "audible bell" in your terminal emulator's settings if you rely on the bell fallback.
- Over SSH or on a headless server there may be no desktop notification daemon or speakers—use the on-screen timer and terminal messages.

### `A saved session exists`

You quit an earlier session (`Q`/`Esc`, Ctrl+C, or closed the terminal). Run `pomo resume` to continue it, or `pomo stop` to discard it before starting a new one. Either way, focus time already logged stays in `focus_log.csv` and `pomo stats`.

### Will quitting or Ctrl+C mess up my stats?

No. Focus time is logged once per focus segment as it ends, not in a lump sum at session exit:

- Quitting partway logs that segment's focused seconds as `stopped` and saves the remaining seconds.
- Resuming later logs only the remaining segment's seconds when it ends, so a second can never be counted twice.
- `pomo stop` only removes `session.json`, never `focus_log.csv`.
- Your old `history.csv` is never touched and is imported only once.

### `Please resize your terminal.`

Make your terminal window bigger (at least 55 columns x 20 rows; 80 x 24 recommended). You can still press `Q` on that screen to save and quit.

## Uninstall

From this folder, run:

```sh
./uninstall.sh
```

It removes `~/.local/bin/pomo`, the Pomo fish function, and the `PATH` lines that `install.sh` added. Your focus log (`focus_log.csv`), legacy `history.csv`, task queue, and saved sessions in `~/.local/state/pomo/` are **kept by default**—you are asked separately if you want to delete them, and only `y`/`yes` deletes them.

To delete that data manually later:

```sh
rm -rf ~/.local/state/pomo
```
