"""Static campus layout: buildings -> study areas.

The map page (frontend-samples/student.html) lists the same building ids in its
PLACES table to place each building's tag on the map. `base` is the typical peak-hour fill ratio used
only to generate realistic synthetic history for areas without a camera.
`capacity` sizes that synthetic history; the student page shows a busyness
score instead, since real rooms don't have a fixed number of seats.

An area with "kind": "test" is a real camera's demo area: it gets no
synthetic data, shows "Camera offline" until app.py publishes to it, and its
capacity is the head count treated as "busy" until it has history of its own.
"""

CAMPUS = [
    {"id": "ssc", "name": "Social Science Centre", "areas": [
        {"id": "s0", "name": "Basement", "floor": "", "capacity": 60, "base": .5},
        {"id": "s1", "name": "Floor 1", "floor": "", "capacity": 110, "base": .78},
        {"id": "s2", "name": "Floor 2", "floor": "", "capacity": 70, "base": .55},
    ]},
    {"id": "taylor", "name": "Taylor Library", "areas": [
        {"id": "t1", "name": "Whole library", "floor": "", "capacity": 140, "base": .6},
    ]},
    {"id": "pab", "name": "Physics and Astronomy Building (PAB)", "areas": [
        {"id": "p1", "name": "Whole building", "floor": "", "capacity": 70, "base": .5},
    ]},
    {"id": "ncb", "name": "North Campus Building", "areas": [
        {"id": "n1", "name": "Whole building", "floor": "", "capacity": 80, "base": .45},
    ]},
    {"id": "uc", "name": "University College", "areas": [
        {"id": "c1", "name": "Floor 1", "floor": "", "capacity": 70, "base": .6},
        {"id": "c2", "name": "Floor 2", "floor": "", "capacity": 50, "base": .5},
        {"id": "c3", "name": "Floor 3", "floor": "", "capacity": 40, "base": .4},
        {"id": "c4", "name": "Floor 4", "floor": "", "capacity": 30, "base": .3},
    ]},
    {"id": "ucc", "name": "UCC", "areas": [
        {"id": "u1", "name": "Floor 1", "floor": "", "capacity": 150, "base": .7},
        {"id": "u2", "name": "Floor 2", "floor": "", "capacity": 60, "base": .35},
    ]},
    {"id": "weldon", "name": "Weldon Library", "areas": [
        {"id": "w1", "name": "Floor 1", "floor": "", "capacity": 120, "base": .82},
        {"id": "wm", "name": "Mezzanine", "floor": "", "capacity": 50, "base": .65},
        {"id": "w2", "name": "Floor 2", "floor": "", "capacity": 90, "base": .9},
        {"id": "w3", "name": "Floor 3", "floor": "", "capacity": 80, "base": .58},
        {"id": "w4", "name": "Floor 4", "floor": "", "capacity": 110, "base": .46},
    ]},
    {"id": "entre", "name": "Entrepreneurship Building", "areas": [
        {"id": "en", "name": "Whole building", "floor": "", "capacity": 60, "base": .45},
    ]},
    {"id": "somerville", "name": "Somerville House", "areas": [
        {"id": "h1", "name": "Whole building", "floor": "", "capacity": 60, "base": .5},
    ]},
    {"id": "thames", "name": "Thames Hall", "areas": [
        {"id": "th", "name": "Whole building", "floor": "", "capacity": 50, "base": .35},
    ]},
    {"id": "music", "name": "Music Library", "areas": [
        {"id": "m1", "name": "Floor 1", "floor": "", "capacity": 50, "base": .14},
    ]},
    {"id": "fims", "name": "FIMS/Nursing Building", "areas": [
        {"id": "f1", "name": "Whole building", "floor": "", "capacity": 80, "base": .55},
    ]},
    {"id": "hsb", "name": "Health Sciences Building (HSB)", "areas": [
        {"id": "hs1", "name": "Whole building", "floor": "", "capacity": 90, "base": .6},
    ]},
    {"id": "law", "name": "Law Library", "areas": [
        {"id": "l1", "name": "Whole library", "floor": "", "capacity": 120, "base": .25},
    ]},
    {"id": "seb", "name": "Spencer Engineering Building (SEB)", "areas": [
        {"id": "e1", "name": "Whole building", "floor": "", "capacity": 90, "base": .6},
    ]},
    {"id": "aceb", "name": "Amit Chakma Engineering Building (ACEB)", "areas": [
        {"id": "a1", "name": "Floor 1", "floor": "", "capacity": 80, "base": .7},
        {"id": "a2", "name": "Floor 2", "floor": "", "capacity": 60, "base": .55},
        {"id": "a3", "name": "Floor 3", "floor": "", "capacity": 50, "base": .45},
        {"id": "a4", "name": "Floor 4", "floor": "", "capacity": 40, "base": .35},
    ]},
    {"id": "test", "name": "Test camera", "areas": [
        {"id": "test", "name": "Demo 1", "floor": "", "capacity": 8, "base": 0, "kind": "test"},
        {"id": "test2", "name": "Demo 2", "floor": "", "capacity": 14, "base": 0, "kind": "test"},
    ]},
]

def is_test(area: dict) -> bool:
    return area.get("kind") == "test"


def all_areas():
    for b in CAMPUS:
        for a in b["areas"]:
            yield b, a
