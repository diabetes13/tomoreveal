"""Made by TomoReveal. Builds this folder's movie as a Blender scene, and sends work back to TomoReveal.

In Blender: Scripting tab, Open this file, press Run (the triangle). Or start Blender with:  blender --python <this file>
The movie becomes a scene of its own beside whatever is open. In the 3D view press N: the TomoReveal tab has the buttons
that send the camera, objects or a rendered movie back. Run this file again after reopening a saved .blend to get the
buttons back (nothing is built twice)."""
# (TomoReveal copies this file into the folder it writes; it uses only Blender's own Python with NumPy. Steps that differ
# between Blender versions are tried one after another: see first().)
import json
import math
import os
import time

import numpy as np

try:
    import bpy
except ImportError:  # (read by TomoReveal itself or its tests: only the calculations are used)
    bpy = None

FOLDER = ""  # (filled in by TomoReveal; the folder this file is in when it was moved)
SCENE, INBOX, MOVIE, PICTURES = "scene.json", "from_blender.json", "from_blender.mp4", "from_blender_pictures"
SENSOR = 24.0


# ---- calculations (no Blender needed)

def lens_of(fov):
    """Focal length (mm) for a vertical view angle in degrees, on a sensor SENSOR mm high."""
    return SENSOR / 2.0 / math.tan(math.radians(float(fov)) / 2.0)


def vertical_view(kind, lens, sensor_width, sensor_height, fit, ortho_scale, width, height):
    """(vertical view angle in degrees or None, height of an orthographic view or None) of any Blender camera."""
    if fit == "AUTO":
        side, across = sensor_width, width >= height  # (the sensor's width lies along the picture's longer side)
    else:
        across = fit == "HORIZONTAL"; side = sensor_width if across else sensor_height
    share = height / float(width) if across else 1.0
    if kind == "ORTHO":
        return None, float(ortho_scale) * share
    return math.degrees(2.0 * math.atan(side / 2.0 / float(lens) * share)), None


def linear(rgb):
    """A colour on the screen (0..1) as the linear light Blender's shaders use."""
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (float(x) for x in rgb))


def read_ply(path):
    """(points (n, 3), triangles (m, 3)) of a binary .ply as TomoReveal writes it."""
    with open(path, "rb") as f:
        n = m = 0
        while True:
            line = f.readline().strip()
            if line.startswith(b"element vertex"):
                n = int(line.split()[-1])
            elif line.startswith(b"element face"):
                m = int(line.split()[-1])
            elif line == b"end_header":
                break
            elif not line and f.tell() >= os.path.getsize(path):
                raise ValueError("not a whole .ply file: " + path)
        pts = np.frombuffer(f.read(12 * n), "<f4").reshape(-1, 3)
        rec = np.frombuffer(f.read(13 * m), np.dtype([("n", "u1"), ("v", "<i4", 3)]))
    if len(pts) != n or len(rec) != m:
        raise ValueError("not a whole .ply file: " + path)
    return pts, rec["v"]


def write_ply(path, pts, tri):
    """The same kind of file, whole or not at all."""
    pts = np.asarray(pts, "<f4").reshape(-1, 3); tri = np.asarray(tri, "<i4").reshape(-1, 3)
    rec = np.empty(len(tri), np.dtype([("n", "u1"), ("v", "<i4", 3)])); rec["n"] = 3; rec["v"] = tri
    head = ("ply\nformat binary_little_endian 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
            "element face %d\nproperty list uchar int vertex_indices\nend_header\n" % (len(pts), len(tri)))
    with open(path + ".tmp", "wb") as f:
        f.write(head.encode("ascii")); f.write(pts.tobytes()); f.write(rec.tobytes())
    os.replace(path + ".tmp", path)


def write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def free_name(folder, stem, ending):
    """A file name not used yet: nothing sent before is written over (it may be in a movie)."""
    path = os.path.join(folder, stem + ending); i = 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s_%d%s" % (stem, i, ending)); i += 1
    return path


# ---- small helpers in Blender

def first(*ways):
    """The first of these that works in this Blender version (True), or False."""
    for way in ways:
        try:
            way(); return True
        except (AttributeError, TypeError, ValueError, KeyError, RuntimeError):
            continue
    return False


