"""Plan an oriented rope with bounded spacing, clearance and body count."""
from collections import defaultdict
import json
from math import atan2, cos, dist, hypot, sin, tau
import re

from geometry import generate, generate_smooth, geometry, lerp, sample, smooth_profile
from moves import embedding, MAX_ROUTED_CROSSINGS

EXTENDED_BODY_LIMIT = 480
EXTENDED_HALF_EXTENT = 32.0


def envelope(crossings):
    """Keep the original sampling and viewport budgets for existing sizes."""
    if crossings > 24:
        return 1280, 80.0
    if crossings > 15:
        return EXTENDED_BODY_LIMIT, EXTENDED_HALF_EXTENT
    if crossings > 10:
        return 320, 21.0
    return 146, 11.8


def bezier(a, b, c, d):
    return [lerp(lerp(lerp(a, b, t), lerp(b, c, t), t),
                 lerp(lerp(b, c, t), lerp(c, d, t), t), t)
            for t in (i / 64 for i in range(65))]


def parse_pd(raw):
    if not isinstance(raw, str) or len(raw) > 16384:
        raise ValueError("Supply PD text of at most 16384 characters.")
    raw = raw.strip()
    try:
        result = json.loads(raw)
    except RecursionError:
        raise ValueError("PD input is too deeply nested.") from None
    except ValueError:
        if not re.fullmatch(r"PD\[\s*X\[\s*\d+(?:\s*,\s*\d+){3}\s*\](?:\s*,\s*X\[\s*\d+(?:\s*,\s*\d+){3}\s*\])*\s*\]", raw):
            raise ValueError("Paste PD[X[...], ...] or a JSON array of crossings.")
        result = [[int(n) for n in re.findall(r"\d+", row)] for row in re.findall(r"X\[([^]]+)\]", raw)]
    embedding(result)
    return result


def verify_geometry(pd, points, visits):
    """Reconstruct the cyclic order and the strands' heights at every PD vertex."""
    n = len(points)
    adjacent = [dist(p, points[(i+1)%n]) for i,p in enumerate(points)]
    limit, extent = envelope(len(pd))
    if (n > limit or min(adjacent) < .85 or max(adjacent) > 1.19
            or max(max(abs(x), abs(z)) for x, _, z in points) > extent):
        raise ValueError("rigid body envelope")
    # visits are supplied in first encounter order, as in generate_smooth.
    _,walk=embedding(pd)
    crossing_ids=list(dict.fromkeys(enter[0] for enter,leave in walk))
    if len(visits)!=len(crossing_ids):
        raise ValueError("missing vertex")
    marks=dict(zip(crossing_ids,visits))
    slots=defaultdict(list)
    for enter,leave in walk:
        slots[enter[0]].append(enter[1])
    for c, pair in marks.items():
        rays=[]
        a,b=pair
        if (points[a][1]-points[b][1]) * (1 if slots[c][0]%2 else -1)<1.60:
            raise ValueError("over/under mismatch")
        for k,j in zip(pair,slots[c]):
            x,_,z=points[k]
            for delta,port in [(-1,j),(1,(j+2)%4)]:
                X,_,Z=points[(k+delta)%n]
                rays.append((atan2(Z-z,X-x),port))
        order=[port for _,port in sorted(rays)]
        if any((b-a)%4!=1 for a,b in zip(order,order[1:]+order[:1])):
            raise ValueError("PD rotation mismatch")
    gap=geometry(points,visits)
    if gap<1.48:
        raise ValueError("clearance")
    # Record the actual sample indices, not the first-encounter order.
    # Ports 0/2 are always underneath 1/3 in the submitted diagram.
    anchors = [list(marks[i][::-1] if slots[i][0] % 2 else marks[i]) for i in range(len(pd))]
    return points, gap, anchors


