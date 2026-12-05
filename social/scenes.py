"""Scenes for the daily cosmos.cool screen recordings (screen.py).

A scene is a short script of real use of the site: taps on its buttons, typing in
its search box, and camera flights through its own shot engine, with the
interface left on screen so viewers see the actual app.

Step forms (times in seconds from the start of the clip):
  ("tap",   at, "#selector")                  tap marker, then a real click 0.12 s later
  ("type",  at, "#selector", "text", cps)     tap marker, focus, then the text typed out
  ("fly",   at, "object id", show_info, d)    the site's own fly-to (and info card)
  ("shot",  at, [keyframes], hud, orbits)     a camera flight; hud keeps the UI on screen
  ("tween", at, until, "code using u")        code run every frame, u eased 0 -> 1
  ("js",    at, "code")                       anything else, run in the page
  ("mark",  at, "#selector" | (x, y))         tap marker only

Shot keyframes use the site's own format: t (s), o (object id), d (metres from it),
y (yaw), p (pitch), fov, roll, blur. Extras: o '@iss' / '@hubble' are the live
satellites; d '@wall' is the cosmic microwave background; behind: 'id' turns the
camera so that object sits behind the target; toward: 'id' with past: metres puts
the camera beyond that object looking back at the target (dy/dp nudge either).
"""

FLY = "COSMOS.flyTo(COSMOS.W.byId.get('{id}'), {d})"
FLY_EARTH = FLY.format(id="earth", d="2.4e7")


def search_and_fly(word, at=0.6, cps=8):
    """Tap search, type, tap the first result: the site flies there and opens its card."""
    t_tap = at + 0.35 + len(word) / cps + 0.45
    return [("type", at, "#search", word, cps), ("tap", t_tap, "#results .res")], t_tap


def S(**kw):
    kw.setdefault("setup", FLY_EARTH)
    kw.setdefault("preroll", 60)
    return kw


def flight(word, keys, dur, hook, music="music/score1.mp3", moff=40, dpr=2.4, ladder=False, orbits=False,
           minimise_after=2.9, **extra):
    """Search for something, fly there, glance at its card, minimise it, then film it."""
    steps, t_tap = search_and_fly(word)
    t_min = t_tap + minimise_after
    steps += [("tap", t_min, "#infomin"), ("shot", t_min + 0.6, keys, True, orbits)]
    return S(hook=hook, dur=dur, music=music, music_offset=moff, dpr=dpr, ladder=ladder, steps=steps, **extra)


