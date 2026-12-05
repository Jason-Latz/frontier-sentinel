#!/bin/bash
# Builds the app and runs the full-flow UI test in the iOS Simulator, writing screenshots to ./screenshots.
# Usage: ./run_ui_test.sh ["iPhone 17 Pro"]
set -euo pipefail
cd "$(dirname "$0")"
DEVICE="${1:-iPhone 17 Pro}"
UDID=$(xcrun simctl list devices available | grep -F "    $DEVICE (" | head -1 | sed -E 's/.*\(([0-9A-F-]{36})\).*/\1/')
[ -n "$UDID" ] || { echo "No simulator named $DEVICE"; exit 1; }
xcrun simctl boot "$UDID" 2>/dev/null || true
xcrun simctl bootstatus "$UDID" -b >/dev/null
xcrun simctl status_bar "$UDID" override --time 9:41 --batteryState charged --batteryLevel 100 --cellularBars 3 --wifiBars 3
command -v xcodegen >/dev/null && xcodegen generate --quiet
mkdir -p build screenshots
xcrun swiftc FrontierSentinel/{Models,RecordSync}.swift FrontierSentinelUITests/RecordSyncCheck.swift \
  -o build/record_sync_check
build/record_sync_check
rm -rf build/ui.xcresult screenshots/*.png
xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel -destination "id=$UDID" \
  -derivedDataPath build build-for-testing -quiet
# xcodebuild sometimes lingers after the run finishes, so watch the log and stop it once tests report.
TEST_RUNNER_SCREENSHOT_DIR="$PWD/screenshots" xcodebuild -project FrontierSentinel.xcodeproj \
  -scheme FrontierSentinel -destination "id=$UDID" -derivedDataPath build \
  -resultBundlePath build/ui.xcresult test-without-building > build/test.log 2>&1 &
PID=$!
for _ in $(seq 1 180); do
  sleep 2
  grep -q "Executed 1 test" build/test.log && break
  kill -0 $PID 2>/dev/null || break
done
sleep 3; kill $PID 2>/dev/null || true
grep -E "error:|Executed 1 test" build/test.log | tail -3
ls screenshots
grep -q "with 0 failures" build/test.log
