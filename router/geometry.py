"""Generate sampled local (x, height, z) points and verify planar clearance."""
from collections import defaultdict
from math import ceil, dist, floor

import networkx as nx


def connect(pd):
    if not isinstance(pd, list) or not 1 <= len(pd) <= 4:
        raise ValueError("v1 expects a single-component PD diagram with 1–4 crossings")
    edges = defaultdict(list)
    for i, row in enumerate(pd):
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("each crossing needs four cyclic arc labels")
        for j, x in enumerate(row):
            if type(x) is not int or x < 0:
                raise ValueError("arc labels must be nonnegative integers")
            edges[x].append((i, j))
    if any(len(ends) != 2 for ends in edges.values()):
        raise ValueError("each arc label must occur exactly twice")
    partner = {a: b for a, b in edges.values()} | {b: a for a, b in edges.values()}
    start = (0, 0)
    walk = []
    here = start
    used = set()
    while here not in used:
        cross, slot = here
        out = (cross, (slot + 2) % 4)
        if out in used:
            break
        used.update((here, out))
        walk.append((here, out))
        here = partner[out]
    if here != start or len(used) != 4 * len(pd):
        raise ValueError("v1 supports exactly one rope component")
    return partner, walk


def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,k): return tuple(x*k for x in a)
def lerp(a,b,t): return add(a,mul(sub(b,a),t))
def cross(a,b): return a[0]*b[1]-a[1]*b[0]


def planar(pd, mate, root):
    # Two subdivisions per arc keep parallel edges and loops distinct.
    order = {("c", i): [("p", i, j) for j in range(4)] for i in range(len(pd))}
    for (i,j),(k,l) in mate.items():
        order[("p",i,j)] = [("c",i), ("p",k,l)]
    order = {root: order[root], **order}
    embedding = nx.PlanarEmbedding()
    embedding.set_data(order)
    try:
        embedding.check_structure()
    except nx.NetworkXException as e:
        raise ValueError("PD rotation is not planar") from e
    return nx.combinatorial_embedding_to_pos(embedding)


def curve(points, i, fit):
    # Round the corners between crossings, keeping the crossing endpoints,
    # the half-edge order and crossing heights fixed.
    a, b, c, d = points
    v = [a]
    for p,q,r in ((a,b,c),(b,c,d)):
        left, right = lerp(q,p,.19), lerp(q,r,.19)
        v.extend(lerp(lerp(left,q,j/16),lerp(q,right,j/16),j/16) for j in range(17))
    v.append(d)
    v = [fit(p) for p in v]
    lengths = [0.]
    for p,q in zip(v,v[1:]):
        lengths.append(lengths[-1]+dist(p,q))
    n = max(5, ceil(lengths[-1]/.12))
    segment = 0
    out = []
    for k in range(n+1):
        s = lengths[-1]*k/n
        while segment < len(v)-2 and lengths[segment+1] < s:
            segment += 1
        x,z = lerp(v[segment],v[segment+1],(s-lengths[segment])/(lengths[segment+1]-lengths[segment]))
        # Smooth lift over each crossing; lower strand stays at board level.
        def hump(d):
            t = max(0., 1-d/3.4)
            return t*t*(3-2*t)
        y = 1.73*max(hump(s) if i[0] else 0., hump(lengths[-1]-s) if i[1] else 0.)
        out.append((x,y,z))
    return out


def sample(poly, spacing):
    lengths = [0.]
    for p,q in zip(poly,poly[1:]):
        lengths.append(lengths[-1]+dist(p,q))
    # At least one rigid body exactly at each topological crossing visit.
    count = max(1,round(lengths[-1]/spacing))
    out, segment = [], 0
    for i in range(count):
        s = lengths[-1]*i/count
        while lengths[segment+1] < s:
            segment += 1
        out.append(lerp(poly[segment],poly[segment+1],(s-lengths[segment])/(lengths[segment+1]-lengths[segment])))
    return out


