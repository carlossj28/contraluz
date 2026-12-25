"use strict";
const $=id=>document.getElementById(id);
const labels={guardar:"Guardar",descartar:"Descartar",revisar:"Revisar"};
const colors={guardar:"keep",descartar:"drop",revisar:"unsure"};
const split=s=>[...new Set(s.toLowerCase().normalize("NFC").split(",").map(x=>x.trim()).filter(Boolean))];
const number=n=>n.toLocaleString("es-ES");
const counted=(n,one,many)=>number(n)+" "+(n===1?one:many);
let profile, can={}, need={}, photoCount=0, items=[], index=0, batchId=0, renderId=0, previewURL;
let library=false, lastVote=null, loadingImage=false, voting=false, libraryData, pollId;
let commentScope="foto", showingVotes=true;
let scopeChosen=false, scopeRule=null, scopeTicket=0, scopeTimer;
let dirty=false, busy=false, editing, originalInstruction, ratingId=0;
let inferred={}, draftSources=[], draftTravel=null, notesTimer, waitingRules={};
const current=()=>items[index];
const saved=item=>item?.hash && profile.decisions[item.hash];

function make(tag,text,className=""){
  const node=document.createElement(tag);
  node.textContent=text;
  node.className=className;
  return node;
}

// --- Etiquetas personales ---

const me="@yo", accompanied="@acompañada", junk="parece basura";
const alone=" a solas", without=" sin mí";
const catalog=new Map([[me,"Yo"],[accompanied,"Aparece alguien más"]]);
const ending=(tag,end)=>tag.startsWith("@") && tag.endsWith(end)?tag.slice(0,-end.length):"";
const aloneName=tag=>ending(tag,alone);
const withoutName=tag=>ending(tag,without);
const persons=()=>new Set(Object.values(profile.identities || {}));
function displayName(tag){
  if(!tag)return "";
  return catalog.get(tag) || tag.slice(1).split(" ").map(w=>w.charAt(0).toUpperCase()+w.slice(1)).join(" ");
}
function tagLabel(tag){
  if(aloneName(tag))return displayName(aloneName(tag))+alone;
  if(withoutName(tag))return displayName(withoutName(tag))+without;
  return tag.charAt(1).toUpperCase()+tag.slice(2);
}
const visualTags=item=>(saved(item)?.corrected ? saved(item).tags : item.tags) || [];
const contextTags=item=>item.contextEdit ?? [...new Set([...manualContext(item),...detectedContext(item),...extraTags(item)])];
const tagList=item=>[...contextTags(item),...visualTags(item)];
function faceNames(item){
  return (item.people || []).filter(pid=>profile.identities?.[pid]).map(pid=>[pid,profile.identities[pid]]);
}
function manualContext(item){
  return saved(item)?.context || [];
}
function detectedContext(item){
  const hidden=saved(item)?.ignorePeople || [];
  return faceNames(item).filter(([pid])=>!hidden.includes(pid)).map(([,name])=>name);
}
function extraTags(item){
  const found=inferred[item.hash];
  if(!found)return [];
  return [...new Set([...found.context,...found.travel])].filter(t=>!saved(item)?.ignoreTravel?.includes(t));
}
function storedContext(item){
  const active=contextTags(item);
  const detected=faceNames(item);
  const previous=manualContext(item);
  return {
    context:active.filter(name=>previous.includes(name) || (!detected.some(([,tag])=>tag===name) && !extraTags(item).includes(name))),
    ignoreTravel:(inferred[item.hash]?.travel || []).filter(t=>!active.includes(t)),
    ignoreSources:[...new Set([...(saved(item)?.ignoreSources||[]),...(inferred[item.hash]?.context||[])])].filter(t=>!active.includes(t)),
    ignorePeople:detected.filter(([,tag])=>!active.includes(tag)).map(([pid])=>pid)
  };
}
function changeContext(key){
  const item=current();
  const next=new Set(contextTags(item));
  if(next.has(key)){
    next.delete(key);
    if(persons().has(key)){
      next.delete(key+alone);
      next.delete(accompanied);
    }
  }else{
    next.add(key);
    if(aloneName(key)){
      next.add(aloneName(key));
      next.delete(accompanied);
    }
    if(key===accompanied || persons().has(key)){
      for(const t of [...next])if(aloneName(t) && aloneName(t)!==key)next.delete(t);
    }
    if(key===me)for(const t of [...next])if(withoutName(t))next.delete(t);
  }
  item.contextEdit=[...next];
  dirty=true;
  $("filter").value="";
  renderContext();
  rate();
}
$("customContext").onclick=()=>{
  const text=prompt("Nombre de la persona o del recuerdo");
  if(!text?.trim())return;
  const key="@"+text.toLowerCase().normalize("NFC").trim().replace(/^@/,"").replace(/\s+/g," ").slice(0,58);
  if(!catalog.has(key))catalog.set(key,text.trim());
  if(!contextTags(current()).includes(key))changeContext(key);
};
function expandContext(open){
  $("contextOptions").hidden=!open;
  $("expandContext").setAttribute("aria-expanded",String(open));
  $("expandContext").textContent=open?"Cerrar ↑":"＋ Añadir";
}
$("expandContext").onclick=()=>{
  expandContext($("contextOptions").hidden);
  renderContext();
};
function renderContext(){
  const item=current();
  if(!item)return;
  const selected=contextTags(item);
  const expanded=!$("contextOptions").hidden;
  $("tripSource").textContent=item.trip?.day && selected.includes(item.trip.tag)?item.trip.day+" · "+item.trip.evidence:"";
  const known=selected.filter(t=>persons().has(t));
  const lonely=known.length===1?known[0]+alone:"";
  for(const key of lonely?[...selected,lonely]:selected)if(!catalog.has(key))catalog.set(key,tagLabel(key));
  $("chips").replaceChildren();
  $("otherChips").replaceChildren();
  $("proposedPeople").replaceChildren();
  for(const [key,name] of catalog){
    const active=selected.includes(key);
    if(!active){
      if(!expanded || withoutName(key))continue;  // «Sin mí» la deduce la app: no se elige a mano.
      if(key===accompanied?!lonely:aloneName(key) && key!==lonely)continue;
    }
    const b=make("button",name);
    b.type="button";
    b.setAttribute("aria-pressed",String(active));
    b.setAttribute("aria-label",(active?"Quitar ":"Añadir ")+name);
    b.onclick=()=>changeContext(key);
    $(active?"chips":"otherChips").append(b);
  }
  if(expanded)renderMatches(item);
}
async function renderMatches(item){
  const outlet=$("proposedPeople");
  if(!can.caras || !persons().size)return;
  const suggestions=library?await api("parecidos/"+item.position):item.possiblePeople || [];
  if(current()!==item || $("contextOptions").hidden)return;
  outlet.replaceChildren();
  for(const tag of suggestions){
    if(contextTags(item).includes(tag))continue;
    const b=make("button","¿Es "+displayName(tag)+"? · Confirmar");
    b.type="button";
    b.onclick=()=>changeContext(tag);
    outlet.append(b);
  }
}

// --- Viajes que quieres guardar y has votado «No» ---

