"""Inventory pictures of the hemp goods: real 3D objects rendered by Blender under one light and one camera.

usage: python hempitems.py <icon folder> [key ...]     writes ambry<key>.png with a transparent background
Plant parts come from hempreal.py and are built outside Blender, whose Python has no PIL; the vessels, paper and cake are built inside it.
"""
import math
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np

BLENDER = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
SIZE, RENDER, SAMPLES = 128, 360, 32                           # the client loads icons without mip levels, so a 256 px one would flicker in its 64 px slot
# dried flower: calyx, second calyx colour and its share, hair, frost, height over width, clusters, calyx size
BUDS = {
    'northernlights': ((.58, .58, .27), (.47, .30, .41), .45, (.90, .50, .18), .40, 1.15, 13, 1.12),
    'whitewidow': ((.72, .71, .46), (.88, .85, .66), .50, (.86, .56, .28), .85, 1.35, 14, 1.08),
    'charlottesweb': ((.66, .73, .33), (.76, .78, .43), .40, (.93, .80, .54), .28, 1.75, 13, 1.0),
    'amnesiahaze': ((.63, .67, .27), (.72, .70, .32), .35, (.96, .47, .10), .32, 2.10, 18, 1.05),
    'gorillaglue': ((.45, .47, .19), (.56, .55, .29), .40, (.80, .36, .12), .75, 1.05, 16, 1.2),
}
ROSIN = {'northernlights': (.88, .52, .13), 'whitewidow': (1.0, .81, .46), 'charlottesweb': (.99, .74, .24), 'amnesiahaze': (.98, .62, .08), 'gorillaglue': (.66, .33, .08)}
MEAN = {}                                                      # average colour of the parts of hempreal's sheet, filled by render_all
KEYS = [*BUDS, *('rosin' + k for k in ROSIN), 'joint', 'cbdoil', 'hemptea', 'spacecake', 'rawhemp', 'rawfibre']


def linear(c): return np.asarray(c, float) ** 2.2


# ---- plant parts, outside Blender ----

def dye(colour, part):
    """Corner colour that turns the average colour of a part of the sheet into the wanted one."""
    return linear(colour) / MEAN[part]


def blank(seed):
    import hempreal as H

    class Solid(H.Mesh):                                       # a second skin for the back would lie in the same place and catch its own shadow
        def add(s, pts, uvs, col, tris, both=False): super().add(pts, uvs, col, tris)
    return H, Solid(seed)


def nugget(key):
    """Dried and trimmed flower: shrunken calyxes packed over lumps that sit round a stalk, matted hairs, cut-off sugar leaves pressed to the sides."""
    H, m = blank(sum(map(ord, key))); main, second, share, hair, _, tall, clusters, size = BUDS[key]; r = m.r; wide = 1 / tall ** .55; high = tall * wide
    main, second, hair, cut, up = dye(main, 'calyx'), dye(second, 'calyx'), dye(hair, 'stem'), dye(np.array(main) * .80, 'sugar'), H.UP; waves = r.uniform(-1, 1, (4, 3)) * 7; shift = r.uniform(0, 6.3, 4)
    def skin(at): return main + (second - main) * np.clip(share + .42 * np.sin(waves @ at + shift).sum() + r.uniform(-.22, .22), 0, 1)      # colour drifts over the flower, no calyx is painted on its own
    H.tube(m, [(0, -.62 * high, .01), (.012, -.5 * high, 0), (0, -.2 * high, 0)], (.034, .030, .026), dye((.52, .47, .28), 'stem'), 9)
    for i in range(clusters):
        t = (i + .5) / clusters; a = i * H.GOLDEN + r.uniform(-.3, .3); out = np.array((math.cos(a), 0, math.sin(a))); belly = math.sin(math.pi * (.16 + .80 * t)) ** .7
        lump = .172 * (1.12 - .42 * t) * r.uniform(.80, 1.18) * wide ** .9; mid = out * belly * .27 * wide * r.uniform(.80, 1.2) + up * high * (-.40 + .74 * t); axis = H.unit(up + out * .75 * (1 - t)); s1 = H.unit(np.cross(axis, (.3, .1, .9))); s2 = np.cross(axis, s1); long = 1.25 + .25 * (tall > 1.6)
        lat, lon = np.meshgrid(np.linspace(.01, math.pi - .01, 7), np.linspace(0, 2 * math.pi, 11), indexing='ij')
        ball = mid + lump * .80 * ((np.sin(lat) * np.cos(lon))[..., None] * s1 + (np.sin(lat) * np.sin(lon))[..., None] * s2 + long * np.cos(lat)[..., None] * axis)
        m.add(ball.reshape(-1, 3), H.place('calyx', (lon / 7).ravel(), (lat / 4).ravel()), skin(mid) * .55, H.grid(7, 11)[:, ::-1])
        count = int(330 * (lump / .185) ** 2 / size ** 2)
        for k in range(count):
            z = 1 - 1.75 * (k + r.uniform(.1, .9)) / count; b = k * H.GOLDEN + r.uniform(-.4, .4); d = (s1 * math.cos(b) + s2 * math.sin(b)) * math.sqrt(max(0, 1 - z * z)) + axis * z
            at = mid + lump * (d + axis * (axis @ d) * (long - 1)) * r.uniform(.80, 1.02); n = .0175 * size * r.uniform(.6, 1.35); point = H.unit(d * r.uniform(.3, 1.0) + axis * .9 + r.uniform(-.65, .65, 3)); tone = skin(at)
            husk(m, at - point * n, point, n, n * r.uniform(1.9, 3.6), tone * r.uniform(.72, 1.35))
            if r.rand() < .34:
                for _ in range(2): thread(m, at + d * n * .8, H.unit(d * .35 + r.uniform(-1, 1, 3)), r.uniform(.05, .12), hair * r.uniform(.45, 1.25))
            if r.rand() < .10: side = H.unit(axis - d * (axis @ d) + r.uniform(-.5, .5, 3)); H.leaflet(m, at + d * n * .3, side, H.unit(d + r.uniform(-.3, .3, 3)), r.uniform(.07, .15), r.uniform(.016, .030), cut * tone / main * r.uniform(.8, 1.2), 'sugar', .25, r.uniform(.5, 1.3), .6, r.uniform(-.9, .9))
    return m


