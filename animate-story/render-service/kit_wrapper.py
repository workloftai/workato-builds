# animate-kit wrapper for the render service.
# The service builds scene.py = PREAMBLE + validated STORY BODY + TAIL and runs it on the Mac Studio:
#   Blender -b -P scene.py -- stills <pct> [f1,f2,...]   -> out/still_####.png (4 evenly spaced frames if none given)
#   Blender -b -P scene.py -- anim <pct>                  -> out/f_####.png
# Helpers are lifted verbatim from ~/animate-kit/scene.py (mat, key, keyv, smooth, cyl, box, curved_label,
# plane, pop, unpop, cyc, area) plus a few service helpers (set_length, camera, text3d, default_lights).
# Phase 2 adds a fixed STAGE (front camera, backdrop, light rig) and high-level pieces (card, label, badge, arrow,
# icon_agent, icon_db) + animation helpers (appear, disappear, move, recolour, dim, pulse, breathe) in seconds.
# Using any stage piece locks the stage: camera()/default_lights()/cyc()/area()/set_background() become no-ops.
# img_mat / swap_mat are NOT exposed in Phase 1: they need textures from make_tex.py, which the service does not ship.

PREAMBLE = r'''
import bpy, bmesh, math, sys, os
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["stills", "50"]
MODE = ARGS[0]
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
FPS = 25
END_S = 4.0
MAX_S = 34.0   # Phase 4: 34 s so a looping story has room for its reset beat


def F(s):
    return int(round(s * FPS)) + 1


def hexrgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*c, a)


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, F(END_S)
enames = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in enames else "BLENDER_EEVEE_NEXT"
ee = sc.eevee
for attr, val in (("use_raytracing", True), ("taa_render_samples", 48), ("use_shadows", True),
                  ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("use_fast_gi", True)):
    try:
        setattr(ee, attr, val)
    except Exception:
        pass
try:
    ee.ray_tracing_options.resolution_scale = "2"
except Exception:
    pass
sc.view_settings.view_transform = "Standard"
sc.view_settings.exposure = -0.1
sc.render.resolution_x, sc.render.resolution_y = 1600, 950
sc.render.film_transparent = False

w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = hexrgb("#e6fbfb"); bg.inputs[1].default_value = 0.4


def set_length(seconds):
    """Set the animation length in seconds (max 34)."""
    global END_S
    END_S = max(0.5, min(float(seconds), MAX_S))
    sc.frame_start, sc.frame_end = 1, F(END_S)


def set_background(col, strength=0.4):
    if _STAGE["on"]:
        return _blocked("set_background")
    bg.inputs[0].default_value = col; bg.inputs[1].default_value = strength


def mat(name, col, rough=0.5, emit=None, estr=0.0, trans=0.0, alpha=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = col
    p.inputs["Roughness"].default_value = rough
    if trans:
        p.inputs["Transmission Weight"].default_value = trans
        p.inputs["IOR"].default_value = 1.45
        try:
            m.surface_render_method = "DITHERED"; m.use_raytrace_refraction = True
        except Exception:
            pass
    if emit is not None:
        p.inputs["Emission Color"].default_value = emit
        p.inputs["Emission Strength"].default_value = estr
    if alpha is not None:
        p.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"; m.use_backface_culling = False
        except Exception:
            pass
    return m


def key(datapath_owner, path, frame, value, index=-1):
    # tolerant: a full vector with an index means "set the whole vector" (common AI mistake)
    if index >= 0 and isinstance(value, (tuple, list)):
        index = -1
    if index < 0:
        setattr(datapath_owner, path, value)
    else:
        getattr(datapath_owner, path)[index] = value
    datapath_owner.keyframe_insert(path, frame=frame, index=index)


def keyv(sock, frame, value):
    sock.default_value = value
    sock.keyframe_insert("default_value", frame=frame)


def smooth(o, ang=0.6):
    bpy.context.view_layer.objects.active = o
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    o.select_set(True)
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=ang)
    except Exception:
        bpy.ops.object.shade_smooth()


def cyl(name, r, h, loc, m, verts=96, bevel=0.0, segs=4):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=(loc[0], loc[1], loc[2] + h / 2))
    o = bpy.context.object; o.name = name; o.data.materials.append(m)
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = segs; b.limit_method = "ANGLE"
    smooth(o)
    return o


def box(name, size, loc, m, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name; o.scale = size; o.data.materials.append(m)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 3
    smooth(o)
    return o


def curved_label(name, r, ang_deg, h, loc, m, segs=48):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    a0 = math.radians(-90 - ang_deg / 2); a1 = math.radians(-90 + ang_deg / 2)
    rows = []
    for i in range(segs + 1):
        a = a0 + (a1 - a0) * i / segs
        x, y = r * math.cos(a), r * math.sin(a)
        rows.append((bm.verts.new((x, y, -h / 2)), bm.verts.new((x, y, h / 2)), i / segs))
    uv = bm.loops.layers.uv.new()
    for i in range(segs):
        (b0, t0, u0), (b1, t1, u1) = rows[i], rows[i + 1]
        f = bm.faces.new((b0, b1, t1, t0))
        for lp, co in zip(f.loops, ((u0, 0), (u1, 0), (u1, 1), (u0, 1))):
            lp[uv].uv = co
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    return o


def plane(name, w_, h_, loc, rot, m):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name; o.scale = (w_, h_, 1); o.data.materials.append(m)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return o


def pop(o, s, base=1.0, over=1.12, dur=0.45):
    o.scale = (0, 0, 0); o.keyframe_insert("scale", frame=1)
    o.keyframe_insert("scale", frame=F(s))
    o.scale = (base * over,) * 3; o.keyframe_insert("scale", frame=F(s + dur * 0.65))
    o.scale = (base,) * 3; o.keyframe_insert("scale", frame=F(s + dur))


def unpop(o, s, base=1.0, dur=0.3):
    o.scale = (base,) * 3; o.keyframe_insert("scale", frame=F(s))
    o.scale = (0, 0, 0); o.keyframe_insert("scale", frame=F(s + dur))


def empty(name, loc=(0, 0, 0)):
    """An empty to parent parts to (children are local to it: obj.parent = root)."""
    e = bpy.data.objects.new(name, None); bpy.context.collection.objects.link(e); e.location = loc
    return e


def cyc(col="#e3fbfb"):
    """Kit cyclorama backdrop (curved floor-to-wall sweep)."""
    if _STAGE["on"]:
        return _blocked("cyc")
    me = bpy.data.meshes.new("cyc"); bm = bmesh.new()
    prof = [(-20, -0.12)]
    R = 4.0; y0 = 5.0
    for i in range(17):
        a = math.radians(-90 + 90 * i / 16)
        prof.append((y0 + R * math.cos(a), -0.12 + R + R * math.sin(a)))
    prof.append((y0 + R, 18))
    ring = []
    for x in (-30, 30):
        ring.append([bm.verts.new((x, y, z)) for (y, z) in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((ring[0][i], ring[1][i], ring[1][i + 1], ring[0][i + 1]))
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("cyc", me); bpy.context.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    o.data.materials.append(mat("cycM", hexrgb(col), 0.9))
    return o


def area(name, loc, rot, size, energy, col=(1, 1, 1)):
    if _STAGE["on"]:
        return _blocked("area")
    L = bpy.data.lights.new(name, "AREA"); L.size = size; L.energy = energy; L.color = col
    o = bpy.data.objects.new(name, L); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]
    return L


def default_lights():
    """Kit key / fill / rim / top area rig."""
    if _STAGE["on"]:
        return _blocked("default_lights")
    area("key", (-4.5, -7.5, 7.5), (48, 0, -30), 4.0, 1000, (1, 0.97, 0.93))
    area("fill", (8.5, -6.0, 3.0), (75, 0, 50), 7.0, 220, (0.9, 0.97, 1.0))
    area("rim", (1.7, 4.0, 7.0), (-45, 0, 180), 5.0, 500, (0.8, 1.0, 1.0))
    area("top", (1.7, -1.5, 8.5), (0, 0, 0), 4.0, 120)


def camera(keys=None, lens=42, fstop=4.0):
    """Track-To camera with DoF. keys = [(seconds, cam_loc, target_loc), ...]."""
    if _STAGE["on"]:
        return _blocked("camera")
    keys = keys or [(0.0, (0.0, -14.0, 3.2), (0.0, 0, 1.6))]
    cam_d = bpy.data.cameras.new("cam"); cam_d.lens = lens
    cam_d.dof.use_dof = True; cam_d.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new("cam", cam_d); bpy.context.collection.objects.link(cam); sc.camera = cam
    tgt = bpy.data.objects.new("tgt", None); bpy.context.collection.objects.link(tgt)
    cam_d.dof.focus_object = tgt
    tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
    for s, cl, tl in keys:
        cam.location = cl; cam.keyframe_insert("location", frame=F(s))
        tgt.location = tl; tgt.keyframe_insert("location", frame=F(s))
    return cam


def text3d(name, body, loc, size, m, extrude=0.02, rot=(90, 0, 0), align="CENTER"):
    """Extruded 3D text (Blender's built-in font), facing the camera (-Y) by default."""
    cu = bpy.data.curves.new(name, "FONT"); cu.body = str(body)[:200]; cu.size = size; cu.extrude = extrude
    cu.align_x = align; cu.align_y = "CENTER"
    if _FONT["f"] is not None:
        cu.font = _FONT["f"]
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]; o.data.materials.append(m)
    return o


# ==================== STAGE (Phase 2: fixed Workato house-style set) ====================
# World axes on the stage: x = left/right, z = up/down, y = depth (negative y = towards the camera).
# The camera looks straight along +Y at the origin: no tilt, no zoom. Everything lives on the y=0 plane.
# SAFE FRAME: x -6..6, z -3.4..3.4. Helpers clamp anything outside it and print RR_WARN.
SAFE_X, SAFE_Z = 6.0, 3.4
PALETTE = {"white": "#ffffff", "ink": "#04141a", "teal": "#0fbdb8", "deep": "#009799", "orange": "#FE5E27",
           "grey": "#8fa3a8", "mint": "#c4f1ef", "bg": "#e3fbfb", "cyan": "#e3fbfb", "green": "#0fbdb8",
           "red": "#E8402A", "rogue": "#E8402A", "black": "#04141a", "gray": "#8fa3a8",
           # Phase 5 accent colours (actor liveries / card stripes / tags; one per source system)
           "blue": "#2457c9", "lime": "#cfe24a", "sky": "#1b96d4", "gold": "#e9a90f", "leaf": "#43b649",
           "purple": "#6a5acd", "pink": "#d6457b", "amber": "#ff9a3d", "navy": "#1d3a8a"}
_STAGE = {"on": False, "cam": None}
_FONT = {"f": None, "reg": None, "med": None, "bold": None, "name": None}
# Phase 5: house font = Figtree (the hand-made airport's Google font), installed on the Mac Studio in
# ~/animate-fonts and ~/Library/Fonts. f = SemiBold (headline, labels, tags), reg = Regular (subtitle), med = Medium,
# bold = Bold. Falls back to Arial Bold, then Blender's built-in font, if a file is missing.
def _font_try(paths):
    for _fp in paths:
        try:
            return bpy.data.fonts.load(_fp, check_existing=True)
        except Exception:
            pass
    return None
_FDIRS = [os.path.expanduser(_d) for _d in ("~/animate-fonts", "~/Library/Fonts", "/Library/Fonts")]
for _k, _w in (("f", "SemiBold"), ("reg", "Regular"), ("med", "Medium"), ("bold", "Bold")):
    _FONT[_k] = _font_try([f"{_d}/Figtree-{_w}.ttf" for _d in _FDIRS])
if _FONT["f"] is not None:
    _FONT["name"] = "Figtree"
else:
    _FONT["f"] = _font_try(["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"])
    _FONT["name"] = "Arial Bold" if _FONT["f"] is not None else "builtin"
for _k in ("reg", "med", "bold"):
    if _FONT[_k] is None:
        _FONT[_k] = _FONT["f"]
print("RR_FONT", _FONT["name"])
_MAIN = {}     # root name -> [materials recoloured by recolour()]
_LBL = {}      # root name -> [label materials that follow the body's contrast]
_COL = {}      # material name -> current hex
_POS = {}      # root name -> (x, z) latest
_SIZE = {}     # root name -> (half_w, half_h) for the safe-frame clamp
_KIND = {}     # root name -> "arrow" | "card" | ...
_TMAX = {"t": 0.0}
_VIS = {}      # root name -> visible after the latest appear/disappear call
_APPEARED = set()
_BREATHE = []  # (obj, t0) applied in the tail once the length is final
_PREFADE = {}  # root name -> {material: hex} before disappear() faded it (restored if it appears again)
_EXTRA = {}    # root name -> secondary glowing materials that dim() dulls (robot eyes)
_DIMMED = {}
_MOVEEND = {}  # root name -> end time of its latest move() (breathe starts after it)
_PINS = {}     # piece name -> [badges pinned to it]
_GONE = {}     # root name -> time its latest disappear() finishes
_PINOFF = {}   # pinned badge name -> (dx, dz) corner offset on its piece (chosen so it never lands on another piece)
_ROGUE = {}    # root name -> its rogue cross badge (flag_rogue)
STAGE_Y_BACK = 0.6
_OBSTACLE_SKIP = ("pinned", "arrow", "runway")


def _warn(msg):
    print("RR_WARN", msg)


def _blocked(fn):
    _warn(f"{fn}() ignored: the stage owns camera, lights and backdrop")
    return None


def _t(t):
    t = max(0.0, float(t))
    _TMAX["t"] = max(_TMAX["t"], t)
    return t


def _hex(c):
    if isinstance(c, (tuple, list)):
        return "#%02x%02x%02x" % tuple(int(max(0, min(1, v)) * 255) for v in c[:3])
    s = str(c).strip()
    h = PALETTE.get(s.lower(), s)
    if not (h.startswith("#") and len(h) == 7):
        _warn(f"unknown colour {c!r}, using ink")
        h = PALETTE["ink"]
    return h.lower()


def _light(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.62


def _on(h):
    return PALETTE["ink"] if _light(h) else "#ffffff"


def _lift(h):
    """White pieces get a small emission lift so they read white on the cyan set."""
    return 0.22 if min(int(h[i:i + 2], 16) for i in (1, 3, 5)) > 230 else 0.0


def _sm(name, col, rough=0.5, glow=None):
    h = _hex(col)
    g = _lift(h) if glow is None else glow
    m = mat(name, hexrgb(h), rough, emit=hexrgb(h), estr=g)
    _COL[m.name] = h
    return m


def _clamp(name, x, z, hw, hh):
    x, z = float(x), float(z)
    lx, lz = max(0.0, SAFE_X - hw), max(0.0, SAFE_Z - hh)
    cx, cz = max(-lx, min(lx, x)), max(-lz, min(lz, z))
    if (cx, cz) != (x, z):
        _warn(f"{name} at ({x:.2f},{z:.2f}) clamped to ({cx:.2f},{cz:.2f}) to stay inside the safe frame")
    return cx, cz


def _root(name, x, z, hw, hh, kind):
    stage()
    x, z = _clamp(name, x, z, hw, hh)
    r = empty(name, (x, 0.0, z))
    _POS[r.name] = (x, z); _SIZE[r.name] = (hw, hh); _KIND[r.name] = kind
    _MAIN[r.name] = []; _LBL[r.name] = []
    return r


def _child(o, r):
    o.parent = r
    return o


def _rbox(name, size, loc, m, bevel):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name; o.scale = size; o.data.materials.append(m)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 5; b.limit_method = "NONE"
    smooth(o, 1.0)
    return o


def _disc(name, r, depth, loc, m, verts=64):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc,
                                        rotation=(math.radians(90), 0, 0))
    o = bpy.context.object; o.name = name; o.data.materials.append(m)
    b = o.modifiers.new("bev", "BEVEL"); b.width = min(0.04, depth / 3); b.segments = 3; b.limit_method = "ANGLE"
    smooth(o, 0.8)
    return o


def _text(name, body, loc, size, m, maxw=None, maxh=None):
    cu = bpy.data.curves.new(name, "FONT"); cu.body = str(body)[:80]; cu.size = size; cu.extrude = 0.012
    cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.space_line = 0.9
    if _FONT["f"] is not None:
        cu.font = _FONT["f"]
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (math.radians(90), 0, 0); o.data.materials.append(m)
    o.visible_shadow = False
    if maxw or maxh:
        bpy.context.view_layer.update()
        w_, h_ = o.dimensions.x, o.dimensions.y
        k = 1.0
        if maxw and w_ > maxw:
            k = min(k, maxw / w_)
        if maxh and h_ > maxh:
            k = min(k, maxh / h_)
        cu.size = size * k
    return o


def stage():
    """Build the fixed stage once: front camera, backdrop, light rig. Called automatically by the helpers."""
    if _STAGE["on"]:
        return _STAGE["cam"]
    for o in list(bpy.data.objects):
        if o.type in ("CAMERA", "LIGHT") or o.name.startswith("cyc"):
            bpy.data.objects.remove(o, do_unlink=True)
    _STAGE["on"] = True
    bg.inputs[0].default_value = hexrgb("#eafcfc"); bg.inputs[1].default_value = 0.4
    # backdrop wall behind the y=0 plane
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, STAGE_Y_BACK, 0), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.object; wall.name = "stage_wall"; wall.scale = (60, 40, 1)
    wall.data.materials.append(mat("stage_wallM", hexrgb(PALETTE["bg"]), 0.95, emit=hexrgb(PALETTE["bg"]), estr=0.2))
    # Phase 6: a subtle designed FRAME for the play area: a slightly lighter rounded panel with a thin cool-teal rim
    # (below the title band, inside the safe frame), so stage stories read as a composed board, not floating pieces.
    _pm = mat("stage_panelM", hexrgb("#f2fefe"), 0.95, emit=hexrgb("#f2fefe"), estr=0.28)
    _rm = mat("stage_panel_rimM", hexrgb("#bfe6e6"), 0.9, emit=hexrgb("#bfe6e6"), estr=0.1)
    for _nm, _hx, _hz, _rr, _yy, _m in (("stage_panel_rim", 6.48, 3.48, 0.46, STAGE_Y_BACK - 0.03, _rm),
                                         ("stage_panel", 6.45, 3.45, 0.43, STAGE_Y_BACK - 0.05, _pm)):
        _o = _poly_slab(_nm, _rrect_path(0.0, 0.0, _hx, _hz, _rr, 10), 0.0, 0.01, _m)
        _o.rotation_euler = (math.radians(90), 0, 0); _o.location = (0.0, _yy, -0.13)
        _o.visible_shadow = False
    # front camera: along +Y, no tilt; frame is ~13.8 x 8.2 world units at y=0
    cd = bpy.data.cameras.new("stage_cam"); cd.lens = 60; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36
    cam = bpy.data.objects.new("stage_cam", cd); bpy.context.collection.objects.link(cam)
    cam.location = (0, -23.0, 0); cam.rotation_euler = (math.radians(90), 0, 0)
    sc.camera = cam; _STAGE["cam"] = cam
    # light rig: one soft sun from upper-left-front (crisp short shadows) + world ambient + soft front fill
    sd = bpy.data.lights.new("stage_sun", "SUN"); sd.energy = 1.85; sd.angle = math.radians(9)
    sun = bpy.data.objects.new("stage_sun", sd); bpy.context.collection.objects.link(sun)
    sun.rotation_euler = Vector((0.35, 1.0, -0.62)).to_track_quat("-Z", "Y").to_euler()
    fd = bpy.data.lights.new("stage_fill", "AREA"); fd.energy = 450; fd.size = 14; fd.color = (0.96, 1.0, 1.0)
    fill = bpy.data.objects.new("stage_fill", fd); bpy.context.collection.objects.link(fill)
    fill.location = (2.0, -14.0, 1.0); fill.rotation_euler = (math.radians(90), 0, 0)
    return cam


# ---------- high-level pieces (all face the camera, all return a root you can animate) ----------
def card(name, x, z, w=2.6, h=1.5, col="white", label=None, size=0.46, accent=None):
    """Raised rounded card on the y=0 plane, optional readable label on its face. Phase 5: accent='sky' (any colour)
    adds a coloured stripe along the top edge (the source system's colour); it keeps that colour when the card recolours."""
    w, h = max(0.5, min(float(w), 11.5)), max(0.4, min(float(h), 6.5))
    r = _root(name, x, z, w / 2, h / 2, "card")
    hx = _hex(col)
    m = _sm(name + "_M", hx, 0.45)
    _child(_rbox(name + "_body", (w, 0.26, h), (0, 0, 0), m, min(0.12, w / 6, h / 6)), r)
    _MAIN[r.name].append(m)
    if accent:
        am = _sm(name + "_accM", accent, 0.4, glow=0.15)
        _child(_rbox(name + "_acc", (w * 0.86, 0.06, 0.14), (0, -0.14, h / 2 - 0.13), am, 0.03), r)
    if label:
        label = str(label)
        if " " in label.strip() and "\n" not in label and len(label) * size * 0.55 > w * 0.84 * 1.25:
            ws = label.split(); best = None
            for i in range(1, len(ws)):
                a, b = " ".join(ws[:i]), " ".join(ws[i:])
                if best is None or max(len(a), len(b)) < max(len(best[0]), len(best[1])):
                    best = (a, b)
            label = best[0] + "\n" + best[1]
        lm = _sm(name + "_lblM", _on(hx), 0.6, glow=0.0)
        _child(_text(name + "_lbl", label, (0, -0.15, 0), size, lm, maxw=w * 0.84, maxh=h * 0.72), r)
        _LBL[r.name].append(lm)
    return r


def label(name, text, x, z, size=0.4, col="ink"):
    """Text facing the camera, sitting just in front of the backdrop."""
    size = max(0.15, min(float(size), 1.2))
    est = max(1, len(str(text))) * size * 0.32
    r = _root(name, x, z, est, size * 0.6, "label")
    m = _sm(name + "_M", col, 0.6, glow=0.0)
    _child(_text(name + "_txt", text, (0, -0.05, 0), size, m, maxw=SAFE_X * 2 - 0.2), r)
    _MAIN[r.name].append(m)
    return r


def badge(name, kind="tick", x=0.0, z=0.0, col=None, r=0.45, on=None):
    """Round badge with a white symbol: kind = tick | cross | warn | lock | pause.
    on=piece pins it to that piece's top-right corner (x, z ignored): it then follows move/disappear of the piece."""
    kind = str(kind).lower()
    if on is not None:
        hw, hh = _SIZE.get(on.name, (0.6, 0.6))
        ox, oz = _POS.get(on.name, (on.location.x, on.location.z))
        dx, dz = (hw - 0.1, hh - 0.1) if _KIND.get(on.name) in ("card", "label") else (hw * 0.95, hh * 0.95)
        x, z = ox + dx, oz + dz
    if col is None:
        col = {"tick": "teal", "cross": "orange", "warn": "orange", "lock": "ink", "pause": "ink"}.get(kind, "teal")
    rad = max(0.2, min(float(r), 1.2))
    root = _root(name, ox if on is not None else x, oz if on is not None else z, rad, rad, "badge")
    m = _sm(name + "_M", col, 0.35)
    _child(_disc(name + "_disc", rad, 0.2, (0, -0.25, 0), m), root)
    _MAIN[root.name].append(m)
    s = _sm(name + "_symM", "#ffffff", 0.5)
    k = rad / 0.42
    y = -0.37
    def bar(nm, sx, sz, lx, lz, rot=0.0):
        o = _rbox(name + nm, (sx * k, 0.06, sz * k), (lx * k, y, lz * k), s, 0.015)
        o.rotation_euler = (0, math.radians(rot), 0)
        return _child(o, root)
    if kind == "tick":
        bar("_t1", 0.09, 0.24, -0.1, -0.04, -45)
        bar("_t2", 0.09, 0.44, 0.08, 0.04, 35)
    elif kind == "cross":
        bar("_x1", 0.09, 0.48, 0, 0, 45)
        bar("_x2", 0.09, 0.48, 0, 0, -45)
    elif kind == "pause":
        bar("_p1", 0.1, 0.34, -0.09, 0)
        bar("_p2", 0.1, 0.34, 0.09, 0)
    elif kind == "warn":
        bar("_w1", 0.1, 0.32, 0, 0.07)
        bar("_w2", 0.1, 0.1, 0, -0.2)
    elif kind == "lock":
        bar("_l1", 0.36, 0.26, 0, -0.08)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.11 * k, minor_radius=0.035 * k, location=(0, y + 0.01, 0.07 * k),
                                         rotation=(math.radians(90), 0, 0), major_segments=40, minor_segments=10)
        t = bpy.context.object; t.name = name + "_l2"; t.data.materials.append(s); smooth(t, 1.0); _child(t, root)
    else:
        _warn(f"badge kind {kind!r} unknown (tick|cross|warn|lock|pause)")
    if on is not None:
        root.parent = on
        root.location = (dx, -0.05, dz)
        _PINOFF[root.name] = (dx, dz)
        _KIND[root.name] = "pinned"
        _PINS.setdefault(on.name, []).append(root)
    return root


def arrow(name, x1, z1, x2, z2, col="ink", thick=0.09):
    """Straight arrow from (x1,z1) to (x2,z2); appear() grows it from the start point."""
    x1, z1 = _clamp(name, x1, z1, 0, 0)
    x2, z2 = _clamp(name, x2, z2, 0, 0)
    L = max(0.3, math.hypot(x2 - x1, z2 - z1))
    stage()
    r = empty(name, (x1, -0.05, z1))
    r.rotation_euler = (0, -math.atan2(z2 - z1, x2 - x1), 0)
    _POS[r.name] = (x1, z1); _SIZE[r.name] = (0, 0); _KIND[r.name] = "arrow"; _MAIN[r.name] = []; _LBL[r.name] = []
    r["rr_len"] = L
    m = _sm(name + "_M", col, 0.5)
    head = min(0.42, L * 0.4)
    _child(_rbox(name + "_shaft", (L - head * 0.9, thick * 1.2, thick), ((L - head * 0.9) / 2, 0, 0), m, thick / 3), r)
    bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=head * 0.62, depth=thick * 1.2, location=(L - head * 0.62, 0, 0),
                                        rotation=(math.radians(90), math.radians(90), 0))
    hd = bpy.context.object; hd.name = name + "_head"; hd.data.materials.append(m); _child(hd, r)
    _MAIN[r.name].append(m)
    return r


def icon_agent(name, x, z, col="ink", s=1.25):
    """Recognisable AI agent: rounded robot head with eyes + antenna, shoulders. ~1.3 x 1.8 units at s=1."""
    s = max(0.4, min(float(s), 2.0))
    r = _root(name, x, z, 0.7 * s, 0.95 * s, "agent")
    m = _sm(name + "_M", col, 0.45)
    e = _sm(name + "_eyeM", "#ffffff", 0.4, glow=0.3)
    _EXTRA[r.name] = [e]
    _child(_rbox(name + "_head", (1.1 * s, 0.4 * s, 0.82 * s), (0, -0.1, 0.18 * s), m, 0.14 * s), r)
    for i, ex in enumerate((-0.24, 0.24)):
        _child(_disc(name + f"_eye{i}", 0.11 * s, 0.06, (ex * s, -0.1 - 0.2 * s - 0.015, 0.2 * s), e, 32), r)
    _child(_rbox(name + "_ant", (0.07 * s, 0.07 * s, 0.26 * s), (0, -0.1, 0.71 * s), m, 0.02), r)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11 * s, location=(0, -0.1, 0.88 * s), segments=24, ring_count=12)
    b = bpy.context.object; b.name = name + "_ball"; b.data.materials.append(m); smooth(b, 1.0); _child(b, r)
    _child(_rbox(name + "_body", (1.36 * s, 0.4 * s, 0.5 * s), (0, -0.1, -0.62 * s), m, 0.17 * s), r)
    _MAIN[r.name].append(m)
    return r


def icon_db(name, x, z, col="teal", s=1.25):
    """Database: three stacked slices, top tilted towards the camera so it reads as a cylinder. ~1.6 x 1.5 units."""
    s = max(0.4, min(float(s), 2.0))
    r = _root(name, x, z, 0.8 * s, 0.85 * s, "db")
    tilt = empty(name + "_tilt", (0, 0, 0)); tilt.parent = r; tilt.rotation_euler = (math.radians(18), 0, 0)
    m = _sm(name + "_M", col, 0.4)
    band = _sm(name + "_bandM", "#ffffff", 0.5)
    for i in range(3):
        zc = (-0.46 + i * 0.46) * s
        bpy.ops.mesh.primitive_cylinder_add(vertices=72, radius=0.75 * s, depth=0.4 * s, location=(0, 0, zc))
        o = bpy.context.object; o.name = name + f"_s{i}"; o.data.materials.append(m)
        bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.05 * s; bv.segments = 3; bv.limit_method = "ANGLE"
        smooth(o, 0.8); o.parent = tilt
        if i < 2:
            bpy.ops.mesh.primitive_cylinder_add(vertices=72, radius=0.72 * s, depth=0.06 * s, location=(0, 0, zc + 0.23 * s))
            q = bpy.context.object; q.name = name + f"_g{i}"; q.data.materials.append(band); smooth(q, 0.8); q.parent = tilt
    _MAIN[r.name].append(m)
    return r


# ---------- layout grid (positions come from here, never hand-typed numbers) ----------
# Columns: L / C / R are the three main columns (x = -4.2, 0, 4.2): any piece fits in any of them without touching
# its neighbour. L2 / R2 (x = -2.1, 2.1) are the in-between columns, ONLY for small pieces (badge, short label,
# card w <= 1.4) or when the neighbouring main columns are empty in that row.
# Rows: top / mid / bottom (z = 2.2, 0, -2.2); head (z = 3.0) is for a heading label only.
GRID_X = {"L": -4.2, "L2": -2.1, "C": 0.0, "R2": 2.1, "R": 4.2}
GRID_Z = {"head": 3.0, "top": 2.2, "mid": 0.0, "bottom": -2.2}


def slot(col="C", row="mid"):
    """(x, z) of a grid slot: col L | L2 | C | R2 | R, row head | top | mid | bottom.
    Use it to create pieces: card('a', *slot('L', 'mid'), label='Ask'), or move(obj, t0, t1, *slot('R', 'top'))."""
    c, r = str(col).upper(), str(row).lower()
    if c.lower() in GRID_Z and r not in GRID_X:   # slot('mid') or slot('top', 'L'): a row name given first
        c, r = (r.upper() if r.upper() in GRID_X else "C"), c.lower()
    if c not in GRID_X:
        _warn(f"slot column {col!r} unknown (L|L2|C|R2|R), using C"); c = "C"
    if r not in GRID_Z:
        _warn(f"slot row {row!r} unknown (head|top|mid|bottom), using mid"); r = "mid"
    return GRID_X[c], GRID_Z[r]


def place(obj, col="C", row="mid"):
    """Snap a piece to a grid slot BEFORE it appears (no animation). After it has appeared, use move()+slot()."""
    if _KIND.get(obj.name) == "pinned":
        _warn(f"place: {obj.name} is pinned to a piece, ignored")
        return obj
    x, z = slot(col, row)
    hw, hh = _SIZE.get(obj.name, (0, 0))
    x, z = _clamp(obj.name, x, z, hw, hh)
    obj.location = (x, obj.location.y, z)
    _POS[obj.name] = (x, z)
    return obj


def settle_row(objs, t, row="mid", dur=1.4, hold=True, clear=True):
    """Final hold: glide the given pieces (in the order listed: left to right) into one centred row with equal gaps, starting
    at t over dur seconds, then (hold=True) a calm breathe. Pinned badges ride along; hidden pieces and arrows are
    skipped. clear=True (default): every OTHER visible piece (labels, arrows, free badges, pieces not listed) exits
    with disappear() at t, so the finale is only the listed pieces (runways stay as ground)."""
    z = GRID_Z.get(str(row).lower(), 0.0)
    for o_ in objs:   # Phase 5: the hub agent in the resolved finale wears teal too (rule: teal = resolved)
        if o_ is not None and _KIND.get(o_.name) == "agent" and _VIS.get(o_.name) is not False and _COL.get(o_.name + "_M", "") != PALETTE["teal"]:
            recolour(o_, t + 0.2, "teal")
    if clear:
        names = {o.name for o in objs}
        k = 0
        for o, v in list(_VIS.items()):
            if not v or o in names or _KIND.get(o) in ("pinned", "runway"):
                continue
            ob = bpy.data.objects.get(o)
            if ob is not None:
                disappear(ob, t + 0.05 * k); k += 1
        if k:
            _warn(f"settle_row: cleared {k} piece(s) not in the final row")
    keep = []
    for o in objs:
        if _KIND.get(o.name) in ("pinned", "arrow"):
            _warn(f"settle_row: {o.name} is a {_KIND.get(o.name)} piece, skipped"); continue
        if _VIS.get(o.name, True) is False:
            _warn(f"settle_row: {o.name} is hidden at {t}s, skipped"); continue
        keep.append(o)
    if not keep:
        return objs
    # Phase 2d: the row follows the LIST order (list them left to right; put the anchor in the middle)
    widths = [2 * _SIZE.get(o.name, (0.6, 0.6))[0] for o in keep]
    room = 2 * SAFE_X - 0.4
    gap = 1.6 if len(keep) == 1 else min(1.6, (room - sum(widths)) / (len(keep) - 1))
    if gap < 0.4:
        _warn(f"settle_row: {len(keep)} pieces are too wide for one row (gap {gap:.2f}); use fewer or smaller pieces")
        gap = max(gap, 0.2)
    total = sum(widths) + gap * (len(keep) - 1)
    x = -total / 2
    for o, wd in zip(keep, widths):
        _move(o, t, t + dur, x + wd / 2, z, False)
        x += wd + gap
    if hold:
        for i, o in enumerate(keep):
            breathe(o, t + dur + 0.15 + 0.12 * i, 0.04)
    return objs


def _boxes_hit(a, b, gap=0.4):
    (ax, az), (aw, ah) = _POS[a], _SIZE.get(a, (0, 0))
    (bx, bz), (bw, bh) = _POS[b], _SIZE.get(b, (0, 0))
    return abs(ax - bx) < aw + bw + gap and abs(az - bz) < ah + bh + gap


def _free_spot(obj, t):
    """Layout guard on a piece's FIRST appear(). If it would overlap a piece visible at t:
    1) make room: when its row has a free main column (L/C/R), the pieces between that column and the wanted one glide
       one column over (0.7 s, after any exit in progress) and the newcomer pops in at its wanted slot, a bit later;
    2) else move the newcomer to the nearest free slot (same row first, main columns first, then other rows).
    Returns the (possibly later) appear time."""
    # Phase 2d: pieces already on stage NEVER relocate (anchors like a tower/hub keep their slot); only the newcomer
    # is placed in the nearest free slot. The old "make room" shuffle moved anchors between beats.
    n = obj.name
    if _KIND.get(n) in _OBSTACLE_SKIP or n not in _POS:
        return t
    others = _obstacles(n, extra_skip=(_BEFORE[n][0].name,) if n in _BEFORE else ())
    if not any(_boxes_hit(n, o) for o in others):
        return t
    x0, z0 = _POS[n]
    if _nearest_free(obj, x0, z0, others, "appear"):
        return t
    _warn(f"layout: {n} overlaps a visible piece and no free slot was found")
    return t


def _obstacles(n, extra_skip=()):
    """Names of pieces visible right now that another piece must not overlap (not pins, arrows, runways)."""
    return [o for o, v in _VIS.items() if v and o != n and o in _POS and o not in extra_skip
            and _KIND.get(o) not in _OBSTACLE_SKIP]


def _nearest_free(obj, x0, z0, others, why, keyed=False):
    """Put obj in the free grid slot nearest (x0, z0): same row first, main columns before L2/R2. Returns the slot
    (x, z) or None. keyed=False sets its rest location (before it appears); keyed=True only updates _POS."""
    n = obj.name
    hw, hh = _SIZE.get(n, (0, 0))
    for _ri, _inb, _d, c, r in sorted(
            (ri, c in ("L2", "R2"), abs(GRID_X[c] - x0), c, r)
            for ri, r in enumerate(sorted(("top", "mid", "bottom"), key=lambda r: abs(GRID_Z[r] - z0)))
            for c in ("L", "C", "R", "L2", "R2")):
        x, z = _clamp(n, GRID_X[c], GRID_Z[r], hw, hh)
        _POS[n] = (x, z)
        if not any(_boxes_hit(n, o) for o in others):
            if not keyed:
                obj.location = (x, obj.location.y, z)
            _warn(f"layout ({why}): {n} would overlap a visible piece at ({x0:.1f},{z0:.1f}); used free slot {c}/{r}")
            return (x, z)
    _POS[n] = (x0, z0)
    return None


def _place_pin(b):
    """Pick the corner of its piece where a pinned badge does not land on another visible piece
    (top-right, top-left, bottom-right, bottom-left). Called on the badge's appear()."""
    p = b.parent
    if p is None or b.name not in _PINOFF:
        return
    dx, dz = _PINOFF[b.name]
    px, pz = _POS.get(p.name, (p.location.x, p.location.z))
    rad = _SIZE.get(b.name, (0.45, 0.45))[0]
    others = _obstacles(b.name, extra_skip=(p.name,))
    for sx, sz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx, cz = px + sx * dx, pz + sz * dz
        hit = any(abs(cx - _POS[o][0]) < rad + _SIZE.get(o, (0, 0))[0] + 0.1 and
                  abs(cz - _POS[o][1]) < rad + _SIZE.get(o, (0, 0))[1] + 0.1 for o in others)
        out = abs(cx) + rad > SAFE_X or abs(cz) + rad > SAFE_Z
        if not hit and not out:
            if (sx, sz) != (1, 1):
                _warn(f"badge: {b.name} moved to another corner of {p.name} so it does not land on another piece")
            b.location = (sx * dx, b.location.y, sz * dz)
            return
    _warn(f"badge: {b.name} touches another piece on every corner of {p.name}")


# ---------- airport building blocks (generic, any story can use them) ----------
def icon_plane(name, x, z, col="ink", s=1.0, facing="right"):
    """Side-view airliner (fuselage, wing, tail fin, engine), ~2.6 wide x 1.1 tall at s=1, nose to `facing`."""
    s = max(0.4, min(float(s), 2.0))
    r = _root(name, x, z, 1.3 * s, 0.6 * s, "plane")
    m = _sm(name + "_M", col, 0.4)
    win = _sm(name + "_winM", "#ffffff", 0.4, glow=0.3)
    _EXTRA[r.name] = [win]
    d = -1.0 if str(facing).lower().startswith("l") else 1.0
    _FACING[r.name] = d
    # fuselage: lofted rings along x (round nose, tail tapering up), built with bmesh
    me = bpy.data.meshes.new(name + "_fusM"); bm = bmesh.new()
    R, half, N, K = 0.27 * s, 1.2 * s, 26, 24
    rings = []
    for i in range(N + 1):
        u = -1 + 2 * i / N                       # -1 tail .. +1 nose (in facing direction)
        if u > 0.55:
            f = math.sqrt(max(0.0, 1 - ((u - 0.55) / 0.45) ** 2)); dz = 0.0
        elif u < -0.35:
            k = (-0.35 - u) / 0.65; f = 1 - 0.72 * k; dz = 0.13 * s * k
        else:
            f, dz = 1.0, 0.0
        f = max(f, 0.03)
        rings.append([bm.verts.new((u * half * d, R * f * math.cos(2 * math.pi * j / K),
                                    dz + R * f * math.sin(2 * math.pi * j / K))) for j in range(K)])
    for i in range(N):
        for j in range(K):
            bm.faces.new((rings[i][j], rings[i][(j + 1) % K], rings[i + 1][(j + 1) % K], rings[i + 1][j]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    f = bpy.data.objects.new(name + "_fus", me); bpy.context.collection.objects.link(f)
    f.location = (0, -0.05, 0); me.materials.append(m); smooth(f, 1.2); _child(f, r)
    wing = _rbox(name + "_wing", (0.9 * s, 0.1, 0.13 * s), (-0.1 * d * s, -0.34, -0.12 * s), m, 0.05)
    wing.rotation_euler = (0, math.radians(12 * d), 0); _child(wing, r)
    fin = _rbox(name + "_fin", (0.36 * s, 0.08, 0.5 * s), (-1.0 * d * s, -0.05, 0.38 * s), m, 0.05)
    fin.rotation_euler = (0, math.radians(-30 * d), 0); _child(fin, r)
    _child(_rbox(name + "_tp", (0.42 * s, 0.08, 0.08 * s), (-0.95 * d * s, -0.2, 0.12 * s), m, 0.03), r)
    _child(_rbox(name + "_eng", (0.4 * s, 0.16, 0.18 * s), (0.05 * d * s, -0.45, -0.28 * s), m, 0.07), r)
    for i in range(6):
        _child(_disc(name + f"_w{i}", 0.05 * s, 0.03, ((0.62 - i * 0.22) * d * s, -0.07 - 0.27 * s, 0.07 * s), win, 20), r)
    _child(_rbox(name + "_ck", (0.16 * s, 0.03, 0.08 * s), ((0.93) * d * s, -0.05 - 0.24 * s, 0.08 * s), win, 0.02), r)
    _MAIN[r.name].append(m)
    return r


def icon_tower(name, x, z, col="ink", s=1.0):
    """Air-traffic control tower: shaft, wide cab with a window band, roof and mast. ~1.4 wide x 2.6 tall at s=1: a tall
    anchor, so the layout guard keeps its column's top slot free (bottom-row pieces of height <= 0.9 still fit)."""
    s = max(0.4, min(float(s), 2.0))
    r = _root(name, x, z, 0.7 * s, 1.3 * s, "tower")
    m = _sm(name + "_M", col, 0.45)
    win = _sm(name + "_winM", "#c4f1ef", 0.3, glow=0.35)
    _EXTRA[r.name] = [win]
    _child(_rbox(name + "_base", (0.9 * s, 0.4, 0.22 * s), (0, -0.05, -1.19 * s), m, 0.05), r)
    _child(_rbox(name + "_shaft", (0.42 * s, 0.34, 1.55 * s), (0, -0.05, -0.33 * s), m, 0.05), r)
    _child(_rbox(name + "_cab", (1.4 * s, 0.5, 0.62 * s), (0, -0.08, 0.68 * s), m, 0.08), r)
    _child(_rbox(name + "_glass", (1.18 * s, 0.06, 0.26 * s), (0, -0.36, 0.7 * s), win, 0.03), r)
    _child(_rbox(name + "_roof", (1.0 * s, 0.4, 0.14 * s), (0, -0.05, 1.07 * s), m, 0.05), r)
    _child(_rbox(name + "_mast", (0.06 * s, 0.06, 0.28 * s), (0, -0.05, 1.27 * s), m, 0.02), r)
    _MAIN[r.name].append(m)
    return r


def runway(name, x1, x2, z, col="#3b4a4f"):
    """Flat runway strip from x1 to x2 at height z, with a white dashed centre line and threshold bars."""
    x1, x2 = sorted((float(x1), float(x2)))
    x1, x2 = max(-SAFE_X, x1), min(SAFE_X, x2)
    L = max(1.0, x2 - x1)
    r = _root(name, (x1 + x2) / 2, z, L / 2, 0.22, "runway")
    m = _sm(name + "_M", col, 0.7)
    paint = _sm(name + "_paintM", "#ffffff", 0.5)
    _child(_rbox(name + "_strip", (L, 0.3, 0.42), (0, 0, 0), m, 0.05), r)
    n = max(2, int((L - 1.2) / 0.7))
    for i in range(n):
        xi = -L / 2 + 0.6 + (i + 0.5) * (L - 1.2) / n
        _child(_rbox(name + f"_d{i}", (0.34, 0.04, 0.06), (xi, -0.17, 0), paint, 0.01), r)
    for side in (-1, 1):
        for j in range(3):
            _child(_rbox(name + f"_t{side}{j}", (0.22, 0.04, 0.05), (side * (L / 2 - 0.25), -0.17, -0.12 + j * 0.12),
                         paint, 0.01), r)
    _MAIN[r.name].append(m)
    return r


_ARM = {}      # barrier root name -> arm pivot
_BEFORE = {}   # barrier root name -> (piece it stands in front of, arm length)
_FACING = {}   # plane root name -> +1 (right) / -1 (left)


def barrier(name, x=0.0, z=0.0, col="orange", length=1.6, closed=True, before=None):
    """Boom barrier: post with a striped arm reaching right. Starts closed (arm level) unless closed=False.
    before=piece: x, z are ignored and, when the barrier appears, it stands right in front of that piece (on the side
    the piece faces; planes use their facing, other pieces face the centre). Animate with open_barrier / close_barrier."""
    L = max(0.8, min(float(length), 4.0))
    r = _root(name, x + L / 2 - 0.15, z, L / 2 + 0.2, 0.45, "barrier")
    m = _sm(name + "_M", col, 0.4)
    post = _sm(name + "_postM", PALETTE["ink"], 0.5)
    stripe = _sm(name + "_stripeM", "#ffffff", 0.5)
    px = -L / 2 + 0.15
    _child(_rbox(name + "_post", (0.26, 0.3, 1.0), (px, -0.05, -0.2), post, 0.04), r)
    piv = empty(name + "_pivot", (px, -0.25, 0.22)); piv.parent = r
    arm = _rbox(name + "_arm", (L, 0.12, 0.16), (L / 2, 0, 0), m, 0.05); arm.parent = piv
    for i in range(int(L / 0.5)):
        st = _rbox(name + f"_s{i}", (0.18, 0.04, 0.17), (0.35 + i * 0.5, -0.07, 0), stripe, 0.01); st.parent = piv
    _ARM[r.name] = piv
    piv.rotation_euler = (0, 0 if closed else math.radians(-80), 0)
    if before is not None:
        _BEFORE[r.name] = (before, L)
    _MAIN[r.name].append(m)
    return r


def _swing(obj, t, dur, ang):
    piv = _ARM.get(obj.name)
    if piv is None:
        _warn(f"{obj.name} is not a barrier"); return obj
    t = _t(t); _t(t + dur)
    piv.keyframe_insert("rotation_euler", frame=F(t))
    piv.rotation_euler = (0, math.radians(ang), 0)
    piv.keyframe_insert("rotation_euler", frame=F(t + dur))
    return obj


def open_barrier(obj, t, dur=0.6):
    """Raise the barrier arm (lets traffic through)."""
    return _swing(obj, t, dur, -80)


def close_barrier(obj, t, dur=0.6):
    """Lower the barrier arm (blocks the way)."""
    return _swing(obj, t, dur, 0)


def gate_marker(name, x, z, label="Gate 1", col="ink"):
    """Gate sign: a board with a short label (e.g. 'Gate A3') on a short post. ~1.8 wide x 1.3 tall."""
    w = max(1.4, min(0.3 * len(str(label)) + 0.6, 2.6))
    r = _root(name, x, z, w / 2, 0.65, "card")
    m = _sm(name + "_M", col, 0.45)
    pm = _sm(name + "_postM", PALETTE["grey"], 0.5)
    _child(_rbox(name + "_post", (0.14, 0.16, 0.6), (0, 0.02, -0.35), pm, 0.03), r)
    _child(_rbox(name + "_board", (w, 0.2, 0.72), (0, -0.05, 0.27), m, 0.08), r)
    lm = _sm(name + "_lblM", _on(_hex(col)), 0.6, glow=0.0)
    _child(_text(name + "_lbl", label, (0, -0.17, 0.27), 0.38, lm, maxw=w * 0.86, maxh=0.55), r)
    _MAIN[r.name].append(m); _LBL[r.name].append(lm)
    return r


def icon_shield(name, x, z, col="orange", mark="warn", s=1.0):
    """Shield (security / policy guard) with a white mark: warn (!) | tick | lock | cross | none. ~1.5 x 1.8 at s=1."""
    s = max(0.4, min(float(s), 2.0))
    r = _root(name, x, z, 0.75 * s, 0.9 * s, "shield")
    m = _sm(name + "_M", col, 0.4)
    wm = _sm(name + "_markM", "#ffffff", 0.5)
    half = [(0.0, 0.86), (0.36, 0.78), (0.72, 0.72), (0.72, 0.1), (0.62, -0.28), (0.42, -0.58), (0.0, -0.9)]
    pts = half + [(-px, pz) for px, pz in reversed(half[1:-1])]
    me = bpy.data.meshes.new(name + "_shM"); bm = bmesh.new()
    vs = [bm.verts.new((px * s, 0.0, pz * s)) for px, pz in pts]
    face = bm.faces.new(vs)
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=(0, 0.3, 0), verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name + "_body", me); bpy.context.collection.objects.link(o)
    o.location = (0, -0.2, 0); me.materials.append(m)
    b = o.modifiers.new("bev", "BEVEL"); b.width = 0.06 * s; b.segments = 4; b.limit_method = "ANGLE"
    smooth(o, 0.9); _child(o, r)
    k, y = s * 1.5, -0.26
    def bar(nm, sx, sz, lx, lz, rot=0.0):
        q = _rbox(name + nm, (sx * k, 0.06, sz * k), (lx * k, y, lz * k), wm, 0.015)
        q.rotation_euler = (0, math.radians(rot), 0)
        return _child(q, r)
    mk = str(mark).lower()
    if mk == "warn":
        bar("_w1", 0.1, 0.32, 0, 0.09); bar("_w2", 0.1, 0.1, 0, -0.18)
    elif mk == "tick":
        bar("_t1", 0.09, 0.24, -0.1, -0.04, -45); bar("_t2", 0.09, 0.44, 0.08, 0.04, 35)
    elif mk == "cross":
        bar("_x1", 0.09, 0.48, 0, 0, 45); bar("_x2", 0.09, 0.48, 0, 0, -45)
    elif mk == "lock":
        bar("_l1", 0.36, 0.26, 0, -0.08)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.11 * k, minor_radius=0.035 * k, location=(0, y + 0.01, 0.07 * k),
                                         rotation=(math.radians(90), 0, 0), major_segments=40, minor_segments=10)
        t_ = bpy.context.object; t_.name = name + "_l2"; t_.data.materials.append(wm); smooth(t_, 1.0); _child(t_, r)
    _MAIN[r.name].append(m)
    return r


def _person_parts(name, r, ox, s, m, k):
    """One stylised person (round head + rounded torso), feet at -0.55*s, centred on ox. Internal."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2 * s, location=(ox, -0.1, 0.33 * s), segments=28, ring_count=14)
    hd = bpy.context.object; hd.name = name + f"_head{k}"; hd.data.materials.append(m); smooth(hd, 1.0); _child(hd, r)
    _child(_rbox(name + f"_torso{k}", (0.5 * s, 0.3 * s, 0.62 * s), (ox, -0.1, -0.24 * s), m, 0.2 * s), r)


def icon_person(name, x, z, col="ink", s=1.0):
    """A person (passenger, customer, crew, employee): round head + rounded body. ~0.8 wide x 1.5 tall at s=1
    (Phase 5: 1.35x bigger, a lone person read as a dot next to cards and the agent)."""
    s = max(0.4, min(float(s), 2.0)) * 1.35
    r = _root(name, x, z, 0.3 * s, 0.55 * s, "person")
    m = _sm(name + "_M", col, 0.45)
    _person_parts(name, r, 0.0, s, m, 0)
    _MAIN[r.name].append(m)
    return r


def crowd(name, x, z, n=3, col="ink", s=1.0):
    """A group of n people (2..6) side by side, one piece (animate it like any piece). ~0.62*n wide x 1.1 tall.
    Use for passengers, customers, staff, users."""
    s = max(0.4, min(float(s), 1.6)); n = max(2, min(int(n), 6))
    step = 0.62 * s
    r = _root(name, x, z, (step * (n - 1) + 0.5 * s) / 2, 0.55 * s, "crowd")
    m = _sm(name + "_M", col, 0.45)
    for i in range(n):
        sk = s * (0.92 if i % 2 else 1.0)
        _person_parts(name, r, (i - (n - 1) / 2) * step, sk, m, i)
    _MAIN[r.name].append(m)
    return r


# ---------- Phase 5: status tags ----------
_TAGS = []     # (root, t0, t1)
TAG_ICON = {"teal": "tick", "deep": "tick", "green": "tick", "leaf": "tick", "mint": "tick",
            "rogue": "cross", "red": "cross", "orange": "warn", "amber": "warn"}


def _tag_build(name, text, col, k=1.0):
    """Pill (white, coloured rim) + coloured dot with a white mark + coloured text, built facing the camera (-Y)."""
    words = str(text).replace("\n", " ").split()
    if len(words) > 3:
        _warn(f"tag: {text!r} has more than 3 words; using {' '.join(words[:3])!r}")
        words = words[:3]
    body = " ".join(words)[:24]
    c = str(col).lower()
    h = _hex(col)
    tc = PALETTE["deep"] if c in ("teal", "green", "mint") else h
    r = empty(name, (0.0, 0.0, 0.0))
    _KIND[r.name] = "pinned"; _MAIN[r.name] = []; _LBL[r.name] = []; _SIZE[r.name] = (0.8 * k, 0.2 * k)
    tm = _sm(name + "_txtM", tc, 0.6, glow=0.25)
    txt = _text(name + "_txt", body, (0.16 * k, -0.2 * k, -0.005 * k), 0.24 * k, tm)
    txt.parent = r
    bpy.context.view_layer.update()
    tw = txt.dimensions.x
    W_, H_ = tw + 0.62 * k, 0.4 * k
    rim = _sm(name + "_rimM", h, 0.5, glow=0.3)
    wm = _sm(name + "_bgM", "#ffffff", 0.5, glow=0.35)
    _child(_rbox(name + "_rim", (W_, 0.08 * k, H_), (0, 0.0, 0), rim, H_ * 0.48), r)
    _child(_rbox(name + "_bg", (W_ - 0.05 * k, 0.1 * k, H_ - 0.05 * k), (0, -0.04 * k, 0), wm, (H_ - 0.05 * k) * 0.48), r)
    dx = -W_ / 2 + 0.24 * k
    dm = _sm(name + "_dotM", h, 0.4, glow=0.3)
    _child(_disc(name + "_dot", 0.12 * k, 0.06 * k, (dx, -0.13 * k, 0), dm, 32), r)
    txt.location.x = dx + 0.2 * k + tw / 2
    sm_ = _sm(name + "_symM", "#ffffff", 0.5, glow=0.3)
    kind = TAG_ICON.get(c)
    def bar(nm, sx, sz, lx, lz, rot):
        o = _rbox(name + nm, (sx * k, 0.03 * k, sz * k), (dx + lx * k, -0.17 * k, lz * k), sm_, 0.005)
        o.rotation_euler = (0, math.radians(rot), 0); o.parent = r
    if kind == "tick":
        bar("_t1", 0.035, 0.08, -0.03, -0.012, -45); bar("_t2", 0.035, 0.15, 0.026, 0.012, 35)
    elif kind == "cross":
        bar("_x1", 0.035, 0.15, 0, 0, 45); bar("_x2", 0.035, 0.15, 0, 0, -45)
    elif kind == "warn":
        bar("_w1", 0.035, 0.09, 0, 0.022, 0); bar("_w2", 0.035, 0.03, 0, -0.055, 0)
    for o in list(r.children):
        o.visible_shadow = False
    return r, W_, H_


def _tags_finish():
    """Tail: key every tag (t1 None = until the end; in a loop, gone before the reset)."""
    end = END_S - (4.4 if _W.get("loop_on") else 0.0)
    for spec in _TAGS:
        r, t0, t1 = spec["r"], spec["t0"], spec["t1"]
        if t1 is None:
            t1 = END_S + 1.0 if not _W.get("loop_on") else end
        if _W.get("loop_on") and t1 > end:
            t1 = max(t0 + 0.8, end)
        r.scale = (0, 0, 0); r.keyframe_insert("scale", frame=1)
        if F(t0) > 1:
            r.keyframe_insert("scale", frame=F(t0))
        r.scale = (1.08,) * 3; r.keyframe_insert("scale", frame=F(t0 + 0.25))
        r.scale = (1, 1, 1); r.keyframe_insert("scale", frame=F(t0 + 0.4))
        if t1 <= END_S:
            r.keyframe_insert("scale", frame=F(t1))
            r.scale = (0, 0, 0); r.keyframe_insert("scale", frame=F(t1 + 0.3))


STAGE_TAG_K = 1.7   # Phase 6: stage tags 1.3 -> 1.7 (they read too small at GIF size)


def _tag_place(r, obj, W_, H_):
    """Above the piece if it fits under the title band and lands on no other visible piece; else below; else to the
    right / left of it; else below anyway."""
    hw, hh = _SIZE.get(obj.name, (0.6, 0.6))
    ox, oz = _POS.get(obj.name, (obj.location.x, obj.location.z))
    def free(dx, dz):
        cx, cz = ox + dx, oz + dz
        if cz + H_ / 2 > 2.95 or cz - H_ / 2 < -SAFE_Z or abs(cx) + W_ / 2 > SAFE_X + 0.3:
            return False
        for n_, (px, pz) in _POS.items():
            if n_ == obj.name or _VIS.get(n_) is not True or _KIND.get(n_) in ("pinned", "arrow", "runway"):
                continue
            qw, qh = _SIZE.get(n_, (0.5, 0.5))
            if abs(px - cx) < qw + W_ / 2 + 0.05 and abs(pz - cz) < qh + H_ / 2 + 0.05:
                return False
        return True
    side_in = -(hw + 0.25 + W_ / 2) if ox > 1.0 else (hw + 0.25 + W_ / 2)
    above, below = (0.0, hh + 0.22 + H_ / 2), (0.0, -(hh + 0.2 + H_ / 2))
    # Phase 6: a piece in a side column tries the side facing the centre before going below (stacked cards in a column
    # leave no room between rows for the bigger tags)
    opts = [above, (side_in, 0.0), below, (-side_in, 0.0)] if abs(ox) > 1.0 else [above, below, (side_in, 0.0), (-side_in, 0.0)]
    dx, dz = next((o_ for o_ in opts if free(*o_)), below if oz > 0 else above)
    r.location = (dx, -0.3, dz)


def tag(obj, text, col="teal", t0=0.0, t1=None):
    """Phase 5: small floating STATUS TAG (a white pill with a coloured rim, dot and text, like 'Cleared',
    'Shadow agent held', 'Needs approval') above an actor; max 3 words. col: teal = OK / cleared (tick), rogue = blocked /
    rogue (cross), orange or amber = waiting / risk (!), any other colour = a plain dot (e.g. the source system's colour).
    Pops in at t0, leaves at t1 (default t0 + 2.6 s; t1=-1 = stays until the end). Follows the actor. A new tag on the
    same actor replaces the old one."""
    if obj is None:
        _warn("tag: no actor"); return None
    t0 = float(t0)
    t1 = None if (t1 is not None and float(t1) < 0) else (float(t1) if t1 is not None else t0 + 2.6)
    if t1 is not None and t1 < t0 + 0.8:
        t1 = t0 + 0.8
    for spec in _TAGS:   # one tag per actor: the old one leaves as the new one arrives
        if spec["obj"] is obj and spec["t0"] < t0 and (spec["t1"] is None or spec["t1"] > t0 - 0.1):
            spec["t1"] = max(spec["t0"] + 0.5, t0 - 0.15)
    name = f"{obj.name}_tag{len(_TAGS) + 1}"
    r, W_, H_ = _tag_build(name, text, col, k=STAGE_TAG_K)
    r.parent = obj
    _tag_place(r, obj, W_, H_)
    _TAGS.append({"r": r, "obj": obj, "t0": t0, "t1": t1})
    _t(t0 + 0.4)
    return r


def _zap(piece, t, src=None):
    """Phase 5 (stage): the agent at work: a short teal arrow shoots from the visible agent (the hub) to the piece and
    retracts (like the control tower's beam in the airport world). Skipped if there is no visible agent or it is the
    piece itself, or the straight path would cross another piece."""
    hub = src if src is not None else next((n_ for n_, k_ in _KIND.items() if k_ == "agent" and _VIS.get(n_) is True and n_ != piece.name), None)
    if hub is None or piece.name not in _POS:
        return
    hx, hz = _POS[hub]; px, pz = _POS[piece.name]
    hw, hh = _SIZE.get(hub, (0.9, 1.2)); pw, ph = _SIZE.get(piece.name, (1.0, 0.7))
    dx, dz = px - hx, pz - hz
    L = math.hypot(dx, dz)
    if L < 0.5:
        return
    ux, uz = dx / L, dz / L
    def edge(w_, h_):   # distance from a box centre to its edge along (ux, uz), plus a small gap
        return min(w_ / max(abs(ux), 1e-6), h_ / max(abs(uz), 1e-6)) + 0.2
    a0, a1 = edge(hw, hh), L - edge(pw, ph)
    if a1 - a0 < 0.6:
        return
    nm = f"zap_{piece.name}_{len(_ZAPS)}"
    _ZAPS.append(nm)
    a = arrow(nm, hx + ux * a0, hz + uz * a0, hx + ux * a1, hz + uz * a1, col="teal", thick=0.07)
    appear(a, max(0.0, t), dur=0.35)
    disappear(a, t + 0.85, dur=0.4)


_ZAPS = []


def done(piece, t, text=None):
    """Phase 5: the piece's work is DONE / resolved: it turns teal and gets a tick badge (and, with text, a teal tag
    for 2.6 s). One call instead of recolour + badge + appear."""
    t = float(t)
    _zap(piece, t - 0.45)
    if _KIND.get(piece.name) != "agent":
        recolour(piece, t, "teal")
    ok = badge(piece.name + "_done", "tick", on=piece)
    appear(ok, t + 0.15)
    if text:
        tag(piece, text, "teal", t + 0.2)
    return piece


_HOLD = {}   # actor name -> pause badge (hold_for_approval)


def hold_for_approval(obj, t, text="Needs approval"):
    """Phase 5 (stage): a LEGITIMATE actor waits for a human approval: it turns orange, gets a pinned orange 'pause'
    badge and an amber tag (default 'Needs approval') that stays until approve(). Not rogue: it stays on stage."""
    t = float(t)
    recolour(obj, t, "orange")
    b = badge(obj.name + "_hold", "pause", col="orange", on=obj)
    appear(b, t + 0.2)
    _HOLD[obj.name] = b
    tag(obj, text, "amber", t + 0.3, -1)
    return obj


def approve(obj, t, text="Approved", by=None):
    """Phase 5 (stage): the approval lands: the pause badge swaps to a teal tick, the actor turns teal and a teal tag
    (default 'Approved') shows for 2.6 s. by=approver (a person piece): a teal arrow shoots from the approver to the
    item first, so it is clear WHO approves."""
    t = float(t)
    if isinstance(by, str):
        by = bpy.data.objects.get(by)
    if by is not None:
        _zap(obj, t - 0.45, src=by.name)
        pulse(by, t - 0.5)
    b = _HOLD.pop(obj.name, None)
    if b is not None:
        disappear(b, t, dur=0.4)
    recolour(obj, t + 0.2, "teal")
    ok = badge(obj.name + "_appr", "tick", on=obj)
    appear(ok, t + 0.35)
    tag(obj, text, "teal", t + 0.3)
    return obj


# ---------- animation helpers (times in SECONDS) ----------
def appear(obj, t, dur=0.45):
    """Pop in (scale 0 -> overshoot -> 1). Arrows grow from their start point instead."""
    if _VIS.get(obj.name) is True and obj.name in _APPEARED:
        _warn(f"appear: {obj.name} is already visible, ignored")
        return obj
    if obj.name in _BEFORE and obj.name not in _APPEARED:
        _barrier_before(obj)
    if obj.name not in _APPEARED and not (obj.animation_data and obj.animation_data.action):
        t = _free_spot(obj, max(0.0, float(t)))
    t = _t(t); _t(t + dur)
    if _KIND.get(obj.name) == "pinned" and obj.parent is not None:
        _place_pin(obj)
        for other in _PINS.get(obj.parent.name, []):   # one badge per piece: the old one makes way
            if other is not obj and other.name in _APPEARED and _VIS.get(other.name) is True:
                _warn(f"appear: {obj.name} replaces {other.name} on {obj.parent.name} (one badge per piece)")
                disappear(other, max(0.0, t - 0.3), dur=0.4)
    again = _VIS.get(obj.name) is False   # re-appearing after disappear(): no frame-1 key
    _VIS[obj.name] = True; _APPEARED.add(obj.name)
    if again:
        for mn, h in _PREFADE.pop(obj.name, {}).items():
            m = bpy.data.materials.get(mn)
            if m is not None and h:
                p = m.node_tree.nodes["Principled BSDF"]
                for sock in (p.inputs["Base Color"], p.inputs["Emission Color"]):
                    keyv(sock, F(t) - 1, hexrgb(_COL.get(mn, h))); keyv(sock, F(t), hexrgb(h))
                _COL[mn] = h
        obj.scale = (0, 0, 0); obj.keyframe_insert("scale", frame=F(t))
        obj.scale = (1.12,) * 3; obj.keyframe_insert("scale", frame=F(t + dur * 0.65))
        obj.scale = (1, 1, 1); obj.keyframe_insert("scale", frame=F(t + dur))
        return obj
    if _KIND.get(obj.name) == "arrow" and _arrow_blocked(obj):
        obj.scale = (0, 0, 0); obj.keyframe_insert("scale", frame=1)
        _VIS[obj.name] = False
        return obj
    if _KIND.get(obj.name) == "arrow":
        obj.scale = (0, 0, 0); obj.keyframe_insert("scale", frame=1)
        if F(t) > 2:
            obj.keyframe_insert("scale", frame=F(t) - 1)
        obj.scale = (0.02, 1, 1); obj.keyframe_insert("scale", frame=F(t))
        obj.scale = (1, 1, 1); obj.keyframe_insert("scale", frame=F(t + dur))
        return obj
    pop(obj, t, dur=dur)
    return obj


def _arrow_blocked(a):
    """True (and RR_WARN) when the arrow's straight path runs through a visible piece other than near its two ends:
    such an arrow is not shown at all (an arrow through a piece reads as clutter)."""
    x1, z1 = _POS.get(a.name, (a.location.x, a.location.z))
    L = a.get("rr_len", 0.0); ang = -a.rotation_euler.y
    if L <= 0:
        return False
    x2, z2 = x1 + L * math.cos(ang), z1 + L * math.sin(ang)
    for o in _obstacles(a.name):
        (ox, oz), (hw, hh) = _POS[o], _SIZE.get(o, (0, 0))
        hw, hh = hw - 0.1, hh - 0.1
        if hw <= 0 or hh <= 0:
            continue
        for i in range(1, 20):   # inner samples only: the ends may touch the pieces they join
            f = i / 20
            px, pz = x1 + (x2 - x1) * f, z1 + (z2 - z1) * f
            if abs(px - ox) < hw and abs(pz - oz) < hh and math.hypot(px - x1, pz - z1) > 0.5 and math.hypot(px - x2, pz - z2) > 0.5:
                _warn(f"arrow: {a.name} would run through {o}; not shown (join neighbouring pieces only)")
                return True
    return False


def _barrier_before(b):
    p, L = _BEFORE[b.name]
    px, pz = _POS.get(p.name, (p.location.x, p.location.z))
    phw, phh = _SIZE.get(p.name, (0.6, 0.6))
    d = _FACING.get(p.name, 1.0 if px <= 0 else -1.0)
    post = px + phw + 0.35 if d > 0 else px - phw - 0.35 - L
    cx = post + L / 2 - 0.15
    cz = pz - 0.2           # arm at the piece's mid-height
    cx, cz = _clamp(b.name, cx, cz, *_SIZE.get(b.name, (L / 2 + 0.2, 0.45)))
    b.location = (cx, b.location.y, cz); _POS[b.name] = (cx, cz)


def go_to(obj, t0, t1, target):
    """Glide obj to the free grid slot NEXT to target (nearest slot that does not overlap the target or any visible
    piece; same row first). Use when something reaches / arrives at / docks at another piece."""
    tx, tz = _POS.get(target.name, (target.location.x, target.location.z))
    ox, oz = _POS.get(obj.name, (obj.location.x, obj.location.z))
    others = _obstacles(obj.name)
    if target.name not in others:
        others.append(target.name)
    hw, hh = _SIZE.get(obj.name, (0, 0))
    best = None
    for c, gx in GRID_X.items():
        for r, gz in GRID_Z.items():
            if r == "head":
                continue
            x, z = _clamp(obj.name, gx, gz, hw, hh)
            _POS[obj.name] = (x, z)
            if any(_boxes_hit(obj.name, o) for o in others):
                continue
            score = math.hypot(x - tx, (z - tz) * 1.6) + (0.4 if c in ("L2", "R2") else 0.0) + 0.1 * math.hypot(x - ox, z - oz)
            if best is None or score < best[0]:
                best = (score, x, z)
    _POS[obj.name] = (ox, oz)
    if best is None:
        _warn(f"go_to: no free slot next to {target.name} for {obj.name}; staying put")
        return obj
    return _move(obj, t0, t1, best[1], best[2], False)


def merge_into(obj, t, target, dur=1.0):
    """obj glides onto target and is absorbed into it (shrinks away), then target gives a small pulse.
    Use for boarding, joining, uploading into, being collected by."""
    tx, tz = _POS.get(target.name, (target.location.x, target.location.z))
    _move(obj, t, t + dur * 0.6, tx, tz, False)
    disappear(obj, t + dur * 0.5, dur=max(0.4, dur * 0.5))
    pulse(target, t + dur)
    return obj


def enter(obj, t, side="left", dur=1.0):
    """Slide in from the left/right frame edge into the piece's own slot (pops in at the edge at t, glides to the slot).
    Use instead of appear() when the plan says a piece rolls / walks / slides in."""
    appear(obj, t, dur=0.35); t = float(t)
    tx, tz = _POS.get(obj.name, (obj.location.x, obj.location.z))
    hw = _SIZE.get(obj.name, (0, 0))[0]
    ex = (-1 if str(side).lower().startswith("l") else 1) * (SAFE_X - hw)
    y = obj.location.y
    obj.location = (ex, y, tz); obj.keyframe_insert("location", frame=F(t))
    obj.location = (tx, y, tz); obj.keyframe_insert("location", frame=F(t + dur))
    _t(t + dur)
    _MOVEEND[obj.name] = max(_MOVEEND.get(obj.name, 0.0), t + dur)
    return obj


def exit_to(obj, t, side="left", dur=1.2):
    """Leave by gliding to the left/right frame edge, then disappear() there (turned away, reverses out, walks off)."""
    hw = _SIZE.get(obj.name, (0, 0))[0]
    ex = (-1 if str(side).lower().startswith("l") else 1) * (SAFE_X - hw)
    _move(obj, t, t + dur * 0.75, ex, _POS.get(obj.name, (0, obj.location.z))[1], False)
    return disappear(obj, t + dur * 0.6, dur=max(0.4, dur * 0.4))


def disappear(obj, t, dur=0.6):
    """Exit: a small swell, then shrink to nothing while the colour fades into the wall (never an instant cut)."""
    if _VIS.get(obj.name, True) is False:
        _warn(f"disappear: {obj.name} is already hidden, ignored")
        return obj
    dur = max(0.4, float(dur))
    t = _t(t); _t(t + dur)
    _VIS[obj.name] = False
    _GONE[obj.name] = t + dur
    b = 0.92 if _DIMMED.get(obj.name) else 1.0
    obj.scale = (b,) * 3; obj.keyframe_insert("scale", frame=F(t))
    obj.scale = (1.06 * b,) * 3; obj.keyframe_insert("scale", frame=F(t + dur * 0.2))
    obj.scale = (0.55,) * 3; obj.keyframe_insert("scale", frame=F(t + dur * 0.7))
    obj.scale = (0, 0, 0); obj.keyframe_insert("scale", frame=F(t + dur))
    if _MAIN.get(obj.name):
        _PREFADE[obj.name] = {m.name: _COL.get(m.name) for m in _MAIN[obj.name] + _LBL[obj.name]}
        _fade(obj, t + dur * 0.2, dur * 0.8, PALETTE["bg"])
    return obj


def _fade(obj, t, dur, h, lbl=None):
    """Key every main material of the piece to colour h (labels to lbl or stay readable). Internal."""
    for m in _MAIN.get(obj.name, []):
        p = m.node_tree.nodes["Principled BSDF"]
        old = _COL.get(m.name, h)
        for sock in (p.inputs["Base Color"], p.inputs["Emission Color"]):
            keyv(sock, F(t), hexrgb(old)); keyv(sock, F(t + dur), hexrgb(h))
        g0 = p.inputs["Emission Strength"].default_value   # Phase 3: fade from the CURRENT glow (a glowing rogue kept dimming early)
        keyv(p.inputs["Emission Strength"], F(t), g0); keyv(p.inputs["Emission Strength"], F(t + dur), _lift(h))
        _COL[m.name] = h
    for m in _LBL.get(obj.name, []):
        p = m.node_tree.nodes["Principled BSDF"]
        old, nl = _COL.get(m.name, "#ffffff"), (lbl or _on(h))
        for sock in (p.inputs["Base Color"], p.inputs["Emission Color"]):
            keyv(sock, F(t), hexrgb(old)); keyv(sock, F(t + dur), hexrgb(nl))
        _COL[m.name] = nl


def dim(obj, t, dur=0.4):
    """Halted / blocked: the piece greys out and sinks slightly (scale 0.92) and its glow (e.g. robot eyes) goes
    dull. Use it at the moment the actor is blocked; pin a badge on it at the same time to say why."""
    t = _t(t); _t(t + dur)
    if not _MAIN.get(obj.name):
        _warn(f"dim: {obj.name} is not a stage piece")
        return obj
    recolour(obj, t, "#a9b8bb", dur)
    for m in _EXTRA.get(obj.name, []):
        p = m.node_tree.nodes["Principled BSDF"]
        keyv(p.inputs["Emission Strength"], F(t), p.inputs["Emission Strength"].default_value)
        keyv(p.inputs["Emission Strength"], F(t + dur), 0.0)
        old = _COL.get(m.name, "#ffffff")
        for sock in (p.inputs["Base Color"], p.inputs["Emission Color"]):
            keyv(sock, F(t), hexrgb(old)); keyv(sock, F(t + dur), hexrgb("#7d8c90"))
        _COL[m.name] = "#7d8c90"
    obj.scale = (1, 1, 1); obj.keyframe_insert("scale", frame=F(t))
    obj.scale = (0.92,) * 3; obj.keyframe_insert("scale", frame=F(t + dur))
    _DIMMED[obj.name] = True
    return obj


def flag_rogue(obj, t, dur=0.4):
    """Rogue / unauthorised / blocked intruder: the piece turns ROGUE orange-red (#E8402A), gives a short shake and
    gets a pinned cross badge (on a free corner). It stays coloured (not grey). Use dim() only for a halted, harmless
    piece. The rogue leaves with disappear(); its cross badge goes with it."""
    t = _t(t); _t(t + 0.6)
    if not _MAIN.get(obj.name):
        _warn(f"flag_rogue: {obj.name} is not a stage piece"); return obj
    recolour(obj, t, "rogue", dur)
    x, z = _POS.get(obj.name, (obj.location.x, obj.location.z)); y = obj.location.y
    for i, dx in enumerate((0.0, 0.12, -0.12, 0.08, 0.0)):
        obj.location = (x + dx, y, z); obj.keyframe_insert("location", frame=F(t + 0.1 * i))
    _MOVEEND[obj.name] = max(_MOVEEND.get(obj.name, 0.0), t + 0.4)
    if obj.name not in _ROGUE and _KIND.get(obj.name) not in ("pinned", "arrow", "runway"):
        b = badge(obj.name + "_rogueX", "cross", col="rogue", on=obj)
        _ROGUE[obj.name] = b
        appear(b, t + 0.15)
    return obj


def move(obj, t0, t1, x, z):
    """Glide (ease in/out) from where it is at t0 to (x, z) at t1. Layout guard: if the destination would overlap a
    piece that is visible, the piece goes to the nearest free grid slot instead (RR_WARN layout (move))."""
    return _move(obj, t0, t1, x, z, True)


def _move(obj, t0, t1, x, z, guard):
    if _KIND.get(obj.name) == "pinned":
        _warn(f"move: {obj.name} is pinned to a piece and follows it, ignored")
        return obj
    t0 = _t(t0); t1 = _t(max(float(t1), t0 + 0.1))
    hw, hh = _SIZE.get(obj.name, (0, 0))
    x, z = _clamp(obj.name, x, z, hw, hh)
    ox, oz = _POS.get(obj.name, (obj.location.x, obj.location.z))
    if guard and _KIND.get(obj.name) not in _OBSTACLE_SKIP and obj.name in _POS:
        others = _obstacles(obj.name)
        _POS[obj.name] = (x, z)
        if any(_boxes_hit(obj.name, o) for o in others):
            spot = _nearest_free(obj, x, z, others, "move", keyed=True)
            if spot is None:
                _warn(f"layout (move): {obj.name} -> ({x:.1f},{z:.1f}) overlaps a visible piece and no slot is free")
            else:
                x, z = spot
        _POS[obj.name] = (ox, oz)
    y = obj.location.y
    obj.location = (ox, y, oz); obj.keyframe_insert("location", frame=F(t0))
    obj.location = (x, y, z); obj.keyframe_insert("location", frame=F(t1))
    _POS[obj.name] = (x, z)
    _MOVEEND[obj.name] = max(_MOVEEND.get(obj.name, 0.0), t1)
    return obj


def _hsv(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        hue = 0.0
    elif mx == r:
        hue = ((g - b) / (mx - mn)) % 6
    elif mx == g:
        hue = (b - r) / (mx - mn) + 2
    else:
        hue = (r - g) / (mx - mn) + 4
    return hue * 60.0, (0.0 if mx == 0 else (mx - mn) / mx), mx


def _via(old, new):
    """Mid-way colour for a recolour. A straight RGB lerp between two saturated colours far apart in hue
    (orange -> teal) passes through muddy grey, so those go via a bright, light tint of the two instead
    (a light tint of the NEW colour: it reads as the piece lighting up and settling into it). Else None (plain blend)."""
    h0, s0, v0 = _hsv(old); h1, s1, v1 = _hsv(new)
    dh = abs(h0 - h1); dh = min(dh, 360 - dh)
    if s0 < 0.35 or s1 < 0.35 or dh < 60:
        return None
    b = [int(new[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(255 * 0.45 + 0.55 * y)) for y in b)


def recolour(obj, t, col, dur=0.4):
    """Smooth colour change of the piece's main material (labels on it flip to stay readable). Far-apart saturated
    colours (orange <-> teal) go via a bright light tint, never through muddy grey."""
    t = _t(t); dur = max(0.2, float(dur)); _t(t + dur)
    new = _hex(col)
    for m in _MAIN.get(obj.name, []):
        p = m.node_tree.nodes["Principled BSDF"]
        old = _COL.get(m.name, new)
        g0 = _lift(old) if m.name in _COL else p.inputs["Emission Strength"].default_value
        g1 = _lift(new)
        mid = _via(old, new)
        for sock in (p.inputs["Base Color"], p.inputs["Emission Color"]):
            keyv(sock, F(t), hexrgb(old))
            if mid:
                keyv(sock, F(t + dur * 0.45), hexrgb(mid))
            keyv(sock, F(t + dur), hexrgb(new))
        keyv(p.inputs["Emission Strength"], F(t), g0)
        if mid:
            keyv(p.inputs["Emission Strength"], F(t + dur * 0.45), 0.3)
        keyv(p.inputs["Emission Strength"], F(t + dur), g1)
        _COL[m.name] = new
    for m in _LBL.get(obj.name, []):
        p = m.node_tree.nodes["Principled BSDF"]
        old, nl = _COL.get(m.name, "#ffffff"), _on(new)
        keyv(p.inputs["Base Color"], F(t), hexrgb(old)); keyv(p.inputs["Base Color"], F(t + dur), hexrgb(nl))
        keyv(p.inputs["Emission Color"], F(t), hexrgb(old)); keyv(p.inputs["Emission Color"], F(t + dur), hexrgb(nl))
        _COL[m.name] = nl
    if not _MAIN.get(obj.name):
        _warn(f"recolour: {obj.name} is not a stage piece")
    return obj


def pulse(obj, t, amt=1.12):
    """Quick attention bump (scale 1 -> amt -> 1 over 0.45 s)."""
    t = _t(t); _t(t + 0.45)
    b = 0.92 if _DIMMED.get(obj.name) else 1.0
    obj.scale = (b,) * 3; obj.keyframe_insert("scale", frame=F(t))
    obj.scale = (b * amt,) * 3; obj.keyframe_insert("scale", frame=F(t + 0.18))
    obj.scale = (b,) * 3; obj.keyframe_insert("scale", frame=F(t + 0.45))
    return obj


def breathe(obj, t0, amp=0.05):
    """Calm living hold: gentle up/down bob from t0 to the end of the clip."""
    _BREATHE.append((obj, _t(t0), float(amp)))
    return obj


'''

