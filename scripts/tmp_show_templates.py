import json
from mgwiki_editor.core import Wiki
wiki = Wiki()
for name in ["Endrika:Cite book", "Endrika:Cite web", "Endrika:Cite journal", "Endrika:Reflist"]:
    data = wiki.site("mg").simple_request(
        action="query", titles=name, prop="revisions", rvprop="content", rvslots="main",
        formatversion=2,
    ).submit()
    p = data["query"]["pages"][0]
    text = p["revisions"][0]["slots"]["main"]["content"]
    print("==", name, len(text))
    print(text[:600].replace("\n", "\\n"))
