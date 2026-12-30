import numpy as np
import pytest

from engine import Engine, String
from sound import CHORD_VOLUME, HIGH, LOUDNESS, LOW, RATE, SCALES, chord_notes, frequency, length_to_note, pluck


def hand(x, y, pinch, side=1):
    """A hand with its pinch point / index fingertip at (x, y) and the palm off to one side."""
    p = np.tile(np.array([x + side * 90.0, y + 90.0]), (21, 1))
    p[0] = x + side * 160, y + 160
    p[5], p[9], p[17] = (x + side * 70, y + 60), (x + side * 90, y + 80), (x + side * 120, y + 110)
    p[8] = x, y
    p[4] = (x, y) if pinch else (x + side * 70, y + 10)
    return p


class Stage:
    def __init__(self):
        self.engine, self.t, self.plucks = Engine(1280, 720), 0.0, []

    def show(self, *hands, frames=1):
        for _ in range(frames):
            self.t += 1 / 30
            self.plucks += self.engine.update(list(hands), self.t)

    def pull(self, x0, x1, y):
        mid = (x0 + x1) / 2
        for k in np.linspace(0.05, 1, 15):
            self.show(hand(mid + (x0 - mid) * k, y, True, -1), hand(mid + (x1 - mid) * k, y, True))
        self.show(hand(x0, y, True, -1), hand(x1, y, True), frames=15)
        self.show(hand(x0, y, False, -1), hand(x1, y, False), frames=2)
        self.show(frames=12)
        self.plucks.clear()
        return self.engine.strings[-1]

    def sweep(self, x, y0, y1, frames):
        for y in np.linspace(y0, y1, frames):
            self.show(hand(x, y, False))


def test_pull_makes_a_string_of_that_length():
    stage = Stage()
    s = stage.pull(400, 800, 300)
    assert len(stage.engine.strings) == 1
    assert abs(np.hypot(*(s.a - s.b)) - 400) < 15


def test_shorter_is_higher():
    stage = Stage()
    assert stage.pull(500, 700, 500).note > stage.pull(200, 1000, 200).note


@pytest.mark.parametrize("frames", [2, 6, 30])
def test_crossing_plays_once_at_any_speed(frames):
    stage = Stage()
    s = stage.pull(400, 800, 300)
    stage.sweep(600, 200, 400, frames)
    stage.show(hand(600, 400, False), frames=10)
    assert [p[0].string for p in stage.plucks] == [s]


def test_faster_is_louder():
    volumes = []
    for frames in (4, 40):
        stage = Stage()
        stage.pull(400, 800, 300)
        stage.sweep(600, 200, 400, frames)
        volumes.append(stage.plucks[0][1])
    assert volumes[0] > volumes[1]


def test_passing_beside_or_resting_is_silent():
    stage = Stage()
    stage.pull(400, 800, 300)
    stage.sweep(900, 200, 400, 10)
    stage.show(frames=12)
    for i in range(60):
        stage.show(hand(600, 300 + 4 * (-1) ** i, False))
    assert stage.plucks == []


def test_strum_plays_strings_in_order():
    stage = Stage()
    strings = [stage.pull(300, 900 - 150 * i, 200 + 80 * i) for i in range(4)]
    stage.sweep(400, 120, 520, 12)
    assert [p[0].string for p in stage.plucks] == strings


def drag(stage, start, end):
    for k in np.linspace(0, 1, 15):
        stage.show(hand(*(np.array(start) + k * (np.array(end) - start)), True))
    stage.show(hand(*end, True), frames=15)
    stage.show(hand(*end, False), frames=2)
    stage.show(frames=12)


def test_drag_middle_moves_and_keeps_note():
    stage = Stage()
    s = stage.pull(400, 800, 300)
    note = s.note
    drag(stage, (600, 300), (600, 500))
    assert s.note == note and abs(s.a[1] - 500) < 15 and abs(s.b[1] - 500) < 15


