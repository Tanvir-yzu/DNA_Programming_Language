/* Lower CLI shorthand to the brace syntax consumed by the bootstrap.
 * Spans point into the source buffer. Never rewrite strings or comments. */
#include <ctype.h>

typedef struct { const char *start, *end; } Span;

static int same(Span s,const char *word){
    return (size_t)(s.end-s.start)==strlen(word) && !memcmp(s.start,word,strlen(word));
}
static int identifier(char c){return isalpha((unsigned char)c)||c=='_';}
static Span token(const char *p){
    while(*p==' '||*p=='\t'||*p=='\r') p++;
    const char *start=p;
    if(identifier(*p)){
        do {p++;} while(identifier(*p)||isdigit((unsigned char)*p));
    }else if(*p=='"'){
        p++;
        while(*p && *p!='"'){
            if(*p=='\\' && p[1]) p++;
            p++;
        }
        if(*p) p++;
    }else if(*p=='#'||(*p=='/' && p[1]=='/')){
        while(*p && *p!='\n') p++;
    }else if(*p){
        p++;
        if(*start=='=' && *p=='=') p++;
    }
    return (Span){start,p};
}

/* Consume a sequence of tokens only when the whole pattern matches. */
static int matches(const char **cursor,const char *pattern){
    const char *p=*cursor;
    while(*pattern){
        Span a=token(p),b=token(pattern);
        size_t n=(size_t)(b.end-b.start);
        if(a.end-a.start!=b.end-b.start || memcmp(a.start,b.start,n)) return 0;
        pattern=b.end;
        p=a.end;
    }
    *cursor=p;
    return 1;
}

typedef struct Binding {Span name; struct Binding *next;} Binding;
static int declare_name(Binding **names,Span name){
    size_t n=(size_t)(name.end-name.start);
    for(Binding *b=*names;b;b=b->next)
        if((size_t)(b->name.end-b->name.start)==n && !memcmp(b->name.start,name.start,n))return 0;
    Binding *b=malloc(sizeof(*b));
    if(!b)return -1;
    *b=(Binding){name,*names};
    *names=b;
    return 1;
}

/* Print labels as data, never as C format strings. */
static void print_prefix(FILE *out,Span literal,size_t trim,int space){
    fputs("write_text(",out);
    fwrite(literal.start,1,(size_t)(literal.end-literal.start)-1-trim,out);
    if(space)fputc(' ',out);
    fputs("\"); ",out);
}

enum { USE_FRONTEND = 2 };

static int lower_source(const char *p,FILE *out){
    int first=1,script=0,start=1,parens=0,braces=0,implicit_main=0,rc=0;
    Binding *names=NULL;
    while(*p){
        Span t=token(p);
        fwrite(p,1,(size_t)(t.start-p),out);
        p=t.end;
        if(t.start==t.end)break;
        if(*t.start=='#'||(*t.start=='/' && t.start[1]=='/'))continue;
        if(same(t,"\n")){
            if(script && !start && !parens){fputc(';',out);start=1;}
            fputc('\n',out);
            continue;
        }
        /* Dispatch before the bootstrap rewrites an indented function as
         * a top-level script. Comments and strings are already tokenized. */
        if(first && (same(t,"def") || same(t,"import") || same(t,"pub")) && identifier(*token(p).start))
            return USE_FRONTEND;
        if(first){
            first=0;
            script=!same(t,"fn");
            if(script)fputs("fn main() -> Int {\n",out);
        }
        if(same(t,"fn") && matches(&p,"main() {")){
            fputs("fn main() -> Int { ",out);
            implicit_main=1;
            braces++;
            continue;
        }
        if(same(t,"{"))braces++;
        if(same(t,"}") && --braces==0 && implicit_main){
            fputs("return 0; ",out);
            implicit_main=0;
        }
        if(same(t,"let")){
            int mut=matches(&p,"mut");
            if(mut && !identifier(*token(p).start)){
                p=t.end;
                mut=0;
            }
            if(script && declare_name(&names,token(p))<0){rc=1;break;}
            fputs(mut?"var ":"const let ",out);
        }else if(same(t,"print") && matches(&p,"(")){
            Span label=token(p);
            const char *next=label.end;
            if(*label.start=='"' && matches(&next,"{")){
                Span name=token(next);
                next=name.end;
                if(!identifier(*name.start)||!matches(&next,"})")){
                    rc=fail("expected print(\"label\"{name})");
                    break;
                }
                print_prefix(out,label,0,label.end-label.start>2 && label.end[-2]!=' ');
                fputs("print(",out);
                fwrite(name.start,1,(size_t)(name.end-name.start),out);
                fputc(')',out);
                p=next;
            }else{
                fputs("print(",out);
                parens++;
            }
        }else if(same(t,"println") && matches(&p,"!(")){
            Span literal=token(p);
            const char *next=literal.end;
            if(*literal.start!='"'){rc=fail("println! expects a string literal");break;}
            if(matches(&next,",")){
                if(literal.end-literal.start<4 || memcmp(literal.end-3,"{}\"",3)){
                    rc=fail("expected a trailing {} in the format string");
                    break;
                }
                if(literal.end-literal.start>4)print_prefix(out,literal,2,0);
                p=next;
            }else if(!same(token(next),")")){
                rc=fail("expected println!(\"{}\", value) or println!(\"text\")");
                break;
            }
            fputs("print(",out);
            parens++;
        }else{
            if(script && start && identifier(*t.start) && same(token(p),"=")){
                int fresh=declare_name(&names,t);
                if(fresh<0){rc=1;break;}
                if(fresh)fputs("var ",out);
            }
            if(same(t,"("))parens++;
            if(same(t,")"))parens--;
            fwrite(t.start,1,(size_t)(t.end-t.start),out);
        }
        start=same(t,";");
    }
    if(script)fputs(start?"\nreturn 0; }\n":";\nreturn 0; }\n",out);
    while(names){Binding *next=names->next;free(names);names=next;}
    return rc||ferror(out);
}

static int prepare_source(const char *src,const char *dest){
    FILE *in=fopen(src,"rb");
    if(!in){perror(src);return 1;}
    int rc=1;
    char *data=NULL;
    if(fseek(in,0,SEEK_END))goto done;
    long n=ftell(in);
    if(n<0 || fseek(in,0,SEEK_SET))goto done;
    data=malloc((size_t)n+1);
    if(!data || fread(data,1,(size_t)n,in)!=(size_t)n || memchr(data,0,(size_t)n))goto done;
    data[n]=0;
    FILE *out=fopen(dest,"wbx");
    if(!out){perror(dest);goto done;}
    rc=lower_source(data,out);
    if(fclose(out))rc=1;
done:
    free(data);
    fclose(in);
    return rc;
}