function tripConflicts(){
  const kept=new Set(profile.rules.filter(r=>r.active && r.travel && r.action==="guardar").flatMap(r=>r.include));
  return items.filter(item=>saved(item)?.action==="descartar" && contextTags(item).some(t=>kept.has(t)));
}
function alertTrip(){
  const affected=tripConflicts();
  $("tripAlert").hidden=!library || !affected.length;
  $("warningText").textContent="Viajes · "+counted(affected.length,"foto marcada","fotos marcadas")+" «No» · "+affected.slice(0,5).map(i=>i.position+1).join(", ")+(affected.length>5?"…":"")+". Se respetan tus votos.";
  $("reviewTrip").textContent=$("filter").value==="!trip"?"Ver todas":"Ver fotos";
}
$("reviewTrip").onclick=()=>{
  if(!mayLeave())return;
  const clear=$("filter").value==="!trip";
  $("filter").value=clear?"":"!trip";
  const list=visible();
  jump(clear?(list.find(i=>!saved(i)) || list[0]):list[0],true);
};
const visible=()=>$("filter").value==="!trip"?tripConflicts():items.filter(item=>!$("filter").value || tagList(item).includes($("filter").value));

// --- Avisos, servidor y paneles ---

function notice(message=""){
  $("note").textContent=message;
  $("note").hidden=!message;
  if(message){
    const close=make("button","×");
    close.setAttribute("aria-label","Cerrar aviso");
    close.onclick=()=>notice();
    $("note").append(close);
  }
}
function problem(error){
  if($("editor").open) $("ruleError").textContent=error.message;
  else notice(error.message);
}
window.addEventListener("unhandledrejection",event=>problem(event.reason));
async function api(url,data={},asBlob=false){
  const headers={"X-Contraluz":"local"};
  if(!(data instanceof File))headers["Content-Type"]="application/json";
  let res;
  try{res=await fetch("/"+url,{method:"POST",headers,body:data instanceof File?data:JSON.stringify(data)})}
  catch{throw Error("Contraluz no responde. Comprueba que su ventana sigue abierta.")}
  if(!res.ok)throw Error(res.status===500?"Error del motor local. Vuelve a intentarlo.":await res.text() || "No se pudo procesar la solicitud.");
  return asBlob?res.blob():res.json();
}
const panels={review:"reviewNav",peoplePanel:"peopleNav",rules:"rulesNav",scorePanel:"scoreNav"};
function show(panel){
  for(const [id,nav] of Object.entries(panels)){
    $(id).hidden=id!==panel;
    $(nav).setAttribute("aria-current",String(id===panel));
  }
  $("connect").hidden=!!photoCount || !!items.length;
  $("session").hidden=!items.length;
  $("empty").hidden=!photoCount || library || !!items.length;
  $("libraryInfo").hidden=!library || !!focusMode;
  alertTrip();
  notice();
}
$("reviewNav").onclick=()=>{if(!items.length && !focusMode && photoCount)startLibrary();else show("review")};
$("rulesNav").onclick=()=>{show("rules");loadNotes()};

// --- Conexión con Fotos ---

let connectTimer;
function connectionState(info){
  photoCount=info.photos;
  const working=info.state==="working";
  $("connectButton").disabled=$("sync").disabled=$("chooseLibrary").disabled=working;
  $("connectStatus").textContent=info.message;
  if(!photoCount && !working && info.state==="error")$("connectButton").textContent="Volver a intentarlo";
}
async function connect(choose=false){
  connectionState({photos:photoCount,...await api("conectar",{choose})});
  followConnection();
}
function followConnection(){
  clearTimeout(connectTimer);
  connectTimer=setTimeout(async()=>{
    const first=!photoCount;
    const info=await api("conexion");
    connectionState(info);
    if(info.state==="working"){
      if(!first && !$("libraryInfo").hidden)notice(info.message);
      followConnection();
      return;
    }
    if(!$("peoplePanel").hidden)await loadPeople();
    else if(first && photoCount){if(!$("review").hidden)await startLibrary()}
    else if(library)await refreshLibrary();
    if(!first)notice(info.message);
  },1200);
}
$("connectButton").onclick=()=>connect();
$("sync").onclick=()=>connect();
$("chooseLibrary").onclick=()=>connect(true);

// --- Memoria: criterios ---

function renderRules(){
  for(const tag of persons())if(!catalog.has(tag))catalog.set(tag,displayName(tag));
  for(const r of profile.rules.filter(r=>r.active)){
    for(const t of r.include.concat(r.exclude)){
      if(t.startsWith("@") && !catalog.has(t))catalog.set(t,tagLabel(t));
    }
  }
  const votes=Object.values(profile.decisions), clear=votes.filter(d=>d.action!=="revisar").length;
  $("storage").textContent=counted(votes.length,"voto","votos")+" · "+number(clear)+" de sí o no";
  $("count").textContent=counted(profile.rules.filter(r=>r.active).length,"criterio activo","criterios activos");
  $("list").replaceChildren();
  for(const rule of profile.rules){
    const b=make("button","","rule");
    const desc=make("span",rule.reason,"reason");
    desc.append(make("small",rule.include.join(" + ")+(rule.exclude.length?" · salvo "+rule.exclude.join(" o "):"")+(rule.compare?" · comparar":"")));
    const waits=rule.active && waitingRules[rule.id];
    if(waits)desc.append(make("small","En espera · "+waits,"waiting"));
    b.append(make("strong",rule.topic),desc,
      make("span",rule.active?labels[rule.action]:"En pausa","tag "+(rule.active?colors[rule.action]:"")),make("span","↗","arrow"));
    b.onclick=()=>openRule(rule);
    $("list").append(b);
  }
}
async function persist(update){
  if(busy)throw Error("Espera a que termine el guardado anterior.");
  busy=true;
  const draft=structuredClone(profile);
  try{
    update(draft);
    const result=await api("guardar",draft);
    profile=result.profile;
    inferred=await api("eventos");
    renderRules();
    return result.reindex;
  }finally{busy=false}
}
function populate(rule){
  draftSources=rule.sources || [];
  draftTravel=rule.travel || null;
  $("travelOptions").hidden=!draftTravel;
  $("include").readOnly=!!draftTravel;
  $("reparse").hidden=!!draftTravel || !can.qwen;
  if(draftTravel){
    $("travelRange").textContent=draftTravel.destination+" · "+draftTravel.start+" → "+draftTravel.end;
    $("probable").checked=draftTravel.probable;
  }
  $("topic").value=rule.topic;
  $("basis").value=rule.reason;
  originalInstruction=rule.reason;
  $("include").value=rule.include.join(", ");
  $("exclude").value=rule.exclude.join(", ");
  $("group").checked=rule.compare;
  $("active").checked=rule.active;
  $("defaultChoice").value=rule.action;
  $("ruleError").textContent="";
  matches();
}
function openRule(rule){
  editing=rule.id;
  $("editorTitle").textContent=editing?"Editar criterio":"Revisar criterio";
  $("deleteRule").hidden=!editing || editing==="basura";
  populate(rule);
  $("editor").showModal();
}
function matches(){
  const say=text=>{$("matches").textContent=text};
  if(draftTravel)return say("La ubicación define el viaje. Las capturas y las ubicaciones distintas quedan fuera.");
  const include=split($("include").value), exclude=split($("exclude").value);
  if(!include.length)return say("Elige tú las etiquetas que tienen que aparecer.");
  if(include.includes(junk))return say("Es el filtro incluido: se aplica a lo que parece un papel, una captura o una pantalla, si no se ve a nadie.");
  const absent=include.map(withoutName).find(Boolean), who=include.map(aloneName).find(Boolean);
  if(absent)return say("Se aplica cuando sale "+displayName(absent)+" y la app ha comprobado que no sales tú ni nadie más con nombre."+(can.caras?"":" Necesita los modelos de caras, que son opcionales."));
  if(who)return say("Se aplica cuando no se ve a nadie más que a "+displayName(who)+".");
  if(!can.gemma && include.some(t=>!t.startsWith("@")))return say("Las etiquetas sin @ las pone Gemma, que no está instalada. El criterio quedará en espera.");
  const relevant=items.filter(item=>item.hash && include.every(t=>tagList(item).includes(t)) && !exclude.some(t=>tagList(item).includes(t)));
  say(items.length?"Coincide con "+relevant.length+" fotos ya analizadas de esta tanda.":"Se aplicará a las siguientes fotos.");
}
$("include").oninput=$("exclude").oninput=matches;
$("cancel").onclick=()=>$("editor").close();
$("add").onclick=()=>openRule({topic:"",reason:"",include:[],exclude:[],action:"revisar",compare:false,active:true});
async function propose(button,text){
  if(!text.trim())return problem(Error("Escribe primero una instrucción concreta."));
  const original=button.textContent;
  button.disabled=true;
  button.textContent="Interpretando…";
  const request={text,detectTrip:button===$("interpret")};
  if(request.detectTrip)$("visits").replaceChildren();
  try{
    const rule=await api("interpretar",request);
    if(rule.visits){showVisits(rule);return}
    if(button===$("reparse")){
      rule.sources=draftSources;
      if($("editor").open)populate({...rule,active:$("active").checked});
    }else if(!$("editor").open)openRule(rule);
  }finally{
    button.disabled=false;
    button.textContent=original;
  }
}
$("interpret").onclick=()=>propose($("interpret"),$("command").value);
$("reparse").onclick=()=>propose($("reparse"),$("basis").value);
async function applied(message,reindex){
  $("editor").close();
  $("command").value="";
  $("visits").replaceChildren();
  if(!$("rules").hidden)await loadNotes();
  if(current()){renderContext();refreshFilters()}
  if(reindex && items.length && !library && can.gemma){
    notice("Se ha actualizado el vocabulario. Gemma está revisando las fotos con las nuevas etiquetas.");
    await scan(true);
  }else{
    await rate();
    notice(message);
  }
}
$("ruleForm").onsubmit=async event=>{
  event.preventDefault();
  const r={id:editing || crypto.randomUUID(),topic:$("topic").value.trim(),reason:$("basis").value.trim(),
    include:split($("include").value),exclude:split($("exclude").value),action:$("defaultChoice").value,
    sources:draftSources,travel:draftTravel?{...draftTravel,probable:$("probable").checked}:null,
    active:$("active").checked,compare:$("group").checked};
  if(!r.include.length || r.include.some(t=>r.exclude.includes(t)))return problem(Error("Revisa las etiquetas obligatorias y sus excepciones."));
  if(editing && originalInstruction && originalInstruction!==r.reason && !confirm("Has editado el texto. Se aplicarán las etiquetas y la acción visibles. ¿Están correctas?"))return;
  const reindex=await persist(d=>{
    if(editing)d.rules=d.rules.map(old=>old.id===editing?r:old);
    else d.rules.unshift(r);
  });
  await applied("Criterio guardado. Las sugerencias reflejan tu memoria actualizada.",reindex);
};
$("deleteRule").onclick=async()=>{
  if(!confirm("¿Borrar este criterio? Tus votos no cambian."))return;
  const reindex=await persist(d=>{d.rules=d.rules.filter(r=>r.id!==editing)});
  await applied("Criterio borrado.",reindex);
};

