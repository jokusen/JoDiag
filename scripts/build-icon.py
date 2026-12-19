"""Generate JoDiag PNG and ICO assets; Pillow is a build-only dependency."""
from pathlib import Path
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]/"jodiag"/"assets"
S=4
im=Image.new("RGBA",(512*S,512*S));d=ImageDraw.Draw(im)
def rect(box,r,fill,outline=None,width=1):
    d.rounded_rectangle(tuple(x*S for x in box),radius=r*S,fill=fill,outline=outline,width=width*S)
def line(points,color,width):
    coords=[(x*S,y*S) for x,y in points]
    d.line(coords,fill=color,width=width*S,joint="curve")
    radius=width*S/2
    for x,y in coords:
        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color)
rect((16,16,496,496),112,"#10283E")
rect((25,25,487,487),103,None,"#235674",8)
white="#E8F0F6"
line([(92,232),(143,137),(155,127),(169,124),(343,124),(357,127),(369,137),(420,232)],white,24)
line([(92,232),(80,245),(76,268),(76,344),(80,355),(92,360),(420,360),(432,355),(436,344),(436,268),(432,245),(420,232),(92,232)],white,24)
rect((100,348,160,394),14,white)
rect((352,348,412,394),14,white)
line([(111,296),(176,296),(209,268),(247,326),(283,267),(310,296),(401,296)],"#59E6DB",20)
ROOT.mkdir(exist_ok=True)
for size in (40,64,256):
    im.resize((size,size),Image.Resampling.LANCZOS).save(ROOT/f"jodiag-{size}.png")
im.resize((256,256),Image.Resampling.LANCZOS).save(ROOT/"jodiag.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
