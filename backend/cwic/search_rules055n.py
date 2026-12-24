import re

def query_terms(value):
    if not isinstance(value,str) or not 2<=len(value.strip())<=80:raise ValueError('Invalid query')
    terms=tuple(dict.fromkeys(re.findall(r'[^\W_]+',value.casefold())))
    if not terms or len(terms)>6:raise ValueError('Invalid search terms')
    return terms

def tool_score(terms,name,category):
    names=set(re.findall(r'[^\W_]+',name.casefold()));cats=set(re.findall(r'[^\W_]+',category.casefold()))
    return sum(3*(t in names)+2*(t in cats) for t in terms)