// --- Memoria: comentarios y viajes ---

function decisionSource(n){
  return (n.number?"Foto "+n.number:"Elegida a mano")+" · "+labels[n.vote]+" · «"+n.comment+"»";
}
async function loadNotes(retry=false){
  clearTimeout(notesTimer);
  const info=await api("propuestas",{retry});
  waitingRules=info.waiting;
  renderRules();
  $("notesHelp").textContent="Las órdenes claras sobre alguien que sale a solas o sin ti, como «Es Nora sola. Borrar.», se aplican al votar y aparecen abajo como un criterio más. "+
    (can.gemma?"Gemma analiza en este Mac los demás comentarios: revisa cada propuesta y pulsa «Guardar y aplicar» para convertirla en criterio. Omitirla conserva el comentario y el voto.":
      "Para interpretar los demás comentarios hace falta Gemma, que es opcional.");
  $("tripWarnings").replaceChildren();
  for(const alert of info.alerts){
    const row=make("details","","thought");
    row.append(make("summary",alert.topic+" · "+alert.numbers.length+" con voto «No» en la fototeca"),
      make("p","Se respeta tu último voto. Revisa estas fotos antes de eliminarlas."),
      make("small",alert.numbers.join(", ")));
    $("tripWarnings").append(row);
  }
  $("pendingSummary").textContent=counted(info.notes.length,"comentario","comentarios")+" · "+counted(info.proposals.length,"propuesta","propuestas")+(info.pending?" · "+counted(info.pending,"pendiente","pendientes"):"");
  $("retryNotes").hidden=!info.failed;
  $("pastNotes").replaceChildren();
  $("hypotheses").replaceChildren();
  for(const candidate of info.proposals){
    const row=make("article","","hypothesis");
    const content=make("div","");
    const r=candidate.rule;
    content.append(make("strong",r.topic+" · "+labels[r.action]),make("p",r.reason));
    for(const n of candidate.evidence)content.append(make("p",decisionSource(n),"small"));
    content.append(make("small",!r.include.length?"Completa las condiciones antes de guardar.":
      candidate.matches?"Coincide con "+counted(candidate.matches,"voto","votos")+(candidate.disagree?" · "+counted(candidate.disagree,"discrepancia","discrepancias"):""):
      "Aún no hay fotos con esas etiquetas."));
    const actions=make("div","","noteChoices");
    const accept=make("button","Revisar","plain");
    accept.onclick=()=>openRule(r);
    const skip=make("button","Omitir");
    skip.onclick=async()=>{
      await persist(d=>{d.dismissed=[...new Set([...(d.dismissed||[]),...r.sources])]});
      await loadNotes();
    };
    actions.append(accept,skip);
    row.append(content,actions);
    $("hypotheses").append(row);
  }
  for(const n of info.notes){
    const row=make("div","","thought");
    row.append(make("strong",decisionSource(n)),make("p",n.explanation),make("small",n.state));
    $("pastNotes").append(row);
  }
  if(!$("rules").hidden && info.pending>info.failed)notesTimer=setTimeout(()=>loadNotes(),5000);
}
$("retryNotes").onclick=()=>loadNotes(true);
function showVisits(data){
  const output=$("visits");
  output.replaceChildren();
  if(!data.visits.length)return output.append(make("p",data.message));
  output.append(make("strong","Viajes posibles · "+data.destination));
  for(const r of data.visits){
    const trip=r.travel;
    const row=make("article","","hypothesis");
    const content=make("div","");
    content.append(make("strong",trip.start+" → "+trip.end),make("p",
      trip.gps+" por ubicación · "+trip.probables+" probables por fecha · "+trip.screens+" capturas excluidas · "+trip.other+" ubicaciones distintas"+(trip.city?" · radio de 35 km":""),"small"));
    const prior=profile.rules.find(x=>x.travel && x.travel.start===trip.start && x.travel.end===trip.end && x.travel.destination.toLowerCase()===trip.destination.toLowerCase());
    const use=make("button",prior?"Ver criterio existente":"Revisar viaje","plain");
    use.onclick=()=>openRule(prior || r);
    row.append(content,use);
    output.append(row);
  }
}

