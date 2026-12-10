"""Read the steady-state hydraulic results of a standalone metric EPANET network."""
import argparse
from collections import defaultdict
import ctypes as c
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def solve(source):
    library=Path(__file__).resolve().parents[1]/'runtime/epanet2.dll'
    if not library.is_file():
        raise ValueError('Install the pinned engine from the toolbox root with: python tools/prepare_runtime.py epanet')
    if sha256(library.read_bytes()).hexdigest()!='0fec08b4ba0320a08e821e4e79ed380ce09aa926867a2b1d33e878b6159c02fa':
        raise ValueError('EPANET runtime checksum mismatch')
    api=c.CDLL(str(library))
    project=c.c_void_p()
    def checked(func,*args):
        code=getattr(api,'EN_'+func)(*args)
        if code:
            msg=c.create_string_buffer(300)
            api.EN_geterror(code,msg,len(msg))
            raise ValueError(f'{func} ({code}): {msg.value.decode(errors="replace")}')
    def number(func,*params,kind=c.c_double):
        dest=kind()
        checked(func,project,*params,c.byref(dest))
        return dest.value
    def label(func,i):
        dest=c.create_string_buffer(100)
        checked(func,project,i,dest)
        return dest.value.decode('utf8',errors='replace')
    start=Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(source,Path(tmp)/'case.inp')
        os.chdir(tmp)
        try:
            checked('createproject',c.byref(project))
            checked('open',project,b'case.inp',b'case.rpt',b'')
            if number('getflowunits',kind=c.c_int)!=5:
                raise ValueError('This helper requires model flow units LPS (L/s).')
            if number('gettimeparam',0,kind=c.c_long)!=0:
                raise ValueError('This helper requires DURATION 0 (steady snapshot).')
            checked('openH',project)
            checked('initH',project,0)
            time=number('runH',kind=c.c_long)
            nodes={}
            source_nodes=[]
            for i in range(1,1+number('getcount',0,kind=c.c_int)):
                name=label('getnodeid',i)
                typ=number('getnodetype',i,kind=c.c_int)
                if typ:source_nodes.append(name)
                z=number('getnodevalue',i,0)
                head=number('getnodevalue',i,10)
                nodes[name]={'type':('junction','reservoir','tank')[typ],'elevation_m':z,
                             'hydraulicHead_m':head,'pressureHead_m':head-z,
                             'netWithdrawal_Lps':number('getnodevalue',i,9)}
            ids=list(nodes)
            links={}
            net=defaultdict(float)
            adjacent=defaultdict(set)
            for i in range(1,1+number('getcount',2,kind=c.c_int)):
                left,right=c.c_int(),c.c_int()
                checked('getlinknodes',project,i,c.byref(left),c.byref(right))
                a,b=ids[left.value-1],ids[right.value-1]
                flow=number('getlinkvalue',i,8)
                status=number('getlinkvalue',i,11)
                links[label('getlinkid',i)]={'from':a,'to':b,'flow_Lps':flow,'open':bool(status)}
                net[a]-=flow
                net[b]+=flow
                if status:
                    adjacent[a].add(b);adjacent[b].add(a)
            connected=set(source_nodes)
            stack=list(source_nodes)
            while stack:
                for other in adjacent[stack.pop()]-connected:
                    connected.add(other);stack.append(other)
            for name,node in nodes.items():
                node['connectedToSource']=name in connected
                if name not in connected:
                    node['hydraulicHead_m']=node['pressureHead_m']=None
                node['continuityResidual_Lps']=net[name]-node['netWithdrawal_Lps']
            checked('closeH',project)
            checked('close',project)
        finally:
            if project.value:api.EN_deleteproject(project)
            os.chdir(start)
    return {'engine':'OWA EPANET 2.3.5','time_s':time,'inputSHA256':sha256(source.read_bytes()).hexdigest(),
            'nodes':nodes,'links':links,'maxNodeContinuityResidual_Lps':
            max(abs(n['continuityResidual_Lps']) for n in nodes.values())}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input',type=Path)
    opt=ap.parse_args()
    try:print(json.dumps(solve(opt.input.resolve()),indent=2,ensure_ascii=False,allow_nan=False))
    except (ValueError,OSError) as e:sys.exit(str(e))