SCENES = {
    # 1 · the zoom-out: Earth to the cosmic microwave background, with the scale gauge
    "earth-to-edge": S(
        hook="From Earth to the edge of the universe", dur=30, music="music/score2.mp3", music_offset=30,
        dpr=2.2, ladder=True,
        steps=[("shot", 0.0, [
            {"t": 0,  "o": "earth", "d": 1.9e7,  "y": 1.55, "p": 0.18, "fov": 42},
            {"t": 3,  "o": "earth", "d": 6.0e7,  "y": 1.75, "p": 0.24, "fov": 44},
            {"t": 6,  "o": "earth", "d": 9.0e8,  "y": 2.10, "p": 0.30, "fov": 46},
            {"t": 9,  "o": "sun",   "d": 1.6e12, "y": 2.70, "p": 0.45, "fov": 52},
            {"t": 12, "o": "sun",   "d": 3.0e14, "y": 3.40, "p": 0.55, "fov": 54},
            {"t": 15, "o": "sun",   "d": 4.6e17, "y": 4.20, "p": 0.40, "fov": 52},
            {"t": 18, "o": "sun",   "d": 1.4e21, "y": 5.00, "p": 0.62, "fov": 56},
            {"t": 21, "o": "sun",   "d": 6.2e22, "y": 5.60, "p": 0.36, "fov": 52},
            {"t": 24, "o": "sun",   "d": 9.0e24, "y": 6.20, "p": 0.20, "fov": 52},
            {"t": 27.6, "o": "sun", "d": "@wall", "y": 6.70, "p": 0.08, "fov": 48},
            {"t": 32, "o": "sun",   "d": "@wall", "y": 6.90, "p": 0.06, "fov": 48},
        ], True, True)]),

    # 2 · search, fly, orbit the rings
    "saturn-search": flight("Saturn", [
        {"t": 0,  "o": "saturn", "d": 7.5e8, "lit": 1, "dy": 0.55, "dp": 0.30, "fov": 40},
        {"t": 6,  "o": "saturn", "d": 5.2e8, "lit": 1, "dy": 0.85, "dp": 0.18, "fov": 38, "roll": 0.6},
        {"t": 12, "o": "saturn", "d": 4.8e8, "lit": 1, "dy": 1.10, "dp": 0.07, "fov": 38, "roll": 0.9},
        {"t": 18, "o": "saturn", "d": 6.5e8, "lit": 1, "dy": 1.35, "dp": -0.10, "fov": 40, "roll": 0.2},
    ], 26, "Type any planet. Fly there.", moff=48),

    # 3 · the real ISS model, where the station is right now (angles from the site's own Long Shot)
    "iss-live": flight("ISS", [
        {"t": 0,  "o": "@iss", "d": 95,    "y": 1.15, "p": 0.06, "fov": 34, "roll": -1.4},
        {"t": 8,  "o": "@iss", "d": 70,    "y": 1.28, "p": 0.10, "fov": 34, "roll": -1.2},
        {"t": 14, "o": "@iss", "d": 1.1e3, "y": 1.34, "p": 0.16, "fov": 38, "roll": -1.0},
        {"t": 20, "o": "earth", "d": 2.6e7, "y": 1.62, "p": 0.24, "fov": 44, "roll": -0.6},
    ], 27, "The space station, where it is right now", moff=12),

    # 4 · Hubble in orbit
    "hubble-live": flight("Hubble Space", [
        {"t": 0,  "o": "@hubble", "d": 45,    "y": 0.30, "p": 0.20, "fov": 38},
        {"t": 7,  "o": "@hubble", "d": 22,    "y": 1.10, "p": 0.06, "fov": 36, "roll": 0.7},
        {"t": 13, "o": "@hubble", "d": 60,    "y": 1.90, "p": 0.28, "fov": 40},
        {"t": 19, "o": "@hubble", "d": 3.0e5, "y": 2.40, "p": 0.45, "fov": 44},
    ], 27, "Hubble, in orbit right now", music="music/score2.mp3", moff=70),

    # 5 · the black hole at the centre of the galaxy
    "black-hole": flight("Sagittarius A", [
        {"t": 0,  "o": "bh:sgra", "d": 3.0e12, "y": 0.00, "p": 0.30, "fov": 48},
        {"t": 6,  "o": "bh:sgra", "d": 6.0e11, "y": 0.80, "p": 0.18, "fov": 46},
        {"t": 12, "o": "bh:sgra", "d": 1.6e11, "y": 1.60, "p": 0.07, "fov": 44, "roll": 1.2, "blur": 0.002},
        {"t": 16, "o": "bh:sgra", "d": 1.3e11, "y": 2.10, "p": 0.05, "fov": 44, "roll": 1.4},
        {"t": 21, "o": "bh:sgra", "d": 7.0e11, "y": 2.60, "p": 0.16, "fov": 46, "roll": 0.6},
    ], 27, "Fly past the black hole at the centre of our galaxy", music="music/score2.mp3", moff=110, dpr=1.6),

    # 6 · Andromeda
    "andromeda": flight("Andromeda Gal", [
        {"t": 0,  "o": "gal:Andromeda Galaxy (M31)", "d": 4.0e21, "y": 0.20, "p": 0.50, "fov": 48},
        {"t": 8,  "o": "gal:Andromeda Galaxy (M31)", "d": 2.2e21, "y": 0.90, "p": 0.30, "fov": 46},
        {"t": 14, "o": "gal:Andromeda Galaxy (M31)", "d": 1.6e21, "y": 1.50, "p": 0.15, "fov": 44, "roll": 0.5},
        {"t": 20, "o": "gal:Andromeda Galaxy (M31)", "d": 3.0e21, "y": 2.00, "p": 0.35, "fov": 46},
    ], 27, "Andromeda is coming towards us", music="music/score2.mp3", moff=150, ladder=True),

    # 7 · the telescope viewer: open the gallery, pick the Pillars, let it guide the zoom
    "pillars-zoom": S(
        hook="Zoom into the real Pillars of Creation", dur=30, music="music/score1.mp3", music_offset=90,
        steps=[("tap", 0.9, "#btnDeep"),
               ("tap", 2.6, '.dgcard[data-id="weic2216b"]'),
               ("tap", 6.4, "#dvpoichips .play")]),

    # 8 · tonight's sky over Los Angeles, panning across the constellations
    "tonight-sky": S(
        hook="Tonight's real sky, live in your browser", dur=26, music="music/score1.mp3", music_offset=130,
        setup="COSMOS.setObserver(34.1184, -118.3004, 'Griffith Observatory, Los Angeles');" + FLY_EARTH,
        steps=[("tap", 0.8, "#btnSky"),
               ("js", 1.1, "(()=>{const W=COSMOS.W,n=new Date();W.time=Date.UTC(n.getUTCFullYear(),n.getUTCMonth(),"
                           "n.getUTCDate()+(n.getUTCHours()>=5?1:0),4,30);W.showConstellations=true;W.alt=0.30;W.az=1.25;"
                           "W.skyFov=70;W.rate=120;W.playing=true;})()"),
               ("tween", 1.4, 23.0, "const W=COSMOS.W; W.az=1.25+u*1.9; W.alt=0.30+Math.sin(u*Math.PI)*0.22; W.skyFov=70-u*22;")]),

    # 9 · Jupiter
    "jupiter-moons": flight("Jupiter", [
        {"t": 0,  "o": "jupiter", "d": 6.0e8, "lit": 1, "dy": 0.45, "dp": 0.22, "fov": 40},
        {"t": 7,  "o": "jupiter", "d": 3.8e8, "lit": 1, "dy": 0.70, "dp": 0.12, "fov": 38, "roll": 0.5},
        {"t": 14, "o": "jupiter", "d": 3.2e8, "lit": 1, "dy": 0.95, "dp": 0.05, "fov": 38, "roll": 0.8},
        {"t": 20, "o": "jupiter", "d": 4.8e8, "lit": 1, "dy": 1.25, "dp": 0.14, "fov": 40},
    ], 27, "1,300 Earths would fit inside Jupiter", moff=20),

    # 10 · close to the Sun
    "sun-close": flight("Sun", [
        {"t": 0,  "o": "sun", "d": 1.2e10, "y": 0.00, "p": 0.20, "fov": 44},
        {"t": 8,  "o": "sun", "d": 7.0e9,  "y": 0.60, "p": 0.10, "fov": 42, "roll": 0.4},
        {"t": 14, "o": "sun", "d": 5.6e9,  "y": 1.10, "p": 0.05, "fov": 40},
        {"t": 19, "o": "sun", "d": 9.0e9,  "y": 1.50, "p": 0.15, "fov": 44},
    ], 26, "Closer to the Sun than any spacecraft", music="music/score2.mp3", moff=55),

    # 11 · Voyager 1, then pull back until the Sun is a star
    "voyager": flight("Voyager 1", [
        {"t": 0,  "o": "craft:Voyager 1", "d": 25,     "y": 0.50, "p": 0.20, "fov": 40},
        {"t": 6,  "o": "craft:Voyager 1", "d": 14,     "y": 1.20, "p": 0.10, "fov": 38, "roll": -0.5},
        {"t": 11, "o": "craft:Voyager 1", "d": 30,     "behind": "sun", "dy": 0.25, "dp": 0.10, "fov": 40},
        {"t": 17, "o": "craft:Voyager 1", "d": 80,     "behind": "sun", "dy": 0.12, "dp": 0.06, "fov": 34},
        {"t": 22, "o": "craft:Voyager 1", "d": 160,    "behind": "sun", "dy": 0.06, "dp": 0.03, "fov": 30},
    ], 28, "The farthest thing humans ever built", music="music/score2.mp3", moff=180, ladder=True, orbits=True,
        minimise_after=3.4),

    # 12 · Earthrise: from just past the Moon, Earth climbs over the lunar horizon
    "earthrise": S(
        hook="Watch Earth rise over the Moon", dur=24, music="music/score1.mp3", music_offset=160,
        setup=FLY.format(id="moon", d="6e6"),
        steps=[("js", 0.0, "COSMOS.W.rate=1"),
               ("shot", 0.0, [
            {"t": 0,  "o": "earth", "toward": "moon", "past": 3.0e6, "dp": 0.0044, "fov": 18},
            {"t": 12, "o": "earth", "toward": "moon", "past": 3.0e6, "dp": 0.0049, "fov": 17},
            {"t": 24, "o": "earth", "toward": "moon", "past": 3.0e6, "dp": 0.0054, "fov": 16},
        ], True),
               ("js", 0.05, "COSMOS.W.rate=1")]),

    # 13 · falling outward through the deep field, the clock running back to the Big Bang
    "deep-dive": S(
        hook="Fall outward through 13.8 billion years", dur=28, music="music/score2.mp3", music_offset=210,
        dpr=2.0, ladder=True,
        steps=[("js", 0.4, "COSMOS.DIVE.dur=24; COSMOS.startDive()")]),

    # 14 · the history-of-everything timeline
    "time-journey": S(
        hook="Watch the universe being born", dur=26, music="music/score2.mp3", music_offset=5,
        steps=[("tap", 0.8, "#btnExplore"),
               ("tap", 2.3, '.xpcard[data-xp="time"]'),
               ("tap", 6.0, "#epnext"), ("tap", 9.5, "#epnext"), ("tap", 13.0, "#epnext"),
               ("tap", 16.5, "#epnext"), ("tap", 20.0, "#epnext")]),

    # 15 · Mars
    "mars": flight("Mars", [
        {"t": 0,  "o": "mars", "d": 2.2e7, "y": 0.40, "p": 0.30, "fov": 40},
        {"t": 8,  "o": "mars", "d": 1.2e7, "y": 1.10, "p": 0.12, "fov": 38, "roll": 0.5},
        {"t": 14, "o": "mars", "d": 9.0e6, "y": 1.80, "p": 0.05, "fov": 38},
        {"t": 20, "o": "mars", "d": 1.8e7, "y": 2.30, "p": 0.20, "fov": 40},
    ], 26, "Mars, close enough to see the canyons", moff=100),

    # 16 · Pluto's heart
    "pluto": flight("Pluto", [
        {"t": 0,  "o": "pluto", "d": 9.0e6, "lit": 1, "dy": 0.40, "dp": 0.22, "fov": 40},
        {"t": 8,  "o": "pluto", "d": 5.0e6, "lit": 1, "dy": 0.20, "dp": 0.12, "fov": 38, "roll": -0.4},
        {"t": 14, "o": "pluto", "d": 4.0e6, "lit": 1, "dy": 0.00, "dp": 0.05, "fov": 36},
        {"t": 20, "o": "pluto", "d": 8.0e6, "lit": 1, "dy": -0.30, "dp": 0.18, "fov": 40},
    ], 26, "Pluto has a heart made of ice", music="music/score1.mp3", moff=200),
}


