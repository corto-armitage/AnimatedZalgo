#!/usr/bin/env python3
"""Animated Unicode Zalgo text. Python 3.9+; requires Pillow.

Install: python -m pip install pillow
Run:     python animated_zalgo.py
"""
import math
import os
import random
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import unicodedata
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageTk, ImageChops

# Combining marks that are commonly supported by general-purpose fonts.
ABOVE = "\u0300\u0301\u0302\u0303\u0304\u0306\u0307\u0308\u0309\u030a\u030b\u030c\u030f\u0311\u0313\u0314\u033d\u0342\u0346"
BELOW = "\u0316\u0317\u0318\u0319\u031c\u031d\u031e\u031f\u0320\u0323\u0324\u0325\u0326\u0329\u032a\u032b\u032c\u032d\u032e\u0330\u0331\u0332"
OVER = "\u0334\u0335\u0336\u0337\u0338"
GROUPS = (ABOVE, BELOW, OVER)
FPS = 30
WARP_PERIOD = 4.5  # Seconds for a wave to travel across a line.
MAX_MARKS = 18
BG = "#10151c"
FG = "#b8fce0"

def clusters(text):
    """Keep existing combining accents attached to their preceding character."""
    result = []
    for ch in text:
        if result and unicodedata.category(ch).startswith("M"):
            result[-1] += ch
        else:
            result.append(ch)
    return result

def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# Unicode variants (the original input stays unchanged).
STYLE_NAMES = ("FRAKTUR", "DOUBLE-STRUCK", "MONOSPACE", "BOLD", "SCRIPT")
STYLE_EXCEPTIONS = {
    "FRAKTUR": dict(zip("CHIRZ", "ℭℌℑℜℨ")),
    "DOUBLE-STRUCK": dict(zip("CHNPQRZ", "ℂℍℕℙℚℝℤ")),
    "SCRIPT": dict(zip("BEFHILMReg o".replace(" ", ""), "ℬℰℱℋℐℒℳℛℯℊℴ")),
}

@lru_cache(maxsize=4096)
def styled_text(base, style):
    if style == 0 or not base or not base[0].isascii():
        return base
    ch = base[0]
    if not ch.isalnum():
        return base
    family = STYLE_NAMES[style - 1]
    replacement = STYLE_EXCEPTIONS.get(family, {}).get(ch)
    if replacement is None:
        if ch.isalpha():
            case = "CAPITAL" if ch.isupper() else "SMALL"
            name = f"MATHEMATICAL {family} {case} {ch.upper()}"
        else:
            digits = ("ZERO", "ONE", "TWO", "THREE", "FOUR",
                      "FIVE", "SIX", "SEVEN", "EIGHT", "NINE")
            name = f"MATHEMATICAL {family} DIGIT {digits[int(ch)]}"
        try:
            replacement = unicodedata.lookup(name)
        except KeyError:
            replacement = ch
    return replacement + base[1:]


@lru_cache(maxsize=16384)
def noise_lattice(i, j, k):
    """Stable pseudorandom value at one point in a 3-D integer lattice."""
    n = (i * 374761393 + j * 668265263 + k * 1274126177) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) / 4294967295.0) * 2 - 1

def noise3(x, y, z):
    """Smooth spatial/temporal value noise, with quintic interpolation."""
    i, j, k = math.floor(x), math.floor(y), math.floor(z)
    def fade(t):
        return t*t*t*(t*(t*6-15)+10)
    a, b, c = fade(x-i), fade(y-j), fade(z-k)
    def lerp(p, q, t):
        return p + (q-p)*t
    def layer(k0):
        return lerp(lerp(noise_lattice(i,j,k0), noise_lattice(i+1,j,k0), a),
                    lerp(noise_lattice(i,j+1,k0), noise_lattice(i+1,j+1,k0), a), b)
    return lerp(layer(k), layer(k+1), c)


