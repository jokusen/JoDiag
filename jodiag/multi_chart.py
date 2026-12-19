"""Simultaneous aligned panels with separate scales; no resampling."""
import tkinter as tk
from tkinter import ttk
from .ui_style import BG,SURFACE,INK,ACCENT,MUTED
from .telemetry import layout


class MultiChart:
    def __init__(self,parent,series):
        if not series: raise ValueError("Keine darstellbaren Messwerte")
        self.series=series
        self.window=tk.Toplevel(parent)
        self.window.configure(background=BG)
        self.window.title("JoDiag – Messwertvergleich")
        self.window.geometry("900x740")
        ttk.Label(self.window,text="Bis zu vier Kanäle: gemeinsame Zeitachse, getrennte Einheitenskalen").pack(anchor="w",padx=8)
        self.selection=tk.Listbox(self.window,selectmode="extended",exportselection=False,height=min(5,len(series)))
        self.selection.pack(fill="x",padx=8)
        for s in series:self.selection.insert("end",f"{s.label} [{s.unit}]")
        self.selection.selection_set(0,min(3,len(series)-1))
        self.canvas=tk.Canvas(self.window,background=SURFACE,highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,padx=8,pady=8)
        self.selection.bind("<<ListboxSelect>>",self.draw)
        self.canvas.bind("<Configure>",self.draw)
    def draw(self,event=None):
        c=self.canvas;c.delete("all")
        series=[self.series[i] for i in self.selection.curselection()]
        try:(xmin,xmax),runs=layout(series)
        except ValueError as exc:
            c.create_text(10,10,anchor="nw",text=str(exc));return
        w=max(c.winfo_width(),260);h=max(c.winfo_height(),260)
        left,right=75,w-24
        band=(h-35)/len(series)
        def xp(x):return left+(x-xmin)/(xmax-xmin)*(right-left)
        for i,(s,rs) in enumerate(zip(series,runs)):
            top=i*band+24;bottom=(i+1)*band-14
            vals=[y for run in rs for _,y in run]
            c.create_text(left,i*band+3,anchor="nw",text=f"{s.label} [{s.unit}]")
            if not vals:
                c.create_text(left,top,anchor="nw",text="Keine gültigen Werte");continue
            ymin,ymax=min(vals),max(vals)
            if ymin==ymax:
                pad=max(abs(ymin)*.05,.5);ymin-=pad;ymax+=pad
            def yp(y):return bottom-(y-ymin)/(ymax-ymin)*(bottom-top)
            for k in range(3):
                y=top+(bottom-top)*k/2
                c.create_line(left,y,right,y,fill="#dddddd")
                c.create_text(left-5,y,anchor="e",text=f"{ymax-(ymax-ymin)*k/2:.4g}")
            for k in range(5):
                x=left+(right-left)*k/4
                c.create_line(x,top,x,bottom,fill="#eeeeee")
            for run in rs:
                coords=[v for x,y in run for v in (xp(x),yp(y))]
                if len(run)>1:c.create_line(*coords,fill=ACCENT,width=2)
                else:
                    x,y=coords;c.create_oval(x-3,y-3,x+3,y+3,fill=ACCENT,outline="")
        for k in range(5):
            c.create_text(left+(right-left)*k/4,h-29,text=f"{xmin+(xmax-xmin)*k/4:.4g}")
        c.create_text((left+right)/2,h-10,text=series[0].axis)
