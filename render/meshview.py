"""Contact sheet of block meshes: meshview.py out cols files... (blender)"""
import bpy, sys, math; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import meshio, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; out, cols, names = a[0], int(a[1]), a[2:]
bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene
m = bpy.data.materials.new('v'); m.use_nodes = True; nt = m.node_tree; b = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
v = nt.nodes.new('ShaderNodeVertexColor'); v.layer_name = 'C'; g_ = nt.nodes.new('ShaderNodeGamma'); g_.inputs[1].default_value = 1.6; b.inputs['Roughness'].default_value = .8
nt.links.new(v.outputs[0], g_.inputs[0]); nt.links.new(g_.outputs[0], b.inputs['Base Color'])
W = 2.0
for i, n in enumerate(names):
    g = meshio.read_ply(n) if n.endswith('ply') else meshio.read_glb(n); p = g['pos']; c = (p.min(0) + p.max(0)) / 2; k = 1.35 / max(np.linalg.norm(p.max(0) - p.min(0)) / 1.45, .3); q = (p - c) * k
    me = bpy.data.meshes.new('m'); me.from_pydata(np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1).tolist(), [], g['faces'])
    cc = me.color_attributes.new('C', 'FLOAT_COLOR', 'POINT'); cc.data.foreach_set('color', np.c_[g['col'], np.ones(len(p))].ravel()); me.materials.append(m)
    o = bpy.data.objects.new('o', me); s.collection.objects.link(o); o.location = ((i % cols) * W, 0, -(i // cols) * W); o.rotation_euler = (math.radians(28), 0, math.radians(35)) if 0 else (0, 0, math.radians(35))
rows = (len(names) + cols - 1) // cols
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); s.collection.objects.link(cam); s.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = max(cols, rows) * W
t = math.radians(22); cam.location = ((cols - 1) * W / 2, -20 * math.cos(t), -(rows - 1) * W / 2 + 20 * math.sin(t)); cam.rotation_euler = (math.pi / 2 - t, 0, 0)
for r, e in (((.75, .2, .6), 3.2), ((1.1, 0, -1.2), 1.0)):
    l = bpy.data.objects.new('s', bpy.data.lights.new('s', 'SUN')); l.data.energy = e; l.rotation_euler = r; s.collection.objects.link(l)
w = bpy.data.worlds.new('w'); s.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.5, .55, .6, 1)
ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]; s.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in ids else 'BLENDER_EEVEE_NEXT'
s.view_settings.view_transform = 'Standard'; s.render.resolution_x = int(1600 * cols / max(cols, rows)); s.render.resolution_y = int(1600 * rows / max(cols, rows)); s.render.filepath = out; bpy.ops.render.render(write_still=True)
