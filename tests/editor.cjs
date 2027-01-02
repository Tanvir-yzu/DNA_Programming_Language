// Run as a VS Code extensionTestsPath with an isolated profile.
const vscode=require("vscode");
const assert=require("assert");
const fs=require("fs");
const path=require("path");
const delay=ms=>new Promise(r=>setTimeout(r,ms));
exports.run=async function(){
  const root=process.env.DNA_EDITOR_TEST;
  const log=text=>fs.appendFileSync(path.join(root,"editor.log"),text+"\n");
  try {
    const doc=await vscode.workspace.openTextDocument(vscode.Uri.file(path.join(root,"fixture","main.dna")));
    await vscode.window.showTextDocument(doc);
    const ext=vscode.extensions.getExtension("tanvir-yzu.dna-language");
    await ext.activate();
    assert.equal(doc.languageId,"dna-lang");
    log("PASS activation "+vscode.version);
    const run=(name,at,...args)=>vscode.commands.executeCommand("vscode.execute"+name+"Provider",doc.uri,new vscode.Position(3,at),...args);
    const suggestions=await run("CompletionItem",13,".");
    assert(suggestions.items.some(i=>i.label==="neg"));
    log("PASS completion");
    assert((await run("Hover",14)).length);
    assert((await run("Definition",14)).length);
    log("PASS hover and definition");
    const help=await run("SignatureHelp",17,"(");
    assert(help.signatures[0].label.includes("Int"));
    log("PASS signature");
    const tokens=await vscode.commands.executeCommand("vscode.provideDocumentSemanticTokens",doc.uri);
    assert(tokens.data.length>=10);
    log("PASS semantic tokens");
    for(let i=0;i<80 && !vscode.languages.getDiagnostics(doc.uri).length;i++)await delay(250);
    assert(vscode.languages.getDiagnostics(doc.uri).some(d=>d.message.includes("unknown variable")));
    log("PASS Doctor diagnostic");
    const file=name=>vscode.Uri.file(path.join(root,"fixture","modules",name+".dna"));
    const entry=await vscode.workspace.openTextDocument(file("main"));
    const provider=(d,name,text,delta,...args)=>vscode.commands.executeCommand("vscode.execute"+name+"Provider",d.uri,d.positionAt(d.getText().indexOf(text)+delta),...args);
    let items;
    for(let i=0;i<60;i++){
      items=await provider(entry,"CompletionItem","calc.add",5,".");
      if(items.items.some(i=>i.label==="add"))break;
      await delay(250);
    }
    assert(items.items.some(i=>i.label==="add"));
    assert((await provider(entry,"Hover","calc.add",6)).length);
    assert((await provider(entry,"SignatureHelp","calc.add",9,"(")).signatures[0].label.includes("Int"));
    const [loc]=await provider(entry,"Definition","calc.add",6);
    assert.equal(loc.uri.fsPath,file("calculator").fsPath);
    const calc=await vscode.workspace.openTextDocument(loc.uri);
    const [util]=await provider(calc,"Definition","u.sum_pair",3);
    assert.equal(util.uri.fsPath,file("utils").fsPath);
    log("PASS module completion, hover, signature and two definition hops");
    const change=async text=>{
      const e=new vscode.WorkspaceEdit();
      e.replace(calc.uri,new vscode.Range(calc.positionAt(0),calc.positionAt(calc.getText().length)),text);
      assert(await vscode.workspace.applyEdit(e));
      assert(await calc.save());
    };
    const original=calc.getText();
    await change(original.replace("u.sum_pair(a,b)","missing"));
    const broken=()=>vscode.languages.getDiagnostics(calc.uri).some(d=>d.message.includes("unknown variable"));
    for(let i=0;i<60&&!broken();i++)await delay(250);
    assert(broken());
    await change(original);
    for(let i=0;i<60&&broken();i++)await delay(250);
    assert(!broken());
    log("PASS imported diagnostic and repair");
    const valid=await vscode.workspace.openTextDocument(vscode.Uri.file(path.join(root,"fixture","ok.dna")));
    await vscode.window.showTextDocument(valid);
    let started=false;
    const listener=vscode.debug.onDidStartDebugSession(s=>{if(s.name==="DNA native")started=true;});
    const ok=await vscode.commands.executeCommand("dna.debugNative");
    for(let i=0;i<40 && !started;i++)await delay(250);
    listener.dispose();
    assert(ok && started);
    await vscode.debug.stopDebugging();
    log("PASS native debug session");
  } catch(error){log(String(error.stack));throw error;}
};