// --- Foto en revisión ---

function photoAPI(item,mode){
  return library?api("vista/"+item.position,{},true):api("foto/"+mode,item.file,mode==="preview");
}
function refreshFilters(){
  const prior=$("filter").value;
  const all=[...new Set(items.flatMap(tagList))].sort((a,b)=>a.localeCompare(b,"es"));
  $("filter").replaceChildren(new Option("Todas las etiquetas",""));
  for(const t of all)$("filter").add(new Option(t,t));
  if(tripConflicts().length){
    $("filter").add(new Option("Viajes · votos No","!trip"));
    if(prior==="!trip")$("filter").value=prior;
  }
  if(all.includes(prior))$("filter").value=prior;
  alertTrip();
}
function updateBar(){
  if(!items.length)return;
  alertTrip();
  const list=visible();
  const done=items.filter(i=>i.hash).length, failed=items.filter(i=>i.error).length;
  $("progress").textContent=library?"Fototeca · Foto "+number(current().position+1):done+" de "+items.length+" analizadas · "+items.filter(saved).length+" confirmadas";
  $("prev").disabled=!list.some(i=>i.id<index);
  $("next").disabled=!list.some(i=>i.id>index);
  $("pending").disabled=!list.some(i=>!saved(i) && i.id!==index && !i.error);
  $("pending").textContent="Ir a pendiente";
  if(focusMode==="votadas"){
    $("pending").textContent="Sin comentar";
    $("pending").disabled=!nextComment();
    $("focusInfo").textContent=items.length+" fotos · "+items.filter(i=>!hasComment(i)).length+" sin comentar. Tu modelo duda en estas fotos aunque ya las has votado. Se conserva tu voto.";
  }else if(focusMode){
    // Se cargan hasta 200: si hay más, se dice cuántas quedan en total.
    const left=items.filter(i=>!saved(i)).length, more=Math.max(0,(libraryData?.matching || 0)-items.length);
    $("focusInfo").textContent=left+" sin votar"+(more?" y "+number(more)+" más al pulsar Actualizar":"")+(focusMode==="descartes"?". Se propone descartarlas: confirma o corrige.":". Añade un comentario si lo deseas y vota.");
  }
  const count=action=>items.filter(i=>i.rating?.action===action).length;
  $("batch").textContent=focusMode==="votadas"?"↑ Anterior · Puedes corregir el voto o guardar solo el comentario.":
    library?"← No   ·   → Sí   ·   ↓ Dudo   ·   ↑ Anterior   ·   Z Última votada":
    done+failed<items.length?"Gemma analiza las fotos en este Mac…":
    "Sugerencias · "+count("guardar")+" guardar · "+count("revisar")+" revisar · "+count("descartar")+" descartar"+(failed?" · "+failed+" sin analizar":"");
  const at=Math.max(0,list.indexOf(current())-10);
  $("strip").replaceChildren();
  for(const item of list.slice(at,at+24)){
    const ticked=focusMode==="votadas"?hasComment(item):saved(item);
    const b=make("button",((item.position??item.id)+1)+(ticked?" ✓":item.error?" !":""));
    b.setAttribute("aria-current",String(item===current()));
    b.title=item.name;
    b.onclick=()=>jump(item);
    $("strip").append(b);
  }
  if($("editor").open)matches();
}
function verdict(id,action){
  $(id).className=action?"tag "+colors[action]:"small";
  $(id).textContent=action?labels[action]:"Sin predicción";
}
function renderPrediction(){
  const item=current();
  if(!item)return;
  const d=saved(item), rating=item.currentRating || item.rating;
  const visible=showingVotes && (library || !!rating);
  const teacher=item.teacher || d?.teacher;
  const proposed=focusMode==="descartes"?"descartar":"revisar";
  $("retry").hidden=!item.error;
  $("general").textContent=!library?"Selección personal":
    focusMode?(item.currentRating && item.currentRating.action!==proposed?"Criterio actualizado":focusMode==="descartes"?"Descarte propuesto":"Dudosa"):
    d?"Voto registrado":"Tu voto enseña";
  $("verdict").className=d?colors[d.action]:"";
  $("verdict").textContent=item.error?"Sin evaluar":d?"Tu voto · "+({guardar:"Sí",descartar:"No",revisar:"Dudo"})[d.action]:rating || library?"¿Te la quedarías?":"Leyendo la foto…";
  $("scene").textContent=item.error || "";
  $("showVotes").setAttribute("aria-expanded",String(visible));
  $("showVotesText").textContent=visible?"Ocultar predicción":"Ver predicción";
  $("modelResults").hidden=!visible;
  $("saveComment").hidden=!d || (!dirty && focusMode!=="votadas");
  $("saveComment").disabled=!dirty || voting;
  $("saveComment").textContent=focusMode==="votadas"?"Guardar cambios y seguir →":"Guardar cambios";
  changeHint();
  const shown=visible?rating:null;
  const past=item.pastRating || (!focusMode?item.fixed:null);
  const changed=!!d && !!shown && !!past && past.action!==shown.action;
  $("previousRating").hidden=!changed;
  $("previousRating").textContent=changed?"Predicción al votar · "+labels[past.action]:"";
  verdict("personalAction",shown?.action);
  if(visible && item.fetchingVotes && !shown)$("personalAction").textContent="Calculando…";
  $("whyModel").textContent=visible && !item.fetchingVotes?shown?.why || "Todavía no hay una predicción para esta foto.":"";
  $("rivalBox").hidden=!shown?.regresion;
  verdict("rivalAction",shown?.regresion?.action);
  $("teacherBox").hidden=!visible || !teacher;
  verdict("teacherAction",visible?teacher?.action:null);
  $("teacherWhy").textContent=visible?teacher?.why || "":"";
  // En la fototeca se puede votar sin esperar: el servidor anota la predicción antes de aprender del voto.
  $("fields").disabled=(!rating && !library) || !!item.error || loadingImage || voting;
  $("lastVoted").disabled=!previousVote();
  $("lastVoted").textContent=trail===item && d?"Z · Votada antes":"Z · Última votada";
}
async function fetchVotes(item){
  if(!library || !showingVotes || saved(item) || item.revealed || item.fetchingVotes)return;
  // Calcula únicamente la foto actual. La predicción se fija antes de conocer su voto.
  item.fetchingVotes=true;
  try{
    const reply=await api("modelos",{key:item.hash,revision:profile.revision});
    item.fixed=item.rating=reply.rating;
    item.teacher=reply.teacher;
    item.revealed=true;
  }catch(error){
    if(current()===item && !saved(item))problem(error);
  }finally{
    item.fetchingVotes=false;
    if(current()===item)renderPrediction();
  }
}
$("showVotes").onclick=()=>{
  const item=current();
  if(!item || voting || loadingImage)return;
  showingVotes=!showingVotes;
  if(showingVotes)fetchVotes(item);
  renderPrediction();
};
async function rate(){
  const ticket=++ratingId;
  if(library){
    const item=current();
    if(!item)return;
    item.currentRating=null;
    renderPrediction();
    updateBar();
    if(saved(item) || item.contextEdit || item.consulted || item.revealed){
      const [now]=await api("evaluar?key="+item.hash,[tagList(item)]);
      if(ticket!==ratingId || current()!==item)return;
      item.currentRating=now;
      renderPrediction();
    }
    return;
  }
  const ready=items.filter(i=>i.hash && !i.error);
  if(!ready.length)return;
  const result=await api("evaluar",ready.map(tagList));
  if(ticket!==ratingId)return;
  ready.forEach((item,i)=>item.rating=result[i]);
  renderPrediction();
  refreshFilters();
  updateBar();
}
async function scan(refresh=false){
  const ticket=++batchId;
  for(const item of items){
    if(item.hash && !refresh)continue;
    try{
      const data=await photoAPI(item,"tags");
      if(ticket!==batchId)return;
      Object.assign(item,data,{error:null});
      if(item===current() && !dirty)loadForm();
      await rate();
    }catch(error){
      if(ticket!==batchId)return;
      item.error=error.message;
      item.rating=null;
      updateBar();
      renderPrediction();
    }
  }
}

