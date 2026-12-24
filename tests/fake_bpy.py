"""A stand-in for Blender's Python (Blender is not needed for the tests, and none was available when this was written):
only the names blender_script.py may use, by what is known of Blender 3.6, 4.2 and 5. Anything else raises, as in Blender.
It keeps every keyframe, so a test can ask where things are at a frame. It does not prove the script runs in Blender."""
import types

import numpy as np


def _near(keys, f):
    ks = sorted(keys)
    if f <= ks[0]:
        return keys[ks[0]]
    if f >= ks[-1]:
        return keys[ks[-1]]
    i = np.searchsorted(ks, f, side="right") - 1; a, b = ks[i], ks[i + 1]; u = (f - a) / (b - a); x, y = keys[a], keys[b]
    if isinstance(x, bool):
        return x
    return tuple((1 - u) * np.asarray(x, float) + u * np.asarray(y, float)) if np.ndim(x) else (1 - u) * x + u * y


class Thing:
    _has = ()

    def __init__(self, **kw):
        object.__setattr__(self, "_keys", {}); object.__setattr__(self, "_props", {})
        for k, v in kw.items():
            object.__setattr__(self, k, v)

    def __setattr__(self, k, v):
        if k not in self._has and k not in self.__dict__:
            raise AttributeError(f"{type(self).__name__} has no {k!r}")
        object.__setattr__(self, k, v)

    def keyframe_insert(self, data_path, frame):
        self._keys.setdefault(data_path, {})[frame] = getattr(self, data_path)

    def at(self, path, f):
        return _near(self._keys[path], f) if path in self._keys else getattr(self, path)

    def __setitem__(self, k, v): self._props[k] = v
    def get(self, k, d=None): return self._props.get(k, d)


class Arr:
    def __init__(self, width): self.w, self.n, self.d = width, 0, {}
    def add(self, n): self.n += n
    def __len__(self): return self.n
    def foreach_set(self, name, a):
        w = self.w[name]
        if len(a) != w * self.n:
            raise RuntimeError(f"{name}: wrong length")
        self.d[name] = np.array(a)
    def foreach_get(self, name, out): out[:] = self.d[name]


class Mesh(Thing):
    def __init__(self, name, version):
        poly = dict(loop_start=1, use_smooth=1)
        if version < 4:
            poly["loop_total"] = 1
        super().__init__(name=name, vertices=Arr(dict(co=3)), loops=Arr(dict(vertex_index=1)), polygons=Arr(poly), materials=[], loop_triangles=None)
        me = self

        class UV(list):
            def new(self, name):
                a = Arr(dict(uv=2)); a.n = len(me.loops); self.append(a); return types.SimpleNamespace(data=a)
        object.__setattr__(self, "uv_layers", UV())
    def update(self, calc_edges=False): pass
    def validate(self): return False
    def calc_loop_triangles(self):
        a = Arr(dict(vertices=3)); a.n = len(self.polygons); a.d["vertices"] = self.loops.d["vertex_index"]; object.__setattr__(self, "loop_triangles", a)


class Obj(Thing):
    _has = ("location", "rotation_quaternion", "rotation_euler", "scale", "rotation_mode", "parent", "hide_render", "hide_viewport", "empty_display_size")

    def __init__(self, name, data, bpy):
        super().__init__(name=name, data=data, bpy=bpy, type={Mesh: "MESH", Cam: "CAMERA", Light: "LIGHT"}.get(type(data), "EMPTY"),
                         location=(0, 0, 0), rotation_quaternion=(1, 0, 0, 0), scale=(1, 1, 1))
    @property
    def matrix_world(self):
        from scipy.spatial.transform import Rotation
        f = self.bpy.context.scene.frame_current; q = np.array(self.at("rotation_quaternion", f), float); T = np.eye(4)
        T[:3, :3] = Rotation.from_quat([q[1], q[2], q[3], q[0]]).as_matrix() * np.array(self.at("scale", f), float); T[:3, 3] = self.at("location", f)
        return T.tolist()
    @property
    def active_material(self): return self.data.materials[0] if self.data.materials else None
    def evaluated_get(self, dg):
        k = self.data; f = self.bpy.context.scene.frame_current
        if isinstance(k, Cam):
            v = {n: k.at(n, f) for n in Cam._has}
            return types.SimpleNamespace(matrix_world=self.matrix_world, data=types.SimpleNamespace(**v))
        return types.SimpleNamespace(to_mesh=lambda: k, to_mesh_clear=lambda: None)


class Cam(Thing):
    _has = ("type", "lens", "sensor_fit", "sensor_width", "sensor_height", "ortho_scale", "clip_start", "clip_end")
    def __init__(self): super().__init__(type="PERSP", lens=50.0, sensor_fit="AUTO", sensor_width=36.0, sensor_height=24.0, ortho_scale=6.0, clip_start=.1, clip_end=100.0)


class Light(Thing):
    _has = ("energy",)


class Socket(Thing):
    _has = ("default_value",)


NODES = {"ShaderNodeOutputMaterial": (["Surface", "Volume", "Displacement"], []), "ShaderNodeValue": ([], ["Value"]), "ShaderNodeMath": ([0, 1, 2], ["Value"]),
         "ShaderNodeBsdfPrincipled": (["Base Color", "Roughness", "Alpha"], ["BSDF"]), "ShaderNodeTexCoord": ([], ["Generated", "Normal", "UV", "Object"]),
         "ShaderNodeSeparateXYZ": (["Vector"], ["X", "Y", "Z"]), "ShaderNodeTexImage": (["Vector"], ["Color", "Alpha"]), "ShaderNodeEmission": (["Color", "Strength"], ["Emission"]),
         "ShaderNodeBsdfTransparent": (["Color"], ["BSDF"]), "ShaderNodeMixShader": (["Fac", 1, 2], ["Shader"]), "ShaderNodeBackground": (["Color", "Strength"], ["Background"]),
         "ShaderNodeLightPath": ([], ["Is Camera Ray"]), "ShaderNodeOutputWorld": (["Surface", "Volume"], [])}


