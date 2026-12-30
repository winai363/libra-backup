"""Read-only competitor check for new-book topics (rule of 30 Dec 2026 in CLAUDE.md; public pages, logged out).

    python3 scripts/probe_amazon_topics.py us-print|mx-kindle OUT.json "query" ...   (about 4-5 queries a minute)
Counts books under the sales-rank line with fewer than 50 reviews. Only the store-wide rank counts, never a
sub-category rank, and reviews come from the book page. "listed 0" means Amazon refused the read: run it again.
"""
import re,json,sys,time,html,urllib.request,urllib.parse,gzip
from concurrent.futures import ThreadPoolExecutor
TLD,INDEX,STORE,LINE={"us-print":("com","stripbooks","Libros|Books",100000),"mx-kindle":("com.mx","digital-text","Tienda Kindle",10000)}[sys.argv[1]]
END=time.time()+60
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
def get(u):
    if time.time()>END: return ''
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA,'Accept-Language':'es-US,es;q=0.9','Accept-Encoding':'gzip','Accept':'text/html'}),timeout=12); d=r.read()
        return (gzip.decompress(d) if d[:2]==b'\x1f\x8b' else d).decode('utf8','replace')
    except Exception as e: return ''
n=lambda s:int(re.sub(r'\D','',s)) if s else None
def det(k):
    x=get(f'https://www.amazon.{TLD}/dp/'+k['asin']); k['read']=bool(x) and 'productTitle' in x
    t=html.unescape(re.sub(r'<[^>]+>',' ',x)); m=re.search(r'(?:nº\s?|#)([\d.,]+)\s+(?:en|in)\s+(?:'+STORE+r')\s*\(\s*(?:Ver|See)',t); k['rank']=n(m.group(1)) if m else None
    m=re.search(r'id="acrCustomerReviewText"[^>]*>\s*\(?([\d.,]+)',x); k['reviews']=n(m.group(1)) if m else (0 if k['read'] else None)
    g=lambda r:(re.search(r,t) or [None,''])[1].strip()
    k['pages']=g(r'([\d,]+) (?:páginas|pages)'); k['pub']=g(r'(?:Fecha de publicación|Publication date)[\s:\u200e\u200f‏‎]*(\d{1,2} \w+ \d{4}|\w+ \d{1,2}, \d{4})'); k['publisher']=g(r'(?:Editorial|Publisher)[\s:\u200e\u200f‏‎]+([^\n:]{3,40})'); m=re.search(r'class="a-offscreen">([^<]+)',x); k['price']=m[1] if m else ''
def q(t):
    x=get(f'https://www.amazon.{TLD}/s?k={urllib.parse.quote_plus(t)}&i={INDEX}')
    o=[];seen=set()
    for c in re.split(r'(?=<div[^>]*data-component-type="s-search-result")',x)[1:]:
        c0=c[:60000]; a=re.search(r'data-asin="(\w{10})"',c0); h=re.search(r'<h2[^>]*>(.*?)</h2>',c0,re.S)
        if not a or a[1] in seen or re.search('Patrocinado|Sponsored',c0): continue
        seen.add(a[1]); o.append({'asin':a[1],'title':html.unescape(re.sub('<[^>]+>','',h[1])).strip()[:120] if h else ''})
    o=o[:16]
    with ThreadPoolExecutor(4) as p: list(p.map(det,o))
    return o
R={}
f=sys.argv[2]
for t in sys.argv[3:]:
    o=R[t]=q(t); json.dump({'date':'2026-12-30','marketplace':f'{TLD} {INDEX}, logged out','queries':R},open(f,'w'),ensure_ascii=False,indent=1)
    ok=[k for k in o if k['rank'] and k['rank']<=LINE and k['reviews'] is not None and k['reviews']<50]
    print('\n==',t,'| listed',len(o),'read',sum(k['read'] for k in o),'ranked',sum(bool(k['rank']) for k in o),'| PASS',len(ok))
    for k in sorted([k for k in o if k['rank']],key=lambda k:k['rank'])[:7]: print('  ',k['rank'],'rev',k['reviews'],k['asin'],k['title'][:80],'|',k.get('pages'),k.get('pub'),k.get('publisher','')[:25],k.get('price'))
