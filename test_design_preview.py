#!/usr/bin/env python3
"""Compare frozen historic preview markup; never sends or authorizes delivery."""
import json
import sys
from pathlib import Path
from html.parser import HTMLParser
from delivery_guard import EmailStructure, html_digest
from editorial_scanning import enhance

class Copy(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.in_style=False
    def handle_starttag(self,tag,attrs):
        if tag=="style": self.in_style=True
    def handle_endtag(self,tag):
        if tag=="style": self.in_style=False
    def handle_data(self,data):
        if not self.in_style: self.parts.append(data)
    def normalized(self):
        return " ".join(" ".join(self.parts).split())

def structure(html):
    parser=EmailStructure()
    parser.feed(html)
    return parser

def plain(html):
    parser=Copy()
    parser.feed(html)
    return parser.normalized()

def main(data_path, before_path, after_path):
    data=json.loads(Path(data_path).read_text())
    assert data["issue_number"]=="007"
    before=Path(before_path).read_text()
    after=Path(after_path).read_text()
    original, proposed=map(structure,(before,after))
    for attr in ("links","images","sections","clickable_items","black_strips","placeholder_tiles"):
        assert getattr(original,attr)==getattr(proposed,attr), f"Changed {attr}"
    copy=plain(after)
    for section in ("top3","new_discoveries","worth_reconsidering","unavailable"):
        for item in enhance(data)[section]:
            for field in ("title","dates","venue","description","price","booking"):
                value=item.get(field)
                if not value or (section=="unavailable" and field not in ("title","dates","booking")): continue
                if field=="title": value=item.get("display_title",value)
                if field=="booking" and item.get("price","").strip().lower()=="free" and value.strip().lower()=="free entry; no registration required":
                    value="No registration required"
                elif field=="booking" and value.strip().lower()==item.get("price","").strip().lower(): value=item["price"]
                assert " ".join(value.split()) in copy, (field,item.get("title"),value)
    assert "Explore the full event calendar on our website" in copy
    cta=after.split('class="calendar-link"',1)[1].split("</a>",1)[0]
    assert "display:inline-block" in cta and "text-decoration:underline" in cta
    assert "background:" not in cta and "border:" not in cta
    assert data["disclaimer"] in copy
    assert "Unsubscribe" in copy and "No tracking service is used." in copy
    print(json.dumps({"reference_issue":"007","original_sha256":html_digest(before),"proposed_sha256":html_digest(after),
        "links":len(proposed.links),"images":len(proposed.images),"event_rows":sum(x[0]=="event-card-link" for x in proposed.clickable_items),
        "identical_links_images_sections":True,"event_fact_copy_preserved":True,
        "scope":"historical design comparison only; not a delivery artifact or authorization"},indent=2))
if __name__=="__main__":
    main(*sys.argv[1:])
