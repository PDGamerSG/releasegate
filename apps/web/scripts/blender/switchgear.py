"""Build the SWGR-A switchgear lineup used by the landing page hero.

Run with Blender 4.2 or later (tested on 5.2):

    blender --background --factory-startup --python apps/web/scripts/blender/switchgear.py -- \
        --out apps/web/public/models/swgr-a.glb [--preview /tmp/swgr-a.png]

The lineup follows the synthetic submittal 26 23 00-003 Rev B for Project Alpha: six
sections (an incoming main, four distribution sections and an auxiliary section),
480Y/277 V, a 3200 A main bus of silver-plated copper, drawout breakers, a multifunction
meter on the main and an ANSI 61 light gray finish. Proportions follow common North
American low-voltage switchgear: 91.5 in tall, 60 in deep, 22 in distribution sections
with four breaker cells each. Every name on it is fictional.

Blender axes: X runs along the lineup (main at +X), the front faces -Y, Z is up. The glTF
exporter turns this into Y up with the front facing +Z. Nodes the page animates have
stable names: AuxDoor, MainBus_*, Lamp_*, MainTripDisplay, MeterScreen, Anchor_*.
"""

from __future__ import annotations

import argparse
import math
import sys
from typing import Callable

import bmesh
import bpy
from mathutils import Matrix, Vector

IN = 0.0254
HEIGHT = 91.5 * IN
DEPTH = 60 * IN
BASE = 0.1  # base channel height
ROOF = 0.07  # roof cap thickness
GAP = 0.004  # shadow gap between doors
FRONT = -DEPTH / 2  # y of the front plane

# Left to right as seen from the front. The main is at the right end, nearest the camera.
SECTIONS = [
    ("AUX", 22 * IN),
    ("F4", 22 * IN),
    ("F3", 22 * IN),
    ("F2", 22 * IN),
    ("F1", 22 * IN),
    ("MAIN", 44 * IN),
]
TOTAL_W = sum(w for _, w in SECTIONS)

# Distribution cells, top to bottom, below the vent strip. "brk" is a drawout breaker, "space" a blank door.
SECTION_NO = {"F1": 2, "F2": 3, "F3": 4, "F4": 5}

FEEDER_CELLS = {
    "F1": [("brk", "F1-1", "800AF"), ("brk", "F1-2", "800AF"), ("brk", "F1-3", "1600AF"), ("space", "F1-4", "")],
    "F2": [("brk", "F2-1", "800AF"), ("brk", "F2-2", "800AF"), ("space", "F2-3", ""), ("brk", "F2-4", "1600AF")],
    "F3": [("brk", "F3-1", "1600AF"), ("brk", "F3-2", "800AF"), ("brk", "F3-3", "800AF"), ("space", "F3-4", "")],
    "F4": [("brk", "F4-1", "800AF"), ("space", "F4-2", ""), ("brk", "F4-3", "800AF"), ("brk", "F4-4", "800AF")],
}


# --------------------------------------------------------------------------------------
# Materials (Principled BSDF only, so they survive glTF export)
# --------------------------------------------------------------------------------------