def annular_direction(walk):
    # Each crossing of the shadow is visited once per lap in the same order.
    n = len(walk) // 2
    if n % 2 == 0 or any(walk[i][0][0] != walk[i+n][0][0] for i in range(n)):
        raise ValueError("not a two-lap shadow")
    return 1 if (walk[n][0][1] - walk[0][0][1]) % 4 == 1 else -1


def annular_profile(core):
    """Make space on the two-lap spine for existing, isolated monogons."""
    n = len(core) // 2
    mirror = annular_direction(core)
    def raw(t, side):
        radius = 6.1 * n / tau + 2.2 * sin(n * t)
        return radius * cos(2*t), side * radius * sin(2*t)
    return raw, mirror, 1, [tau * i / len(core) for i in range(len(core))]


def curved_layout(pd,walk):
    """Render existing monogons on an analytic spine. Never edit or select the PD."""
    loops={a[0] for (a,_),(b,_) in zip(walk,walk[1:]+walk[:1]) if a[0]==b[0]}
    core=[v for v in walk if v[0][0] not in loops]
    annular = len(pd) > 15
    if not loops or len(loops) > 2 or (not annular and len(core) not in (6, 8)):
        raise ValueError("no smooth spine")
    profile = annular_profile(core) if annular else smooth_profile(core)
    if not profile:
        raise ValueError("unsupported spine")
    raw,mirror,direction,times=profile
    def at(t):
        x,z=raw(t,mirror)
        if len(core)==8:
            k=(1-2.4/hypot(x,z))*(.89 if len(loops)==2 else 1.)
            return x*k,z*k
        return x,z
    parts=[]
    for i,v in enumerate(core):
        k=walk.index(v)
        subwalk=[walk[(k+1)%len(walk)],walk[(k+2)%len(walk)]]
        if subwalk[0][0][0] in loops:
            if subwalk[0][0][0]!=subwalk[1][0][0] or walk[(k+3)%len(walk)]!=core[(i+1)%len(core)]:
                raise ValueError("nested or adjacent curls")
            parts.append(subwalk)
        else:
            parts.append([])
    ratios = (.5,) if annular else (.5, .36, .64)
    heights = (4.5,) if annular else (4.5, 5.3, 6.0)
    for ratio in ratios:
        for height in heights:
            legs=[]
            for i,((enter,leave),t) in enumerate(zip(core,times)):
                span=(direction*(times[(i+1)%len(times)]-t))%tau
                def flat(lo,hi):
                    return [at(t+direction*(lo+(hi-lo)*j/110)) for j in range(111)]
                if not parts[i]:
                    legs.append((enter,flat(0,span)))
                    continue
                mid=span*ratio
                width=min(.27,mid*.65,(span-mid)*.65)
                a,b=at(t+direction*(mid-width)),at(t+direction*(mid+width))
                cx,cz=lerp(a,b,.5)
                length=dist(a,b)
                if length<2.2: break
                ux,uz=(b[0]-a[0])/length,(b[1]-a[1])/length
                first,second=[u for u,_ in parts[i]]
                # The incoming first, departing second, departing first, incoming
                # second ports are cyclic for a left-hand curl in x,z coordinates.
                side=1 if (second[1]-first[1])%4==3 else -1
                vx,vz=-uz*side,ux*side
                # A monogon must face the clear side of its own arc.
                if (cx*vx + cz*vz) * (-1 if annular and i % 2 else 1) < 0:
                    break
                def point(x,y):return cx+ux*x+vx*y,cz+uz*x+vz*y
                hw=length/2
                cross=(0.,1.25)
                tip=(0.,height)
                pre=bezier((-hw,0),(-hw*.65,0),(-1.55,-.45),cross)
                loop=bezier(cross,(2.1,2.95),(3.4,height),tip)
                loop+=bezier(tip,(-3.4,height),(-2.1,2.95),cross)[1:]
                post=bezier(cross,(1.55,-.45),(hw*.65,0),(hw,0))
                legs.append((enter,flat(0,mid-width)+[point(*p) for p in pre[1:]]))
                legs.append((first,[point(*p) for p in loop]))
                legs.append((second,[point(*p) for p in post]+flat(mid+width,span)[1:]))
            if len(legs)!=len(walk):continue
            start=next(i for i,(enter,_) in enumerate(legs) if enter==walk[0][0])
            legs=legs[start:]+legs[:start]
            if [port for port,_ in legs]!=[enter for enter,_ in walk]: continue
            marks=defaultdict(list)
            points=[]
            for i,((c,j),flat) in enumerate(legs):
                ends=legs[(i+1)%len(legs)][0][1]%2
                ds=[0.]
                for a,b in zip(flat,flat[1:]):ds.append(ds[-1]+dist(a,b))
                def lift(d):
                    f=max(0.,1-d/4.5)
                    return f*f*(3-2*f)
                line=[(x,3.*max(lift(d) if j%2 else 0.,lift(ds[-1]-d) if ends else 0.),z)
                      for (x,z),d in zip(flat,ds)]
                marks[c].append(len(points))
                points.extend(sample(line,1.03))
            center=[(max(p[k] for p in points)+min(p[k] for p in points))/2 for k in (0,2)]
            points=[(x-center[0],y,z-center[1]) for x,y,z in points]
            try:return verify_geometry(pd,points,list(marks.values()))
            except ValueError:continue
    raise ValueError("No safe smooth layout for this PD.")


