const vs = require("vscode");
const path = require("path");
const fs = require("fs");
const {execFile} = require("child_process");
const language = {language: "dna-lang", scheme: "file"};
const legend = new vs.SemanticTokensLegend(["namespace", "function"]);

// Only use public signatures from the compiler's canonical import graph.
const reports = new Map();
function context(doc) {
  return [...reports.values()].find(r=>r.graph.some(n=>n.name && vs.Uri.file(n.file).fsPath===doc.fileName));
}
function catalog(doc) {
  const uri = vs.Uri.joinPath(context(doc)?.entry.uri || doc.uri, "..", "dna.bindings.json");
  const aliases = new Map();
  let raw = "", modules = {};
  try {
    raw = fs.readFileSync(uri.fsPath, "utf8").replace(/^\uFEFF/, "");
    modules = JSON.parse(raw);
  } catch { modules = {}; }
  const report=context(doc)||reports.get(doc.fileName);
  for (const node of report?.graph||[]) {
    if (!node.name) continue;
    modules[node.name]={calls:Object.fromEntries(Object.entries(node.calls||{}).map(([key,item])=>
      [key,{...item,source:node.file,doc:node.name+" / "+node.file}]))};
  }
  for (const [, name, alias] of doc.getText().matchAll(/^\s*import\s+([\w.]+)\s+as\s+(\w+)/gm)) {
      const module = modules[name];
      if (module?.calls) aliases.set(alias, {name, module});
    }
  return {aliases, raw, uri, modules};
}

