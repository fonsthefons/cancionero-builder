#!/usr/bin/env bash
# Install cancionero-builder on this Mac. Safe to re-run: what is in place is skipped.
set -uo pipefail
cd "$(dirname "$0")"
# The shared install helpers and the control panel behind ./ui.sh live in ../toolbox
[ -d ../toolbox ] || git clone -q git@github.com:fonsthefons/toolbox.git ../toolbox || exit 1
. ../toolbox/scripts/install-lib.sh
need_uv

# 1. .venv with the pinned packages
venv_uv
try "pip install -r requirements.txt" pip_uv -q -r requirements.txt

# 2. WebKit for the song sites that refuse plain downloads (the builder would otherwise offer it on first use)
try "playwright webkit" .venv/bin/python -m playwright install webkit

# 3. The book repos, next to this one in ../hymn_books (each one its own GitHub repo with Pages)
BOOKS=${CANCIONERO_BOOKS:-../hymn_books}
mkdir -p "$BOOKS"
for book in cancionero cancionero-hakuna cancionero-pagano cancionero-liturgia cancionero-organo; do
  [ -d "$BOOKS/$book" ] || try "clone $book" git clone -q "git@github.com:fonsthefons/$book.git" "$BOOKS/$book"
done

# 4. Tests
try "tests" .venv/bin/python -m pytest tests -q -p no:cacheprovider

echo
cat <<'EOF'

EXTRA STEPS (by hand):
  • GitHub CLI logged in, to create and publish books: brew install gh && gh auth login
    (cloning the books above also needs your SSH key on GitHub).
  • Books in another folder: export CANCIONERO_BOOKS=/path/to/books.
  • Browser page checks (optional): PLAYWRIGHT_BROWSERS_PATH=scratch/browsers .venv/bin/python -m playwright install chromium webkit
EOF
summary
