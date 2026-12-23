import React, {useState,useEffect,useMemo,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import {ReactFlow,Background,Controls,MiniMap,Handle,Position,MarkerType,BaseEdge} from '@xyflow/react';
import dagre from '@dagrejs/dagre';
import { ArrowUpRight,ArrowRight,ArrowLeft, Upload, FileCode2, FolderOpen, Search, GitFork, Network, ShieldCheck, Download, AlertTriangle, Layers3, Code2, ChevronDown, ChevronRight, CircleDot, X, LoaderCircle, PanelRight, ScanLine, Workflow, Check, Terminal, RotateCcw, BrainCircuit, FileJson, FileText, Link2, Braces, CircleHelp, Trash2 } from 'lucide-react';
import '@xyflow/react/dist/style.css';
import './styles.css';
import {prepareFolder, ZIP_LIMIT} from './folderUpload';

const API='/api';
const short = p => p?.split('/').pop() || '';
const fmt = n => Number(n||0).toLocaleString();
const LANGUAGE_COLORS={Python:'#80b8e7',JavaScript:'#edca71',TypeScript:'#8bb6f0',HTML:'#e5a178',CSS:'#c7a1eb',JSON:'#a9d59b'};
const LANGUAGE_SHORT={Python:'PY',JavaScript:'JS',TypeScript:'TS',HTML:'HTML',CSS:'CSS',JSON:'JSON'};
function LangMark({language,short=false}){return <span className="language-mark" style={{'--language-color':LANGUAGE_COLORS[language]||'#99aa94'}} title={language}><i/>{short?LANGUAGE_SHORT[language]||language:language}</span>}
const filePath = p => p?.includes('/') ? p.slice(0,p.lastIndexOf('/')) : 'root';
async function request(path, options={}){
  const response=await fetch(API+path,options);
  if(!response.ok){
    let message='Request failed ('+response.status+').';
    try{const body=await response.json();if(typeof body.detail==='string')message=body.detail;}catch{}
    throw new Error(message);
  }
  return response.json();
}
function Logo(){return <span className="logo"><span className="logo-mark"><ScanLine size={23} strokeWidth={2.6}/><i/></span><span>Repo<span className="lime">Lens</span></span></span>}
function IconButton({icon:Icon,children,onClick,className='',disabled=false,title}){return <button type="button" className={'button '+className} onClick={onClick} disabled={disabled} title={title}>{Icon&&<Icon size={16}/>} {children}</button>}
function PreviewGraph(){return <div className="preview-map" aria-hidden="true"><div className="map-toolbar"><span><Network size={15}/> DEPENDENCY MAP</span><span className="map-dot">Web project</span></div><svg viewBox="0 0 530 300" className="preview-svg"><defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".9" fill="#394331"/></pattern></defs><rect width="530" height="300" fill="url(#dots)"/><g fill="none" stroke="#53664b" strokeWidth="1.6"><path d="M265 66 V90 H125 V121 M265 66 V90 H401 V121 M401 165 V201 H265 V235 M125 165 V201 H100 V235"/></g><g fontFamily="ui-monospace, monospace" fontSize="12"><g><rect x="202" y="22" width="126" height="44" rx="8" fill="#242d1d" stroke="#9aed65"/><text x="218" y="48" fill="#bdf998">▣ index.html</text></g><g><rect x="62" y="121" width="126" height="44" rx="8" fill="#1a1f17" stroke="#56634d"/><text x="77" y="147" fill="#e5eadf">▣ main.js</text></g><g><rect x="338" y="121" width="126" height="44" rx="8" fill="#1a1f17" stroke="#56634d"/><text x="352" y="147" fill="#e5eadf">▣ main.css</text></g><g><rect x="202" y="235" width="126" height="44" rx="8" fill="#1a1f17" stroke="#56634d"/><text x="213" y="261" fill="#e5eadf">▣ base.css</text></g><g><rect x="37" y="235" width="126" height="44" rx="8" fill="#1a1f17" stroke="#56634d"/><text x="47" y="261" fill="#e5eadf">▣ utils.js</text></g></g></svg><div className="map-caption"><span><span className="status-dot"/> Static import evidence</span><span>Illustrative preview</span></div></div>}
function Landing({onFile,onFolder,onDemo,busy,error,health,progress,consent,setConsent}){
  const input=useRef(null),folderInput=useRef(null),[drag,setDrag]=useState(false);
  const hosted=health?.mode==="hosted", unavailable=busy||!health||(hosted&&!consent);
  const file=f=>{if(f&&!unavailable)onFile(f)};
  return <div className="landing"><header className="landing-nav"><Logo/><span className="nav-spacer"/><a href="#how-it-works">How it works</a><span className="local-tag"><span className={'status-dot '+(health?'':'offline')}/>{health?(hosted?'Online engine ready':'Local engine ready'):'Connecting…'}</span><IconButton className="primary small" icon={ArrowUpRight} onClick={()=>onDemo("web")} disabled={busy}>Try example</IconButton></header>
    <main className="landing-main"><div className="hero">
      <div className="hero-copy"><div className="kicker"><span className="status-dot"/> MULTI-LANGUAGE CODEBASE ANALYSIS</div><h1>See through<br/>your <span className="lime">codebase.</span></h1><p>Explore the relationships hidden inside an unfamiliar repository. Understand its architecture before you change a single line.</p>
      <div className={'dropzone '+(drag?'dragging':'')} onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);file(e.dataTransfer.files[0])}}>
        <div className="upload-description"><div className="upload-icon"><FolderOpen size={22}/></div><div><strong>Choose your project</strong><small>Folders: source only · ZIP: up to {(health?.limits?.archive_bytes||ZIP_LIMIT)/1024**2} MiB</small></div></div>
        <div className="upload-actions"><button className="button primary" onClick={()=>folderInput.current.click()} disabled={unavailable}><FolderOpen size={16}/> Choose folder <ArrowUpRight size={15}/></button><button className="button" onClick={()=>input.current.click()} disabled={unavailable}><Upload size={16}/> Choose ZIP</button></div>
        <p className="upload-hint">Folder selection skips datasets, images, virtual environments and generated files before upload.</p>
        {hosted&&<label className="hosted-consent"><input type="checkbox" checked={consent} disabled={busy} onChange={e=>setConsent(e.target.checked)}/><span>I have permission to upload this non-sensitive source code to the hosted server. I understand code is processed remotely and temporary results expire after 10 minutes.</span></label>}
        <input ref={folderInput} type="file" webkitdirectory="" multiple aria-label="Repository folder" hidden onChange={e=>{const files=Array.from(e.target.files);e.target.value='';if(files.length&&!unavailable)onFolder(files)}}/>
        <input ref={input} type="file" accept=".zip,application/zip" aria-label="Repository ZIP" hidden onChange={e=>{file(e.target.files[0]);e.target.value=''}}/>
      </div>
      {error&&<div role="alert" className="error"><AlertTriangle size={17}/>{error}</div>}
      <div className="supported-languages" aria-label="Supported file types">{Object.keys(LANGUAGE_COLORS).map(lang=><LangMark key={lang} language={lang}/>)}</div>
      {busy?<p className="working" role="status"><LoaderCircle className="spinner" size={15}/> {progress||"Reading, parsing and mapping your repository…"}</p>:<div className="sample-actions"><button className="text-button" onClick={()=>onDemo('shop')}>Try Python sample <ArrowRight size={15}/></button><button className="text-button" onClick={()=>onDemo('web')}>Try web sample <ArrowRight size={15}/></button></div>}
      <div className="privacy"><ShieldCheck size={16}/> {hosted?"Hosted analysis · No source execution or external AI calls. For private code, use the local edition.":"Your source stays local. No code execution. No API keys."}</div></div>
      <div className="hero-visual"><div className="visual-header"><div><span className="tiny-label">REPOLENS WORKSPACE</span><strong>Architecture, made visible.</strong></div><span className="visual-symbol"><Workflow size={22}/></span></div><PreviewGraph/><div className="visual-bottom"><div><GitFork size={18}/><span>Import graph</span></div><div><Layers3 size={18}/><span>Change impact</span></div><div><Code2 size={18}/><span>Source evidence</span></div></div></div>
    </div><section id="how-it-works" className="how"><h2>From source to insight.</h2><div className="how-grid">{[{Icon:FileCode2,title:'Read',desc:'Language-specific parsers extract definitions, imports and web references without running source.'},{Icon:Network,title:'Connect',desc:'Graph traversal maps internal dependencies, circular groups and dependent modules.'},{Icon:ShieldCheck,title:'Inspect',desc:'Review source evidence and potential change impact. Export architecture reports.'}].map(({Icon,title,desc})=><article key={title}><Icon size={23}/><h3>{title}</h3><p>{desc}</p></article>)}</div></section></main><footer><Logo/><span>{hosted?"Online edition":"Local-first"} · Static analysis · Multi-language</span></footer></div>
}
function GraphNode({data,selected}){return <div className={'graph-node '+(data.cycle?'cycle ':'')+(data.affected?'affected ':'')+(data.focus?'focused ':'')+(selected?'focused':'')}><Handle type="target" position={Position.Top}/><div className="node-top"><FileCode2 size={15}/><span title={data.path}>{short(data.path)}</span>{data.cycle&&<AlertTriangle size={12} className="warn"/>}</div><div className="node-meta"><LangMark language={data.language||"Python"} short/> <span>{data.functions} fn · {data.lines} L</span></div><Handle type="source" position={Position.Bottom}/></div>}
const nodeTypes={module:GraphNode};
function RoutedEdge({id,data,markerEnd,style,sourceX,sourceY,targetX,targetY}){
  const points=data?.points?.length?data.points:[{x:sourceX,y:sourceY},{x:targetX,y:targetY}];
  const path=points.map((p,i)=>(i?'L':'M')+p.x+' '+p.y).join(' ');
  return <BaseEdge id={id} path={path} markerEnd={markerEnd} style={style}/>;
}
const edgeTypes={routed:RoutedEdge};
function Graph({result,selected,onSelect,filter,query}){
  const cyclic=useMemo(()=>new Set(result.cycles.flat()),[result]);
  const current=result.modules.find(m=>m.id===selected);
  const affected=new Set([...(current?.impact.direct||[]),...(current?.impact.transitive||[])]);
  const visible=result.modules.filter(m=>{
    if(filter==='cycle')return cyclic.has(m.id);
    if(filter==='impact')return m.id===selected||affected.has(m.id);
    if(filter==='neighbors')return m.id===selected||current?.dependencies.includes(m.id)||current?.dependents.includes(m.id);
    return true;
  });
  const visibleKey=visible.map(m=>m.id).join('|');
  const layout=useMemo(()=>{
    const g=new dagre.graphlib.Graph().setDefaultEdgeLabel(()=>({}));
    g.setGraph({rankdir:'TB',nodesep:32,ranksep:32,marginx:15,marginy:15});
    const ids=new Set(visible.map(m=>m.id));
    visible.forEach(m=>g.setNode(m.id,{width:180,height:68}));
    result.edges.filter(e=>ids.has(e.source)&&ids.has(e.target)).forEach(e=>g.setEdge(e.source,e.target));
    dagre.layout(g);
    return {ids,positions:Object.fromEntries(visible.map(m=>{const p=g.node(m.id);return [m.id,{x:p.x-90,y:p.y-34}]})),routes:Object.fromEntries(g.edges().map(e=>[e.v+'→'+e.w,g.edge(e).points]))};
  },[result,visibleKey]);
  const nodes=visible.map(m=>({id:m.id,type:'module',position:layout.positions[m.id],data:{path:m.path,language:m.language,functions:m.functions.length,lines:m.lines,cycle:cyclic.has(m.id),affected:filter==='impact'&&affected.has(m.id),focus:m.id===selected},selected:m.id===selected,draggable:false,style:{opacity:query&&!m.path.toLowerCase().includes(query.toLowerCase()) ? .38 : 1}}));
  const edges=result.edges.filter(e=>layout.ids.has(e.source)&&layout.ids.has(e.target)).map(e=>{const highlight=e.source===selected||e.target===selected;const cycle=result.cycles.some(g=>g.includes(e.source)&&g.includes(e.target));const stroke=cycle?'#ddaa61':highlight?'#a6ef76':'#718266';return {id:e.source+'→'+e.target,source:e.source,target:e.target,type:'routed',data:{points:layout.routes[e.source+'→'+e.target]},markerEnd:{type:MarkerType.ArrowClosed,color:stroke},style:{stroke,strokeWidth:highlight?2:1.25},animated:false}});
  if(!nodes.length)return <div className="empty-graph"><Check size={29}/><h3>No circular groups detected</h3><p>No matching modules for this graph filter.</p></div>;
  return <ReactFlow key={filter+'|'+visibleKey} nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} onNodeClick={(_,node)=>onSelect(node.id)} nodesConnectable={false} nodesDraggable={false} elementsSelectable={false} fitView fitViewOptions={{padding:.10,maxZoom:1.35}} minZoom={.08} maxZoom={2.4} colorMode="dark" proOptions={{hideAttribution:true}}><Background color="#424b39" gap={20} size={1}/><Controls showInteractive={false} position="bottom-left"/>{nodes.length>30&&<MiniMap nodeColor={n=>n.id===selected?'#a6ef76':cyclic.has(n.id)?'#ddaa61':'#455242'} maskColor="rgba(10,13,9,.65)" position="bottom-right" pannable zoomable/>}</ReactFlow>
}
function Status({status}){return <span className={'pill '+status}>{status==='stdlib'?'standard library':status}</span>}
function LinkedList({items,onSelect,empty='None detected'}){return items.length?<div className="linked-list">{items.map(i=><button key={i} onClick={()=>onSelect(i)}><FileCode2 size={14}/><span>{i}</span><ChevronRight size={14}/></button>)}</div>:<p className="muted empty-text">{empty}</p>}
function Inspector({mod,result,onSelect,tab,setTab,hosted}){
  const [local,setLocal]=useState(false),[model,setModel]=useState(''),[ai,setAi]=useState(null),[aiBusy,setAiBusy]=useState(false),[aiError,setAiError]=useState(''); const activeModule=useRef(mod?.id);activeModule.current=mod?.id;
  useEffect(()=>{setAi(null);setAiError('');setLocal(false)},[mod?.id]);
  if(!mod)return <aside className="inspector"><div className="panel-title"><PanelRight size={17}/> Module inspector</div><div className="empty-panel">Select a file or graph node to inspect it.</div></aside>;
  const runAI=async()=>{const moduleId=mod.id;setAiBusy(true);setAiError('');try{const v=await request('/analyses/'+result.id+'/explain',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({module:mod.id,model,consent:true})});if(activeModule.current===moduleId)setAi(v)}catch(e){if(activeModule.current===moduleId)setAiError(e.message)}finally{setAiBusy(false)}};
  const facts=ai?.facts||mod.explanation;
  return <aside className="inspector"><div className="panel-title"><PanelRight size={16}/> Module inspector</div><div className="inspect-heading"><span className="inspect-icon"><FileCode2 size={22}/></span><div><h2 title={mod.path}>{short(mod.path)}</h2><div className="muted mono path">{mod.path}</div><LangMark language={mod.language||"Python"}/></div></div>
    <div className="inspect-tabs" role="tablist">{['Overview','Definitions','Calls','Source','Impact'].map(t=><button type="button" key={t} role="tab" aria-selected={tab===t} className={tab===t?'active':''} onClick={()=>setTab(t)}>{t}</button>)}</div>
    <div className="inspect-content">
    {mod.parse_error&&<div className="error"><AlertTriangle size={16}/> {mod.parse_error}</div>}{mod.parser_warnings?.map((warning,i)=><p key={i} className="notice">{warning}</p>)}
    {tab==='Overview'&&<><div className="mini-stats"><div><strong>{mod.lines}</strong><span>Lines</span></div><div><strong>{mod.functions.length}</strong><span>Definitions</span></div><div><strong>{mod.classes.length}</strong><span>Classes</span></div></div>
    <div className="section-title"><span><ScanLine size={15}/> Evidence summary</span><span className="subtle">{ai?.method||'Static'}</span></div><div className="facts">{facts.map(f=><div key={f.id}><span className="fact-dot"/><p>{f.text}{f.lines.length>0&&<span className="evidence-lines">L{f.lines.join(', L')}</span>}</p></div>)}</div>
    {mod.docstring&&<><div className="section-title">Author's docstring</div><pre className="docstring">{mod.docstring}</pre></>}
    <div className="section-title"><span>References / dependencies</span><span>{mod.dependencies.length}</span></div><LinkedList items={mod.dependencies} onSelect={onSelect}/>
    <div className="section-title"><span>Dependents</span><span>{mod.dependents.length}</span></div><LinkedList items={mod.dependents} onSelect={onSelect}/>
    <div className="section-title"><span>Reference evidence</span><span>{mod.imports.length}</span></div>{mod.imports.map((i,k)=><div className="import-row" key={k}><div><span className="mono">{i.from?(i.module||'.')+' → ':''}{i.name}{i.alias?' as '+i.alias:''}</span><small>{i.kind||"Python import"} · {i.line!=null?"Line "+i.line:i.field||"Document-level"}</small></div><Status status={i.status}/></div>)}{!mod.imports.length&&<p className="muted">No static references found.</p>}
    {!hosted&&<><div className="section-title"><span><BrainCircuit size={15}/> Optional local AI</span></div><button className="button full" onClick={()=>setLocal(!local)}>{local?'Hide local AI':'Rank evidence with Ollama'} <ChevronDown size={15}/></button>{local&&<div className="ai-form"><p>Only structural evidence is sent to your localhost Ollama server. The model may reorder verified facts, not create new claims. Use a downloaded local model.</p><label>Installed model<input value={model} onChange={e=>setModel(e.target.value)} placeholder="e.g. llama3.2:3b"/></label><button className="button primary full" disabled={!model||aiBusy} onClick={runAI}>{aiBusy?'Ranking…':'Consent & rank locally'}</button>{(aiError||ai?.warning)&&<p className="warn">{aiError||ai.warning}</p>}</div>}</>}</>}
    {tab==='Definitions'&&<><div className="section-title">Functions and methods ({mod.functions.length})</div>{mod.functions.map(f=><article className="detail-row" key={f.id}><strong className="mono">{f.qualified_name}({f.parameters.join(', ')})</strong><small>Lines {f.line}–{f.end_line} {f.async?' · async':''}</small>{f.docstring&&<p>{f.docstring}</p>}</article>)}{!mod.functions.length&&<p className="muted">No definitions found.</p>}<div className="section-title">Classes ({mod.classes.length})</div>{mod.classes.map((c,k)=><article key={k} className="detail-row"><strong className="mono">{c.qualified_name}</strong><small>Lines {c.line}–{c.end_line}</small>{c.docstring&&<p>{c.docstring}</p>}</article>)}</>}
    {tab==='Calls'&&<><p className="notice">Static candidates only. Dynamic dispatch, reflection and ambiguous bindings remain unresolved.</p><div className="section-title">{mod.calls.length} call sites</div>{mod.calls.map((c,k)=><article className="detail-row" key={k}><div className="call-title"><strong className="mono">{c.name}()</strong><Status status={c.status}/></div><small>Line {c.line} · {c.scope}</small>{c.target&&<button className="text-button target" onClick={()=>onSelect(c.target.split('::')[0])}>{c.target}<ArrowUpRight size={12}/></button>}</article>)}{!mod.calls.length&&<p className="muted">No call sites found.</p>}</>}
    {tab==='Source'&&<><div className="section-title"><span>Source · read only</span><span>{mod.lines} lines</span></div><div className="source-view">{mod.source.split('\n').map((line,k)=><div key={k}><span>{k+1}</span><code>{line||' '}</code></div>)}</div></>}
    {tab==='Impact'&&<><div className="impact-number"><span>{mod.impact.total}</span><div><strong>Potentially affected modules</strong><small>Reverse traversal of dependency graph</small></div></div><p className="notice">Changing this file could affect these referencing files. This is a static reachability heuristic, not a prediction of actual breakage.</p><div className="section-title">Direct dependents ({mod.impact.direct.length})</div><LinkedList items={mod.impact.direct} onSelect={onSelect}/><div className="section-title">Transitive only ({mod.impact.transitive.length})</div><LinkedList items={mod.impact.transitive} onSelect={onSelect}/></>}
    </div></aside>
}
function Workspace({result,onReset,health}){
  const hosted=health?.mode==="hosted";
  const [selected,setSelected]=useState(result.modules.find(m=>/^(main|index|app)\.(py|js|jsx|ts|tsx|html)$/.test(short(m.path)))?.id||result.modules[0]?.id);
  const [query,setQuery]=useState(''),[filter,setFilter]=useState(result.modules.length>150?'neighbors':'all'),[tab,setTab]=useState('Overview'),[report,setReport]=useState(false),[cyclesOpen,setCyclesOpen]=useState(false),[warningOpen,setWarningOpen]=useState(false);
  const [hiddenFolders,setHiddenFolders]=useState(new Set());const [languageFilter,setLanguageFilter]=useState("all");
  const mod=result.modules.find(m=>m.id===selected);
  const select=id=>{setSelected(id);};
  const groups=useMemo(()=>{const g={};result.modules.filter(m=>(languageFilter==="all"||m.language===languageFilter)&&m.path.toLowerCase().includes(query.toLowerCase())).forEach(m=>{(g[filePath(m.path)]??=[]).push(m)});return Object.entries(g).sort(([a],[b])=>a.localeCompare(b))},[result,query,languageFilter]);
  const toggleFolder=folder=>setHiddenFolders(old=>{const next=new Set(old);next.has(folder)?next.delete(folder):next.add(folder);return next});
  const metrics=[['Modules',result.stats.modules,FileCode2],['Dependencies',result.stats.dependencies,GitFork],['Definitions',result.stats.functions,Braces],['Circular groups',result.stats.cycle_groups,Workflow]];
  return <div className="workspace"><header className="work-nav"><Logo/><span className="work-divider"/><span className="crumb"><FolderOpen size={17}/>{result.name}</span><span className="nav-spacer"/><span className="local-tag"><span className="status-dot"/> {hosted?"Online analysis":"Local analysis"}</span><div className="export-wrap"><IconButton icon={Download} className="primary" onClick={()=>setReport(!report)}>Export <ChevronDown size={14}/></IconButton>{report&&<div className="export-menu"><a href={API+'/analyses/'+result.id+'/report?format=json'} onClick={()=>setReport(false)}><FileJson size={16}/> Architecture JSON</a><a href={API+'/analyses/'+result.id+'/report?format=html'} onClick={()=>setReport(false)}><FileText size={16}/> Offline HTML report</a></div>}</div><IconButton icon={ArrowLeft} onClick={onReset}>New analysis</IconButton></header>
    <div className="workspace-overview"><div className="overview-heading"><div className="kicker"><span className="status-dot"/> ANALYSIS COMPLETE</div><h1>Repository overview</h1><p>Explore the architecture of <strong>{result.name}</strong>.</p><div className="repo-languages">{Object.entries(result.languages||{Python:result.stats.modules}).map(([language,count])=><span key={language}><LangMark language={language}/> <b>{count}</b></span>)}</div></div><div className="metrics">{metrics.map(([label,count,Icon])=><div className="metric" key={label}><span><Icon size={15}/>{label}</span><strong className={label==='Circular groups'&&count?'warn':''}>{fmt(count)}</strong></div>)}</div></div>
    <div className="analysis-strip"><span><CircleDot size={14}/> {fmt(result.stats.lines)} source lines</span><span><Check size={14}/> {result.stats.resolved_calls} resolved calls</span><span><CircleHelp size={14}/> {result.stats.unresolved_calls} unresolved calls</span><span>{result.stats.external_calls} external calls</span><span className="nav-spacer"/>{result.warnings.length>0&&<button className="strip-button warn" onClick={()=>setWarningOpen(!warningOpen)}><AlertTriangle size={14}/> {result.warnings.length} warnings</button>}<button className={'strip-button '+(result.cycles.length?'warn':'')} onClick={()=>setCyclesOpen(!cyclesOpen)}><Workflow size={14}/> Circular dependency report <ChevronDown size={14}/></button></div>
    {warningOpen&&<div className="reveal-panel"><strong>Analysis warnings</strong>{result.warnings.map((w,k)=><p key={k}>{w}</p>)}</div>}
    {cyclesOpen&&<div className="reveal-panel"><div className="section-title">Circular dependency groups <button className="text-button" onClick={()=>{setFilter('cycle');setCyclesOpen(false)}}>Isolate in graph <ArrowRight size={15}/></button></div>{result.cycles.length?result.cycles.map((g,k)=><div key={k} className="cycle-group"><span className="warn">Group {k+1}</span><LinkedList items={g} onSelect={id=>{select(id);setFilter('cycle')}}/><small>Each member can reach every other member through directed reference edges.</small><div className="cycle-edges">{result.edges.filter(e=>g.includes(e.source)&&g.includes(e.target)).map(e=><div key={e.source+e.target}>{short(e.source)} → {short(e.target)} · {e.lines.length?"L"+e.lines.join(", "):"Document reference"}</div>)}</div></div>):<p>No circular dependencies detected in the statically resolved graph.</p>}</div>}
    <main className="workbench"><aside className="explorer"><div className="panel-title"><FolderOpen size={16}/> Explorer <span className="count">{result.modules.length}</span></div><div className="search"><Search size={15}/><input aria-label="Search files" placeholder="Search files…" value={query} onChange={e=>setQuery(e.target.value)}/>{query&&<button aria-label="Clear search" onClick={()=>setQuery('')}><X size={13}/></button>}</div><div className="language-filter"><select aria-label="Filter files by language" value={languageFilter} onChange={e=>setLanguageFilter(e.target.value)}><option value="all">All file types</option>{Object.keys(result.languages||{Python:0}).map(lang=><option key={lang} value={lang}>{lang}</option>)}</select></div><div className="tree">{groups.map(([folder,files])=><div key={folder}><button className="folder" onClick={()=>toggleFolder(folder)} aria-expanded={!hiddenFolders.has(folder)}>{hiddenFolders.has(folder)?<ChevronRight size={14}/>:<ChevronDown size={14}/>}<FolderOpen size={14}/><span>{folder}</span><small>{files.length}</small></button>{(!hiddenFolders.has(folder)||query)&&files.map(m=><button className={'file '+(selected===m.id?'active':'')} key={m.id} onClick={()=>{select(m.id);if(filter!=='all')setFilter('all')}} title={m.path}><FileCode2 size={15}/><span>{short(m.path)}</span><span className="file-language" style={{color:LANGUAGE_COLORS[m.language]}}>{LANGUAGE_SHORT[m.language]}</span>{result.cycles.some(g=>g.includes(m.id))&&<i className="file-cycle"/>}{m.parse_error&&<AlertTriangle size={13} className="warn"/>}</button>)}</div>)}{!groups.length&&<p className="empty-text">No matching files.</p>}</div><div className="explorer-bottom"><ShieldCheck size={17}/><div><strong>Read-only analysis</strong><small>{result.stats.skipped} files skipped</small></div></div></aside>
    <section className="graph-panel"><div className="panel-title"><Network size={16}/> Dependency graph <span className="count">{result.edges.length} edges</span></div><div className="graph-tools">{[['all','All modules'],['neighbors','Neighbors'],['impact','Impact'],['cycle','Cycles']].map(([v,label])=><button className={filter===v?'active':''} key={v} onClick={()=>{setFilter(v);if(v==='impact')setTab('Impact')}}>{label}</button>)}</div><div className="graph-canvas"><Graph result={result} selected={selected} onSelect={select} filter={filter} query={query}/></div><div className="legend"><span><i className="line normal"/> Reference</span><span><i className="line green"/> Selected</span><span><i className="line amber"/> Cycle</span><span className="nav-spacer"/><span>Source → dependency</span></div></section>
    <Inspector mod={mod} result={result} onSelect={select} tab={tab} setTab={setTab} hosted={hosted}/></main>
    <div className="work-footer"><span>RepoLens · Static analysis only</span><span>Temporary session · Results expire after {hosted?"10 minutes":"1 hour"}</span></div></div>
}
function App(){
  const [result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[health,setHealth]=useState(false),[progress,setProgress]=useState(''),[consent,setConsent]=useState(false);
  useEffect(()=>{request('/health').then(setHealth).catch(()=>setHealth(false))},[]);
  const analyze=async(file,example="shop",folderFiles=null)=>{
    setError('');setProgress('');
    if(file&&!file.name.toLowerCase().endsWith('.zip')){setError('Choose a ZIP archive or select your project folder.');return}
    if((file||folderFiles)&&!health){setError('The analysis engine is not ready. Try a moment later.');return}
    if((file||folderFiles)&&health?.mode==='hosted'&&!consent){setError('Confirm consent to upload non-sensitive source first.');return}
    const zipLimit=health?.limits?.archive_bytes||ZIP_LIMIT;
    if(file&&file.size>zipLimit){setError('ZIP is larger than '+zipLimit/1024**2+' MiB. Use Choose folder to analyse only supported source files instead.');return}
    setBusy(true);
    try{
      let prefiltered=0,oversized=0;
      if(folderFiles){
        setProgress('Finding supported source files…');
        const prepared=await prepareFolder(folderFiles,setProgress,health?.limits);
        file=prepared.zip;prefiltered=prepared.skipped;oversized=prepared.oversized;
        setProgress('Analysing '+prepared.count+' source files · '+prefiltered+' other files skipped…');
      }else setProgress(file?'Reading ZIP and mapping source files…':'Analysing example repository…');
      const data=file?await request('/analyses?name='+encodeURIComponent(file.name)+'&prefiltered='+prefiltered+'&oversized='+oversized+'&consent='+consent,{method:'POST',headers:{'Content-Type':'application/zip'},body:file}):await request('/demo?example='+encodeURIComponent(example),{method:'POST'});
      setResult(data);window.scrollTo(0,0)
    }catch(e){setError(e.message)}finally{setBusy(false);setProgress('')}
  };
  const reset=async()=>{if(result){try{await request('/analyses/'+result.id,{method:'DELETE'})}catch{}}setResult(null);setError('')};
  return result?<Workspace key={result.id} result={result} onReset={reset} health={health}/>:<Landing onFile={analyze} onFolder={files=>analyze(null,"shop",files)} progress={progress} onDemo={(example)=>analyze(null,example)} busy={busy} error={error} health={health} consent={consent} setConsent={setConsent}/>;
}
createRoot(document.getElementById('root')).render(<App/>);
