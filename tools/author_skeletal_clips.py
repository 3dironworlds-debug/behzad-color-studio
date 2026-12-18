"""Author actual glTF 2.0 skeletal keyframe clips in the supplied skinned GLBs.

Reuses the source keyframes as a clean gait/idle foundation, then authors new
joint-space poses. No skin, vertex, texture, original animation or material is
rewritten; only additional animation/accessor/bufferView data are appended.

The operation is repeatable even on an already-authored output: original data
ranges and counts are recorded in glTF extras and restored before regeneration.
Requires Python standard library only. This is asset *authoring*, not a Panda3D
animation runtime replacement. Live GPU/Actor validation remains essential.
"""
from __future__ import annotations
import argparse
import copy
import json
import math
from pathlib import Path
import struct
import tempfile

GLB_JSON = 0x4E4F534A
GLB_BIN = 0x004E4942
COMPONENT_FLOAT = 5126
TYPE_COUNTS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
LABEL = 'behzad_authored_skeletal_clips_v1'
NEW_CLIPS = ('Sprint', 'Victory', 'Defeat')
ROOT_ROTATION_NODES = {'root'}


def parse_glb(path: Path):
    data=Path(path).read_bytes()
    if len(data)<28 or data[:4]!=b'glTF' or struct.unpack_from('<I',data,4)[0]!=2:
        raise ValueError('Expected glTF 2.0 binary file')
    total=struct.unpack_from('<I',data,8)[0]
    if total!=len(data):raise ValueError('Incorrect GLB length')
    offset=12;chunks=[]
    while offset<len(data):
        count,kind=struct.unpack_from('<II',data,offset);offset+=8
        if offset+count>len(data):raise ValueError('Truncated GLB chunk')
        chunks.append((kind,data[offset:offset+count]));offset+=count
    if len(chunks)!=2 or chunks[0][0]!=GLB_JSON or chunks[1][0]!=GLB_BIN:
        raise ValueError('Expected standard JSON and embedded BIN GLB chunks')
    meta=json.loads(chunks[0][1].decode('utf-8').strip(' \t\r\n\x00'))
    if len(meta.get('buffers',[]))!=1 or meta['buffers'][0].get('uri'):
        raise ValueError('Only a single embedded buffer is supported')
    if meta['buffers'][0]['byteLength']>len(chunks[1][1]):
        raise ValueError('Malformed binary buffer length')
    return meta,bytearray(chunks[1][1])


def save_glb(path: Path, meta: dict, binary: bytearray):
    meta['buffers'][0]['byteLength']=len(binary)
    encoded=json.dumps(meta,separators=(',',':'),ensure_ascii=False).encode('utf-8')
    encoded+=b' ' *((-len(encoded))%4)
    binary=bytes(binary)+b'\x00' *((-len(binary))%4)
    blob=struct.pack('<4sII',b'glTF',2,12+8+len(encoded)+8+len(binary))
    blob+=struct.pack('<II',len(encoded),GLB_JSON)+encoded
    blob+=struct.pack('<II',len(binary),GLB_BIN)+binary
    output=Path(path);output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent,prefix='.glb-',suffix='.tmp',delete=False) as tmp:
        tmp.write(blob);temp=Path(tmp.name)
    temp.replace(output)


def undo_existing(meta,binary):
    info=meta.get('extras',{}).get(LABEL)
    if info is None:return meta,binary
    for key in ('animations','accessors','bufferViews'):
        if len(meta[key])<info[key]:raise ValueError('Invalid authored GLB metadata')
        del meta[key][info[key]:]
    if len(binary)<info['binary_length']:raise ValueError('Original buffer missing')
    del binary[info['binary_length']:]
    meta['buffers'][0]['byteLength']=len(binary)
    del meta['extras'][LABEL]
    if not meta['extras']:del meta['extras']
    return meta,binary


def unit(q):
    n=math.sqrt(sum(float(x)*float(x) for x in q))
    if n<1e-9:raise ValueError('Zero length quaternion')
    return tuple(float(x)/n for x in q)


