"""Optional DDT4all display-only translation. No ECU/request data mutations."""
import argparse
import functools
import json
import os
from pathlib import Path
import sys
from .translate import Translator

def german():
    return Translator(json.loads(Path(__file__).with_name("de.json").read_text(encoding="utf-8")))

def apply_label(label, translator):
    if label is None:
        return
    original = label.text()
    translated = translator.translate(original)
    if translated != original:
        label.setText(translated)
        label.setToolTip((label.toolTip()+"\n" if label.toolTip() else "")+"Original: "+original)

def wrap(cls, method, attr, translator):
    original = getattr(cls, method)
    if getattr(original, "_jodiag_display_hook", False):
        return
    @functools.wraps(original)
    def decorated(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        apply_label(getattr(self, attr, None) if attr else self, translator)
        return result
    decorated._jodiag_display_hook = True
    setattr(cls, method, decorated)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ddt-root", type=Path, required=True)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    root = args.ddt_root.resolve()
    if not (root/"src/ddt4all/main.py").is_file():
        parser.error("DDT4all source installation not found")
    os.chdir(root)
    sys.path.insert(0, str(root/"src"))
    from ddt4all.ui.displaymod.display_widget import DisplayWidget
    from ddt4all.ui.displaymod.label_widget import LabelWidget
    translator = german()
    for name in ("initXML","initJson"):
        wrap(DisplayWidget,name,"qlabel",translator)
        wrap(LabelWidget,name,None,translator)
    if args.self_test:
        from PyQt5.QtWidgets import QApplication,QLabel
        app=QApplication([])
        label=QLabel("Regime moteur")
        apply_label(label,translator)
        assert label.text()=="Motordrehzahl"
        assert "Original: Regime moteur" in label.toolTip()
        print("PASS: presentation-only hooks, no vehicle connection")
        return
    sys.argv=[sys.argv[0]]
    from ddt4all.main import main as launch
    launch()

if __name__=="__main__":
    main()