def make_material(name: str, color: str, metallic: float = 0.0, roughness: float = 0.5,
                  emission: str | None = None, strength: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    rgb = srgb(color)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*srgb(emission), 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def srgb(hex_color: str) -> tuple[float, float, float]:
    """Hex sRGB to linear RGB, as Blender expects."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out[0], out[1], out[2]


M: dict[str, bpy.types.Material] = {}


def materials() -> None:
    M["paint"] = make_material("PaintANSI61", "#959d99", 0.0, 0.36)
    M["paint_dark"] = make_material("PaintInterior", "#7f8588", 0.0, 0.6)
    M["recess"] = make_material("Recess", "#121416", 0.0, 0.85)
    M["base"] = make_material("BaseChannel", "#25292c", 0.35, 0.55)
    M["breaker"] = make_material("BreakerFace", "#1c1f22", 0.0, 0.46)
    M["breaker_trim"] = make_material("BreakerTrim", "#1a1d20", 0.0, 0.38)
    M["black"] = make_material("BlackPlastic", "#111315", 0.0, 0.32)
    M["zinc"] = make_material("Zinc", "#9aa1a6", 1.0, 0.32)
    M["chrome"] = make_material("Chrome", "#d9dde0", 1.0, 0.14)
    M["plate"] = make_material("Nameplate", "#0d0e0f", 0.0, 0.35)
    M["engrave"] = make_material("Engraving", "#eceae4", 0.0, 0.6)
    M["bus"] = make_material("BusSilver", "#cfd3d6", 1.0, 0.22)
    M["insulator"] = make_material("Insulator", "#7a2d22", 0.0, 0.55)
    M["cable"] = make_material("Cable", "#0f1011", 0.0, 0.62)
    M["warning"] = make_material("WarningOrange", "#f07d16", 0.0, 0.5)
    M["label"] = make_material("LabelWhite", "#f1f0ea", 0.0, 0.55)
    M["ink"] = make_material("LabelInk", "#18191a", 0.0, 0.6)
    M["btn_red"] = make_material("ButtonRed", "#c22a26", 0.0, 0.35)
    M["btn_green"] = make_material("ButtonGreen", "#1f8a4c", 0.0, 0.35)
    M["btn_black"] = make_material("ButtonBlack", "#0b0c0d", 0.0, 0.3)
    M["mat"] = make_material("RubberMat", "#101112", 0.0, 0.9)
    M["tape"] = make_material("FloorTape", "#e9b824", 0.0, 0.6)
    M["flag_yellow"] = make_material("FlagYellow", "#e7c22b", 0.0, 0.45)
    M["lens"] = make_material("LampLens", "#2b3033", 0.0, 0.12, "#000000", 0.0)
    M["display"] = make_material("Display", "#0a1714", 0.0, 0.25, "#7fe3b8", 0.6)
    M["glass"] = make_material("DisplayGlass", "#0b0d0e", 0.0, 0.08)


# --------------------------------------------------------------------------------------
# Mesh helpers. Meshes are cached by shape and material, so repeated parts share data.
# --------------------------------------------------------------------------------------

_mesh_cache: dict[tuple, bpy.types.Mesh] = {}
COLLECTION: bpy.types.Collection


def _finish(bm: bmesh.types.BMesh, name: str, mat: bpy.types.Material, smooth_angle: float | None) -> bpy.types.Mesh:
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth_angle is not None:
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=smooth_angle)
    return me


def box_mesh(sx: float, sy: float, sz: float, mat: str, bevel: float = 0.0) -> bpy.types.Mesh:
    key = ("box", round(sx, 5), round(sy, 5), round(sz, 5), mat, round(bevel, 5))
    if key in _mesh_cache:
        return _mesh_cache[key]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((sx, sy, sz)), verts=bm.verts)
    if bevel > 0:
        b = min(bevel, sx * 0.45, sy * 0.45, sz * 0.45)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=2, profile=0.5,
                        affect="EDGES", clamp_overlap=True)
    me = _finish(bm, f"box_{mat}", M[mat], None)
    _mesh_cache[key] = me
    return me


def cyl_mesh(r: float, depth: float, mat: str, segments: int = 24, r2: float | None = None) -> bpy.types.Mesh:
    """A cylinder along Z, centred on the origin. r2 makes a cone frustum."""
    key = ("cyl", round(r, 5), round(depth, 5), mat, segments, r2)
    if key in _mesh_cache:
        return _mesh_cache[key]
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=r, radius2=r if r2 is None else r2, depth=depth)
    me = _finish(bm, f"cyl_{mat}", M[mat], math.radians(35))
    _mesh_cache[key] = me
    return me


def plane_mesh(sx: float, sz: float, mat: str) -> bpy.types.Mesh:
    """A front-facing plane (normal -Y) with a 0..1 UV map, for screens the page draws on."""
    key = ("plane", round(sx, 5), round(sz, 5), mat)
    if key in _mesh_cache:
        return _mesh_cache[key]
    me = bpy.data.meshes.new(f"plane_{mat}")
    hx, hz = sx / 2, sz / 2
    verts = [(-hx, 0, -hz), (hx, 0, -hz), (hx, 0, hz), (-hx, 0, hz)]
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for loop, (u, v) in zip(me.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[loop.index].uv = (u, v)
    me.materials.append(M[mat])
    me.update()
    # Make the face point at the viewer (-Y).
    if me.polygons[0].normal.y > 0:
        me.flip_normals()
    _mesh_cache[key] = me
    return me


def text_mesh(body: str, size: float, mat: str, align: str = "CENTER") -> bpy.types.Mesh:
    key = ("text", body, round(size, 5), mat, align)
    if key in _mesh_cache:
        return _mesh_cache[key]
    curve = bpy.data.curves.new("txt", type="FONT")
    curve.body = body
    curve.size = size
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.space_character = 1.06
    tmp = bpy.data.objects.new("txt_tmp", curve)
    COLLECTION.objects.link(tmp)
    # Lay the text in the XZ plane, facing -Y.
    tmp.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    me.transform(tmp.matrix_world)
    bpy.data.objects.remove(tmp)
    me.materials.clear()
    me.materials.append(M[mat])
    _mesh_cache[key] = me
    return me


def place(name: str, mesh: bpy.types.Mesh, loc: tuple[float, float, float],
          rot: tuple[float, float, float] = (0, 0, 0), parent: bpy.types.Object | None = None) -> bpy.types.Object:
    ob = bpy.data.objects.new(name, mesh)
    COLLECTION.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    if parent is not None:
        ob.parent = parent
    return ob


def empty(name: str, loc: tuple[float, float, float], parent: bpy.types.Object | None = None) -> bpy.types.Object:
    ob = bpy.data.objects.new(name, None)
    COLLECTION.objects.link(ob)
    ob.location = loc
    ob.empty_display_size = 0.05
    if parent is not None:
        ob.parent = parent
    return ob


def box(name: str, center: tuple[float, float, float], size: tuple[float, float, float], mat: str,
        bevel: float = 0.0, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    return place(name, box_mesh(*size, mat, bevel), center, parent=parent)


def front_cyl(name: str, x: float, y: float, z: float, r: float, depth: float, mat: str,
              parent: bpy.types.Object | None = None, segments: int = 24, r2: float | None = None) -> bpy.types.Object:
    """A cylinder whose axis points out of the front (-Y), with its back face at y."""
    return place(name, cyl_mesh(r, depth, mat, segments, r2), (x, y - depth / 2, z), rot=(math.radians(90), 0, 0), parent=parent)


def text(name: str, body: str, x: float, y: float, z: float, size: float, mat: str = "engrave",
         align: str = "CENTER", parent: bpy.types.Object | None = None) -> bpy.types.Object:
    return place(name, text_mesh(body, size, mat, align), (x, y, z), parent=parent)


# --------------------------------------------------------------------------------------
# Parts
# --------------------------------------------------------------------------------------

def nameplate(name: str, x: float, y: float, z: float, w: float, h: float, lines: list[str], parent=None) -> None:
    box(f"{name}_plate", (x, y - 0.0015, z), (w, 0.003, h), "plate", 0.0008, parent)
    n = len(lines)
    size = h * (0.5 if n == 1 else 0.34)
    for i, line in enumerate(lines):
        dz = (n - 1) / 2 * size * 1.25 - i * size * 1.25
        text(f"{name}_text{i}", line, x, y - 0.0032, z + dz, size, parent=parent)


def hinge_pair(x: float, z0: float, z1: float, y: float, prefix: str) -> None:
    for k, z in enumerate((z0 + (z1 - z0) * 0.14, z0 + (z1 - z0) * 0.86)):
        place(f"{prefix}_hinge{k}", cyl_mesh(0.0085, 0.06, "zinc", 16), (x, y - 0.006, z))


def latch(x: float, y: float, z: float, prefix: str) -> None:
    """A padlockable door handle: escutcheon plate and a lever."""
    box(f"{prefix}_latchplate", (x, y - 0.003, z), (0.034, 0.006, 0.105), "black", 0.002)
    box(f"{prefix}_latch", (x, y - 0.016, z - 0.012), (0.02, 0.02, 0.07), "black", 0.004)
    front_cyl(f"{prefix}_latchhub", x, y - 0.006, z + 0.03, 0.012, 0.016, "black")


def louvers(x: float, y: float, z: float, w: float, rows: int, pitch: float, prefix: str) -> None:
    """Stamped vent louvers: a dark slot under a small pressed lip."""
    for i in range(rows):
        zz = z + (i - (rows - 1) / 2) * pitch
        box(f"{prefix}_slot{i}", (x, y - 0.0006, zz - 0.004), (w, 0.0012, 0.007), "recess")
        box(f"{prefix}_lip{i}", (x, y - 0.006, zz + 0.002), (w + 0.006, 0.012, 0.006), "paint", 0.0025)


def lamp(name: str, x: float, y: float, z: float, r: float = 0.011) -> None:
    """A pilot light: chrome bezel and a lens the page lights up."""
    front_cyl(f"{name}_bezel", x, y, z, r * 1.5, 0.008, "chrome", segments=28)
    front_cyl(name, x, y - 0.008, z, r, 0.009, "lens", segments=28, r2=r * 0.92)


def breaker_face(prefix: str, x: float, y: float, z: float, w: float, h: float, main: bool = False) -> None:
    """The front of a drawout power circuit breaker, standing proud of its door cutout."""
    d = 0.045 if main else 0.035
    # Gasketed cutout trim, then the breaker's moulded front.
    box(f"{prefix}_trim", (x, y - 0.004, z), (w + 0.03, 0.008, h + 0.03), "breaker_trim", 0.004)
    box(f"{prefix}_face", (x, y - d / 2, z), (w, d, h), "breaker", 0.006)
    fy = y - d
    s = 1.35 if main else 1.0
    # Trip unit with its display.
    tx, tz = x - w * 0.18, z + h * 0.16
    box(f"{prefix}_tripunit", (tx, fy - 0.009, tz), (0.13 * s, 0.018, 0.15 * s), "black", 0.004)
    disp = "MainTripDisplay" if main else f"{prefix}_display"
    place(disp, plane_mesh(0.085 * s, 0.045 * s, "display"), (tx, fy - 0.0185, tz + 0.03 * s))
    for k in range(3):
        front_cyl(f"{prefix}_tripkey{k}", tx - 0.03 * s + k * 0.03 * s, fy - 0.018, tz - 0.035 * s, 0.007 * s, 0.006, "breaker_trim", segments=16)
    # Rating plug.
    box(f"{prefix}_ratingplug", (tx, fy - 0.022, tz - 0.06 * s), (0.05 * s, 0.008, 0.022 * s), "zinc", 0.002)
    # Open and close push buttons, and the status flags.
    bx, bz = x + w * 0.22, z + h * 0.2
    front_cyl(f"{prefix}_btnopen", bx - 0.028 * s, fy, bz, 0.016 * s, 0.012, "btn_red", segments=24)
    front_cyl(f"{prefix}_btnclose", bx + 0.028 * s, fy, bz, 0.016 * s, 0.012, "btn_black", segments=24)
    box(f"{prefix}_flag0", (bx - 0.028 * s, fy - 0.001, bz - 0.05 * s), (0.032 * s, 0.002, 0.018 * s), "btn_green")
    box(f"{prefix}_flag1", (bx + 0.028 * s, fy - 0.001, bz - 0.05 * s), (0.032 * s, 0.002, 0.018 * s), "flag_yellow")
    # Spring charging handle and the racking access.
    box(f"{prefix}_handle", (x + w * 0.2, fy - 0.014, z - h * 0.22), (0.05 * s, 0.028, 0.16 * s), "black", 0.008)
    front_cyl(f"{prefix}_rackport", x - w * 0.18, fy, z - h * 0.3, 0.016 * s, 0.004, "breaker_trim")
    box(f"{prefix}_posind", (x - w * 0.18, fy - 0.001, z - h * 0.18), (0.07 * s, 0.002, 0.02 * s), "zinc")


def arc_label(prefix: str, x: float, y: float, z: float, scale: float = 1.0) -> None:
    """An ANSI Z535 arc-flash label: orange WARNING header over a white body."""
    w, h = 0.1 * scale, 0.15 * scale
    box(f"{prefix}_arc_bg", (x, y - 0.0008, z), (w, 0.0016, h), "label")
    box(f"{prefix}_arc_head", (x, y - 0.0018, z + h / 2 - 0.014 * scale), (w, 0.0016, 0.026 * scale), "warning")
    text(f"{prefix}_arc_text", "WARNING", x, y - 0.003, z + h / 2 - 0.014 * scale, 0.0125 * scale, "ink")
    for k in range(6):
        lw = w * (0.8 if k % 3 else 0.62)
        box(f"{prefix}_arc_line{k}", (x - (w * 0.8 - lw) / 2, y - 0.002, z + h / 2 - 0.045 * scale - k * 0.015 * scale), (lw, 0.0012, 0.0045 * scale), "ink")


def door(prefix: str, x0: float, x1: float, z0: float, z1: float, kind: str, label: str = "", rating: str = "",
         lamp_name: str | None = None, arc: bool = False) -> None:
    """One compartment door between x0..x1 and z0..z1, with its hardware."""
    w, h = x1 - x0 - GAP, z1 - z0 - GAP
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    y = FRONT - 0.012
    box(f"{prefix}_door", (cx, y, cz), (w, 0.022, h), "paint", 0.004)
    fy = y - 0.011  # the door's front face
    if kind != "title":
        hinge_pair(x0 + 0.012, z0, z1, fy, prefix)
    if kind == "brk":
        bw, bh = min(w * 0.66, 0.36), min(h * 0.62, 0.3)
        breaker_face(prefix, cx - w * 0.04, fy, cz - h * 0.06, bw, bh)
        latch(x1 - 0.045, fy, cz, prefix)
        nameplate(f"{prefix}_np", cx - w * 0.04, fy, z1 - 0.045, 0.15, 0.034, [label, rating])
        if lamp_name:
            lamp(lamp_name, x0 + 0.06, fy, z1 - 0.045)
    elif kind == "space":
        latch(x1 - 0.045, fy, cz, prefix)
        nameplate(f"{prefix}_np", cx, fy, z1 - 0.05, 0.15, 0.03, [f"{label} SPACE"])
        if arc:
            arc_label(prefix, cx - 0.02, fy, cz - 0.04)
    elif kind == "cable":
        latch(x1 - 0.045, fy, cz, prefix)
        louvers(cx, fy, cz - 0.02, w * 0.55, 6, 0.034, f"{prefix}_lv")
    elif kind == "title":
        nameplate(f"{prefix}_np", cx, fy, cz, min(0.2, w * 0.5), 0.042, [label])


def section_frame(name: str, x0: float, x1: float) -> None:
    """Posts and rails around a section's front, and the dark cavity behind its doors."""
    w = x1 - x0
    z0, z1 = BASE, HEIGHT - ROOF
    cz = (z0 + z1) / 2
    box(f"{name}_cavity", ((x0 + x1) / 2, FRONT + 0.03, cz), (w - 0.01, 0.02, z1 - z0 - 0.01), "recess")
    for side, xx in (("L", x0 + 0.012), ("R", x1 - 0.012)):
        box(f"{name}_post{side}", (xx, FRONT - 0.006, cz), (0.024, 0.03, z1 - z0), "paint", 0.003)


def feeder_section(name: str, x0: float, x1: float) -> None:
    section_frame(name, x0, x1)
    xi0, xi1 = x0 + 0.024, x1 - 0.024
    top = HEIGHT - ROOF
    door(f"{name}_title", xi0, xi1, top - 0.15, top, "title", f"SECTION {SECTION_NO[name]}")
    cells = FEEDER_CELLS[name]
    ch = (top - 0.15 - BASE) / len(cells)
    for i, (kind, label, rating) in enumerate(cells):
        z1 = top - 0.15 - i * ch
        door(f"{name}_c{i}", xi0, xi1, z1 - ch, z1, kind, label, rating,
             lamp_name=f"Lamp_{name}_{i}" if kind == "brk" else None)
    # One arc-flash label per section, on the title strip beside the section number.
    arc_label(f"{name}_arc", xi1 - 0.075, FRONT - 0.023, top - 0.075, 0.72)


def main_section(name: str, x0: float, x1: float) -> None:
    """The 44 in incoming section: two 22 in columns, instruments on top, a double-width main breaker."""
    section_frame(name, x0, x1)
    xi0, xi1 = x0 + 0.024, x1 - 0.024
    xm = (xi0 + xi1) / 2
    top = HEIGHT - ROOF
    y = FRONT - 0.012
    fy = y - 0.011
    ch = (top - 0.15 - BASE) / 4

    # Section title strip with the lineup nameplate.
    zt0 = top - 0.15
    box(f"{name}_title_door", (xm, y, (zt0 + top) / 2), (xi1 - xi0 - GAP, 0.022, 0.15 - GAP), "paint", 0.004)
    box("Nameplate_Lineup", (xm, fy - 0.0015, (zt0 + top) / 2), (0.56, 0.003, 0.088), "plate", 0.0008)
    text("Nameplate_Lineup_text0", "SWGR-A    480Y/277 V    3200 A", xm, fy - 0.0032, (zt0 + top) / 2 + 0.016, 0.028)
    text("Nameplate_Lineup_text1", "THORNBURY CROSS   LOW-VOLTAGE SWITCHGEAR", xm, fy - 0.0032, (zt0 + top) / 2 - 0.02, 0.0145)

    # Row A, left: multifunction meter and its keys.
    z1, z0 = zt0, zt0 - ch
    door(f"{name}_instA", xi0, xm, z0, z1, "title", "METERING")
    lx = (xi0 + xm) / 2
    bpy.data.objects.remove(bpy.data.objects[f"{name}_instA_np_plate"])
    bpy.data.objects.remove(bpy.data.objects[f"{name}_instA_np_text0"])
    hinge_pair(xi0 + 0.012, z0, z1, fy, f"{name}_instA")
    latch(xm - 0.045, fy, (z0 + z1) / 2, f"{name}_instA")
    nameplate(f"{name}_meternp", lx, fy, z1 - 0.05, 0.16, 0.03, ["METERING"])
    mz = (z0 + z1) / 2 - 0.02
    box(f"{name}_meter_bezel", (lx, fy - 0.015, mz), (0.16, 0.03, 0.16), "black", 0.006)
    place("MeterScreen", plane_mesh(0.112, 0.084, "display"), (lx, fy - 0.0305, mz + 0.012))
    for k in range(4):
        front_cyl(f"{name}_meter_key{k}", lx - 0.045 + k * 0.03, fy - 0.03, mz - 0.055, 0.006, 0.004, "breaker_trim", segments=16)

    # Row A, right: pilot lights and the control power selector.
    door(f"{name}_instE", xm, xi1, z0, z1, "title", "CONTROL")
    bpy.data.objects.remove(bpy.data.objects[f"{name}_instE_np_plate"])
    bpy.data.objects.remove(bpy.data.objects[f"{name}_instE_np_text0"])
    hinge_pair(xm + 0.012, z0, z1, fy, f"{name}_instE")
    latch(xi1 - 0.045, fy, (z0 + z1) / 2, f"{name}_instE")
    rx = (xm + xi1) / 2
    nameplate(f"{name}_ctlnp", rx, fy, z1 - 0.05, 0.16, 0.03, ["MAIN CONTROL"])
    for k, n in enumerate(("Red", "Green", "Amber")):
        px = rx - 0.13 + k * 0.085
        lamp(f"Lamp_MAIN_{n}", px, fy, mz + 0.04, 0.0135)
        box(f"{name}_lampplate{k}", (px, fy - 0.0012, mz - 0.01), (0.06, 0.0024, 0.016), "plate")
        text(f"{name}_lamptext{k}", ("CLOSED", "OPEN", "ALARM")[k], px, fy - 0.0026, mz - 0.01, 0.0075)
    sx = rx + 0.14
    front_cyl(f"{name}_sel_base", sx, fy, mz + 0.04, 0.024, 0.01, "black", segments=28)
    box(f"{name}_sel_knob", (sx, fy - 0.022, mz + 0.04), (0.012, 0.026, 0.046), "black", 0.004)
    box(f"{name}_selplate", (sx, fy - 0.0012, mz - 0.01), (0.06, 0.0024, 0.016), "plate")
    text(f"{name}_seltext", "CPT", sx, fy - 0.0026, mz - 0.01, 0.0075)

    # Rows B and C: the main breaker in a double-width, double-height cell.
    z1, z0 = zt0 - ch, zt0 - 3 * ch
    w = xi1 - xi0 - GAP
    box(f"{name}_brk_door", (xm, y, (z0 + z1) / 2), (w, 0.022, z1 - z0 - GAP), "paint", 0.004)
    hinge_pair(xi0 + 0.012, z0, z1, fy, f"{name}_brk")
    latch(xi1 - 0.05, fy, (z0 + z1) / 2, f"{name}_brk")
    bz = (z0 + z1) / 2 - 0.04
    breaker_face("MainBreaker", xm - 0.04, fy, bz, 0.6, 0.52, main=True)
    nameplate("Nameplate_Main", xm - 0.04, fy, z1 - 0.075, 0.28, 0.054, ["MAIN BREAKER 52-M", "3200AF / 3200AT"])
    lamp("Lamp_MAIN_Cell", xi0 + 0.07, fy, z1 - 0.075, 0.012)
    empty("Anchor_MainBreaker", (xm - 0.04, fy - 0.06, bz + 0.12))
    arc_label(f"{name}_arc", xi1 - 0.12, fy, z1 - 0.2, 1.0)

    # Row D: a space and the cable compartment.
    z1, z0 = zt0 - 3 * ch, BASE
    door(f"{name}_d0", xi0, xm, z0, z1, "space", "M-1")
    door(f"{name}_d1", xm, xi1, z0, z1, "cable")


def aux_section(name: str, x0: float, x1: float, bus_x0: float, bus_x1: float) -> None:
    """Auxiliary section with its full-height door swung open on the bus."""
    section_frame(name, x0, x1)
    xi0, xi1 = x0 + 0.024, x1 - 0.024
    top = HEIGHT - ROOF
    cx = (xi0 + xi1) / 2
    # Interior: painted back and side sheets with a mounting pan.
    box(f"{name}_back", (cx, FRONT + 0.42, (BASE + top) / 2), (xi1 - xi0, 0.01, top - BASE), "paint_dark")
    for xx in (xi0 + 0.004, xi1 - 0.004):
        box(f"{name}_side{xx:.3f}", (xx, FRONT + 0.22, (BASE + top) / 2), (0.008, 0.42, top - BASE), "paint_dark")
    # Hide the cavity plane in this section: the interior shows instead.
    bpy.data.objects.remove(bpy.data.objects[f"{name}_cavity"])

    # Main horizontal bus: three phases and neutral, edgewise, running the length of the lineup.
    bus_y = FRONT + 0.3
    for k, (ph, z) in enumerate((("A", 1.86), ("B", 1.73), ("C", 1.6), ("N", 1.47))):
        bus = box(f"MainBus_{ph}", ((bus_x0 + bus_x1) / 2, bus_y, z), (bus_x1 - bus_x0, 0.012, 0.1), "bus", 0.002)
        bus["phase"] = ph
        # Glass-polyester bus supports.
        for sx in (xi0 + 0.12, xi1 - 0.12):
            box(f"{name}_sup{k}_{sx:.2f}", (sx, bus_y + 0.06, z), (0.05, 0.11, 0.13), "insulator", 0.004)
    empty("Anchor_MainBus", (cx, bus_y - 0.02, 1.73))
    # Vertical risers tapped off each phase.
    for k, rx in enumerate((cx - 0.15, cx - 0.05, cx + 0.05, cx + 0.15)):
        zt = (1.86, 1.73, 1.6, 1.47)[k]
        box(f"{name}_riser{k}", (rx, bus_y - 0.03, (0.32 + zt) / 2), (0.06, 0.012, zt - 0.32), "bus", 0.002)
        box(f"{name}_lug{k}", (rx, bus_y - 0.045, 0.36), (0.05, 0.03, 0.07), "zinc", 0.003)
        # Cables dropping to the floor.
        for j in (-1, 1):
            place(f"{name}_cable{k}{j}", cyl_mesh(0.014, 0.3, "cable", 16), (rx + j * 0.013, bus_y - 0.05, 0.17))
    # Horizontal bracing across the risers.
    for z in (0.9, 1.25):
        box(f"{name}_brace{z}", (cx, bus_y + 0.03, z), (0.42, 0.03, 0.04), "insulator", 0.004)

    # The door, hinged on its left edge and swung open. The page sets AuxDoor's rotation.
    hinge_x = xi0 + 0.004
    pivot = empty("AuxDoor", (hinge_x, FRONT - 0.012, 0))
    w = xi1 - xi0 - GAP
    h = top - BASE - GAP
    dz = (BASE + top) / 2
    box(f"{name}_door", (w / 2, 0, dz), (w, 0.022, h), "paint", 0.004, parent=pivot)
    box(f"{name}_door_inner", (w / 2, 0.014, dz), (w - 0.06, 0.008, h - 0.06), "paint_dark", 0.003, parent=pivot)
    box(f"{name}_door_latch", (w - 0.045, -0.02, dz), (0.02, 0.02, 0.09), "black", 0.004, parent=pivot)
    for k, z in enumerate((BASE + h * 0.12, BASE + h * 0.5, BASE + h * 0.88)):
        place(f"{name}_hinge{k}", cyl_mesh(0.0085, 0.07, "zinc", 16), (0.0, -0.012, z), parent=pivot)
    for i in range(4):
        zz = top - 0.2 - i * 0.03
        box(f"{name}_door_slot{i}", (w / 2, -0.0115, zz), (w * 0.5, 0.0012, 0.007), "recess", parent=pivot)
    nameplate(f"{name}_np", w / 2, -0.011, top - 0.08, 0.2, 0.036, ["AUXILIARY", "TRANSITION"], parent=pivot)
    pivot.rotation_euler = (0, 0, math.radians(-62))


def shell() -> None:
    """Roof, side sheets, rear and base channel for the whole lineup."""
    x0, x1 = -TOTAL_W / 2, TOTAL_W / 2
    top = HEIGHT - ROOF
    # Side and rear sheets as blocks set back from the front, so the doors frame the face.
    # Behind the open auxiliary section the block starts deeper, so its interior shows.
    aux_w = SECTIONS[0][1]
    rest = TOTAL_W - aux_w
    box("Shell", (x0 + aux_w + rest / 2, FRONT + 0.035 + (DEPTH - 0.035) / 2, (BASE + top) / 2), (rest, DEPTH - 0.035, top - BASE), "paint", 0.006)
    deep = 0.43
    box("ShellAux", (x0 + aux_w / 2, FRONT + deep + (DEPTH - deep) / 2, (BASE + top) / 2), (aux_w, DEPTH - deep, top - BASE), "paint", 0.006)
    box("AuxFloor", (x0 + aux_w / 2, FRONT + deep / 2, BASE + 0.004), (aux_w - 0.02, deep, 0.008), "paint_dark")
    box("AuxCeiling", (x0 + aux_w / 2, FRONT + deep / 2, top - 0.004), (aux_w - 0.02, deep, 0.008), "paint_dark")
    # End covers, slightly proud of the shell, with their bolt rows.
    for side, xx in (("L", x0 - 0.006), ("R", x1 + 0.006)):
        box(f"EndCover_{side}", (xx, 0.01, (BASE + top) / 2), (0.012, DEPTH - 0.04, top - BASE - 0.02), "paint", 0.004)
        sgn = -1 if side == "L" else 1
        for k in range(12):
            z = BASE + 0.06 + k * (top - BASE - 0.12) / 11
            for yy in (FRONT + 0.05, -FRONT - 0.05):
                place(f"Bolt_{side}_{k}_{yy:.2f}", cyl_mesh(0.0065, 0.006, "zinc", 12),
                      (xx + sgn * 0.009, yy, z), rot=(0, math.radians(90), 0))
        for k in range(8):
            yy = FRONT + 0.05 + k * (DEPTH - 0.1) / 7
            for z in (BASE + 0.05, top - 0.05):
                place(f"Bolt_{side}_h{k}_{z:.2f}", cyl_mesh(0.0065, 0.006, "zinc", 12),
                      (xx + sgn * 0.009, yy, z), rot=(0, math.radians(90), 0))
    # Roof cap with a small overhang, and a raised vent hood over each breaker section.
    box("Roof", (0, 0, top + ROOF / 2), (TOTAL_W + 0.03, DEPTH + 0.02, ROOF), "paint", 0.01)
    x = x0
    for name, w in SECTIONS:
        if name.startswith("F") or name == "MAIN":
            hood_w = w * 0.7
            box(f"Hood_{name}", (x + w / 2, FRONT + 0.32, HEIGHT + 0.035), (hood_w, 0.42, 0.07), "paint", 0.008)
            for i in range(4):
                box(f"Hood_{name}_slot{i}", (x + w / 2, FRONT + 0.32 - 0.211, HEIGHT + 0.018 + i * 0.012),
                    (hood_w * 0.82, 0.002, 0.005), "recess")
        x += w
    # Base channel, set back from the front.
    box("BaseChannel", (0, 0.02, BASE / 2), (TOTAL_W + 0.004, DEPTH - 0.02, BASE), "base", 0.004)
    # Black corrugated switchboard mat along the front, and the yellow clear-zone tape.
    box("RubberMat", (0, FRONT - 0.03 - 0.457, 0.0032), (TOTAL_W + 0.3, 0.914, 0.0064), "mat", 0.002)
    for k in range(60):
        box(f"MatRib{k}", (0, FRONT - 0.06 - k * 0.0145, 0.0068), (TOTAL_W + 0.28, 0.004, 0.0012), "mat")
    zone = 1.22
    box("Tape_front", (0, FRONT - zone, 0.001), (TOTAL_W + 0.6, 0.05, 0.002), "tape")
    for xx in (-TOTAL_W / 2 - 0.3, TOTAL_W / 2 + 0.3):
        box(f"Tape_side{xx:.1f}", (xx, FRONT - zone / 2 + 0.05, 0.001), (0.05, zone + 0.1, 0.002), "tape")
    # Lifting angles along the top front edge.
    box("LiftAngle", (0, FRONT + 0.06, HEIGHT + 0.012), (TOTAL_W - 0.06, 0.05, 0.024), "base", 0.003)


def build() -> None:
    materials()
    shell()
    x = -TOTAL_W / 2
    bounds = {}
    for name, w in SECTIONS:
        bounds[name] = (x, x + w)
        x += w
    for name, (x0, x1) in bounds.items():
        if name == "MAIN":
            main_section(name, x0, x1)
        elif name == "AUX":
            aux_section(name, x0, x1, -TOTAL_W / 2 + 0.03, TOTAL_W / 2 - 0.03)
        else:
            feeder_section(name, x0, x1)


# --------------------------------------------------------------------------------------
# Scene, preview render and export
# --------------------------------------------------------------------------------------

def reset_scene() -> None:
    global COLLECTION
    bpy.ops.wm.read_factory_settings(use_empty=True)
    COLLECTION = bpy.data.collections.new("SWGR-A")
    bpy.context.scene.collection.children.link(COLLECTION)


def preview(path: str) -> None:
    """A quick EEVEE render for checking the model by eye. Not shipped."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
    scene.render.filepath = path
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.014, 0.016, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    scene.world = world
    floor = bpy.data.meshes.new("floor")
    floor.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(make_material("Floor", "#1b1e21", 0.0, 0.35))
    scene.collection.objects.link(bpy.data.objects.new("Floor", floor))

    def area(name: str, loc, rot, size: float, energy: float, color=(1, 1, 1)) -> None:
        ld = bpy.data.lights.new(name, "AREA")
        ld.size = size
        ld.energy = energy
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        ob.location = loc
        ob.rotation_euler = rot
        scene.collection.objects.link(ob)

    area("Key", (3.5, -5, 4.5), (math.radians(50), 0, math.radians(30)), 4, 1800)
    area("Rim", (-5, 2, 3.5), (math.radians(70), 0, math.radians(-110)), 3, 900, (0.6, 0.65, 1))
    area("Top", (0, -1, 6), (0, 0, 0), 6, 600)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = (4.6, -6.4, 2.1)
    direction = Vector((-0.4, 0, 1.15)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    bpy.ops.render.render(write_still=True)


def export(path: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=False,
        export_apply=True,
        export_yup=True,
        export_extras=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--preview")
    args = parser.parse_args(argv)
    reset_scene()
    build()
    export(args.out)
    if args.preview:
        preview(args.preview)
    tris = sum(len(o.data.loop_triangles) if (o.data.calc_loop_triangles() or True) else 0
               for o in COLLECTION.objects if o.type == "MESH")
    print(f"objects={len(COLLECTION.objects)} meshes={len(bpy.data.meshes)} triangles~{tris}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    main(argv)