def qmul(a,b):
    x,y,z,w=a;u,v,t,s=b
    return (w*u+x*s+y*t-z*v, w*v-x*t+y*s+z*u,
            w*t+x*v-y*u+z*s, w*s-x*u-y*v-z*t)


def qinv(q):
    x,y,z,w=unit(q);return (-x,-y,-z,w)


def qaxis(axis,degrees):
    x,y,z=axis;n=math.sqrt(x*x+y*y+z*z)
    s=math.sin(math.radians(degrees)/2)/n
    return unit((x*s,y*s,z*s,math.cos(math.radians(degrees)/2)))


def qslerp(a,b,t):
    a=unit(a);b=unit(b);dot=sum(x*y for x,y in zip(a,b))
    if dot<0:b=tuple(-v for v in b);dot=-dot
    dot=min(dot,1.0)
    if dot>.9995:return unit(tuple(x+(y-x)*t for x,y in zip(a,b)))
    angle=math.acos(dot);scale=math.sin(angle)
    k1=math.sin((1-t)*angle)/scale;k2=math.sin(t*angle)/scale
    return unit(tuple(x*k1+y*k2 for x,y in zip(a,b)))


def rotate(q,v):
    x,y,z=v
    r=qmul(qmul(q,(x,y,z,0.)),qinv(q))
    return r[:3]


def from_to(a,b):
    length=lambda v:math.sqrt(sum(x*x for x in v))
    aa=tuple(x/length(a) for x in a);bb=tuple(x/length(b) for x in b)
    dot=sum(x*y for x,y in zip(aa,bb))
    if dot>.999999:return (0.,0.,0.,1.)
    if dot<-.999999:
        v=(1.,0.,0.) if abs(aa[0])<.8 else (0.,1.,0.)
        cross=(aa[1]*v[2]-aa[2]*v[1],aa[2]*v[0]-aa[0]*v[2],aa[0]*v[1]-aa[1]*v[0])
        return qaxis(cross,180.)
    cross=(aa[1]*bb[2]-aa[2]*bb[1],aa[2]*bb[0]-aa[0]*bb[2],aa[0]*bb[1]-aa[1]*bb[0])
    return unit((*cross,1+dot))


def add3(a,b):return tuple(x+y for x,y in zip(a,b))
def sub3(a,b):return tuple(x-y for x,y in zip(a,b))


def world_bind_transforms(nodes):
    parents={child:i for i,node in enumerate(nodes) for child in node.get('children',[])}
    memo={}
    def compute(i):
        if i not in memo:
            node=nodes[i]; local_q=unit(node.get('rotation',(0.,0.,0.,1.)))
            trans=tuple(node.get('translation',(0.,0.,0.)))
            if i in parents:
                pp,pq=compute(parents[i]);memo[i]=(add3(pp,rotate(pq,trans)),qmul(pq,local_q))
            else:memo[i]=(trans,local_q)
        return memo[i]
    return [compute(i) for i in range(len(nodes))]


def victory_upperarm_offsets(nodes):
    named={node.get('name'):i for i,node in enumerate(nodes)}
    world=world_bind_transforms(nodes)
    out={}
    for side in ('l','r'):
        upper=world[named['upperarm_'+side]]
        hand=world[named['hand_'+side]]
        down=rotate(qinv(upper[1]),sub3(hand[0],upper[0]))
        direction=((-0.36 if side=='r' else .36),.68,-.04)
        up=rotate(qinv(upper[1]),direction)
        out['upperarm_'+side]=from_to(down,up)
    return out


def accessor_values(meta,binary,index):
    acc=meta['accessors'][index];bv=meta['bufferViews'][acc['bufferView']]
    if acc['componentType']!=COMPONENT_FLOAT or acc.get('sparse') is not None:
        raise ValueError('Only float dense input animation accessors are supported')
    width=TYPE_COUNTS[acc['type']];fmt='<'+('f'*width)
    start=bv.get('byteOffset',0)+acc.get('byteOffset',0)
    stride=bv.get('byteStride',width*4)
    values=[]
    for i in range(acc['count']):
        offset=start+stride*i
        if offset+width*4>len(binary):raise ValueError('Out-of-bounds animation key')
        values.append(struct.unpack_from(fmt,binary,offset))
    return values


