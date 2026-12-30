from pathlib import Path

p = Path(r"D:\Agent_learn\web\css\pixel.css")
t = p.read_text(encoding="utf-8")

old = """.main {
  display: flex;
  flex-direction: column;
  min-width: 0;"""
new = """.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;"""
assert old in t, ".main block not found"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("main flex:1 ok")
