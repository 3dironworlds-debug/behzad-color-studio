"""Lightweight batched Panda3D mesh for user-sculpted, exterior-only terrain.

Static geom: five material batches max; no geometry is ever added over the
capturable grid. Heights are blended at corner vertices to avoid cracks.
"""
from __future__ import annotations
from math import sqrt
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter)
from game.territory.material_runtime import apply_material
from game.territory.terrain import (BORDER, SURFACES, SURFACE_COLORS,
                                    exterior_cell, TerrainCell)

BASE_Z = -1.12


def _color(surface, height):
    rgb = SURFACE_COLORS[surface].lstrip('#')
    base = tuple(int(rgb[i:i+2], 16)/255. for i in (0, 2, 4))
    shade = max(.70, min(1.22, 1. + height*.045))
    return tuple(min(1., c*shade) for c in base) + (1.,)


def create_terrain_mesh(root, spec, quality="balanced", loader=None, texture_cache=None):
    """Return detachable NodePath or None. No simulation/collision modifications."""
    terrain = spec.terrain
    if not terrain.enabled:
        return None
    width, height, tile = spec.width, spec.height, spec.tile_size
    lookup = terrain.lookup()
    def height_at(x, y):
        return lookup.get((x,y),TerrainCell(x,y)).height
    def vertex_height(cx,cy):
        valid = [(x,y) for x in (cx-1,cx) for y in (cy-1,cy)
                 if exterior_cell(x,y,width,height)]
        return BASE_Z + sum(height_at(x,y) for x,y in valid) / max(1,len(valid))
    def center(x,y):
        return ((x-width/2)*tile,(y-height/2)*tile)
    meshes={}
    for surface in SURFACES:
        vertex_data = GeomVertexData('terrain_'+surface,
                         GeomVertexFormat.getV3n3c4t2(),Geom.UHStatic)
        meshes[surface]=(vertex_data,
                         GeomVertexWriter(vertex_data,'vertex'),
                         GeomVertexWriter(vertex_data,'normal'),
                         GeomVertexWriter(vertex_data,'color'),
                         GeomVertexWriter(vertex_data,'texcoord'), GeomTriangles(Geom.UHStatic))
    counts={s:0 for s in SURFACES}
    for y in range(-BORDER,height+BORDER):
        for x in range(-BORDER,width+BORDER):
            if not exterior_cell(x,y,width,height):continue
            cell=lookup.get((x,y),TerrainCell(x,y))
            surface=cell.surface
            vd,vw,nw,cw,uv,tris=meshes[surface]
            x0,y0=center(x,y);x1,y1=x0+tile,y0+tile
            corners=((x0,y0,vertex_height(x,y)),
                     (x1,y0,vertex_height(x+1,y)),
                     (x1,y1,vertex_height(x+1,y+1)),
                     (x0,y1,vertex_height(x,y+1)))
            # Two triangle strips with one face normal each. This stays robust
            # on basic drivers without a custom shader/tangent-space pipeline.
            for a,b,c in ((0,1,2),(0,2,3)):
                p,q,r=(corners[v] for v in (a,b,c))
                ux,uy,uz=(q[i]-p[i] for i in range(3))
                vx,vy,vz=(r[i]-p[i] for i in range(3))
                nx,ny,nz=uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                mag=sqrt(nx*nx+ny*ny+nz*nz) or 1.
                normal=(nx/mag,ny/mag,nz/mag)
                col=_color(surface,cell.height)
                for vert in (p,q,r):
                    vw.addData3(*vert)
                    nw.addData3(*normal)
                    cw.addData4(*col)
                    uv.addData2(vert[0]/2.5,vert[1]/2.5)
                first=counts[surface]
                tris.addVertices(first,first+1,first+2)
                counts[surface]+=3
    terrain_root=root.attachNewNode('authored_exterior_terrain')
    for surface in SURFACES:
        vd,vw,nw,cw,uv,tris=meshes[surface]
        if counts[surface]==0:continue
        geom=Geom(vd)
        tris.closePrimitive()
        geom.addPrimitive(tris)
        node=GeomNode('terrain_'+surface)
        node.addGeom(geom)
        child=terrain_root.attachNewNode(node)
        child.setTwoSided(True)
        style=spec.materials.get('terrain_'+surface)
        if style is not None:
            if loader is None:raise ValueError('A Panda loader is required for textured terrain')
            apply_material(child,style,quality,loader,texture_cache)
    return terrain_root