def husk(m, at, axis, r, high, col):
    """Dry calyx: the shape of hempreal's, rounder because it is seen from near, its skin shrivelled into lengthwise folds."""
    import hempreal as H
    s1 = H.unit(np.cross(axis, m.r.uniform(-1, 1, 3))); s2 = np.cross(axis, s1); a = np.linspace(0, 2 * math.pi, 11); h = np.array((0, .15, .36, .58, .80, 1)); w = np.array((.45, .88, 1, .72, .36, .04))
    fold = 1 + .20 * np.sin(m.r.randint(2, 4) * a[None] + m.r.uniform(0, 6.3) + 2.5 * h[:, None]) + .13 * np.sin(5 * a[None] + m.r.uniform(0, 6.3) - 4 * h[:, None]); bend = (s1 * m.r.uniform(-.4, .4) + s2 * m.r.uniform(-.4, .4)) * high
    ring = (np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2)[None] * (r * w[:, None] * fold)[..., None]; pts = at + (axis * high * h[:, None] + bend * h[:, None] ** 2)[:, None] + ring
    m.add(pts.reshape(-1, 3), H.place('calyx', np.tile(m.r.uniform(0, .55) + .045 * np.arange(11), 6), np.repeat(1 - h, 11)), col, H.grid(6, 11)[:, ::-1])


def thread(m, at, out, size, col):
    """Dry pistil: shrivelled and kinked, so it takes a round hair instead of hempreal's flat ribbon to be seen from every side."""
    import hempreal as H
    curl = H.unit(np.cross(out, m.r.uniform(-1, 1, 3))) * m.r.uniform(.2, 1.0); d, q, path = out, np.asarray(at, float), []
    for _ in range(7): path.append(q); d = H.unit(d + np.cross(curl, d) * .55 + m.r.uniform(-.35, .35, 3)); q = q + d * size / 6
    path = np.array(path); side = H.unit(np.cross(out, curl)); a = np.linspace(0, 2 * math.pi, 4); s = np.stack([np.cross(H.unit(curl), side), side], 0); w = np.linspace(.0050, .0026, 7)
    pts = path[:, None] + w[:, None, None] * (np.cos(a)[None, :, None] * s[0] + np.sin(a)[None, :, None] * s[1])
    m.add(pts.reshape(-1, 3), H.place('stem', np.tile(np.linspace(.2, .8, 4), 7), np.repeat(np.linspace(.35, 1, 7), 4)), col, H.grid(7, 4))


def garnish():
    """One fresh fan leaf lying flat, for the tea and the cake."""
    H, m = blank(5); H.tube(m, [(0, 0, .30), (0, .01, .15), (0, 0, 0)], (.012, .010, .008), dye((.45, .60, .28), 'stem'), 6)
    H.fan(m, (0, 0, 0), (0, 0, -1), H.UP, .62, dye((.30, .55, .22), 'small'), 7, .20, -.35); return m


