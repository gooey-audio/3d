"""Generate the synthetic render-environment examples in a chosen directory."""

import argparse
import json
import math
import random
import struct
from pathlib import Path


class Assembly:
    def __init__(self, output):
        self.output = output
        self.materials = []
        self.parts = []
        self.assets = []
        self.instances = []

    def mesh(self, name, triangles, finish, *, group="environment"):
        filename = name + ".stl"
        with (self.output / filename).open("wb") as stl:
            stl.write(bytes(80))
            stl.write(struct.pack("<I", len(triangles)))
            for triangle in triangles:
                coords = [coordinate for point in triangle for coordinate in point]
                stl.write(struct.pack("<12fH", 0, 0, 0, *coords, 0))
        self.materials.append({"id": name, **finish})
        self.parts.append({"id": name, "material": name})
        self.assets.append({"id": name, "src": filename})
        self.instances.append(
            {"id": name, "part": name, "asset": name, "groups": [group]}
        )

    def write(self, name, stage):
        write_json(
            self.output / (name + "-assembly.json"),
            {
                "name": name,
                "up": "y",
                "materials": self.materials + stage.materials,
                "parts": self.parts + stage.parts,
                "assets": self.assets + stage.assets,
                "instances": self.instances + stage.instances,
            },
        )


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_scene(output, name, **settings):
    write_json(
        output / (name + ".json"),
        {
            "schema": "gooey-render/v1",
            "manifest": name + "-assembly.json",
            "width": 1120,
            "aspect": 1.3,
            "spp": 512,
            **settings,
        },
    )


def join_ring(faces, a, b):
    for i in range(len(a)):
        k = (i + 1) % len(a)
        faces.extend([(a[i], a[k], b[k]), (a[i], b[k], b[i])])


SPHERE_RADIUS = 165


def solid(rings, bottom, top):
    faces = []
    for a, b in zip(rings, rings[1:]):
        join_ring(faces, a, b)
    first, last = rings[0], rings[-1]
    for i in range(len(first)):
        k = (i + 1) % len(first)
        faces.extend([(bottom, first[k], first[i]), (top, last[i], last[k])])
    return faces


def horizontal_ring(x, y, z, radius, sides, depth_scale=1):
    return [
        (
            x + radius * math.cos(math.tau * i / sides),
            y,
            z - radius * depth_scale * math.sin(math.tau * i / sides),
        )
        for i in range(sides)
    ]


def build_sphere(assembly):
    radius = SPHERE_RADIUS
    rings = []
    for i in range(1, 48):
        latitude = math.pi * (i / 48 - 0.5)
        y = radius * (1 + math.sin(latitude))
        rings.append(horizontal_ring(0, y, 0, radius * math.cos(latitude), 96))
    assembly.mesh(
        "sphere",
        solid(rings, (0, 0, 0), (0, 2 * radius, 0)),
        {"color": "#cc2627", "roughness": 0.37},
        group="subject",
    )


def meadow_height(x, z):
    fade = min(1, max(0, (math.hypot(x, z) - 185) / 850))
    return (
        fade
        * (
            39 * math.sin(x / 1200 + z / 1800)
            + 26 * math.sin(x / 750 - z / 900)
            + 16 * math.cos(z / 450 + x / 580)
        )
        - 0.5
    )


def shrub(rng, x, z, radius, height):
    y = meadow_height(x, z)
    rings = []
    for step in range(1, 8):
        latitude = math.pi * (step / 8 - 0.5)
        ring_radius = radius * math.cos(latitude)
        ring_y = y + height * (1 + math.sin(latitude)) / 2
        ring = horizontal_ring(x, ring_y, z, ring_radius, 16, depth_scale=0.75)
        for i, (px, py, pz) in enumerate(ring):
            jitter = rng.uniform(0.81, 1.16)
            ring[i] = (x + (px - x) * jitter, py, z + (pz - z) * jitter)
        rings.append(ring)
    return solid(rings, (x, y, z), (x, y + height, z))


def terrain_mesh(height):
    step = 90
    grid = [
        [(i * step, height(i * step, j * step), j * step) for j in range(-85, 31)]
        for i in range(-44, 45)
    ]
    faces = []
    for left, right in zip(grid, grid[1:]):
        for (a, b), (d, c) in zip(zip(left, left[1:]), zip(right, right[1:])):
            faces.extend([(a, b, c), (a, c, d)])
    return faces


