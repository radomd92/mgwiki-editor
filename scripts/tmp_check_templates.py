import json
from mgwiki_editor.core import Wiki

wiki = Wiki()
names = [
    "Endrika:Reflist", "Endrika:Cite book", "Endrika:Cite web", "Endrika:Cite journal",
    "Endrika:NoteTag", "Endrika:NoteFoot", "Endrika:Lahatsoratra antsipirihany",
    "Endrika:Infobox", "Endrika:Div col", "Endrika:Div col end", "Endrika:Sisterlinks",
    "Endrika:Authority control", "Endrika:Portal", "Endrika:Wayback", "Endrika:Dead link",
    "Endrika:Refbegin", "Endrika:Refend", "Endrika:Cquote", "Endrika:Cquote2",
    "Endrika:Le", "Endrika:NoteTA", "Endrika:Legal", "Endrika:-", "Endrika:Clear",
    "Endrika:Citation", "Endrika:Main", "Endrika:See also", "Endrika:Ill",
]
data = wiki.site("mg").simple_request(
    action="query", titles="|".join(names), prop="info", formatversion=2,
).submit()
out = {}
for p in data["query"]["pages"]:
    out[p["title"]] = "missing" if p.get("missing") else "exists"
print(json.dumps(out, ensure_ascii=False, indent=1))
