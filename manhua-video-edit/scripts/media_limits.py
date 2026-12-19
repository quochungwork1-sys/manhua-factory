"""Bound raster allocation while preserving the camera canvas aspect."""
import math

def raster_geometry(cw,ch,fw,fh,max_pixels=32000000,max_side=8192):
    preferred=4 if cw*ch<3500000 else 2
    unit=math.gcd(cw,ch);uw,uh=cw//unit,ch//unit
    units=min(unit*preferred,max_side//max(uw,uh),math.isqrt(max_pixels//(uw*uh)))
    if units<1:raise ValueError('Canvas aspect exceeds raster limits')
    width,height=uw*units,uh*units
    factor=width/cw
    return width,height,max(1,min(width,round(fw*factor))),max(1,min(height,round(fh*factor)))
