"""Turns hand positions into strings and plucks. No camera, sound or drawing here."""
import itertools
import math
from collections import deque

import numpy as np

from sound import SCALES, chord_notes, length_to_note

WRIST, THUMB_TIP, INDEX_BASE, INDEX_TIP, MIDDLE_BASE, PINKY_BASE = 0, 4, 5, 8, 9, 17
PINCH_ON, PINCH_OFF = 0.28, 0.42  # thumb-to-index gap, as a share of the palm size
LOST_AFTER = 0.25  # seconds a hand may vanish before it is forgotten
QUIET_AFTER_PINCH = 0.25  # opening a pinch must not pluck the string just placed
SETTLE = 0.1  # use the pinch from this long before release: opening the fingers moves it
TAP = 0.35  # a pinch shorter than this, without moving, is a tap
DOUBLE_TAP = 0.7  # seconds within which a second tap must end
SPREAD_TIME = 0.2  # seconds the six strings of a chord take to move apart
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
        self.pinched_at = self.quiet_until = 0.0
        self.pressed = False  # this pinch pressed a button, so it holds nothing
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
                self.pinched_at, self.pressed = t, False
            self.history.append((t, self.pinch))
            while len(self.history) > 1 and self.history[1][0] <= t - SETTLE:
                self.history.popleft()
        if self.pinching != was:
            return "down" if self.pinching else "up"
        return None

    def settled(self):
        return self.history[0][1]


class String:
    """What the hands make, move and retune. It sounds through one wire, or through six when split into a chord."""

    def __init__(self, a, b, note, gap=19.0):
        self.a, self.b, self.note, self.gap = a, b, note, gap
        self.set_chord(False)

    def set_chord(self, chord):
        self.chord, self.minor, self.spread = chord, False, 0.0
        self.wires = [Wire(self, i) for i in range(6 if chord else 1)]
        # The lowest wire is the upper one, like on a guitar in your hands. Decided once, so turning keeps the order.
        self.side = 1 if self.b[0] >= self.a[0] else -1

    def distance(self, p):
        return min(_to_segment(p, w.a, w.b) for w in self.wires)


class Wire:
    ids = itertools.count(1)

    def __init__(self, string, index):
        self.id, self.string, self.index = next(self.ids), string, index
        self.plucked, self.strength = -10.0, 0.0  # for the vibration drawing

    @property
    def note(self):
        return chord_notes(self.string.note, self.string.minor)[self.index] if self.string.chord else self.string.note

    @property
    def a(self):
        return self.string.a + self._shift()

    @property
    def b(self):
        return self.string.b + self._shift()

    def _shift(self):
        s = self.string
        along = s.b - s.a
        across = np.array([-along[1], along[0]]) / max(float(np.hypot(*along)), 1.0)
        return (self.index - (len(s.wires) - 1) / 2) * s.gap * s.spread * s.side * across


