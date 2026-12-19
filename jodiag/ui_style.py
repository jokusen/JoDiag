"""Consistent dependency-free desktop theme."""
from tkinter import ttk

BG="#EDF2F7"
SURFACE="#FFFFFF"
INK="#14283C"
MUTED="#506579"
NAV="#10283E"
NAV_ACTIVE="#235674"
ACCENT="#086C88"
BORDER="#CEDAE4"

def apply(root):
    root.configure(background=BG)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",font=("TkDefaultFont",10),foreground=INK,background=BG)
    style.configure("TFrame",background=BG)
    style.configure("Card.TFrame",background=SURFACE)
    style.configure("TLabel",background=BG,foreground=INK)
    style.configure("Card.TLabel",background=SURFACE)
    style.configure("Title.TLabel",font=("TkDefaultFont",19,"bold"))
    style.configure("Subtle.TLabel",foreground=MUTED)
    style.configure("Metric.TLabel",font=("TkDefaultFont",15,"bold"),background=SURFACE,foreground=ACCENT)
    style.configure("MetricCaption.TLabel",background=SURFACE,foreground=MUTED)
    style.configure("TButton",padding=(10,6),background=SURFACE,bordercolor=BORDER,relief="flat")
    style.map("TButton",background=[("active","#DCEAF3"),("disabled","#E3E9EF")],foreground=[("disabled","#8393A2")])
    style.configure("Primary.TButton",background=ACCENT,foreground="#FFFFFF",padding=(12,8),bordercolor=ACCENT)
    style.map("Primary.TButton",background=[("active","#08546B"),("disabled","#AABDC7")],foreground=[("disabled","#E9EFF4")])
    style.configure("Nav.TButton",anchor="w",background=NAV,foreground="#E8F0F6",padding=(14,11),bordercolor=NAV)
    style.map("Nav.TButton",background=[("active",NAV_ACTIVE)],foreground=[("active","#FFFFFF")])
    style.configure("NavActive.TButton",anchor="w",background=NAV_ACTIVE,foreground="#FFFFFF",padding=(14,11),bordercolor=NAV_ACTIVE)
    style.map("NavActive.TButton",background=[("active",NAV_ACTIVE)])
    style.configure("TNotebook",background=BG,borderwidth=0)
    style.configure("TNotebook.Tab",padding=(12,7))
    style.map("TNotebook.Tab",background=[("selected",SURFACE)])
    style.layout("Workspace.TNotebook.Tab",[])
    style.configure("Workspace.TNotebook",borderwidth=0,background=BG)
    style.configure("Treeview",background=SURFACE,fieldbackground=SURFACE,foreground=INK,rowheight=27,bordercolor=BORDER)
    style.configure("Treeview.Heading",background="#DDE8F0",foreground=INK,font=("TkDefaultFont",10,"bold"),padding=(5,6))
    style.map("Treeview",background=[("selected",NAV_ACTIVE)],foreground=[("selected","#FFFFFF")])
    style.configure("TLabelframe",background=BG,bordercolor=BORDER)
    style.configure("TLabelframe.Label",background=BG,foreground=MUTED)
    return style
