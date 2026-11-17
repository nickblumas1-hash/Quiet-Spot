"""Static campus layout: buildings -> study areas.

Mirrors the CAMPUS list in frontend-samples/index.html so the frontend can
merge API data by area id. `base` is the typical peak-hour fill ratio used
only to generate realistic synthetic history for areas without a camera.
`capacity` sizes that synthetic history; the student page shows a busyness
score instead, since real rooms don't have a fixed number of seats.

An area with "kind": "test" is a real camera's demo area: it gets no
synthetic data, shows "Camera offline" until app.py publishes to it, and its
capacity is the head count treated as "busy" until it has history of its own.
"""

CAMPUS = [
    {"id": "ssc", "name": "Social Science Centre", "areas": [
        {"id": "s1", "name": "Main floor seating", "floor": "1", "capacity": 110, "base": .78},
        {"id": "s2", "name": "Study tables", "floor": "2", "capacity": 70, "base": .55},
    ]},
    {"id": "weldon", "name": "Weldon Library", "areas": [
        {"id": "w1", "name": "Main floor lounge", "floor": "1", "capacity": 120, "base": .82},
        {"id": "w2", "name": "Group study tables", "floor": "2", "capacity": 90, "base": .9},
        {"id": "w3", "name": "Quiet carrels", "floor": "3", "capacity": 80, "base": .58},
        {"id": "w4", "name": "Silent study", "floor": "4", "capacity": 110, "base": .46},
    ]},
    {"id": "taylor", "name": "Taylor Library", "areas": [
        {"id": "t1", "name": "Main hall", "floor": "1", "capacity": 100, "base": .52},
        {"id": "t2", "name": "Bookable study rooms", "floor": "2", "capacity": 40, "base": .75},
    ]},
    {"id": "ucc", "name": "UCC", "areas": [
        {"id": "u1", "name": "Atrium seating", "floor": "1", "capacity": 150, "base": .7},
        {"id": "u2", "name": "Second floor lounge", "floor": "2", "capacity": 60, "base": .35},
    ]},
    {"id": "law", "name": "Law Library", "areas": [
        {"id": "l1", "name": "Reading room", "floor": "2", "capacity": 90, "base": .22},
        {"id": "l2", "name": "Carrels", "floor": "3", "capacity": 40, "base": .3},
    ]},
    {"id": "music", "name": "Music Library", "areas": [
        {"id": "m1", "name": "Study tables", "floor": "2", "capacity": 50, "base": .14},
    ]},
    {"id": "test", "name": "Test camera", "areas": [
        {"id": "test", "name": "Demo room", "floor": "", "capacity": 8, "base": 0, "kind": "test"},
    ]},
]


def is_test(area: dict) -> bool:
    return area.get("kind") == "test"


def all_areas():
    for b in CAMPUS:
        for a in b["areas"]:
            yield b, a
