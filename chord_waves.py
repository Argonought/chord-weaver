"""Chord Waves: watch (and hear) the peaks of musical notes meet.

Setup:  pip install pygame-ce numpy
Run:    python chord_waves.py
"""
# Libraries: standard maths tools, NumPy for audio samples, pygame for
# the window, drawing, input and sound
import math
import random
from fractions import Fraction

import numpy as np
import pygame

# Window size, note names and the tuning ratios
WIDTH, HEIGHT = 1100, 720
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B", "C'"]
# Just-intonation ratios relative to middle C
PURE = [Fraction(*r) for r in [(1, 1), (16, 15), (9, 8), (6, 5), (5, 4), (4, 3), (45, 32),
                               (3, 2), (8, 5), (5, 3), (9, 5), (15, 8), (2, 1)]]
# Give each note its own colour, spread around the colour wheel
COLOURS = [pygame.Color(0) for _ in NAMES]
for i, c in enumerate(COLOURS):
    c.hsva = (i * 360 / 13, 65, 100, 100)

# Settings you can tweak, screen layout positions and preset chords
C4 = 261.626
SLOWDOWN = 500          # on screen, waves move this many times slower than reality
TOLERANCE = 0.00012     # "same moment" window, in real seconds
VISIBLE = 0.024         # real seconds of wave on screen
LEFT, RIGHT, NOW = 60, WIDTH - 40, WIDTH - 260
TOP, BOTTOM = 110, 500
PRESETS = {"1 Major": [0, 4, 7], "2 Minor": [0, 3, 7], "3 Fifth": [0, 7],
           "4 Octave": [0, 12], "5 Clash": [0, 1]}


# Pitch of a note in Hz, using either pure ratios or piano (equal) tuning
def frequency(note, pure):
    return C4 * (float(PURE[note]) if pure else 2 ** (note / 12))


# Find the moments when two or more notes peak together. Each note peaks at
# n / frequency; we check whether the others have a peak close enough to it
def coincidences(freqs, start, end):
    """Yield (time, indices) where peaks of 2+ notes meet, for start < time <= end."""
    for i, f in enumerate(freqs):
        for n in range(max(0, math.floor(start * f) + 1), math.floor(end * f) + 1):
            t = n / f
            near = [abs(round(t * g) / g - t) <= TOLERANCE for g in freqs]
            if any(near[:i]):       # already reported by an earlier note
                continue
            group = [j for j, hit in enumerate(near) if hit]
            if len(group) > 1:
                yield t, group


# Build 2.5 seconds of audio: add one sine wave per note, fade the start and
# end to avoid clicks, then convert to the format the sound card expects
def make_sound(freqs):
    rate, _, channels = pygame.mixer.get_init()
    t = np.arange(int(rate * 2.5)) / rate
    wave = sum(np.sin(2 * np.pi * f * t) for f in freqs) / len(freqs)
    fade = np.minimum(1, np.minimum(t / 0.05, (t[-1] - t) / 0.4))
    samples = (wave * fade * 12000).astype(np.int16)
    if channels > 1:
        samples = np.repeat(samples[:, None], channels, axis=1)
    return pygame.sndarray.make_sound(np.ascontiguousarray(samples))


