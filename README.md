<div align="center">

# 🖐 HandPilot

**Control your computer with hand gestures through an ordinary webcam**

Pointer · clicks · scrolling · two-hand zoom · Alt+Tab · volume · on-screen keyboard · Russian fingerspelling

![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Ubuntu-lightgrey)
![MediaPipe](https://img.shields.io/badge/tracking-MediaPipe-0097A7)
![Tests](https://github.com/Den-Industries/HandPilot/actions/workflows/tests.yml/badge.svg)

**English** · [Русский](README.ru.md)

</div>

## Features

- **Mouse:** the cursor follows your hand ("touchpad" or "pointer" mode), click, drag, right click, scrolling.
- **Two-hand zoom:** pinch with both hands and spread them apart to zoom in, bring them together to zoom out
  (sent as Ctrl + mouse wheel, so it works in browsers, image viewers, documents, maps).
- **Gesture commands:** swipes for Alt+Tab, task view, browser back/forward; a "knob" for the volume; media keys.
- **On-screen keyboard** with word suggestions, keys are pressed with a pinch.
- **Fingerspelling:** letters of the Russian manual alphabet become text; space and delete are gestures too.
- **First-run tutorial:** every step waits until you actually perform the gesture.
- **English and Russian interface:** follows the system language, switch it in Settings → General or in the tray menu.
- **Works offline:** the models ship with the app, no cloud is used.

## Quick start

### Windows: ready-made build (recommended)

Extract the **whole** archive and run `HandPilot.exe`. Nothing to install, no internet needed:
Python and all libraries are inside. The build is made by
[`tools/portable/build_portable.ps1`](tools/portable/build_portable.ps1) (≈100 MB).

### From source

```bat
scripts\setup.bat      :: once: creates .venv-app and installs dependencies (needs internet)
scripts\run.bat        :: starts without a console window, the icon appears in the tray
```

```bash
./scripts/setup.sh     # Ubuntu: system libraries + .venv-app + dependencies
./scripts/run.sh
```

Command-line options: `--dry-run` (recognise gestures but never touch the mouse or keyboard),
`--video file.avi` (demo on a video), `--debug`.

### Ubuntu

Works best in the **"Ubuntu on Xorg"** session (gear icon on the login screen). Under Wayland synthetic
input is only allowed in XWayland windows. Details and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#platforms).

## Gestures

Show your hand with the palm towards the camera. 👍 held for about a second opens the mode menu
(Mouse · Keyboard · Fingerspelling · Pause).

### Mouse mode

| Gesture | Action |
|---|---|
| 🖐 move your palm | cursor |
| 👌 thumb + index | click · hold and move to drag · two pinches = double click |
| thumb + middle | right click |
| ✊ fist and move | scroll ("drag the page") vertically and horizontally |
| 👌👌 pinch with both hands | spread apart = zoom in · bring together = zoom out (Ctrl + wheel) |
| ✌ "victory" + quick swipe | → / ← Alt+Tab and Alt+Shift+Tab · ↑ task view · ↓ show desktop |
| 🤙 "shaka" and tilt the hand | like turning a knob: right = louder, left = quieter |
| 🤘 "rock" + swipe | → / ← next / previous track · hold ~0.8 s = play / pause |
| 🤟 three fingers + swipe | ← back · → forward · ↑ reload the page |

While a command pose or the two-hand zoom is shown the cursor stays put. Swipe length, volume step
and zoom step are adjustable in Settings → Gestures.

### Keyboard mode

| Gesture | Action |
|---|---|
| 🖐 hover with the palm | choose a key |
| 👌 pinch | press · hold on ⌫ and the arrows to auto-repeat |

### Fingerspelling mode

| Gesture | Action |
|---|---|
| letters of the Russian manual alphabet, digits 1–5 | typing |
| 👍 | space (hold: menu) |
| 👎 | delete a character · while the pose is held, every down-up nod deletes one more |

**Hotkeys:** `Ctrl+Alt+H` pause · `Ctrl+Alt+M` mouse · `Ctrl+Alt+K` keyboard · `Ctrl+Alt+D` fingerspelling.
The physical mouse keeps working alongside.

## Settings and data

Settings and learned words: `%APPDATA%\HandPilot\` (Linux: `~/.config/HandPilot/`). Logs are there too:
`handpilot.log`, plus `crash.log` if the start fails.

## Development

```text
handpilot/    the application (core · tracking · engine · platform · text · ui · assets)
training/     fingerspelling training and data analysis
tests/        gesture checks and replaying videos through the whole pipeline
tools/        data recording and labelling, portable build
scripts/      install and run from source
docs/         how it works in detail
```

```bash
python tests/test_shortcuts.py              # gesture commands and zoom on synthetic data (needs only numpy)
python training/calibrate_poses.py          # pose thresholds against the labelled data
python training/train_fingerspelling.py     # train fingerspelling and export the model
python tests/replay_eval.py                 # end-to-end replay of recorded videos
```

Training data is not part of the repository, its format is described in [data/README.md](data/README.md).
How the pipeline works and why MediaPipe was chosen: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License

HandPilot code is released under the [MIT](LICENSE) license. The libraries it uses have their own
licenses: MediaPipe (Apache-2.0), OpenCV (Apache-2.0), PySide6/Qt (LGPL-3.0), NumPy (BSD-3-Clause).
The portable Windows build ships these libraries as separate files, their licenses stay in force.
