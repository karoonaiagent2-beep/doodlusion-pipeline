import numpy as np, subprocess, sys, math, pickle, json, os, argparse
from PIL import Image, ImageDraw, ImageFilter
from functools import lru_cache
W,H,FPS=720,1280,30
ap=argparse.ArgumentParser(); ap.add_argument('--spec',required=True); ap.add_argument('--out',required=True)
ap.add_argument('--assets',default=os.environ.get('DOODLE_ASSETS',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','assets')))
ARGS=ap.parse_args(); SPEC=json.load(open(ARGS.spec)); RP=dict(SPEC.get('render',{}))
for k in ('seed','illusion_type'):
    if k in SPEC and k not in RP: RP[k]=SPEC[k]
SEED=int(RP.get('seed',21)); KIND=RP.get('illusion_type','tubes'); DUR=float(SPEC.get('duration_sec',60))
AS=ARGS.assets; out=ARGS.out; rng=np.random.default_rng(SEED)
def lowfreq(h,w,scale,amp,r=rng):
    n=r.normal(0,1,(h//scale+2,w//scale+2)).astype(np.float32)
    im=Image.fromarray(((n-n.min())/(n.max()-n.min())*255).astype(np.uint8)).resize((w,h),Image.BICUBIC)
    return (np.asarray(im,np.float32)/255-0.5)*amp
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
tab=np.full((H,W,3),[58,58,62],np.float32)+lowfreq(H,W,40,10)[...,None]+rng.normal(0,3,(H,W,1))  # dark desk like user's
PW,PH=600,860; px0=(W-PW)//2; py0=(H-PH)//2+10
paper=np.full((PH,PW,3),[247,246,242],np.float32)+lowfreq(PH,PW,30,8)[...,None]+rng.normal(0,2.2,(PH,PW,1))
sh=Image.new('L',(W,H),0); ImageDraw.Draw(sh).rectangle([px0+4,py0+8,px0+PW+10,py0+PH+14],fill=140)
sh=np.asarray(sh.filter(ImageFilter.GaussianBlur(12)),np.float32)/255
tab*=(1-0.5*sh)[...,None]
frame0=tab.copy(); frame0[py0:py0+PH,px0:px0+PW]=paper
light=np.clip(1.05-0.22*((xx/W-0.35)**2+(yy/H-0.3)**2)**0.5,0.78,1.05)[...,None]
STOP0=str(RP.get('style','stopmotion'))=='stopmotion'
S=int(RP.get('ss',3 if STOP0 else 2))      # supersampling of the paper; 3 keeps the close-up sharp at 1080p
OW=int(RP.get('out_w',1080)) if STOP0 else W; OH=OW*16//9 if STOP0 else H; OS=OW/W   # output size (stop-motion renders 1080x1920)
grain=np.clip(0.62+0.38*(0.5+lowfreq(PH*S,PW*S,1,1.2)+rng.normal(0,0.18,(PH*S,PW*S))),0.25,1.0)
grain=np.asarray(Image.fromarray((grain*255).astype(np.uint8)).resize((PW,PH),Image.BILINEAR),np.float32)/255
m=26
def ins(p): return m<=p[0]<=PW-m and m<=p[1]<=PH-m
# stroke rasteriser with pressure
def stroke(dr,pts,w,val=255,taper=True):
    n=len(pts)
    if n<2: return
    ph=rng.uniform(0,6.28)
    for i in range(n-1):
        t=i/(n-1)
        p=1.0
        if taper: p=min(1,0.45+t*6)*min(1,0.35+(1-t)*5)
        p*=0.85+0.15*math.sin(t*9+ph)
        ww=max(1,int(round(w*p*S)))
        a=(pts[i][0]*S,pts[i][1]*S); b=(pts[i+1][0]*S,pts[i+1][1]*S)
        dr.line([a,b],fill=int(val*(0.8+0.2*p)),width=ww)
        r=ww/2; dr.ellipse([b[0]-r,b[1]-r,b[0]+r,b[1]+r],fill=int(val*(0.8+0.2*p)))
ink=Image.new('L',(PW*S,PH*S),0); idr=ImageDraw.Draw(ink)
F=np.zeros((PH*S,PW*S),np.float32)
def _tile(path):
    t=np.asarray(Image.open(path).convert('L'),np.float32); d=np.clip((207-t)/207,0,1); d=d/d.mean()*0.74
    ti=Image.fromarray(np.clip(d*255,0,255).astype(np.uint8)); return ti.resize((int(ti.width*0.64),int(ti.height*0.64)),Image.LANCZOS)
def mktex(paths,seed):
    r=np.random.default_rng(seed); tiles=[_tile(p) for p in paths]
    acc=np.zeros((PH*S+200,PW*S+200),np.float32); wt=np.zeros_like(acc)
    step=55
    for y in range(-40,PH*S+40,step):
        for x in range(-40,PW*S+40,step):
            t=tiles[r.integers(len(tiles))].rotate(r.uniform(-12,12),resample=Image.BICUBIC,expand=False)
            a=np.asarray(t,np.float32)/255; h,w=a.shape
            win=np.outer(np.hanning(h),np.hanning(w)).astype(np.float32)
            # avoid rotated corners (zeros)
            ok=np.asarray(t.point(lambda v:255).rotate(0),np.float32)>0
            yy0=int(y+r.integers(-15,15))+100; xx0=int(x+r.integers(-15,15))+100
            if yy0<0 or xx0<0 or yy0+h>acc.shape[0] or xx0+w>acc.shape[1]: continue
            acc[yy0:yy0+h,xx0:xx0+w]+=a*win; wt[yy0:yy0+h,xx0:xx0+w]+=win
    out=acc/np.maximum(wt,1e-3)
    return np.clip(out[100:100+PH*S,100:100+PW*S],0,0.97)
TEXA=mktex([AS+'/tex/sq1.png',AS+'/tex/sq2.png'],SEED*7+1); TEXB=mktex([AS+'/tex/sq2.png',AS+'/tex/sq1.png'],SEED*7+2)
LG=np.clip(TEXA/TEXA.mean(),0.3,1.6)
QQ=(np.arange(PW*S)[None,:]+np.arange(PH*S)[:,None]).astype(np.float32)
UU=(np.arange(PW*S)[None,:]-np.arange(PH*S)[:,None]).astype(np.float32)
SM=np.zeros((PH,PW),np.float32)
inside_mask=Image.new('L',(PW*S,PH*S),0); ImageDraw.Draw(inside_mask).rectangle([m*S,m*S,(PW-m)*S,(PH-m)*S],fill=255)
# hand
HANDS=pickle.load(open(AS+'/hand2/hand2.pkl','rb'))
HANDS=[h for h in HANDS if Image.open(AS+'/hand2/'+h[0]).size[0]>=300]
@lru_cache(maxsize=64)
def load(j):
    im=Image.open(AS+'/hand2/'+HANDS[j][0]).convert('RGBA')
    a=np.asarray(im).astype(np.int16); r,g,b,al=a[...,0],a[...,1],a[...,2],a[...,3]
    blue=(b>r+40)&(al>128); tx,ty=HANDS[j][1]
    ys,xs=np.nonzero(blue)
    if len(xs)>30:
        d=(xs-tx)**2+(ys-ty)**2; k=np.argsort(d)[:25]; ex,ey=xs[k].mean(),ys[k].mean()
        L=math.hypot(tx-ex,ty-ey)
        if L>4:
            ux,uy=(tx-ex)/L,(ty-ey)/L; nx,ny=-uy,ux; w0=6.5
            cone=Image.new('RGBA',im.size,(0,0,0,0)); cd=ImageDraw.Draw(cone)
            ex2,ey2=ex-ux*3,ey-uy*3
            cd.polygon([(ex2+nx*w0,ey2+ny*w0),(tx,ty),(ex2-nx*w0,ey2-ny*w0)],fill=(226,196,158,255))
            cd.polygon([(ex2+nx*w0,ey2+ny*w0),(tx,ty),(ex2,ey2)],fill=(206,172,132,255))
            gx,gy=tx-ux*L*0.33,ty-uy*L*0.33; wg=w0*0.33
            cd.polygon([(gx+nx*wg,gy+ny*wg),(tx+ux*1.5,ty+uy*1.5),(gx-nx*wg,gy-ny*wg)],fill=(52,52,58,255))
            cone=cone.filter(ImageFilter.GaussianBlur(0.7))
            cone.alpha_composite(im); im=cone
    sh=im.split()[3].filter(ImageFilter.GaussianBlur(9)); return im,sh
TP=np.array([h[2] for h in HANDS])
TPX0,TPX1,TPY0,TPY1=85,515,545,815
CUR=[len(HANDS)//2]
def pick(tx,ty):
    ox=TPX0+(tx-px0)/PW*(TPX1-TPX0); oy=TPY0+(ty-py0)/PH*(TPY1-TPY0)
    n=len(HANDS); best=None
    for dj in (-2,-1,1,2):
        k=min(max(CUR[0]+dj,0),n-1); dd=(TP[k,0]-ox)**2+(TP[k,1]-oy)**2
        if best is None or dd<best[0]: best=(dd,k)
    if best[0]>45**2:
        d=(TP[:,0]-ox)**2+(TP[:,1]-oy)**2; best=(0,int(np.argmin(d)))
    CUR[0]=best[1]; return best[1]
KS=0.035
def fwd(x,y): return (W/2+(x-W/2)*(1-KS*(1-y/H)), y)
def _coeffs(src,dst):
    A=[];B=[]
    for (x,y),(u,v) in zip(dst,src):
        A.append([x,y,1,0,0,0,-u*x,-u*y]); B.append(u)
        A.append([0,0,0,x,y,1,-v*x,-v*y]); B.append(v)
    return np.linalg.solve(np.array(A,float),np.array(B,float)).tolist()
_src=[(0,0),(W,0),(W,H),(0,H)]; PCO=_coeffs(_src,[fwd(*p) for p in _src])
ART_ONLY=bool(os.environ.get('ART_ONLY'))   # pipeline/image_guard.py: only the finished line art, no video
proc=None if ART_ONLY else subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{OW}x{OH}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','medium','-crf',str(RP.get('raw_crf',14)),'-pix_fmt','yuv420p','-movflags','+faststart',out],stdin=subprocess.PIPE)
grains=[rng.normal(0,2.6,(H,W,1)).astype(np.float32) for _ in range(4)]
fno=[0]; GR=np.array([52,52,58],np.float32)
STYLE=str(RP.get('style','stopmotion')); STOP=STYLE=='stopmotion'
HOLDN=int(RP.get('hold_frames',2)); LAST=[None]; ZOOM=[float(RP.get('zoom',1.32)) if STOP else 1.0]; SMOOTH=[False]; JIT=[0.0,0.0,0.0]
def emit(extra,tip,extraF=None):
    i=fno[0]; fno[0]+=1
    if STOP:
        tip=None
        if LAST[0] is not None and i%HOLDN!=0 and not SMOOTH[0]:
            proc.stdin.write(LAST[0]); return
    lay=ink if extra is None else Image.fromarray(np.maximum(np.asarray(ink),np.asarray(extra)))
    il=np.asarray(lay,np.float32)/255*0.96
    Fc=F if extraF is None else 1-(1-F)*(1-extraF)
    il=np.asarray(Image.fromarray((il*255).astype(np.uint8)).resize((PW,PH),Image.LANCZOS),np.float32)/255
    Fc=np.asarray(Image.fromarray((np.clip(Fc,0,1)*255).astype(np.uint8)).resize((PW,PH),Image.BILINEAR),np.float32)/255
    ag=np.clip(Fc+SM,0,0.95)[...,None]; am=np.clip(il,0,1)[...,None]
    f=frame0.copy(); reg=f[py0:py0+PH,px0:px0+PW]; reg[:]=reg*(1-ag)+GR*ag; reg[:]=reg*(1-am)+np.array([12,12,16],np.float32)*am
    img=Image.fromarray(np.clip(f,0,255).astype(np.uint8))
    img=img.transform((W,H),Image.PERSPECTIVE,PCO,Image.BILINEAR)
    if tip:
        tx,ty=fwd(px0+tip[0],py0+tip[1]); j=pick(px0+tip[0],py0+tip[1]); him,hsh=load(j); htx,hty=HANDS[j][1]
        ox,oy=int(round(tx-htx)),int(round(ty-hty))
        s_=Image.new('L',(W,H),0); s_.paste(hsh,(ox+18,oy+26)); s_=np.asarray(s_,np.float32)/255
        img=Image.fromarray(np.clip(np.asarray(img,np.float32)*(1-0.42*s_[...,None]),0,255).astype(np.uint8))
        img.paste(him,(ox,oy),him)
    fr_=np.asarray(img,np.float32)*light+grains[i%4]
    img=Image.fromarray(np.clip(fr_,0,255).astype(np.uint8))
    if STOP:
        z=ZOOM[0]
        if abs(z-1)>0.001:
            cx,cy=W/2,py0+PH/2; w2,h2=W/z/2,H/z/2
            img=img.transform((W,H),Image.EXTENT,(cx-w2,cy-h2,cx+w2,cy+h2),Image.BICUBIC,fillcolor=(47,47,51))
        if not SMOOTH[0]: JIT[:]=[rng.normal(0,0.12),rng.normal(0,1.0),rng.normal(0,1.0)]
        img=img.rotate(JIT[0],resample=Image.BILINEAR,translate=(JIT[1],JIT[2]),fillcolor=(50,50,54))
        if not SMOOTH[0]:
            fl=1+rng.normal(0,0.012); img=Image.fromarray(np.clip(np.asarray(img,np.float32)*fl,0,255).astype(np.uint8))
        b_=img.tobytes(); LAST[0]=b_; proc.stdin.write(b_); return
    img=img.rotate(0.2*math.sin(i/45),resample=Image.BILINEAR,translate=(1.8*math.sin(i/37),1.8*math.cos(i/53)),fillcolor=(50,50,54))
    proc.stdin.write(img.tobytes())
def animate_stroke(pts,nf,w,val=235):
    if len(pts)<2: return
    for f in range(1,nf+1):
        k=max(2,int(len(pts)*f/nf)); tmp=Image.new('L',ink.size,0); stroke(ImageDraw.Draw(tmp),pts[:k],w,val); emit(tmp,pts[k-1])
    stroke(idr,pts,w,val)


# ======================= patterns =======================
# each returns (strokes, D, regions)
#   strokes: list of (pts, width)   in paper px, drawn in order with the marker
#   D: tone map (PH*S, PW*S) 0..0.95  (pencil darkness before texture)
#   regions: list of bool masks (PH*S,PW*S) shaded in order; each hatched with a zigzag that follows the tip
XS=((np.arange(PW*S)+0.5)/S).astype(np.float32)[None,:]
YS_=((np.arange(PH*S)+0.5)/S).astype(np.float32)[:,None]
INSIDE=np.zeros((PH*S,PW*S),bool); INSIDE[m*S:(PH-m)*S,m*S:(PW-m)*S]=True
def tremor(pts,amp=0.35):
    n=len(pts); ph=rng.uniform(0,6.28,4); o=[]
    for i,(x,y) in enumerate(pts):
        t=i/max(1,n-1); o.append((x+amp*math.sin(t*31+ph[0]), y+amp*math.sin(t*29+ph[2])))
    return o
def clip_runs(pts):
    """split a polyline into the runs that stay inside the drawing area"""
    runs=[]; cur=[]
    for p in pts:
        if ins(p): cur.append(p)
        else:
            if len(cur)>1: runs.append(cur)
            cur=[]
    if len(cur)>1: runs.append(cur)
    return runs
def lamb(nx,ny,nz):
    l=np.array([-0.55,-0.65,0.75]); l=l/np.linalg.norm(l)
    return np.clip(nx*l[0]+ny*l[1]+nz*l[2],0,1)
def bands(D,n=8):
    rows=np.linspace(m*S,(PH-m)*S,n+1).astype(int); regs=[]
    for i in range(n):
        r=np.zeros_like(INSIDE); r[rows[i]:rows[i+1]]=True; regs.append(r&(D>0.02))
    return regs
MW=float(RP.get('marker',4.3))

def pat_tubes(P):
    NT=int(P.get('tubes',7)); LAM=float(P.get('wavelength',330)); AMP=float(P.get('amplitude',34)); RIB=float(P.get('rib',40))
    ph0=rng.uniform(0,6.28)
    base=np.linspace(m-10,PW-m+10,NT+1)+np.r_[0,rng.normal(0,6,NT-1),0]
    def amp(y): return AMP*(0.75+0.5*math.exp(-((y-PH*0.5)/260)**2))
    def cx_(i,y): return base[i]+amp(y)*math.sin(2*math.pi*y/LAM+ph0)
    YY=np.arange(PH*S)/S
    CX=np.array([[cx_(i,y) for y in YY] for i in range(NT+1)],np.float32)*S
    XX=np.arange(PW*S)[None,:].astype(np.float32)
    TI=np.full((PH*S,PW*S),-1,np.int16); TT=np.zeros((PH*S,PW*S),np.float32)
    for i in range(NT):
        a=CX[i][:,None]; b=CX[i+1][:,None]; sel=(XX>=a)&(XX<b)
        TI[sel]=i; TT=np.where(sel,(XX-a)/np.maximum(b-a,1),TT)
    off=np.where(TI%2==0,0,RIB/2).astype(np.float32)
    bw=0.30*np.take_along_axis(np.diff(CX,axis=0).T,np.clip(TI,0,NT-1).astype(np.int64),1)/S
    ss=np.mod(YS_-off-bw*np.sin(np.pi*TT),RIB)
    edge=np.abs(2*TT-1)**1.7; side=np.clip(TT-0.35,0,1)*0.55
    rib=0.55*np.exp(-ss/9.0)+0.25*np.clip((ss-RIB*0.6)/(RIB*0.4),0,1)
    D=np.clip(0.05+0.55*edge+side+rib*(0.6+0.4*edge),0,0.92)
    D=np.where(INSIDE,np.where(TI>=0,D,0.88),0).astype(np.float32)
    TI=np.where(INSIDE&(TI<0),np.where(XX<PW*S/2,0,NT-1),TI)
    st=[]
    for i in range(NT+1):
        pts=[(cx_(i,y),y) for y in np.arange(m,PH-m,3)]
        for r_ in clip_runs(pts): st.append((tremor(r_ if i%2==0 else r_[::-1],0.3),MW))
    for i in range(NT):
        y=m+(0 if i%2==0 else RIB/2)+RIB*0.5
        while y<PH-m-4:
            a=cx_(i,y); b=cx_(i+1,y); bw_=0.30*(b-a)
            pts=[(a+(b-a)*t, y+bw_*math.sin(math.pi*t)) for t in np.linspace(0,1,24)]
            for r_ in clip_runs(pts): st.append((tremor(r_,0.25),MW*0.75))
            y+=RIB
    regs=[(TI==i)&INSIDE for i in range(NT)]
    return st,D,regs,'vertical'

def pat_bulge(P):
    cell=float(P.get('cell',48)); Rb=float(P.get('radius',rng.uniform(190,235))); g=float(P.get('gamma',0.55))
    cx=PW/2+rng.uniform(-1,1)*max(0,PW/2-m-Rb-6); cy=PH/2+rng.uniform(-1,1)*max(0,PH/2-m-Rb-60)
    x0=m+rng.uniform(0,cell); y0=m+rng.uniform(0,cell)
    def fwd_(x,y):
        dx,dy=x-cx,y-cy; r=math.hypot(dx,dy)
        if r<1e-6 or r>=Rb: return (x,y)
        k=Rb*math.sin(math.pi/2*r/Rb)/r; return (cx+dx*k,cy+dy*k)
    dx=XS-cx; dy=YS_-cy; rr=np.sqrt(dx*dx+dy*dy)+1e-6
    insph=rr<Rb
    k=np.where(insph,Rb*2/math.pi*np.arcsin(np.minimum(rr,Rb)/Rb)/rr,1.0)
    ox=cx+dx*k; oy=cy+dy*k
    par=((np.floor((ox-x0)/cell)+np.floor((oy-y0)/cell))%2==0)
    nx=np.where(insph,dx/Rb,0); ny=np.where(insph,dy/Rb,0); nz=np.sqrt(np.clip(1-nx*nx-ny*ny,0,1))
    lam=np.where(insph,lamb(nx,ny,nz),lamb(0,0,1))
    shadow=np.clip(1-np.sqrt((XS-cx-26)**2+(YS_-cy-34)**2)/(Rb*1.04),0,1)**0.6*(~insph)
    D=np.where(par,0.62+0.33*(1-lam),0.02+0.75*(1-lam)**1.2)+0.35*shadow*(~par)
    D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]
    xs=np.arange(x0-cell,PW,cell); ys=np.arange(y0-cell,PH,cell)
    for j,x in enumerate(xs):
        pts=[fwd_(x,y) for y in np.arange(m,PH-m,3)]
        for r_ in clip_runs(pts): st.append((tremor(r_ if j%2==0 else r_[::-1]),MW))
    for j,y in enumerate(ys):
        pts=[fwd_(x,y) for x in np.arange(m,PW-m,3)]
        for r_ in clip_runs(pts): st.append((tremor(r_ if j%2==0 else r_[::-1]),MW))
    circ=[(cx+Rb*math.cos(t),cy+Rb*math.sin(t)) for t in np.linspace(-2.2,-2.2+2*math.pi,180)]
    st.append((tremor(circ,0.3),MW*1.15))
    return st,D,bands(D,9),'rows'

def pat_tunnel(P):
    K=int(P.get('rings',15)); NS=int(P.get('spokes',16)); q=float(P.get('shrink',0.82))
    C0=np.array([PW/2,PH/2]); V=np.array([PW/2+rng.uniform(-110,110),PH/2+rng.uniform(-200,200)])
    R0=float(P.get('outer',0.62*PH))
    def Ck(k): s=q**k; return C0+(V-C0)*(1-s)
    def Rk(k): return R0*q**k
    lo=np.zeros(XS.shape[1]*0+YS_.shape[0]*XS.shape[1],np.float32).reshape(PH*S,PW*S); hi=np.full_like(lo,K+3)
    for _ in range(22):
        mid_=(lo+hi)/2; s=q**mid_
        cxk=C0[0]+(V[0]-C0[0])*(1-s); cyk=C0[1]+(V[1]-C0[1])*(1-s)
        inside_ring=np.hypot(XS-cxk,YS_-cyk)<R0*s
        lo=np.where(inside_ring,mid_,lo); hi=np.where(inside_ring,hi,mid_)
    kk=lo; s=q**kk; cxk=C0[0]+(V[0]-C0[0])*(1-s); cyk=C0[1]+(V[1]-C0[1])*(1-s)
    ang=np.arctan2(YS_-cyk,XS-cxk)
    rot=rng.uniform(0,2*math.pi/NS)
    sec=np.floor(((ang-rot)%(2*math.pi))/(2*math.pi/NS))
    par=((np.floor(kk)+sec)%2==0)
    depth=np.clip(kk/K,0,1)
    face=0.5+0.5*np.cos(ang-math.radians(-130))      # wall facing the light (top-left) is brighter
    D=np.where(par,0.55+0.25*depth,0.04+0.35*depth**1.3)+0.25*(1-face)
    D=np.where(kk>=K,0.95,D)
    D=np.where(INSIDE,np.clip(D,0,0.95),0).astype(np.float32)
    st=[]
    for k in range(K+1):
        c=Ck(k); r=Rk(k)
        pts=[(c[0]+r*math.cos(t),c[1]+r*math.sin(t)) for t in np.linspace(0,2*math.pi,max(40,int(r*0.5)))]
        for r_ in clip_runs(pts): st.append((tremor(r_,0.3),MW))
    for j in range(NS):
        a=rot+j*2*math.pi/NS
        pts=[(Ck(k)[0]+Rk(k)*math.cos(a),Ck(k)[1]+Rk(k)*math.sin(a)) for k in np.linspace(0,K,K*6)]
        for r_ in clip_runs(pts): st.append((tremor(r_ if j%2==0 else r_[::-1],0.3),MW*0.85))
    return st,D,bands(D,9),'rows'

def pat_ripple(P):
    gap=float(P.get('gap',26)); A=float(P.get('amplitude',rng.uniform(150,185)))
    nb=int(P.get('bumps',rng.integers(1,3)))
    B=[]
    for i in range(nb):
        B.append((PW*rng.uniform(0.3,0.7), PH*(0.3+0.4*i/max(1,nb-1)) if nb>1 else PH*rng.uniform(0.38,0.6), rng.uniform(100,140), rng.uniform(170,210)))
    def G(x,y):
        return sum(math.exp(-((x-bx)**2/(2*sx*sx)+(y-by)**2/(2*sy*sy))) for bx,by,sx,sy in B)
    def Gv(x,y):
        return sum(np.exp(-((x-bx)**2/(2*sx*sx)+(y-by)**2/(2*sy*sy))) for bx,by,sx,sy in B)
    y0=m+rng.uniform(0,gap)
    yo=np.repeat(YS_,PW*S,1).astype(np.float32)
    for _ in range(12): yo=YS_+A*Gv(XS,yo)
    par=(np.floor((yo-y0)/gap)%2==0)
    h=Gv(XS,yo); e=1/S
    gx=(Gv(XS+e,yo)-Gv(XS-e,yo))/(2*e)*A; gy=(Gv(XS,yo+e)-Gv(XS,yo-e))/(2*e)*A
    n=np.sqrt(gx*gx+gy*gy+1); lam=lamb(-gx/n,-gy/n,1/n)
    base=lamb(0,0,1)
    sh=np.clip((base-lam)*2.6,0,1)
    D=np.where(par,0.58+0.37*sh,0.02+0.7*sh)
    D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]
    for j,y in enumerate(np.arange(y0-gap*8,PH+gap,gap)):
        pts=[(x,y-A*G(x,y)) for x in np.arange(m,PW-m+1,3)]
        for r_ in clip_runs(pts): st.append((tremor(r_ if j%2==0 else r_[::-1]),MW))
    return st,D,bands(D,9),'rows'

def pat_cubes(P):
    a=float(P.get('size',rng.uniform(50,60)))
    sq=math.sqrt(3); ox=m+rng.uniform(0,a); oy=m+rng.uniform(0,a)
    # pointy-top hex lattice -> nearest centre
    px=XS-ox; py=YS_-oy
    qf=(sq/3*px-py/3)/a; rf=(2/3*py)/a+0*px; sf=-qf-rf
    rq=np.round(qf); rr=np.round(rf); rs=np.round(sf)
    dq=np.abs(rq-qf); dr=np.abs(rr-rf); ds=np.abs(rs-sf)
    c1=(dq>dr)&(dq>ds); c2=(~c1)&(dr>ds)
    rq=np.where(c1,-rr-rs,rq); rr=np.where(c2,-rq-rs,rr)
    cxp=ox+a*sq*(rq+rr/2); cyp=oy+a*1.5*rr
    phi=np.degrees(np.arctan2(YS_-cyp,XS-cxp))
    top=(phi>=-150)&(phi<-30); right=(phi>=-30)&(phi<90)
    # gentle gradients inside faces
    dd=np.hypot(XS-cxp,YS_-cyp)/a
    D=np.where(top,0.04+0.08*dd,np.where(right,0.78+0.1*dd,0.38+0.12*(1-dd)))
    D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]
    rows=range(-1,int((PH-oy)/(1.5*a))+2)
    for r in rows:
        cols=list(range(-2-r//2,int((PW-ox)/(a*sq))+2-r//2+1))
        if r%2: cols=cols[::-1]
        for q_ in cols:
            cx=ox+a*sq*(q_+r/2); cy=oy+a*1.5*r
            if cx<m-a or cx>PW-m+a or cy<m-a or cy>PH-m+a: continue
            v=[(cx+a*math.cos(math.radians(-90+60*k)),cy+a*math.sin(math.radians(-90+60*k))) for k in range(6)]
            hexl=[v[5],v[0],v[1]]
            def seg(p0,p1,n=10): return [(p0[0]+(p1[0]-p0[0])*t,p0[1]+(p1[1]-p0[1])*t) for t in np.linspace(0,1,n)]
            for path in (seg(v[5],v[0])+seg(v[0],v[1])[1:]+seg(v[1],v[2])[1:], seg(v[5],v[4])+seg(v[4],v[3])[1:], seg((cx,cy),v[1]), seg(v[5],(cx,cy))+seg((cx,cy),v[3])[1:]):
                for r_ in clip_runs(path): st.append((tremor(r_,0.25),MW*0.9))
    return st,D,bands(D,10),'rows'


STG=[]
def pat_stringfan(P):
    nc=int(P.get('cols',rng.choice([4,4,5]))); N=int(P.get('lines',rng.integers(11,16)))
    wg=float(P.get('grid_width',2.6)); wf=float(P.get('fan_width',1.35))
    gx=(PW-2*m)/nc; nr=max(2,int(round((PH-2*m)/gx))); gy=(PH-2*m)/nr; y0=m
    # variant 0-2: the three original fixed patterns. Left out (or 'motif' given): a 2x2-cell motif of fan directions
    # picked by the seed (16 bits -> 65,536 patterns; 0-2 are three of them), so a new seed draws a new picture.
    v_old=rng.integers(0,3)   # drawn as before, so specs that set variant still render exactly as they did
    variant=int(P['variant']) if 'variant' in P else -1
    if variant<0:
        mo=P.get('motif'); mo=int(mo) if mo is not None else int(rng.integers(0,1<<16))
        MOTIF=[(mo>>b)&1 for b in range(16)]; print('stringfan motif',mo,flush=True)
    st=[]
    for i in range(1,nc):
        x=m+i*gx; pts=[(x,y) for y in np.linspace(m,PH-m,40)]
        st.append((tremor(pts if i%2 else pts[::-1],0.3),wg))
    for j in range(nr+1):
        y=y0+j*gy
        if m+1<y<PH-m-1:
            pts=[(x,y) for x in np.linspace(m,PW-m,30)]; st.append((tremor(pts if j%2 else pts[::-1],0.3),wg))
    STG.append(('diagonals',len(st)))
    # long diagonals through the grid (both directions) -> an X in every square
    for sgn in (1,-1):
        for k in range(-nr-1,nc+nr+2):
            pts=[]
            for t in np.linspace(-1,nc+nr+1,400):
                x=m+(k+t)*gx if sgn==1 else m+(k-t)*gx; y=y0+t*gy
                if m-0.01<=x<=PW-m+0.01 and y0<=y<=y0+nr*gy: pts.append((x,y))
            if len(pts)>2: st.append((tremor(pts,0.25),wg*0.9))
    STG.append(('fans',len(st)))
    # fans inside every triangle (string-art)
    order=[(i,j) for j in range(nr) for i in (range(nc) if j%2==0 else range(nc-1,-1,-1))]
    for i,j in order:
        x0=m+i*gx; yy0=y0+j*gy; C=(x0+gx/2,yy0+gy/2)
        TL,TR,BR,BL=(x0,yy0),(x0+gx,yy0),(x0+gx,yy0+gy),(x0,yy0+gy)
        tris=[(TL,TR),(TR,BR),(BR,BL),(BL,TL)]
        for t,(A,B) in enumerate(tris):
            if variant==0: pick_a=(t%2==0)
            elif variant==1: pick_a=((i+j+t)%2==0)
            elif variant==2: pick_a=((i+t)%2==0)
            else: pick_a=bool(MOTIF[((j%2)*2+(i%2))*4+t])
            V,O=(A,B) if pick_a else (B,A)
            for k in range(1,N):
                q=(O[0]+(C[0]-O[0])*k/N, O[1]+(C[1]-O[1])*k/N)
                pts=[(V[0]+(q[0]-V[0])*u, V[1]+(q[1]-V[1])*u) for u in np.linspace(0,1,8)]
                st.append((tremor(pts if k%2 else pts[::-1],0.15),wf))
    D=np.zeros((PH*S,PW*S),np.float32)
    return st,D,[],'none'

PATTERNS={'stringfan':pat_stringfan,'tubes':pat_tubes,'bulge':pat_bulge,'tunnel':pat_tunnel,'ripple':pat_ripple,'cubes':pat_cubes}


# ======================= more patterns (2026-12) =======================
CF={}          # colour hints a pattern can leave for the ink colour field: centre, sectors, rot
def _P(c): return np.array(c,np.float32)
def polar(cx,cy):
    dx=XS-cx; dy=YS_-cy; return np.sqrt(dx*dx+dy*dy)+1e-6, np.arctan2(dy,dx)
def addrun(st,pts,w,flip=False,amp=0.3,jump=30):
    segs=[[]]                                  # split where the curve jumps (e.g. a line passing through a singular centre)
    for p in pts:
        if segs[-1] and math.hypot(p[0]-segs[-1][-1][0],p[1]-segs[-1][-1][1])>jump: segs.append([])
        segs[-1].append(p)
    for sg in segs:
        for r_ in clip_runs(sg): st.append((tremor(r_[::-1] if flip else r_,amp),w))
def far_r(cx,cy): return max(math.hypot(cx-x,cy-y) for x in (0,PW) for y in (0,PH))
def centre(jx=60,jy=110): return PW/2+rng.uniform(-jx,jx), PH/2+rng.uniform(-jy,jy)

def pat_spiral(P):
    """3D swirl: N ribbed tubes twisting into a centre (log spirals)"""
    N=int(P.get('arms',rng.integers(9,13))); k=float(P.get('twist',rng.uniform(1.1,1.7)))*rng.choice([-1,1])
    q=float(P.get('rib_ratio',1.085)); cx,cy=centre(); R=far_r(cx,cy); r0=5.0; th0=rng.uniform(0,6.28)
    CF.update(center=(cx,cy),sectors=N,rot=th0)
    rr,aa=polar(cx,cy); w=2*math.pi/N
    t=np.mod(aa-th0-k*np.log(rr/r0),w)/w
    edge=np.abs(2*t-1)**1.6
    lr=np.log(np.maximum(rr,r0)/r0)/math.log(q)-0.35*np.sin(np.pi*t)
    ss=lr-np.floor(lr); rib=np.exp(-ss/0.22)
    D=0.04+0.5*edge+0.28*np.clip(t-0.3,0,1)+0.25*rib*(0.5+0.5*edge)
    D=np.where(rr<14,0.95,D); D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]; rs=np.geomspace(3,R,900)
    for i in range(N):
        a0=th0+i*w; addrun(st,[(cx+r*math.cos(a0+k*math.log(r/r0)),cy+r*math.sin(a0+k*math.log(r/r0))) for r in rs],MW,i%2==1)
    rj=16.0; j=0
    while rj<R:
        for i in (range(N) if j%2==0 else range(N-1,-1,-1)):
            a0=th0+i*w+k*math.log(rj/r0); bul=0.22*rj*w
            pts=[(cx+(rj+bul*math.sin(math.pi*u))*math.cos(a0+w*u),cy+(rj+bul*math.sin(math.pi*u))*math.sin(a0+w*u)) for u in np.linspace(0,1,max(6,int(rj*w/4)))]
            addrun(st,pts,MW*0.7,amp=0.2)
        rj*=q; j+=1
    return st,D,bands(D,9),'rows'

def pat_sunburst(P):
    """a circle of rays converging on an off-centre apex (a cone/hole), rays flip colour outside the circle"""
    N=int(P.get('rays',rng.choice([28,32,36]))); cx,cy=PW/2+rng.uniform(-25,25),PH*rng.uniform(0.42,0.55)
    Rc=float(P.get('radius',rng.uniform(205,240))); ang=rng.uniform(0,6.28); off=float(P.get('apex',rng.uniform(0.55,0.72)))*Rc
    ax,ay=cx+off*math.cos(ang),cy+off*math.sin(ang); rot=rng.uniform(0,2*math.pi/N); w=2*math.pi/N
    CF.update(center=(cx,cy),sectors=N,rot=rot)
    dx=XS-ax; dy=YS_-ay; L=np.sqrt(dx*dx+dy*dy)+1e-6; ux,uy=dx/L,dy/L
    bx_,by_=ax-cx,ay-cy; b=bx_*ux+by_*uy; c=bx_*bx_+by_*by_-Rc*Rc; tq=-b+np.sqrt(np.maximum(b*b-c,0))
    phi_in=np.arctan2(ay+tq*uy-cy,ax+tq*ux-cx)
    rr,phi_out=polar(cx,cy); inside=rr<Rc
    phi=np.where(inside,phi_in,phi_out); sec=np.floor(np.mod(phi-rot,2*math.pi)/w)
    dark=((sec%2==0)^(~inside))
    depth=np.where(inside,np.clip(1-L/(tq+1e-3),0,1),0)
    D=np.where(dark,0.93,0.0)+np.where(inside&~dark,0.35*depth**2,0)
    D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]; R=far_r(cx,cy)
    addrun(st,[(cx+Rc*math.cos(t),cy+Rc*math.sin(t)) for t in np.linspace(0,2*math.pi,260)],MW*1.2)
    for j in range(N):
        a=rot+j*w; ex,ey=cx+Rc*math.cos(a),cy+Rc*math.sin(a)
        addrun(st,[(ex+(ax-ex)*u,ey+(ay-ey)*u) for u in np.linspace(0,1,30)],MW*0.85,amp=0.2)
    for j in range(N):
        a=rot+j*w; addrun(st,[(cx+r*math.cos(a),cy+r*math.sin(a)) for r in np.linspace(Rc,R,60)],MW*0.85,j%2==1,0.2)
    return st,D,bands(D,9),'rows'

def pat_zigzag(P):
    """chevron vortex: zig-zag spokes, alternate stripes filled, slight twist"""
    N=int(P.get('spokes',rng.choice([20,24,28]))); q=float(P.get('band_ratio',rng.uniform(1.17,1.24)))
    tw=float(P.get('twist',rng.uniform(0.04,0.09)))*rng.choice([-1,1]); w=2*math.pi/N; dl=float(P.get('zig',0.55))*w
    cx,cy=centre(); R=far_r(cx,cy); r_in=10.0; th0=rng.uniform(0,6.28)
    CF.update(center=(cx,cy),sectors=N,rot=th0)
    def off(lb):
        b=np.floor(lb); f=lb-b; even=(np.mod(b,2)==0)
        return tw*lb+dl*np.where(even,f,1-f)
    rr,aa=polar(cx,cy); lb=np.log(np.maximum(rr,r_in)/r_in)/math.log(q)
    sec=np.floor(np.mod(aa-th0-off(lb),2*math.pi)/w)
    D=np.where(sec%2==0,0.93,0.0); D=np.where(rr<r_in*1.6,0.93,D)
    D=np.where(INSIDE,D,0).astype(np.float32)
    nb=math.log(R/r_in)/math.log(q); lbs=np.linspace(0,nb+1,int((nb+1)*14))
    st=[]
    for j in range(N):
        th=th0+j*w+off(lbs); r=r_in*q**lbs
        pts=list(zip(cx+r*np.cos(th),cy+r*np.sin(th))); addrun(st,pts,MW*0.9,j%2==1,0.2)
    addrun(st,[(cx+r_in*1.6*math.cos(t),cy+r_in*1.6*math.sin(t)) for t in np.linspace(0,2*math.pi,30)],MW)
    return st,D,bands(D,9),'rows'

def pat_contour(P):
    """wavy topographic rings around a centre, terraced shading (reads as a stepped hill/hole)"""
    gap=float(P.get('gap',rng.uniform(17,22))); cx,cy=centre(80,140); R=far_r(cx,cy); r_in=gap*1.2
    H=[(n,rng.uniform(0.035,0.09)*(3/n)**0.3,rng.uniform(0,6.28),rng.uniform(-0.12,0.12)) for n in (2,3,5,7)]
    CF.update(center=(cx,cy))
    def wob(th,k): return sum(a*np.minimum(1,k/6)*np.sin(n*th+ph+k*dr) for n,a,ph,dr in H)
    rr,aa=polar(cx,cy); kk=(rr-r_in)/gap
    for _ in range(8): kk=(rr/(1+wob(aa,np.maximum(kk,0)))-r_in)/gap
    f=kk-np.floor(kk); alt=(np.floor(kk)%2==0)
    lit=0.5+0.5*np.cos(aa-math.radians(-130))
    D=np.where(alt,0.25+0.6*(1-f)**1.5*(1.2-0.6*lit),0.02+0.25*(1-f)**2*(1.2-0.6*lit))
    D=np.where(kk<0,0.9,D); D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]; K=int((R-r_in)/gap*1.15)+2
    for k in range(K):
        th=np.linspace(0,2*math.pi,max(40,int((r_in+k*gap)*0.6))); r=(r_in+k*gap)*(1+wob(th,k))
        addrun(st,list(zip(cx+r*np.cos(th),cy+r*np.sin(th))),MW*0.9,k%2==1)
    return st,D,bands(D,9),'rows'

def pat_coils(P):
    """springs radiating from a centre: rings shrinking toward the middle, black gaps between"""
    K=int(P.get('rays',rng.integers(12,17))); q=float(P.get('ring_ratio',rng.uniform(1.11,1.15))); w=2*math.pi/K
    cx,cy=centre(40,90); R=far_r(cx,cy); th0=rng.uniform(0,6.28); rs=24.0
    CF.update(center=(cx,cy),sectors=K,rot=th0-w/2)
    hw=math.asin(0.86*math.sin(math.pi/K))
    rr,aa=polar(cx,cy); da=np.mod(aa-th0+w/2,w)-w/2; e=np.abs(da)/hw; tube=e<1
    jj=np.round(np.log(np.maximum(rr,rs)/rs)/math.log(q)); rc=rs*q**jj
    a_=rc*math.sin(hw); b_=0.36*a_
    along=rr*np.cos(da)-rc; perp=rr*np.sin(da); d=np.sqrt((along/b_)**2+(perp/a_)**2)
    D=np.where(tube,0.04+0.5*e**2.2+np.where(d<0.55,0.35+0.3*(1-d/0.55),0),0.93)
    D=np.where(rr<rs*0.8,0.93,D); D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    st=[]
    for i in range(K):
        a0=th0+i*w; ux,uy=math.cos(a0),math.sin(a0); vx,vy=-uy,ux; r=rs
        while r<R+20:
            A=r*math.sin(hw); B=0.36*A; ex,ey=cx+r*ux,cy+r*uy
            for sc,wd in ((1.0,MW*0.8),(0.55,MW*0.6)):
                pts=[(ex+sc*(B*math.cos(t)*ux+A*math.sin(t)*vx),ey+sc*(B*math.cos(t)*uy+A*math.sin(t)*vy)) for t in np.linspace(0,2*math.pi,max(14,int(A*0.7)))]
                addrun(st,pts,wd,amp=0.15)
            r*=q
    addrun(st,[(cx+rs*0.8*math.cos(t),cy+rs*0.8*math.sin(t)) for t in np.linspace(0,2*math.pi,30)],MW)
    return st,D,bands(D,9),'rows'

def pat_well(P):
    """a square grid sucked into a swirling black hole"""
    g=float(P.get('cell',rng.uniform(34,42))); cx,cy=centre(60,120)
    s=float(P.get('pull',0.62)); L=float(P.get('reach',rng.uniform(150,200))); tw=float(P.get('swirl',rng.uniform(0.8,1.4)))*rng.choice([-1,1]); h=float(P.get('hole',rng.uniform(26,36)))
    CF.update(center=(cx,cy))
    def fw(x,y):
        dx,dy=x-cx,y-cy; r=math.hypot(dx,dy)+1e-6; a=math.atan2(dy,dx); e=math.exp(-r/L)
        r2=h+r*(1-s*e); a2=a+tw*e; return (cx+r2*math.cos(a2),cy+r2*math.sin(a2))
    rr,aa=polar(cx,cy); r0=np.maximum(rr-h,0)
    for _ in range(14): r0=np.maximum(rr-h,0)/(1-s*np.exp(-r0/L))
    a0=aa-tw*np.exp(-r0/L); ox=cx+r0*np.cos(a0); oy=cy+r0*np.sin(a0)
    par=((np.floor((ox-cx)/g)+np.floor((oy-cy)/g))%2==0)
    depth=np.exp(-np.maximum(rr-h,0)/(L*0.55))
    D=np.where(par,0.55+0.4*depth,0.03+0.75*depth**1.4); D=np.where(rr<h,0.95,D)
    D=np.where(INSIDE,np.clip(D,0,0.95),0).astype(np.float32)
    st=[]; ext=max(PW,PH)
    for j,x in enumerate(np.arange(cx-g*int(ext/g),cx+ext,g)):
        addrun(st,[fw(x,y) for y in np.arange(-ext*0.6,PH+ext*0.6,3)],MW*0.85,j%2==1)
    for j,y in enumerate(np.arange(cy-g*int(ext/g),cy+ext,g)):
        addrun(st,[fw(x,y) for x in np.arange(-ext*0.6,PW+ext*0.6,3)],MW*0.85,j%2==1)
    addrun(st,[(cx+h*math.cos(t),cy+h*math.sin(t)) for t in np.linspace(0,2*math.pi,60)],MW*1.2)
    return st,D,bands(D,9),'rows'

def pat_orbs(P):
    """striped balls sitting in a field of flowing lines that wrap around them"""
    n=int(P.get('orbs',rng.integers(5,9))); gap=float(P.get('gap',rng.uniform(11,14))); nb=int(P.get('stripes',rng.integers(5,8)))
    tilt=math.radians(float(P.get('tilt',rng.uniform(20,35))))
    O=[]
    for _ in range(400):
        if len(O)>=n: break
        R=rng.uniform(48,78); x=rng.uniform(m+R+8,PW-m-R-8); y=rng.uniform(m+R+8,PH-m-R-8)
        if all(math.hypot(x-a,y-b)>R+c+40 for a,b,c in O): O.append((x,y,R))
    CF.update(center=(PW/2,PH/2))
    def fw(x,y):
        for a,b,R in O:
            dx,dy=x-a,y-b; r=math.hypot(dx,dy)+1e-6; k=math.sqrt(r*r+(R*1.12)**2)/r; x,y=a+dx*k,b+dy*k
        return x,y
    st=[]; wave=rng.uniform(0,6.28)
    for j,y in enumerate(np.arange(m-gap*4,PH-m+gap*4,gap)):
        pts=[fw(x,y+9*math.sin(x/95+wave+y/160)) for x in np.arange(m-40,PW-m+40,3)]
        addrun(st,pts,MW*0.55,j%2==1,0.2)
    D=np.zeros((PH*S,PW*S),np.float32); regs=[]
    for a,b,R in O:
        dx=XS-a; dy=YS_-b; r2=dx*dx+dy*dy; ins_=r2<R*R
        z=np.sqrt(np.clip(R*R-r2,0,None)); yb=(dy*math.cos(tilt)+z*math.sin(tilt))/R
        lat=np.arcsin(np.clip(yb,-1,1)); band=np.floor((lat+math.pi/2)/(math.pi/nb))
        lam=lamb(dx/R,dy/R,z/R)
        sh=np.clip(1-np.sqrt((XS-a-R*0.25)**2+(YS_-b-R*0.32)**2)/(R*1.18),0,1)**0.7*(~ins_)
        d=np.where(band%2==0,0.62+0.33*(1-lam),0.02+0.55*(1-lam)**1.6)
        D=np.where(ins_,d,np.maximum(D,0.45*sh)); regs.append((ins_|(sh>0.02))&INSIDE)
        addrun(st,[(a+R*math.cos(t),b+R*math.sin(t)) for t in np.linspace(0,2*math.pi,120)],MW*1.05)
        for k in range(1,nb):
            be=-math.pi/2+k*math.pi/nb; pts=[]
            for t in np.linspace(0,math.pi,40):      # front half of each latitude circle
                X=R*math.cos(be)*math.cos(t); Yb=R*math.sin(be); Z=R*math.cos(be)*math.sin(t)
                yv=Yb*math.cos(tilt)-Z*math.sin(tilt); zv=Yb*math.sin(tilt)+Z*math.cos(tilt)
                if zv>=0: pts.append((a+X,b+yv))
            if len(pts)>2: addrun(st,pts,MW*0.8,k%2==1,0.15)
    D=np.where(INSIDE,np.clip(D,0,0.93),0).astype(np.float32)
    return st,D,regs,'rows'

def pat_umbrella(P):
    """a fan of wedges from a low apex with a scalloped rim; each wedge filled with string-art lines"""
    N=int(P.get('wedges',rng.integers(9,13))); L=int(P.get('lines',rng.integers(9,13)))
    ax,ay=PW/2+rng.uniform(-15,15),PH*rng.uniform(0.7,0.74); R=float(P.get('radius',rng.uniform(470,520)))
    a_lo,a_hi=math.radians(-185),math.radians(5); w=(a_hi-a_lo)/N
    CF.update(center=(ax,ay),sectors=N,rot=a_lo,span=a_hi-a_lo)
    rim=lambda a: (ax+R*math.cos(a),ay+R*math.sin(a))
    st=[]
    for i in range(N):
        a0=a_lo+i*w; p0,p1=rim(a0),rim(a0+w); mx,my=rim(a0+w/2); dep=0.18*R*w
        sc=[(p0[0]+(p1[0]-p0[0])*u-(mx-ax)/R*dep*math.sin(math.pi*u),p0[1]+(p1[1]-p0[1])*u-(my-ay)/R*dep*math.sin(math.pi*u)) for u in np.linspace(0,1,30)]
        addrun(st,[(ax+(p0[0]-ax)*u,ay+(p0[1]-ay)*u) for u in np.linspace(0,1,40)],MW,i%2==1)
        addrun(st,sc,MW)
        for k in range(1,L):
            q_=sc[int(k/L*29)]; addrun(st,[(ax+(q_[0]-ax)*u,ay+(q_[1]-ay)*u) for u in np.linspace(0.12,1,30)],MW*0.4,k%2==1,0.15)
    p=rim(a_hi); addrun(st,[(ax+(p[0]-ax)*u,ay+(p[1]-ay)*u) for u in np.linspace(0,1,40)],MW)
    addrun(st,[(ax,ay+u) for u in np.linspace(0,PH*0.2,40)],MW*1.3)    # handle
    rr,aa=polar(ax,ay); t=np.mod(aa-a_lo,2*math.pi); sec=np.floor(t/w)
    wedge=(t<a_hi-a_lo)&(rr<R*0.97)&(rr>R*0.1)
    D=np.where(wedge,0.16+0.22*(rr/R)**2,0).astype(np.float32); D=np.where(INSIDE,D,0).astype(np.float32)
    regs=[wedge&(sec==i)&INSIDE for i in range(N)]
    return st,D,regs,'rows'

PATTERNS.update(spiral=pat_spiral,sunburst=pat_sunburst,zigzag=pat_zigzag,contour=pat_contour,coils=pat_coils,well=pat_well,orbs=pat_orbs,umbrella=pat_umbrella)

# ======================= ink colour =======================
NAMED_INK={'black':(10,10,13),'blue':(28,62,190),'navy':(24,34,105),'purple':(92,48,165),'violet':(125,60,205),'red':(200,28,36),
           'crimson':(150,18,40),'green':(18,120,62),'teal':(0,118,128),'pink':(222,50,132),'magenta':(190,30,150),'orange':(232,108,18),'brown':(105,58,30)}
PALETTES={'rainbow':None,'sunset':[(92,48,165),(222,50,132),(240,120,40)],'ocean':[(24,34,105),(28,62,190),(0,150,170)],
          'candy':[(222,60,150),(125,70,220),(50,130,232)],'fire':[(150,18,40),(225,60,25),(240,160,20)],'forest':[(18,80,50),(18,130,70),(120,160,30)],
          'berry':[(80,20,120),(170,30,110),(222,50,132)]}
def _hex(s): s=s.lstrip('#'); return tuple(int(s[i:i+2],16) for i in (0,2,4))
def _hsv(h):
    h=np.mod(h,1.0)[...,None]; k=np.mod(np.array([5,3,1],np.float32)+h*6,6)
    return 255*(0.92-0.78*np.clip(np.minimum(k,4-k),0,1))       # saturated, slightly deep marker hues
def ink_field(spec):
    """(PH*S,PW*S,3) or (3,) colour for 'black' / 'blue' / '#1e3cbe' / 'sunset' / 'ocean:radial' / 'rainbow' / 'rainbow:rows'"""
    name,_,mode=str(spec).lower().partition(':')
    if name.startswith('#'): return _P(_hex(name))
    if name in NAMED_INK: return _P(NAMED_INK[name])
    if name not in PALETTES: print('unknown ink',spec,'-> black'); return _P(NAMED_INK['black'])
    cx,cy=CF.get('center',(PW/2,PH/2)); rr,aa=polar(cx,cy)
    if not mode: mode='angle' if name=='rainbow' else 'rows'
    if mode=='angle':
        span=CF.get('span',2*math.pi); t=np.mod(aa-CF.get('rot',0),2*math.pi)/span
        if CF.get('sectors'): n=CF['sectors']; t=(np.floor(np.clip(t,0,0.9999)*n)+0.5)/n*(1 if span<6.2 else (n-0.0)/n)
    elif mode=='radial': t=np.clip(rr/far_r(cx,cy),0,1)
    else: t=np.clip((YS_+0*XS-m)/(PH-2*m),0,1)
    if name=='rainbow': return _hsv(t*(0.83 if mode!='angle' or CF.get('span',6.3)<6.2 else 1.0)).astype(np.float32)
    cs=np.array(PALETTES[name],np.float32); x=t*(len(cs)-1); i=np.clip(np.floor(x).astype(int),0,len(cs)-2); f=(x-i)[...,None]
    return (cs[i]*(1-f)+cs[i+1]*f).astype(np.float32)


# ======================= stop-motion v2 (sketchbook, rotating camera, jump cuts) =======================
if STOP:
    MG=np.array([560,680])                                  # world margin around the paper (paper units)
    WU=(PW+2*MG[0],PH+2*MG[1]); WS=(WU[0]*S,WU[1]*S)
    bx,by=MG
    rw=np.random.default_rng(SEED+99)
    def _wood(h,w):
        n=rw.normal(0,1,(h//90+2,w//4+2)).astype(np.float32)
        im=Image.fromarray(((n-n.min())/(np.ptp(n)+1e-6)*255).astype(np.uint8)).resize((w,h),Image.BICUBIC)
        a=np.asarray(im,np.float32)/255
        g=np.sin(np.arange(h)[:,None]/h*rw.uniform(9,15)*np.pi+a*3.5)*0.5+0.5
        base=np.array([62,44,32],np.float32)
        return base*(0.78+0.3*g[...,None])*(0.9+0.2*a[...,None])
    wood=_wood(WS[1]//2,WS[0]//2)
    world=Image.fromarray(np.clip(wood,0,255).astype(np.uint8)).resize(WS,Image.BILINEAR)
    wd=ImageDraw.Draw(world)
    def R_(x0,y0,x1,y1): return [x0*S,y0*S,x1*S,y1*S]
    # soft shadow under the book
    shd=Image.new('L',WS,0); ImageDraw.Draw(shd).rectangle(R_(bx-20+14,by-16+20,bx+PW+18+14,by+PH+16+20),fill=170)
    shd=shd.filter(ImageFilter.GaussianBlur(22*S)); wa=np.asarray(world,np.float32)*(1-0.6*np.asarray(shd,np.float32)[...,None]/255)
    world=Image.fromarray(wa.astype(np.uint8)); wd=ImageDraw.Draw(world)
    wd.rectangle(R_(bx-6,by-12,bx+PW+16,by+PH+14),fill=(30,30,33))                 # back cover
    for k,c in ((6,(205,203,198)),(4,(220,218,213)),(2,(232,230,226))):              # page stack
        wd.rectangle(R_(bx+k*0.6,by+k,bx+PW+k,by+PH+k),fill=c)
    # paper at S res
    PAPER_S=np.asarray(Image.fromarray(np.clip(paper,0,255).astype(np.uint8)).resize((PW*S,PH*S),Image.BILINEAR),np.float32)
    PAPER_S+=rw.normal(0,1.6,(PH*S,PW*S,1)).astype(np.float32)
    _fib=np.asarray(Image.fromarray(rw.integers(0,256,(PH*S//5,PW*S//2),dtype=np.uint8)).resize((PW*S,PH*S),Image.BICUBIC),np.float32)/255-0.5
    PAPER_S+=(_fib*5.0)[...,None]; del _fib                                  # paper fibre, visible in close-ups
    INKT=(0.86+0.14*np.clip(LG,0,1.25)/1.25)[...,None].astype(np.float32)   # ink takes the paper tooth (not flat black)
    HOLES=[(bx+13,y) for y in np.arange(by+22,by+PH-14,23.5)]
    def punch(arr):
        im=Image.fromarray(np.clip(arr,0,255).astype(np.uint8)); d=ImageDraw.Draw(im)
        for x,y in HOLES:
            x-=bx; y-=by; d.ellipse([(x-4.2)*S,(y-4.2)*S,(x+4.2)*S,(y+4.2)*S],fill=(30,30,32))
        return im
    def coils(img):
        d=ImageDraw.Draw(img)
        for x,y in HOLES:
            box=[(x-40)*S,(y-10)*S,(x+1)*S,(y+10)*S]
            d.arc(box,92,268,fill=(22,22,25),width=int(4.6*S))
            d.arc([box[0]+1.4*S,box[1]+1.4*S,box[2]-1.4*S,box[3]-1.4*S],140,220,fill=(150,150,158),width=int(1.3*S))
    BLANK=punch(PAPER_S)
    HC={}
    def hand_world(j):
        if j not in HC:
            if len(HC)>6: HC.clear()
            im,sh=load(j); HC[j]=(im.resize((im.width*S,im.height*S),Image.BILINEAR),sh.resize((sh.width*S,sh.height*S),Image.BILINEAR))
        return HC[j]
    INKC=np.array([10,10,13],np.float32)
    oyy,oxx=np.mgrid[0:OH,0:OW].astype(np.float32)
    LIGHT_O=np.clip(1.05-0.22*((oxx/OW-0.35)**2+(oyy/OH-0.3)**2)**0.5,0.78,1.05)[...,None]; del oyy,oxx
    GRAINS_O=[rng.normal(0,2.6,(OH,OW,1)).astype(np.float32) for _ in range(4)]
    CUT=[0,None,None]       # end frame, camera, show hand
    def cam_for(tip,wide=False):
        if wide or tip is None or rw.random()<0.18:
            z=rw.uniform(0.80,1.05); c=(bx+PW/2+rw.normal(0,25),by+PH/2+rw.normal(0,30))
        else:
            z=rw.uniform(1.45,2.3); c=(bx+tip[0]+rw.normal(0,40),by+tip[1]+rw.normal(0,60))
        th=math.radians(rw.choice([-38,-26,-14,-6,0,8,18,30,42])+rw.normal(0,4))
        return (c,z,th)
    _gy,_gx=np.mgrid[0:OH,0:OW].astype(np.float32)
    SHB=np.exp(-(((_gx-OW)/(OW*0.55))**2+((_gy-OH)/(OH*0.42))**2)).astype(np.float32); del _gy,_gx   # soft shadow blob, bottom-right
    LIT=[1.0,0.0]; HOFF=[0.0,0.0]
    SHEV=[(rw.uniform(0.18,0.4),rw.uniform(1.8,2.8)),(rw.uniform(0.5,0.75),rw.uniform(1.8,2.8))]   # (start share of drawing, seconds)
    def shadow_at(i,work):
        for st_,dur in SHEV:
            u=(i-st_*work)/(dur*FPS)
            if 0<u<1:
                a=math.sin(math.pi*u); return a,(int(-OW*0.25*a),int(-OH*0.18*a))
        return 0,(0,0)
    def render_view(cam,tip,hand,extra=None,extraF=None,blank=False,live=False):
        (cx,cy),z,th=cam
        if blank: pim=BLANK
        else:
            lay=np.asarray(ink,np.float32) if extra is None else np.maximum(np.asarray(ink,np.float32),np.asarray(extra,np.float32))
            Fc=F if extraF is None else 1-(1-F)*(1-extraF)
            ag=np.clip(Fc+np.asarray(Image.fromarray((SM*255).astype(np.uint8)).resize((PW*S,PH*S)),np.float32)/255,0,0.95)[...,None]
            am=np.clip(lay/255*0.97,0,1)[...,None]*INKT
            P=PAPER_S*(1-ag)+SHADEC*ag; P=P*(1-am)+INKC*am
            pim=punch(P)
        wv=world.copy(); wv.paste(pim,(bx*S,by*S)); coils(wv)
        if hand and tip is not None and len(HANDS):
            j=pick(px0+tip[0],py0+tip[1]); him,hsh=hand_world(j); htx,hty=HANDS[j][1]
            ox=int(round((bx+tip[0]-htx+HOFF[0])*S)); oy=int(round((by+tip[1]-hty+HOFF[1])*S))
            sm_=Image.new('L',WS,0); sm_.paste(hsh,(ox+18*S,oy+26*S))
            wa=np.asarray(wv,np.float32)*(1-0.42*np.asarray(sm_,np.float32)[...,None]/255)
            wv=Image.fromarray(wa.astype(np.uint8)); wv.paste(him,(ox,oy),him)
        k=1/z; ct,st_=math.cos(th),math.sin(th)
        k=k/OS; a=k*ct*S; b=k*st_*S; d=-k*st_*S; e=k*ct*S
        c=cx*S-a*OW/2-b*OH/2; f_=cy*S-d*OW/2-e*OH/2
        img=wv.transform((OW,OH),Image.AFFINE,(a,b,c,d,e,f_),Image.BICUBIC)
        fr_=np.asarray(img,np.float32)*LIGHT_O
        if live:                                                  # daylight drifts a little, a shadow passes now and then
            LIT[1]=0.9*LIT[1]+rw.normal(0,0.004); fr_*=1+LIT[1]
            a,(dx_,dy_)=shadow_at(fno[0],DRAWN[0])
            if a>0.01: fr_*=(1-0.16*a*np.roll(np.roll(SHB,dy_,0),dx_,1))[...,None]
        fr_+=GRAINS_O[fno[0]%4]
        return np.clip(fr_,0,255).astype(np.uint8).tobytes()
    TH0=math.radians(float(RP.get('tilt',rw.choice([-1,1])*rw.uniform(1.5,7))))
    _bw=(PW+36)*abs(math.cos(TH0))+PH*abs(math.sin(TH0))          # rotated width incl. spiral coils
    _bh=(PH+30)*abs(math.cos(TH0))+PW*abs(math.sin(TH0))
    Z0=float(RP.get('zoom',min(float(RP.get('fill',0.9))*W/_bw,0.86*H/_bh))); C0=(bx+PW/2-14,by+PH/2)
    ZC=Z0*float(RP.get('closeup',2.0))                              # ending starts this close, then pulls out
    HANDBLK=[-1,False,0]; JS=[0.0,0.0,0.0,0.0]; CAMBLK=[-1,None,False]; DRAWN=[1]
    CLOSE_P=float(RP.get('closeups',0.28))
    def emit(extra,tip,extraF=None):
        i=fno[0]
        if i>=CUT[0] or LAST[0] is None:
            CUT[0]=i+HOLDN
            blk=i//45
            if blk!=HANDBLK[0]:
                on=(tip is not None and blk>=2 and rw.random()<0.3)                # no hand over the hook text
                HANDBLK[:]=[blk,on,3 if on and not HANDBLK[1] else 0]
            if HANDBLK[2]>0:                                                       # hand slides in from bottom-right
                k_=HANDBLK[2]/3; HOFF[:]=[150*k_,230*k_]; HANDBLK[2]-=1
            else: HOFF[:]=[0.0,0.0]
            cb=i//60                                                               # 2 s camera shots: wide, sometimes a close-up cut
            if cb!=CAMBLK[0]:
                close=cb>=1 and tip is not None and not CAMBLK[2] and rw.random()<CLOSE_P
                if close:
                    ccx=min(max(bx+tip[0]+rw.normal(0,30),bx+PW*0.3),bx+PW*0.7); ccy=min(max(by+tip[1]+rw.normal(0,40),by+PH*0.28),by+PH*0.72)
                    CAMBLK[:]=[cb,((ccx,ccy),Z0*rw.uniform(1.6,2.1),TH0+math.radians(rw.normal(0,3))),True]
                else: CAMBLK[:]=[cb,((C0[0],C0[1]),Z0,TH0),False]
            for q_,sd in enumerate((0.35,0.35,0.0012,0.05)): JS[q_]=0.75*JS[q_]+rw.normal(0,sd)   # correlated drift, not white noise
            (c_,z_,t_)=CAMBLK[1]
            jit=((c_[0]+JS[0],c_[1]+JS[1]),z_*(1+JS[2]),t_+math.radians(JS[3]))
            LAST[0]=render_view(jit,tip,HANDBLK[1] and tip is not None,extra,extraF,live=True)
        fno[0]+=1; proc.stdin.write(LAST[0])
    def emit_cam(cam,blank=False):
        if LAST[0] is not None and fno[0]%HOLDN!=0:                            # ending moves on the same 15 fps beat
            fno[0]+=1; proc.stdin.write(LAST[0]); return
        fno[0]+=1; b_=render_view(cam,None,False,blank=blank); LAST[0]=b_; proc.stdin.write(b_)
# ======================= driver =======================
strokes,D,regions,mode=PATTERNS[KIND](RP)
INK=str(RP.get('ink','black'))
if STOP:
    INKC=ink_field(INK)
    # shading follows the ink colour (marker fill) unless shade='pencil'; black ink keeps the grey pencil
    SHADEC=GR if (str(RP.get('shade','ink'))=='pencil' or INK.lower()=='black') else (INKC*0.92+GR*0.08).astype(np.float32)
TEXN=np.clip(TEXA/TEXA.mean(),0.35,1.7)
SHADE=np.clip(D*TEXN,0,0.95).astype(np.float32)
def marker(dr,pts,w):
    pts=[(x*S,y*S) for x,y in pts]
    if len(pts)>1:
        dr.line(pts,fill=255,width=int(w*S),joint='curve')
        for p in (pts[0],pts[-1]): r=w*S/2; dr.ellipse([p[0]-r,p[1]-r,p[0]+r,p[1]+r],fill=255)
def pmarker(dr,pts,w,L=None,ph=0.0):
    """marker with pen pressure: lands with a small ink blob, steadies, eases off at the end, slight wobble"""
    if len(pts)<2: return
    L=L or plen(pts); d=0.0
    def pw(d): return w*(0.82+0.18*min(1,d/12))*(1-0.14*max(0,min(1,(d-(L-10))/10)))*(1+0.06*math.sin(d/31+ph))
    r=w*0.6*S; x,y=pts[0][0]*S,pts[0][1]*S; dr.ellipse([x-r,y-r,x+r,y+r],fill=255)
    for a,b in zip(pts[:-1],pts[1:]):
        d+=math.hypot(b[0]-a[0],b[1]-a[1]); ww=pw(d)*S
        A=(a[0]*S,a[1]*S); B=(b[0]*S,b[1]*S); dr.line([A,B],fill=255,width=max(1,int(round(ww))))
        r=ww/2; dr.ellipse([B[0]-r,B[1]-r,B[0]+r,B[1]+r],fill=255)
def plen(p): return sum(math.hypot(p[i+1][0]-p[i][0],p[i+1][1]-p[i][1]) for i in range(len(p)-1))
TOTAL=int(DUR*FPS); HOLD=int(FPS*(float(RP.get('end_sec',4.0)) if STOP else 3.5))
border=[(m,m),(PW-m,m),(PW-m,PH-m),(m,PH-m),(m,m)]
strokes=[(border,MW)]+strokes
if ART_ONLY:   # the finished drawing, ink colour ignored: white lines + shading on black, paper size -> <out>.art.png
    ART=Image.new('L',(PW*S,PH*S),0); adr=ImageDraw.Draw(ART)
    for p,w in strokes: marker(adr,p,w)
    a_=np.clip(np.asarray(ART,np.float32)/255+np.asarray(D,np.float32),0,1)
    Image.fromarray((a_*255).astype(np.uint8)).resize((PW,PH),Image.BILINEAR).save(out+'.art.png'); sys.exit(0)
STAGE_AT={k+1:n for n,k in STG}; STAGES=[{'name':'grid' if KIND=='stringfan' else 'outline','start':0.0}]
Ls=[plen(p) for p,_ in strokes]; work=TOTAL-HOLD
share=(float(RP.get('line_share',0.32)) if STOP else 0.42) if regions else 0.97
v=max(14.0,sum(Ls)/(share*work)) if not STOP else sum(Ls)/(share*work)
lf=[max(2,int(round(l/v))) for l in Ls] if not STOP else [l/v for l in Ls]
if STG:
    marks=[0]+[k+1 for _,k in STG]+[len(lf)]; WT={'grid':0.2,'diagonals':0.17,'fans':0.63}
    names=['grid']+[n for n,_ in STG]; tot=sum(lf)
    for gi in range(len(marks)-1):
        a_,b_=marks[gi],marks[gi+1]; cur=sum(lf[a_:b_]) or 1; want=tot*WT.get(names[gi],1/len(names))
        for t in range(a_,b_): lf[t]=lf[t]*want/cur
PZ=[0.0]*len(lf)
if STOP and len(lf)>1:
    tot=sum(lf); a_=0.0; sp=[]
    for _ in lf: a_=0.97*a_+rw.normal(0,0.08); sp.append(math.exp(max(-0.4,min(0.4,a_))))   # slower and faster passages
    jw=[0.0]+[math.hypot(strokes[i][0][0][0]-strokes[i-1][0][-1][0],strokes[i][0][0][1]-strokes[i-1][0][-1][1])**0.6 for i in range(1,len(strokes))]
    PB=float(RP.get('pause_share',0.12))*tot; js=sum(jw) or 1
    lf=[l*s for l,s in zip(lf,sp)]; k_=(tot-PB)/sum(lf); lf=[l*k_ for l in lf]; PZ=[PB*j/js for j in jw]
shade_frames=max(60,work-int(sum(lf)+sum(PZ)))
area=np.array([r.sum() for r in regions],np.float64)+1
rf=np.maximum(12,(area/area.sum()*shade_frames).astype(int)) if regions else np.array([],int)
if os.environ.get('PREVIEW'):
    for p,w in strokes: marker(idr,p,w)
    F=SHADE; emit(None,None); proc.stdin.close(); proc.wait(); sys.exit(0)
print(KIND,'strokes',len(strokes),'line frames',sum(lf),'speed',round(v,1),'shade frames',int(rf.sum()),flush=True)
def anim_marker(pts,nf,w):
    if len(pts)<2: return
    for f in range(1,nf+1):
        k=max(2,int(len(pts)*f/nf)); tmp=Image.new('L',ink.size,0); marker(ImageDraw.Draw(tmp),pts[:k],w); emit(tmp,pts[k-1])
    marker(idr,pts,w)
TPOS=[0.0]
def prefix(p,f):
    L=plen(p)*f; out=[p[0]]; acc=0.0
    for a,b in zip(p[:-1],p[1:]):
        d=math.hypot(b[0]-a[0],b[1]-a[1])
        if acc+d>=L:
            t=(L-acc)/max(d,1e-6); out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t)); return out
        out.append(b); acc+=d
    return out
def stop_stroke(p,w,nf,pz=0.0,ph=0.0):
    TPOS[0]+=pz                                          # pen lifted, moving to the next stroke: nothing new on the page
    while fno[0]+1<=TPOS[0]: emit(None,p[0])
    L=plen(p); t0=TPOS[0]; t1=t0+nf
    while fno[0]+1<=t1:
        fr=(fno[0]+1-t0)/nf
        if nf>=2: fr=fr*fr*(3-2*fr)                     # pen accelerates and slows down on long strokes
        if fno[0]>=CUT[0] or LAST[0] is None:           # only build the partial stroke on frames that are rendered
            q=prefix(p,fr); tmp=Image.new('L',ink.size,0)
            if len(q)>1: pmarker(ImageDraw.Draw(tmp),q,w,L,ph)
            emit(tmp,q[-1])
        else: emit(None,p[-1])
    pmarker(idr,p,w,L,ph); TPOS[0]=t1
if STOP: DRAWN[0]=max(1,int(sum(lf)+sum(PZ)+shade_frames))
for si,((p,w),nf) in enumerate(zip(strokes,lf)):
    if si in STAGE_AT: STAGES.append({'name':STAGE_AT[si],'start':round(fno[0]/FPS,2)})
    if STOP: stop_stroke(p,w,nf,PZ[si],si*1.7); continue
    # densify so the tip moves smoothly
    q=[p[0]]
    for a_,b_ in zip(p[:-1],p[1:]):
        n=max(1,int(math.hypot(b_[0]-a_[0],b_[1]-a_[1])/3))
        q+=[(a_[0]+(b_[0]-a_[0])*t,a_[1]+(b_[1]-a_[1])*t) for t in np.linspace(0,1,n+1)[1:]]
    anim_marker(q,nf,w)
def hatch_path(reg,nf):
    rows=np.nonzero(reg.any(1))[0]
    if len(rows)==0: return []
    y0,y1=rows[0]/S,rows[-1]/S; h=max(1,y1-y0)
    HS=float(np.clip(h/max(1,nf)*1.15,5.5,13))
    path=[]; y=y0+1; d=0
    while y<=y1:
        yr=int(min(PH*S-1,y*S)); cols=np.nonzero(reg[yr])[0]
        if len(cols):
            a_=cols[0]/S+1; b_=cols[-1]/S-1
            n=max(3,int((b_-a_)/8))
            seg=[(x, y+HS*0.5*(x-a_)/max(1,b_-a_)+rng.normal(0,0.5)) for x in np.linspace(a_,b_,n)]
            path+=seg[::-1] if d else seg; d^=1
        y+=HS
    return path,HS
if len(regions): STAGES.append({'name':'shading','start':round(fno[0]/FPS,2)})
for reg,nf in zip(regions,rf):
    if not reg.any(): continue
    hp=hatch_path(reg,nf)
    if not hp or not hp[0]: continue
    path,HS=hp
    col=reg.astype(np.float32)
    R=Image.new('L',(PW*S,PH*S),0); rd=ImageDraw.Draw(R); done=0
    for f in range(1,nf+1):
        k=max(2,min(len(path),int(len(path)*f/nf)))
        if k>done:
            seg=[(x*S,y*S) for x,y in path[max(0,done-1):k]]
            if len(seg)>1: rd.line(seg,fill=255,width=int(HS*2.1*S),joint='curve')
            done=k
        rev=np.asarray(R,np.float32)/255
        emit(None,path[k-1],SHADE*col*rev)
    F=1-(1-F)*(1-SHADE*col)
    sm=np.asarray(Image.fromarray((SHADE*col*255).astype(np.uint8)).resize((PW,PH),Image.BILINEAR).filter(ImageFilter.GaussianBlur(12)),np.float32)/255
    SM=np.minimum(SM+np.roll(np.roll(sm,10,1),14,0)*0.03,0.08)
STAGES.append({'name':'reveal','start':round(fno[0]/FPS,2)})
if STOP:
    rest=TOTAL-fno[0]; FOC=RP.get('focus')                       # optional focus point in paper units
    if FOC: CC=(bx+FOC[0],by+FOC[1])
    else:   # aim the close-up at the busiest/darkest part of the finished drawing, pulled halfway to the centre
        tone=np.asarray(Image.fromarray((np.clip(np.asarray(ink,np.float32)/255+F,0,1)*255).astype(np.uint8)).resize((PW//10,PH//10),Image.BILINEAR).filter(ImageFilter.GaussianBlur(4)),np.float32)
        ty_,tx_=np.unravel_index(int(np.argmax(tone)),tone.shape); fx,fy=(tx_+0.5)*10,(ty_+0.5)*10
        fx=min(max(fx,PW*0.3),PW*0.7); fy=min(max(fy,PH*0.3),PH*0.7)
        CC=(C0[0]+((bx+fx)-C0[0])*0.5,C0[1]+((by+fy)-C0[1])*0.5)
    ENDING=str(RP.get('ending','pullout'))
    if ENDING=='pullout':
        pre=min(rest,int(FPS*0.6)); zf=max(1,min(rest-pre,int(FPS*1.6)))
        for f in range(pre): emit_cam((CC,ZC*(1+0.04*(f+1)/pre),TH0))          # slow creep in on the detail
        for f in range(zf):
            t=(f+1)/zf; e_=t*t*(3-2*t); z_=ZC*1.04+(Z0-ZC*1.04)*e_
            emit_cam(((CC[0]+(C0[0]-CC[0])*e_,CC[1]+(C0[1]-CC[1])*e_),z_,TH0))
    else:
        # other camera moves for the reveal; every one ends on (C0,Z0,TH0), the hook framing, so the clip still loops
        ZS=ZC*0.85; dx,dy=PW*0.22,PH*0.2; sg=1 if rw.random()<0.5 else -1
        A=(C0[0]-sg*dx,C0[1]-dy); B=(C0[0]+sg*dx,C0[1]+dy); WIDE=(C0,Z0,TH0)
        SEGS={'sweep':[((A,ZS,TH0),(B,ZS,TH0),1.5),((B,ZS,TH0),WIDE,1.4)],                 # pan across the detail, then out
              'orbit':[((CC,ZC,TH0+sg*0.5),WIDE,2.2)],                                    # close-up turns back while pulling out
              'push': [(WIDE,(CC,ZC,TH0),1.0),((CC,ZC,TH0),(CC,ZC*1.03,TH0),0.3),((CC,ZC*1.03,TH0),WIDE,1.2)]}[ENDING]  # in, then out
        k_=min(1.0,max(0.2,(rest-6)/(FPS*sum(s_[2] for s_ in SEGS))))
        for (c0_,z0_,t0_),(c1_,z1_,t1_),sec in SEGS:
            n_=max(1,int(FPS*sec*k_))
            for f in range(n_):
                t=(f+1)/n_; e_=t*t*(3-2*t)
                emit_cam(((c0_[0]+(c1_[0]-c0_[0])*e_,c0_[1]+(c1_[1]-c0_[1])*e_),z0_+(z1_-z0_)*e_,t0_+(t1_-t0_)*e_))
    while fno[0]<TOTAL: emit_cam((C0,Z0,TH0))   # same framing as the drawing (and the hook frame) -> clean loop
while fno[0]<TOTAL: emit(None,None)
proc.stdin.close(); proc.wait(); print('frames',fno[0],'sec',round(fno[0]/FPS,1))
json.dump({'stages':STAGES,'out_size':[OW,OH],'duration':round(fno[0]/FPS,2),'illusion_type':KIND,'style':STYLE,'ending':str(RP.get('ending','pullout')),'ink':INK},open(out+'.stages.json','w'),indent=1)