// --- Comentario ---

function choose(next){
  for(const b of document.querySelectorAll("[data-choice]"))b.setAttribute("aria-pressed",String(next===b.dataset.choice));
}
function changeHint(){
  $("changeHint").hidden=!dirty;
  $("changeHint").textContent=saved(current())?"Cambios pendientes. Puedes guardarlos sin modificar tu voto.":"Tu comentario y el contexto se guardarán al votar.";
}
function setScope(value){
  commentScope=value;
  $("saveComment").hidden=!saved(current()) || (!dirty && focusMode!=="votadas");
  $("saveComment").disabled=!dirty || voting;
  $("scope").hidden=!$("why").value.trim();
  $("scopeNote").hidden=false;
  $("scopeNote").textContent=value==="regla" && scopeRule?"Se aplicará ya a las demás fotos: "+scopeRule.topic+" → "+labels[scopeRule.action]+".":
    value==="regla"?(can.gemma?"Gemma propondrá un criterio en Memoria. Tú decides si lo aplicas.":"Quedará en Memoria como regla por concretar: allí eliges las condiciones."):
    value==="foto"?(can.gemma?"Gemma interpretará este comentario solo para esta foto.":"Se guarda con esta foto."):
    "Se conserva la interpretación de tu comentario anterior.";
  changeHint();
  for(const b of document.querySelectorAll("[data-scope]"))b.setAttribute("aria-pressed",String(value===b.dataset.scope));
}
for(const button of document.querySelectorAll("[data-scope]")){
  button.onclick=()=>{dirty=true;scopeChosen=true;setScope(button.dataset.scope)};
}
// Una orden clara («Es Nora sola. Borrar.») se marca sola como regla general, salvo que elijas otra cosa.
function readScope(){
  const item=current(), reason=$("why").value.trim(), ticket=++scopeTicket;
  clearTimeout(scopeTimer);
  scopeRule=null;
  if(!reason)return;
  scopeTimer=setTimeout(async()=>{
    const found=await api("alcance",{reason,action:saved(item)?.action || ""});
    if(ticket!==scopeTicket || current()!==item)return;
    scopeRule=found.topic?found:null;
    setScope(scopeChosen?commentScope:scopeRule?"regla":"foto");
  },200);
}
$("why").oninput=()=>{
  dirty=true;
  if(!$("why").value.trim())scopeChosen=false;
  setScope(scopeChosen?commentScope:"foto");
  readScope();
};
function announce(result){
  if(!result)return "";
  const what=result.topic+" → "+labels[result.action];
  return {
    nueva:"Criterio nuevo: "+what+". "+(result.waiting?"En espera: "+result.waiting:"Se aplica desde la próxima foto"+(result.photos>1?" (solo se reconoce a esa persona en "+number(result.photos)+" de tu fototeca)":"")+".")+" Puedes pausarlo en Memoria.",
    incluida:"Ya lo estoy aplicando: "+what+".",
    pendiente:"En Memoria ya hay otro criterio para «"+result.topic+"», en pausa o con otra acción. No lo he cambiado.",
    contraria:"No lo aplico todavía: en otras fotos así has votado lo contrario. Lo tienes propuesto en Memoria.",
    retirada:"He retirado el criterio que había creado este comentario."
  }[result.state] || "";
}
$("saveComment").onclick=async()=>{
  const item=current();
  if(!item || !saved(item) || busy || voting || loadingImage || !dirty)return;
  voting=true;
  renderPrediction();
  try{
    const reason=$("why").value.trim();
    const result=await api("comentario",{revision:profile.revision,key:item.hash,reason,
        commentScope:reason?commentScope:"auto",chosen:scopeChosen,...storedContext(item)});
    profile.revision=result.revision;
    profile.decisions[item.hash]=result.decision;
    if(result.rules){
      profile.rules=result.rules;
      renderRules();
    }
    const news=announce(result.applied);
    dirty=false;
    delete item.contextEdit;
    inferred=await api("eventos");
    renderContext();
    refreshFilters();
    updateBar();
    await rate();
    if(focusMode==="votadas")advanceComments();
    else notice("Cambios guardados. Se conserva tu voto.");
    if(news)notice(news);
  }finally{voting=false;renderPrediction()}
};

// --- Navegar y votar ---

