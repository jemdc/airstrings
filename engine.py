"""Turns hand positions into strings and plucks. No camera, sound or drawing here."""
import itertools
import math
from collections import deque

import numpy as np

from sound import SCALES, length_to_note

WRIST, THUMB_TIP, INDEX_BASE, INDEX_TIP, MIDDLE_BASE, PINKY_BASE = 0, 4, 5, 8, 9, 17
PINCH_ON, PINCH_OFF = 0.28, 0.42  # thumb-to-index gap, as a share of the palm size
LOST_AFTER = 0.25  # seconds a hand may vanish before it is forgotten
QUIET_AFTER_PINCH = 0.25  # opening a pinch must not pluck the string just placed
SETTLE = 0.1  # use the pinch from this long before release: opening the fingers moves it
CLEAR = 6  # pixels a finger must be past a string before it counts as crossed


class Smooth:
    """One Euro filter: steady when slow, quick when fast."""

    def __init__(self, min_cutoff=2.0, beta=0.02):
        self.min_cutoff, self.beta = min_cutoff, beta
        self.x = self.dx = self.t = None

    def __call__(self, x, t):
        if self.t is None or t <= self.t:
            self.x, self.dx, self.t = x, np.zeros(2), t
            return x
        dt = t - self.t
        self.dx += self._alpha(1.0, dt) * ((x - self.x) / dt - self.dx)
        cutoff = self.min_cutoff + self.beta * float(np.hypot(*self.dx))
        self.x = self.x + self._alpha(cutoff, dt) * (x - self.x)
        self.t = t
        return self.x

    @staticmethod
    def _alpha(cutoff, dt):
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)


class Hand:
    def __init__(self):
        self.pinching = False
        self.quiet_until = 0.0
        self.grab = None  # (string, "a" | "b" | "all", start pinch, start a, start b)
        self.history = deque()  # (time, pinch point) while pinching
        self.sides = {}  # string id -> (time, last fingertip clearly on one side, side)
        self.smooth_pinch, self.smooth_tip = Smooth(), Smooth()

    def see(self, points, t):
        """Takes 21 points in pixels. Returns "down", "up" or None for the pinch."""
        self.points, self.seen = points, t
        self.center = points[MIDDLE_BASE]
        palm = max(_dist(points[WRIST], points[MIDDLE_BASE]), 1.3 * _dist(points[INDEX_BASE], points[PINKY_BASE]), 1.0)
        gap = _dist(points[THUMB_TIP], points[INDEX_TIP]) / palm
        self.tip = self.smooth_tip(points[INDEX_TIP], t)
        self.pinch = self.smooth_pinch((points[THUMB_TIP] + points[INDEX_TIP]) / 2, t)
        was = self.pinching
        self.pinching = gap < (PINCH_OFF if was else PINCH_ON)
        if self.pinching:
            if not was:
                self.history.clear()
            self.history.append((t, self.pinch))
            while len(self.history) > 1 and self.history[1][0] <= t - SETTLE:
                self.history.popleft()
        if self.pinching != was:
            return "down" if self.pinching else "up"
        return None

    def settled(self):
        return self.history[0][1]


class String:
    ids = itertools.count(1)

    def __init__(self, a, b, note):
        self.id, self.a, self.b, self.note = next(self.ids), a, b, note
        self.plucked, self.strength = -10.0, 0.0  # for the vibration drawing