function binding(doc, pos, signature = false) {
  const line = doc.lineAt(pos.line).text;
  const text = signature ? line.slice(0, pos.character) : line.slice(0, pos.character) + line.slice(pos.character).match(/^\w*/)[0];
  const m = text.match(signature ? /(\w+)\.(\w+)\(([^()]*)$/ : /(\w+)\.(\w+)$/);
  if (!m) return;
  const project = catalog(doc);
  const owner = project.aliases.get(m[1]);
  const item = owner?.module.calls[m[2]];
  if (!Array.isArray(item?.args)) return;
  const keys = item.keywords || [];
  const args = item.args.map((type,i) => {
    const key = keys[i - item.args.length + keys.length];
    return key ? key + "=" + type : type;
  });
  return {...project, owner, item, args, name:m[2], active:(m[3]||"").split(",").length-1,
    label:m[1]+"."+m[2]+"("+args.join(", ")+") -> "+item.returns,
    doc:item.doc || owner.module.package+" / "+item.target};
}

function activate(ctx) {
  const add = (...items) => ctx.subscriptions.push(...items);
  const diagnostics = vs.languages.createDiagnosticCollection("DNA");
  const compiler = () => vs.workspace.getConfiguration("dna").get("executable","dna");
  const pending=new Map();
  const refresh=()=>{
    const groups=new Map();
    for(const report of reports.values()) {
      if(context(report.entry)) continue;
      for(const i of report.issues) {
        const file=i.file||report.entry.fileName;
        if(!groups.has(file)) groups.set(file,[]);
        const p=new vs.Position(Math.max(0,i.line-1),Math.max(0,i.column-1));
        groups.get(file).push(new vs.Diagnostic(new vs.Range(p,p.translate(0,1)),
          [i.message,i.hint].filter(Boolean).join(" "),
          i.severity==="error"?vs.DiagnosticSeverity.Error:vs.DiagnosticSeverity.Warning));
      }
    }
    diagnostics.clear();
    for(const [file,items] of groups) diagnostics.set(vs.Uri.file(file),items);
  };
  const check = doc => {
    if (!vs.languages.match(language,doc) || !vs.workspace.isTrusted || doc.isDirty) return;
    const version=doc.version, id=Symbol();
    pending.set(doc,id);
    execFile(compiler(),["doctor",doc.fileName,"--json"],{timeout:15000,windowsHide:true},(err,out)=>{
      if (pending.get(doc)!==id || doc.isClosed || doc.version!==version) return;
      try {
        const {graph=[],diagnostics:issues}=JSON.parse(out);
        reports.set(doc.fileName,{entry:doc,graph,issues});
        refresh();
      } catch { if (err) console.warn("DNA Doctor",err.message); }
    });
  };
  add(diagnostics,vs.workspace.onDidOpenTextDocument(check),vs.workspace.onDidSaveTextDocument(doc=>{
    check(doc);
    for(const r of reports.values()) if(r.entry!==doc &&
      (r.graph.some(n=>vs.Uri.file(n.file).fsPath===doc.fileName)||r.issues.some(i=>i.file && vs.Uri.file(i.file).fsPath===doc.fileName))) check(r.entry);
  }),vs.workspace.onDidCloseTextDocument(doc=>{
    pending.delete(doc);
    reports.delete(doc.fileName);
    refresh();
  }));
  vs.workspace.textDocuments.forEach(check);
  add(vs.languages.registerCompletionItemProvider(language,{
    provideCompletionItems(doc,pos) {
      const prefix=doc.lineAt(pos.line).text.slice(0,pos.character);
      const project=catalog(doc);
      if (/^\s*import\s+[\w.]*$/.test(prefix)) return Object.keys(project.modules || {}).map(name=>{
        const entry=new vs.CompletionItem(name,vs.CompletionItemKind.Module);
        entry.range=new vs.Range(pos.translate(0,-prefix.match(/[\w.]*$/)[0].length),pos);
        return entry;
      });
      const alias=prefix.match(/(\w+)\.\w*$/)?.[1];
      return Object.entries(project.aliases.get(alias)?.module.calls||{}).map(([name,c])=>{
        const entry=new vs.CompletionItem(name,vs.CompletionItemKind.Function);
        entry.detail="("+c.args.join(", ")+") -> "+c.returns;
        entry.documentation=c.doc||c.target;
        return entry;
      });
    }
  },"."," "));
  add(vs.languages.registerHoverProvider(language,{provideHover(doc,pos) {
    const b=binding(doc,pos);
    if (b) return new vs.Hover([new vs.MarkdownString().appendCodeblock(b.label,"dna-lang").appendText(b.doc)]);
  }}));
  add(vs.languages.registerSignatureHelpProvider(language,{provideSignatureHelp(doc,pos) {
    const b=binding(doc,pos,true);
    if (!b) return;
    const info=new vs.SignatureInformation(b.label,b.doc);
    info.parameters=b.args.map(a=>new vs.ParameterInformation(a));
    const help=new vs.SignatureHelp();
    help.signatures=[info]; help.activeParameter=b.active; help.activeSignature=0;
    return help;
  }},"(",","));
  add(vs.languages.registerDefinitionProvider(language,{async provideDefinition(doc,pos) {
    const b=binding(doc,pos);
    if (!b) return;
    if (b.item.source) return new vs.Location(vs.Uri.file(b.item.source),
      new vs.Position(b.item.line-1,b.item.column-1));
    const target=await vs.workspace.openTextDocument(b.uri);
    const start=b.raw.indexOf(JSON.stringify(b.owner.name));
    const idx=b.raw.indexOf(JSON.stringify(b.name),b.raw.indexOf('"calls"',start));
    if (idx>=0) return new vs.Location(b.uri,target.positionAt(idx));
  }}));
  add(vs.languages.registerDocumentSemanticTokensProvider(language,{provideDocumentSemanticTokens(doc){
    const tokens=new vs.SemanticTokensBuilder(legend);
    const {aliases}=catalog(doc);
    for (let i=0;i<doc.lineCount;i++) {
      const code=doc.lineAt(i).text.replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|#.*|\/\/.*/g,m=>" ".repeat(m.length));
      for (const m of code.matchAll(/\b(\w+)\.(\w+)\s*\(/g)) {
        if (!aliases.get(m[1])?.module.calls[m[2]]) continue;
        tokens.push(i,m.index,m[1].length,0,0);
        tokens.push(i,m.index+m[1].length+1,m[2].length,1,0);
      }
    }
    return tokens.build();
  }},legend));
  add(vs.commands.registerCommand("dna.debugNative",async()=>{
    const doc=vs.window.activeTextEditor?.document;
    if (!doc || !vs.languages.match(language,doc) || !vs.workspace.isTrusted || !await doc.save()) return;
    const type=process.platform==="win32"?"cppvsdbg":"cppdbg";
    if (!vs.extensions.getExtension("ms-vscode.cpptools")) return vs.window.showWarningMessage("Install Microsoft C/C++ to launch native debugging.");
    const dir=await fs.promises.mkdtemp(path.join(require("os").tmpdir(),"dna-debug-"));
    const program=path.join(dir,process.platform==="win32"?"main.exe":"main");
    try {
      await require("util").promisify(execFile)(compiler(),["build",doc.fileName,"-O","0","-o",program],{windowsHide:true});
      return await vs.debug.startDebugging(vs.workspace.getWorkspaceFolder(doc.uri),{name:"DNA native",type,request:"launch",program,cwd:path.dirname(doc.fileName),stopAtEntry:true});
    } catch (e) {vs.window.showErrorMessage(e.message);}
  }));
}
module.exports={activate};
