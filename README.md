# Animated Zalgo

A real-time, desktop text visualizer written in Python using Tkinter and Pillow. Start with ordinary text, then turn it into an organic, animated Unicode glitch effect.

## Version 5

- Independently evolving Unicode combining marks with adjustable minimum and maximum intensity.
- Adjustable mutation rate and smooth, interruptible cross-fading.
- Continuous traveling warp across each line.
- Stackable liquid morphing, animated displacement noise, chromatic aberration, phosphor persistence, and Unicode style morphing.
- Fullscreen display, pause/resume, reseed, and clipboard copying.
- UTF-8 text-file playlists with adjustable cycling intervals and manual navigation.

## Installation

Requires Python 3.9+ with Tkinter and Pillow 9.1+.

### Ubuntu / Debian

```bash
sudo apt update
sudo apt install python3-tk python3-pil python3-pil.imagetk
git clone https://github.com/corto-armitage/AnimatedZalgo.git
cd AnimatedZalgo
python3 animated_zalgo.py
```

If your distribution's Pillow is older than 9.1, use an isolated virtual environment rather than installing with system-wide pip:

```bash
sudo apt install python3-venv python3-tk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python animated_zalgo.py
```

### Windows

Install Python with Tcl/Tk enabled, then run in PowerShell:

```powershell
git clone https://github.com/corto-armitage/AnimatedZalgo.git
cd AnimatedZalgo
py -m pip install -r requirements.txt
py animated_zalgo.py
```

## Controls

| Control | Range / purpose |
|---|---|
| Minimum / maximum intensity | 0–18 generated combining marks per character |
| Rate | 0.2–12 mutations per second per character |
| Cross-fade | 0–3 seconds; independent of mutation rate |
| Warp intensity | 0–100%; traveling deformation across each line |
| Font size | 20–72 pixels |
| Liquid morph | 0–100%; smooth flowing deformation |
| Displacement noise | 0–100%; evolving spatial value noise |
| RGB separation | 0–100%; animated color channel displacement |
| Phosphor trail | 0–2,000 ms; decay time constant for retained light |
| Unicode morph | 0–100%; proportion of characters eligible for cycling styles |
| Seconds per line | 1–120 seconds, default 8 |

Set any optional effect to zero to disable it. The effects are stackable. The Unicode mode uses Gothic, double-struck, monospace, bold, script and ordinary character styles depending on font support. Copy Zalgo text copies the current Unicode characters, not the image-space effects.

- **F11**: toggle fullscreen, hiding controls and the scrollbar.
- **Esc**: leave fullscreen.
- **Pause / Resume**: freeze/resume the animation and playlist timer.
- **Reseed**: regenerate the randomized marks.
- **Load text file**: select a UTF-8 file such as `example_playlist.txt`.
- **Start / Stop cycle**, **Previous**, and **Next**: control the playlist.

One non-empty line is displayed at a time; the list loops automatically. Editing the text manually stops the cycle.

## Suggested psychedelic preset

| Parameter | Value |
|---|---:|
| Minimum intensity | 3 |
| Maximum intensity | 10 |
| Rate | 4 |
| Cross-fade | 0.8 s |
| Warp | 55% |
| Liquid morph | 65% |
| Displacement noise | 35% |
| RGB separation | 45% |
| Phosphor trail | 200 ms |
| Unicode morph | 75% |

## Notes

Rendering is CPU-based; actual frame rate depends on resolution, text length, enabled effects and installed fonts. The render loop targets 30 FPS. For better performance, reduce the number or intensity of the effects, use shorter lines or a smaller display window. Unicode variants and combining marks may look different on different platforms or fonts.

The rendering and playlist logic have been checked in headless tests; interactive desktop/fullscreen behavior has not been independently verified on every OS.
