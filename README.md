# VampLyt

![VampLyt control window](Capture.PNG)

A click-through screen dimmer for Windows. VampLyt draws a translucent overlay on each monitor and lets you dim them independently — perfect for late-night sessions, bright rooms, or spotting a second monitor's glow.

## Features

- Per-monitor dim overlays: enable/disable each screen and set its own dim level
- Master slider plus per-screen sliders and toggles
- Click-through and non-activating — overlays never steal focus or clicks
- System tray: toggle the control window, dim on/off, open settings, quit
- Settings window: dim color, background color/alpha, text color/alpha, always-on-top
- Settings persist to `vamplyt_config.json` next to the executable (legacy `dimmer_config.json` is migrated automatically)
- Multi-monitor aware: overlays follow screen geometry changes

## Requirements

- Windows
- Python 3.10+ with: `pip install -r requirements.txt` (PyQt6)

## Run from source

```
python VampLyt.py
```

## Build the exe

```
pyinstaller VampLyt.spec
```

Output lands in `dist/VampLyt.exe`.

## Notes

- `vamplyt_config.json` is generated at runtime and ignored by git.
- The control window remembers its position between runs.