def _pair_rows(points, xy):
    """Keep every pair that can cross or attain the minimum nonlocal gap."""
    n = len(points)
    lengths = [dist(xy[i-1], p) for i, p in enumerate(xy)]
    if n < 64 or min(lengths) < .001 or max(lengths) > 1.2:
        # Near-vertical projected edges can make the collinearity tolerance
        # significant. Use the full search on those and unusual inputs.
        for i in range(n):
            yield i, range(i + 2, n)
        return
    # Intersecting segments start within two segment lengths. The third
    # neighbor supplies an upper bound on the minimum nonlocal distance.
    # Padding covers the intersection and near-collinearity tolerances.
    width = max(2 * max(lengths), dist(points[0], points[3])) + .001
    cells = defaultdict(list)
    keys = [(floor(x / width), floor(z / width)) for x, z in xy]
    for i, key in enumerate(keys):
        cells[key].append(i)
    for i, (x, z) in enumerate(keys):
        nearby = (j for a in range(x - 1, x + 2) for b in range(z - 1, z + 2)
                  for j in cells.get((a, b), ()) if j >= i + 2)
        yield i, sorted(nearby)


def geometry(points, visits):
    # An intersection at an authored crossing can be a segment endpoint;
    # all others are rejected (or layout is retried).
    n = len(points)
    intended = {tuple(sorted((a,b))) for a,b in visits}
    found = set()
    xy = [(x,z) for x,y,z in points]
    gap = None
    for i, others in _pair_rows(points, xy):
        p=xy[i]; r=sub(xy[(i+1)%n],p)
        for j in others:
            if i==0 and j==n-1: continue
            if 3 <= j - i <= n - 3:
                d = dist(points[i], points[j])
                if gap is None or d < gap:
                    gap = d
            q=xy[j]; s=sub(xy[(j+1)%n],q)
            den=cross(r,s)
            delta=sub(q,p)
            if abs(den)<1e-10:
                if abs(cross(delta,r))<1e-8:
                    axis=0 if abs(r[0])>abs(r[1]) else 1
                    if min(max(p[axis],xy[(i+1)%n][axis]),max(q[axis],xy[(j+1)%n][axis]))-max(min(p[axis],xy[(i+1)%n][axis]),min(q[axis],xy[(j+1)%n][axis])) > 1e-7:
                        raise ValueError("overlapping projected segments")
                continue
            t,u=cross(delta,s)/den,cross(delta,r)/den
            if -1e-8<=t<=1+1e-8 and -1e-8<=u<=1+1e-8:
                match=next((pair for pair in intended if
                    ((pair[0] in (i,(i+1)%n) and pair[1] in (j,(j+1)%n)) or
                     (pair[1] in (i,(i+1)%n) and pair[0] in (j,(j+1)%n)))
                     and dist(lerp(p,xy[(i+1)%n],t),xy[pair[0]])<1e-6),None)
                if match is None:
                    raise ValueError("unexpected projected crossing")
                found.add(match)
    if found != intended:
        raise ValueError("missing projected crossing")
    return gap if gap is not None else 999.


def smooth_profile(walk):
    # Closed two/three-turn projections for the two elementary diagram
    # families. Compare the entire cyclic rotation system, not knot names.
    from math import atan2, cos, sin, pi
    from itertools import product
    n = len(walk)//2
    if n not in (1,3,4): return None
    turns,freq = (2,3) if n in (1,3) else (3,2)
    period = 2*pi
    delta = period/turns
    pairs = [((k*pi/freq-delta/2)%period, (k*pi/freq+delta/2)%period)
             for k in range(2*freq)]
    if turns==2: pairs=pairs[:freq]
    if n==1: pairs=[(0., pi)]
    visits=sorted((t,i) for i,pair in enumerate(pairs) for t in pair)
    if len(visits)!=len(walk): return None

    def xyz(t, mirror):
        if n==1: return (8.5*sin(t),mirror*5.5*sin(2*t))
        radius=(5.5+2.5*cos(freq*t)) if n==3 else (7.0+3.5*cos(freq*t))
        return (radius*cos(turns*t),mirror*radius*sin(turns*t))

    for shift,direction,mirror in product(range(len(visits)),(1,-1),(1,-1)):
        arranged=[visits[(shift+direction*i)%len(visits)] for i in range(len(walk))]
        by_pd=defaultdict(list)
        rotation=defaultdict(list)
        for ((enter,leave),(t,c)) in zip(walk,arranged):
            by_pd[enter[0]].append(c)
            for halfedge,sign in ((enter,-direction),(leave,direction)):
                v=sub(xyz(t+sign*1e-5,mirror),xyz(t,mirror))
                rotation[enter[0]].append((atan2(v[1],v[0]),halfedge[1]))
        if any(len(set(c))!=1 for c in by_pd.values()) or len({c[0] for c in by_pd.values()})!=n:
            continue
        orders=[]
        for entries in rotation.values():
            seq=[slot for _,slot in sorted(entries)]
            orders.append(tuple((seq[(i+1)%4]-seq[i])%4 for i in range(4)))
        if not all(o==(1,)*4 for o in orders):
            continue
        # Deterministically retain the same geometry for repeated generation.
        return xyz,mirror,direction,[t for t,c in arranged]
    return None


