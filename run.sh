#!/data/data/com.termux/files/usr/bin/bash
set -e

NAME="KatBot"
DIR="$HOME/KatBot"
KILLPATTERN="/KatBot/.*python.*bot\.py"

cd "$DIR"

source .venv/bin/activate 2>/dev/null || true

exec "$HOME/bot_loop.sh" "$NAME" \
  "cd $DIR && source .venv/bin/activate 2>/dev/null || true; python bot.py" \
  "$KILLPATTERN"
