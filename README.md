# Air Strings

Pull glowing strings out of the air in front of your webcam, and play them like a guitar.
A Python proof of concept that uses hand tracking and gestures as a musical instrument.

![Two neon strings, and two split into a major and a minor chord](docs/screenshot.png)

Shorter strings sound higher, longer strings lower, and every string lands on a note of the chosen scale.

## What you need

- Windows 10 or 11 (64-bit), or Linux
- Python 3.11 or newer (64-bit)
- A webcam, and speakers or headphones
- An internet connection for the first start, which downloads the libraries and the hand tracking model

A graphics card is used when possible, but is not required. macOS is untested.

## Run it on Windows

1. Install [Python](https://www.python.org/downloads/).
2. Get the code: press **Code > Download ZIP** on this page and extract it, or run

   ```
   git clone https://github.com/jemdc/airstrings.git
   ```

3. Double-click `run.bat` in the folder.

The first start takes a few minutes. Windows may ask you to confirm running the file.

## Run it on Linux

```bash
git clone https://github.com/jemdc/airstrings.git
cd airstrings
./run.sh
```

On Debian and Ubuntu, install `python3-venv` first if it is missing: `sudo apt install python3-venv`

## Run it by hand

On either system, in the project folder:

```
python -m venv .venv
.venv\Scripts\activate           (Windows)
source .venv/bin/activate        (Linux)
pip install -r requirements.txt
python airstrings.py
```

## How to play

| To do this | Do this |
| --- | --- |
| New string | Pinch thumb and index finger of both hands close together, pull apart, let go |
| Play | Move an index fingertip across a string; faster is louder |
| Move | Pinch the middle of a string and drag it; the note stays the same |
| Retune | Pinch an end and drag it; half the length is one octave up |
| Split into a chord | Pinch a string twice, quickly, like a double-click |
| Major or minor | Pinch the dot on the chord name |
| Delete | Drop a string in the corner box |

| Key | Action |
| --- | --- |
| S | Next scale: C major, C pentatonic, A blues, all notes |
| R | 60 fps mode on or off |
| Z | Remove the newest string |
| C | Remove all strings |
| H | Show or hide the help |
| F | Fullscreen |
| Q or Esc | Quit |

A split string becomes six strings side by side: the chord of its note, as a guitar plays it, with the lowest
string on top. It starts as a major chord. Strum across them to play the chord. They move, retune and delete together.

## 60 fps mode

Press **R** while playing, or start with `run.bat --fast` (`./run.sh --fast` on Linux). The sound then follows your
fingers more closely. The mode uses a short shutter time, so the picture is darker and grainier; more light helps.
Your webcam must be able to do 60 fps at 1280x720. The top left corner shows the real speed.
The webcam gets its normal settings back when you leave the mode or close the app.

## If something is wrong

- **No picture, or the wrong camera:** close other programs that use the camera, or try `run.bat --camera 1`
  (`./run.sh --camera 1` on Linux). On Windows, also check **Settings > Privacy & security > Camera**.
- **The sound comes late:** add more light, or press R for 60 fps mode. Webcams slow down in a dim room.
  Bluetooth headphones also add delay.
- **`DLL load failed` on Windows:** install the
  [Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).

The camera picture is processed on your own computer. Air Strings does not save it or send it anywhere.

## The code

| File | What it does |
| --- | --- |
| `airstrings.py` | Starts the app, main loop and keys |
| `tracking.py` | Webcam and hand tracking |
| `engine.py` | Turns hand positions into strings and plucks; gesture settings are at the top |
| `sound.py` | Scales and the plucked-string sound |
| `display.py` | Drawing; look settings are at the top |

Run the tests with:

```
pip install -r requirements-dev.txt
python -m pytest
```

Built with [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://opencv.org/),
[pygame-ce](https://pyga.me/) and [NumPy](https://numpy.org/).

## Licence

[MIT](LICENSE)