def build_meadow(assembly):
    rng = random.Random(8637)
    assembly.mesh(
        "meadow-ground",
        terrain_mesh(meadow_height),
        {"color": "#56673c", "roughness": 0.98},
    )
    grass = [[] for _ in range(6)]
    for i in range(42000):
        if i < 35500:
            x, z = rng.uniform(-1780, 1780), rng.uniform(-2500, 1270)
        else:
            x, z = rng.uniform(-3900, 3900), rng.uniform(-6700, -2500)
        if math.hypot(x, z) < 75:
            continue
        y = meadow_height(x, z) - 1.2
        height = rng.uniform(13, 68) * (0.78 + 0.25 * math.sin(x / 190 + z / 240))
        width = rng.uniform(1.8, 6.0)
        a = rng.uniform(0, math.tau)
        u, v = math.cos(a) * width, math.sin(a) * width
        dx, dz = -math.sin(a) * height * 0.53, math.cos(a) * height * 0.53
        b = (x - u, y, z - v)
        c = (x + u, y, z + v)
        d = (x - u * 0.58 + dx * 0.32, y + height * 0.61, z - v * 0.58 + dz * 0.32)
        e = (x + u * 0.58 + dx * 0.32, y + height * 0.61, z + v * 0.58 + dz * 0.32)
        tip = (x + dx, y + height, z + dz)
        grass[rng.randrange(6)].extend([(b, c, e), (b, e, d), (d, e, tip)])
    for i, (triangles, color) in enumerate(
        zip(grass, ["#557934", "#668541", "#788c49", "#889352", "#566f3c", "#9a9f61"])
    ):
        assembly.mesh(
            "grass-%d" % i,
            triangles,
            {"color": color, "roughness": 0.92},
        )

    # A lightly uneven boundary of low shrubs sits beyond the grass.
    for i, shade in enumerate(["#3e5635", "#4d6039", "#5b6d42"]):
        hedge = []
        for j in range(24):
            x = -3700 + 305 * j + rng.uniform(-145, 145)
            z = rng.uniform(-4820, -3480)
            hedge.extend(shrub(rng, x, z, rng.uniform(170, 420), rng.uniform(270, 710)))
        assembly.mesh(
            "hedge-%d" % i,
            hedge,
            {"color": shade, "roughness": 0.96},
        )


def dunes_height(x, z):
    distance = max(0, -z - 160)
    ridge = 1 + math.cos((z + 0.32 * x) / 235 + 0.6 * math.sin(x / 700))
    dune = min(295, distance * 0.16) * ridge
    ripple = min(1, math.hypot(x, z) / 410) * 6 * math.sin(z / 40 + x / 140)
    return dune + ripple - 0.3


def build_dunes(assembly):
    assembly.mesh(
        "dune-sand",
        terrain_mesh(dunes_height),
        {"color": "#cfaa79", "roughness": 0.96},
    )

    rng = random.Random(367)
    for number, (x, z, radius) in enumerate(
        [
            (-450, -240, 84),
            (-510, -285, 43),
            (385, -475, 65),
            (415, -430, 36),
            (-690, -1020, 135),
            (965, -1310, 218),
            (1125, -1350, 94),
        ]
    ):
        y = dunes_height(x, z)
        height = radius * rng.uniform(0.48, 0.81)
        ring = horizontal_ring(x, y + height * 0.52, z, radius, 7, depth_scale=0.68)
        jagged = [
            (px, py + rng.uniform(-0.23, 0.25) * height, pz) for px, py, pz in ring
        ]
        assembly.mesh(
            f"dune-stone-{number}",
            solid(
                [jagged], (x, y - height * 0.25, z), (x + radius * 0.21, y + height, z)
            ),
            {"color": "#8e6e58", "roughness": 0.92},
        )


def box(low, high):
    x0, y0, z0 = low
    x1, y1, z1 = high
    # Wind each horizontal ring around +Y.
    rings = [[(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)] for y in (y0, y1)]
    return solid(
        rings, ((x0 + x1) / 2, y0, (z0 + z1) / 2), ((x0 + x1) / 2, y1, (z0 + z1) / 2)
    )


def build_studio_sweep(assembly):
    radius = 2000
    curve_start = -180
    half_width = 2500
    profile = [(0, 1500)]
    # Sweep the floor into the wall with a tangent quarter-circle.
    for i in range(49):
        angle = (math.pi / 2) * i / 48
        profile.append(
            (radius * (1 - math.cos(angle)), curve_start - radius * math.sin(angle))
        )
    profile.append((2500, curve_start - radius))
    faces = []
    for (y0, z0), (y1, z1) in zip(profile, profile[1:]):
        a, b = (-half_width, y0, z0), (half_width, y0, z0)
        c, d = (half_width, y1, z1), (-half_width, y1, z1)
        faces.extend([(a, b, c), (a, c, d)])
    assembly.mesh("studio-sweep", faces, {"color": "#548b65", "roughness": 0.83})


def build_gallery(assembly):
    assembly.mesh(
        "gallery-floor",
        box((-2200, -340, -1480), (2200, -320, 1300)),
        {"color": "#aaa8a2", "roughness": 0.66},
    )
    assembly.mesh(
        "gallery-plinth",
        box((-245, -320, -226), (245, 0, 226)),
        {"color": "#d5d3cd", "roughness": 0.6},
    )
    assembly.mesh(
        "gallery-wall",
        box((-2200, -320, -1490), (2200, 1600, -1430)),
        {"color": "#9b9d9e", "roughness": 0.92},
    )
    panels = []
    for low, high in [
        ((-1600, -320, -1250), (-765, 1600, -1100)),
        ((-743, -320, -1250), (-80, 1600, -1100)),
        ((615, -320, -1240), (1500, 1600, -1080)),
    ]:
        panels.extend(box(low, high))
    assembly.mesh("gallery-panels", panels, {"color": "#c1c2bf", "roughness": 0.9})