class Engine:
    def __init__(self, width, height, scale="C major"):
        self.width, self.height, self.scale = width, height, scale
        self.longest = 0.8 * width  # this length plays the lowest note
        self.shortest = 0.05 * width
        self.reach = 0.03 * width  # how near a pinch must be to take hold of a string
        self.gap = 0.015 * width  # between the strings of a chord
        self.hands, self.strings = [], []
        self.last_tap = None  # (string, time)
        self.t = 0.0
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

    def button(self, string):
        """Where to pinch to switch a chord between major and minor: above the middle, left of the chord name."""
        top = min(string.wires, key=lambda w: w.a[1] + w.b[1])
        along = top.b - top.a
        across = np.array([-along[1], along[0]]) / max(float(np.hypot(*along)), 1.0)
        point = (top.a + top.b) / 2 + 50 * (across if across[1] < 0 else -across) - (55, 0)
        return np.clip(point, (30, 30), (self.width - 170, self.height - 30))  # with room for the name

    def in_bin(self, p):
        x0, y0, x1, y1 = self.bin
        return x0 <= p[0] <= x1 and y0 <= p[1] <= y1

    def update(self, detections, t):
        """detections: one (21, 2) pixel array per visible hand. Returns plucks as (wire, volume)."""
        for s in self.strings:
            s.spread = min(1.0, s.spread + (t - self.t) / SPREAD_TIME)
        self.t = t
        plucks = []
        changes = self._match(detections, t)
        for hand in [h for h in self.hands if t - h.seen > LOST_AFTER]:
            if hand.pinching:
                plucks += self._release(hand, t)
            self.hands.remove(hand)
        for hand, change in changes:
            if change == "down":
                plucks += self._take_hold(hand)
            elif change == "up":
                plucks += self._release(hand, t)
        for hand in self.hands:
            if hand.grab and hand.pinching:
                self._drag(hand, hand.pinch)
        for hand in self.hands:
            if hand.seen == t:
                plucks += self._cross(hand, t)
        for wire, volume in plucks:
            wire.plucked, wire.strength = t, volume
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
            return []
        other = next((h for h in self.hands if h is not hand and h.pinching and not h.pressed), None)
        # Two pinches side by side always mean "pull a new string", even on top of an old one.
        together = other is not None and _dist(hand.pinch, other.pinch) < 0.12 * self.width
        if together and other.grab:
            string, _, _, string.a, string.b = other.grab
            string.note = self.note_for(string.a, string.b)
            other.grab = None
        chords = [] if together else [s for s in self.strings if s.chord]
        if chords:
            s = min(chords, key=lambda s: _dist(hand.pinch, self.button(s)))
            gap = _dist(hand.pinch, self.button(s))
            if gap < self.reach and all(gap < other_string.distance(hand.pinch) for other_string in self.strings):
                s.minor, hand.pressed = not s.minor, True
                return [(w, 0.6) for w in s.wires]
        near = [] if together else [s for s in self.strings if s.distance(hand.pinch) < self.reach]
        if near:
            s = min(near, key=lambda s: s.distance(hand.pinch))
            wire = min(s.wires, key=lambda w: _to_segment(hand.pinch, w.a, w.b))
            part = "all"
            for name, end in (("a", wire.a), ("b", wire.b)):
                if _dist(hand.pinch, end) < min(1.5 * self.reach, 0.3 * _dist(s.a, s.b)):
                    part = name
            hand.grab = (s, part, hand.pinch, s.a, s.b)
        elif other is not None and other.grab is None:
            self.making = (other, hand)
        return []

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
            string = String(a, b, self.note_for(a, b), self.gap)
            self.strings.append(string)
            return [(string.wires[0], 0.6)]
        if hand.grab:
            string, part, start, a, b = hand.grab
            if hand.seen == t and t - hand.pinched_at < TAP and _dist(hand.settled(), start) < self.reach:
                string.a, string.b, string.note = a, b, self.note_for(a, b)  # a tap must not move or retune it
                hand.grab = None
                return self._tap(string, t)
            self._drag(hand, hand.settled())
            hand.grab = None
            if self.in_bin(hand.settled()) or _dist(string.a, string.b) < self.shortest:
                self.strings = [s for s in self.strings if s is not string]
            elif part != "all":
                return [(w, 0.6) for w in string.wires]
        return []

    def _tap(self, string, t):
        """Two quick taps split a string into the six strings of its major chord. A chord stays a chord."""
        double = self.last_tap and self.last_tap[0] is string and t - self.last_tap[1] < DOUBLE_TAP
        self.last_tap = None if double else (string, t)
        if not double or string.chord or string not in self.strings:
            return []
        string.set_chord(True)
        self._keep_in_view(string)
        return [(w, 0.6) for w in string.wires]

    def _keep_in_view(self, string):
        string.spread = 1.0
        ends = np.array([p for w in string.wires for p in (w.a, w.b)])
        string.spread = 0.0
        low, high = np.minimum(ends.min(axis=0), 0), np.maximum(ends.max(axis=0) - (self.width, self.height), 0)
        string.a, string.b = string.a - low - high, string.b - low - high

    def _cross(self, hand, t):
        """A wire sounds when the index fingertip has passed from one side of it to the other."""
        if hand.pinching or t < hand.quiet_until:
            hand.sides.clear()
            return []
        plucks, sides = [], {}
        for w in [w for s in self.strings for w in s.wires]:
            a, along = w.a, w.b - w.a
            side = float(_cross2(along, hand.tip - a)) / max(np.hypot(*along), 1.0)
            before = hand.sides.get(w.id)
            if abs(side) < CLEAR:
                if before:
                    sides[w.id] = before
                continue
            sides[w.id] = (t, hand.tip, side)
            if before and before[2] * side < 0:
                share = before[2] / (before[2] - side)
                hit = before[1] + share * (hand.tip - before[1])
                where = float(np.dot(hit - a, along)) / max(float(np.dot(along, along)), 1.0)
                if 0 <= where <= 1:
                    speed = abs(side - before[2]) / max(t - before[0], 1e-3) / self.width
                    plucks.append((share, w, min(1.0, 0.3 + 0.5 * speed)))
        hand.sides = sides
        return [(w, volume) for _, w, volume in sorted(plucks, key=lambda p: p[0])]  # in the order they were passed


def _dist(p, q):
    return float(np.hypot(*(p - q)))


def _cross2(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _to_segment(p, a, b):
    ab = b - a
    k = np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1.0), 0, 1)
    return _dist(p, a + k * ab)
