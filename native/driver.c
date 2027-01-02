/* DNA native CLI driver: a thin host adapter for the DNA-generated C bootstrap.
 * Doctor and serve use Python. The bootstrap is a restricted translator,
 * not the full checked LLVM frontend. Compile only trusted source.
 */
#if defined(__APPLE__)
/* Expose mkdtemp in macOS system headers under strict C11. */
#ifndef _DARWIN_C_SOURCE
#define _DARWIN_C_SOURCE 1
#endif
#elif !defined(_WIN32)
#define _POSIX_C_SOURCE 200809L
#endif
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <direct.h>
#define fdopen _fdopen
#define fileno _fileno
#define dup _dup
#define dup2 _dup2
#define close _close
#define open _open
#define unlink _unlink
#define rmdir _rmdir
#define O_BIN _O_BINARY
#define OUTMODE (_S_IREAD|_S_IWRITE)
#define EXE ".exe"
#define SEPARATOR '\\'
#else
#include <unistd.h>
#include <sys/wait.h>
#define O_BIN 0
#define OUTMODE 0755
#define EXE ""
#define SEPARATOR '/'
#endif

extern int dna_translate_main(void);
#define CAP 4096

static int fail(const char *msg) {
    fprintf(stderr,"dna: %s\n",msg); return 1;
}
#include "syntax.h"
static void help(void) {
    puts("DNA 0.6.1 — native bootstrap CLI (restricted brace syntax)\n"
         "Usage: dna run SOURCE.dna [-O0..-O3]\n"
         "       dna build SOURCE.dna [-O0..-O3] [-o FILE]\n"
         "       dna check SOURCE.dna\n"
         "       dna doctor SOURCE.dna [--strict] [--check-only] [--json] (checks and runs by default)\n"
         "       dna serve SOURCE.dna [--port 8000] (local web server)\n"
         "       dna pkg COMMAND [PACKAGE]\n"
         "       dna update [--check | --rollback]\n"
         "       dna emit-c SOURCE.dna [-o FILE]\n"
         "       dna --version\n"
         "C compiler: DNA_CC environment variable, or clang on Windows / cc on Unix.\n"
         "Programs starting with def use the Python/LLVM frontend for run, build and check.");
}
static int join(char *out,size_t cap,const char *dir,const char *name) {
    int n=snprintf(out,cap,"%s%c%s",dir,SEPARATOR,name);
    return n>=0 && (size_t)n<cap ? 0 : -1;
}
static int tempdir(char *out,size_t cap) {
#ifdef _WIN32
    char path[MAX_PATH], file[MAX_PATH];
    DWORD n=GetTempPathA(MAX_PATH,path);
    if (!n || n>=MAX_PATH || !GetTempFileNameA(path,"dna",0,file)) return -1;
    if (!DeleteFileA(file) || !CreateDirectoryA(file,NULL)) return -1;
    if (strlen(file)>=cap) { RemoveDirectoryA(file); return -1; }
    strcpy(out,file); return 0;
#else
    const char *root=getenv("TMPDIR");
    if (!root || root[0]!='/') root="/tmp";
    if (join(out,cap,root,"dna-cli-XXXXXX")) return -1;
    return mkdtemp(out)?0:-1;
#endif
}

/* Run exactly an argv vector, never a shell command. */
#ifdef _WIN32
static int spawn(const char *const *args) {
    size_t bytes=1;
    for(size_t i=0;args[i];i++) {
        size_t n=strlen(args[i]); if(n>16378 || 2*n+4>32760-bytes) return fail("command line too long");
        bytes+=2*n+4;
    }
    char *command=malloc(bytes), *p=command;
    if (!command) return fail("out of memory");
    /* Quote per Windows CRT parsing: double backslashes before quote/end. */
    for(size_t i=0;args[i];i++){
        if(i)*p++=' ';
        *p++='"';
        const char *s=args[i];
        while(*s){
            size_t k=0;
            while(*s=='\\'){k++;s++;}
            if(*s=='"' || !*s) {
                for(size_t j=0;j<2*k;j++)*p++='\\';
                if(*s=='"'){*p++='\\';*p++=*s++;}
            } else {
                for(size_t j=0;j<k;j++)*p++='\\';
                *p++=*s++;
            }
        }
        *p++='"';
    }
    *p=0;
    STARTUPINFOA si; PROCESS_INFORMATION pi;
    ZeroMemory(&si,sizeof(si)); ZeroMemory(&pi,sizeof(pi)); si.cb=sizeof(si);
    si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    si.hStdOutput=GetStdHandle(STD_OUTPUT_HANDLE);
    si.hStdError=GetStdHandle(STD_ERROR_HANDLE);
    BOOL ok=CreateProcessA(NULL,command,NULL,NULL,TRUE,0,NULL,NULL,&si,&pi);
    free(command);
    if(!ok){fprintf(stderr,"dna: couldn't start %s (Windows error %lu)\n",args[0],(unsigned long)GetLastError());return 127;}
    DWORD status=1;
    if(WaitForSingleObject(pi.hProcess,INFINITE)==WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess,&status);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess); return (int)status;
}
#else
static int spawn(const char *const *args) {
    fflush(NULL);
    pid_t pid=fork();
    if(pid<0){perror("dna: fork");return 1;}
    if(pid==0){
        execvp(args[0],(char *const*)args);
        perror(args[0]);_exit(127);
    }
    int status;
    while(waitpid(pid,&status,0)<0){if(errno!=EINTR){perror("dna: wait");return 1;}}
    if(WIFEXITED(status))return WEXITSTATUS(status);
    if(WIFSIGNALED(status))return 128+WTERMSIG(status);
    return 1;
}
#endif

