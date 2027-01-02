"""Python-style lexical layout that feeds the same typed core parser."""
import ast
import io
import json
import re
import tokenize
from .compiler import Token, CompileError, KEYWORDS

ALIASES = {'def':'fn','int':'Int','bool':'Bool','str':'String','None':'Void',
           'True':'true','False':'false','and':'&&','or':'||','not':'not'}
PUNCT = set('. -> == != <= >= ( ) { } , : + - * / % < > ='.split())

def looks_indented(source):
    for line in source.splitlines():
        stripped=line.strip()
        if stripped and not stripped.startswith(('#','//')):
            return bool(re.match(r'(?:pub\s+def|def|print|let|import)\b|[A-Za-z_]\w*\s*=(?!=)',stripped))
    return False

def lex_indented(source):
    """Emit the existing block and statement tokens, retaining source locations."""
    out=[]; logical=[]; depth=0; awaiting=False; last=(1,0)
    for number,line in enumerate(source.splitlines(),1):
        if '\t' in re.match(r'^\s*',line).group():
            raise CompileError(f"{number}:{line.index(chr(9))+1}: indentation must use spaces, not tabs")
    def tok(kind,value,pos): return Token(kind,value,pos[0],pos[1]+1)
    def fail(pos,msg): raise CompileError(f'{pos[0]}:{pos[1]+1}: {msg}')
    try:
        for t in tokenize.generate_tokens(io.StringIO(source).readline):
            k,v,pos=t.type,t.string,t.start; last=pos
            if k in (tokenize.NL,tokenize.COMMENT): continue
            if k==tokenize.INDENT:
                if not awaiting: fail(pos,'unexpected indentation')
                depth+=1; awaiting=False; continue
            if k==tokenize.DEDENT:
                if awaiting: fail(pos,'expected an indented block')
                depth-=1; out.append(tok('}','}',pos)); continue
            if k==tokenize.ENDMARKER:
                if awaiting: fail(pos,'expected an indented block')
                break
            if k==tokenize.NEWLINE:
                if not logical: continue
                if len(logical)>1 and logical[0].value=='pub' and logical[1].kind=='fn':
                    logical[0]=Token('pub','pub',logical[0].line,logical[0].col)
                if logical[-1].kind==':':
                    if logical[0].kind not in ('pub','fn','if','else','while'):
                        fail(pos,'only a block header may end with colon')
                    logical[-1]=tok('{','{',(logical[-1].line,logical[-1].col-1))
                    awaiting=True
                else:
                    if logical[0].kind in ('pub','fn','if','else','while'):
                        fail(pos,'expected colon after block header')
                    if logical[-1].kind != ';':
                        logical.append(tok(';',';',pos))
                out.extend(logical); logical=[]; continue
            if awaiting: fail(pos,'expected an indented block')
            if k==tokenize.NAME:
                v=ALIASES.get(v,v)
                kind=v if v in KEYWORDS or v in ('&&','||','!','not') else 'id'
            elif k==tokenize.NUMBER and re.fullmatch(r'[0-9]+',v): kind='int'
            elif k==tokenize.NUMBER and re.fullmatch(r'(?:[0-9]+\.[0-9]+(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+)',v): kind='float'
            elif k==tokenize.STRING:
                if not v.startswith(('"',"'")) or v.startswith(('"""',"'''")):
                    fail(pos,'only ordinary single/double quoted strings are supported')
                # Restricted escapes avoid Python-specific string semantics.
                if re.search(r'\\(?![\\\"\'nrt])',v):
                    fail(pos,'unsupported string escape')
                try:
                    val=ast.literal_eval(v)
                    if '\0' in val: fail(pos,'NUL is not allowed in strings')
                    val.encode('utf-8')
                    v=json.dumps(val,ensure_ascii=False); kind='string'
                except (ValueError,SyntaxError,UnicodeError): fail(pos,'invalid string literal')
            elif k==tokenize.OP and (v in PUNCT or (v==';' and depth==0)): kind=v
            else: fail(pos,f'unsupported token {v!r}')
            logical.append(tok(kind,v,pos))
    except tokenize.TokenError as e:
        fail(e.args[1] if len(e.args)>1 else last,str(e.args[0]))
    except IndentationError as e:
        fail((e.lineno or last[0],max(0,(e.offset or 1)-1)),'inconsistent indentation')
    out.append(tok('eof','',last)); return out
