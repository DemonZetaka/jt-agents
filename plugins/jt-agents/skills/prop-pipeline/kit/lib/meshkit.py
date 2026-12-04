"""Mesh building kit for procedural game props (Blender 4.2 bpy module).
Everything is built into one bmesh per material-indexed object, with explicit UVs.
"""
import math, random
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.geometry import tessellate_polygon

TAU = math.tau


def V(*a):
    return Vector(a)


class MB:
    """Mesh builder: accumulates verts/faces/uvs/material indices, then makes a Blender object."""

    def __init__(self):
        self.verts = []
        self.faces = []
        self.uvs = []
        self.mats = []

    def add(self, verts, faces, uvs, mat):
        """verts: list of Vector; faces: list of index tuples (local); uvs: list (per face) of list of (u,v)."""
        base = len(self.verts)
        self.verts.extend(Vector(v) for v in verts)
        for f, uv in zip(faces, uvs):
            if len(set(f)) < 3:
                continue
            self.faces.append(tuple(base + i for i in f))
            self.uvs.append(list(uv))
            self.mats.append(mat)

    def add_bm(self, bm, mat, uvfn=None, uvlayer=None):
        """Append a bmesh. uvfn(vert_co, face_normal)->(u,v) if no uv layer given."""
        bm.verts.ensure_lookup_table()
        idx = {v: i for i, v in enumerate(bm.verts)}
        verts = [v.co.copy() for v in bm.verts]
        faces, uvs = [], []
        uvl = bm.loops.layers.uv.active if uvlayer is None else uvlayer
        for f in bm.faces:
            faces.append(tuple(idx[l.vert] for l in f.loops))
            if uvl is not None and uvfn is None:
                uvs.append([tuple(l[uvl].uv) for l in f.loops])
            else:
                fn = uvfn or box_uv(1.0)
                uvs.append([fn(l.vert.co, f.normal) for l in f.loops])
        self.add(verts, faces, uvs, mat)

    def merge(self, other, matrix=None):
        base = len(self.verts)
        self.verts.extend((matrix @ v) if matrix else v.copy() for v in other.verts)
        for f, uv, m in zip(other.faces, other.uvs, other.mats):
            self.faces.append(tuple(base + i for i in f))
            self.uvs.append(list(uv))
            self.mats.append(m)

    def transform(self, matrix):
        self.verts = [matrix @ v for v in self.verts]
        return self

    def bounds(self):
        if not self.verts:
            return Vector((0, 0, 0)), Vector((0, 0, 0))
        xs = [v.x for v in self.verts]; ys = [v.y for v in self.verts]; zs = [v.z for v in self.verts]
        return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))

    def to_object(self, name, sharp_deg=32.0, weld=1e-5):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        me.update()
        uvl = me.uv_layers.new(name="UVMap")
        li = 0
        for p, uv in zip(me.polygons, self.uvs):
            for k in range(p.loop_total):
                uvl.data[li + k].uv = uv[k] if k < len(uv) else (0, 0)
            li += p.loop_total
        for p, m in zip(me.polygons, self.mats):
            p.material_index = m
            p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        # weld, sharp edges by angle
        bm = bmesh.new()
        bm.from_mesh(me)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
        thr = math.radians(sharp_deg)
        for e in bm.edges:
            if len(e.link_faces) == 2:
                try:
                    e.smooth = e.calc_face_angle() < thr
                except ValueError:
                    pass
            else:
                e.smooth = False
        bm.to_mesh(me)
        bm.free()
        me.update()
        return ob


# ---------- uv helpers ----------
def box_uv(scale=1.0, offset=(0, 0)):
    def fn(co, n):
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if az >= ax and az >= ay:
            u, v = co.x, co.y
        elif ax >= ay:
            u, v = co.y, co.z
        else:
            u, v = co.x, co.z
        return (u * scale + offset[0], v * scale + offset[1])
    return fn


def planar_uv(axis="z", scale=1.0, offset=(0, 0)):
    def fn(co, n):
        if axis == "z":
            u, v = co.x, co.y
        elif axis == "y":
            u, v = co.x, co.z
        else:
            u, v = co.y, co.z
        return (u * scale + offset[0], v * scale + offset[1])
    return fn


