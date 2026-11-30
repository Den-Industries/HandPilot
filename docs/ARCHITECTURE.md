# How it works and why

**English** · [Русский](ARCHITECTURE.ru.md)

## Pipeline

```mermaid
flowchart LR
    cam[Camera<br/>own thread,<br/>always the newest frame] --> mp[MediaPipe<br/>HandLandmarker]
    mp --> st[HandStabilizer<br/>hand selection, rejection,<br/>One Euro]
    mp --> zm[TwoHandZoom<br/>both hands pinched]
    st --> gr[GestureRecognizer<br/>poses and pinches]
    gr --> sc[ShortcutDetector<br/>swipes, knob]
    gr --> mode{Mode}
    mode --> cur[CursorController]
    mode --> kb[On-screen keyboard]
    mode --> fs[Fingerspeller<br/>fingerspelling]
    cur & sc & zm & kb & fs --> os[OS input<br/>SendInput · XTest · ydotool]
```

The engine (`engine/engine.py`) runs on its own thread and publishes an immutable `FrameState`
to the UI; the mouse is moved straight from that thread to keep latency minimal.

## Tracker

MediaPipe Tasks and RTMPose (rtmlib, ONNX) were compared on recordings: MediaPipe found the hand in 95%
of frames at 25 ms/frame on a CPU, RTMPose-m in 82% at ~290 ms with the same jitter. So MediaPipe is the
base, and its typical failures are absorbed by a separate layer, `tracking/stabilizer.py`:

* one active hand is selected and followed (faces and other hands are ignored);
* frames with a "collapsed" skeleton are rejected by metric bone lengths (compared with a personal
  reference that adapts on the fly); the last good pose is held for up to 200 ms instead;
* jumps of the hand across half the frame are accepted only when the next frame confirms them;
* One Euro smoothing: no jitter at rest and no lag on fast moves.

The tracker sits behind the `tracking/base.py` interface, so another backend plugs in without touching
the rest of the code.

## Camera

The camera is read on its own thread. If frames stop arriving for more than 1.5 s (another app took the
camera, the driver went to sleep, the cable was replugged) it is reopened automatically. The camera list
in Settings never opens the camera that is in use: under DirectShow opening the same camera a second
time kills the live stream.

## Cursor

The default is "touchpad" mode: hand movement moves the cursor through an acceleration curve (slow =
precise, fast = across the screen), so the elbow can rest on the desk. The anchor is the palm center,
not a fingertip, so a pinch does not move the cursor. In addition, when a pinch starts the cursor is
rolled back by ~90 ms and frozen until the hand clearly moves (then the click becomes a drag).
There is also a "pointer" mode (absolute mapping of the frame's active area onto the screen).

## Gestures

Pose and pinch thresholds are calibrated on the labelled dataset (`training/calibrate_poses.py`).
For example, a pinch requires the index finger not to be tucked in, otherwise a fist (the letter "А"
in fingerspelling) would click by mistake. Every hold gesture shows its progress as a ring at the cursor.

**Gesture commands** (`engine/shortcuts.py`) hide behind dedicated poses (✌ 🤟 🤘 🤙), so they do not
interfere with the pointer: while such a pose is shown the cursor stays put.

* A swipe is measured in palm sizes, not pixels, so it does not depend on the distance to the camera.
  It counts as a fast (>3.5 palms/s) move along one axis; after it, commands are ignored for 0.9 s so
  the returning hand does not trigger the opposite command.
* The "knob": the hand axis (wrist → middle knuckle) is smoothed as a unit vector, the tilt angle is
  split into 12° steps, and each step presses a volume key.

**Two-hand zoom** (`engine/zoom.py`): the stabilizer follows one hand, but the tracker sees up to two.
When both hands hold a pinch (with the same hysteresis as a click), the distance between the two pinch
points is compared on a log scale: every ~12% of change is one Ctrl + wheel notch. While two hands are
in view, the mouse-button press of a pinch is delayed by 0.25 s: if the other hand closes its pinch in
that time, it is the start of a zoom, not a click.

## Fingerspelling

An MLP over a window of 6 frames (hand shape in every frame + fingertip trajectories, to tell apart the
dynamic letters Й, Щ, Ц, З). The model is stored as `.npz` and runs on numpy: no TensorFlow or CatBoost
at runtime. Any hand is converted to the canonical form of the training data, so both the left and the
right hand work.

Honest evaluation: leave-one-recording-out (a whole recording is kept out of training). Letters are
≈75–80% correct frames; the old CatBoost model's 0.88 was inflated because a random split mixed nearly
identical neighbouring frames.

Deleting a character: 👎 deletes one character when recognised; while the pose is held, every down-up nod
of the hand deletes one more. Nod mode survives short recognition dropouts during the movement (see
`engine/fingerspell.py`).

The biggest accuracy gain would come from recordings of **other people and other lighting**, plus digits
and 👍/👎 in several sessions.

## Interface language

`handpilot/i18n.py` keeps the active language; strings are written in place as `tr("русский", "English")`
and evaluated when they are drawn, so switching the language (Settings → General or the tray menu) applies
immediately. The default is the system language.

## Code layout

```
handpilot/
  core/        hand geometry, filters, camera, fingerspelling features
  tracking/    trackers and the stabilizer
  engine/      main loop, cursor, gestures, gesture commands, two-hand zoom, fingerspelling
  platform/    OS input: windows.py (SendInput, hotkeys, autostart), linux.py (XTest / ydotool)
  text/        word suggestions (frequency lists + the user's learned words)
  ui/          panel, HUD, keyboard, menu, settings, tutorial
  assets/      models and word lists
  i18n.py      interface language
training/      training and data analysis
tests/         gesture checks and replaying recorded videos through the whole live pipeline
tools/         data recording and labelling; portable build (portable/)
```

## Platforms

**Windows:** `SendInput`, global hotkeys and autostart through the registry.

**Ubuntu:** X11 via python-xlib (XTest) + `xdotool` for Unicode text. The camera is used through V4L2;
for UVC cameras the app turns off `exposure_auto_priority` and prefers the YUYV format: otherwise in dim
light the camera drops to 5–10 fps, and MJPG produces "corrupt" frames.

**Wayland:** synthetic input from regular applications is forbidden. XTest only works in XWayland windows,
so the "Ubuntu on Xorg" session is the better choice. `ydotool` is used only if it is version 1.x with a
running `ydotoold` and access to `/dev/uinput` (the Ubuntu archive package is 0.1.x and does not qualify).

## Portable Windows build

`tools/portable/build_portable.ps1` builds a folder that needs neither installation nor internet: embedded
Python 3.12 (embeddable), trimmed libraries (about 240 MB instead of ~1 GB: by default MediaPipe pulls in
jax, scipy and more that the app does not need), the Visual C++ runtime next to `python.exe`, and the
`HandPilot.exe` launcher (C#, compiled with the stock `csc.exe`). The final archive is ≈100 MB.
