import bpy, math, random
from mathutils import Vector
from math import sin,cos,pi
random.seed(33)
R=random.uniform
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=128
s.cycles.use_denoising=True
s.cycles.transparent_max_bounces=16
s.render.resolution_x=1920
s.render.resolution_y=1080
s.render.resolution_percentage=100
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
w=bpy.data.worlds.new('Last light')
s.world=w
w.use_nodes=True
n=w.node_tree.nodes
link=w.node_tree.links.new
bg=n.get('Background')
sep=n.new('ShaderNodeSeparateXYZ')
link(n.new('ShaderNodeTexCoord').outputs['Normal'],sep.inputs[0])
mp=n.new('ShaderNodeMapRange')
mp.inputs[1].default_value=-.245
mp.inputs[2].default_value=.05
link(sep.outputs[2],mp.inputs[0])
r=n.new('ShaderNodeValToRGB')
e=r.color_ramp.elements
e[0].color=(.012,.036,.145,1)
e[1].color=(1,.46,.27,1)
e.new(.66).color=(.068,.146,.42,1)
e.new(.88).color=(.36,.31,.57,1)
link(mp.outputs[0],r.inputs[0])
link(r.outputs[0],bg.inputs[0])
def mat(name,c,rough=.5,emit=0,bump=0):
 m=bpy.data.materials.new(name)
 m.use_nodes=True
 a=m.node_tree
 p=a.nodes.get('Principled BSDF')
 p.inputs['Base Color'].default_value=(*c,1)
 p.inputs['Roughness'].default_value=rough
 if emit:
  p.inputs['Emission Color'].default_value=(*c,1)
  p.inputs['Emission Strength'].default_value=emit
 if bump:
  t=a.nodes.new('ShaderNodeTexNoise')
  t.inputs['Scale'].default_value=bump
  t.inputs['Detail'].default_value=4
  a.links.new(a.nodes.new('ShaderNodeTexCoord').outputs['Object'],t.inputs[0])
  b=a.nodes.new('ShaderNodeBump')
  b.inputs['Strength'].default_value=.32
  b.inputs['Distance'].default_value=.035
  a.links.new(t.outputs[0],b.inputs['Height'])
  a.links.new(b.outputs[0],p.inputs['Normal'])
 return m
stone=mat('Limestone',(.64,.6,.52),.52,0,22)
plaster=mat('Ivory',(.81,.77,.66))
oak=mat('Cedar',(.35,.125,.043),.4,0,36)
dark=mat('Bronze',(.026,.023,.02),.29)
deck=mat('Travertine',(.39,.35,.3),.45,0,35)
linen=mat('Linen',(.68,.55,.4))
lamp=mat('Amber',(1,.44,.13),.3,7)
blue=mat('Basin',(.016,.31,.39),.3,1.55,11)
water=mat('Ripples',(.012,.125,.17),.09,0,2.7)
p=water.node_tree.nodes.get('Principled BSDF')
p.inputs['Transmission Weight'].default_value=.91
p.inputs['IOR'].default_value=1.333
glass=mat('Glazing',(.55,.76,.9),.07)
a=glass.node_tree
mix=a.nodes.new('ShaderNodeMixShader')
mix.inputs[0].default_value= .23
a.links.new(a.nodes.new('ShaderNodeBsdfTransparent').outputs[0],mix.inputs[1])
a.links.new(a.nodes.get('Principled BSDF').outputs[0],mix.inputs[2])
a.links.new(mix.outputs[0],a.nodes.get('Material Output').inputs[0])
def obj(name,data):
 o=bpy.data.objects.new(name,data)
 s.collection.objects.link(o)
 return o
def mesh(m,v,f):
 d=bpy.data.meshes.new(m.name)
 d.from_pydata(v,[],f)
 d.update()
 d.materials.append(m)
 return obj(m.name,d)
def box(m,x,y,z,l,d,h,b=0):
 o=mesh(m,[(i*l/2,j*d/2,k*h/2) for k in (-1,1) for j in (-1,1) for i in (-1,1)],[(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)])
 o.location=(x,y,z)
 if b:
  mod=o.modifiers.new('Round','BEVEL')
  mod.width=b
  mod.segments=3
 return o
def light(x,y,z,power,size,target=None,col=(1,.48,.19)):
 d=bpy.data.lights.new('Glow','AREA')
 o=obj('Glow',d)
 o.location=(x,y,z)
 d.energy=power
 d.color=col
 d.shape='DISK'
 d.size=size
 if target:o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
