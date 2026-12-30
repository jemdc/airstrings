"""Everything that is drawn: the camera picture, neon strings, ripples and help."""
import math

import numpy as np
import pygame

from sound import HIGH, LOW, NAMES, note_name

HELP = [
    "Pinch with both hands together, pull apart, let go: new string",
    "Move your index finger across a string: play it",
    "Pinch the middle of a string: move it   Pinch an end: retune it",
    "Pinch a string twice, quickly: split it into a guitar chord",
    "Pinch the dot on a chord name: major or minor",
    "Drop a string in the corner box: delete it",
    "Keys:  S scale   R 60 fps   Z undo   C clear   H help   F fullscreen   Q quit",
]
WHITE, DIM = (245, 245, 245), (190, 190, 190)
RED, GREEN = (230, 80, 70), (90, 230, 120)
VIDEO_LIGHT = 165  # of 255: a slightly darker picture lets the neon stand out
GLOW_SCALE = 4  # the glow is blurred on a picture this many times smaller, which is fast
WAVES, WAVE_TIME, WAVE_REACH = 3, 0.9, 75  # ripples per side, seconds they last, pixels they travel


def note_color(note):
    color = pygame.Color(0)
    color.hsva = (320 * (note - LOW) / (HIGH - LOW), 90, 100, 100)
    return color


def label(screen, font, text, center):
    image = font.render(text, True, WHITE)
    box = image.get_rect(center=center).clamp(screen.get_rect().inflate(-20, -20))
    pygame.draw.rect(screen, (20, 20, 20), box.inflate(14, 6), border_radius=6)
    screen.blit(image, box)


def label_chord(screen, font, engine, string):
    """The chord name, with the dot that switches between major and minor: a ring for major, filled for minor."""
    x, y = engine.button(string).tolist()
    image = font.render(f"{NAMES[string.note % 12]} {'minor' if string.minor else 'major'}", True, WHITE)
    pygame.draw.rect(screen, (20, 20, 20), (x - 19, y - 19, image.get_width() + 50, 38), border_radius=19)
    pygame.draw.circle(screen, note_color(string.note), (x, y), 12, 0 if string.minor else 4)
    screen.blit(image, image.get_rect(midleft=(x + 21, y)))


def draw_waves(light, a, b, note, age, strength, reach):
    """Ripples that leave the string for a moment after a pluck."""
    color, line, bulge = note_color(note), *string_shape(a, b)
    for i in range(WAVES):
        progress = age / WAVE_TIME - 0.18 * i  # each ripple starts a little after the one before
        if 0 < progress < 1:
            faded = pygame.Color(0).lerp(color, 0.9 * strength * (1 - progress) ** 1.5)
            for way in (-1, 1):
                pygame.draw.aalines(light, faded, False, (line + way * reach * progress * bulge).tolist())


def draw_string(screen, glow, a, b, note, age=math.inf, strength=0.0, slim=False):
    """Neon tube on the screen, and its coloured light on the small glow picture. Slim ones fit side by side."""
    color, points, bulge = note_color(note), *string_shape(a, b)
    ring = strength * math.exp(-3 * age)  # 1 right after a hard pluck, then fades
    if ring:
        points = points + (4 if slim else 14) * ring * math.sin(age * 70) * bulge
    small = (points / GLOW_SCALE).tolist()
    light = pygame.Color(0).lerp(color, 0.45 + 0.4 * ring) if slim else color
    pygame.draw.lines(glow, light, False, small, 1 if slim else 4 + round(3 * ring))
    pygame.draw.lines(screen, color, False, points.tolist(), 5)
    pygame.draw.lines(screen, WHITE, False, points.tolist(), 2)
    for end, dot in ((a, small[0]), (b, small[-1])):
        pygame.draw.circle(glow, light, dot, 1 if slim else 4)
        pygame.draw.circle(screen, WHITE, end.tolist(), 5)