from world_airport import WORLD as _WORLD_SRC
# Phase 6: EVENT LOG. Every story-facing helper is wrapped once (after the world overrides) so a TOP-LEVEL call from the
# story body is recorded as {verb, actor, t, t1}; calls the kit makes internally (hold_at -> flag_rogue) are not.
# The probe (TAIL) writes the log next to the scene-graph samples for the deterministic checks.
_EVSRC = r'''
# ==================== EVENT LOG (Phase 6) ====================
_EVLOG = []
_EVD = {"d": 0}
_EV_T1 = ("fly_in", "board", "turn_away", "depart", "move", "go_to", "taxi", "land")
def _evname(a):
    if isinstance(a, (list, tuple)):
        return [_evname(x) for x in a]
    if hasattr(a, "name"):
        return a.name
    return a if isinstance(a, str) else None
def _evwrap(fn, nm):
    def _w(*a, **k):
        top = _EVD["d"] == 0
        _EVD["d"] += 1
        try:
            return fn(*a, **k)
        finally:
            _EVD["d"] -= 1
            if top:
                try:
                    nums = [float(x) for x in a[1:] if isinstance(x, (int, float)) and not isinstance(x, bool)]
                    t = k.get("t", k.get("t0", nums[0] if nums else None))
                    t1 = k.get("t1", nums[1] if (nm in _EV_T1 and len(nums) > 1) else None)
                    strs = [x for x in a[1:] if isinstance(x, str)]
                    _EVLOG.append({"verb": nm, "actor": _evname(a[0]) if a else None,
                                   "t": None if t is None else float(t), "t1": None if t1 is None else float(t1),
                                   "text": (strs[0] if nm in ("tag", "hold_for_approval", "approve", "done") and strs else None)})
                except Exception:
                    pass
    _w.__name__ = nm
    return _w
for _evn in ("appear", "disappear", "move", "recolour", "dim", "pulse", "flag_rogue", "enter", "exit_to", "go_to",
             "merge_into", "settle_row", "fly_in", "land", "taxi", "dock", "board", "clear", "hold_at", "turn_away",
             "depart", "tag", "hold_for_approval", "approve", "done", "open_barrier", "close_barrier"):
    if _evn in globals():
        globals()[_evn] = _evwrap(globals()[_evn], _evn)
'''
PREAMBLE = PREAMBLE + _WORLD_SRC + _EVSRC + "\n# ==================== STORY BODY ====================\n"


