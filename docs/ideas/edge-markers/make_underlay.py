"""Draws the two underlays next to this file (A4 landscape): green with markers, and the markers alone for coloured
film. Needs OpenCV and reportlab (not a dependency of the portal)."""
import os

import cv2
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
W,H=297.,210.; M=15.; EDGE=9.; Q=3.   # page, marker side, marker from the page's edge, light border round a marker
GREEN=(0x8F/255,0xBF/255,0x73/255)
D=cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_250)
xs=[EDGE+M/2,W/2,W-EDGE-M/2]; ys=[H-EDGE-M/2,H/2,EDGE+M/2]
MARKS={100+n:(x,y) for n,(x,y) in enumerate((x,y) for y in ys for x in xs if (x,y)!=(W/2,H/2))}
def make(path,ground):
    c=canvas.Canvas(path,pagesize=(W*mm,H*mm)); c.setTitle('Unterlage Kamera, A4 quer, 100 %')
    if ground: c.setFillColorRGB(*GREEN); c.rect(0,0,W*mm,H*mm,stroke=0,fill=1)
    for no,(x,y) in MARKS.items():
        if ground: c.setFillColorRGB(1,1,1); c.rect((x-M/2-Q)*mm,(y-M/2-Q)*mm,(M+2*Q)*mm,(M+2*Q)*mm,stroke=0,fill=1)
        b=cv2.aruco.generateImageMarker(D,no,6); s=M/6; c.setFillColorRGB(0,0,0)
        for r in range(6):   # runs of black, a hair larger: no light seams between them
            k=0
            while k<6:
                if b[r,k]: k+=1; continue
                e=k
                while e<6 and not b[r,e]: e+=1
                dn=0.03 if r<5 and not b[r+1,k:e].any() else 0
                c.rect((x-M/2+k*s)*mm,(y+M/2-(r+1)*s-dn)*mm,((e-k)*s)*mm,(s+dn)*mm,stroke=0,fill=1); k=e
    c.setFillColorRGB(0,0,0); c.setStrokeColorRGB(0,0,0); c.setLineWidth(.25*mm)
    x0,y0=32.,8.   # the ruler, in the margin between two markers
    c.line(x0*mm,y0*mm,(x0+100)*mm,y0*mm)
    for i in range(11): c.line((x0+10*i)*mm,y0*mm,(x0+10*i)*mm,(y0+(4 if i%5==0 else 2.5))*mm)
    c.setFont('Helvetica',7); c.drawString(x0*mm,(y0-3.5)*mm,'100 mm: nachmessen (Druck 100 %)')
    c.drawString((W/2+18)*mm,(y0-3.5)*mm,'Fläche innen frei lassen')
    c.setFont('Helvetica-Bold',9); c.drawString(32*mm,(H-8)*mm,'OBEN'); c.save()
if __name__=='__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    make(os.path.join(here, 'unterlage-gruen-A4.pdf'), True)
    make(os.path.join(here, 'unterlage-nur-marken-A4.pdf'), False)