def generate_smooth(walk, spacing, warp=None, lift_width=3.1, lift_height=1.73):
    from math import pi
    layout=smooth_profile(walk)
    if not layout: return None
    at,mirror,sign,ts=layout
    points=[]; marks=defaultdict(list)
    for i,((enter,leave),t) in enumerate(zip(walk,ts)):
        length=(sign*(ts[(i+1)%len(ts)]-t))%(2*pi)
        flat=[at(t+sign*length*k/100,mirror) for k in range(101)]
        if warp is not None:
            flat=[warp(x,z) for x,z in flat]
        arc=[0.]
        for p,q in zip(flat,flat[1:]): arc.append(arc[-1]+dist(p,q))
        def lift(d):
            u=max(0.,1-d/lift_width)
            return u*u*(3-2*u)
        upper=leave[1]%2
        end_upper=walk[(i+1)%len(walk)][0][1]%2
        poly=[(x,lift_height*max(lift(s) if upper else 0.,lift(arc[-1]-s) if end_upper else 0.),z)
              for (x,z),s in zip(flat,arc)]
        marks[enter[0]].append(len(points))
        points.extend(sample(poly,spacing))
    visits=list(marks.values())
    return points,visits,geometry(points,visits)


def generate(pd, spacing=1.03):
    mate, walk = connect(pd)
    # Validate the planar rotation system before trying a smooth profile.
    planar(pd,mate,("c",0))
    try:
        smooth = generate_smooth(walk,spacing)
    except ValueError:
        smooth = None
    if smooth and smooth[2] >= 1.48:
        return smooth
    best = None
    last_error = None
    for root in (["c",i] for i in range(len(pd))):
        pos = planar(pd,mate,tuple(root))
        xs,zs = zip(*pos.values())
        # Retain a similar footprint to the authored simple knots.
        sx,sz = 20.0/max(1,max(xs)-min(xs)), 18.0/max(1,max(zs)-min(zs))
        cx,cz=(max(xs)+min(xs))/2,(max(zs)+min(zs))/2
        def fit(p): return (sx*(p[0]-cx),sz*(p[1]-cz))
        points=[]; markers=defaultdict(list)
        for enter, leave in walk:
            nxt=mate[leave]
            poly=curve([pos[("c",leave[0])],pos[("p",*leave)],pos[("p",*nxt)],pos[("c",nxt[0])]],
                       (leave[1]%2,nxt[1]%2),fit)
            markers[enter[0]].append(len(points))
            points.extend(sample(poly,spacing))
        visits=list(markers.values())
        if any(abs(points[a][1]-points[b][1])<1.60 for a,b in visits):
            last_error=ValueError("crossing lift is insufficient")
            continue
        try: gap=geometry(points,visits)
        except ValueError as e:
            last_error=e
            continue
        if best is None or gap>best[0]: best=(gap,points,visits)
    if best is None:
        raise ValueError(f"no safe planar scene found: {last_error}")
    gap,points,visits = best
    if gap < 1.48:
        raise ValueError(f"layout packs nonlocal rigid bodies too tightly ({gap:.3f} units)")
    return points,visits,gap