class Engine:
    def __init__(self, width, height, scale="C major"):
        self.width, self.height, self.scale = width, height, scale
        self.longest = 0.8 * width  # this length plays the lowest note
        self.shortest = 0.05 * width
        self.reach = 0.03 * width  # how near a pinch must be to take hold of a string
        self.hands, self.strings = [], []
        self.making = None  # the two hands pulling a new string
        self.bin = (width - 150, 0, width, 130)

    def note_for(self, a, b):
        return length_to_note(_dist(a, b), self.longest, self.scale)

    def next_scale(self):
        scales = list(SCALES)
        self.scale = scales[(scales.index(self.scale) + 1) % len(scales)]
        for s in self.strings:
            s.note = self.note_for(s.a, s.b)

    def preview(self):
        """The string being pulled right now, as (a, b, note or None when too short)."""
        if not self.making:
            return None
        a, b = (h.pinch for h in self.making)
        return a, b, self.note_for(a, b) if _dist(a, b) >= self.shortest else None

    def in_bin(self, p):
        x0, y0, x1, y1 = self.bin
        return x0 <= p[0] <= x1 and y0 <= p[1] <= y1

    def update(self, detections, t):
        """detections: one (21, 2) pixel array per visible hand. Returns plucks as (string, volume)."""
        plucks = []
        changes = self._match(detections, t)
        for hand in [h for h in self.hands if t - h.seen > LOST_AFTER]:
            if hand.pinching:
                plucks += self._release(hand, t)
            self.hands.remove(hand)
        for hand, change in changes:
            if change == "down":
                self._take_hold(hand)
            elif change == "up":
                plucks += self._release(hand, t)
        for hand in self.hands:
            if hand.grab and hand.pinching:
                self._drag(hand, hand.pinch)
        for hand in self.hands:
            if hand.seen == t:
                plucks += self._cross(hand, t)
        for string, volume in plucks:
            string.plucked, string.strength = t, volume
        return plucks

    def _match(self, detections, t):
        found = []
        for d in detections:  # the tracker sometimes reports one hand twice
            if all(np.hypot(*(d - o).T).mean() > 0.3 * _dist(d[WRIST], d[MIDDLE_BASE]) for o in found):
                found.append(d)
        pairs = sorted(
            ((_dist(h.center, d[MIDDLE_BASE]), i, j) for i, h in enumerate(self.hands) for j, d in enumerate(found)),
        )
        hand_for, used = {}, set()
        for distance, i, j in pairs:
            if distance < 0.35 * self.width and i not in used and j not in hand_for:
                hand_for[j] = self.hands[i]
                used.add(i)
        changes = []
        for j, points in enumerate(found):
            hand = hand_for.get(j)
            if hand is None:
                hand = Hand()
                self.hands.append(hand)
            changes.append((hand, hand.see(points, t)))
        return changes

    def _take_hold(self, hand):
        if self.making:
            return
        other = next((h for h in self.hands if h is not hand and h.pinching), None)
        # Two pinches side by side always mean "pull a new string", even on top of an old one.
        together = other is not None and _dist(hand.pinch, other.pinch) < 0.12 * self.width
        if together and other.grab:
            string, _, _, string.a, string.b = other.grab
            string.note = self.note_for(string.a, string.b)
            other.grab = None
        near = [] if together else [s for s in self.strings if _to_segment(hand.pinch, s.a, s.b) < self.reach]
        if near:
            s = min(near, key=lambda s: _to_segment(hand.pinch, s.a, s.b))
            part = "all"
            for name, end in (("a", s.a), ("b", s.b)):
                if _dist(hand.pinch, end) < min(1.5 * self.reach, 0.3 * _dist(s.a, s.b)):
                    part = name
            hand.grab = (s, part, hand.pinch, s.a, s.b)
        elif other is not None and other.grab is None:
            self.making = (other, hand)

    def _drag(self, hand, point):
        s, part, start, a, b = hand.grab
        if part in ("a", "all"):
            s.a = a + point - start
        if part in ("b", "all"):
            s.b = b + point - start
        if part != "all":
            s.note = self.note_for(s.a, s.b)

    def _release(self, hand, t):
        hand.pinching = False
        hand.quiet_until = t + QUIET_AFTER_PINCH
        if self.making and hand in self.making:
            a, b = (h.settled() for h in self.making)
            self.making = None
            if _dist(a, b) < self.shortest:
                return []
            string = String(a, b, self.note_for(a, b))
            self.strings.append(string)
            return [(string, 0.6)]
        if hand.grab:
            string, part = hand.grab[:2]
            if string in self.strings:
                self._drag(hand, hand.settled())
            hand.grab = None
            if self.in_bin(hand.settled()) or _dist(string.a, string.b) < self.shortest:
                self.strings = [s for s in self.strings if s is not string]
            elif part != "all":
                return [(string, 0.6)]
        return []

    def _cross(self, hand, t):
        """A string sounds when the index fingertip has passed from one side of it to the other."""
        if hand.pinching or t < hand.quiet_until:
            hand.sides.clear()
            return []
        plucks, sides = [], {}
        for s in self.strings:
            along = s.b - s.a
            side = float(_cross2(along, hand.tip - s.a)) / max(np.hypot(*along), 1.0)
            before = hand.sides.get(s.id)
            if abs(side) < CLEAR:
                if before:
                    sides[s.id] = before
                continue
            sides[s.id] = (t, hand.tip, side)
            if before and before[2] * side < 0:
                share = before[2] / (before[2] - side)
                hit = before[1] + share * (hand.tip - before[1])
                where = float(np.dot(hit - s.a, along)) / max(float(np.dot(along, along)), 1.0)
                if 0 <= where <= 1:
                    speed = abs(side - before[2]) / max(t - before[0], 1e-3) / self.width
                    plucks.append((s, min(1.0, 0.3 + 0.5 * speed)))
        hand.sides = sides
        return plucks


def _dist(p, q):
    return float(np.hypot(*(p - q)))


def _cross2(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _to_segment(p, a, b):
    ab = b - a
    k = np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1.0), 0, 1)
    return _dist(p, a + k * ab)
