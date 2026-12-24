"""Conservative source preflight. NOT a Dart parser, analyzer or type checker."""
import argparse
import json
import re
from pathlib import Path

IDENT = re.compile(r'[A-Za-z_$][\w$]*')
CONDITIONAL = re.compile(r"\bif\s*\([^)]*\)\s*(['\"])([^'\"\n]+)\1")
DIRECTIVE = re.compile(r'''\b(?:import|export|part)\s+(?:of\s+)?(['"])([^'"\n]+)\1''')

class LexicalAudit:
    def __init__(self, text):
        self.text = text
        self.i = 0
        self.errors = []
        self.code = list(' ' if c != '\n' else '\n' for c in text)
    def error(self, at, message):
        self.errors.append({'line': self.text.count('\n', 0, at)+1, 'column': at-self.text.rfind('\n',0,at), 'message':message})
    def starts(self, value):
        return self.text.startswith(value,self.i)
    def string(self, raw=False):
        start = self.i
        quote = self.text[self.i]
        delim = quote*3 if self.starts(quote*3) else quote
        self.i += len(delim)
        while self.i < len(self.text):
            if self.starts(delim):
                self.i += len(delim)
                return
            c = self.text[self.i]
            if c=='\n' and len(delim)==1:
                self.error(start,'Unterminated single-line string'); return
            if not raw and c=='\\': self.i += 2; continue
            if not raw and self.starts('${'):
                self.i += 2
                self.region(interpolation=True)
                continue
            self.i += 1
        self.error(start,'Unterminated string')
    def comment(self):
        start=self.i; self.i+=2; depth=1
        while self.i<len(self.text) and depth:
            if self.starts('/*'): depth+=1; self.i+=2
            elif self.starts('*/'): depth-=1; self.i+=2
            else: self.i+=1
        if depth:self.error(start,'Unterminated block comment')
    def region(self, interpolation=False):
        stack=[]
        while self.i<len(self.text):
            c=self.text[self.i]
            if self.starts('//'):
                end=self.text.find('\n',self.i); self.i=len(self.text) if end<0 else end; continue
            if self.starts('/*'):self.comment();continue
            if c in ('r','R') and self.i+1<len(self.text) and self.text[self.i+1] in "\"'" and (self.i==0 or not (self.text[self.i-1].isalnum() or self.text[self.i-1] in '_$')):
                self.i+=1;self.string(True);continue
            if c in "\"'":self.string();continue
            if c in '([{':stack.append((c,self.i))
            elif c in ')]}':
                if not stack and interpolation and c=='}':self.i+=1;return
                if not stack or stack[-1][0] != {')':'(',']':'[','}':'{'}[c]:
                    self.error(self.i,f'Unexpected {c} (expected matching opener)')
                    if stack:stack.pop()
                else:stack.pop()
            if not interpolation:self.code[self.i]=c
            self.i+=1
        for c,at in stack:self.error(at,f'Unclosed {c}')
        if interpolation:self.error(max(0,self.i-1),'Unterminated string interpolation')
    def run(self):
        self.region();return self.errors

def audit(root):
    root=Path(root).resolve(); files=sorted(root.rglob('*.dart')); issues=[]; package_refs=set(); links=0
    lock=(root/'pubspec.lock').read_text(encoding='utf-8')
    packages=set(re.findall(r'^  ([a-zA-Z0-9_]+):\s*$',lock,re.M))|{'campusos_mobile'}
    for path in files:
        text=path.read_text(encoding='utf-8-sig'); scan=LexicalAudit(text); errors=scan.run(); masked=''.join(scan.code)
        for e in errors:issues.append({'file':path.relative_to(root).as_posix(),**e})
        references=[]
        for match in DIRECTIVE.finditer(text):
            if not re.match(r'\b(?:import|export|part)\b',masked[match.start():]):continue
            references.append(match)
            # Validate conditional URI alternatives as well. A simple missing
            # terminator is detectable here; the Dart parser handles all grammar.
            end=match.end()
            while True:
                alt=CONDITIONAL.match(text, end) or CONDITIONAL.match(text, end+len(text[end:])-len(text[end:].lstrip()))
                if alt is None:break
                references.append(alt);end=alt.end()
            suffix=masked[end:]
            if not re.match(r'\s*(?:(?:deferred|as|show|hide)\b[^;\n]*\s*)?;',suffix):
                issues.append({'file':path.relative_to(root).as_posix(),'line':text.count('\n',0,match.start())+1,'message':'Directive terminator not recognized; inspect syntax'})
        for match in references:
            uri=match[2]; links+=1; target=None
            if uri.startswith('dart:'):continue
            if uri.startswith('package:'):
                pkg,_,rel=uri[8:].partition('/');package_refs.add(pkg)
                if pkg not in packages:issues.append({'file':path.relative_to(root).as_posix(),'line':text.count('\n',0,match.start())+1,'message':f'Package not in lock: {pkg}'})
                if pkg=='campusos_mobile':target=root/'lib'/rel
            elif ':' not in uri:target=path.parent/uri
            if target is not None and not target.is_file():issues.append({'file':path.relative_to(root).as_posix(),'line':text.count('\n',0,match.start())+1,'message':f'Missing local directive target: {uri}'})
    return {'dart_files':len(files),'directive_references':links,'package_references':sorted(package_refs),'issues':issues,'native_parser_executed':False,'type_analysis_executed':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mobile_root',type=Path);args=p.parse_args()
    report=audit(args.mobile_root); print(json.dumps(report,indent=2));raise SystemExit(1 if report['issues'] or not report['dart_files'] else 0)
