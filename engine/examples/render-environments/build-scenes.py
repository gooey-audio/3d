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

    def mesh(self, name, triangles, finish, *, group="speaker"):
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

    def write(self, name):
        write_json(
            self.output / (name + "-assembly.json"),
            {
                "name": name,
                "up": "y",
                "materials": self.materials,
                "parts": self.parts,
                "assets": self.assets,
                "instances": self.instances,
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


def solid(sections):
    faces = []
    for a, b in zip(sections, sections[1:]):
        join_ring(faces, a, b)
    for ring in (list(reversed(sections[0])), sections[-1]):
        center = tuple(sum(axis) / len(ring) for axis in zip(*ring))
        faces.extend(
            (center, point, ring[(i + 1) % len(ring)]) for i, point in enumerate(ring)
        )
    return faces


def panel(w, h, center_y, radius, back, front, bevel):
    sections = []
    for z, inset in [
        (back, bevel),
        (back + bevel, 0),
        (front - bevel, 0),
        (front, bevel),
    ]:
        r = radius - inset
        ring = []
        for sx, sy, start in [(1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)]:
            for j in range(8):
                a = math.radians(start + 90 * j / 7)
                ring.append(
                    (
                        sx * (w / 2 - radius) + r * math.cos(a),
                        center_y + sy * (h / 2 - radius) + r * math.sin(a),
                        z,
                    )
                )
        sections.append(ring)
    return solid(sections)


def radial(profile, center_y, center_x=0, count=96, closed=False):
    rings = [
        [
            (
                center_x + r * math.cos(math.tau * i / count),
                center_y + r * math.sin(math.tau * i / count),
                z,
            )
            for i in range(count)
        ]
        for r, z in profile
    ]
    if closed:
        faces = []
        for i, a in enumerate(rings):
            join_ring(faces, a, rings[(i + 1) % len(rings)])
        return faces
    return solid(rings)


def torus(radius, thickness, z, y):
    profile = [
        (
            radius + thickness * math.cos(math.tau * i / 12),
            z + thickness * math.sin(math.tau * i / 12),
        )
        for i in range(12)
    ]
    return radial(profile, y, closed=True)


def build_speaker(assembly):
    assembly.mesh(
        "cabinet", panel(292, 404, 219, 22, -124, 110, 6), {"finish": "wood/walnut"}
    )
    assembly.mesh(
        "baffle",
        panel(264, 376, 219, 16, 108, 121, 2),
        {"finish": "paint/mdf-matte", "color": "#244950"},
    )
    feet = []
    for x in (-91, 91):
        for z in (-77, 77):
            foot = radial([(18, 0), (18, 17)], -z, count=28)
            feet.extend([(v[0] + x, v[2], -v[1]) for v in tri] for tri in foot)
    assembly.mesh("feet", feet, {"color": "#252728", "roughness": 0.88})
    assembly.mesh(
        "mounts",
        radial([(104, 121), (104, 126), (101, 129)], 155)
        + radial([(52, 121), (52, 127), (50, 130)], 324),
        {"color": "#33393a", "roughness": 0.40, "metalness": 0.52},
    )
    assembly.mesh(
        "trim",
        torus(99, 1.6, 129, 155) + torus(48, 1.45, 130, 324),
        {"color": "#b28a55", "roughness": 0.39, "metalness": 0.70},
    )
    assembly.mesh(
        "surround",
        torus(86, 8, 132, 155) + torus(38, 4.4, 132, 324),
        {"color": "#161a19", "roughness": 0.75},
    )
    assembly.mesh(
        "cones",
        radial([(86, 125), (81, 132), (54, 133), (17, 136), (5, 139)], 155)
        + radial([(38, 127), (32, 133), (21, 137), (7, 145), (2, 146)], 324),
        {"color": "#4c5353", "roughness": 0.58, "metalness": 0.13},
    )
    assembly.mesh(
        "dust-cap",
        radial([(37, 132), (33, 138), (26, 142), (15, 145), (2, 146)], 155),
        {"color": "#272a29", "roughness": 0.63},
    )
    screws = []
    for y, r in [(155, 96), (324, 45)]:
        for i in range(4):
            a = math.radians(45 + i * 90)
            screws.extend(
                radial(
                    [(2.2, 130), (2.2, 131.8), (1.6, 132.3)],
                    y + r * math.sin(a),
                    r * math.cos(a),
                    12,
                )
            )
    assembly.mesh(
        "screws", screws, {"color": "#676e6e", "metalness": 0.65, "roughness": 0.34}
    )


def ground_height(x, z):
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


def shrub(rng, x, z, r, h):
    rings = []
    for step in range(7):
        pitch = -math.pi / 2 + 0.003 + (math.pi - 0.006) * step / 6
        ring = []
        for i in range(16):
            a = math.tau * i / 16
            jitter = rng.uniform(0.81, 1.16)
            ring.append(
                (
                    x + r * math.cos(pitch) * math.cos(a) * jitter,
                    ground_height(x, z) + h * (1 + math.sin(pitch)) * 0.5,
                    z - r * math.cos(pitch) * math.sin(a) * 0.75 * jitter,
                )
            )
        rings.append(ring)
    return solid(rings)


def build_meadow(assembly):
    rng = random.Random(8637)
    terrain = []
    for i in range(-44, 44):
        for j in range(-85, 30):
            x0, x1, z0, z1 = i * 90, (i + 1) * 90, j * 90, (j + 1) * 90
            a, b, c, d = [
                (x, ground_height(x, z), z)
                for x, z in [(x0, z0), (x0, z1), (x1, z1), (x1, z0)]
            ]
            terrain.extend([(a, b, c), (a, c, d)])
    assembly.mesh(
        "meadow-ground",
        terrain,
        {"color": "#56673c", "roughness": 0.98},
        group="environment",
    )
    grass = [[] for _ in range(6)]
    for i in range(42000):
        if i < 35500:
            x, z = rng.uniform(-1780, 1780), rng.uniform(-2500, 1270)
        else:
            x, z = rng.uniform(-3900, 3900), rng.uniform(-6700, -2500)
        if abs(x) < 146 and -124 < z < 119:
            continue
        y = ground_height(x, z) - 1.2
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
            group="environment",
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
            group="environment",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="directory for generated STLs and scene files"
    )
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)

    assembly = Assembly(output)
    build_speaker(assembly)
    speaker = [part["id"] for part in assembly.parts]

    room = Path(__file__).with_name("living-room.env.json")
    assembly.write("living-room")
    write_scene(
        output,
        "living-room",
        background="#e3d8c5",
        exposure=1.1,
        camera={
            "view": [0.29, 0.20, 1],
            "fov": 31,
            "padding": 0.15,
            "fit": [*speaker, "@furniture"],
        },
        environment=json.loads(room.read_text(encoding="utf-8")),
    )

    build_meadow(assembly)
    assembly.write("meadow")
    write_scene(
        output,
        "meadow",
        background="#c1d1dc",
        exposure=1.15,
        environment={
            "type": "hdri",
            "path": "meadow-light.hdr",
            "sha256": "8601506df47f06cd52a3a4f3a14663d463d6ac924c986f15737bcc2a3840480c",
            "rotation_deg": 180,
        },
        ground={"shadow_catcher": False},
        camera={
            "view": [0.34, 0.17, 1],
            "fov": 30,
            "padding": 0.35,
            "fit": speaker,
            "aperture_mm": 12,
        },
    )


if __name__ == "__main__":
    main()
