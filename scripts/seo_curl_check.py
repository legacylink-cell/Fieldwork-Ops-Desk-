import re, sys, subprocess
U = sys.argv[1]
routes = sys.argv[2:]
for p in routes:
    r = subprocess.run(["curl", "-s", "-w", "\n%{http_code}", U + p], capture_output=True, text=True)
    h, code = r.stdout.rsplit("\n", 1)
    i = h.find('<div id="root"')
    b = h[i:h.rfind("</body>")] if i >= 0 else ""
    t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", b)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"&[a-z#0-9]+;", " ", t)
    title = re.search(r"<title>([^<]*)", h)
    desc = re.search(r'name="description" content="([^"]*)', h)
    can = re.search(r'rel="canonical" href="([^"]*)', h)
    og = re.search(r'property="og:title" content="([^"]*)', h)
    h1 = re.findall(r"<h1[^>]*>([\s\S]*?)</h1>", b)
    h1t = re.sub(r"<[^>]+>", "", h1[0]).strip() if h1 else ""
    ld = len(re.findall(r"application/ld\+json", h))
    print(f"{p}|{code}|{len(t.split())}|{len(h1)}|{h1t[:70]}|{(title.group(1) if title else '')}|{len(desc.group(1)) if desc else 0}|{can.group(1) if can else '-'}|og={'y' if og else 'n'}|ld={ld}|tel={'y' if 'tel:+19083007491' in b else 'n'}")