TAIL = r'''
# ==================== RENDER (fixed) ====================
_world_finish()
_hud_finish()
_tags_finish()
for _o in list(bpy.data.objects):   # Phase 5: a pinned badge that was created but never appear()ed stays hidden
    if _KIND.get(_o.name) == "pinned" and _o.name not in _APPEARED and not _o.name.endswith(tuple(f"_tag{i}" for i in range(1, 99))) \
            and not (_o.animation_data and _o.animation_data.action):
        _o.scale = (0, 0, 0)
if _STAGE["on"] or (sc.camera is None and not any(o.type == "LIGHT" for o in bpy.data.objects)):
    stage()
    sc.camera = _STAGE["cam"]
    if F(_TMAX["t"] + 1.0) > sc.frame_end and not _W.get("loop_on"):
        _warn(f"animation runs to {_TMAX['t']:.1f}s: extending the clip to leave a hold")
        set_length(_TMAX["t"] + 1.5)
    for _o, _t0, _amp in _BREATHE:
        _x, _z = _POS.get(_o.name, (_o.location.x, _o.location.z))
        if _MOVEEND.get(_o.name, -1) >= _t0:   # never fight a move(): bob only after the piece has arrived
            _t0 = _MOVEEND[_o.name] + 0.1
        _k = 0
        _tt = _t0
        while _tt <= END_S + 0.01:
            _o.location = (_x, _o.location.y, _z + (_amp if _k % 2 else 0.0))
            _o.keyframe_insert("location", frame=F(_tt))
            _k += 1
            _tt += 1.1
if sc.camera is None:
    camera()
if not any(o.type == "LIGHT" for o in bpy.data.objects):
    default_lights()
if sc.frame_end > F(MAX_S):
    sc.frame_end = F(MAX_S)
if _W.get("loop_on"):
    # Phase 4 LOOP: the last frame is the one just before frame 1 (t = END), so the GIF wraps without a repeated frame
    sc.frame_end = F(END_S) - 1
os.makedirs(OUT, exist_ok=True)
# Phase 6: SCENE-GRAPH PROBE for the deterministic checks (service writes probe.json = {"times": [...]} next to scene.py)
def _probe_col(m):
    """Current (animated) base colour of a material as #rrggbb (fcurve value at the current frame, else the socket)."""
    try:
        p_ = m.node_tree.nodes["Principled BSDF"]
        sock = p_.inputs["Base Color"]
        v = list(sock.default_value)[:3]
        ad = m.node_tree.animation_data
        fcs = []
        if ad and ad.action:
            try:
                fcs = list(ad.action.fcurves)
            except Exception:   # Blender 4.4+/5: layered actions keep the curves in channelbags
                try:
                    for _ly in ad.action.layers:
                        for _st in _ly.strips:
                            for _cb in _st.channelbags:
                                fcs += list(_cb.fcurves)
                except Exception:
                    fcs = []
        for fc in fcs:
            if fc.data_path.endswith('inputs[0].default_value') and 'Principled' in fc.data_path and fc.array_index < 3:
                v[fc.array_index] = fc.evaluate(sc.frame_current)
        def _s(c):
            c = max(0.0, min(1.0, c))
            return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return "#%02x%02x%02x" % tuple(int(round(_s(c) * 255)) for c in v)
    except Exception:
        return None
def _probe_run():
    import json as _json
    pf = os.path.join(HERE, "probe.json")
    if not os.path.exists(pf):
        return
    try:
        spec = _json.load(open(pf))
    except Exception:
        return
    from bpy_extras.object_utils import world_to_camera_view as _w2c
    cam = sc.camera
    PW = 1280
    PH = int(round(PW * sc.render.resolution_y / sc.render.resolution_x))
    roots = {}
    for n_, k_ in _KIND.items():
        if n_ in _WACT and _WACT[n_].get("kind") == "ambient":
            continue
        o_ = bpy.data.objects.get(n_)
        if o_ is not None:
            roots[n_] = (k_, o_)
    def _parts(o_):
        out_ = []
        st_ = list(o_.children)
        while st_:
            c_ = st_.pop()
            if c_.name in roots:
                continue
            if c_.type in ("MESH", "FONT", "CURVE"):
                out_.append(c_)
            st_.extend(c_.children)
        if o_.type in ("MESH", "FONT", "CURVE"):
            out_.append(o_)
        return out_
    parts = {n_: _parts(o_) for n_, (k_, o_) in roots.items()}
    hud = [o_ for o_ in bpy.data.objects if o_.name.startswith("hud_") and o_.type == "FONT"]
    def _box(objs):
        xs, ys = [], []
        txt = []
        for c_ in objs:
            mw = c_.matrix_world
            if min(abs(v_) for v_ in mw.to_scale()) < 1e-3:
                continue
            pts = [_w2c(sc, cam, mw @ Vector(b_)) for b_ in c_.bound_box]
            if any(p_.z <= 0 for p_ in pts):
                continue
            bx = [p_.x * PW for p_ in pts]; by = [(1 - p_.y) * PH for p_ in pts]
            xs += [min(bx), max(bx)]; ys += [min(by), max(by)]
            if c_.type == "FONT":
                nl = c_.data.body.count("\n") + 1
                txt.append({"text": c_.data.body[:40], "h": round((max(by) - min(by)) / nl, 1),
                            "box": [round(min(bx), 1), round(min(by), 1), round(max(bx), 1), round(max(by), 1)]})
        if not xs:
            return None, txt
        return [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)], txt
    samples = []
    for t_ in spec.get("times", []):
        fr_ = max(1, min(sc.frame_end, F(float(t_))))
        sc.frame_set(fr_)
        acts = {}
        for n_, (k_, o_) in roots.items():
            bx_, txt_ = _box(parts[n_])
            loc = o_.matrix_world.translation
            ms = _MAIN.get(n_) or []
            ex = _EXTRA.get(n_) or []
            _scl = o_.matrix_world.to_scale()
            if o_.parent is not None:   # own animated scale relative to the parent (pop / shrink in progress)
                _ps = o_.parent.matrix_world.to_scale()
                _scl = Vector([_scl[i] / _ps[i] if abs(_ps[i]) > 1e-6 else 0.0 for i in range(3)])
            acts[n_] = {"kind": k_, "vis": bx_ is not None, "box": bx_, "txt": txt_, "sc": round(max(abs(v_) for v_ in _scl), 3),
                        "loc": [round(loc.x, 3), round(loc.y, 3), round(loc.z, 3)],
                        "col": _probe_col(ms[0]) if ms else None, "col2": _probe_col(ex[0]) if ex else None,
                        "parent": (o_.parent.name if o_.parent is not None and o_.parent.name in roots else None)}
        hb, _ht = _box(hud)
        samples.append({"t": float(t_), "frame": fr_, "actors": acts, "title_box": hb})
    info = {"size": [PW, PH], "world": _W.get("on"), "loop": bool(_W.get("loop_on")), "end": END_S,
            "frame_end": sc.frame_end, "events": _EVLOG,
            "wact": {n_: _WACT[n_].get("kind") for n_ in _WACT},
            "font": _FONT.get("name"), "samples": samples}
    with open(os.path.join(OUT, "probe_out.json"), "w") as fh_:
        _json.dump(info, fh_)
    print("RR_PROBE", len(samples), "samples", len(roots), "actors", len(_EVLOG), "events")
_probe_run()
if MODE == "probe":   # Phase 6 calibration / checks-only: no pixels
    print("RR_DONE")
    raise SystemExit(0)
sc.render.image_settings.file_format = "PNG"
_pct = max(10, min(int(ARGS[1]) if len(ARGS) > 1 else 50, 100))
sc.render.resolution_percentage = _pct
if MODE == "stills":
    if len(ARGS) > 2 and ARGS[2]:
        _frames = [int(x) for x in ARGS[2].split(",")]
    else:
        _n = sc.frame_end
        _frames = sorted(set(max(1, min(_n, int(round(_n * f)))) for f in (0.2, 0.45, 0.7, 0.98)))
    for _fr in _frames:
        sc.frame_set(_fr)
        sc.render.filepath = f"{OUT}/still_{_fr:04d}.png"
        bpy.ops.render.render(write_still=True)
    print("RR_STILLS", ",".join(str(x) for x in _frames))
    # Phase 4: CLOSE-UP crops for the quality gate (world helpers register focus boxes, e.g. boarding, the checkpoint):
    # the same frame rendered at full resolution, cropped to that box (frame aspect), so small actors stay readable
    _foc = sorted(_W.get("focus", []) if "_W" in globals() else [], key=lambda f_: f_[0])[:3]
    if _foc:
        from bpy_extras.object_utils import world_to_camera_view as _w2c
        sc.render.resolution_percentage = 100
        _asp = sc.render.resolution_x / sc.render.resolution_y
        for _ti, _lab, (_x0, _y0, _x1, _y1) in _foc:
            _fr = max(1, min(sc.frame_end, F(_ti)))
            sc.frame_set(_fr)
            _pts = [_w2c(sc, sc.camera, Vector((_x, _y, _z))) for _x in (_x0, _x1) for _y in (_y0, _y1) for _z in (0.0, 0.9)]
            _u0, _u1 = max(0.0, min(p_.x for p_ in _pts)), min(1.0, max(p_.x for p_ in _pts))
            _v0, _v1 = max(0.0, min(p_.y for p_ in _pts)), min(1.0, max(p_.y for p_ in _pts))
            _w, _h = _u1 - _u0, (_v1 - _v0)
            # grow the box to the frame aspect (in pixels) around its centre
            _cu, _cv = (_u0 + _u1) / 2, (_v0 + _v1) / 2
            _wp, _hp = _w * sc.render.resolution_x, _h * sc.render.resolution_y
            if _wp / max(_hp, 1) < _asp:
                _wp = _hp * _asp
            else:
                _hp = _wp / _asp
            _w, _h = min(1.0, _wp / sc.render.resolution_x), min(1.0, _hp / sc.render.resolution_y)
            _cu = min(max(_cu, _w / 2), 1 - _w / 2); _cv = min(max(_cv, _h / 2), 1 - _h / 2)
            sc.render.use_border = True; sc.render.use_crop_to_border = True
            sc.render.border_min_x, sc.render.border_max_x = _cu - _w / 2, _cu + _w / 2
            sc.render.border_min_y, sc.render.border_max_y = _cv - _h / 2, _cv + _h / 2
            sc.render.filepath = f"{OUT}/focus_{_fr:04d}.png"
            bpy.ops.render.render(write_still=True)
            print("RR_FOCUS", _fr, _lab)
        sc.render.use_border = False
    if _W.get("loop_on"):   # seam check stills: the first and the last frame of the loop
        sc.render.resolution_percentage = _pct
        for _fr in (1, sc.frame_end):
            sc.frame_set(_fr)
            sc.render.filepath = f"{OUT}/seam_{_fr:04d}.png"
            bpy.ops.render.render(write_still=True)
else:
    print("RR_FRAMES", sc.frame_start, sc.frame_end)
    sc.render.filepath = f"{OUT}/f_"
    bpy.ops.render.render(animation=True)
if _W.get("loop_on"):
    print("RR_LOOP on", sc.frame_end)
print("RR_DONE")
'''