def keyed(owner, path, keys, put=None):
    """Keyframes [[frame, value], ...] on owner.path (one key only: just the value)."""
    for frame, value in keys:
        if put:
            put(value)
        else:
            setattr(owner, path, value)
        if len(keys) > 1:
            owner.keyframe_insert(data_path=path, frame=frame)


def moved(obj, keys):
    """Keyframes [[frame, x, y, z, qw, qx, qy, qz, sx, sy, sz], ...]."""
    obj.rotation_mode = "QUATERNION"
    for k in keys:
        obj.location, obj.rotation_quaternion, obj.scale = k[1:4], k[4:8], k[8:11]
        if len(keys) > 1:
            for path in ("location", "rotation_quaternion", "scale"):
                obj.keyframe_insert(data_path=path, frame=k[0])


def add_mesh(name, pts, tri, smooth=True):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts)); me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    me.loops.add(3 * len(tri)); me.loops.foreach_set("vertex_index", np.asarray(tri, np.int32).ravel())
    me.polygons.add(len(tri)); me.polygons.foreach_set("loop_start", np.arange(0, 3 * len(tri), 3, dtype=np.int32))
    first(lambda: me.polygons.foreach_set("loop_total", np.full(len(tri), 3, np.int32)))  # (worked out by newer versions)
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(tri), bool))
    me.update(calc_edges=True); me.validate()
    return me


def new_tree(owner):
    """The empty node tree of a material or world."""
    if getattr(owner, "node_tree", None) is None:
        owner.use_nodes = True
    owner.node_tree.nodes.clear()
    return owner.node_tree


def see_through(mat):
    first(lambda: setattr(mat, "surface_render_method", "DITHERED"), lambda: setattr(mat, "blend_method", "HASHED"))
    first(lambda: setattr(mat, "shadow_method", "HASHED"))


def value_node(tree, label, keys):
    n = tree.nodes.new("ShaderNodeValue"); n.label = n.name = label; out = n.outputs[0]
    keyed(out, "default_value", keys)
    return out


def times(tree, a, b, how="MULTIPLY"):
    n = tree.nodes.new("ShaderNodeMath"); n.operation = how
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            tree.links.new(v, n.inputs[i])
    return n.outputs[0]


# ---- the scene

def surface_material(o, plane):
    """Colour and opacity as in the movie; what lies under the "Reveal plane" is not there yet."""
    mat = bpy.data.materials.new(o["name"]); tree = new_tree(mat); see_through(mat)
    out = tree.nodes.new("ShaderNodeOutputMaterial"); b = tree.nodes.new("ShaderNodeBsdfPrincipled")
    keyed(b.inputs["Base Color"], "default_value", [[f, linear(c) + (1.0,)] for f, c in o["colour"]])
    b.inputs["Roughness"].default_value = 0.6
    alpha = value_node(tree, "Opacity", o["opacity"])
    if plane is not None:
        at = tree.nodes.new("ShaderNodeTexCoord"); at.object = plane
        xyz = tree.nodes.new("ShaderNodeSeparateXYZ"); tree.links.new(at.outputs["Object"], xyz.inputs[0])
        alpha = times(tree, alpha, times(tree, xyz.outputs[2], 0.0, "GREATER_THAN"))
    tree.links.new(alpha, b.inputs["Alpha"]); tree.links.new(b.outputs[0], out.inputs["Surface"])
    first(lambda: setattr(mat, "diffuse_color", linear(o["colour"][0][1]) + (1.0,)))
    return mat


def slice_plane(d, folder, frames):
    """The tomogram slice: a sheet that moves as in the movie and shows the matching grey picture (slice.mp4)."""
    me = add_mesh("Tomogram slice", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 1, 2), (0, 2, 3)], smooth=False)
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.array([(0, 1), (1, 1), (1, 0), (0, 1), (1, 0), (0, 0)], np.float32).ravel())  # (row 0 is the top)
    obj = bpy.data.objects.new("Tomogram slice", me); moved(obj, d["matrix"])
    mat = bpy.data.materials.new("Tomogram slice"); tree = new_tree(mat); see_through(mat); me.materials.append(mat)
    img = bpy.data.images.load(os.path.join(folder, d["file"])); t = tree.nodes.new("ShaderNodeTexImage"); t.image = img
    t.extension = "EXTEND"; iu = t.image_user
    iu.frame_duration = frames; iu.frame_start = 1; iu.frame_offset = 0; iu.use_auto_refresh = True
    glow = tree.nodes.new("ShaderNodeEmission"); clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    mix = tree.nodes.new("ShaderNodeMixShader"); out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(t.outputs["Color"], glow.inputs["Color"])
    tree.links.new(value_node(tree, "Opacity", d["opacity"]), mix.inputs[0])
    tree.links.new(clear.outputs[0], mix.inputs[1]); tree.links.new(glow.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs["Surface"])
    hidden(obj, d["opacity"])
    return obj


