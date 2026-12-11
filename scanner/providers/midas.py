from __future__ import annotations
import asyncio
import re
from html.parser import HTMLParser
import httpx

ASSETS_URL="https://www.midaskripto.com/kripto-paralar/"
ANNOUNCEMENTS_URL="https://www.midaskripto.com/listelenen-listeden-cikarilan-varlik-duyurulari/"

class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.in_anchor=False; self.anchor=[]; self.links=[]; self.in_li=False; self.li=[]; self.items=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a": self.in_anchor=True; self.anchor=[]
        if tag=="li": self.in_li=True; self.li=[]
    def handle_endtag(self,tag):
        if tag=="a" and self.in_anchor:
            self.links.append(" ".join("".join(self.anchor).split())); self.in_anchor=False
        if tag=="li" and self.in_li:
            self.items.append(" ".join("".join(self.li).split())); self.in_li=False
    def handle_data(self,data):
        if self.in_anchor: self.anchor.append(data)
        if self.in_li: self.li.append(data)

class MidasUniverseProvider:
    """Reads Midas Kripto's public asset directory and listing/delisting notices.
    This is a symbol availability universe, not a private trading API.
    """
    def __init__(self,base_url:str="https://www.midaskripto.com",timeout:float=20):
        self.base_url=base_url.rstrip("/"); self.timeout=timeout
    async def _get(self,client,path):
        response=await client.get(self.base_url+path,headers={"User-Agent":"Mozilla/5.0 AltcoinHunter/0.3","Accept":"text/html"})
        response.raise_for_status()
        return response.text
    @staticmethod
    def parse_symbols(html:str)->set[str]:
        parser=_PageParser(); parser.feed(html); symbols=set()
        for label in parser.links:
            match=re.search(r"·\s*([A-Z0-9]{2,20})\s*$",label)
            if match: symbols.add(match.group(1))
        return symbols
    @staticmethod
    def parse_statuses(html:str)->dict[str,bool]:
        parser=_PageParser(); parser.feed(html); statuses={}
        for item in parser.items:
            match=re.search(r"\b([A-Z0-9]{2,20})\s*\([^)]*\).*?(işleme açıldı|listeden çıkarıldı|listeden kaldırıldı)",item,re.I)
            if not match: continue
            symbol=match.group(1).upper()
            if symbol not in statuses:
                statuses[symbol]="işleme açıldı" in match.group(2).lower()
        return statuses
    async def fetch_symbols(self)->set[str]:
        async with httpx.AsyncClient(timeout=self.timeout,follow_redirects=True) as client:
            first=await self._get(client,"/kripto-paralar/")
            page_nums=[int(n) for n in re.findall(r'[?&]page=(\d+)',first)]
            max_page=max([1,*page_nums])
            pages=[first]
            sem=asyncio.Semaphore(5)
            async def get_page(n):
                async with sem: return await self._get(client,f"/kripto-paralar/?page={n}")
            if max_page>1:
                results=await asyncio.gather(*[get_page(n) for n in range(2,max_page+1)],return_exceptions=True)
                failed=[n for n,result in zip(range(2,max_page+1),results) if isinstance(result,Exception)]
                if failed: raise RuntimeError(f'Midas directory pages failed: {failed}')
                pages.extend(results)
            symbols=set().union(*(self.parse_symbols(page) for page in pages))
            if not symbols: raise ValueError("No symbols parsed from Midas public asset directory")
            try:
                notices=await self._get(client,"/listelenen-listeden-cikarilan-varlik-duyurulari/")
                for symbol,is_listed in self.parse_statuses(notices).items():
                    if is_listed: symbols.add(symbol)
                    else: symbols.discard(symbol)
            except Exception:
                # Directory still works; status of older notices remains unverified.
                pass
            return symbols