def rawhemp():
    """Cut stalks with their leaves on, tied with twine."""
    H, m = blank(21); r = m.r; tie = .055
    for i in range(15):
        a = i * H.GOLDEN; q = np.array((math.cos(a), 0, math.sin(a))) * tie * math.sqrt((i + .3) / 15); spread = 3.1 * r.uniform(.8, 1.15); low, high = -.52 + r.uniform(-.03, .03), .42 + r.uniform(-.10, .10)
        path = np.array([q * (1 + (spread * max(y + .12, 0) + 1.3 * max(-.12 - y, 0)) * 1.8) + H.UP * y for y in np.linspace(low, high, 9)]); stalk = dye(np.array((.58, .60, .32)) * r.uniform(.85, 1.1), 'stem')
        H.tube(m, path, np.linspace(.0135, .006, 9), stalk, 8)
        end = path[0]; ring = np.array([end + .0128 * np.array((math.cos(b), 0, math.sin(b))) for b in np.linspace(0, 6.283, 9)])      # pale pith of the cut
        m.add(np.r_[ring, [end - H.UP * .001]], H.place('stem', np.full(10, .5), np.full(10, .5)), dye((.90, .87, .70), 'stem'), [(k, k + 1, 9) for k in range(8)])
        for k in range(3):
            at = H.along(path, .60 + .17 * k); leaf = dye((.58, .56, .20) if r.rand() < .12 else np.array((.30, .48, .20)) * r.uniform(.85, 1.12), 'small'); yaw = r.uniform(0, 6.3)
            for b in (yaw, yaw + math.pi):
                out = np.array((math.cos(b), 0, math.sin(b))); n = (.235 - .03 * k) * r.uniform(.85, 1.1); tip = at + (out * .75 + H.UP * .5) * n * .45
                H.tube(m, H.curve(at, tip, -.06, 4), np.full(4, .0042), stalk, 5); H.fan(m, tip, H.unit(out - H.UP * r.uniform(0, .5)), H.unit(H.UP + out * .4), n, leaf, 7, .115, .1)
    for k in range(5): coil(H, m, -.155 + k * .017, tie * 1.32, k)
    H.tube(m, H.curve((.02, -.12, .078), (.085, -.25, .13), .1, 6), np.full(6, .0055), dye((.80, .66, .42), 'stem'), 6)
    H.tube(m, H.curve((.0, -.12, .078), (-.05, -.27, .12), .1, 6), np.full(6, .0055), dye((.80, .66, .42), 'stem'), 6); return m


def coil(H, m, y, radius, k, thick=.0092, colour=(.78, .64, .40)):
    """One turn of twine."""
    a = np.linspace(0, 2 * math.pi, 33); w = radius * (1 + .02 * np.sin(3 * a + k))
    H.tube(m, np.stack([np.cos(a) * w, y + .006 * np.sin(a + k), np.sin(a) * w], 1), np.full(33, thick), dye(np.array(colour) * m.r.uniform(.9, 1.05), 'stem'), 8)


def rawfibre():
    """Hank of combed bast fibre: folded over, bound at the neck, the ends loose."""
    H, m = blank(9); r = m.r; t = np.linspace(0, 1, 26); a = (t - .5) * 2
    loop = np.stack([.19 * np.sin(a * math.pi * .98) * np.exp(-(a / .62) ** 4) + np.sign(a) * .13 * np.clip(np.abs(a) - .55, 0, 1) ** 1.2 / .4, .50 - 1.12 * np.abs(a) ** 1.55, .035 * np.sign(a) * np.clip(np.abs(a) * 3, 0, 1)], 1)
    neck = np.exp(-((np.abs(a) - .60) / .12) ** 2); tail = np.clip(np.abs(a) - .62, 0, 1) / .38; width = .088 - .036 * neck + .085 * tail
    for i in range(1900):
        b, q = r.uniform(0, 6.283), math.sqrt(r.rand()); turn = b + 2.6 * a + .25 * np.sin(5 * t + i); wave = .006 * np.sin(t * r.uniform(8, 20) + r.uniform(0, 6.3)) * (1 + 3 * tail); keep = 26 - r.randint(0, 5); start = r.randint(0, 5)
        path = loop + np.stack([np.cos(turn) * q * width + wave, wave * .5, np.sin(turn) * q * width * .8], 1)
        H.tube(m, path[start:keep], np.full(keep - start, r.uniform(.0015, .0030)), dye(np.array((.96, .87, .66)) * r.uniform(.74, 1.08) * (1, r.uniform(.96, 1), r.uniform(.82, 1)), 'stem'), 3)
    for k in range(6): coil(H, m, -.045 + k * .021, .088, k, .0125, (.84, .72, .48))
    return m


