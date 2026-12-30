"""Air Strings: pull strings out of the air with both hands and play them."""
import argparse
import sys
import time

import cv2
import pygame

from display import draw
from engine import Engine
from sound import Player
from tracking import Tracker, open_camera


class App:
    def __init__(self, source):
        self.live = source.isdigit()
        self.camera = open_camera(source)
        ok, frame = self.camera.read()
        if not ok:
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

    def run(self):
        start = time.monotonic()
        while self.running:
            ok, frame = self.camera.read()
            if not ok:
                if self.live:
                    print("The camera stopped sending pictures.", file=sys.stderr)
                break
            t = time.monotonic() - start
            frame = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)  # flipped, like looking in a mirror
            for string, volume in self.engine.update(self.tracker.find_hands(frame, t), t):
                self.player.play(string.id, string.note, volume)
            self.handle_events()
            draw(self.screen, self.fonts, frame, self.engine, self.show_help, t)
            pygame.display.flip()
        self.tracker.close()
        self.camera.release()
        pygame.quit()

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
        elif key == pygame.K_h:
            self.show_help = not self.show_help
        elif key == pygame.K_f:
            pygame.display.toggle_fullscreen()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", default="0", help="camera number, or the path of a video file")
    App(parser.parse_args().camera).run()


if __name__ == "__main__":
    main()
