"""Offline regression summaries for document review and advisory context."""
from . import document_review as d,knowledge_store as k,knowledge_bridge as b,hypothesis_lab as h,dynamic_lab

def run_all():
    r=d.scan_pages(["Troubleshooting\n"+"test point "*20,""],{"type":"local_file","reference":"synthetic.pdf","sha256":"a"*64,"license_note":"synthetic"})
    index=k.seed()
    original=h.from_dynamic(dynamic_lab.make("motor_idle_trim"))
    attached=b.attach(original,index,include_general=True)
    context=b.context(index,"motor_trim",include_general=True)
    cases={
        "page_mapping":r["page_count"]==2 and r["pages"][0]["page"]==1 and r["pages"][1]["page"]==2,
        "visual_review":r["visual_review_pages"]==1 and not r["knowledge_promoted"],
        "context":bool(context["references"]) and not context["evidence_added"],
        "simulation_separation":not attached["reading_context"]["references"] and attached["hypotheses"]==original["hypotheses"] and attached["next_tests"]==original["next_tests"],
    }
    return [{"scenario":"document_"+n,"kind":"simulation","hardware_access":False,"passed":bool(ok)} for n,ok in cases.items()]
