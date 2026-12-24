#!/bin/bash
# Double-click to open the WTI desk app on a Mac.
cd "$(dirname "$0")" || exit 1
stop() { echo; echo "$1"; echo; read -r -p "Press Return to close."; exit 1; }
ok() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; }
if ! ok .venv/bin/python; then
  PY=""
  for p in "$HOME/anaconda3/bin/python3" "$HOME/opt/anaconda3/bin/python3" /opt/anaconda3/bin/python3 "$HOME/miniconda3/bin/python3" \
           /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
    [ -x "$p" ] || continue
    # Without Apple's developer tools, /usr/bin/python3 only opens an install pop-up
    if [ "$p" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then continue; fi
    if ok "$p"; then PY="$p"; break; fi
  done
  [ -n "$PY" ] || stop "Python isn't installed. Get it from https://www.python.org/downloads/ , then start this again."
  "$PY" -m venv --clear .venv || stop "Setup failed. Send Claude a screenshot of this window."
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "First run: installing what the app needs. This takes a few minutes..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || stop "The install failed. Send Claude a screenshot of this window."
  cp requirements.txt .venv/installed.txt
fi
echo "Opening the app in your browser. Keep this window open while you use it."
.venv/bin/python -m streamlit run app.py --browser.gatherUsageStats false --server.showEmailPrompt false --server.address localhost || stop "The app stopped. If you didn't close it, send Claude a screenshot of this window."
