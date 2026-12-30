# Pomo

Pomo is a simple Pomodoro timer that runs full-screen in your terminal. Type what you are working on, focus until the timer rings, and take a break. It tracks your completed sessions, keeps a task queue, and saves unfinished sessions so you can pick them up later.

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
- **10-minute** short breaks (and a **30-minute** long break after every 4 completed rounds if more rounds remain)

Want a quicker start?

```sh
pomo --quick            # 25 min focus, 5 min break
pomo --deep             # 50 min focus, 10 min break
pomo 2                  # 2 rounds (asks for a task if needed)
pomo start 2 --task "Study"
```

When a focus phase or break finishes naturally, Pomo alerts you and moves to the next phase. When all focus rounds finish, your session is added to your history automatically.

### Default durations at a glance

| Setting | Default | `--quick` | `--deep` |
| --- | --- | --- | --- |
| Focus time | 40 min | 25 min | 50 min |
| Short break | 10 min | 5 min | 10 min |
| Long break | 30 min | 30 min | 30 min |
| Rounds | 4 | 4 | 4 |

## Keys during a session

The dashboard recommends a terminal at least **80 x 24** characters (minimum 55 x 20).

| Key | Action |
| --- | --- |
| `P` | Pause or resume the timer |
| `S` | Skip the current focus phase or break |
| `Q` or `Esc` | Save your place and quit (resume later with `pomo resume`) |

Press `Q` (or `Esc`) whenever you need to step away—Pomo saves your place to `session.json` so `pomo resume` can continue it.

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
| `pomo resume` | Continue a session you saved with `Q`/`Esc`. |
| `pomo status` | Show the saved session's task, round, phase, and remaining seconds. |
| `pomo stop` | Discard the saved session (`Q` saves; `stop` throws the save away). Finished history is never deleted. |
| `pomo add TASK` | Add a task to the queue, e.g. `pomo add Read chapter 3`. |
| `pomo queue` | List queued tasks. `pomo start` uses the first queued task automatically. |
| `pomo clear` | Empty the task queue. |
| `pomo stats` | Show focus time today/this week/this month, streaks, top tasks, and recent sessions. |
| `pomo --help` / `pomo start --help` | Show built-in help. |

Options for `pomo start` (and bare `pomo ...` starts):

- `--task "Name"` — set the task without being prompted.
- `--work N` — focus minutes per round (overrides preset).
- `--break N` — short break minutes (overrides preset).
- `--long-break N` — long break minutes (default 30).
- `--quick` / `--deep` — friendly presets (cannot be combined with each other).
- Rounds and all durations must be positive whole numbers.

Completed sessions also pop the first matching queued task off `queue.txt`.

### Where your data lives

Everything is stored locally in `~/.local/state/pomo/`:

- `session.json` — your currently saved session (for `pomo resume` / `pomo status`)
- `queue.txt` — your task queue, one task per line
- `history.csv` — completed sessions (`date,task,rounds,focus_minutes`)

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

You quit an earlier session with `Q`/`Esc`. Run `pomo resume` to continue it, or `pomo stop` to discard it before starting a new one.

### `Please resize your terminal.`

Make your terminal window bigger (at least 55 columns x 20 rows; 80 x 24 recommended). You can still press `Q` on that screen to save and quit.

## Uninstall

From this folder, run:

```sh
./uninstall.sh
```

It removes `~/.local/bin/pomo`, the Pomo fish function, and the `PATH` lines that `install.sh` added. Your history, task queue, and saved sessions in `~/.local/state/pomo/` are **kept by default**—you are asked separately if you want to delete them, and only `y`/`yes` deletes them.

To delete that data manually later:

```sh
rm -rf ~/.local/state/pomo
```