function renderDate(item){
  $("when").hidden=!library || item.date===undefined;
  if($("when").hidden)return;
  const at=new Date(item.date*1000);
  $("when").textContent=!item.date?"Sin fecha":[at.toLocaleDateString("es-ES",{weekday:"long",day:"numeric",month:"long",year:"numeric"})+" · "+
    at.toLocaleTimeString("es-ES",{hour:"2-digit",minute:"2-digit"}),item.day.n+" de "+item.day.total+" de ese día"].join(" · ");
}
function loadForm(){
  const item=current();
  const d=saved(item);
  $("why").value=d?.reason || "";
  scopeChosen=!!d?.reason && d.commentScope==="regla";
  scopeRule=null;
  ++scopeTicket;
  if(scopeChosen)readScope();
  renderDate(item);
  setScope(d?.reason?(d.commentScope || "auto"):"foto");
  fetchVotes(item);
  expandContext(false);
  renderContext();
  choose(d?.action || "");
  renderPrediction();
}
function mayLeave(){return !busy && !voting && (!dirty || confirm("¿Dejar sin registrar los cambios de esta foto?"))}
async function jump(item,force=false){
  if(!item || (!force && (item===current() || !mayLeave())))return;
  if(current())delete current().contextEdit;
  const ticket=++renderId;
  index=item.id;
  loadingImage=true;
  dirty=false;
  notice();
  $("filename").textContent=item.name;
  $("photo").hidden=true;
  $("message").hidden=false;
  $("message").textContent="Preparando vista previa…";
  if(previewURL)URL.revokeObjectURL(previewURL);
  loadForm();
  updateBar();
  if(library)rate();
  try{
    const blob=await photoAPI(item,"preview");
    if(ticket!==renderId)return;
    previewURL=URL.createObjectURL(blob);
    $("photo").src=previewURL;
    await $("photo").decode();
    if(ticket!==renderId)return;
    loadingImage=false;
    renderPrediction();
    $("photo").hidden=false;
    $("message").hidden=true;
  }catch(error){
    if(ticket===renderId)$("message").textContent=error.message;
  }
}
$("back").onclick=()=>{
  if(!mayLeave())return;
  ++batchId;
  ++renderId;
  ++ratingId;
  clearTimeout(pollId);
  if(previewURL)URL.revokeObjectURL(previewURL);
  $("photo").removeAttribute("src");
  items=[];
  library=false;lastVote=null;
  setFocusMode("");
  dirty=false;
  show("review");
};
document.querySelector(".pick").onclick=()=>$("files").click();
$("files").onchange=()=>{
  const files=Array.from($("files").files);
  $("files").value="";
  if(!files.length)return;
  library=false;
  setFocusMode("");
  lastVote=null;
  ++ratingId;
  items=files.map((file,id)=>({name:file.name,file,id}));
  $("filter").value="";
  show("review");
  jump(items[0],true);
  scan();
};
$("prev").onclick=()=>jump(visible().filter(i=>i.id<index).pop());
$("next").onclick=()=>jump(visible().find(i=>i.id>index));
function pending(){
  const options=visible().filter(i=>!i.error && !saved(i) && i!==current());
  return options.find(i=>i.id>index) || options[0];
}
$("pending").onclick=()=>jump(focusMode==="votadas"?nextComment():pending());
// Primera pulsación: la última votada. Las siguientes retroceden voto a voto.
let trail=null;
function previousVote(){
  const when=item=>saved(item)?.date || "";
  const history=items.filter(saved).sort((a,b)=>when(a)<when(b)?1:when(a)>when(b)?-1:b.id-a.id);
  const at=history.indexOf(current());
  return history[at>=0 && (at===0 || trail===current())?at+1:0];
}
async function goBack(){
  const target=previousVote();
  if(!target || !mayLeave())return;
  trail=target;
  await jump(target,true);
}
$("lastVoted").onclick=goBack;
$("retry").onclick=()=>scan();
$("filter").onchange=()=>{
  if(!visible().includes(current())){
    if(mayLeave())jump(visible()[0],true);
    else $("filter").value="";
  }
  updateBar();
};
for(const b of document.querySelectorAll("[data-choice]"))b.onclick=()=>vote(b.dataset.choice);
document.addEventListener("keydown",event=>{
  if(event.defaultPrevented || event.repeat || event.metaKey || event.altKey || event.ctrlKey ||
      $("review").hidden || $("session").hidden || $("editor").open ||
      event.target.closest("input,textarea,select,[contenteditable=true]"))return;
  const keys={ArrowLeft:"descartar",ArrowRight:"guardar",ArrowDown:"revisar",s:"guardar",n:"descartar"};
  if(event.key==="ArrowUp"){event.preventDefault();$("prev").click();return}
  if(event.key.toLowerCase()==="z"){event.preventDefault();goBack();return}
  if(!keys[event.key] || $("fields").disabled)return;
  event.preventDefault();
  vote(keys[event.key]);
});
async function vote(action){
  const item=current();
  if(voting || busy || loadingImage || !item?.hash || $("fields").disabled)return;
  voting=true;
  $("fields").disabled=true;
  const reason=$("why").value.trim();
  const chosen=scopeChosen;
  let news="";
  const prior=saved(item);
  const decision={action,reason,commentScope:reason?commentScope:"auto",compare:prior?.compare ?? !!item.rating?.compare,
    date:new Date().toISOString(),tags:visualTags(item),...storedContext(item),suggestion:item.rating?.action || "",teacher:item.teacher || null,
    corrected:!!prior?.corrected};
  try{
    const reply=await api("votar",{revision:profile.revision,key:item.hash,decision,chosen,focus:focusMode});
    profile.revision=reply.revision;
    profile.decisions[item.hash]=reply.decision;
    if(reply.rules)profile.rules=reply.rules;
    news=announce(reply.applied);
    if(reply.rating)item.fixed=item.rating=reply.rating;
    if(decision.reason || inferred[item.hash]?.context?.length)inferred=await api("eventos");
    renderRules();
    dirty=false;
    lastVote=item;
    delete item.contextEdit;
    refreshFilters();
    choose(action);
    updateBar();
    await advance();
  }finally{
    voting=false;
    renderPrediction();
    if(news)notice(news);
  }
}
async function advance(){
  if(focusMode==="votadas"){
    const another=visible().find(i=>i.id>index && !hasComment(i)) || nextComment();
    return another?jump(another,true):notice("Voto actualizado. Puedes volver a la fototeca.");
  }
  if(focusMode){
    const next=pending();
    return next?jump(next,true):notice("Has terminado esta selección. Pulsa Actualizar para "+(focusMode==="descartes"?"buscar más descartes propuestos.":"volver a calcular las dudas."));
  }
  if(!library){
    const next=pending();
    if(next)jump(next,true);
    await rate();
    if(!next)notice("Has terminado esta selección. Puedes revisar tus decisiones o elegir otra tanda.");
    return;
  }
  libraryStatus();
  let next=pending();
  const started=libraryData.first.done>=libraryData.first.need;
  if(!next){
    await refreshLibrary();
    next=pending();
  }
  if(next)jump(next,true);
  if(!started && libraryData.first.done>=libraryData.first.need)notice("Ya tienes "+libraryData.first.need+" votos al azar. A partir de ahora van por fecha: puedes cambiar el orden arriba.");
  else if(!next)notice(!libraryData.remaining?"Has votado todas tus fotos.":$("filter").value?"Has terminado este filtro. Elige otra etiqueta.":"Preparando las siguientes fotos…");
}
$("download").onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify(profile,null,2)],{type:"application/json"}));
  const link=document.createElement("a");
  link.href=url;
  link.download="contraluz-memoria-"+new Date().toISOString().slice(0,10)+".json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
};
$("restore").onclick=()=>$("json").click();
$("json").onchange=async()=>{
  const file=$("json").files[0];
  $("json").value="";
  if(!file || !mayLeave())return;
  let imported;
  try{imported=JSON.parse(await file.text())}catch{}
  if(imported?.version!==2 || !Array.isArray(imported.rules) || !imported.decisions)return notice("Elige un archivo exportado desde Contraluz.");
  if(!confirm("¿Sustituir la memoria y las decisiones con el archivo importado?"))return;
  await persist(d=>{d.rules=imported.rules;d.decisions=imported.decisions;d.identities=imported.identities || {};d.dismissed=imported.dismissed || []});
  dirty=false;
  if(library)await startLibrary();
  else if(items.length){loadForm();await scan(true)}
  notice("Memoria importada.");
};
window.addEventListener("beforeunload",event=>{if(dirty || busy || voting){event.preventDefault();event.returnValue=true}});

// --- Fototeca ---

