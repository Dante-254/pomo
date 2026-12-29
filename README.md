# Pomo

A full-screen Pomodoro and productivity timer for the terminal (Python, curses).

## Install

    mkdir -p ~/.local/bin ~/.config/fish/functions
    cp pomo.py ~/.local/bin/
    cp pomo.fish ~/.config/fish/functions/

## Use

    pomo start 2 --task "Study"
    pomo resume
    pomo stats

Needs Python 3, Fish, notify-send and paplay.