def test_drag_end_retunes():
    stage = Stage()
    s = stage.pull(400, 800, 300)
    note = s.note
    drag(stage, (800, 300), (550, 300))
    assert s.note > note and len(stage.engine.strings) == 1


def test_drop_in_bin_deletes():
    stage = Stage()
    stage.pull(400, 800, 300)
    drag(stage, (600, 300), (1210, 60))
    assert stage.engine.strings == []


def test_new_string_can_start_on_top_of_an_old_one():
    stage = Stage()
    old = stage.pull(400, 800, 300)
    stage.show(hand(580, 300, True, -1), hand(620, 300, False), frames=2)
    stage.pull(500, 700, 300)
    assert len(stage.engine.strings) == 2
    assert abs(min(old.a[0], old.b[0]) - 400) < 15 and abs(old.a[1] - 300) < 15


def test_short_tracking_loss_keeps_the_pull():
    stage = Stage()
    pair = hand(400, 300, True, -1), hand(800, 300, True)
    stage.show(*pair, frames=10)
    stage.show(pair[0], frames=4)
    stage.show(*pair, frames=5)
    assert stage.engine.making and stage.engine.strings == []


@pytest.mark.parametrize("scale", SCALES)
def test_every_length_gives_a_note_of_the_scale(scale):
    notes = [length_to_note(length, 1000, scale) for length in range(1, 1500, 7)]
    assert all(n % 12 in SCALES[scale] and LOW <= n <= HIGH for n in notes)
    assert notes == sorted(notes, reverse=True)


def test_half_the_length_is_an_octave():
    assert length_to_note(250, 1000, "All notes") - length_to_note(500, 1000, "All notes") == 12


