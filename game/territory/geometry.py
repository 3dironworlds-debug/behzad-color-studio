"""Procedural 3D meshes: no external model downloads needed."""
from __future__ import annotations
import math
from panda3d.core import Geom, GeomNode, GeomVertexData, GeomVertexFormat, GeomVertexWriter, GeomTriangles

WHITE=(1,1,1,1)

def mesh(name, faces):
    """faces: iterable of (sequence of xyz vertices, face normal); polygons are triangulated."""
    data=GeomVertexData(name,GeomVertexFormat.getV3n3c4t2(),Geom.UHStatic)
    vertices=GeomVertexWriter(data,'vertex')
    normals=GeomVertexWriter(data,'normal')
    colors=GeomVertexWriter(data,'color')
    texcoords=GeomVertexWriter(data,'texcoord')
    indices=GeomTriangles(Geom.UHStatic)
    idx=0
    for poly,n in faces:
        # Deterministic planar UV mapping. Faces remain colored as before when
        # a material texture has not been explicitly selected.
        axis=max(range(3),key=lambda i:abs(n[i]))
        for x,y,z in poly:
            vertices.addData3f(x,y,z);normals.addData3f(*n);colors.addData4f(*WHITE)
            u,v = (x,y) if axis==2 else ((x,z) if axis==1 else (y,z))
            texcoords.addData2f(u+0.5,v+0.5)
        for i in range(1,len(poly)-1):indices.addVertices(idx,idx+i,idx+i+1)
        idx+=len(poly)
    indices.closePrimitive()
    geom=Geom(data);geom.addPrimitive(indices)
    node=GeomNode(name);node.addGeom(geom)
    return node

def box(name='box',sx=1,sy=1,sz=1):
    x=sx/2;y=sy/2;z=sz/2
    return mesh(name,[
        ([(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)],(0,0,1)),
        ([(-x,y,-z),(x,y,-z),(x,-y,-z),(-x,-y,-z)],(0,0,-1)),
        ([(-x,-y,-z),(x,-y,-z),(x,-y,z),(-x,-y,z)],(0,-1,0)),
        ([(x,y,-z),(-x,y,-z),(-x,y,z),(x,y,z)],(0,1,0)),
        ([(-x,y,-z),(-x,-y,-z),(-x,-y,z),(-x,y,z)],(-1,0,0)),
        ([(x,-y,-z),(x,y,-z),(x,y,z),(x,-y,z)],(1,0,0)),
    ])

def tile(name='tile', size=1.8):
    """Beveled tile. Slope on top rim catches directional light."""
    half=size/2
    inset=.13
    top=.24
    inner=half-inset
    outer=[(-half,-half,.08),(half,-half,.08),(half,half,.08),(-half,half,.08)]
    inner_ring=[(-inner,-inner,top),(inner,-inner,top),(inner,inner,top),(-inner,inner,top)]
    faces=[(inner_ring,(0,0,1)),
           (list(reversed([(x,y,-.10) for x,y,_ in outer])),(0,0,-1))]
    for i in range(4):
        j=(i+1)%4
        a,b=outer[i],outer[j];c,d=inner_ring[j],inner_ring[i]
        nx,ny=(0,-.55) if i==0 else (.55,0) if i==1 else (0,.55) if i==2 else (-.55,0)
        faces.append(([a,b,c,d],(nx,ny,.83)))
        faces.append(([(a[0],a[1],-.10),(b[0],b[1],-.10),b,a],
            (0,-1,0) if i==0 else (1,0,0) if i==1 else (0,1,0) if i==2 else (-1,0,0)))
    return mesh(name,faces)

def uv_sphere(name='sphere',stacks=12,slices=20):
    faces=[]
    for j in range(stacks):
        latitude1=-math.pi/2+math.pi*j/stacks
        latitude2=-math.pi/2+math.pi*(j+1)/stacks
        for i in range(slices):
            long1=2*math.pi*i/slices;long2=2*math.pi*(i+1)/slices
            def point(lat,lon):return (math.cos(lat)*math.cos(lon),math.cos(lat)*math.sin(lon),math.sin(lat))
            a=point(latitude1,long1);b=point(latitude1,long2)
            c=point(latitude2,long2);d=point(latitude2,long1)
            for tri in ((a,b,c),(a,c,d)):
                avg=[sum(p[k] for p in tri)/3 for k in range(3)]
                m=math.sqrt(sum(v*v for v in avg)) or 1
                faces.append((tri,tuple(v/m for v in avg)))
    return mesh(name,faces)

def cylinder(name='cyl',radius=.5,height=1,segments=16):
    f=[];z=height/2
    for i in range(segments):
        a=2*math.pi*i/segments;b=2*math.pi*(i+1)/segments
        p=(radius*math.cos(a),radius*math.sin(a));q=(radius*math.cos(b),radius*math.sin(b))
        center=(math.cos((a+b)/2),math.sin((a+b)/2),0)
        f.append(([(p[0],p[1],-z),(q[0],q[1],-z),(q[0],q[1],z),(p[0],p[1],z)],center))
        f.append(([(0,0,z),(p[0],p[1],z),(q[0],q[1],z)],(0,0,1)))
        f.append(([(0,0,-z),(q[0],q[1],-z),(p[0],p[1],-z)],(0,0,-1)))
    return mesh(name,f)

def torus(name='torus',major=1,minor=.06,segments=30,tube_segments=8):
    faces=[]
    for i in range(segments):
        a=2*math.pi*i/segments;b=2*math.pi*(i+1)/segments
        for j in range(tube_segments):
            c=2*math.pi*j/tube_segments;d=2*math.pi*(j+1)/tube_segments
            def point(t,u):
                return ((major+minor*math.cos(u))*math.cos(t),
                        (major+minor*math.cos(u))*math.sin(t),minor*math.sin(u))
            quad=[point(a,c),point(b,c),point(b,d),point(a,d)]
            normal=(math.cos((a+b)/2)*math.cos((c+d)/2),
                    math.sin((a+b)/2)*math.cos((c+d)/2),math.sin((c+d)/2))
            faces.append((quad,normal))
    return mesh(name,faces)
