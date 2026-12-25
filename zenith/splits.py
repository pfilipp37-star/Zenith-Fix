"""Conservative union of location, acquisition session and duplicate groups."""
import hashlib,json
def assign_groups(records):
    parent=list(range(len(records)))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    def union(a,b):parent[find(a)]=find(b)
    seen={}
    for i,r in enumerate(records):
        for field in ['location_id','session_id','sha256','verified_near_duplicate_group']:
            value=r.get(field)
            if not value or value=='unknown':continue
            key=(field,value)
            if key in seen:union(i,seen[key])
            else:seen[key]=i
    return [find(i) for i in range(len(records))]

def verify(index):
    groups=assign_groups(index);splits={};errors=[]
    for i,r in enumerate(index):
        split=r['split']
        if split=='quarantine':continue
        if not r.get('location_id') or not r.get('session_id'):errors.append('Missing location/session: '+r['image'])
        previous=splits.setdefault(groups[i],split)
        if previous!=split:errors.append(f'Leakage: {r["image"]}: {previous} / {split}')
    if errors:raise ValueError('\n'.join(errors))
    return {'group_count':len(set(groups)),'split_counts':{s:sum(r['split']==s for r in index) for s in sorted(set(r['split'] for r in index))},'leakage_check':'passed','near_duplicate_note':'Location grouping contains all frames from each fixed camera. Unknown-location photos are quarantined. dHash is screening evidence only.'}

if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('--index',default='annotations/index.json');a=p.parse_args();print(json.dumps(verify(json.loads(Path(a.index).read_text())),indent=2))
