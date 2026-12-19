"""Tk offline chart: one selected unit-bearing channel, no invented time axis."""
import tkinter as tk
from tkinter import ttk
from .ui_style import BG,SURFACE,INK,ACCENT,MUTED
from .telemetry import segments

class Chart:
    def __init__(self,parent,series):
        if not series:raise ValueError("Keine darstellbaren Messwerte")
        self.series=series
        self.window=tk.Toplevel(parent)
        self.window.configure(background=BG)
        self.window.title("JoDiag – Messwertverlauf (offline)")
        self.window.geometry("850x480")
        self.selection=ttk.Combobox(self.window,state="readonly",values=[f"{s.label} [{s.unit}]" for s in series])
        self.selection.pack(fill="x",padx=10,pady=8)
        self.canvas=tk.Canvas(self.window,background=SURFACE,highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,padx=10,pady=10)
        self.selection.current(0)
        self.selection.bind("<<ComboboxSelected>>",self.draw)
        self.canvas.bind("<Configure>",self.draw)
    def draw(self,event=None):
        s=self.series[self.selection.current()]
        c=self.canvas;c.delete("all")
        runs=segments(s);points=[p for r in runs for p in r]
        if not points:
            c.create_text(15,15,anchor="nw",text="Keine gültigen Messwerte in diesem Kanal",fill=MUTED);return
        w=max(c.winfo_width(),260);h=max(c.winfo_height(),180)
        left,right,top,bottom=70,w-20,20,h-48
        xs=[p[0] for p in points];ys=[p[1] for p in points]
        xmin,xmax=min(xs),max(xs);ymin,ymax=min(ys),max(ys)
        if xmin==xmax:xmax=xmin+1
        if ymin==ymax:
            pad=max(abs(ymin)*0.05,0.5);ymin-=pad;ymax+=pad
        def xy(p):
            x,y=p
            return left+(x-xmin)/(xmax-xmin)*(right-left),bottom-(y-ymin)/(ymax-ymin)*(bottom-top)
        for i in range(5):
            y=top+(bottom-top)*i/4
            c.create_line(left,y,right,y,fill="#dddddd")
            c.create_text(left-5,y,anchor="e",text=f"{ymax-(ymax-ymin)*i/4:.3g}")
            x=left+(right-left)*i/4
            c.create_text(x,bottom+12,text=f"{xmin+(xmax-xmin)*i/4:.3g}")
        c.create_line(left,top,left,bottom,right,bottom,fill="#333333")
        c.create_text((left+right)/2,h-15,text=s.axis)
        for run in runs:
            coords=[q for p in run for q in xy(p)]
            if len(run)>1:c.create_line(*coords,fill=ACCENT,width=2)
            else:
                x,y=coords;c.create_oval(x-3,y-3,x+3,y+3,fill=ACCENT,outline="")