def annular_layout(pd, walk):
    """Compact a two-lap shadow while retaining every submitted port and height."""
    n = len(pd)
    # The two branches alternate inside/outside, meeting only at PD visits.
    direction = annular_direction(walk)
    radius = 4.9 * n / tau
    points = []
    marks = [[] for _ in range(n)]
    for i, ((_, port), _) in enumerate(walk):
        marks[i % n].append(len(points))
        first = port % 2
        last = walk[(i + 1) % len(walk)][0][1] % 2
        amplitude = 1.65 if i % 2 == 0 else -1.65
        curve = []
        for k in range(49):
            u = k / 48
            angle = tau * (i % n + u) / n
            r = radius + amplitude * sin(tau * u / 2)
            h = 2.5 * (first + (last - first) * u * u * (3 - 2 * u))
            curve.append((r * cos(angle), h, direction * r * sin(angle)))
        points.extend(sample(curve, 1.025))
    return verify_geometry(pd, points, marks)


def perimeter_layout(pd, partners, walk, *, stretch, pressure, bow):
    """Try a compact drawing when a long face surrounds a small interior."""
    # Follow the actual rotation system, including both sides of each bigon.
    faces, seen = [], set()
    for start in partners:
        if start in seen:
            continue
        face, port = [], start
        while port not in seen:
            face.append(port)
            seen.add(port)
            v, j = partners[port]
            port = (v, (j + 1) % 4)
        faces.append(face)
    outer = max(faces, key=len)
    boundary = [v for v, _ in outer]
    if len(boundary) < .65 * len(pd) or len(set(boundary)) != len(boundary):
        raise ValueError("no long simple perimeter")
    neighbors = [[partners[v, j][0] for j in range(4)] for v in range(len(pd))]
    if any(v in adjacent for v, adjacent in enumerate(neighbors)):
        raise ValueError("a monogon needs a separate route")
    inner = sorted(set(range(len(pd))) - set(boundary))
    inner_set = set(inner)
    # Reserve extra room for the arcs connecting the boundary to the interior.
    lengths = []
    for i, v in enumerate(boundary):
        w = boundary[(i + 1) % len(boundary)]
        touches_inner = inner_set.intersection(neighbors[v] + neighbors[w])
        lengths.append(5.0 * (stretch if touches_inner else 1))
    radius = sum(lengths) / tau
    pos = [(0.0, 0.0)] * len(pd)
    angle = 0.0
    for v, length in zip(boundary, lengths):
        pos[v] = radius * cos(angle), radius * sin(angle)
        angle += length / radius
    # Deterministic relaxation. Pull vertices of long internal faces inward
    # so that neighboring arcs have room to separate. This is a proposal,
    # never a substitute for validating the final sampled chain.
    wide = {v for face in faces if len(face) > 6 for v, _ in face}
    for _ in range(30):
        for v in inner:
            x = sum(pos[w][0] for w in neighbors[v]) / 4
            z = sum(pos[w][1] for w in neighbors[v]) / 4
            scale = 1 - pressure / max(hypot(x, z), 2 * pressure) if v in wide else 1
            pos[v] = x * scale, z * scale
    bigons = {p for face in faces if len(face) == 2 for p in face}
    outside = set(outer)
    reverse = {partners[p] for p in outside}
    points, marks = [], defaultdict(list)
    for k, ((v, j), port) in enumerate(walk):
        (w, next_port), _ = walk[(k + 1) % len(walk)]
        x, z = pos[v]
        dx, dz = pos[w][0] - x, pos[w][1] - z
        length = hypot(dx, dz)
        if length < 2.2:
            raise ValueError("perimeter vertices too close")
        offset = 0.0
        if neighbors[v].count(w) > 1:
            offset = 1.55 if port in bigons else -1.55
        elif port in outside or port in reverse:
            offset = -bow if port in outside else bow
        curve = []
        for a in range(49):
            t = a / 48
            h = 2.5 * (j % 2 + (next_port % 2 - j % 2) * t * t * (3 - 2*t))
            b = offset * sin(tau * t / 2) / length
            curve.append((x + dx*t - dz*b, h, z + dz*t + dx*b))
        marks[v].append(len(points))
        points.extend(sample(curve, 1.025))
    return verify_geometry(pd, points, list(marks.values()))


