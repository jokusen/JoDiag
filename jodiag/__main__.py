import argparse
import json
from .database import load, compare
def main():
    p=argparse.ArgumentParser(description="Offline DDT XML identification")
    p.add_argument("sources",nargs="+")
    p.add_argument("--group",required=True)
    p.add_argument("--ids",nargs=4,required=True)
    p.add_argument("--project")
    a=p.parse_args()
    print(json.dumps([{"source":s,"matches":compare(load(s),a.group,a.ids,a.project)} for s in a.sources],indent=2))
if __name__=="__main__":
    main()