function learning(){
  // Lo que falta para que el modelo empiece a opinar. Vacío cuando ya puede.
  const votes=Object.values(profile.decisions).map(d=>d.action);
  const yes=votes.filter(a=>a==="guardar").length, no=votes.filter(a=>a==="descartar").length;
  if(yes+no>=need.votes && Math.min(yes,no)>=need.each)return "";
  return "Tu modelo empieza a opinar con "+need.votes+" votos, al menos "+need.each+" de cada. Llevas "+counted(yes,"sí","síes")+" y "+counted(no,"no","noes")+".";
}
function libraryStatus(){
  if(!libraryData || !library || focusMode)return;
  const info=libraryData, status=info.status, errors=status.errors || 0;
  const voted=info.voted+items.filter(saved).filter(i=>!i.counted).length;
  const first=Math.min(info.first.need,info.first.done+voted-info.voted);
  const starting=first<info.first.need;
  $("libStatus").textContent=(starting?"Primeros votos, al azar · "+first+" de "+info.first.need:number(voted)+" votadas de "+number(info.total))+
    (can.gemma?" · Gemma ha descrito "+number(status.done || 0)+(errors?" · "+counted(errors,"pendiente de reintento","pendientes de reintento"):""):"")+
    (learning()?". "+learning():"");
  $("progressBar").max=starting?info.first.need:info.total;
  $("progressBar").value=starting?first:voted;
  $("pause").textContent=info.paused?"Reanudar Gemma":errors && !status.active?"Reintentar":"Pausar Gemma";
  $("pause").hidden=!can.gemma;
}
const byDate=()=>library && !focusMode && !!libraryData?.order && libraryData.order!=="azar";
// Primero lo votado, tal como estaba; después lo pendiente por fecha (a igual fecha, por posición).
function inDateOrder(list){
  const sign=libraryData.order==="reciente"?-1:1;
  return [...list.filter(saved),...list.filter(i=>!saved(i)).sort((a,b)=>sign*(a.date-b.date) || a.position-b.position)];
}
async function refreshLibrary(){
  const ticket=batchId;
  const info=await api("lote",{focus:focusMode});
  if(ticket!==batchId || !library)return;
  libraryData=info;
  photoCount=info.total;
  const known=new Set(items.map(item=>item.hash));
  const waiting=!!items.length && items.every(saved);
  const added=info.entries.filter(entry=>!known.has(entry.hash)).map(entry=>({...entry,name:"Foto "+number(entry.position+1),rating:entry.fixed}));
  if(byDate() && added.length){
    // Una miniatura que llega tarde entra en su sitio, detrás de la foto que se está viendo.
    const at=items.length?index+1:0;
    items=[...items.slice(0,at),...inDateOrder([...items.slice(at),...added])];
  }else items.push(...added);
  items.forEach((item,id)=>{item.id=id;item.counted=!!saved(item)});
  $("orderFilter").hidden=!focusMode && info.first.done<info.first.need;
  $("orderFilter").value=info.order;
  libraryStatus();
  if(known.size!==items.length)refreshFilters();
  if(focusMode && !items.length){
    $("session").hidden=true;
    $("focusInfo").textContent="No hay "+(focusMode==="descartes"?"descartes propuestos sin votar":"fotos dudosas en esta selección")+(learning()?". "+learning():". Puedes volver a la fototeca.");
    return;
  }
  if(items.length && $("session").hidden){
    $("session").hidden=false;
    await jump(items.find(i=>focusMode==="votadas"?!hasComment(i):!saved(i)) || items[0],true);
  }else if(items.length){
    updateBar();
    if(!focusMode && !dirty && !voting && !loadingImage && saved(current()) && (lastVote===current() || waiting && trail!==current()) && pending())jump(pending(),true);
  }
  clearTimeout(pollId);
  const starting=info.first.need-info.first.done;
  const wanted=Math.min(80,starting>0?starting:80,info.remaining);
  if(library && !focusMode && info.entries.filter(e=>!saved(e)).length<wanted)pollId=setTimeout(()=>refreshLibrary().catch(problem),3500);
}
async function startLibrary(focus=""){
  if(!mayLeave())return;
  ++batchId;++ratingId;++renderId;
  dirty=false;
  library=true;
  clearTimeout(pollId);
  setFocusMode(focus);
  $("focusName").textContent=focusTitles[focus] || "";
  $("focusInfo").textContent="Cargando fotos…";
  items=[];lastVote=null;index=0;
  $("filter").value="";
  show("review");
  await refreshLibrary();
  if(!items.some(i=>!saved(i)) && !focusMode)notice(libraryData.remaining?"Preparando las siguientes fotos… La primera vez tarda un poco.":"Has votado todas tus fotos.");
}
$("album").onclick=()=>startLibrary();
$("pause").onclick=async()=>{
  await api("cola/"+(libraryData.paused || (!libraryData.status.active && libraryData.status.errors)?"continuar":"pausa"));
  await refreshLibrary();
};

// --- Filtros: dudosas y descartes propuestos ---

const focusTitles={votadas:"Dudosas ya votadas",pendientes:"Dudosas sin votar",descartes:"Descartes propuestos sin votar"};
let focusMode="";
function setFocusMode(mode){
  focusMode=mode;
  $("focusFilter").value=mode;
  $("focusFilter").hidden=$("orderFilter").hidden=!library;
  // Dentro de un filtro no hay azar: se puede ordenar por la nota del modelo.
  const last=mode?new Option(mode==="descartes"?"Las más claras primero":"Las más dudosas primero","nota"):new Option("Al azar","azar");
  $("orderFilter").replaceChildren(new Option("Por fecha · antiguas primero","fecha"),new Option("Por fecha · recientes primero","reciente"),last);
  $("libraryInfo").hidden=!!mode || !library;
  $("focusIntro").hidden=!mode;
  $("lastVoted").hidden=!!mode;
  $("back").hidden=library && !can.gemma;
}
function hasComment(item){
  return !!saved(item)?.reason?.trim();
}
function nextComment(){
  const candidates=visible().filter(i=>i!==current() && !hasComment(i));
  return candidates.find(i=>i.id>index) || candidates[0];
}
function advanceComments(){
  const target=nextComment();
  if(target)jump(target,true);
  else notice("Cambios guardados. Has recorrido esta selección.");
}
$("focusFilter").onchange=()=>{
  const mode=$("focusFilter").value;
  $("focusFilter").value=focusMode;
  startLibrary(mode);
};
$("orderFilter").onchange=async()=>{
  const order=$("orderFilter").value;
  $("orderFilter").value=libraryData.order;
  if(!mayLeave())return;
  const mode=focusMode;
  await api((mode?"orden-filtro/":"orden/")+order);
  dirty=false;
  await startLibrary(mode);
};
$("focusBack").onclick=()=>startLibrary();
$("focusRefresh").onclick=()=>startLibrary(focusMode);
$("focusScore").onclick=()=>openScore();

// --- Aciertos ---

async function openScore(){
  if(!voting && !mayLeave())return;
  show("scorePanel");
  $("scoreStart").disabled=!photoCount;
  $("scoreIntro").textContent="Calculando…";
  $("metrics").replaceChildren();
  const m=await api("aciertos");
  const votes=m.votes.guardar+m.votes.descartar;
  $("scoreIntro").textContent=m.model?"Tu modelo ha aprendido de "+number(m.model)+" votos. Llevas "+counted(m.votes.guardar,"sí","síes")+" y "+counted(m.votes.descartar,"no","noes")+".":
    learning() || "Llevas "+number(votes)+" votos. Falta que haya síes y noes de al menos "+need.days+" ratos distintos.";
  const rows=[["Al azar · la medida buena",m.random],["Al azar · últimas 100",m.random.judged>150?m.recent:{}],["Por fecha",m.porFecha],
    ["Gemma sola, al azar",m.teacher],["Gaussiano, el que decide",m.duelo.gaussiano],["Regresión, en las mismas",m.duelo.regresion]].filter(([,r])=>r.judged);
  if(rows.length){
    const table=make("table","");
    const head=make("tr","");
    for(const text of ["","Fotos","Aciertos","Dudas","Fallos","Descartes propuestos","De esos, guardaste"])head.append(make("th",text));
    table.append(head);
    const share=(n,r)=>Math.round(100*n/r.judged)+" %";
    for(const [name,r] of rows){
      const row=make("tr","");
      for(const text of [name,number(r.judged),share(r.hits,r),share(r.doubts,r),share(r.judged-r.hits-r.doubts,r),number(r.discard),number(r.bad)])row.append(make("td",text));
      table.append(row);
    }
    $("metrics").append(table);
  }else $("metrics").append(make("p","Todavía no hay predicciones que comparar con tus votos."));
  const {pendientes,descartes}=m.porFiltro, waste=m.basura;
  if(pendientes.judged)$("metrics").append(make("p","Dudosas que has resuelto con el filtro · "+number(pendientes.judged)+" · guardaste "+number(pendientes.kept)+"."));
  if(descartes.judged)$("metrics").append(make("p","Descartes propuestos que has revisado · "+number(descartes.judged)+" · guardaste "+number(descartes.kept)+"."));
  if(waste.flagged)$("metrics").append(make("p","Filtro de papeles, capturas y pantallas · marca "+number(waste.flagged)+" de las que has votado · guardaste "+number(waste.kept)+"."+(waste.trusted?"":" Falla demasiado con tus fotos: se ha apagado.")));
}
$("scoreNav").onclick=openScore;
$("scoreStart").onclick=()=>startLibrary();