def hidden(obj, opacity):
    """Left out of the picture while its opacity is 0."""
    keys = [[f, bool(v < 0.002)] for f, v in opacity]
    keys = [k for i, k in enumerate(keys) if i in (0, len(keys) - 1) or k[1] != keys[i - 1][1] or k[1] != keys[i + 1][1]]
    keyed(obj, "hide_render", keys); keyed(obj, "hide_viewport", keys)


def background(scene, rgb):
    """The movie's background for the eye; a soft grey light for the surfaces."""
    w = bpy.data.worlds.new("TomoReveal"); scene.world = w; tree = new_tree(w)
    eye, light, ray, mix, out = (tree.nodes.new("ShaderNode" + n) for n in
                                 ("Background", "Background", "LightPath", "MixShader", "OutputWorld"))
    eye.inputs["Color"].default_value = linear(rgb) + (1.0,); light.inputs["Color"].default_value = (1, 1, 1, 1)
    light.inputs["Strength"].default_value = 0.5
    tree.links.new(ray.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(light.outputs[0], mix.inputs[1]); tree.links.new(eye.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs["Surface"])


def camera(scene, d):
    data = bpy.data.cameras.new("TomoReveal camera"); obj = bpy.data.objects.new("TomoReveal camera", data)
    scene.collection.objects.link(obj); scene.camera = obj
    data.sensor_fit = "VERTICAL"; data.sensor_height = SENSOR; data.clip_start, data.clip_end = d["clip"]
    if d.get("height"):
        data.type = "ORTHO"; keyed(data, "ortho_scale", d["height"])
    else:
        keyed(data, "lens", [[f, lens_of(v)] for f, v in d["fov"]])
    moved(obj, d["matrix"])
    sun = bpy.data.objects.new("Light", bpy.data.lights.new("Light", "SUN")); scene.collection.objects.link(sun)
    sun.data.energy = 2.5; sun.parent = obj; sun.rotation_euler = (math.radians(-25), math.radians(-20), 0)  # (goes with the camera)
    return obj


def build(folder):
    with open(os.path.join(folder, SCENE), encoding="utf-8") as f:
        d = json.load(f)
    scene = bpy.data.scenes.new("TomoReveal: " + d["name"]); scene["tomoreveal_folder"] = folder; scene["tomoreveal_id"] = d["id"]
    scene.frame_start, scene.frame_end = 1, d["frames"]
    r = scene.render; r.fps = d["fps"]; r.fps_base = 1.0; r.resolution_x, r.resolution_y = d["size"]; r.resolution_percentage = 100
    first(lambda: setattr(r, "engine", "BLENDER_EEVEE_NEXT"), lambda: setattr(r, "engine", "BLENDER_EEVEE"))
    first(lambda: setattr(scene.view_settings, "view_transform", "Standard"))  # (the colours as they are in TomoReveal)
    background(scene, d["background"]); camera(scene, d["camera"])
    plane = None
    if d.get("reveal"):
        plane = bpy.data.objects.new("Reveal plane", None); scene.collection.objects.link(plane); moved(plane, d["reveal"])
        first(lambda: setattr(plane, "empty_display_size", 2.0))
    for o in d["objects"]:
        me = add_mesh(o["name"], *read_ply(os.path.join(folder, o["file"]))); obj = bpy.data.objects.new(o["name"], me)
        scene.collection.objects.link(obj); me.materials.append(surface_material(o, plane)); hidden(obj, o["opacity"])
        if o.get("matrix"):
            moved(obj, o["matrix"])
    if d.get("slice"):
        scene.collection.objects.link(slice_plane(d["slice"], folder, d["frames"]))
    for f, name in d["parts"]:
        scene.timeline_markers.new(name, frame=f)
    return scene


# ---- back to TomoReveal

def scene_facts(scene):
    folder = scene.get("tomoreveal_folder") or ""
    if not os.path.isfile(os.path.join(folder, SCENE)):
        folder = here()
    with open(os.path.join(folder, SCENE), encoding="utf-8") as f:
        return folder, json.load(f)


def tell(folder, d, what, **more):
    """The note TomoReveal looks for (written last, so what it names is whole)."""
    write_json(os.path.join(folder, INBOX), dict(more, what=what, id=d["id"], time=time.time()))


def send_camera(context):
    scene = context.scene; folder, d = scene_facts(scene); cam = scene.camera
    if cam is None or cam.type != "CAMERA":
        raise RuntimeError("This scene has no camera. Add one (Add > Camera) and send it again.")
    now = scene.frame_current; r = scene.render; rows = []
    try:
        for f in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(f); dg = context.evaluated_depsgraph_get(); c = cam.evaluated_get(dg); m = c.matrix_world; k = c.data
            w, h = r.resolution_x * r.pixel_aspect_x, r.resolution_y * r.pixel_aspect_y
            fov, tall = vertical_view(k.type, k.lens, k.sensor_width, k.sensor_height, k.sensor_fit, k.ortho_scale, w, h)
            rows.append(dict(matrix=[[float(m[i][j]) for j in range(4)] for i in range(3)], fov=fov, height=tall))
    finally:
        scene.frame_set(now)
    path = free_name(folder, "camera_from_blender", ".json")
    write_json(path, dict(made_by="TomoReveal in Blender", what="camera", fps=r.fps / r.fps_base, frames=rows,
                          unit=d["unit"], centre=d["centre"], shape=d["shape"], id=d["id"]))
    tell(folder, d, "camera", file=os.path.basename(path))
    return "Sent the camera (%d frames) to TomoReveal." % len(rows)


def send_objects(context):
    folder, d = scene_facts(context.scene); dg = context.evaluated_depsgraph_get(); out = []
    for obj in context.selected_objects:
        if obj.type not in ("MESH", "CURVE", "SURFACE", "FONT", "META"):
            continue
        e = obj.evaluated_get(dg); me = e.to_mesh()
        if me is None or not len(me.vertices):
            continue
        me.calc_loop_triangles(); p = np.empty(3 * len(me.vertices), np.float32); me.vertices.foreach_get("co", p)
        t = np.empty(3 * len(me.loop_triangles), np.int32); me.loop_triangles.foreach_get("vertices", t); e.to_mesh_clear()
        if not len(t):
            continue
        m = np.array([[float(obj.matrix_world[i][j]) for j in range(4)] for i in range(4)])
        p = p.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]; t = t.reshape(-1, 3)
        if np.linalg.det(m[:3, :3]) < 0:  # (mirrored in Blender: its triangles face the other way)
            t = t[:, ::-1]
        stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in obj.name)[:60] or "object"
        path = free_name(folder, stem + "_from_blender", ".ply")
        write_ply(path, p / d["unit"] * d["angstrom"], t)  # (Å, as every model file)
        mat = obj.active_material; c = tuple(mat.diffuse_color)[:3] if mat else (0.7, 0.7, 0.7)
        out.append(dict(name=obj.name, file=os.path.basename(path), colour=[float(v) for v in c],
                        middle=[float(v) for v in (p.min(0) + p.max(0)) / 2.0 / d["unit"] + np.array(d["centre"])]))
    if not out:
        raise RuntimeError("Select the objects to send first (click them in the 3D view).")
    path = free_name(folder, "objects_from_blender", ".json")
    write_json(path, dict(made_by="TomoReveal in Blender", what="objects", objects=out, shape=d["shape"], angstrom=d["angstrom"], id=d["id"]))
    tell(folder, d, "objects", file=os.path.basename(path))
    return "Sent %d object%s to TomoReveal." % (len(out), "" if len(out) == 1 else "s")