def routed_layout(original, order=None):
    """Route each *actual* arc through Spherogram's compact planar embedding.
    Keep PD vertices pinned, round the bends, then sample by 3-D arclength."""
    from spherogram.links.orthogonal import OrthogonalLinkDiagram, Strand, basic_topological_numbering
    from moves import read_link
    if order is None:
        order = list(range(len(original)))
    pd = [original[i] for i in order]
    if not 1 <= len(pd) <= MAX_ROUTED_CROSSINGS:
        raise ValueError("outside sandbox routing budget")
    # read_link verifies the signed planar Gauss walk before canonicalizing.
    # Label numbering/row ordering are not part of the represented diagram.
    link = read_link(pd)
    normalized = list(map(list, link.PD_code()))
    if normalized != pd:
        pd = normalized
        link = read_link(pd)
    class OrderedDiagram(OrthogonalLinkDiagram):
        def bend(self):
            def choose(face,other):
                common = face.edges.keys() & other.edges.keys()
                if common:
                    e=min(common,key=lambda v:(v.crossing.label,v.strand_index))
                    return face.edges[e],other.edges[e]
            for f in self:
                f.edge_of_intersection = lambda other,face=f: choose(face,other)
            super().bend()
    ortho = OrderedDiagram(link)
    from spherogram.links.orthogonal import OrthogonalRep, OrthogonalFace
    import random
    # Spherogram uses object hashes to pick the first side of a face and
    # random choices to compact bends. Stabilize those presentation choices.
    vertices = dict.fromkeys(e.crossing for e in ortho.link.link_components[0])
    vertex_order = {vertex: i for i, vertex in enumerate(vertices)}
    class OrderedRep(OrthogonalRep):
        def _build_faces(self):
            self.faces = []
            sides = {(e,v) for e in self.edges for v in (e.head,e.tail)}
            while sides:
                first = min(sides, key=lambda pair:(vertex_order[pair[0].tail],
                            vertex_order[pair[0].head],vertex_order[pair[1]]))
                face = OrthogonalFace(self,first)
                sides.difference_update(face)
                self.faces.append(face)
    state = random.getstate()
    try:
        random.seed(repr(pd))
        pairs = [[(e.crossing,e.opposite().crossing) for e in ortho.edges
                  if ortho.orientations[e]==direction] for direction in ("right","up")]
        rep = OrderedRep(*pairs)
    finally:
        random.setstate(state)
    def coordinates(direction):
        dag = rep.DAG_from_direction(direction)
        ranks = basic_topological_numbering(dag)
        return {v:ranks[dag.vertex_to_chain[v]] for v in rep.vertices}
    x = coordinates("vertical")
    z = coordinates("horizontal")
    route = ortho.link.link_components[0]
    i = next(k for k, e in enumerate(route) if e.crossing.label == 0 and e.strand_index == 0)
    route = route[i:] + route[:i]
    legs = []
    for e in route + route[:1]:
        v = e.crossing
        if legs: legs[-1][1].append((x[v], z[v]))
        if not isinstance(v, Strand):
            legs.append(((v.label,e.strand_index),[(x[v],z[v])]))
    legs.pop()
    if [p for p,line in legs] != [a for a,b in embedding(pd)[1]]:
        raise ValueError("route order mismatch")
    # Put the route back in the input's directed order, starting at row 0,
    # port 0. Spherogram can reverse the component or rotate a row by two.
    # Match row identity and strand, then verify all four ports geometrically.
    expected = [a for a, _ in embedding(original)[1]]
    ids = [(order[c], j % 2) for (c, j), _ in legs]
    start = ids.index((0, 0))
    target = [(c, j % 2) for c, j in expected]
    for direction in (1, -1):
        indices = [(start + direction * k) % len(legs) for k in range(len(legs))]
        if [ids[k] for k in indices] == target:
            legs = [(port, legs[k][1] if direction == 1 else legs[k-1][1][::-1])
                    for port, k in zip(expected, indices)]
            break
    else:
        raise ValueError("input crossing walk mismatch")
    pd = original
    lines = []
    for port,line in legs:
        flat = [line[0]]
        for a,b,c in zip(line,line[1:],line[2:]):
            left = lerp(b,a,min(.48,.86/dist(a,b)))
            right = lerp(b,c,min(.48,.86/dist(c,b)))
            flat.extend(lerp(lerp(left,b,s/14),lerp(b,right,s/14),s/14) for s in range(15))
        flat.append(line[-1])
        lengths = [0.]
        for a,b in zip(flat,flat[1:]): lengths.append(lengths[-1]+dist(a,b))
        lines.append((port,flat,lengths))
    total = sum(d[-1] for _,_,d in lines)
    size = max(max(x.values()),max(z.values()))
    if len(pd) > 10:
        # Leave room for vertical ramps. Try tighter grids only if necessary.
        limit, extent = envelope(len(pd))
        scale = min(2 * extent / size, (limit - 10) / total, 3.05)
    else:
        scale = min(23./size,134./total,5.2)
    reason = 'routing budget'
    for factor in (1.,.96,.93,.89,.85):
        step = scale*factor
        if step<2.8: break
        points = []
        marks = defaultdict(list)
        for k,((c,j),flat,ds) in enumerate(lines):
            marks[c].append(len(points))
            over = legs[(k+1)%len(legs)][0][1]%2
            curve = []
            for idx,(a,b) in enumerate(zip(flat,flat[1:])):
                count=max(1,round(15*dist(a,b)))
                for l in range(count):
                    u,v=lerp(a,b,l/count)
                    f = (ds[idx]+(ds[idx+1]-ds[idx])*l/count)/ds[-1]
                    curve.append((u*step,2.5*(j%2+(over-j%2)*f*f*(3-2*f)),v*step))
            curve.append((flat[-1][0]*step,2.5*over,flat[-1][1]*step))
            points.extend(sample(curve,1.025))
        center=[(max(p[k] for p in points)+min(p[k] for p in points))/2 for k in (0,2)]
        points=[(x0-center[0],y,z0-center[1]) for x0,y,z0 in points]
        try:
            if len(pd) > 10 and max(z.values()) > max(x.values()):
                # A quarter turn preserves the rotation system and fits a wide viewport.
                points = [(-v, h, u) for u, h, v in points]
            return verify_geometry(pd,points,list(marks.values()))
        except ValueError as e:
            reason=str(e)
    raise ValueError(reason)


