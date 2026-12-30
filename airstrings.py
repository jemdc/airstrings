"""Air Strings: pull strings out of the air with both hands and play them."""
import argparse
import signal
import sys
import time

import cv2
import pygame

from display import draw
from engine import Engine
from sound import CHORD_VOLUME, Player
from tracking import Camera, Tracker


class App:
    def __init__(self, source, fast=False):
        self.camera = Camera(source)
        frame = self.camera.read()
        if frame is None:
            self.camera.close()
            sys.exit(f"No picture from camera {source}. Is it connected, allowed, and not used by another program?")
        height, width = frame.shape[:2]
        self.tracker = Tracker()
        pygame.init()
        self.screen = pygame.display.set_mode((width, height), pygame.SCALED | pygame.RESIZABLE)
        pygame.display.set_caption("Air Strings")
        self.fonts = pygame.font.Font(None, 34), pygame.font.Font(None, 24)
        self.player = Player()
        self.engine = Engine(width, height)
        self.show_help = self.running = True
        self.fps = 0.0
        self.camera.set_fast(fast)

    def run(self):
        try:
            self.loop()
        finally:  # also after a crash, so the webcam gets its own settings back
            self.camera.close()
            self.tracker.close()
            pygame.quit()

    def loop(self):
        start = time.monotonic()
        last = 0.0
        while self.running:
            frame = self.camera.read()
            if frame is None:
                if self.camera.live:
                    print("The camera stopped sending pictures.", file=sys.stderr)
                break
            t = time.monotonic() - start
            self.fps += 0.05 * (1 / max(t - last, 0.001) - self.fps)
            last = t
            frame = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)  # flipped, like looking in a mirror
            for wire, volume in self.engine.update(self.tracker.find_hands(frame, t), t):
                self.player.play(wire.id, wire.note, volume * (CHORD_VOLUME if wire.string.chord else 1))
            self.handle_events()
            status = f"Scale: {self.engine.scale}   {self.fps:.0f} fps{' (fast)' if self.camera.fast else ''}"
            draw(self.screen, self.fonts, frame, self.engine, status, self.show_help, t)
            pygame.display.flip()

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self.press(event.key)

    def press(self, key):
        if key in (pygame.K_q, pygame.K_ESCAPE):
            self.running = False
        elif key == pygame.K_s:
            self.engine.next_scale()
        elif key == pygame.K_z and self.engine.strings:
            self.engine.strings.pop()
        elif key == pygame.K_c:
            self.engine.strings.clear()
        elif key == pygame.K_r:
            self.camera.set_fast(not self.camera.fast)
        elif key == pygame.K_h:
            self.show_help = not self.show_help
        elif key == pygame.K_f:
            pygame.display.toggle_fullscreen()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", default="0", help="camera number, or the path of a video file")
    parser.add_argument("--fast", action="store_true", help="start in 60 fps mode (short shutter, darker picture)")
    args = parser.parse_args()
    for name in ("SIGTERM", "SIGHUP"):  # closing the terminal must also restore the webcam settings
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: sys.exit())
    App(args.camera, args.fast).run()


if __name__ == "__main__":
    main()
