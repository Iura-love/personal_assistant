import urllib.request

css = urllib.request.urlopen("http://127.0.0.1:8000/static/css/pixel.css").read().decode()
i = css.find(".main {")
block = css[i : i + 120]
print(block)
print("has flex:1", "flex: 1;" in block)
print("empty-state auto margin", "margin: 8vh auto 0" in css)
print("composer auto margin", "margin: 0 auto" in css)
