"""Build Arcforge Petch from Chakra Petch.

Usage: python3 build.py SRC_DIR OUT_DIR
SRC_DIR holds the Chakra Petch TTFs from
https://github.com/google/fonts/tree/main/ofl/chakrapetch. Needs fontTools and brotli.
Each 45-degree corner between a straight horizontal and a straight vertical edge is
made 57.1 degrees (the F bar ends of the Arc Forge logo). The cut keeps its width and
gets longer; if that would leave a straight side shorter than 20 units, the cut keeps
its height and gets narrower instead. Hinting is removed, because the points move.
"""
import math,glob,os,sys
SRC,OUT=sys.argv[1],sys.argv[2]
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
ANG=57.1;T=math.tan(math.radians(ANG))
OLD,NEW='Chakra Petch','Arcforge Petch'
stats={}
def recut_glyph(gl,glyf,sk):
    c,ends,fl=gl.getCoordinates(glyf);pts=[(x-y*sk,y) for x,y in c];start=0;n_changed=0
    for e in ends:
        idx=list(range(start,e+1));n=len(idx);new={}
        for k in range(n):
            i,j=idx[k],idx[(k+1)%n];ip,jn=idx[(k-1)%n],idx[(k+2)%n]
            if not all(fl[q]&1 for q in (i,j,ip,jn)): continue
            (x1,y1),(x2,y2)=pts[i],pts[j];dx,dy=x2-x1,y2-y1
            if abs(dx)<4 or abs(dy)<4 or not (0.8<abs(dx)/abs(dy)<1.25): continue
            hor=lambda a,b:abs(pts[a][1]-pts[b][1])<=1
            ver=lambda a,b:abs(pts[a][0]-pts[b][0])<=2
            if hor(ip,i) and ver(j,jn): hpt,vpt,vnext=i,j,jn
            elif hor(j,jn) and ver(ip,i): hpt,vpt,vnext=j,i,ip
            else: continue
            (hx,hy),(vx,vy)=pts[hpt],pts[vpt]
            ny=hy+math.copysign(abs(hx-vx)*T,vy-hy)
            # keep the long cut only if the vertical edge stays at least 20 units long
            ey=pts[vnext][1]
            if (ny-ey)*(vy-ey)>0 and abs(ny-ey)>=20: new[vpt]=(vx,ny)
            else: new[hpt]=(vx+math.copysign(abs(hy-vy)/T,hx-vx),hy)
        for q,p in new.items(): pts[q]=p;n_changed+=1
        start=e+1
    gl.coordinates=GlyphCoordinates([(round(x+y*sk),round(y)) for x,y in pts])
    return n_changed
for src in sorted(glob.glob(os.path.join(SRC,'*.ttf'))):
    f=TTFont(src);glyf=f['glyf'];sk=math.tan(math.radians(-f['post'].italicAngle))
    tot=0
    for name in f.getGlyphOrder():
        gl=glyf[name]
        if gl.numberOfContours>0:
            tot+=recut_glyph(gl,glyf,sk)
            if hasattr(gl,'program'):
                from fontTools.ttLib.tables import ttProgram
                p=ttProgram.Program();p.fromBytecode(b'');gl.program=p
    for t in ('fpgm','prep','cvt ','hdmx','LTSH','VDMX'):
        if t in f: del f[t]
    if 'gasp' in f: f['gasp'].gaspRange={0xFFFF:0x000F}
    for r in f['name'].names:
        s=r.toUnicode()
        if r.nameID==0: s=s.rstrip('.')+'. Modified 2026 by Arc Forge: corners re-cut to 57 degrees.'
        s=s.replace(OLD,NEW).replace('ChakraPetch','ArcforgePetch')
        r.string=s
    base=os.path.basename(src).replace('ChakraPetch','ArcforgePetch')
    f.save(OUT+'/'+base)
    f.flavor='woff2';f.save(OUT+'/'+base.replace('.ttf','.woff2'))
    print(base,'points moved',tot)