def sampled(meta,binary,animation):
    result={}
    for channel in animation['channels']:
        sampler=animation['samplers'][channel['sampler']]
        path=channel['target']['path']
        key=(channel['target']['node'],path)
        result[key]=(accessor_values(meta,binary,sampler['input']),
                     accessor_values(meta,binary,sampler['output']),
                     sampler.get('interpolation','LINEAR'))
    return result


def evaluate(data,t,path):
    times,values,mode=data
    if t<=times[0][0]:return values[0]
    if t>=times[-1][0]:return values[-1]
    lo=0;hi=len(times)-1
    while lo+1<hi:
        mid=(lo+hi)//2
        if times[mid][0]<=t:lo=mid
        else:hi=mid
    if mode=='STEP':return values[lo]
    if mode!='LINEAR':raise ValueError('Unsupported source animation interpolation: '+mode)
    a,b=times[lo][0],times[hi][0]
    alpha=(t-a)/(b-a) if b>a else 0.
    if path=='rotation':return qslerp(values[lo],values[hi],alpha)
    return tuple(x+(y-x)*alpha for x,y in zip(values[lo],values[hi]))


def append_accessor(meta,binbuf,values,width):
    while len(binbuf)%4:binbuf.append(0)
    offset=len(binbuf)
    for value in values:
        if len(value)!=width:raise ValueError('Mismatched key width')
        binbuf.extend(struct.pack('<'+str(width)+'f',*(float(x) for x in value)))
    view=len(meta['bufferViews'])
    meta['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(binbuf)-offset})
    acc={'bufferView':view,'componentType':COMPONENT_FLOAT,'count':len(values),'type':{1:'SCALAR',3:'VEC3',4:'VEC4'}[width]}
    if width==1:acc['min']=[min(row[0] for row in values)];acc['max']=[max(row[0] for row in values)]
    result=len(meta['accessors']);meta['accessors'].append(acc)
    return result


def value_for_clip(name,node_name,path,value,fraction,arms):
    tau=2*math.pi
    if path=='translation':
        if node_name=='root':return (0.,0.,0.)  # no gameplay-affecting root motion
        if node_name=='pelvis':
            if name=='Sprint':return (value[0],value[1]+.018*math.sin(tau*2*fraction)**2,value[2])
            if name=='Victory':return (value[0],value[1]+.035*(.5-.5*math.cos(tau*2*fraction)),value[2])
            if name=='Defeat':return (value[0],value[1]-.055,value[2])
        return value
    if path!='rotation':return value
    # Never modify root orientation, preserve the importer's glTF coordinate correction.
    if node_name=='root':return value
    tilt=None
    if name=='Sprint':
        phase=tau*fraction
        if node_name in ('spine_01','spine_02'):
            tilt=qaxis((1,0,0),-8. if node_name=='spine_01' else -5.)
        elif node_name in ('upperarm_l','upperarm_r'):
            tilt=qaxis((1,0,0),(11. if node_name.endswith('_l') else -11.)*math.sin(phase))
        elif node_name in ('thigh_l','thigh_r'):
            tilt=qaxis((1,0,0),(7. if node_name.endswith('_l') else -7.)*math.sin(phase))
        elif node_name in ('calf_l','calf_r'):
            tilt=qaxis((1,0,0),6.*(1+math.sin(phase+(0 if node_name.endswith('_l') else math.pi)))/2)
    if name=='Victory':
        if node_name in arms:
            # Arms lifted into an overhead victory pose; asymmetrical wave for life.
            spread=(0.92 + .08*math.sin(tau*fraction+(0 if node_name.endswith('_l') else math.pi)))
            tilt=qslerp((0.,0.,0.,1.),arms[node_name],spread)
        elif node_name=='spine_02':tilt=qaxis((0,0,1),6.*math.sin(tau*fraction))
        elif node_name=='head':tilt=qaxis((0,0,1),-7.*math.sin(tau*fraction))
    if name=='Defeat':
        angles={'spine_01':23.,'spine_02':15.,'spine_03':8.,
                'head':-25.,'neck_01':-13.,
                'upperarm_l':-8.,'upperarm_r':-8.,
                'thigh_l':-10.,'thigh_r':-10.,
                'calf_l':14.,'calf_r':14.}
        if node_name in angles:tilt=qaxis((1,0,0),angles[node_name]*(1+.035*math.sin(tau*fraction)))
    return unit(qmul(value,tilt)) if tilt is not None else unit(value)


def author(path:Path,output:Path):
    meta,binary=parse_glb(path)
    meta,binary=undo_existing(meta,binary)
    original_names=[a.get('name') for a in meta.get('animations',[])]
    if not {'Idle_Subtle','Walk','Hit_Chest','Hit_Knockback_RM'}.issubset(original_names):
        raise ValueError('Four original animation clips are required')
    if any(name in original_names for name in NEW_CLIPS):
        raise ValueError('Generated clip name conflicts with existing animation')
    if len(meta.get('skins',[]))!=1 or len(meta['skins'][0]['joints'])!=66:
        raise ValueError('Expected validated 66-joint single-skin model')
    originals={'animations':len(meta['animations']),'accessors':len(meta['accessors']),
               'bufferViews':len(meta['bufferViews']),'binary_length':len(binary)}
    nodes=meta['nodes']; names={i:n.get('name','') for i,n in enumerate(nodes)}
    arms=victory_upperarm_offsets(nodes)
    by_name={a['name']:a for a in meta['animations']}
    clips=[]
    for clip,src,frame_count in (('Sprint','Walk',49),('Victory','Idle_Subtle',65),('Defeat','Idle_Subtle',65)):
        channels=sampled(meta,binary,by_name[src])
        start=min(data[0][0][0] for data in channels.values())
        end=max(data[0][-1][0] for data in channels.values())
        source_duration=end-start
        duration=(source_duration*.73 if clip=='Sprint' else source_duration)
        timeline=[duration*i/(frame_count-1) for i in range(frame_count)]
        time_accessor=append_accessor(meta,binary,[(x,) for x in timeline],1)
        result={'name':clip,'samplers':[],'channels':[],
                'extras':{'behzad_authored':True,'source':src,'purpose':{
                    'Sprint':'fast grounded forward locomotion',
                    'Victory':'raised-arm looping team celebration',
                    'Defeat':'defeated slouch with lowered head'}[clip]}}
        for (node,path_name),data in channels.items():
            framevalues=[]
            for i in range(frame_count):
                frac=i/(frame_count-1)
                # Preserve complete cycle and exact endpoints for seamlessly looping clips.
                sample_time=start+source_duration*frac
                value=evaluate(data,sample_time,path_name)
                framevalues.append(value_for_clip(clip,names[node],path_name,value,frac,arms))
            output_access=append_accessor(meta,binary,framevalues,len(framevalues[0]))
            sampler_index=len(result['samplers'])
            result['samplers'].append({'input':time_accessor,'output':output_access,'interpolation':'LINEAR'})
            result['channels'].append({'sampler':sampler_index,'target':{'node':node,'path':path_name}})
        meta['animations'].append(result)
        clips.append({'name':clip,'duration':round(duration,4),'channels':len(result['channels'])})
    meta.setdefault('extras',{})[LABEL]={**originals,'clips':list(NEW_CLIPS)}
    save_glb(output,meta,binary)
    return {'input':str(path),'output':str(output),'clips':clips,
            'base_animations':original_names,'joint_count':66,'source_buffer_size':originals['binary_length']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    print(json.dumps(author(args.input,args.output),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
