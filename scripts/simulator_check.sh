#!/bin/bash
# Runs the simulator build on one iPhone and one iPad, keeps a screenshot and the log.
# usage: simulator_check.sh <noolum.app> <output directory>
set -euo pipefail
app=$1
out=$2
mkdir -p "$out"
for family in iPhone iPad; do
  udid=$(xcrun simctl list devices available -j | python3 -c '
import json, sys
devices = json.load(sys.stdin)["devices"]
for runtime in sorted((r for r in devices if "iOS" in r), reverse=True):
    for d in devices[runtime]:
        if d["name"].startswith(sys.argv[1]):
            print(d["udid"]); sys.exit()
sys.exit("no simulator")' "$family")
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b > /dev/null
  xcrun simctl install "$udid" "$app"
  # A plain start, filmed: the launch animation. The journal says if it could not run.
  xcrun simctl io "$udid" recordVideo --codec=h264 -f "$out/sim-$family-start.mp4" 2> /dev/null &
  rec=$!
  sleep 3
  xcrun simctl launch "$udid" com.valentiin.noolum
  sleep 15
  kill -INT "$rec"
  wait "$rec" || true
  cp "$(xcrun simctl get_app_container "$udid" com.valentiin.noolum data)/Documents/journal.txt" "$out/sim-$family-journal.txt"
  xcrun simctl terminate "$udid" com.valentiin.noolum
  xcrun simctl launch --stdout="$PWD/$out/sim-$family.log" --stderr="$PWD/$out/sim-$family.err" \
    "$udid" com.valentiin.noolum -stats -probe
  sleep 40
  xcrun simctl io "$udid" screenshot "$out/sim-$family.png"
  # Layout of the report, with made-up figures.
  xcrun simctl terminate "$udid" com.valentiin.noolum
  xcrun simctl launch "$udid" com.valentiin.noolum -report
  sleep 15
  xcrun simctl io "$udid" screenshot "$out/sim-$family-report.png"
  # Fails if the app is not running any more.
  xcrun simctl terminate "$udid" com.valentiin.noolum
  cat "$out/sim-$family.log"
  grep -q "^noolum " "$out/sim-$family.log"
  # Every launch of this device: the start-up steps and what the sound did.
  cp "$(xcrun simctl get_app_container "$udid" com.valentiin.noolum data)/Documents/journal.txt" "$out/sim-$family-journal.txt"
  xcrun simctl shutdown "$udid"
done