def snow_height(x, z):
    distance = math.hypot(x, z)
    return (
        min(1, distance / 740)
        * (25 * math.sin(x / 288 + z / 470) + 50 * math.sin(z / 653 - x / 1025))
        - 0.3
    )


def build_snow(assembly):
    assembly.mesh(
        "snow-cover", terrain_mesh(snow_height), {"color": "#eceff1", "roughness": 0.96}
    )
    trunks, needles, snow = [], [], []
    rng = random.Random(955)
    for i in range(24):
        x = (i - 11) * 365 + rng.uniform(-140, 140)
        z = rng.uniform(-5400, -2200)
        height = rng.uniform(720, 1560)
        y = snow_height(x, z) - 3
        trunks.extend(box((x - 19, y, z - 19), (x + 19, y + height * 0.7, z + 19)))
        for tier in range(4):
            base = y + height * (0.19 + 0.17 * tier)
            radius = height * (0.22 - 0.044 * tier)
            skirt = horizontal_ring(x, base, z, radius, 11)
            snow_line = []
            for px, _, pz in skirt:
                coverage = rng.uniform(0.1, 0.38)
                snow_line.append(
                    (
                        x + (px - x) * (1 - coverage),
                        base + height * 0.32 * coverage,
                        z + (pz - z) * (1 - coverage),
                    )
                )
            tip = (x, base + height * 0.32, z)
            join_ring(needles, skirt, snow_line)
            for j in range(len(skirt)):
                k = (j + 1) % len(skirt)
                needles.append(((x, base, z), skirt[k], skirt[j]))
                snow.append((tip, snow_line[j], snow_line[k]))
    assembly.mesh("pine-trunks", trunks, {"color": "#534d45", "roughness": 0.95})
    assembly.mesh("pine-branches", needles, {"color": "#405951", "roughness": 0.92})
    assembly.mesh("snow-on-pines", snow, {"color": "#dbe3e8", "roughness": 0.96})


def outdoor_scene(subject, name, build, background, rotation, exposure, view):
    stage = Assembly(subject.output)
    build(stage)
    subject.write(name, stage)
    write_scene(
        subject.output,
        name,
        background=background,
        exposure=exposure,
        environment={
            "type": "hdri",
            "path": "meadow-light.hdr",
            "sha256": "8601506df47f06cd52a3a4f3a14663d463d6ac924c986f15737bcc2a3840480c",
            "rotation_deg": rotation,
        },
        ground={"shadow_catcher": False},
        camera={
            "view": view,
            "fov": 30,
            "padding": 0.56,
            "fit": ["sphere"],
            "aperture_mm": 9,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="directory for generated STLs and scene files"
    )
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)

    subject = Assembly(output)
    build_sphere(subject)

    subject.write("living-room", Assembly(output))
    room = Path(__file__).with_name("living-room.env.json")
    write_scene(
        output,
        "living-room",
        background="#e3d8c5",
        exposure=1.1,
        camera={
            "view": [0.29, 0.20, 1],
            "fov": 31,
            "padding": 0.15,
            "fit": ["sphere", "@furniture"],
        },
        environment=json.loads(room.read_text(encoding="utf-8")),
    )

    studio = Assembly(output)
    build_studio_sweep(studio)
    subject.write("studio", studio)
    write_scene(
        output,
        "studio",
        environment={"type": "studio", "intensity": 1.0, "rotation_deg": -9},
        ground={"shadow_catcher": False},
        camera={
            "view": [0.08, 0.16, 1],
            "fov": 30,
            "padding": 0.53,
            "fit": ["sphere"],
        },
    )

    gallery = Assembly(output)
    build_gallery(gallery)
    subject.write("gallery", gallery)
    write_scene(
        output,
        "gallery",
        background="#cad0d1",
        environment={"type": "studio", "intensity": 1.0, "rotation_deg": -12},
        ground={"shadow_catcher": False},
        camera={
            "view": [0.63, 0.17, 1],
            "fov": 29,
            "padding": 0.35,
            "fit": ["sphere", "gallery-plinth"],
        },
    )

    outdoor_scene(subject, "meadow", build_meadow, "#c1d1dc", 180, 1.1, [0.16, 0.18, 1])
    outdoor_scene(subject, "dunes", build_dunes, "#c6d4dd", 137, 1.15, [0.10, 0.16, 1])
    outdoor_scene(subject, "snow", build_snow, "#b5c5d4", 175, 0.9, [0.12, 0.24, 1])


if __name__ == "__main__":
    main()
