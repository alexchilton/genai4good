"""Character count of each proposal section against its portal limit.

python docs/proposal/count.py   (prints name, characters, limit; OVER where a section is too long)
"""
import pathlib
import re

text = pathlib.Path(__file__).with_name("narrative_draft.md").read_text()
total = 0
for name, limit, body in re.findall(r"<!-- section: (\w+) (\d+) -->\n(.*?)<!-- end -->", text, re.S):
    n = len(body.strip())
    total += n
    print(f"{name:13s} {n:5d} / {limit:5s} {'OVER' if n > int(limit) else ''}")
print(f"{'total':13s} {total:5d} / 19000 {'OVER' if total > 19000 else ''}")