# Terraces
grass=mat('Moss',(.039,.098,.038),.9,0,45)
box(grass,0,0,-.24,160,160,.2)
box(deck,0,2,-.06,19,9,.25)
for x in (-7.75,7.75):box(deck,x,-5.3,-.06,3.5,5.6,.25)
box(deck,0,-8.7,-.06,19,1.2,.25)
box(blue,0,-5.3,-1.15,12,5.6,.1)
box(water,0,-5.3,-.005,12,5.6,.015)
for x in (-6,6):
 box(blue,x,-5.3,-.61,.06,5.6,1.24)
 box(stone,x*1.036,-5.3,.085,.46,5.6,.08,.012)
for y in (-8.1,-2.5):
 box(blue,0,y,-.61,12,.05,1.24)
 box(stone,0,y+(.21 if y>-4 else -.21),.085,12.9,.46,.08,.012)
for x in (-4,0,4):light(x,-2.65,-.48,85,.35,(x,-6,-1),(.13,.85,1))
for i in range(3):box(stone,0,-.76-i*.39,.32-i*.1,15,.48,.16,.018)
# Offset pavilions
box(stone,0,3,.24,16,7.3,.42,.025)
for j in range(2):
 z=.45+3.48*j
 x=-.7*j
 y=.12-.78*j
 box(plaster,x,3,z+1.53,14.5,.18,3.06).location.y=6
 box(oak,x,3,z+3.03,15.5,8,.09)
 box(stone,x,3,z+3.26,15.8,8.35,.44,.025)
 box(dark,x,3,z+3.49,15.65,8.23,.05)
 box(lamp,x,-.99,z+2.97,15,.025,.026)
 for i in range(9):
  X=x-7+i*1.75
  box(dark,X,y,z+1.5,.073,.13,3.05)
  if i<8:box(glass,X+.875,y,z+1.5,1.74,.024,3)
 for sign in (-1,1):
  X=x+7*sign
  box(glass,X,(y+6)/2,z+1.5,.024,6-y,3)
  for i in range(1,5):box(dark,X,y+(6-y)*i/4,z+1.5,.12,.075,3)
 for X in (-5,0,5):
  light(X,2.8,z+2.89,380,2.5)
  light(X,4.6,z+2.8,110,1,(X,6,z+1.35))
  box(lamp,X,1,z+2.96,.18,.18,.03)
 box(oak,-1.2,4,z+1.49,.2,4,3)
 for i in range(17):
  box(oak,(-7.53 if j else 4.52)+i*.15,y-.19,z+1.49,.084,.28,3)
 for X in (-4.4,2):
  box(dark,X,5.87,z+1.65,2,.04,1.5)
  box(linen,X,5.82,z+1.65,1.9,.05,1.39)
  box(oak,X+.3,5.78,z+1.7,.7,.04,1.2)
# Stone spine
box(stone,-1.26,.26,3.79,1.55,3,7.55,.025)
for i in range(1,12):box(deck,-1.26,-1.245,.64*i,1.55,.015,.012)
light(-1.26,-1.75,.49,65,.28,(-1.26,-1.23,2.2))
# Living and dining
for X,Z in [(-4.3,.45),(2.7,3.93)]:
 box(dark,X,2,Z+.14,3.4,1.25,.22,.05)
 box(linen,X,2.56,Z+.62,3.6,.26,1,.1)
 for i in (-1,0,1):
  box(linen,X+i*1.09,2,Z+.35,1.08,1,.27,.09)
  box(plaster,X+i*1.09,2.35,Z+.72,1.06,.34,.7,.13)
 box(oak,X,.83,Z+.31,2,.72,.1,.04)
 box(dark,X,.83,Z+.15,1,.45,.29)
for X,Z in [(2,.45),(-4.5,3.93)]:
 box(oak,X,2.6,Z+.82,3.45,1.2,.12,.03)
 for i in (-1,0,1):
  for h in (-1,1):
   box(dark,X+i,2.6+h*.39,Z+.39,.09,.09,.78)
   box(oak,X+i,2.6+h*.94,Z+.54,.52,.14,1.03,.05)
  box(dark,X+i,2.6,Z+2.51,.023,.023,1)
  bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=.22,location=(X+i,2.6,Z+1.99))
  bpy.context.object.data.materials.append(lamp)
