"""waves.py: tileable wave picture. R,G = slope, B = foam pattern, A = squared slope (its mip levels keep the roughness that averaging removes from R,G)."""
import os,sys,numpy as np
from PIL import Image
N=512;S=3.0                                     # S: slopes are stored from -S to S in units of their own spread
r=np.random.default_rng(7);f=np.fft.fftfreq(N,1/N);kx,ky=np.meshgrid(f,f);k=np.hypot(kx,ky);k[0,0]=1
wind=((kx*.86+ky*.5)/k)**2*.75+.25
amp=np.where((k>=2)&(k<=70),k**-2.1*np.exp(-(1.6/k)**2),0)*np.sqrt(wind)
H=np.fft.fft2(r.normal(size=(N,N)))*amp
sx,sy=(np.fft.ifft2(1j*q*H).real for q in(kx,ky));n=np.sqrt((sx**2+sy**2).mean());sx/=n;sy/=n
def noise(lo,hi):
    q=np.fft.ifft2(np.fft.fft2(r.normal(size=(N,N)))*np.where((k>=lo)&(k<=hi),k**-1.0,0)).real;return q/q.std()
foam=-np.abs(noise(4,14))-.6*np.abs(noise(10,40))+.25*noise(30,110)      # veins, not dots
foam=np.argsort(np.argsort(foam.ravel())).reshape(N,N)/(N*N-1)           # even spread, so a threshold is a share of the area
p=np.stack([sx/(2*S)+.5,sy/(2*S)+.5,foam,(sx**2+sy**2)/S**2],-1)
print('clipped slopes %.4f%%, clipped squares %.3f%%'%(100*((abs(sx)>S)|(abs(sy)>S)).mean(),100*(p[...,3]>1).mean()))
Image.fromarray((np.clip(p,0,1)*255+.5).astype('uint8'),'RGBA').save(os.path.dirname(os.path.abspath(__file__))+'/ambrywaves.png')
