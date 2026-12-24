"""Only UI preferences: no academic content, entitlements or financial authority."""
TOOLS = frozenset("quick notes recall mastery materials courses timetable planner assistant autopilot tomorrow catchup practice rescue mistakes questions cgpa gpa report comeback growth allowances".split())
DEFAULT = {"missions_first": False, "pinned_tools": ["timetable", "notes", "planner", "courses", "quick", "cgpa"]}

def validate_layout(data):
    if not isinstance(data, dict) or set(data) != {"missions_first", "pinned_tools"} or type(data["missions_first"]) is not bool:
        raise ValueError("Invalid dashboard layout")
    pins=data["pinned_tools"]
    if not isinstance(pins,list) or not 1<=len(pins)<=6 or any(type(x) is not str or x not in TOOLS for x in pins) or len(set(pins))!=len(pins):
        raise ValueError("Invalid shortcuts")
    return {"missions_first":data["missions_first"],"pinned_tools":list(pins)}

def validate_write(data):
    if not isinstance(data,dict) or set(data)!={"expected_revision","layout"} or type(data["expected_revision"]) is not int or not 0<=data["expected_revision"]<2**63-1:
        raise ValueError("Invalid revision")
    return data["expected_revision"],validate_layout(data["layout"])