class Sockets(dict):
    def __getitem__(self, k): return list(self.values())[k] if isinstance(k, int) and k not in self else dict.__getitem__(self, k)


class Node(Thing):
    _has = ("label", "name", "operation", "object", "image", "extension")
    def __init__(self, kind):
        i, o = NODES[kind]
        super().__init__(kind=kind, inputs=Sockets({n: Socket() for n in i}), outputs=Sockets({n: Socket() for n in o}))
        if kind == "ShaderNodeTexImage":
            u = type("User", (Thing,), dict(_has=("frame_duration", "frame_start", "frame_offset", "use_auto_refresh")))(); object.__setattr__(self, "image_user", u)


class Tree:
    def __init__(self):
        self.made, self.joined = [Node("ShaderNodeOutputMaterial")], []; me = self
        self.nodes = types.SimpleNamespace(clear=me.made.clear, new=lambda kind: me.made.append(Node(kind)) or me.made[-1])

        def new(a, b):
            assert any(a in n.outputs.values() for n in me.made) and any(b in n.inputs.values() for n in me.made), "a link the wrong way round"
            me.joined.append((a, b))
        self.links = types.SimpleNamespace(new=new)


class Owner(Thing):
    def __init__(self, name, version, has):
        type(self)._has = ("use_nodes", "diffuse_color") + has
        super().__init__(name=name, node_tree=Tree() if version >= 5 else None, diffuse_color=(.8, .8, .8, 1))
    def __setattr__(self, k, v):
        super().__setattr__(k, v)
        if k == "use_nodes" and v and self.node_tree is None:
            object.__setattr__(self, "node_tree", Tree())


def make(version=4.2):
    bpy = types.SimpleNamespace(); link = lambda: types.SimpleNamespace(objects=types.SimpleNamespace(link=lambda o: bpy.linked.append(o)))
    bpy.linked = []; bpy.rendered = []; registered = {}
    engine = "BLENDER_EEVEE_NEXT" if 4.2 <= version < 5 else "BLENDER_EEVEE"

    class Render(Thing):
        _has = ("fps", "fps_base", "resolution_x", "resolution_y", "resolution_percentage", "filepath", "use_file_extension", "engine")
        def __setattr__(self, k, v):
            if k == "engine" and v != engine:
                raise TypeError("enum")
            super().__setattr__(k, v)

    class Image(Thing):
        _has = ("file_format",) + (("media_type",) if version >= 5 else ())
        def __setattr__(self, k, v):
            if k == "file_format" and version >= 5 and (v == "FFMPEG") != (getattr(self, "media_type", "IMAGE") == "VIDEO"):
                raise TypeError("enum")
            super().__setattr__(k, v)
    FF = type("FF", (Thing,), dict(_has=("format", "codec", "constant_rate_factor")))
    View = type("View", (Thing,), dict(_has=("view_transform",)))

    class Scene(Thing):
        _has = ("frame_start", "frame_end", "camera", "world")
        def __init__(self, name):
            super().__init__(name=name, frame_current=1, collection=link(), view_settings=View(), marks=[], camera=None,
                             render=Render(image_settings=Image(), ffmpeg=FF(), fps=24, fps_base=1.0, pixel_aspect_x=1.0, pixel_aspect_y=1.0))
            object.__setattr__(self, "timeline_markers", types.SimpleNamespace(new=lambda n, frame: self.marks.append((frame, n))))
        def frame_set(self, f): object.__setattr__(self, "frame_current", f)
    scenes = [Scene("Scene")]
    bpy.data = types.SimpleNamespace(
        scenes=type("L", (list,), dict(new=lambda s, n: s.append(Scene(n)) or s[-1]))(scenes),
        meshes=types.SimpleNamespace(new=lambda n: Mesh(n, version)), objects=types.SimpleNamespace(new=lambda n, d: Obj(n, d, bpy)),
        materials=types.SimpleNamespace(new=lambda n: Owner(n, version, ("surface_render_method",) if version >= 4.2 else ("blend_method", "shadow_method"))),
        worlds=types.SimpleNamespace(new=lambda n: Owner(n, version, ())), cameras=types.SimpleNamespace(new=lambda n: Cam()),
        lights=types.SimpleNamespace(new=lambda n, t: Light()), images=types.SimpleNamespace(load=lambda p: Thing(path=p, name="i")))
    class Context(types.SimpleNamespace):
        scene = property(lambda s: s.window.scene)
    bpy.context = Context(window=types.SimpleNamespace(scene=None, screen=types.SimpleNamespace(areas=[])), selected_objects=[],
                          evaluated_depsgraph_get=lambda: None)
    bpy.types = types.SimpleNamespace(Operator=type("Operator", (), {}), Panel=type("Panel", (), {}))
    def reg(c): registered[c.__name__] = c; setattr(bpy.types, c.__name__, c)
    bpy.utils = types.SimpleNamespace(register_class=reg, unregister_class=lambda c: registered.pop(c.__name__)); bpy.registered = registered
    bpy.app = types.SimpleNamespace(handlers=types.SimpleNamespace(render_complete=[], render_cancel=[]))
    bpy.ops = types.SimpleNamespace(render=types.SimpleNamespace(render=lambda how, animation, scene: bpy.rendered.append(scene)))
    return bpy