def rect_uv(u0, v0, u1, v1):
    """Map a face's local (0..1,0..1) into a uv rect; used by callers that pass normalized uvs."""
    def fn(s, t):
        return (u0 + (u1 - u0) * s, v0 + (v1 - v0) * t)
    return fn


# ---------- primitives ----------
def _bm_cube(size, center=(0, 0, 0), chamfer=0.0, segments=1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if chamfer > 0:
        bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=min(chamfer, min(size) * 0.45), offset_type="OFFSET",
                        segments=segments, profile=0.5 if segments > 1 else 0.5, affect="EDGES", clamp_overlap=True)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    bm.normal_update()
    return bm


def cbox(mb, size, center, mat, chamfer=0.004, uvscale=1.0, rot=None, segments=1, uvfn=None):
    """Chamfered box. rot: Matrix (applied about center)."""
    bm = _bm_cube(size, (0, 0, 0), chamfer, segments)
    if rot is not None:
        bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    bm.normal_update()
    mb.add_bm(bm, mat, uvfn or box_uv(uvscale))
    bm.free()


def lathe(mb, profile, mat, segments=32, center=(0, 0, 0), uvscale=(1.0, 1.0), axis_rot=None, cap=True, sweep=TAU, phase=0.0, rmod=None):
    """Revolve a profile [(r, z), ...] around Z. uv: u around, v along profile arc length."""
    pts = [(max(0.0, r), z) for r, z in profile]
    # arc-length v
    vs = [0.0]
    for i in range(1, len(pts)):
        vs.append(vs[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    closed = abs(sweep - TAU) < 1e-6
    n = segments
    rings = []
    for j, (r, z) in enumerate(pts):
        ring = []
        for i in range(n + (0 if closed else 1)):
            a = phase + sweep * i / n
            rr = rmod(a, j, r) if rmod else r
            ring.append(Vector((rr * math.cos(a), rr * math.sin(a), z)))
        rings.append(ring)
    verts, faces, uvs = [], [], []
    ids = []
    for ring in rings:
        ids.append(list(range(len(verts), len(verts) + len(ring))))
        verts.extend(ring)
    cols = n if closed else n
    for j in range(len(pts) - 1):
        for i in range(cols):
            i2 = (i + 1) % n if closed else i + 1
            a, b, c, d = ids[j][i], ids[j][i2], ids[j + 1][i2], ids[j + 1][i]
            u0, u1 = i / n * uvscale[0], (i + 1) / n * uvscale[0]
            v0, v1 = vs[j] * uvscale[1], vs[j + 1] * uvscale[1]
            if pts[j][0] < 1e-6:
                faces.append((a, c, d)); uvs.append([(u0, v0), (u1, v1), (u0, v1)])
            elif pts[j + 1][0] < 1e-6:
                faces.append((a, b, c)); uvs.append([(u0, v0), (u1, v0), (u1, v1)])
            else:
                faces.append((a, b, c, d)); uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    if cap and closed:
        for j, rev in ((0, True), (len(pts) - 1, False)):
            if pts[j][0] > 1e-6:
                ring = ids[j]
                cid = len(verts)
                verts.append(Vector((0, 0, pts[j][1])))
                r = pts[j][0]
                for i in range(n):
                    i2 = (i + 1) % n
                    f = (ring[i2], ring[i], cid) if rev else (ring[i], ring[i2], cid)
                    pa, pb = verts[f[0]], verts[f[1]]
                    uvs.append([(0.5 + pa.x / r * 0.5 * uvscale[0], 0.5 + pa.y / r * 0.5 * uvscale[0]),
                                (0.5 + pb.x / r * 0.5 * uvscale[0], 0.5 + pb.y / r * 0.5 * uvscale[0]), (0.5, 0.5)])
                    faces.append(f)
    M = Matrix.Translation(Vector(center))
    if axis_rot is not None:
        M = M @ axis_rot
    verts = [M @ v for v in verts]
    mb.add(verts, faces, uvs, mat)


def frames_along(path, up_hint=Vector((0, 0, 1)), closed=False):
    """Parallel-transport frames. Returns list of (pos, T, N, B)."""
    P = [Vector(p) for p in path]
    n = len(P)
    T = []
    for i in range(n):
        if closed:
            t = (P[(i + 1) % n] - P[i - 1])
        elif i == 0:
            t = P[1] - P[0]
        elif i == n - 1:
            t = P[-1] - P[-2]
        else:
            t = P[i + 1] - P[i - 1]
        T.append(t.normalized() if t.length > 1e-9 else Vector((0, 0, 1)))
    N0 = up_hint - T[0] * up_hint.dot(T[0])
    if N0.length < 1e-6:
        N0 = Vector((1, 0, 0)) - T[0] * T[0].x
    N = [N0.normalized()]
    for i in range(1, n):
        b = T[i - 1].cross(T[i])
        if b.length < 1e-9:
            N.append(N[-1].copy())
        else:
            ang = math.acos(max(-1, min(1, T[i - 1].dot(T[i]))))
            N.append((Quaternion(b.normalized(), ang) @ N[-1]).normalized())
    return [(P[i], T[i], N[i], T[i].cross(N[i])) for i in range(n)]


def sweep(mb, xsec, path, mat, closed_path=False, closed_xsec=True, caps=True, uvscale=(1.0, 1.0), scale_fn=None, twist_fn=None,
          up_hint=Vector((0, 0, 1))):
    """Sweep a 2D cross-section [(x,y)] along a 3D path. scale_fn(t)->(sx,sy), twist_fn(t)->rad."""
    fr = frames_along(path, up_hint, closed_path)
    n = len(fr)
    m = len(xsec)
    # arc lengths
    L = [0.0]
    for i in range(1, n):
        L.append(L[-1] + (fr[i][0] - fr[i - 1][0]).length)
    tot = L[-1] or 1.0
    per = [0.0]
    for i in range(1, m + (1 if closed_xsec else 0)):
        a, b = xsec[(i - 1) % m], xsec[i % m]
        per.append(per[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    ptot = per[-1] or 1.0
    verts, faces, uvs = [], [], []
    rings = []
    for i, (p, t, nn, bb) in enumerate(fr):
        s = L[i] / tot
        sx, sy = scale_fn(s) if scale_fn else (1.0, 1.0)
        tw = twist_fn(s) if twist_fn else 0.0
        ca, sa = math.cos(tw), math.sin(tw)
        ring = []
        for (x, y) in xsec:
            xr, yr = x * ca - y * sa, x * sa + y * ca
            ring.append(p + nn * (xr * sx) + bb * (yr * sy))
        rings.append(list(range(len(verts), len(verts) + m)))
        verts.extend(ring)
    segs = n if closed_path else n - 1
    cols = m if closed_xsec else m - 1
    for i in range(segs):
        i2 = (i + 1) % n
        for k in range(cols):
            k2 = (k + 1) % m
            a, b, c, d = rings[i][k], rings[i][k2], rings[i2][k2], rings[i2][k]
            u0, u1 = per[k] / ptot * uvscale[0], per[k + 1] / ptot * uvscale[0]
            v0, v1 = L[i] * uvscale[1], (L[i2] if i2 > i else tot) * uvscale[1]
            faces.append((a, b, c, d))
            uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    if caps and closed_xsec and not closed_path:
        for ring_i, rev in ((0, True), (n - 1, False)):
            ring = rings[ring_i]
            poly2 = [Vector((x, y)) for x, y in xsec]
            tris = tessellate_polygon([poly2])
            for tri in tris:
                tri = ccw_tri(xsec, tri)
                tri = tri if not rev else tri[::-1]
                faces.append(tuple(ring[j] for j in tri))
                uvs.append([(0.5 + xsec[j][0] * uvscale[0], 0.5 + xsec[j][1] * uvscale[0]) for j in tri])
    mb.add(verts, faces, uvs, mat)


def ccw_tri(pts, tri):
    a, b, c = (pts[i] for i in tri)
    area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return tuple(tri) if area >= 0 else tuple(tri[::-1])


def circle(r, n=16, phase=0.0):
    return [(r * math.cos(phase + TAU * i / n), r * math.sin(phase + TAU * i / n)) for i in range(n)]


def rounded_rect(w, h, r, n=3):
    pts = []
    cx = [w / 2 - r, -w / 2 + r, -w / 2 + r, w / 2 - r]
    cy = [h / 2 - r, h / 2 - r, -h / 2 + r, -h / 2 + r]
    for q in range(4):
        for i in range(n + 1):
            a = q * TAU / 4 + TAU / 4 * i / n
            pts.append((cx[q] + r * math.cos(a), cy[q] + r * math.sin(a)))
    return pts


def tube(mb, path, radius, mat, segs=12, caps=True, uvscale=(1.0, 1.0), scale_fn=None, closed_path=False, up_hint=Vector((0, 0, 1))):
    sweep(mb, circle(radius, segs), path, mat, closed_path=closed_path, caps=caps, uvscale=uvscale, scale_fn=scale_fn, up_hint=up_hint)


def extrude_poly(mb, poly, z0, z1, mat, uvscale=1.0, center=(0, 0, 0), rot=None, side_uvscale=None, holes=None):
    """Extrude a 2D polygon [(x,y)] from z0 to z1 with caps (holes: list of polygons)."""
    polys = [poly] + (holes or [])
    verts, faces, uvs = [], [], []
    ids = []
    for P in polys:
        lo = list(range(len(verts), len(verts) + len(P)))
        verts.extend(Vector((x, y, z0)) for x, y in P)
        hi = list(range(len(verts), len(verts) + len(P)))
        verts.extend(Vector((x, y, z1)) for x, y in P)
        ids.append((lo, hi))
        per = 0.0
        m = len(P)
        for i in range(m):
            i2 = (i + 1) % m
            a, b = P[i], P[i2]
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            su = side_uvscale or uvscale
            faces.append((lo[i], lo[i2], hi[i2], hi[i]))
            uvs.append([(per * su, z0 * su), ((per + seg) * su, z0 * su), ((per + seg) * su, z1 * su), (per * su, z1 * su)])
            per += seg
    tris = tessellate_polygon([[Vector((x, y, 0)) for x, y in P] for P in polys])
    flat = [i for P in polys for i in range(len(P))]
    offs = []
    o = 0
    for P in polys:
        offs.append(o); o += len(P)

    def gidx(j, top):
        # j indexes the concatenated polygon list
        pi = 0
        while pi + 1 < len(offs) and j >= offs[pi + 1]:
            pi += 1
        lo, hi = ids[pi]
        return (hi if top else lo)[j - offs[pi]]
    allpts = [p for P in polys for p in P]
    for tri in tris:
        tri = ccw_tri(allpts, tri)
        faces.append(tuple(gidx(j, True) for j in tri))
        uvs.append([(allpts[j][0] * uvscale, allpts[j][1] * uvscale) for j in tri])
        faces.append(tuple(gidx(j, False) for j in tri[::-1]))
        uvs.append([(allpts[j][0] * uvscale, allpts[j][1] * uvscale) for j in tri[::-1]])
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    verts = [M @ v for v in verts]
    mb.add(verts, faces, uvs, mat)


def uvsphere(mb, r, center, mat, segs=24, rings=16, uvscale=(1.0, 1.0), scale=(1, 1, 1)):
    prof = [(r * math.sin(math.pi * j / rings), -r * math.cos(math.pi * j / rings)) for j in range(rings + 1)]
    sub = MB()
    lathe(sub, prof, mat, segments=segs, uvscale=uvscale, cap=False)
    M = Matrix.Translation(Vector(center)) @ Matrix.Diagonal(Vector(scale)).to_4x4()
    mb.merge(sub, M)


def capsule(mb, p0, p1, r0, r1, mat, segs=14, rings=6, uvscale=(1.0, 1.0)):
    """Tapered capsule from p0 (radius r0) to p1 (radius r1)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    h = d.length
    prof = []
    for j in range(rings + 1):
        a = math.pi / 2 * j / rings
        prof.append((r0 * math.cos(a), -r0 * math.sin(a)))
    prof = prof[::-1]
    for j in range(rings + 1):
        a = math.pi / 2 * j / rings
        prof.append((r1 * math.cos(a), h + r1 * math.sin(a)))
    sub = MB()
    lathe(sub, prof, mat, segments=segs, uvscale=uvscale, cap=False)
    q = d.normalized().to_track_quat("Z", "Y") if h > 1e-9 else Quaternion()
    M = Matrix.Translation(p0) @ q.to_matrix().to_4x4()
    mb.merge(sub, M)


def torus(mb, R, r, center, mat, segs=32, rsegs=12, uvscale=(1.0, 1.0), rot=None):
    path = [Vector((R * math.cos(TAU * i / segs), R * math.sin(TAU * i / segs), 0)) for i in range(segs)]
    sub = MB()
    sweep(sub, circle(r, rsegs), path, mat, closed_path=True, caps=False, uvscale=uvscale)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    mb.merge(sub, M)


def arc(cx, cz, r, a0, a1, n):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cz + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def bezier(p0, p1, p2, p3, n):
    out = []
    for i in range(n + 1):
        t = i / n
        a = (1 - t) ** 3; b = 3 * (1 - t) ** 2 * t; c = 3 * (1 - t) * t * t; d = t ** 3
        out.append(Vector(p0) * a + Vector(p1) * b + Vector(p2) * c + Vector(p3) * d)
    return out


def rotz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def rotx(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def roty(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Y")


def euler(rx, ry, rz):
    return rotz(rz) @ roty(ry) @ rotx(rx)


# ---------- object-level ops ----------
def add_modifiers(ob, weighted=True):
    if weighted:
        m = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        m.keep_sharp = True
        m.weight = 50


def triangulate(ob):
    m = ob.modifiers.new("Tri", "TRIANGULATE")
    m.quad_method = "BEAUTY"
    m.ngon_method = "BEAUTY"


def make_lod(ob, name, ratio):
    me = ob.data.copy()
    lod = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(lod)
    d = lod.modifiers.new("Dec", "DECIMATE")
    d.ratio = ratio
    d.use_collapse_triangulate = True
    triangulate(lod)
    add_modifiers(lod)
    return lod


def ucx_box(name, lo, hi):
    lo, hi = Vector(lo), Vector(hi)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=hi - lo, verts=bm.verts)
    bmesh.ops.translate(bm, vec=(lo + hi) * 0.5, verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for i in list(bpy.data.images):
        bpy.data.images.remove(i)


def make_mat(name, texdir, prefix, roughness=0.5, metallic=0.0, color=(0.8, 0.8, 0.8, 1), emissive=False, emission_strength=1.0,
             transmission=0.0, alpha_clip=False, detail=None):
    """Principled material wired to T_<prefix>_BC/_N/_ORM(/_E) textures (or constant color if prefix None).
    The Unity packer reads these back from the .blend."""
    import os
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Base Color"].default_value = color
    if transmission > 0:
        b.inputs["Transmission Weight"].default_value = transmission
    if prefix:
        def img(tag, noncolor):
            p = os.path.join(texdir, f"T_{prefix}_{tag}.png")
            if not os.path.exists(p):
                return None
            im = bpy.data.images.load(p)
            im.name = f"T_{prefix}_{tag}.png"
            if noncolor:
                im.colorspace_settings.name = "Non-Color"
            n = nt.nodes.new("ShaderNodeTexImage")
            n.image = im
            return n
        bc = img("BC", False)
        if bc:
            nt.links.new(bc.outputs["Color"], b.inputs["Base Color"])
            if alpha_clip:
                nt.links.new(bc.outputs["Alpha"], b.inputs["Alpha"])
                m.blend_method = "CLIP"
        nm = img("N", True)
        if nm:
            nmap = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(nm.outputs["Color"], nmap.inputs["Color"])
            nt.links.new(nmap.outputs["Normal"], b.inputs["Normal"])
        orm = img("ORM", True)
        if orm:
            sep = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
            nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
            nt.links.new(sep.outputs["Blue"], b.inputs["Metallic"])
        if emissive:
            e = img("E", False)
            if e:
                nt.links.new(e.outputs["Color"], b.inputs["Emission Color"])
                b.inputs["Emission Strength"].default_value = emission_strength
    elif emissive:
        b.inputs["Emission Color"].default_value = color
        b.inputs["Emission Strength"].default_value = emission_strength
    m["unity_detail"] = detail or ""
    return m
