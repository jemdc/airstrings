"""Notes, scales and the plucked-string sound (Karplus-Strong synthesis)."""
import math

import numpy as np
import pygame

RATE = 48000
LOW, HIGH = 40, 88  # MIDI notes: E2 (low guitar string) to E6
LOUDNESS = 0.4  # of one string, so that several fit together without distortion
CHORD_VOLUME = 0.7  # the strings of a chord are softer, because six sound at once
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SCALES = {
    "C major": {0, 2, 4, 5, 7, 9, 11},
    "C pentatonic": {0, 2, 4, 7, 9},
    "A blues": {9, 0, 2, 3, 4, 7},
    "All notes": set(range(12)),
}
# Chords on all six guitar strings, low to high, in semitones above the root (the "E shape" barre chords).
MAJOR_CHORD = (0, 7, 12, 16, 19, 24)
MINOR_CHORD = (0, 7, 12, 15, 19, 24)


def note_name(midi):
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def frequency(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def length_to_note(length, longest, scale):
    """Like a real string: half the length is one octave up. Snaps to the nearest note of the scale."""
    exact = LOW + 12 * math.log2(longest / max(length, 1.0))
    notes = [n for n in range(LOW, HIGH + 1) if n % 12 in SCALES[scale]]
    return min(notes, key=lambda n: abs(n - exact))


def chord_notes(root, minor=False):
    """The six notes of the chord. A root too high for the top string moves down by octaves."""
    steps = MINOR_CHORD if minor else MAJOR_CHORD
    while root + steps[-1] > HIGH:
        root -= 12
    return [root + step for step in steps]


def pluck(midi, seconds=3.0):
    """One plucked note as float samples in -1..1."""
    freq = frequency(midi)
    period = max(2, int(RATE / freq))
    count = int(seconds * RATE)
    loss = 10 ** (-3 / (freq * 4.0))  # the note fades by 60 dB in about 4 s
    rng = np.random.default_rng(midi)
    burst = rng.uniform(-1, 1, period + 1)
    burst = (burst + np.roll(burst, 1) + np.roll(burst, 2)) / 3  # softer attack
    burst -= burst.mean()
    raw = np.empty(count + 4 * period)
    raw[: period + 1] = burst
    i = period + 1
    while i < len(raw):
        n = min(period, len(raw) - i)
        raw[i : i + n] = loss * 0.5 * (raw[i - period : i - period + n] + raw[i - period - 1 : i - period - 1 + n])
        i += n
    # The loop rings at RATE / (period + 0.5). Resample to reach the exact pitch.
    step = freq * (period + 0.5) / RATE
    out = np.interp(np.arange(count) * step, np.arange(len(raw)), raw)
    out[: RATE // 500] *= np.linspace(0, 1, RATE // 500)
    out[-RATE // 5 :] *= np.linspace(1, 0, RATE // 5)
    return out / np.abs(out).max()


class Player:
    def __init__(self):
        # A small buffer keeps the delay between finger and sound short.
        # pygame.init() has already opened the mixer with other settings, which would put every note out of tune.
        pygame.mixer.quit()
        pygame.mixer.init(RATE, -16, 2, buffer=256, allowedchanges=0)
        pygame.mixer.set_num_channels(32)
        self.mixer = pygame.mixer
        self.sounds = {}
        for midi in range(LOW, HIGH + 1):
            mono = (pluck(midi) * LOUDNESS * 32767).astype(np.int16)
            self.sounds[midi] = pygame.mixer.Sound(buffer=np.repeat(mono, 2).tobytes())
        self.ringing = {}

    def play(self, key, midi, volume):
        old = self.ringing.get(key)
        if old and old[0].get_sound() is old[1]:
            old[0].fadeout(30)
        channel = self.mixer.find_channel(force=True)
        channel.set_volume(volume)
        channel.play(self.sounds[midi])
        self.ringing[key] = (channel, self.sounds[midi])