def movie_output(scene, folder):
    """An MP4 where this Blender offers it that way, else numbered pictures (TomoReveal makes a movie of them)."""
    r = scene.render; s = r.image_settings; path = free_name(folder, "from_blender", ".mp4")

    def video():
        first(lambda: setattr(s, "media_type", "VIDEO"))  # (Blender 5: before the format)
        s.file_format = "FFMPEG"
        r.ffmpeg.format = "MPEG4"; r.ffmpeg.codec = "H264"
        first(lambda: setattr(r.ffmpeg, "constant_rate_factor", "HIGH"))
    if first(video):
        r.use_file_extension = False; r.filepath = path
        return "movie", path
    first(lambda: setattr(s, "media_type", "IMAGE"))
    s.file_format = "PNG"; path = free_name(folder, PICTURES, ""); os.makedirs(path)
    r.use_file_extension = True; r.filepath = os.path.join(path, "####")
    return "pictures", path


_WAITING = {}


def rendered(scene, *_):
    got = _WAITING.pop(scene.name, None)
    if got:
        folder, d, what, path = got
        tell(folder, d, what, file=os.path.basename(path), fps=scene.render.fps / scene.render.fps_base, start=scene.frame_start)


def stopped(scene, *_):
    _WAITING.pop(scene.name, None)


