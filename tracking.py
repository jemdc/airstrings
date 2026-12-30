"""The webcam and the MediaPipe hand tracker."""
import sys
import threading
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

MODEL = Path(__file__).parent / "models" / "hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
)
# The fastest way to reach a webcam on each system. Others let OpenCV choose.
CAMERA_API = {"linux": cv2.CAP_V4L2, "win32": cv2.CAP_DSHOW}
# A shutter of about 1/64 second leaves room for 60 pictures a second. Each system has its own numbers:
# (automatic exposure off, automatic exposure on, that shutter time)
SHUTTER = {"linux": (1, 3, 156), "win32": (0, 1, -6)}
FAST_GAIN = 100  # makes up for part of the light lost to the short shutter


class Camera:
    """A webcam read in the background, so the app always gets the newest picture. Also plays video files."""

    def __init__(self, source):
        self.live = source.isdigit()
        self.fast = False
        if not self.live:
            self.capture = cv2.VideoCapture(source)
            return
        self.capture = cv2.VideoCapture(int(source), CAMERA_API.get(sys.platform, cv2.CAP_ANY))
        if not self.capture.isOpened():
            self.capture = cv2.VideoCapture(int(source))
        self.capture.set(cv2.CAP_PROP_FPS, 60)  # a camera that cannot do this picks its nearest speed
        self.capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.capture.set(cv2.CAP_PROP_FPS, 60)  # again: Linux needs it after the size, Windows before
        self.normal = None  # the camera's own settings, while the fast ones are in use
        self.frame, self.running = None, True
        self.changed = threading.Condition()
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def _work(self):
        # Only this thread touches the camera, because OpenCV cameras are not made for sharing.
        try:
            while self.running:
                if self.fast != (self.normal is not None):
                    self._set_shutter(self.fast)
                ok, frame = self.capture.read()
                if not ok:
                    break
                with self.changed:
                    self.frame = frame
                    self.changed.notify()
        finally:
            if self.normal is not None:
                self._set_shutter(False)
            self.capture.release()
            with self.changed:
                self.running = False
                self.changed.notify()

    def _set_shutter(self, fast):
        manual, auto, shutter = SHUTTER[sys.platform]
        settings = cv2.CAP_PROP_EXPOSURE, cv2.CAP_PROP_GAIN
        if fast:
            self.normal = [self.capture.get(s) for s in settings]
            self.capture.set(cv2.CAP_PROP_AUTO_EXPOSURE, manual)
            self.capture.set(cv2.CAP_PROP_EXPOSURE, shutter)
            self.capture.set(cv2.CAP_PROP_GAIN, max(FAST_GAIN, self.normal[1]))
        else:
            for setting, value in zip(settings, self.normal):
                self.capture.set(setting, value)
            self.capture.set(cv2.CAP_PROP_AUTO_EXPOSURE, auto)
            self.normal = None

    def set_fast(self, fast):
        """Short shutter for 60 pictures a second, or automatic exposure. Returns whether fast is now on."""
        self.fast = fast and self.live and sys.platform in SHUTTER
        return self.fast

    def read(self):
        """Waits for the next picture. None when there are no more."""
        if not self.live:
            return self.capture.read()[1]
        with self.changed:
            self.changed.wait_for(lambda: self.frame is not None or not self.running, timeout=10)
            frame, self.frame = self.frame, None
        return frame

    def close(self):
        if self.live:
            self.running = False
            self.thread.join(timeout=5)
        else:
            self.capture.release()


def fetch_model():
    if MODEL.exists():
        return
    print("Downloading the hand tracking model (8 MB)...")
    MODEL.parent.mkdir(exist_ok=True)
    part = MODEL.with_suffix(".part")
    with urllib.request.urlopen(MODEL_URL, timeout=30) as response:
        part.write_bytes(response.read())
    part.replace(MODEL)


class Tracker:
    """Create it before the pygame window: afterwards it cannot get the GPU."""

    def __init__(self):
        fetch_model()
        try:
            self.landmarker = self._create(BaseOptions.Delegate.GPU)
        except Exception as error:
            print(f"GPU tracking is not available, using the CPU: {error}", file=sys.stderr)
            self.landmarker = self._create(BaseOptions.Delegate.CPU)
        self.last_ms = -1

    @staticmethod
    def _create(delegate):
        # Passed as bytes, because a path with non-English letters can fail on Windows.
        base = BaseOptions(model_asset_buffer=MODEL.read_bytes(), delegate=delegate)
        options = vision.HandLandmarkerOptions(
            base_options=base, running_mode=vision.RunningMode.VIDEO, num_hands=2
        )
        return vision.HandLandmarker.create_from_options(options)

    def find_hands(self, frame, t):
        """Returns one (21, 2) array of pixel positions per hand in an RGB frame taken at t seconds."""
        self.last_ms = max(self.last_ms + 1, int(t * 1000))  # the tracker needs rising timestamps
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
        result = self.landmarker.detect_for_video(image, self.last_ms)
        height, width = frame.shape[:2]
        return [np.array([(p.x * width, p.y * height) for p in hand]) for hand in result.hand_landmarks]

    def close(self):
        self.landmarker.close()
