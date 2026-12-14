# Original procedural jazz (swing, walking bass, brushes, Rhodes comping, vibes). No samples -> no licence issues.
# usage: python3 music.py out.wav dur_sec [seed]
import numpy as np, sys, wave
from scipy.signal import lfilter, butter
out=sys.argv[1]; dur=float(sys.argv[2]); seed=int(sys.argv[3]) if len(sys.argv)>3 else 1
rng=np.random.default_rng(seed); SR=44100; N=int(SR*(dur+2))
L=np.zeros(N); R=np.zeros(N)
TEMPO=rng.choice(['ballad','medium','medium','up']); bpm={'ballad':rng.uniform(70,80),'medium':rng.uniform(84,100),'up':rng.uniform(108,120)}[TEMPO]; beat=60/bpm; bar=4*beat; SW=2/3   # swing: off-beat at 2/3 of beat
def f(n): return 440*2**((n-69)/12)
def add(sig,start,pan=0.5,g=1.0):
    i=int(start*SR)
    if i<0: sig=sig[-i:]; i=0
    j=min(N,i+len(sig))
    if i>=N or j<=i: return
    L[i:j]+=sig[:j-i]*g*(1-pan)*2*0.5; R[i:j]+=sig[:j-i]*g*pan*2*0.5
def lp(x,fc,o=2): b,a=butter(o,fc/(SR/2)); return lfilter(b,a,x)
def hp(x,fc,o=2): b,a=butter(o,fc/(SR/2),'high'); return lfilter(b,a,x)
# progressions (root, chord tones as semitones above root for voicing)
KEYS=[0,3,5,-2,-4]; key=48+int(rng.choice(KEYS))
m9=[3,7,10,14]; d13=[4,10,14,21]; M9=[4,7,11,14]; d7b9=[4,10,13,19]; m7=[3,7,10,14]
PROGS=[[(2,m9),(7,d13),(0,M9),(9,d7b9)],       # ii V I VI
       [(0,M9),(9,m7),(2,m9),(7,d13)],         # I vi ii V
       [(4,m7),(9,d7b9),(2,m9),(7,d13)],       # iii VI ii V
       [(2,[3,7,10,13]),(7,d7b9),(0,m9),(0,m9)],   # minor ii-V-i
       [(0,M9),(0,M9),(2,m9),(7,d13)],         # I I ii V (bossa-ish)
       [(5,M9),(4,m7),(2,m9),(7,d13)]]         # IV iii ii V
prog=PROGS[rng.integers(len(PROGS))]
LEAD=rng.choice(['vibes','rhodes','horn']); MEL_EVERY=int(rng.choice([1,2]))  # melody every bar-group or B-bars only
def rhodes(note,length,vel=1.0):
    n=int(length*SR); t=np.arange(n)/SR; fr=f(note)
    idx=(1.8*vel)*np.exp(-t*3.5)+0.25
    s=np.sin(2*np.pi*fr*t+idx*np.sin(2*np.pi*fr*t))
    s+=0.12*np.exp(-t*12)*np.sin(2*np.pi*fr*14.0*t)          # tine bell
    env=np.exp(-t*1.1)*np.minimum(1,t/0.004); env[-int(0.06*SR):]*=np.linspace(1,0,int(0.06*SR))
    return s*env*(0.6+0.4*vel)*(1+0.12*np.sin(2*np.pi*4.5*t))
def bass(note,length):
    n=int(length*SR); t=np.arange(n)/SR; fr=f(note)
    s=np.sin(2*np.pi*fr*t)+0.35*np.sin(2*np.pi*2*fr*t)*np.exp(-t*6)+0.12*np.sin(2*np.pi*3*fr*t)*np.exp(-t*9)
    env=np.minimum(1,t/0.006)*np.exp(-t*2.2); env[-int(0.03*SR):]*=np.linspace(1,0,int(0.03*SR))
    return lp(s*env,900)
def vibes(note,length):
    n=int(length*SR); t=np.arange(n)/SR; fr=f(note)
    s=np.sin(2*np.pi*fr*t)+0.2*np.sin(2*np.pi*4*fr*t)*np.exp(-t*8)
    return s*np.exp(-t*1.6)*np.minimum(1,t/0.002)*(1+0.3*np.sin(2*np.pi*5.5*t))
def horn(note,length):  # soft muted-trumpet-ish: filtered saw with delayed vibrato
    n=int(length*SR); t=np.arange(n)/SR; fr=f(note)
    vib=1+0.006*np.sin(2*np.pi*5.2*t)*np.clip((t-0.15)/0.2,0,1)
    ph=np.cumsum(fr*vib)/SR; s=np.zeros(n)
    for k in range(1,12): s+=np.sin(2*np.pi*k*ph)/k**1.3
    env=np.minimum(1,t/0.05)*np.exp(-t*0.8); env[-int(0.08*SR):]*=np.linspace(1,0,int(0.08*SR))
    return lp(s*env,1800)*0.7
