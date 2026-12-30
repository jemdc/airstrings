"""The webcam and the MediaPipe hand tracker."""
import sys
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


def open_camera(source):
    """source: a camera number, or the path of a video file."""
    if not source.isdigit():
        return cv2.VideoCapture(source)
    camera = cv2.VideoCapture(int(source), CAMERA_API.get(sys.platform, cv2.CAP_ANY))
    if not camera.isOpened():
        camera = cv2.VideoCapture(int(source))
    camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    camera.set(cv2.CAP_PROP_FPS, 30)
    camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return camera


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
