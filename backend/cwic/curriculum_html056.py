"""Reviewed explicit HTML tables only. No inferred departments, grades or credits."""
from html.parser import HTMLParser
import json,re
from .curriculum_csv056 import FIELDS
from .registry_rules055n import reviewed_rows

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.tables=[];self.table=None;self.row=None;self.cell=None;self.hidden=[];self.bad=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in {'script','style','template','noscript'}:
            self.hidden.append(tag);return
        if self.hidden:return
        if tag=='table':
            if self.table is not None:raise ValueError('Nested curriculum tables not supported')
            self.table=[];self.bad=False
        elif self.table is not None:
            if tag=='tr':
                if self.row is not None:raise ValueError('Unclosed row')
                self.row=[]
            elif tag in {'td','th'} and self.row is not None:
                if self.cell is not None:raise ValueError('Unclosed cell')
                if attrs.get('rowspan','1')!='1' or attrs.get('colspan','1')!='1':self.bad=True
                self.cell=[]
            elif tag=='br' and self.cell is not None:self.cell.append(' ')
    def handle_endtag(self,tag):
        if self.hidden:
            if tag==self.hidden[-1]:self.hidden.pop()
            return
        if self.table is None:return
        if tag in {'td','th'} and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            if self.cell is not None:raise ValueError('Unclosed cell')
            if len(self.table)>1000:raise ValueError('Too many curriculum rows')
            if self.row:self.table.append(self.row)
            self.row=None
        elif tag=='table':
            if self.row is not None or self.cell is not None:raise ValueError('Unclosed row')
            if self.table:self.tables.append((self.table,self.bad))
            self.table=None
    def handle_data(self,data):
        if not self.hidden and self.cell is not None:self.cell.append(data)

def canonical_html(raw,university_code,university_name):
    if not isinstance(raw,bytes) or not 0<len(raw)<=1024*1024:raise ValueError('Invalid curriculum size')
    parser=Tables();parser.feed(raw.decode('utf-8-sig'));parser.close()
    if parser.table is not None or parser.hidden:raise ValueError('Incomplete HTML')
    matches=[]
    for table,bad in parser.tables:
        headers=tuple(re.sub(r'[^a-z0-9]+','_',x.casefold()).strip('_') for x in table[0])
        if headers==FIELDS:
            if bad or any(len(row)!=len(FIELDS) for row in table[1:]):raise ValueError('Ambiguous curriculum cells')
            matches.extend(dict(zip(FIELDS,row)) for row in table[1:])
    canonical=json.dumps({'university':{'code':university_code,'name':university_name},'courses':matches},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    reviewed_rows(canonical)
    return canonical