def noise(n): return rng.normal(0,1,n)
def ride(length=0.5,acc=1.0):
    n=int(length*SR); t=np.arange(n)/SR
    s=hp(noise(n),5000)*0.6
    for p in (3150,4420,5880,7230): s+=0.15*np.sin(2*np.pi*p*t+rng.uniform(0,6))
    return s*np.exp(-t*7)*acc
def brush_swish(length):
    n=int(length*SR); t=np.arange(n)/SR
    e=np.sin(np.pi*np.clip(t/length,0,1))**1.5
    return lp(hp(noise(n),1500),6000)*e
def brush_hit(acc=1.0):
    n=int(0.18*SR); t=np.arange(n)/SR
    return lp(hp(noise(n),800),5000)*np.exp(-t*22)*acc
def kick():
    n=int(0.3*SR); t=np.arange(n)/SR
    return np.sin(2*np.pi*(48+40*np.exp(-t*30))*t)*np.exp(-t*9)
nb=int(dur/bar)+2
prev_bass=None
mel_scale=[0,2,3,5,7,9,10,12,14,15,17]
for b in range(nb):
    root,tones=prog[b%4]; nroot,_=prog[(b+1)%4]; st=b*bar
    r=key+root; nr=key+nroot
    # walking bass: 1 chord root, 2-3 chord tones/scale, 4 chromatic approach
    bn=[r-12, r-12+tones[0] if rng.random()<0.5 else r-12+7, r-12+7 if rng.random()<0.5 else r-12+tones[1]-12+12, nr-12+(1 if rng.random()<0.5 else -1)]
    for k,nn in enumerate(bn):
        while nn<36: nn+=12
        while nn>55: nn-=12
        add(bass(nn,beat*0.98),st+k*beat+rng.normal(0,0.004),0.5,0.55)
    # Rhodes comping: syncopated hits
    voicing=[r+t_ for t_ in tones]
    voicing=[v+12 if v<55 else v for v in voicing]
    hits=[(0,1.0)] if rng.random()<0.5 else []
    opts=[(1+SW,0.8),(2,0.7),(2+SW,0.9),(3+SW,0.8),(1,0.6)]
    for o in rng.choice(len(opts),size=rng.integers(1,3),replace=False): hits.append(opts[o])
    for pos,vel in hits:
        ln=beat*(1.2 if rng.random()<0.5 else 0.45)
        for kk,v in enumerate(voicing):
            add(rhodes(v,ln+0.3,vel),st+pos*beat+kk*0.008+rng.normal(0,0.005),0.35+0.1*kk,0.13)
    # drums: ride (1, 2, 2a, 3, 4, 4a), brush swish on each beat, hit on 2&4, feather kick
    for k in range(4):
        add(ride(acc=0.9 if k%2 else 0.7),st+k*beat,0.7,0.10)
        if k%2: add(ride(acc=0.6),st+(k+SW)*beat,0.7,0.10)
        add(brush_swish(beat*0.95),st+k*beat,0.4,0.035)
        if k%2: add(brush_hit(),st+k*beat,0.45,0.10)
        else: add(kick(),st+k*beat,0.5,0.12)
    # sparse vibes melody in the 'B' bars
    if b>=4 and (b//4)%2==1 or (MEL_EVERY==1 and b>=4 and b%4<2):
        pos=0.0
        while pos<4:
            if rng.random()<0.6:
                nn=key+24+int(rng.choice(mel_scale))+ (root if rng.random()<0.3 else 0)
                ln=beat*rng.choice([0.66,1.0,1.33])
                add({'vibes':vibes,'rhodes':lambda a,b_:rhodes(a,b_,0.8),'horn':horn}[LEAD](nn-(12 if LEAD=='horn' else 0),ln+0.4),st+pos*beat,0.6,{'vibes':0.10,'rhodes':0.12,'horn':0.16}[LEAD])
            pos+=rng.choice([SW,1-SW,1.0])
# room reverb (Schroeder)
def reverb(x):
    y=np.zeros_like(x)
    for d,g in ((1557,0.80),(1617,0.79),(1491,0.78),(1422,0.77)):
        a=np.zeros(d+1); a[0]=1; a[d]=-g; y+=lfilter([1],a,x)
    for d,g in ((225,0.5),(556,0.5)):
        b=np.zeros(d+1); b[0]=-g; b[d]=1; a=np.zeros(d+1); a[0]=1; a[d]=-g; y=lfilter(b,a,y)
    return y/4
L2=L+0.22*reverb(L); R2=R+0.22*reverb(R)
st_=np.stack([L2,R2],1)[:int(SR*dur)]
n=len(st_); fade=np.ones(n); fi=int(1.0*SR); fo=int(3.0*SR); fade[:fi]=np.linspace(0,1,fi); fade[-fo:]=np.linspace(1,0,fo)
st_*=fade[:,None]; st_=lp(st_.T,12000).T
st_=np.tanh(st_/np.max(np.abs(st_))*1.3)/np.tanh(1.3)*0.5
w=wave.open(out,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((st_*32767).astype(np.int16).tobytes()); w.close(); print('ok',dur,round(bpm,4),TEMPO,LEAD)
