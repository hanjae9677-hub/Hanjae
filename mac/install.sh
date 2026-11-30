#!/bin/bash
# Installs the jev-trader paper-trading tool on a Mac and schedules it every day at 09:23.
#   git clone https://github.com/hanjae9677-hub/Hanjae.git ~/jev-trader
#   bash ~/jev-trader/mac/install.sh
# Nothing here sends real orders; no keys or passwords are needed.
set -euo pipefail
JEV_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${JEV_DATA:-$HOME/jev-trader-data}"
LABEL="com.jevtrader.paper"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
say() { printf '\n▶ %s\n' "$1"; }

say "1/5 Python 3.11 이상 찾기"
PYBIN=""
for c in python3.13 python3.12 python3.11 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PYBIN="$(command -v "$c")"; break
  fi
done
if [ -z "$PYBIN" ]; then
  if command -v brew >/dev/null 2>&1; then
    echo "Homebrew로 Python 3.12를 설치합니다."; brew install python@3.12
    PYBIN="$(brew --prefix)/bin/python3.12"
  else
    echo "Python 3.11 이상이 없습니다. https://www.python.org/downloads/macos/ 에서 설치 프로그램을 받아 설치한 뒤 이 스크립트를 다시 실행하세요."
    exit 1
  fi
fi
echo "사용: $PYBIN ($("$PYBIN" --version))"

say "2/5 전용 환경 만들고 필요한 패키지 설치 (numpy, pandas)"
"$PYBIN" -m venv "$JEV_HOME/.venv"
"$JEV_HOME/.venv/bin/python" -m pip install -q --upgrade pip
"$JEV_HOME/.venv/bin/python" -m pip install -q numpy pandas

say "3/5 장부 폴더 준비: $DATA"
mkdir -p "$DATA/logs"
chmod +x "$JEV_HOME/mac/jev"
git -C "$JEV_HOME" fetch -q origin paper-v2 paper-v3 2>/dev/null || true
for pair in "v2:paper-v2:paper/backtest.json" "v3:paper-v3:paper3/backtest.json"; do
  IFS=: read -r v br path <<<"$pair"
  [ -f "$DATA/backtest_$v.json" ] || git -C "$JEV_HOME" show "origin/$br:$path" >"$DATA/backtest_$v.json" 2>/dev/null || rm -f "$DATA/backtest_$v.json"
done

if [ "$(uname)" = "Darwin" ] && [ -z "${JEV_NO_LAUNCHD:-}" ]; then
  say "4/5 매일 09:23 자동 실행 등록 (컴퓨터가 잠자기 중이었으면 깨어날 때 실행)"
  mkdir -p "$HOME/Library/LaunchAgents"
  cat >"$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$JEV_HOME/mac/jev</string><string>run</string></array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>23</integer></dict>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string><key>JEV_DATA</key><string>$DATA</string></dict>
  <key>StandardOutPath</key><string>$DATA/logs/launchd.log</string>
  <key>StandardErrorPath</key><string>$DATA/logs/launchd.log</string>
</dict>
</plist>
PL
  plutil -lint "$PLIST" >/dev/null
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
else
  say "4/5 자동 실행 등록은 건너뜀 (macOS가 아님)"
fi

say "5/5 첫 실행 (1~2분 걸립니다)"
JEV_DATA="$DATA" "$JEV_HOME/mac/jev" run || echo "첫 실행에서 문제가 있었습니다. 'jev logs'로 확인하세요."
[ "$(uname)" = "Darwin" ] && open "$DATA/index.html" || true

cat <<TXT

설치가 끝났습니다.
  결과 화면: $DATA/index.html
  매일 09:23에 자동으로 실행되고, 끝나면 알림이 뜹니다.
  명령어: $JEV_HOME/mac/jev status | run | open | logs | stop | start
실제 주문은 나가지 않습니다.
TXT
