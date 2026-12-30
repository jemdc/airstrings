"""Runs the real tracker, drawing and sound code, without a webcam, screen or speakers."""
import os
import sys
import time
import urllib.request

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

import cv2
import numpy as np
import pygame
import pytest

from airstrings import App
from engine import String
from sound import RATE
from tracking import SHUTTER, Camera

PHOTO = "https://storage.googleapis.com/mediapipe-tasks/hand_landmarker/woman_hands.jpg"  # MediaPipe's own test photo


@pytest.fixture(scope="session")
def video(tmp_path_factory):
    with urllib.request.urlopen(PHOTO, timeout=30) as response:
        photo = cv2.imdecode(np.frombuffer(response.read(), np.uint8), cv2.IMREAD_COLOR)
    frame = np.zeros((720, 1280, 3), np.uint8)
    frame[:, 400:880] = cv2.resize(photo, (480, 720))
    path = str(tmp_path_factory.mktemp("video") / "hands.avi")
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 30, (1280, 720))
    assert writer.isOpened()
    for _ in range(20):
        writer.write(frame)
    writer.release()
    return path


def test_app_tracks_draws_and_plays(video):
    app = App(video)
    assert pygame.mixer.get_init()[0] == RATE  # any other rate puts every note out of tune
    a, b = np.array([100.0, 300.0]), np.array([350.0, 320.0])
    string = String(a, b, app.engine.note_for(a, b))
    string.set_chord(True)
    for wire in string.wires:
        wire.plucked, wire.strength = 0.0, 1.0
    app.engine.strings.append(string)
    for wire in string.wires:
        app.player.play(wire.id, wire.note, 0.8)
    for key in (pygame.K_s, pygame.K_h):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
    app.run()
    assert len(app.engine.hands) == 2
    assert app.engine.scale == "C pentatonic" and not app.show_help


def test_missing_camera_is_explained():
    with pytest.raises(SystemExit, match="No picture from camera"):
        App("no-such-file.avi")


class FakeWebcam:
    """Remembers its settings, like a real webcam does after the app has closed."""

    def __init__(self, *_):
        self.settings = {cv2.CAP_PROP_AUTO_EXPOSURE: "auto", cv2.CAP_PROP_EXPOSURE: 300.0, cv2.CAP_PROP_GAIN: 7.0}

    def isOpened(self):
        return True

    def get(self, setting):
        return self.settings[setting]

    def set(self, setting, value):
        self.settings[setting] = value

    def read(self):
        time.sleep(0.005)
        return True, np.zeros((720, 1280, 3), np.uint8)

    def release(self):
        pass


@pytest.mark.skipif(sys.platform not in SHUTTER, reason="no 60 fps mode here")
def test_fast_mode_restores_the_webcam(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", FakeWebcam)
    manual, auto, shutter = SHUTTER[sys.platform]
    camera = Camera("0")
    assert camera.set_fast(True)
    for _ in range(4):
        assert camera.read() is not None
    now = camera.capture.settings
    assert (now[cv2.CAP_PROP_AUTO_EXPOSURE], now[cv2.CAP_PROP_EXPOSURE]) == (manual, shutter)
    camera.close()
    assert now[cv2.CAP_PROP_AUTO_EXPOSURE] == auto
    assert (now[cv2.CAP_PROP_EXPOSURE], now[cv2.CAP_PROP_GAIN]) == (300.0, 7.0)