def string_shape(a, b):
    """Points along the string, and how far each may swing sideways: most in the middle, nothing at the ends."""
    along = b - a
    normal = np.array([-along[1], along[0]]) / max(float(np.hypot(*along)), 1.0)
    k = np.linspace(0, 1, 40)[:, None]
    return a + k * along, np.sin(np.pi * k) * normal


def label_string(screen, font, a, b, text):
    normal = np.array([b[1] - a[1], a[0] - b[0]]) / max(float(np.hypot(*(b - a))), 1.0)
    up = normal if normal[1] < 0 else -normal
    label(screen, font, text, ((a + b) / 2 + 34 * up).tolist())


def draw_bin(screen, font, engine):
    x0, y0, x1, y1 = engine.bin
    box = pygame.Rect(x0, y0 + 10, x1 - x0 - 10, y1 - y0 - 10)
    held = any(h.grab and engine.in_bin(h.pinch) for h in engine.hands)
    pygame.draw.rect(screen, RED if held else DIM, box, 3, 10)
    image = font.render("Delete", True, WHITE)
    screen.blit(image, image.get_rect(center=box.center))


def draw_strings(screen, font, engine, t):
    size = screen.get_size()
    glow = pygame.Surface((size[0] // GLOW_SCALE, size[1] // GLOW_SCALE))
    wires = [w for s in engine.strings for w in s.wires]
    ringing = [w for w in wires if t - w.plucked < 2 * WAVE_TIME]
    if ringing:
        light = pygame.Surface(size)
        for w in ringing:
            reach = WAVE_REACH / 5 if w.string.chord else WAVE_REACH
            draw_waves(light, w.a, w.b, w.note, t - w.plucked, w.strength, reach)
        screen.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    for w in wires:
        draw_string(screen, glow, w.a, w.b, w.note, t - w.plucked, w.strength, w.string.chord)
    labels = []
    for s in engine.strings:
        if not s.chord:
            labels.append((s.a, s.b, note_name(s.note)))
    pulled = engine.preview()
    if pulled:
        a, b, note = pulled
        if note is None:
            pygame.draw.line(screen, DIM, a.tolist(), b.tolist(), 2)
        else:
            draw_string(screen, glow, a, b, note)
            labels.append((a, b, note_name(note)))
    if wires or labels:
        halo = pygame.transform.gaussian_blur(glow, 2)  # tight and bright
        half = pygame.transform.smoothscale_by(glow, 0.5)  # wide and soft: a big blur is slow, so blur a smaller copy
        wide = pygame.transform.smoothscale(pygame.transform.gaussian_blur(half, 3), glow.get_size())
        halo.blit(wide, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(pygame.transform.smoothscale(halo, size), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    for a, b, text in labels:
        label_string(screen, font, a, b, text)
    for s in engine.strings:
        if s.chord:
            label_chord(screen, font, engine, s)


def draw_hands(screen, engine):
    for h in engine.hands:
        if h.pinching:
            pygame.draw.circle(screen, GREEN, h.pinch.tolist(), 14, 4)
        else:
            pygame.draw.circle(screen, WHITE, h.tip.tolist(), 9, 3)


def draw_help(screen, font, status, show_help):
    lines = [status] + (HELP if show_help else ["H help"])
    box = pygame.Surface((max(font.size(s)[0] for s in lines) + 24, 26 * len(lines) + 14), pygame.SRCALPHA)
    box.fill((15, 15, 15, 170))
    for i, line in enumerate(lines):
        box.blit(font.render(line, True, WHITE), (12, 8 + 26 * i))
    screen.blit(box, (10, 10))


def draw(screen, fonts, frame, engine, status, show_help, t):
    """Draws one complete picture. frame is the mirrored RGB camera picture."""
    large, small = fonts
    height, width = frame.shape[:2]
    screen.blit(pygame.image.frombuffer(frame.tobytes(), (width, height), "RGB"), (0, 0))
    screen.fill((VIDEO_LIGHT,) * 3, special_flags=pygame.BLEND_RGB_MULT)
    draw_bin(screen, small, engine)
    draw_strings(screen, large, engine, t)
    draw_hands(screen, engine)
    draw_help(screen, small, status, show_help)