# Garden
bark=mat('Bark',(.115,.062,.028))
leaves=[mat('Leaf',c) for c in [(.043,.11,.034),(.13,.24,.048),(.21,.32,.074),(.022,.072,.042)]]
batches={m:([],[]) for m in leaves+[bark]}
V=Vector
def twig(a,b,r):
 v,f=batches[bark]
 k=len(v)
 q=(b-a).to_track_quat('Z','Y')
 for p,t in [(a,r),(b,r*.58)]:
  for i in range(7):v.append(p+q@V((t*cos(i*.898),t*sin(i*.898),0)))
 for i in range(7):
  j=(i+1)%7
  f.append((k+i,k+j,k+j+7,k+i+7))
def bush(c,w,h,count):
 for i in range(count):
  t=R(0,6.28)
  u=R(-1,1)
  a=V((cos(t),sin(t),0))
  p=c+(a*(w*(1-u*u)**.5)+V((0,0,h*u)))*R(.44,1)
  v,f=batches[random.choice(leaves)]
  k=len(v)
  d=V((-a.y,a.x,0))*R(.025,.068)
  b=a*R(.07,.17)+V((0,0,R(-.07,.14)))
  v.extend([p-b,p+d,p+b,p-d,p+V((0,0,.027))])
  f.extend([(k+j,k+(j+1)%4,k+4) for j in range(4)])
def tree(x,y,h):
 base=V((x,y,-.18))
 a=base+V((.18,.1,h*.38))
 twig(base,a,h*.031)
 for i in range(7):
  t=i*2.4
  b=a+V((cos(t)*.15,sin(t)*.15,R(.16,.45)))*h
  twig(a,b,h*.013)
  for j in range(5):
   t+=2.4
   p=b+V((cos(t)*.12,sin(t)*.12,R(.05,.2)))*h
   twig(b,p,h*.006)
   bush(p,h*.132,h*.083,330)
for x,y,h in [(-10,-1,7.6),(9,2,7.8),(-12,6,9),(11,9,8),(-7,11,8),(4,12,8.4),(-13,-6,6),(10,-6,5.7)]:
 tree(x,y,h)
 if y<5:light(x-.4,y-.8,.15,260,.6,(x,y,4))
for sign in [-1,1]:
 for i in range(27):
  bush(V((sign*R(8.75,10),R(-10,4),.26)),.8,R(.38,1.1),420)
 for y in (-7,-4,-1):
  x=sign*8.47
  box(dark,x,y,.36,.16,.16,.65)
  box(lamp,x,y,.62,.17,.17,.12)
  light(x,y,.59,24,.34)
for m,(v,f) in batches.items():mesh(m,v,f)
light(0,-5,14,1650,13,None,(.42,.6,1))
cam=obj('Poolside',bpy.data.cameras.new('Poolside'))
s.camera=cam
cam.location=(9.6,-25,4.1)
cam.rotation_euler=(V((0,-.6,2.87))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.lens=38

for j in range(3):
 m=mat('Distant hills',(.04,.074,.14),1,0)
 p=m.node_tree.nodes.get('Principled BSDF')
 p.inputs['Emission Color'].default_value=(.09,.119,.205,1)
 p.inputs['Emission Strength'].default_value=.18+j*.38
 v=[]
 f=[]
 for i in range(501):
  x=i*.5-150
  h=3+j*1.35+1.15*sin(x*.14+j*5)+.7*cos(x*.25+j)+.22*sin(x*1.23)+R(0,.33)
  v.extend([(x,17+j*8,-1),(x,17+j*8,h)])
  if i:f.append((2*i-2,2*i,2*i+1,2*i-1))
 mesh(m,v,f)
for sign in (-1,1):
 for i in range(27):
  bush(V((sign*R(8,19),R(6,10),.68)),1.45,R(1,2.4),530)
for x in (7,8.12):
 box(oak,x,-4.45,.29,.86,2.22,.13,.05)
 for y in (-5.21,-3.71):box(dark,x,y,.19,.71,.12,.24)
 box(linen,x,-4.81,.41,.83,1.52,.14,.055)
 box(linen,x,-3.72,.62,.83,.8,.14,.055).rotation_euler.x=.57
for x in [-5,-2.5,0,2.5,5]:
 light(x,-7.96,-.34,125,.41,(x,-5,-1),(.08,.75,1))