def label(path):
    """Paper label of the oil bottle."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGB', (768, 512), (238, 232, 212)); d = ImageDraw.Draw(im); green = (38, 92, 44); d.rectangle((0, 22, 768, 34), fill=green); d.rectangle((0, 478, 768, 490), fill=green)
    for j in range(-3, 4):
        a, n = j * .50, (190, 168, 128, 78)[abs(j)]; side = []
        for k in range(15):
            u = k / 14; w = n * .15 * (u ** .6 * (1 - u)) / .33 * (1.12 if k % 2 else .80); side.append((u * n, w))
        pts = side + [(x, -y) for x, y in side[::-1]]; d.polygon([(384 + x * math.sin(a) + y * math.cos(a), 246 - x * math.cos(a) + y * math.sin(a)) for x, y in pts], fill=green)
    d.line((384, 246, 384, 290), fill=green, width=8); d.text((384, 385), 'CBD', fill=(30, 40, 30), anchor='mm', font=ImageFont.load_default(150)); im.save(path)


def render_all(folder, keys=KEYS):
    """Renders the icons in one Blender run and writes them to the folder."""
    from PIL import Image
    import hempreal
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); hempreal.save(tmp); label(tmp / 'label.png'); sheet = np.asarray(Image.open(tmp / 'sheet_albedo.png').convert('RGB'), float) / 255
        for part, (x, y, w, h) in hempreal.REGION.items(): MEAN[part] = linear(sheet[y:y + h, x:x + w]).mean((0, 1))
        for name, make in {**{k: lambda k=k: nugget(k) for k in BUDS}, 'garnish': garnish, 'rawhemp': rawhemp, 'rawfibre': rawfibre}.items():
            if name in keys or name == 'garnish':
                p, _, uv, c, t = make().arrays(); np.savez(tmp / f'{name}.npz', p=np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1), uv=uv, c=c, t=t)
        done = subprocess.run([BLENDER, '-b', '--factory-startup', '--python-exit-code', '1', '--python', __file__, '--', str(tmp), *keys], capture_output=True, text=True, errors='replace', timeout=300)
        if done.returncode: raise RuntimeError(f'Blender failed on the hemp icons:\n{(done.stdout + done.stderr)[-3000:]}')
        for k in keys:
            im = Image.open(tmp / f'{k}.png').convert('RGBA'); box = im.getchannel('A').point(lambda v: 255 * (v > 8)).getbbox()
            if not box: raise ValueError(f'the picture of {k} is empty')
            im = im.crop(box); s = (SIZE - 4) / max(im.size)
            im = im.resize([max(1, round(v * s)) for v in im.size], Image.LANCZOS); out = Image.new('RGBA', (SIZE, SIZE)); out.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2)); out.save(Path(folder) / f'ambry{k}.png', optimize=True)


# ---- inside Blender ----

def studio():
    """Transparent background, long lens from slightly above, big soft light on the left, a rim light that keeps dark things off a dark slot."""
    import bpy
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; s.render.engine = 'CYCLES'; c = s.cycles; c.samples, c.use_denoising, c.caustics_reflective, c.caustics_refractive, c.max_bounces, c.transparent_max_bounces, c.film_transparent_glass = SAMPLES, True, False, False, 10, 16, True
    gpu = bpy.context.preferences.addons['cycles'].preferences; gpu.refresh_devices(); cards = [d for d in gpu.devices if d.type == 'OPTIX']
    if cards:                                                  # a graphics card needs a few seconds where a busy processor needs minutes
        gpu.compute_device_type, c.device, c.denoising_use_gpu = 'OPTIX', 'GPU', True
        for d in gpu.devices: d.use = d.type == 'OPTIX'
    c.sample_clamp_indirect = 4; s.render.film_transparent = True; s.render.resolution_x = s.render.resolution_y = RENDER; s.render.image_settings.color_mode = 'RGBA'; s.view_settings.view_transform = 'Standard'
    for at, size, power, colour in (((-2.6, -2.6, 3.4), 2.2, 210, (1, .97, .92)), ((3.4, -2.6, 1.0), 3.0, 60, (.90, .95, 1)), ((1.6, 3.2, 2.6), 1.6, 190, (1, .98, .95)), ((-2.8, 2.4, 1.0), 1.6, 70, (.92, .96, 1))):
        L = bpy.data.lights.new('light', 'AREA'); L.size, L.energy, L.color = size, power, colour; o = bpy.data.objects.new('light', L); o.location = at; o.rotation_euler = (-Vector(at)).to_track_quat('-Z', 'Y').to_euler(); s.collection.objects.link(o)
    w = bpy.data.worlds.new('w'); w.use_nodes = True; bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = .28; s.world = w
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); s.collection.objects.link(cam); s.camera = cam; return s


def shoot(s, objects, path, high=26):
    """Aims the camera at the objects so they fill the frame, renders and clears the table."""
    import bpy
    from mathutils import Vector
    bpy.context.view_layer.update(); graph = bpy.context.evaluated_depsgraph_get(); pts = []
    for o in objects:
        e = o.evaluated_get(graph); me = e.to_mesh(); v = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', v); M = np.array(e.matrix_world); pts.append(v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]); e.to_mesh_clear()
    pts = np.concatenate(pts); a = math.radians(high); back = np.array((0, -math.cos(a), math.sin(a))); up = np.array((0, math.sin(a), math.cos(a))); far = 6.0
    x, y = pts[:, 0], pts @ up; mid = np.array(((x.min() + x.max()) / 2, 0, 0)) + up * (y.min() + y.max()) / 2; rel = pts - mid; depth = far - rel @ back
    s.camera.location = mid + back * far; s.camera.rotation_euler = Vector(-back).to_track_quat('-Z', 'Y').to_euler(); s.camera.data.lens = 18 * .97 / max(np.abs(rel[:, 0] / depth).max(), np.abs(rel @ up / depth).max())
    s.render.filepath = str(path); bpy.ops.render.render(write_still=True)
    for o in objects: bpy.data.objects.remove(o)


def paint(name, colour, rough=.5, bump=None, **more):
    """Principled material; `bump` is (noise scale, strength, detail), other names are inputs of the shader."""
    import bpy
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); b.inputs['Base Color'].default_value = (*linear(colour), 1); b.inputs['Roughness'].default_value = rough
    for k, v in more.items(): b.inputs[k.replace('_', ' ')].default_value = v
    if bump:
        co, n, h = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeTexNoise'), nt.nodes.new('ShaderNodeBump'); n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = bump[0], bump[2]; h.inputs['Strength'].default_value, h.inputs['Distance'].default_value = bump[1], .02
        nt.links.new(co.outputs['Object'], n.inputs['Vector']); nt.links.new(n.outputs['Fac'], h.inputs['Height']); nt.links.new(h.outputs['Normal'], b.inputs['Normal'])
    return m


def mottle(m, other, scale, low=.4, high=.6):
    """Blends a second colour into a material in noise patches."""
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); co, n, ramp = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeTexNoise'), nt.nodes.new('ShaderNodeValToRGB')
    n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = scale, 6; e = ramp.color_ramp.elements; e[0].position, e[1].position = low, high; e[0].color, e[1].color = b.inputs['Base Color'].default_value[:], (*linear(other), 1)
    nt.links.new(co.outputs['Object'], n.inputs['Vector']); nt.links.new(n.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs[0], b.inputs['Base Color']); return m


def glass(colour=(1, 1, 1), rough=.02):
    """Glass that lets light through to what it holds: without caustics its shadow would be black."""
    m = paint('glass', colour, rough, Transmission_Weight=1.0, IOR=1.46); nt = m.node_tree; out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'); b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    path, clear, mix = nt.nodes.new('ShaderNodeLightPath'), nt.nodes.new('ShaderNodeBsdfTransparent'), nt.nodes.new('ShaderNodeMixShader'); clear.inputs[0].default_value = (*(linear(colour) ** .5), 1)
    nt.links.new(path.outputs['Is Shadow Ray'], mix.inputs[0]); nt.links.new(b.outputs[0], mix.inputs[1]); nt.links.new(clear.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs['Surface']); return m


def solid(p, faces, mat, uv=None):
    import bpy
    me = bpy.data.meshes.new('m'); me.from_pydata(np.asarray(p, float).tolist(), [], np.asarray(faces).tolist()); me.shade_smooth(); me.materials.append(mat)
    if uv is not None: me.uv_layers.new(name='u').data.foreach_set('uv', np.asarray(uv, 'f4')[np.asarray(faces).ravel()].ravel())
    o = bpy.data.objects.new('o', me); bpy.context.scene.collection.objects.link(o); return o


def lathe(profile, mat, sides=72, arc=None, wave=None):
    """Turned body from (radius, height) points; `arc` leaves only that part of the circle, `wave` shapes the points further."""
    prof = np.asarray(profile, float); a = np.linspace(*(arc or (0, 2 * math.pi)), sides + 1); k = len(prof); p = np.stack([prof[:, :1] * np.cos(a), prof[:, :1] * np.sin(a), np.repeat(prof[:, 1:], sides + 1, 1)], -1)
    if wave: p = wave(p, a)
    q = (np.arange(k - 1)[:, None] * (sides + 1) + np.arange(sides)).ravel(); uv = np.stack(np.meshgrid(np.linspace(0, 1, sides + 1), (prof[:, 1] - prof[:, 1].min()) / (np.ptp(prof[:, 1]) or 1)), -1).reshape(-1, 2)
    return solid(p.reshape(-1, 3), np.stack([q, q + 1, q + sides + 2, q + sides + 1], 1), mat, uv)


def smooth(points, n=4):
    """Rounded profile through the points; a doubled point stays a sharp corner."""
    p = np.asarray(points, float)
    for _ in range(n): p = np.r_[p[:1], np.stack([p[:-1] * .75 + p[1:] * .25, p[:-1] * .25 + p[1:] * .75], 1).reshape(-1, p.shape[1]), p[-1:]]
    return p


def wire(points, radius, mat):
    import bpy
    cu = bpy.data.curves.new('w', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = radius, 6, True; sp = cu.splines.new('POLY'); pts = smooth(points, 3); sp.points.add(len(pts) - 1)
    sp.points.foreach_set('co', np.c_[pts, np.ones(len(pts))].ravel()); sp.use_smooth = True; cu.materials.append(mat); o = bpy.data.objects.new('w', cu); bpy.context.scene.collection.objects.link(o); return o


def loaded(tmp, name, frost=0.0):
    """A mesh of plant parts with hempreal's sheet; `frost` strews resin heads over it."""
    import bpy
    d = np.load(f'{tmp}/{name}.npz'); m = paint(name, (1, 1, 1), .62, Specular_IOR_Level=.35, Subsurface_Weight=.10, Subsurface_Scale=.02); nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    def image(kind, colour):
        i = nt.nodes.new('ShaderNodeTexImage'); i.image = bpy.data.images.load(f'{tmp}/sheet_{kind}.png', check_existing=True); i.image.colorspace_settings.name = 'sRGB' if colour else 'Non-Color'; return i.outputs[0]
    tint = nt.nodes.new('ShaderNodeVertexColor'); tint.layer_name = 'C'; mix = nt.nodes.new('ShaderNodeVectorMath'); mix.operation = 'MULTIPLY'; nt.links.new(image('albedo', True), mix.inputs[0]); nt.links.new(tint.outputs[0], mix.inputs[1]); colour = mix.outputs[0]
    nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(image('normal', False), nm.inputs['Color']); nt.links.new(nm.outputs[0], b.inputs['Normal'])
    if frost:
        co, v, n, ramp, white = (nt.nodes.new('ShaderNode' + k) for k in ('TexCoord', 'TexVoronoi', 'TexNoise', 'ValToRGB', 'Mix')); v.inputs['Scale'].default_value = 260; n.inputs['Scale'].default_value = 9
        e = ramp.color_ramp.elements; e[0].position, e[1].position = .16 + .22 * frost, .30 + .30 * frost; e[0].color, e[1].color = (1, 1, 1, 1), (0, 0, 0, 1); part = nt.nodes.new('ShaderNodeMath'); part.operation = 'MULTIPLY'; white.data_type = 'RGBA'
        nt.links.new(co.outputs['Object'], v.inputs['Vector']); nt.links.new(co.outputs['Object'], n.inputs['Vector']); nt.links.new(v.outputs['Distance'], ramp.inputs['Fac']); nt.links.new(ramp.outputs[0], part.inputs[0]); nt.links.new(n.outputs['Fac'], part.inputs[1])
        nt.links.new(part.outputs[0], white.inputs['Factor']); nt.links.new(colour, white.inputs['A']); white.inputs['B'].default_value = (.88, .82, .62, 1); colour = white.outputs['Result']; b.inputs['Sheen Weight'].default_value = .10 * frost
    nt.links.new(colour, b.inputs['Base Color']); o = solid(d['p'], d['t'], m, d['uv']); o.data.color_attributes.new('C', 'FLOAT_COLOR', 'POINT').data.foreach_set('color', np.c_[d['c'], np.ones(len(d['c']))].astype('f4').ravel()); return o