def get(name):
    if name not in SCENES:
        raise SystemExit(f"no scene called {name!r}; have: {', '.join(SCENES)}")
    return SCENES[name]


def expand(sc):
    """Friendly steps -> the action list screen.py plays."""
    out = []
    for st in sc["steps"]:
        kind, at = st[0], float(st[1])
        if kind == "tap":
            out += [{"kind": "tapmark", "at": at, "sel": st[2]}, {"kind": "tap", "at": at + 0.12, "sel": st[2]}]
        elif kind == "mark":
            xy = st[2]
            out.append({"kind": "tapmark", "at": at, "sel": None if isinstance(xy, tuple) else xy,
                        "xy": list(xy) if isinstance(xy, tuple) else None})
        elif kind == "type":
            sel, text = st[2], st[3]
            cps = st[4] if len(st) > 4 else 8
            out += [{"kind": "tapmark", "at": at, "sel": sel}, {"kind": "focus", "at": at + 0.12, "sel": sel}]
            for i in range(1, len(text) + 1):
                out.append({"kind": "typed", "at": at + 0.35 + i / cps, "sel": sel, "text": text[:i]})
        elif kind == "fly":
            out.append({"kind": "fly", "at": at, "id": st[2], "info": bool(st[3]) if len(st) > 3 else False,
                        "d": st[4] if len(st) > 4 else None})
        elif kind == "shot":
            out.append({"kind": "shot", "at": at, "keys": st[2], "hud": bool(st[3]) if len(st) > 3 else False,
                        "orbits": bool(st[4]) if len(st) > 4 else False})
        elif kind == "tween":
            out.append({"kind": "tween", "at": at, "until": float(st[2]), "code": st[3]})
        elif kind == "js":
            out.append({"kind": "js", "at": at, "code": st[2]})
        else:
            raise SystemExit(f"unknown step {kind}")
    return out