/* Run the linked translator with redirected descriptors, then restore stdin/out
 * without consuming the caller's program input. No stdout/stderr shell parsing.
 */
static int translate(const char *src,const char *dest) {
    int a=-1,b=-1,oldin=-1,oldout=-1,result=1,in_changed=0,out_changed=0;
#ifdef _WIN32
    int inmode=-1,outmode=-1;
#endif
    a=open(src,O_RDONLY|O_BIN);
    if(a<0){perror(src);goto end;}
    b=open(dest,O_WRONLY|O_CREAT|O_EXCL|O_BIN,OUTMODE);
    if(b<0){perror(dest);goto end;}
    fflush(stdout);
    oldin=dup(fileno(stdin));oldout=dup(fileno(stdout));
    if(oldin<0||oldout<0)goto end;
    if(dup2(a,fileno(stdin))<0)goto end;
    in_changed=1;
    if(dup2(b,fileno(stdout))<0)goto end;
    out_changed=1;
#ifdef _WIN32
    inmode=_setmode(fileno(stdin),_O_BINARY);
    outmode=_setmode(fileno(stdout),_O_BINARY);
#endif
    clearerr(stdin);clearerr(stdout);
    result=dna_translate_main();
    if(ferror(stdin)||fflush(stdout)==EOF||ferror(stdout))result=1;
end:
#ifdef _WIN32
    if(inmode>=0)_setmode(fileno(stdin),inmode);
    if(outmode>=0)_setmode(fileno(stdout),outmode);
#endif
    if(in_changed && dup2(oldin,fileno(stdin))<0)result=1;
    if(out_changed && dup2(oldout,fileno(stdout))<0)result=1;
    clearerr(stdin);clearerr(stdout);
    if(a>=0)close(a);
    if(b>=0)close(b);
    if(oldin>=0)close(oldin);
    if(oldout>=0)close(oldout);
    return result;
}
static int copy_output(const char *from,const char *to,int executable) {
    FILE *src=fopen(from,"rb");if(!src){perror(from);return 1;}
    int fd=-1, owned=0,rc=0;
    FILE *dest=stdout;
    if(to){
        fd=open(to,O_WRONLY|O_CREAT|O_EXCL|O_BIN,
#ifdef _WIN32
               OUTMODE
#else
               executable?0755:0644
#endif
        );
        if(fd<0){perror(to);fclose(src);return 1;}
        owned=1;dest=fdopen(fd,"wb");
        if(!dest){close(fd);unlink(to);fclose(src);return 1;}
    }
#ifdef _WIN32
    (void)executable;
    int stdoutmode=owned ? -1 : _setmode(fileno(stdout),_O_BINARY);
#endif
    unsigned char buf[16384];
    size_t n;
    while((n=fread(buf,1,sizeof(buf),src))>0)
        if(fwrite(buf,1,n,dest)!=n){rc=1;break;}
    if(ferror(src))rc=1;
    fclose(src);
    if(owned){if(fclose(dest)==EOF)rc=1;if(rc)unlink(to);}
    else if(fflush(dest)==EOF)rc=1;
#ifdef _WIN32
    if(stdoutmode>=0)_setmode(fileno(stdout),stdoutmode);
#endif
    return rc;
}
#ifdef _WIN32
/* Only the installer writes this private toolchain file. Do not change the
 * machine PATH or depend on a stale terminal after installing dependencies. */
