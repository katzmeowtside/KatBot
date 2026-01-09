#!/usr/bin/env bash
set -u

NAME="KatBot"
DIR="$HOME/dev/katbot"

cd "$DIR" || exit 1

source .venv/bin/activate

echo "[$NAME] starting loop..."

while true; do
    echo "[$NAME] launching..."
    python bot.py
    EXIT_CODE=$?
    echo "[$NAME] crashed with code $EXIT_CODE"
    echo "[$NAME] restarting in 5 seconds..."
    sleep 5
done