def _guard(body: str) -> str:
    """Phase 5: run every top-level statement of the (validated) story body inside try/except, so one failing call
    (e.g. a helper given a wrong argument) is dropped with an RR_WARN instead of killing the whole Blender run."""
    import ast
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return body
    out = []
    for st in tree.body:
        if isinstance(st, (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.If, ast.While)):
            msg = ast.parse(f"_warn(f'line {st.lineno} failed and was skipped: {{_e!r}}')").body
            out.append(ast.Try(body=[st], handlers=[ast.ExceptHandler(type=ast.Name("Exception", ast.Load()), name="_e", body=msg)],
                               orelse=[], finalbody=[]))
        else:
            out.append(st)
    tree.body = out
    ast.fix_missing_locations(tree)
    return ast.unparse(tree)


def build(body: str, loop: bool = False) -> str:
    """loop=True (service option) makes world() loop even if the scene did not ask for it."""
    pre = '_W["loop_req"] = True\n' if loop else ""
    return PREAMBLE + pre + _guard(body.rstrip()) + "\n" + TAIL


# Names the story body may call (documented in README).
KIT_HELPERS = ["F", "hexrgb", "mat", "key", "keyv", "smooth", "cyl", "box", "curved_label", "plane", "pop", "unpop",
               "cyc", "area"]