static int configure_tools(void){
    char module[CAP], ini[CAP], python[CAP], clang[CAP];
    DWORD len=GetModuleFileNameA(NULL,module,CAP);
    if(!len || len>=CAP)return 1;
    char *base=strrchr(module,'\\');
    if(!base)return 1;
    *base=0;
    if(join(ini,sizeof ini,module,"toolchain.ini"))return 1;
    if(GetFileAttributesA(ini)==INVALID_FILE_ATTRIBUTES)return 0;
    if(!GetPrivateProfileStringA("DNA","Python","",python,CAP,ini) ||
       !GetPrivateProfileStringA("DNA","LLVM","",clang,CAP,ini))return 1;
    const char *old=getenv("PATH");
    if(!old)old="";
    size_t size=strlen(old)+strlen(python)+strlen(clang)+3;
    char *path=malloc(size);
    if(!path)return 1;
    snprintf(path,size,"%s;%s;%s",python,clang,old);
    int result=_putenv_s("PATH",path);
    free(path);
    return result;
}
/* The original executable stays in place, including while it is running.
 * Only a local runtime ID is accepted. Rollback always uses the base CLI. */
static int active_runtime(int argc,char **argv){
    int cmd=argc>1 && !strcmp(argv[1],"--full") ? 2 : 1;
    if(argc>cmd+1 && !strcmp(argv[cmd],"update") && !strcmp(argv[cmd+1],"--rollback"))return -1;
    char path[CAP],marker[CAP],id[35];
    DWORD n=GetModuleFileNameA(NULL,path,CAP);
    if(!n || n>=CAP)return fail("cannot locate DNA");
    char *base=strrchr(path,'\\');
    if(!base)return fail("cannot locate bin directory");
    *base=0;
    if(join(marker,CAP,path,"updates\\active"))return fail("update path too long");
    FILE *f=fopen(marker,"rb");
    if(!f)return errno==ENOENT ? -1 : fail("cannot read update state");
    int valid=fgets(id,sizeof id,f) && strspn(id,"0123456789abcdef")==32 && id[32]=='\n';
    fclose(f);
    if(!valid)return fail("invalid update state; reinstall DNA");
    id[32]=0;
    char exe[CAP];
    int len=snprintf(exe,CAP,"%s\\updates\\%s\\bin\\dna.exe",path,id);
    if(len<0 || len>=CAP)return fail("update path too long");
    const char **args=calloc((size_t)argc+1,sizeof(*args));
    if(!args)return fail("out of memory");
    args[0]=exe;
    for(int i=1;i<argc;i++)args[i]=argv[i];
    int result=spawn(args);
    free(args);
    if(result==127 && GetFileAttributesA(exe)==INVALID_FILE_ATTRIBUTES)
        fprintf(stderr,"Try dna update --rollback\n");
    exit(result); /* -1 is also a valid program exit status. */
}
#endif
/* Resolve the shared frontend independently of the caller's working directory. */
static int frontend(int argc,char **argv){
    if(argc>12)return fail("too many arguments; use dna --help");
    char entry[CAP];
#ifdef _WIN32
    /* Keep bin\dna.exe and native\frontend.py together when unpacking the ZIP. */
    char module[CAP];
    DWORD length=GetModuleFileNameA(NULL,module,CAP);
    if(!length || length>=CAP)return fail("cannot find DNA installation directory");
    char *base=strrchr(module,'\\');
    if(!base)return fail("invalid DNA executable path");
    *base=0;
    if(join(entry,sizeof entry,module,"..\\native\\frontend.py"))return fail("frontend path too long");
    const char *python="python";
#else
    const char *driver=__FILE__;
    const char *base=strrchr(driver,'/');
    const char *python="python3";
    if(!base)return fail("rebuild with the native build script to enable the frontend");
    int n=snprintf(entry,sizeof entry,"%.*sfrontend.py",(int)(base-driver+1),driver);
    if(n<0 || (size_t)n>=sizeof entry)return fail("frontend path too long");
#endif
    const char *args[17]={python,"-I","-B",entry};
    int start=!strcmp(argv[1],"--full") ? 2 : 1;
    for(int i=start;i<argc;i++)args[4+i-start]=argv[i];
    int rc=spawn(args);
    if(rc==127)fail("the frontend requires Python 3.10+ on PATH");
    return rc;
}
static int extension(const char *path) {
    size_t n=strlen(path);return n>4&&!strcmp(path+n-4,".dna");
}
int main(int argc,char **argv){
#ifdef _WIN32
    if(configure_tools())return fail("cannot read toolchain.ini; rerun DNA Setup");
    int active=active_runtime(argc,argv);
    if(active!=-1)return active;
#endif
    if(argc==1 || (argc==2 && !strcmp(argv[1],"--help"))){help();return argc==1?1:0;}
    if(argc==2 && !strcmp(argv[1],"--version")){puts("DNA 0.6.1 (native bootstrap CLI)");return 0;}
    if(!strcmp(argv[1],"emit-ir") || !strcmp(argv[1],"pkg") || !strcmp(argv[1],"doctor") || !strcmp(argv[1],"serve") || !strcmp(argv[1],"update") || !strcmp(argv[1],"--full"))return frontend(argc,argv);
    if(argc<3)return fail("expected a command and .dna source");
    const char *cmd=argv[1],*source=argv[2],*output=NULL,*opt="-O2";
    int isrun=!strcmp(cmd,"run"), isbuild=!strcmp(cmd,"build"), ischeck=!strcmp(cmd,"check"), isemit=!strcmp(cmd,"emit-c");
    if(!isrun&&!isbuild&&!ischeck&&!isemit)return fail("unknown command; use dna --help");
    if(!extension(source))return fail("source must end in .dna");
    for(int i=3;i<argc;i++){
        const char *a=argv[i];
        if(!strcmp(a,"-o") && (isbuild||isemit) && !output && i+1<argc)output=argv[++i];
        else if((isrun||isbuild)&&strlen(a)==3&&a[0]=='-'&&a[1]=='O'&&a[2]>='0'&&a[2]<='3')opt=a;
        else if((isrun||isbuild)&&!strcmp(a,"-O")&&i+1<argc&&strlen(argv[i+1])==1&&argv[i+1][0]>='0'&&argv[i+1][0]<='3'){
            static const char *opts[]={"-O0","-O1","-O2","-O3"};opt=opts[argv[++i][0]-'0'];
        }else return fail("invalid option; use dna --help");
    }
    char fallback[CAP];
    if(isbuild&&!output){
        size_t len=strlen(source)-4;
        if(len+sizeof(EXE)>=sizeof(fallback))return fail("source path too long");
        memcpy(fallback,source,len);strcpy(fallback+len,EXE);output=fallback;
    }
    const char *cc=getenv("DNA_CC");
    if(!cc||!*cc){
#ifdef _WIN32
        cc="clang";
#else
        cc="cc";
#endif
    }
    char temp[CAP], cpath[CAP], exe[CAP], normalized[CAP];
    if(tempdir(temp,sizeof(temp)))return fail("cannot create temporary directory");
    if(join(cpath,sizeof(cpath),temp,"source.c")||join(exe,sizeof(exe),temp,"program" EXE)||
       join(normalized,sizeof(normalized),temp,"input.dna")){
        rmdir(temp);return fail("temporary path too long");
    }
    int rc=prepare_source(source,normalized);
    if(rc==USE_FRONTEND){
        if(isemit){rc=fail("emit-c requires brace syntax; use python -m dna emit-ir for def programs");goto cleanup;}
        if(isbuild){
            struct stat info;
            if(stat(output,&info)==0){rc=fail("output already exists");goto cleanup;}
            char *args[]={argv[0],argv[1],argv[2],"-o",(char *)output,(char *)opt,NULL};
            rc=frontend(6,args);
        }else rc=frontend(argc,argv);
        goto cleanup;
    }
    if(rc){fail("cannot prepare source");goto cleanup;}
    rc=translate(normalized,cpath);
    if(rc){fail("bootstrap translation failed");goto cleanup;}
    if(isemit){rc=copy_output(cpath,output,0);goto cleanup;}
    if(ischeck){
        const char *args[]={cc,"-std=c11","-fsyntax-only",cpath,NULL};
        rc=spawn(args);
        if(!rc)puts("Bootstrap C syntax check passed (not full DNA semantic verification)");
        goto cleanup;
    }
    const char *args[]={cc,"-std=c11",opt,cpath,"-o",exe,NULL};
    rc=spawn(args);if(rc)goto cleanup;
    if(isrun){const char *rargs[]={exe,NULL};rc=spawn(rargs);}
    else{rc=copy_output(exe,output,1);if(!rc)printf("Built %s\n",output);}
cleanup:
    unlink(normalized);unlink(cpath);unlink(exe);rmdir(temp);
    return rc;
}