def turned(o, at=(0, 0, 0), turn=(0, 0, 0), size=1.0):
    o.location, o.rotation_euler, o.scale = at, [math.radians(v) for v in turn], (size,) * 3; return o


def rosin(colour):
    """Open jar of rosin on a square of parchment, a dab of it beside the jar."""
    deep = np.array(colour); goo = paint('rosin', deep, .10, (4, .25, 2), Subsurface_Weight=.75, Subsurface_Scale=.12, Subsurface_Radius=(.55, .55, .5), Coat_Weight=1.0, Coat_Roughness=.03, Transmission_Weight=.25, IOR=1.5)
    jar = lathe(smooth([(0, 0), (.44, 0), (.50, .03), (.50, .36), (.465, .40), (.465, .42), (.495, .44), (.495, .50), (.47, .52), (.43, .52), (.41, .50), (.41, .15), (.36, .10), (0, .09)], 3), glass((.97, .99, .98)))
    def swirl(p, a): q = np.hypot(p[..., 0], p[..., 1]) / .41; p[..., 2] += (p[..., 2] > .3) * (.030 * np.sin(2 * a[None] + 9 * q) * q * (1 - q) * 4 + .05 * np.exp(-((p[..., 0] - .06) ** 2 + (p[..., 1] + .05) ** 2) / .012)); return p
    fill = lathe([(0, .088), (.36, .098), (.412, .16), (.412, .355), *((.412 * v, .355 + .02 * (1 - v)) for v in np.linspace(.97, 0, 22))], goo, wave=swirl)
    n = 60; u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n)); r = np.random.RandomState(4); h = .16 * np.clip(np.hypot(u, v) - .86, 0, 1) ** 1.3 * (1.3 + np.sin(2 * np.arctan2(v, u) + 1))
    for _ in range(26):                                        # creases of a sheet that was folded and opened again
        a, c = r.uniform(0, 3.14), r.uniform(-1.1, 1.1); h += .011 * r.choice((-1, 1)) * np.abs(u * math.cos(a) + v * math.sin(a) - c) * np.clip(np.hypot(u, v), .2, 1)
    q = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)).ravel(); sheet = turned(solid(np.stack([u * .64, v * .64, h - h[n // 3:-n // 3, n // 3:-n // 3].max() - .004], -1).reshape(-1, 3), np.stack([q, q + 1, q + n + 1, q + n], 1), mottle(paint('parchment', (.90, .82, .66), .42, Subsurface_Weight=.2, Subsurface_Scale=.05), (.84, .74, .56), 5)), turn=(0, 0, 38))
    def dab(p, a): p[..., 0] *= 1 + .35 * np.cos(a) + .18 * np.sin(3 * a); p[..., 1] *= .80 + .15 * np.sin(2 * a); return p
    return [jar, fill, sheet, turned(lathe([(.13 * math.sin(k), .058 * math.cos(k) ** .8) for k in np.linspace(0, 1.5, 14)][::-1], goo, wave=dab), (.16, -.63, .0), (0, 0, 20))]


def joint(tmp):
    """Hand-rolled cone: thin paper over the filling, one glued seam, gathered and twisted shut at the thick end, a rolled card tip at the other."""
    paper = mottle(paint('paper', (.95, .93, .87), .75, (30, .18, 4), Subsurface_Weight=.3, Subsurface_Scale=.03), (.82, .80, .66), 9, .42, .85); card = paint('card', (.86, .76, .58), .85, (60, .2, 2))
    def crease(p, a):
        t = p[..., 2]; twist = np.clip((t - .86) / .10, 0, 1); seam = np.mod(a[None] + 1.9 - .5 * t, 6.2832)
        p[..., :2] *= (1 + .010 * np.sin(2 * a[None] + 15 * t) * np.sin(9 * t + 1) + .012 * np.sin(5 * a[None] - 8 * t) * np.sin(23 * t) + .035 * np.exp(-seam * 5) + .16 * np.sin(math.pi * np.clip(twist * .75, 0, 1)) * np.sin(9 * a[None] + 5 * twist) + .22 * (twist >= 1) * np.sin(3 * a[None] + 60 * t))[..., None]
        p[..., 0] += .010 * np.sin(4 * t) + .05 * np.clip(t - .95, 0, 1) ** 1.5 * 8; return p
    prof = [(.046 + .034 * t, t) for t in np.linspace(0, .85, 90)] + [*smooth([(.0749, .85), (.077, .885), (.066, .925), (.024, .955), (.013, .975), (.012, 1.02), (.015, 1.06), (.020, 1.10), (0, 1.10)], 4)[1:]]
    spiral = [((.040 - .005 * v) * math.cos(v * 4.2), (.040 - .005 * v) * math.sin(v * 4.2), -.028) for v in np.linspace(0, 7, 90)]
    return [turned(o, (-.30, -.30, -.30), (-24, 47, 0)) for o in (lathe(prof, paper, 128, wave=crease), lathe([(.036, .05), (.036, -.03), (.0452, -.03), (.0452, .05)], card), wire(spiral, .0030, card), lathe([(0, .012), (.043, .012)], paint('hole', (.30, .21, .13), .9)))]


def cbdoil(tmp):
    """Amber dropper bottle with a paper label."""
    import bpy
    amber = glass((.93, .66, .30), .03); rubber = paint('rubber', (.13, .13, .14), .42, Specular_IOR_Level=.6); oil = paint('oil', (.90, .62, .16), .08, Subsurface_Weight=.6, Subsurface_Scale=.2, Transmission_Weight=.3)
    paper = paint('label', (1, 1, 1), .6); nt = paper.node_tree; i = nt.nodes.new('ShaderNodeTexImage'); i.image = bpy.data.images.load(f'{tmp}/label.png'); nt.links.new(i.outputs[0], next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'])
    def ribs(p, a): p[..., :2] *= (1 + .022 * np.sign(np.sin(30 * a[None])) * ((p[..., 2] > 1.10) & (p[..., 2] < 1.30)))[..., None]; return p
    return [lathe(smooth([(0, .04), (.26, .02), (.36, 0), (.41, .04), (.41, .10), (.41, .74), (.41, .84), (.33, .94), (.21, .98), (.20, 1.02), (.20, 1.12), (.17, 1.12), (.17, 1.0), (.30, .90), (.37, .82), (.37, .10), (.32, .07), (0, .07)], 3), amber),
            lathe(smooth([(0, .068), (.33, .068), (.372, .11), (.372, .66), (.372, .70), (0, .70)], 2), oil), lathe([(.035, .24), (.058, .30), (.058, 1.10), (.044, 1.10), (.044, .30), (.022, .24)], glass(), 32), lathe([(.413, .14), (.413, .72)], paper, arc=(-math.pi / 2 - 1.18, -math.pi / 2 + 1.18)),
            lathe(smooth([(0, 1.06), (.245, 1.06), (.25, 1.07), (.25, 1.31), (.24, 1.34), (.15, 1.35), (.135, 1.37)], 2), rubber, 240, wave=ribs), lathe(smooth([(.13, 1.33), (.135, 1.40), (.15, 1.46), (.15, 1.56), (.125, 1.72), (.085, 1.79), (0, 1.80)], 3), rubber)]


def hemptea(tmp):
    """Stoneware mug of green tea with a leaf on it and the tag of the bag over the rim."""
    clay = mottle(paint('glaze', (.90, .87, .79), .22, (7, .12, 3), Coat_Weight=.5, Coat_Roughness=.08), (.80, .75, .64), 22, .50, .72); foot = paint('clay', (.62, .47, .33), .85, (40, .3, 3))
    tea = paint('tea', (.70, .66, .16), .03, Subsurface_Weight=.4, Subsurface_Scale=.1, Coat_Weight=1.0, Coat_Roughness=.0); cord, tag = paint('cord', (.93, .90, .82), .9), paint('tag', (.30, .52, .24), .7)
    mug = lathe(smooth([(0, .05), (.36, .05), (.38, .05), (.44, .09), (.47, .20), (.47, .82), (.465, .90), (.45, .925), (.43, .92), (.42, .88), (.42, .20), (.36, .12), (0, .11)], 3), clay)
    handle = [(.45, 0, .74), (.58, 0, .78), (.74, 0, .72), (.79, 0, .50), (.72, 0, .32), (.58, 0, .24), (.44, 0, .26)]
    return [mug, lathe(smooth([(0, 0), (.36, 0), (.38, .01), (.385, .06), (.36, .07)], 2), foot), turned(wire(handle, .055, clay), turn=(0, 0, -28)), lathe([(0, .80), (.40, .80), (.424, .812)], tea), turned(loaded(tmp, 'garnish'), (.02, -.06, .835), (6, 0, 28), .58),
            wire([(-.20, -.10, .80), (-.27, -.28, .86), (-.31, -.325, .94), (-.334, -.354, .90), (-.332, -.352, .60)], .006, cord), lathe([(.482, .40), (.482, .60), (.488, .60), (.488, .40), (.482, .40)], tag, 12, (3.955 - .17, 3.955 + .17))]


def spacecake(tmp):
    """Slice of cake: two crumbly layers, cream between and over them, a leaf on top."""
    import bpy
    def wedge(z0, z1, grow, mat, crumbs, fine, voxel=.011):
        a = np.linspace(-.40, .40, 14); rim = np.c_[np.cos(a), np.sin(a)] * (1.0 + grow); tip = (-grow * 1.6, 0); flat = np.r_[[tip], rim]; k = len(flat)
        o = solid(np.r_[np.c_[flat, np.full(k, z0)], np.c_[flat, np.full(k, z1)]], [(i, (i + 1) % k, i + k) for i in range(k)] + [((i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)] + [(0, i + 1, i) for i in range(1, k - 1)] + [(k, k + i, k + i + 1) for i in range(1, k - 1)], mat)
        re = o.modifiers.new('r', 'REMESH'); re.mode, re.voxel_size, re.use_smooth_shade = 'VOXEL', voxel, True; sm = o.modifiers.new('s', 'SMOOTH'); sm.iterations = 4
        for size, strength in ((fine * 4, crumbs * .8), (fine, crumbs)):
            tx = bpy.data.textures.new('t', 'CLOUDS'); tx.noise_scale, tx.noise_depth = size, 3; d = o.modifiers.new('d', 'DISPLACE'); d.texture, d.strength, d.mid_level, d.texture_coords = tx, strength, .5, 'GLOBAL'
        return o
    crumb = mottle(paint('crumb', (.34, .20, .11), .92, (70, .9, 6), Subsurface_Weight=.1, Subsurface_Scale=.03), (.24, .13, .07), 34, .42, .66); cream = paint('cream', (.94, .88, .70), .5, (8, .2, 2), Subsurface_Weight=.35, Subsurface_Scale=.05); top = paint('icing', (.27, .14, .07), .42, (6, .05, 2), Specular_IOR_Level=.22, Coat_Weight=.12, Coat_Roughness=.18)
    parts = [wedge(0, .23, 0, crumb, .032, .022), wedge(.225, .285, .012, cream, .02, .05), wedge(.28, .50, 0, crumb, .032, .022), wedge(.49, .575, .018, top, .010, .20), turned(loaded(tmp, 'garnish'), (.72, .02, .615), (-4, 4, 60), .55)]
    for o in parts[:4]: o.location = (0, 0, 0)
    hold = bpy.data.objects.new('hold', None); bpy.context.scene.collection.objects.link(hold); hold.rotation_euler[2] = math.radians(-14)
    for o in parts: o.parent = hold
    return parts


def main():
    tmp, *keys = sys.argv[sys.argv.index('--') + 1:]; s = studio()
    for k in keys:
        if k in BUDS: things = [turned(loaded(tmp, k, BUDS[k][4]), turn=(-8, 14, 0))]
        elif k.startswith('rosin'): things = rosin(ROSIN[k[5:]])
        elif k in ('rawhemp', 'rawfibre'): things = [turned(loaded(tmp, k), turn=(0, 16, 0) if k == 'rawhemp' else (0, 10, 0))]
        else: things = globals()[k](tmp)
        shoot(s, things, f'{tmp}/{k}.png', 34 if k.startswith('rosin') or k == 'hemptea' else 24)


if __name__ == '__main__':
    if '--' in sys.argv: main()
    else: render_all(sys.argv[1], sys.argv[2:] or KEYS)
