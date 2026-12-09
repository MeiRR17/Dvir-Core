"""Targeted GUI operations through the existing macOS accessibility session."""
import argparse
import json
import subprocess
import sys
from macos import audit

SCRIPTS = {
    "health": '''
tell application "System Events" to get UI elements enabled
''',
    "rectangle-resolve-tiling": '''
tell application "System Events"
 if not (exists process "Rectangle") then return "not-running"
 tell process "Rectangle"
  if not (exists window 1) then return "no-dialog"
  if not (exists static text "Conflict with macOS tiling" of window 1) then return "no-matching-dialog"
  if not (exists button "Disable in macOS" of window 1) then return "no-matching-button"
  click button "Disable in macOS" of window 1
  return "clicked"
 end tell
end tell
''',
    "chrome-window-count": '''
tell application "System Events"
 if not (exists process "Google Chrome") then return "not-running"
 tell process "Google Chrome" to return (count windows)
end tell
''',
    "chrome-activate": '''
if application "Google Chrome" is running then
 tell application "Google Chrome" to activate
 return "activated"
end if
return "not-running"
'''
}

def perform(action):
    script = SCRIPTS[action]
    p = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True, timeout=15)
    result = {"exit": p.returncode, "output": p.stdout.strip(), "error": p.stderr.strip()}
    if action == "health":
        result["ui_elements_enabled"] = p.returncode == 0 and p.stdout.strip() == "true"
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=SCRIPTS)
    action = parser.parse_args().action
    try:
        result = perform(action)
        audit("desktop:" + action, None, result["exit"] == 0)
        print(json.dumps(result, indent=2))
        return int(result["exit"] != 0)
    except Exception as exc:
        audit("desktop:" + action, None, False)
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())