SERVICE_HELPERS = ["set_length", "set_background", "empty", "default_lights", "camera", "text3d"]
# Phase 2 stage helpers (the AI should use these; times in seconds, positions (x, z) on the y=0 plane).
STAGE_HELPERS = ["stage", "card", "label", "badge", "arrow", "icon_agent", "icon_db", "appear", "disappear", "move",
                 "recolour", "dim", "pulse", "breathe", "slot", "place", "settle_row", "icon_plane", "icon_tower",
                 "runway", "barrier", "open_barrier", "close_barrier", "gate_marker", "icon_shield",
                 "flag_rogue", "icon_person", "crowd", "enter", "exit_to", "go_to", "merge_into",
                 # Phase 2e worlds
                 "world", "passengers", "fly_in", "land", "taxi", "dock", "board", "clear", "hold_at", "turn_away",
                 "depart",
                 # Phase 3
                 "title",
                 # Phase 5
                 "tag", "hold_for_approval", "approve", "done"]
# Names defined by the wrapper that the body must not rebind.
RESERVED = set(KIT_HELPERS + SERVICE_HELPERS + STAGE_HELPERS + ["SAFE_X", "SAFE_Z", "PALETTE", "AP", "WORLD_VIEWS", "GRID_X", "GRID_Z", "STAGE_Y_BACK", "ARGS", "MODE", "HERE", "OUT", "FPS", "END_S", "MAX_S", "sc", "bg",
                                                 "w", "ee", "enames", "bpy", "bmesh", "math", "Vector"])