# The application: holds the current state, and updates and draws each frame
class App:
    # Start pygame, create the window and fonts, and set the default options
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 1)
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Chord Waves")
        self.font = pygame.font.Font(None, 26)
        self.big = pygame.font.Font(None, 44)
        self.pure, self.maths, self.paused = True, False, False
        self.speed = 1.0
        self.sound = None
        self.buttons = []
        self.set_notes(PRESETS["1 Major"])

    # Change the selected notes and start the animation again
    def set_notes(self, notes):
        self.notes = sorted(notes)
        self.restart()

    # Reset the clock, clear old effects and stop any sound
    def restart(self):
        # start just before zero so the opening "all together" moment is celebrated
        self.time = -0.0005
        self.sparks, self.rings = [], []
        if pygame.mixer.get_init():
            pygame.mixer.stop()

    # Frequencies of the selected notes
    def freqs(self):
        return [frequency(n, self.pure) for n in self.notes]

    # Play the current chord
    def play(self):
        if self.notes and pygame.mixer.get_init():
            pygame.mixer.stop()
            self.sound = make_sound(self.freqs())
            self.sound.play()

    # Vertical centre and wave height for the i-th note's row
    def lane(self, i):
        height = (BOTTOM - TOP) / max(1, len(self.notes))
        return TOP + height * (i + 0.5), min(55, height * 0.38)

    # Convert a moment in time to a horizontal screen position
    def x_of(self, t):
        return NOW - (self.time - t) / VISIBLE * (NOW - LEFT)

    # Create rings and sparks; the burst is bigger if every note peaks at once
    def celebrate(self, group):
        everyone = len(group) == len(self.notes)
        for i in group:
            y, amp = self.lane(i)
            colour = COLOURS[self.notes[i]]
            self.rings.append([NOW, y - amp, 0.0, colour])
            for _ in range(30 if everyone else 8):
                angle = random.uniform(0, math.tau)
                v = random.uniform(40, 260 if everyone else 130)
                self.sparks.append([NOW, y - amp, v * math.cos(angle),
                                    v * math.sin(angle), 1.0, colour])

    # Advance time, trigger celebrations, and move and expire the effects
    def update(self, dt):
        if self.paused:
            return
        previous = self.time
        self.time += dt * self.speed / SLOWDOWN
        for _, group in coincidences(self.freqs(), previous, self.time):
            self.celebrate(group)
        for s in self.sparks:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[3] += 150 * dt
            s[4] -= dt * 1.3
        for r in self.rings:
            r[2] += dt
        self.sparks = [s for s in self.sparks if s[4] > 0]
        self.rings = [r for r in self.rings if r[2] < 0.6]

    # Helper: write a line of text on screen
    def text(self, string, pos, colour=(220, 220, 235), font=None):
        self.screen.blit((font or self.font).render(string, True, colour), pos)

    # Helper: draw a button and remember what clicking it should do
    def button(self, label, x, y, w, action, on=False, colour=(110, 120, 200)):
        rect = pygame.Rect(x, y, w, 38)
        pygame.draw.rect(self.screen, colour if on else (45, 48, 70), rect, border_radius=8)
        image = self.font.render(label, True, (15, 15, 25) if on else (230, 230, 240))
        self.screen.blit(image, image.get_rect(center=rect.center))
        self.buttons.append((rect, action))

    # Actions for the buttons and keys: add/remove a note, switch tuning,
    # show/hide the maths, pause/resume
    def toggle_note(self, n):
        self.set_notes(set(self.notes) ^ {n})

    def toggle_tuning(self):
        self.pure = not self.pure
        self.restart()

    def toggle_maths(self):
        self.maths = not self.maths

    def toggle_pause(self):
        self.paused = not self.paused

    # Redraw the whole window
    def draw(self):
        # Background, titles and the "now" line
        self.screen.fill((18, 19, 32))
        self.buttons = []
        self.text("Chord Waves", (LEFT, 22), font=self.big)
        self.text("Pick notes below. Sparks fly when their peaks meet.", (LEFT, 62))
        freqs = self.freqs()
        pygame.draw.line(self.screen, (120, 120, 150), (NOW, TOP - 10), (NOW, BOTTOM), 2)

        # Vertical lines joining peaks that met (gold when all notes meet)
        for t, group in coincidences(freqs, self.time - VISIBLE, self.time):
            x = self.x_of(t)
            ys = [self.lane(i)[0] - self.lane(i)[1] for i in group]
            full = len(group) == len(freqs)
            pygame.draw.line(self.screen, (255, 220, 120) if full else (90, 85, 100),
                             (x, min(ys)), (x, max(ys)), 3 if full else 1)

        # Each note's scrolling wave, leading dot, name and optional maths
        for i, (note, f) in enumerate(zip(self.notes, freqs)):
            y, amp = self.lane(i)
            points = []
            for x in range(LEFT, NOW + 1, 2):
                t = self.time - (NOW - x) / (NOW - LEFT) * VISIBLE
                if t >= 0:
                    points.append((x, y - amp * math.cos(math.tau * f * t)))
            if len(points) > 1:
                pygame.draw.aalines(self.screen, COLOURS[note], False, points)
            height = math.cos(math.tau * f * max(0, self.time))
            pygame.draw.circle(self.screen, COLOURS[note], (NOW, int(y - amp * height)), 7)
            self.text(NAMES[note], (20, y - 8), COLOURS[note])
            if self.maths:
                self.maths_row(note, f, y)

        # Celebration effects
        for x, y, age, colour in self.rings:
            pygame.draw.circle(self.screen, colour, (int(x), int(y)), int(8 + age * 70), 2)
        for x, y, _, _, life, colour in self.sparks:
            pygame.draw.circle(self.screen, colour, (int(x), int(y)), max(1, int(life * 4)))

        # Chord-wide maths summary
        if self.maths and self.notes:
            self.maths_summary()

        # Note buttons, preset buttons, control buttons and speed readout
        for n, name in enumerate(NAMES):
            self.button(name, LEFT + n * 76, 560, 68, lambda n=n: self.toggle_note(n),
                        n in self.notes, COLOURS[n])
        for k, (label, notes) in enumerate(PRESETS.items()):
            self.button(label, LEFT + k * 120, 610, 110, lambda v=notes: self.set_notes(v),
                        self.notes == notes)
        controls = [("Play (S)", self.play, False),
                    ("Tuning: " + ("pure (T)" if self.pure else "piano (T)"),
                     self.toggle_tuning, False),
                    ("Maths (M)", self.toggle_maths, self.maths),
                    ("Pause (space)", self.toggle_pause, self.paused),
                    ("Restart (R)", self.restart, False)]
        for k, (label, action, on) in enumerate(controls):
            self.button(label, LEFT + k * 190, 660, 180, action, on)
        self.text(f"Speed {self.speed:g}x", (700, 612))
        self.text("(up / down keys)", (700, 634), (150, 150, 170))

    # Frequency of one note and its ratio to the lowest selected note
    def maths_row(self, note, f, y):
        self.text(f"{f:.2f} Hz", (NOW + 40, y - 18), COLOURS[note])
        ratio = f / frequency(self.notes[0], self.pure)
        if self.pure:
            r = PURE[note] / PURE[self.notes[0]]
            label = f"ratio {r.numerator}:{r.denominator}"
        else:
            label = f"ratio {ratio:.4f}"
        self.text(label, (NOW + 40, y + 4))

    # Express the chord in whole numbers and say how often it realigns
    def maths_summary(self):
        if self.pure:
            relative = [PURE[n] / PURE[self.notes[0]] for n in self.notes]
            cycles = math.lcm(*[r.denominator for r in relative])
            whole = ":".join(str(int(r * cycles)) for r in relative)
            line = (f"Whole-number form {whole}. All peaks realign every {cycles} "
                    f"cycle(s) of {NAMES[self.notes[0]]}.")
        else:
            line = "Piano tuning: ratios are 2^(semitones/12), mostly irrational, so peaks drift."
        self.text(line, (LEFT, 510))
        self.text(f"Peaks count as meeting within {TOLERANCE * 1000:.2f} ms. "
                  f"Animation is {SLOWDOWN}x slower than life.", (LEFT, 534), (150, 150, 170))

    # React to mouse clicks and key presses
    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, action in self.buttons:
                if rect.collidepoint(event.pos):
                    action()
                    break
        elif event.type == pygame.KEYDOWN:
            keys = {pygame.K_s: self.play, pygame.K_t: self.toggle_tuning,
                    pygame.K_m: self.toggle_maths, pygame.K_SPACE: self.toggle_pause,
                    pygame.K_r: self.restart}
            if event.key in keys:
                keys[event.key]()
            elif event.key == pygame.K_UP:
                self.speed = min(4, self.speed * 2)
            elif event.key == pygame.K_DOWN:
                self.speed = max(0.25, self.speed / 2)
            elif pygame.K_1 <= event.key <= pygame.K_5:
                self.set_notes(list(PRESETS.values())[event.key - pygame.K_1])

    # Main loop, 60 times a second: read input, update, draw
    def run(self):
        clock = pygame.time.Clock()
        while True:
            dt = min(clock.tick(60) / 1000, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    return
                self.handle(event)
            self.update(dt)
            self.draw()
            pygame.display.flip()


# Launch the app when this file is run directly
if __name__ == "__main__":
    App().run()