// --- Personas ---

let groups=[],activeGroup=null,shownGroups=0;
const portraits=new Map();
const observer=new IntersectionObserver(entries=>{
  for(const entry of entries){
    if(!entry.isIntersecting)continue;
    const img=entry.target;
    observer.unobserve(img);
    const key=img.dataset.crop;
    if(!portraits.has(key))portraits.set(key,api("cara/"+key,{},true).then(blob=>URL.createObjectURL(blob)));
    portraits.get(key).then(url=>img.src=url).catch(()=>{img.alt="Sin vista previa";portraits.delete(key)});
  }
},{rootMargin:"180px"});
function portrait(group,n){
  const img=document.createElement("img");
  img.alt="Cara en foto "+(group.positions[n]+1);
  img.title=img.alt;
  img.dataset.crop=group.id+"/"+group.positions[n];
  observer.observe(img);
  return img;
}
function drawPeople(reset=true){
  if(reset){shownGroups=0;$("persons").replaceChildren()}
  const names=profile.identities || {};
  const mode=$("peopleFilter").value;
  const list=groups.filter(g=>mode==="all" || (mode==="assigned"?names[g.id]:g.total>=2));
  $("peopleCount").textContent=counted(list.length,"grupo","grupos")+" · "+Object.keys(names).length+" con nombre";
  for(const g of list.slice(shownGroups,shownGroups+18)){
    const card=make("button","","faceCard");
    const pics=make("div","","faceRow");
    for(let i=0;i<Math.min(3,g.positions.length);i++)pics.append(portrait(g,i));
    const details=make("div","","line");
    details.append(make("strong",displayName(names[g.id]) || (g.name?"¿"+g.name+"?":"Poner nombre")),make("span",counted(g.total,"foto","fotos")));
    card.append(pics,details);
    card.onclick=()=>editIdentity(g);
    $("persons").append(card);
  }
  shownGroups+=18;
  $("morePeople").hidden=shownGroups>=list.length;
  if(!list.length)$("persons").textContent=mode==="assigned"?"Todavía no hay grupos con nombre.":"Todavía no hay grupos que enseñar.";
}
const peopleProblems={
  "":"Conecta primero con Fotos.",
  denied:"Contraluz no tiene permiso para leer Fotos.",
  permission:"macOS no ha dejado abrir la fototeca. Pulsa «Elegir la fototeca a mano» y escoge tu «Fototeca de Fotos», que suele estar en Imágenes.",
  unavailable:"No encuentro la fototeca en su sitio habitual. Pulsa «Elegir la fototeca a mano» y escógela.",
  schema:"Esta versión de Fotos guarda las personas de otra forma. El resto de Contraluz funciona sin ellas.",
  empty:"Fotos todavía no ha agrupado a nadie. Lo hace solo, con el Mac enchufado y Fotos cerrada.",
  busy:"Fotos estaba usando su base de datos. Pulsa «Buscar fotos nuevas» en un rato.",
  error:"No he podido leer los grupos de personas. Vuelve a intentarlo con «Elegir la fototeca a mano»."
};
async function loadPeople(){
  const info=await api("personas");
  const message=photoCount?peopleProblems[info.status]:peopleProblems[""];
  $("peopleStatus").hidden=!message;
  $("peopleStatus").textContent=message || "";
  $("chooseLibrary").hidden=!photoCount;
  groups=info.groups;
  drawPeople();
}
async function openPeople(){
  if(!mayLeave())return;
  if(dirty)await jump(current(),true);
  show("peoplePanel");
  await loadPeople();
}
function editIdentity(g){
  activeGroup=g;
  const assigned=profile.identities?.[g.id];
  $("who").textContent=assigned?"Editar nombre":"¿Quién es?";
  $("identityCount").textContent=counted(g.total,"foto","fotos")+" en la fototeca";
  $("portraits").replaceChildren(...g.positions.map((_,n)=>portrait(g,n)));
  $("nameError").textContent="";
  $("identityName").value=displayName(assigned) || g.name;
  $("roles").replaceChildren();
  for(const text of ["Yo","Mi pareja"]){
    const button=make("button",text);
    button.type="button";
    button.onclick=()=>{$("identityName").value=text};
    $("roles").append(button);
  }
  $("unlink").hidden=!assigned;
  $("identityDialog").showModal();
  $("portraits").scrollTop=0;
}
async function setIdentity(remove=false){
  const group=activeGroup;
  const value=$("identityName").value.trim().normalize("NFC").replace(/^@/,"").replace(/\s+/g," ");
  const tag="@"+value.toLowerCase();
  if(!remove && (!value || value.includes(",") || tag===accompanied || aloneName(tag) || withoutName(tag))){
    $("nameError").textContent="Usa un nombre individual o una relación.";
    return;
  }
  $("saveName").disabled=true;
  $("unlink").disabled=true;
  try{
    await persist(d=>{
      d.identities ||= {};
      if(remove)delete d.identities[group.id];
      else d.identities[group.id]=tag;
    });
    if(!remove)catalog.set(tag,tag===me?"Yo":value);
    $("identityDialog").close();
    drawPeople();
    if(items.length){
      refreshFilters();
      renderContext();
      await rate();
    }
    notice(remove?"Nombre desvinculado. Tus votos se conservan.":"Nombre guardado. Se aplicará a las fotos vinculadas a este grupo.");
  }catch(error){$("nameError").textContent=error.message}
  finally{$("saveName").disabled=false;$("unlink").disabled=false}
}
$("peopleNav").onclick=openPeople;
$("peopleFilter").onchange=()=>drawPeople();
$("morePeople").onclick=()=>drawPeople(false);
$("closePerson").onclick=()=>$("identityDialog").close();
$("unlink").onclick=()=>setIdentity(true);
$("nameForm").onsubmit=event=>{event.preventDefault();setIdentity()};

// --- Arranque ---

async function init(){
  const info=await api("inicio");
  profile=info.profile;
  can=info.can;
  need=info.need;
  inferred=await api("eventos");
  document.querySelector(".pick").hidden=!can.gemma;
  $("visualHelp").textContent=can.gemma?" Las etiquetas sin @ las pone Gemma al mirar la foto.":" Las etiquetas sin @ las pone Gemma, que es opcional y no está instalada.";
  connectionState({photos:info.photos,...info.connection});
  renderRules();
  if(info.connection.state==="working")followConnection();
  const place=location.hash.slice(1);
  if(place==="memoria"){show("rules");await loadNotes()}
  else if(place==="personas")await openPeople();
  else if(place==="aciertos")await openScore();
  else if(!photoCount)show("review");
  else await startLibrary(Object.hasOwn(focusTitles,place)?place:"");
}
init();