class PostEffects:
    """Image-space, stackable liquid, noise, RGB and phosphor effects."""
    def __init__(self):
        self.history = None
        self.history_box = None
        self.history_size = None
        self.backgrounds = {}

    def clear(self):
        self.history = None
        self.history_box = None
        self.history_size = None

    def background(self, size):
        if size not in self.backgrounds:
            self.backgrounds = {size: Image.new("RGB", size, BG)}
        return self.backgrounds[size]

    def distort(self, image, liquid, noise, seconds, size):
        if liquid <= 0 and noise <= 0:
            return image
        a, b = liquid/100, noise/100
        bg = self.background(image.size)
        bounds = ImageChops.difference(image, bg).getbbox()
        if not bounds:
            return image
        pad = math.ceil(size*(.85*a + .65*b) + 8)
        l, t, r, d = bounds
        l, t = max(0,l-pad), max(0,t-pad)
        r, d = min(image.width,r+pad), min(image.height,d+pad)
        w,h = r-l,d-t
        if w < 2 or h < 2:
            return image
        # Liquid is a structured flow field; noise adds a less predictable,
        # smoothly evolving displacement at two spatial scales.
        step = max(8, min(22, size//2))
        scale = max(26, size*1.65)
        def mapping(x,y):
            X,Y = (x+l)/scale,(y+t)/scale
            dx = a*size*(.21*math.sin(Y*2.2 + seconds*1.7 + math.sin(X*.8-seconds*.5))
                         + .10*math.sin(X*1.6-Y*1.1-seconds*1.2))
            dy = a*size*(.28*math.sin(X*2.1-seconds*1.4 + math.sin(Y*1.3+seconds*.6))
                         + .11*math.sin(Y*2.0+X*.7+seconds*.9))
            if b:
                z = seconds*.43
                dx += b*size*(.32*noise3(X,Y,z)+.13*noise3(X*2.1+11,Y*2.1,z*1.35))
                dy += b*size*(.32*noise3(X+19,Y+7,z)+.13*noise3(X*2.1,Y*2.1+31,z*1.35))
            return x+dx,y+dy
        xs = list(range(0,w,step))+[w]
        ys = list(range(0,h,step))+[h]
        nodes = [[mapping(x,y) for x in xs] for y in ys]
        mesh = []
        for j in range(len(ys)-1):
            for i in range(len(xs)-1):
                mesh.append(((xs[i],ys[j],xs[i+1],ys[j+1]),
                             (*nodes[j][i],*nodes[j+1][i],
                              *nodes[j+1][i+1],*nodes[j][i+1])))
        region = image.crop((l,t,r,d))
        warped = region.transform((w,h), Image.Transform.MESH, mesh,
                                  resample=Image.Resampling.BILINEAR, fillcolor=BG)
        image.paste(warped,(l,t))
        return image

    def apply(self, image, liquid=0, noise=0, chromatic=0, persistence_ms=0,
              seconds=0, dt=0, size=42):
        image = self.distort(image,liquid,noise,seconds,size)
        if not chromatic and not persistence_ms:
            self.clear()
            return image
        bg = self.background(image.size)
        # Work on emitted light above the background, never on the background
        # itself. Crop to the active pixels to avoid expensive fullscreen filters.
        if self.history_size != image.size:
            self.clear()
        extent = ImageChops.difference(image,bg).getbbox()
        if extent:
            pad = math.ceil(chromatic/100 * size*.30)+3 if chromatic else 0
            l,t,r,d = extent
            box = (max(0,l-pad), max(0,t-pad),
                   min(image.width,r+pad), min(image.height,d+pad))
            emission = ImageChops.subtract(image.crop(box),bg.crop(box))
            if chromatic:
                distance = chromatic/100 * size*.30
                angle = seconds*.7
                dx,dy = distance*math.cos(angle),distance*math.sin(angle)
                def shift(channel,x,y):
                    return channel.transform(channel.size, Image.Transform.AFFINE,
                        (1,0,-x,0,1,-y), resample=Image.Resampling.BILINEAR, fillcolor=0)
                red,green,blue = emission.split()
                emission = Image.merge("RGB",(shift(red,dx,dy),green,shift(blue,-dx,-dy)))
        else:
            box,emission = None,None

        if persistence_ms and self.history is not None:
            decay = math.exp(-max(0,dt)/(persistence_ms/1000))
            lut = [int(v*decay) if v*decay >= 2 else 0 for v in range(256)]
            previous = self.history.point(lut*3) if dt > 0 else self.history
            old_box = self.history_box
            if box is None:
                box, emission = old_box,previous
            else:
                union = (min(box[0],old_box[0]), min(box[1],old_box[1]),
                         max(box[2],old_box[2]), max(box[3],old_box[3]))
                dimensions = (union[2]-union[0],union[3]-union[1])
                new_canvas = Image.new("RGB",dimensions)
                old_canvas = Image.new("RGB",dimensions)
                new_canvas.paste(emission,(box[0]-union[0],box[1]-union[1]))
                old_canvas.paste(previous,(old_box[0]-union[0],old_box[1]-union[1]))
                emission = ImageChops.lighter(new_canvas,old_canvas)
                box = union

        if persistence_ms and emission is not None:
            # Shrink the retained region as its old pixels vanish. A black
            # emission pixel is truly dark, so no perpetual ghost is possible.
            active = emission.getbbox()
            if active:
                self.history = emission.crop(active)
                self.history_box = (box[0]+active[0],box[1]+active[1],
                                    box[0]+active[2],box[1]+active[3])
                self.history_size = image.size
            else:
                self.clear()
        else:
            self.clear()

        if emission is not None:
            image.paste(ImageChops.add(bg.crop(box),emission),(box[0],box[1]))
        return image


class Glyph:
    """One persistent character; a mutation changes just one combining mark."""
    def __init__(self, base, low, high, rng):
        self.base = base
        self.display_base = base
        self.style_rank = rng.random()
        self.style_phase = rng.uniform(0, 8)
        self.rng = rng
        self.marks = []
        self.phase = rng.uniform(0, math.tau)
        self.frequency = rng.uniform(.11, .27)
        self.clock = rng.random()
        self.age = 0.0
        self.fade = 1.0
        if not base.isspace():
            for _ in range(rng.randint(low, high)):
                self.marks.append(self.new_mark())
        self.previous = self.current
        self.source_mask = None

    @property
    def current(self):
        return self.display_base + "".join(self.marks)

    def new_mark(self):
        # Spread the decoration above/below; keep strike-throughs less frequent.
        counts = [sum(mark in group for mark in self.marks) for group in GROUPS]
        weights = [1 / (1 + counts[0]), 1 / (1 + counts[1]),
                   .19 / (1 + counts[2])]
        group = self.rng.choices(GROUPS, weights=weights)[0]
        return self.rng.choice(group)

    def tick(self, dt, low, high, rate, fade_seconds, snapshot,
             morph=0, seconds=0, style_resolver=styled_text):
        if self.base.isspace():
            return
        self.age += dt * rate
        # The phase differs for each letter, so the intensity rises and falls
        # in waves instead of the entire text jumping at once.
        wave = .5 + .5 * math.sin(self.phase + self.age * self.frequency)
        target = low + round((high - low) * wave)
        self.clock += rate * dt
        # The mutation clock is independent of the visual transition clock.
        if fade_seconds <= 0:
            self.finish_fade()
        elif self.fade < 1.0:
            self.fade = min(1.0, self.fade + dt / fade_seconds)
            if self.fade >= 1.0:
                self.finish_fade()

        new_style = 0
        if morph > 0 and self.style_rank < morph/100:
            new_style = int((seconds + self.style_phase) / 1.7) % (len(STYLE_NAMES)+1)
        new_base = style_resolver(self.base, new_style)
        mutate = self.clock >= 1.0
        if not mutate and new_base == self.display_base:
            return
        if mutate:
            self.clock %= 1.0
        before = self.current
        # If a new mutation interrupts a fade, capture the exact currently
        # blended glyph. The next transition starts there, without a jump.
        source = snapshot(self) if fade_seconds > 0 else None

        self.display_base = new_base
        if mutate and len(self.marks) < target:
            self.marks.append(self.new_mark())
        elif mutate and len(self.marks) > target:
            self.marks.pop(self.rng.randrange(len(self.marks)))
        elif mutate and self.marks:
            i = self.rng.randrange(len(self.marks))
            new = self.new_mark()
            if new == self.marks[i]:
                new = self.rng.choice("".join(GROUPS).replace(new, ""))
            self.marks[i] = new
        if self.current != before:
            self.previous = before
            self.source_mask = source
            self.fade = 0.0 if fade_seconds > 0 else 1.0

    def finish_fade(self):
        self.fade = 1.0
        self.previous = self.current
        self.source_mask = None

    def enforce_bounds(self, low, high):
        """Apply changed limits immediately; steady-state mutations remain gradual."""
        if self.base.isspace():
            return
        before = self.current
        while len(self.marks) < low:
            self.marks.append(self.new_mark())
        while len(self.marks) > high:
            self.marks.pop()
        if before != self.current:
            self.finish_fade()

def load_font(size):
    windows = os.environ.get("WINDIR", r"C:\Windows")
    candidates = [
        os.path.join(windows, "Fonts", "segoeui.ttf"),
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "Arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    raise RuntimeError("No suitable TrueType font found. Install DejaVu Sans.")

class Renderer:
    """Rasterize actual Unicode clusters, cross-fading their alpha masks."""
    def __init__(self, size):
        self.size = size
        self.font = load_font(size)
        self.fonts = [self.font]
        # Math alphabets are not all present in the same typeface.
        windows = os.environ.get("WINDIR", r"C:\Windows")
        for path in ("DejaVuSans.ttf", "DejaVuSerif.ttf", "STIXGeneral.ttf",
                     "/usr/share/fonts/truetype/noto/NotoSansMath-Regular.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
                     os.path.join(windows, "Fonts", "cambria.ttc"),
                     os.path.join(windows, "Fonts", "seguisym.ttf")):
            try:
                font = ImageFont.truetype(path,size)
                if font.path not in [f.path for f in self.fonts]:
                    self.fonts.append(font)
            except OSError:
                pass
        self.missing_masks = [bytes(f.getmask("\U0010ffff")) for f in self.fonts]

    @lru_cache(maxsize=2048)
    def font_for(self, ch):
        for index, font in enumerate(self.fonts):
            if bytes(font.getmask(ch)) != self.missing_masks[index]:
                return font
        return None

    @lru_cache(maxsize=2048)
    def resolve_style(self, base, style):
        candidate = styled_text(base,style)
        return candidate if not candidate or self.font_for(candidate[0]) else base

    @lru_cache(maxsize=1024)
    def styled_advance(self, base):
        return max(self.advance(self.resolve_style(base,i))
                   for i in range(len(STYLE_NAMES)+1))

    @lru_cache(maxsize=3000)
    def mask(self, text):
        font = self.font_for(text[0]) or self.font
        left, top, right, bottom = font.getbbox(text, anchor="ls")
        im = Image.new("L", (max(1, right-left), max(1, bottom-top)))
        ImageDraw.Draw(im).text((-left, -top), text, font=font,
                                fill=255, anchor="ls")
        return im, left, top

    @lru_cache(maxsize=1024)
    def advance(self, text):
        font = self.font_for(text[0]) or self.font
        return max(1, font.getlength(text))

    def glyph_mask(self, glyph):
        """Return the exact currently visible glyph mask and its baseline offsets."""
        new, nx, ny = self.mask(glyph.current)
        if glyph.fade >= 1 or glyph.source_mask is None:
            return new, nx, ny
        old, ox, oy = glyph.source_mask
        left, top = min(ox, nx), min(oy, ny)
        right = max(ox+old.width, nx+new.width)
        bottom = max(oy+old.height, ny+new.height)
        a = Image.new("L", (right-left, bottom-top))
        b = Image.new("L", a.size)
        a.paste(old, (ox-left, oy-top))
        b.paste(new, (nx-left, ny-top))
        mixed = Image.blend(a, b, smoothstep(glyph.fade))
        return mixed, left, top

    def paint_glyph(self, image, glyph, x, baseline):
        mask, left, top = self.glyph_mask(glyph)
        image.paste(FG, (round(x)+left, baseline+top), mask)

    def warp_row(self, image, box, text_left, text_width, baseline,
                 strength, seconds):
        """Warp a composed line with one continuous, traveling deformation.

        An inverse-mapped mesh stretches the pixels themselves, including
        connecting strokes and combining marks, rather than resizing glyphs.
        """
        left, top, right, bottom = box
        w, h = right - left, bottom - top
        if w <= 1 or h <= 1 or text_width <= 1 or strength <= 0:
            return
        phase = math.tau * seconds / WARP_PERIOD
        center = baseline - top - self.size * .32
        text_start = text_left - left

        def inverse(x, y):
            u = min(1.0, max(0.0, (x - text_start) / text_width))
            wave = math.sin(math.tau * u - phase)
            # Taper horizontal displacement to zero at the ends of the line:
            # local expansion on one side is balanced by compression elsewhere.
            envelope = math.sin(math.pi * u)
            sx = x + strength * .055 * text_width * envelope * wave
            # Vertical breathing and slight baseline drift follow the same wave.
            scale = 1.0 + strength * .48 * math.cos(math.tau * u - phase + .45)
            bend = strength * self.size * .23 * math.sin(math.tau * u - phase)
            sy = center + (y - center - bend) / scale
            return sx, sy

        # Piecewise bilinear sampling approximates a smooth spatial field.
        # With narrow cells, the lines and all their marks remain continuous.
        step = max(3, min(12, round(text_width / 80)))
        mesh = []
        for x in range(0, w, step):
            x2 = min(w, x + step)
            ul = inverse(x, 0)
            ll = inverse(x, h)
            lr = inverse(x2, h)
            ur = inverse(x2, 0)
            mesh.append(((x, 0, x2, h), (*ul, *ll, *lr, *ur)))

        region = image.crop(box)
        result = region.transform((w, h), Image.Transform.MESH, mesh,
                                  resample=Image.Resampling.BILINEAR, fillcolor=BG)
        image.paste(result, (left, top))

    def render(self, glyphs, width, height, maximum, warp=0, seconds=0, morph=0):
        # Reserve generous vertical room so the unwarped baselines stay still.
        strength = max(0.0, min(1.0, warp / 100.0))
        pad = 32
        row_height = round(self.size * (2.5 + .22 * maximum) * (1 + .55 * strength))
        advance_for = self.styled_advance if morph > 0 else self.advance
        rows = [[]]
        used = 0.0
        for g in glyphs:
            if g.base == "\n":
                rows.append([])
                used = 0.0
                continue
            advance = advance_for(g.base)
            if rows[-1] and used + advance > max(1, width - 2*pad):
                rows.append([])
                used = 0.0
            rows[-1].append((g, used))
            used += advance
        total = max(height, len(rows)*row_height + pad)
        image = Image.new("RGB", (width, total), BG)
        top = max(pad//2, (total-len(rows)*row_height)//2)
        for n, row in enumerate(rows):
            if not row:
                continue
            last, lx = row[-1]
            row_width = lx + advance_for(last.base)
            start = max(pad, (width-row_width)/2)
            baseline = top + n*row_height + row_height//2 + self.size//3
            for g, x in row:
                if not g.base.isspace():
                    self.paint_glyph(image, g, start+x, baseline)
            if strength > 0:
                # Only distort the occupied line region. This is cheaper than
                # resampling the full screen, even in fullscreen mode.
                margin = max(24, self.size)
                box = (max(0, math.floor(start - margin)),
                       top + n * row_height,
                       min(width, math.ceil(start + row_width + margin)),
                       top + (n + 1) * row_height)
                self.warp_row(image, box, start, row_width, baseline,
                              strength, seconds)
        return image

class Playlist:
    """A looping list with an independently adjustable dwell time."""
    def __init__(self):
        self.lines = []
        self.index = 0
        self.running = False
        self.elapsed = 0.0

    def load(self, text):
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise ValueError("The selected file contains no non-empty lines.")
        self.lines = lines
        self.index = 0
        self.running = True
        self.elapsed = 0.0
        return self.lines[0]

    def step(self, direction=1):
        if not self.lines:
            return None
        self.index = (self.index + direction) % len(self.lines)
        self.elapsed = 0.0
        return self.lines[self.index]

    def tick(self, dt, interval):
        if not self.running or not self.lines:
            return None
        self.elapsed += max(0, dt)
        if self.elapsed >= interval:
            return self.step()
        return None


class App:
    def __init__(self, root):
        self.root = root
        root.title("Animated Zalgo")
        root.geometry("1120x820")
        root.minsize(850, 590)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background="#1a222c")
        style.configure("TLabel", background="#1a222c", foreground="#d9e5ed")
        style.configure("TButton", padding=7)

        panel = self.panel = ttk.Frame(root, padding=16)
        panel.pack(fill="x")
        ttk.Label(panel, text="Text to animate").pack(anchor="w")
        self.input = tk.Text(panel, height=2, wrap="word", font=("Segoe UI", 13),
                             bg="#10151c", fg="#e3edf2", insertbackground="white",
                             relief="flat", padx=9, pady=6, undo=True)
        self.input.pack(fill="x", pady=(5, 12))
        self.input.insert("1.0", "Reality is beginning to unravel.")
        self.input.bind("<<Modified>>", self.on_text)
        self.low = tk.IntVar(value=2)
        self.high = tk.IntVar(value=10)
        self.rate = tk.DoubleVar(value=3.0)
        self.fade_seconds = tk.DoubleVar(value=.30)
        self.warp = tk.IntVar(value=0)
        self.warp_seconds = 0.0
        self.liquid = tk.IntVar(value=0)
        self.noise = tk.IntVar(value=0)
        self.chromatic = tk.IntVar(value=0)
        self.persistence = tk.IntVar(value=0)
        self.morph = tk.IntVar(value=0)
        self.effects = PostEffects()
        self.size = tk.IntVar(value=42)
        self.rng = random.Random()
        self.glyphs = []
        self.renderer = Renderer(self.size.get())
        self.paused = False
        self.last = time.monotonic()
        self.pending = None
        self.dirty = True
        self.playlist = Playlist()
        self.interval = tk.IntVar(value=8)
        self.fullscreen = False
        self.programmatic_text = False

        controls = ttk.Frame(panel)
        controls.pack(fill="x")
        for i in range(6):
            controls.columnconfigure(i, weight=1)
        self.slider(controls, 0, "Minimum intensity", self.low, 0, MAX_MARKS, 1)
        self.slider(controls, 1, "Maximum intensity", self.high, 0, MAX_MARKS, 1)
        self.slider(controls, 2, "Rate (changes / sec)", self.rate, .2, 12, .1)
        self.slider(controls, 3, "Cross-fade (seconds)", self.fade_seconds, 0, 3, .05)
        self.slider(controls, 4, "Warp intensity (%)", self.warp, 0, 100, 1)
        self.slider(controls, 5, "Font size", self.size, 20, 72, 1)

        extra = ttk.Frame(panel)
        extra.pack(fill="x", pady=(8,0))
        for i in range(5):
            extra.columnconfigure(i, weight=1, uniform="effects")
        self.slider(extra, 0, "Liquid morph (%)", self.liquid, 0, 100, 1)
        self.slider(extra, 1, "Displacement noise (%)", self.noise, 0, 100, 1)
        self.slider(extra, 2, "RGB separation (%)", self.chromatic, 0, 100, 1)
        self.slider(extra, 3, "Phosphor trail (ms)", self.persistence, 0, 2000, 10)
        self.slider(extra, 4, "Unicode morph (%)", self.morph, 0, 100, 1)

        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=(10, 0))
        self.pause_button = ttk.Button(actions, text="Pause", command=self.toggle)
        self.pause_button.pack(side="left")
        ttk.Button(actions, text="Reseed", command=self.rebuild).pack(side="left", padx=8)
        ttk.Button(actions, text="Copy Zalgo text", command=self.copy).pack(side="left")
        ttk.Button(actions, text="Fullscreen (F11)", command=self.toggle_fullscreen).pack(side="left", padx=8)
        self.status = ttk.Label(actions, text="")
        self.status.pack(side="right")

        playlist_panel = ttk.Frame(panel)
        playlist_panel.pack(fill="x", pady=(10, 0))
        ttk.Button(playlist_panel, text="Load text file…", command=self.load_file).pack(side="left")
        self.cycle_button = ttk.Button(playlist_panel, text="Start cycle",
                                       command=self.toggle_cycle, state="disabled")
        self.cycle_button.pack(side="left", padx=(8, 0))
        self.prev_button = ttk.Button(playlist_panel, text="Previous", command=lambda: self.step_line(-1),
                                      state="disabled")
        self.prev_button.pack(side="left", padx=(8, 0))
        self.next_button = ttk.Button(playlist_panel, text="Next", command=lambda: self.step_line(1),
                                      state="disabled")
        self.next_button.pack(side="left", padx=(8, 0))
        ttk.Label(playlist_panel, text="Seconds per line:").pack(side="left", padx=(14, 4))
        timer = tk.Scale(playlist_panel, variable=self.interval, from_=1, to=120,
                         resolution=1, orient="horizontal", length=150,
                         bg="#1a222c", fg="#d9e5ed", troughcolor="#35434d",
                         activebackground="#9de8ca", highlightthickness=0, relief="flat",
                         command=self.interval_changed)
        timer.pack(side="left", fill="x", expand=True)
        self.playlist_status = ttk.Label(panel, text="No text file loaded.")
        self.playlist_status.pack(anchor="w", pady=(6, 0))

        frame = self.frame = tk.Frame(root, bg=BG)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, bg=BG, highlightthickness=0)
        scroll = self.scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.image_id = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Configure>", lambda _: self.invalidate())
        self.canvas.bind("<MouseWheel>", self.scroll)
        self.canvas.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda _: self.canvas.yview_scroll(1, "units"))
        self.input.edit_modified(False)
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.rebuild()
        self.root.after(0, self.animate)

    def slider(self, parent, col, title, var, lo, hi, step):
        box = ttk.Frame(parent, padding=(0, 0, 10, 0))
        box.grid(row=0, column=col, sticky="ew")
        ttk.Label(box, text=title).pack(anchor="w")
        tk.Scale(box, variable=var, from_=lo, to=hi, resolution=step,
                 orient="horizontal", bg="#1a222c", fg="#d9e5ed",
                 troughcolor="#35434d", activebackground="#9de8ca",
                 highlightthickness=0, relief="flat",
                 command=lambda _: self.setting(var)).pack(fill="x")

    def setting(self, var):
        if var is self.low and self.low.get() > self.high.get():
            self.high.set(self.low.get())
        elif var is self.high and self.high.get() < self.low.get():
            self.low.set(self.high.get())
        if not hasattr(self, "canvas"):
            return
        if var is self.fade_seconds and self.fade_seconds.get() <= 0:
            for g in self.glyphs:
                g.finish_fade()
        if var is self.morph:
            morph = self.morph.get()
            for g in self.glyphs:
                if morph == 0 or g.style_rank >= morph/100:
                    if g.display_base != g.base:
                        g.display_base = g.base
                        g.finish_fade()
        if var is self.persistence and self.persistence.get() == 0:
            self.effects.clear()
        if var is self.size:
            self.effects.clear()
            # Snap any in-flight transition before changing pixel scale.
            for g in self.glyphs:
                g.finish_fade()
            self.renderer.mask.cache_clear()
            self.renderer.advance.cache_clear()
            self.renderer.font_for.cache_clear()
            self.renderer.resolve_style.cache_clear()
            self.renderer.styled_advance.cache_clear()
            self.renderer = Renderer(self.size.get())
        if var is self.low or var is self.high:
            for g in self.glyphs:
                g.enforce_bounds(self.low.get(), self.high.get())
        self.invalidate()

    def invalidate(self):
        self.dirty = True

    def toggle_fullscreen(self, event=None):
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.panel.pack_forget()
            self.scrollbar.pack_forget()
            self.root.attributes("-fullscreen", True)
            self.canvas.focus_set()
        else:
            self.root.attributes("-fullscreen", False)
            self.panel.pack(fill="x", before=self.frame)
            self.scrollbar.pack(side="right", fill="y", before=self.canvas)
        self.canvas.yview_moveto(0)
        self.invalidate()
        return "break"

    def exit_fullscreen(self, event=None):
        if self.fullscreen:
            return self.toggle_fullscreen()

    def load_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Load text playlist",
                                          filetypes=[("Text files", "*.txt"), ("All files", "*")])
        if not path:
            self.last = time.monotonic()
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            first = self.playlist.load(text)
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("Cannot load playlist", str(exc), parent=self.root)
            self.last = time.monotonic()
            return
        self.playlist_name = Path(path).name
        for button in (self.cycle_button, self.prev_button, self.next_button):
            button.configure(state="normal")
        self.show_line(first)
        self.update_playlist_status()
        self.last = time.monotonic()

    def show_line(self, line):
        if line is None:
            return
        self.programmatic_text = True
        try:
            self.input.delete("1.0", "end")
            self.input.insert("1.0", line)
            self.input.edit_modified(False)
            self.rebuild()
            self.canvas.yview_moveto(0)
        finally:
            self.programmatic_text = False

    def update_playlist_status(self):
        if not self.playlist.lines:
            return
        self.cycle_button.configure(text="Stop cycle" if self.playlist.running else "Start cycle")
        mode = "Cycling" if self.playlist.running else "Stopped"
        self.playlist_status.configure(
            text=f"{self.playlist_name}  •  Line {self.playlist.index + 1} / {len(self.playlist.lines)}  •  {mode}")

    def toggle_cycle(self):
        if not self.playlist.lines:
            return
        self.playlist.running = not self.playlist.running
        self.playlist.elapsed = 0
        if self.playlist.running:
            self.show_line(self.playlist.lines[self.playlist.index])
        self.last = time.monotonic()
        self.update_playlist_status()

    def step_line(self, direction):
        self.show_line(self.playlist.step(direction))
        self.last = time.monotonic()
        self.update_playlist_status()

    def interval_changed(self, _):
        self.playlist.elapsed = 0.0
        self.last = time.monotonic()

    def on_text(self, _):
        if not self.input.edit_modified():
            return
        self.input.edit_modified(False)
        if self.programmatic_text:
            return
        if self.playlist.running:
            self.playlist.running = False
            self.playlist.elapsed = 0
            self.update_playlist_status()
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(170, self.rebuild)

    def rebuild(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.pending = None
        text = self.input.get("1.0", "end-1c")
        self.glyphs = [Glyph(ch, self.low.get(), self.high.get(), self.rng)
                       for ch in clusters(text)]
        self.invalidate()

    def toggle(self):
        self.paused = not self.paused
        self.pause_button.configure(text="Resume" if self.paused else "Pause")
        self.last = time.monotonic()

    def copy(self):
        if self.pending is not None:
            self.rebuild()
        text = "".join(g.current for g in self.glyphs)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status.configure(text="Copied current frame")
        self.root.after(1800, lambda: self.status.configure(text=""))

    def scroll(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def animate(self):
        now = time.monotonic()
        elapsed = max(0, now-self.last)
        dt = min(.1, elapsed)
        self.last = now
        if not self.paused:
            self.warp_seconds += dt
            line = self.playlist.tick(elapsed, self.interval.get())
            if line is not None:
                self.show_line(line)
                self.update_playlist_status()
            low, high = self.low.get(), self.high.get()
            rate, fade = self.rate.get(), self.fade_seconds.get()
            morph = self.morph.get()
            for g in self.glyphs:
                g.tick(dt, low, high, rate, fade, self.renderer.glyph_mask,
                       morph,self.warp_seconds,self.renderer.resolve_style)
            self.dirty = True
        if self.dirty:
            width = max(1, self.canvas.winfo_width())
            height = max(1, self.canvas.winfo_height())
            img = self.renderer.render(self.glyphs, width, height, self.high.get(),
                                       self.warp.get(), self.warp_seconds, self.morph.get())
            img = self.effects.apply(img, self.liquid.get(), self.noise.get(),
                                     self.chromatic.get(), self.persistence.get(),
                                     self.warp_seconds, 0 if self.paused else dt,
                                     self.size.get())
            self.photo = ImageTk.PhotoImage(img)
            self.canvas.itemconfigure(self.image_id, image=self.photo)
            self.canvas.configure(scrollregion=(0, 0, img.width, img.height))
            self.dirty = False
        delay = max(1, round(1000/FPS - 1000*(time.monotonic()-now)))
        self.root.after(delay, self.animate)

def main():
    root = tk.Tk()
    App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