def render_movie(context):
    scene = context.scene; folder, d = scene_facts(scene); what, path = movie_output(scene, folder)
    for handlers, fn in ((bpy.app.handlers.render_complete, rendered), (bpy.app.handlers.render_cancel, stopped)):
        for old in [h for h in handlers if getattr(h, "__name__", "") == fn.__name__]:
            handlers.remove(old)
        handlers.append(fn)
    _WAITING[scene.name] = (folder, d, what, path)
    bpy.ops.render.render("INVOKE_DEFAULT", animation=True, scene=scene.name)
    return "Drawing the movie. TomoReveal offers the movie when it is finished."


BUTTONS = (("render", "Render the movie and send it", "Draw every frame, then offer the movie to TomoReveal", render_movie),
           ("camera", "Send the camera", "The camera's whole flight becomes a part in TomoReveal", send_camera),
           ("objects", "Send the selected objects", "The selected objects become models in TomoReveal, at the same place", send_objects))


def register():
    def operator(key, label, tip, fn):
        def execute(self, context):
            try:
                self.report({"INFO"}, fn(context)); return {"FINISHED"}
            except (OSError, RuntimeError, ValueError, KeyError) as e:
                self.report({"ERROR"}, str(e)); return {"CANCELLED"}
        return type("TOMOREVEAL_OT_" + key, (bpy.types.Operator,),
                    dict(bl_idname="tomoreveal." + key, bl_label=label, bl_description=tip, execute=execute))

    def draw(self, context):
        for key, *_ in BUTTONS:
            self.layout.operator("tomoreveal." + key)
    panel = type("TOMOREVEAL_PT_panel", (bpy.types.Panel,), dict(bl_label="TomoReveal", bl_idname="TOMOREVEAL_PT_panel",
                 bl_space_type="VIEW_3D", bl_region_type="UI", bl_category="TomoReveal", draw=draw))
    for cls in [operator(*b) for b in BUTTONS] + [panel]:
        old = getattr(bpy.types, cls.__name__, None)
        if old is not None:
            first(lambda old=old: bpy.utils.unregister_class(old))
        bpy.utils.register_class(cls)


def here():
    for p in (FOLDER, os.path.dirname(os.path.abspath(globals().get("__file__") or "."))):
        if p and os.path.isfile(os.path.join(p, SCENE)):
            return p
    raise RuntimeError("scene.json was not found beside this file. Keep the files TomoReveal wrote together.")


def main():
    register(); folder = here()
    with open(os.path.join(folder, SCENE), encoding="utf-8") as f:
        name = json.load(f)["id"]
    scene = next((s for s in bpy.data.scenes if s.get("tomoreveal_id") == name), None) or build(folder)
    scene["tomoreveal_folder"] = folder
    if bpy.context.window is not None:
        bpy.context.window.scene = scene
        for area in bpy.context.window.screen.areas:  # (seen through the movie's camera)
            if area.type == "VIEW_3D":
                first(lambda a=area: setattr(a.spaces.active.region_3d, "view_perspective", "CAMERA"))
                first(lambda a=area: setattr(a.spaces.active.shading, "type", "MATERIAL"))
    scene.frame_set(1)
    return scene


if __name__ == "__main__" and bpy is not None:
    main()