def safe_layout(pd):
    if pd == []:
        # This sandbox has exactly one component. An empty crossing list
        # represents one round unknot, sampled without duplicating the seam.
        circle = [(8 * cos(tau * i / 48), 0.0, 8 * sin(tau * i / 48)) for i in range(48)]
        return verify_geometry(pd, circle, [])
    if len(pd) > MAX_ROUTED_CROSSINGS:
        raise ValueError(f"This sandbox supports up to {MAX_ROUTED_CROSSINGS} crossings within the current physics budget.")
    partners, walk = embedding(pd)
    if len(pd) > 15 and len(pd) % 2:
        try:
            return annular_layout(pd, walk)
        except ValueError:
            pass  # Fall back to the fully general orthogonal route.
    curls = any(a[0] == b[0] for (a, _), (b, _) in zip(walk, walk[1:] + walk[:1]))
    if curls and (2 < len(pd) < 5 or len(pd) > 15):
        try:
            return curved_layout(pd, walk)
        except ValueError:
            pass
    if len(pd) > 24 and not curls:
        for stretch, pressure, bow in ((2.8, 12., 4.), (2.35, 7., 1.6)):
            try:
                return perimeter_layout(pd, partners, walk, stretch=stretch, pressure=pressure, bow=bow)
            except ValueError:
                pass
    if len(pd) >= 5 or (curls and len(pd) > 1):
        # Spherogram may choose a different valid orthogonal embedding when
        # crossing records are reordered. Try a small set of equivalent orders;
        # never simplify the diagram or change its crossings to make it fit.
        shift = len(pd) // 2
        ids = list(range(len(pd)))
        rotated = ids[shift:] + ids[:shift]
        orders = (ids, ids[::-1], rotated, rotated[::-1])
        error = None
        for order in orders:
            try:
                return routed_layout(pd, order)
            except (ValueError, AssertionError, IndexError, KeyError, ZeroDivisionError) as failure:
                error = failure
        raise ValueError(
            f"Valid PD ({len(pd)} crossings), but no layout fits the current rope clearance/size. "
            "Current knot kept; try another diagram."
        ) from error
    if len(pd)==4:
        try:
            def radial(x,z):
                radius=hypot(x,z)
                scale=.72*(radius-1.4)/radius
                return x*scale,z*scale
            result=generate_smooth(walk,1.03,radial,4.,2.6)
            if result and result[2]>=1.48:
                return verify_geometry(pd,result[0],result[1])
        except ValueError:
            pass
    # The four-crossing lemniscate projection is shared by several signed
    # diagrams. generate_smooth matches the exact crossing rotation and lifts
    # the over strand according to this input, not the knot's name.
    if len(pd) in (1, 3, 4):
        for scale, width, height in ((1.,3.1,1.9),(1.12,2.3,2.2),(.96,2.3,2.2),(1.16,2.,2.4)):
            try:
                result = generate_smooth(walk,1.03,lambda x,z:(scale*x,scale*z),width,height)
                if result and result[2] >= 1.48:
                    points, _, gap = result
                    if max(max(abs(x),abs(z)) for x,_,z in points) <= 12 and len(points) <= 146:
                        return verify_geometry(pd,points,result[1])
            except ValueError:
                pass
    try:
        points, visits, gap = generate(pd)
        if len(points) > 146:
            raise ValueError("too many rigid bodies")
        return verify_geometry(pd,points,visits)
    except ValueError as error:
        raise ValueError(f"No safe 3D layout for this diagram ({len(pd)} crossings).") from error