@pytest.mark.parametrize("midi", [LOW, 52, 64, 76, HIGH])
def test_pitch_is_in_tune(midi):
    wave = pluck(midi)[RATE // 4 : RATE // 4 + RATE]
    size = 1 << 20
    power = np.abs(np.fft.rfft(wave * np.hanning(len(wave)), size))
    f = frequency(midi)
    lo, hi = (int(f * k * size / RATE) for k in (0.94, 1.06))
    found = (lo + power[lo:hi].argmax()) * RATE / size
    assert abs(1200 * np.log2(found / f)) < 5


def test_next_scale_retunes_strings():
    stage = Stage()
    for i in range(4):
        stage.pull(300, 900 - 110 * i, 200 + 80 * i)
    for _ in SCALES:
        stage.engine.next_scale()
        assert all(s.note % 12 in SCALES[stage.engine.scale] for s in stage.engine.strings)
    assert stage.engine.scale == "C major"


def tap(stage, x, y, times=2, held=4, between=4):
    for _ in range(times):
        stage.show(hand(x, y, True), frames=held)
        stage.show(hand(x, y, False), frames=between)


def split(x0=400, x1=800, y=300):
    stage = Stage()
    s = stage.pull(x0, x1, y)
    tap(stage, (x0 + x1) / 2, y)
    stage.show(frames=20)
    return stage, s


def test_double_tap_splits_into_a_guitar_chord():
    stage, s = split()
    assert s.chord and len(stage.engine.strings) == 1
    assert len(stage.plucks) == 6  # it plays once, to show what it became
    notes = [w.note for w in s.wires]
    assert notes == chord_notes(s.note) == sorted(notes)
    assert {(n - s.note) % 12 for n in notes} == {0, 4, 7}
    heights = [w.a[1] for w in s.wires]
    assert heights == sorted(heights) and np.diff(heights).min() > 15  # lowest on top, side by side
    assert {round(float(np.hypot(*(w.b - w.a)))) for w in s.wires} == {round(float(np.hypot(*(s.b - s.a))))}


def test_open_e_chord_is_the_one_a_guitar_plays():
    assert chord_notes(40) == [40, 47, 52, 56, 59, 64]  # E2 B2 E3 G#3 B3 E4


def test_every_chord_can_be_played():
    assert all(LOW <= n <= HIGH for root in range(LOW, HIGH + 1) for n in chord_notes(root))


@pytest.mark.parametrize("frames", [2, 10, 40])
def test_strumming_a_chord_plays_all_six_in_order(frames):
    for down in (True, False):
        stage, s = split()
        stage.plucks.clear()
        stage.sweep(600, *((180, 420) if down else (420, 180)), frames)
        stage.show(hand(600, 420 if down else 180, False), frames=8)
        assert [p[0] for p in stage.plucks] == (s.wires if down else s.wires[::-1])


def test_double_tap_leaves_a_chord_alone():
    stage, s = split()
    stage.show(hand(*stage.engine.button(s), True), frames=4)
    stage.show(frames=12)
    wires, place = s.wires, (s.a, s.b)
    stage.plucks.clear()
    tap(stage, 600, 300)
    assert s.chord and s.minor and s.wires is wires and stage.plucks == []
    assert s.a is place[0] and s.b is place[1]


@pytest.mark.parametrize(("times", "held", "between"), [(1, 4, 4), (2, 4, 30), (2, 20, 4)])
def test_slow_or_single_pinches_do_not_split(times, held, between):
    stage = Stage()
    s = stage.pull(400, 800, 300)
    tap(stage, 600, 300, times, held, between)
    assert not s.chord


def test_tapping_an_end_does_not_retune():
    stage = Stage()
    s = stage.pull(400, 800, 300)
    before = s.a, s.b, s.note
    stage.show(hand(800, 300, True), frames=3)
    stage.show(hand(785, 300, True), frames=2)
    stage.show(hand(785, 300, False), frames=2)
    assert np.allclose(s.a, before[0]) and np.allclose(s.b, before[1]) and s.note == before[2]


def test_chord_moves_and_deletes_as_one():
    stage, s = split()
    drag(stage, (600, 300), (600, 500))
    assert abs(s.a[1] - 500) < 15 and s.chord and len(s.wires) == 6
    drag(stage, (600, 500), (1210, 60))
    assert stage.engine.strings == []


def test_chord_near_the_edge_stays_in_view():
    _, s = split(y=20)
    assert all(p[1] >= -1 for w in s.wires for p in (w.a, w.b))


@pytest.mark.parametrize("root", [40, 46, 52, 56, 60, 64])
def test_a_loud_strum_does_not_distort(root):
    mix = sum(pluck(n) * CHORD_VOLUME * LOUDNESS for n in chord_notes(root))
    assert np.abs(mix).max() < 1


def test_pinching_the_dot_switches_major_and_minor():
    stage, s = split()
    major = [w.note for w in s.wires]
    place = s.a, s.b
    for minor in (True, False):
        stage.plucks.clear()
        x, y = stage.engine.button(s)
        stage.show(hand(x, y, True), frames=20)  # holding it switches only once
        stage.show(hand(x, y, False), frames=4)
        stage.show(frames=12)
        assert s.minor == minor and len(stage.plucks) == 6 and len(stage.engine.strings) == 1
        third = 1 if minor else 0
        assert [w.note for w in s.wires] == [n - third * (i == 3) for i, n in enumerate(major)]
    assert s.a is place[0] and s.b is place[1]


def test_open_e_minor_is_the_one_a_guitar_plays():
    assert chord_notes(40, minor=True) == [40, 47, 52, 55, 59, 64]  # E2 B2 E3 G3 B3 E4


def test_dot_does_not_get_in_the_way_of_the_strings():
    stage, s = split()
    stage.show(hand(600, s.wires[0].a[1], True), frames=3)
    assert not s.minor and stage.engine.hands[0].grab[0] is s


@pytest.mark.parametrize("y", [5, 360, 715])
def test_dot_is_always_on_the_screen(y):
    stage = Stage()
    s = String(np.array([2.0, y]), np.array([200.0, y]), 50)
    s.set_chord(True)
    x, y = stage.engine.button(s)
    assert 20 <= x <= 1260 and 20 <= y <= 700
