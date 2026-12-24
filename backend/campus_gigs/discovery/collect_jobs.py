"""CLI: python backend/campus_gigs/discovery/collect_jobs.py config.json output.json"""
import json
import sys
from pathlib import Path
if __package__ is None or __package__ == "":
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from campus_gigs.discovery.collector import collect

if __name__ == "__main__":
    if len(sys.argv)!=3: raise SystemExit("Usage: collect_jobs.py config.json output.json")
    data=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    result=collect(data)
    dest=Path(sys.argv[2]);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"Boards checked: {result['boards_checked']}; candidates: {len(result['candidates'])}; errors: {len(result['errors'])}")
    if result["errors"]: raise SystemExit("One or more approved job feeds failed; review generated report")
