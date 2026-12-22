import bpy,os,sys,math; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import glb, numpy as np
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; cols=int(a[1]); ang=float(a[2]); names=a[3:]
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene
m=bpy.data.materials.new('v'); m.use_nodes=True; nt=m.node_tree; b=[n for n in nt.nodes if n.type=='BSDF_PRINCIPLED'][0]
v=nt.nodes.new('ShaderNodeVertexColor'); v.layer_name='C'; b.inputs['Roughness'].default_value=.9; nt.links.new(v.outputs[0],b.inputs['Base Color'])
for i,n in enumerate(names):
    g=glb.read(n); p=g['pos']; q=np.stack([p[:,0],-p[:,2],p[:,1]],1)
    me=bpy.data.meshes.new('m'); me.from_pydata(q.tolist(),[],g['idx'].tolist())
    c=me.color_attributes.new('C','FLOAT_COLOR','POINT'); c.data.foreach_set('color',np.c_[g['col'],np.ones(len(p))].ravel())
    for f in me.polygons: f.use_smooth=True
    me.materials.append(m); o=bpy.data.objects.new('o',me); s.collection.objects.link(o)
    o.location=((i%cols)*1.1,0,-(i//cols)*2.2); o.rotation_euler=(0,0,math.radians(-90+ang))
rows=(len(names)+cols-1)//cols; W,H=cols*1.1,rows*2.2
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); s.collection.objects.link(cam); s.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=max(W,H); cam.location=((cols-1)*.55,-12,-(rows-1)*1.1+.05); cam.rotation_euler=(math.pi/2,0,0)
for r,e in (((.9,.2,.5),2.6),((1.1,0,-1.2),1.0)):
    l=bpy.data.objects.new('s',bpy.data.lights.new('s','SUN')); l.data.energy=e; l.rotation_euler=r; s.collection.objects.link(l)
w=bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(.5,.55,.6,1)
ids=[e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]; s.render.engine='BLENDER_EEVEE' if 'BLENDER_EEVEE' in ids else 'BLENDER_EEVEE_NEXT'
s.view_settings.view_transform='Standard'; k=1600/max(W,H); s.render.resolution_x=int(W*k); s.render.resolution_y=int(H*k); s.render.filepath=out; bpy.ops.render.render(write_still=True)
