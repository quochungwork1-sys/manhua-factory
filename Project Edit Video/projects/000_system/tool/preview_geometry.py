"""Aspect-locked viewport and edge-aware coordinate callout placement."""
def viewport(width,height):
    units=max(22,int(min((height-100)/16,width*.44/9)))
    return 9*units,16*units

def callout(width,height,bounds):
    x1,y1,x2,y2=bounds
    right=(x1<108 and width-x2>=108) or width-x2>x1
    bx=min(width-98,x2+28) if right else max(10,x1-120)
    by=y1-95 if y1>=180 else min(height-100,y2+50)
    return max(10,min(width-98,bx)),max(10,min(height-58,by)),right,y1>=180
