const {app, dialog, nativeTheme} = require('electron');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');

if (process.env.HORIZON_SMOKE_PROFILE) app.setPath('userData', process.env.HORIZON_SMOKE_PROFILE);

let typographySent = false;
let delayPicker;
const nativeOpenDialog=dialog.showOpenDialog.bind(dialog);
dialog.showOpenDialog=async(win,options)=>{
  if(options.properties?.includes('multiSelections')){
    if(delayPicker) await new Promise(resolve=>delayPicker(resolve));
    const source=path.join(app.getPath('userData'),'smoke-note.txt');
    fs.writeFileSync(source,'Document to remove before sending.');
    return {canceled:false,filePaths:[source]};
  }
  return nativeOpenDialog(win,options);
};
let finished = false;
const timeout = setTimeout(() => finish('Timed out', 1), 30000);
function finish(result, code) {
  if (finished) return;
  finished = true;
  clearTimeout(timeout);
  fs.writeFileSync(process.env.HORIZON_SMOKE_RESULT, result);
  server.close();
  app.exit(code);
}

function blankPdf() {
  const objects = [
    '<</Type /Catalog /Pages 2 0 R>>',
    '<</Type /Pages /Count 1 /Kids [3 0 R]>>',
    '<</Type /Page /Parent 2 0 R /MediaBox [0 0 200 200]>>',
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = [];
  for (const [index, object] of objects.entries()) {
    offsets.push(pdf.length);
    pdf += (index + 1) + ' 0 obj\n' + object + '\nendobj\n';
  }
  const start = pdf.length;
  pdf += 'xref\n0 4\n0000000000 65535 f \n';
  for (const offset of offsets) pdf += String(offset).padStart(10, '0') + ' 00000 n \n';
  pdf += 'trailer\n<</Size 4 /Root 1 0 R>>\nstartxref\n' + start + '\n%%EOF\n';
  return Buffer.from(pdf).toString('base64');
}

const libraryState = {
  workspace:'Smoke workspace', workspaces:['Smoke workspace'],
  chats:[{task_id:'smoke', title:'Smoke', messages:[]}], current:0, busy:false,
  cards:[{card_id:'related-term',version:1,title:'Related term',aliases:['Ａlternate name'],content:'Definition only',status:'active',updated_at:1}],
  questions:[{question_id:'q1',version:1,prompt:'Prompt marker',answer:'Answer marker [[term:related-term]]',term_ids:['related-term']}],
  active_pedia_ids:['local'],
  bulletin_links:[
    {owner:'local',kind:'term',id:'related-term',title:'Related term',summary:'Definition only',term_ids:['related-term'],validity:'valid'},
    {owner:'local',kind:'question',id:'q1',title:'Prompt marker',summary:'Answer marker',term_ids:['related-term'],validity:'valid'},
    {owner:'local',kind:'frontier',id:'following',title:'following',summary:'',term_ids:[]}
  ],
  children:[{child_id:'report',role:'editor',status:'succeeded',result:JSON.stringify({report_id:'report',version:1})}],
  archive_sources:[
    {source_id:'d-html',title:'Shared title',summary:'HTML document',sha256:'html',media_type:'text/html',version:1},
    {source_id:'d-pdf',title:'Test PDF',summary:'Paper',sha256:'pdf',media_type:'application/pdf',version:1},
    {source_id:'s-url',title:'Legacy URL',url:'https://example.com/'},
  ],
  archive_reports:[{report_id:'r-html',title:'Shared title',summary:'Review',covered_docs:['d-html'],status:'completed'}],
  turns:[], providers:[], materials:[{material_id:'material', title:'Test source', source:{label:'Source'}}, {material_id:'pdf', title:'Test PDF', source:{label:'Source'}}],
};
libraryState.frontiers=['following','paused'].map(status=>({frontier_id:status,version:1,question:status,status,tracked:status==='following'}));
for(const [prompt,validity] of [['q2','valid'],['q3','questionable']]) {
  libraryState.questions.push({question_id:prompt,prompt,answer:'',term_ids:[],validity,tracked:true});
}
if (process.env.HORIZON_SMOKE_LIBRARY_ONLY) {
  libraryState.archive_sources.push({source_id:'s-legacy',material_id:'legacy-package',
    title:'Legacy archive package',summary:'Saved original',sha256:'legacy',version:1});
}
libraryState.pedia_identity='local';
libraryState.pedias=[{identity:'local',name:'First Pedia'}];
if(process.env.HORIZON_SMOKE_QUESTION_ONLY) {
  libraryState.cards.push(
    {card_id:'legacy-term',version:1,title:'Legacy term',aliases:[],status:'active'},
    {card_id:'replacement',version:1,title:'Replacement term',aliases:['different-word'],status:'active'},
  );
  Object.assign(libraryState.questions[0], {
    prompt:'Prompt [[term:related-term]]',
    answer:'Explains [[term:legacy-term]] and [[term:related-term]].',
  });
}
const frontierPanelOnly = process.env.HORIZON_SMOKE_FRONTIER_PANEL_ONLY === '1';
const frontierProgress = [{progress_id:'seed-progress',frontier_id:'following',version:2,content:'Saved progress',source_ids:['d-html']}];
let frontierReview;
let frontierRequest;
if(process.env.HORIZON_SMOKE_TERM_ONLY) {
  libraryState.cards.push({card_id:'another-term',version:1,title:'Another term',aliases:['other nickname'],content:'Other definition',status:'active'});
}
const schedulePanelOnly = process.env.HORIZON_SMOKE_SCHEDULE_PANEL_ONLY === '1';
if (schedulePanelOnly) {
  libraryState.schedules = [
    {schedule_id:'legacy', version:1, title:'Legacy held', scope:'Legacy prompt', workspace:libraryState.workspace,
      status:'active', next_at:160, last_trigger_at:100, covered_until:100, interval_seconds:60,
      active_run:{status:'coverage_pending'}},
    {schedule_id:'paused', version:1, title:'Paused timer', scope:'Timer prompt', workspace:'Saved workspace outside registry',
      status:'paused', next_at:170, interval_seconds:60},
  ];
}
if (process.env.HORIZON_SMOKE_KNOWLEDGE_CARDS_ONLY) {
  const longTitle = 'UnbrokenTitle'.repeat(12);
  for (let i = 0; i < 5; i++) {
    const title = i === 0 ? longTitle : 'Card ' + i;
    libraryState.questions.push({question_id:'card-question-'+i, version:1, prompt:title, answer:'Card summary', validity:'valid', tracked:true});
    libraryState.frontiers.push({frontier_id:'card-frontier-'+i, version:1, question:title, description:'Card summary', status:'following', tracked:true});
  }
}
if(process.env.HORIZON_SMOKE_PEDIA_SCOPE_ONLY) {
  libraryState.pedias.push({identity:'other',name:'Second Pedia'});
  libraryState.other_pedia_entries={other:{
    terms:[{card_id:'12345678-1234-4234-8234-123456789abc',version:1,title:'Shared marker term',aliases:[],content:'Second term detail',status:'active'}],
    questions:[{question_id:'q-other',version:1,prompt:'Shared marker question',answer:'Second question detail',term_ids:['12345678-1234-4234-8234-123456789abc']}],
    frontiers:[{frontier_id:'f-other',version:1,question:'Shared marker frontier',description:'Second frontier detail',status:'following',tags:['测试']}],
  }};
  libraryState.cards[0]={...libraryState.cards[0],title:'Shared marker local term'};
  libraryState.questions[0]={...libraryState.questions[0],prompt:'Shared marker local question'};
  libraryState.frontiers[0]={...libraryState.frontiers[0],question:'Shared marker local frontier'};
}
if (process.env.HORIZON_SMOKE_SELECTORS) {
  libraryState.configured = process.env.HORIZON_SMOKE_SELECTORS === 'configured';
  libraryState.model = 'Short';
  libraryState.models = ['Short', 'Long'.repeat(90)];
}
let unexpectedDraftPlans = 0;

if (process.env.HORIZON_SMOKE_COMPOSER_PANEL_ONLY) {
  libraryState.configured = true;
  libraryState.pedia_references = [...libraryState.bulletin_links].reverse().map(({kind,owner:identity,id,title})=>({kind,identity,id,title}));
  libraryState.pedia_references.push(...Array.from({length:40},(_,i)=>({kind:'frontier',identity:'local',id:'long-'+i,title:'Long candidate '+i})));
  libraryState.chats[0].question_round = {
    id:'question-panel-smoke',index:1,collapsed:false,
    questions:[{text:'First fixture question',kind:'single',options:['First']},{text:'Second fixture question',kind:'text'}],
    answers:[{selected:[0]},{custom:'Persisted fixture draft'}],
  };
}

const reportCss = fs.readFileSync(path.join(__dirname, '../backend/publishing/writer/templates/push.css'), 'utf8');
const reportHtml = fs.readFileSync(path.join(__dirname, '../backend/publishing/writer/templates/push.html'), 'utf8')
  .replace('{{CSS}}', reportCss).replaceAll('{{TITLE}}', 'Published report original')
  .replace('{{BODY}}', '<p><span class="source-pill generated">Generated figure</span><span class="source-pill">Original</span></p>');

const webCss = fs.readFileSync(path.join(__dirname, '../backend/publishing/writer/templates/push-web.css'), 'utf8');
const webOriginal = '<style>' + webCss + 'article > p + p {color: #197142}</style><article><p>First</p><p>Second</p></article><header class="masthead"><div class="kicker">Writer</div></header>' +
  '<h1 style="color: #724ab3; background-color: #f5ebff">Original HTML snapshot</h1><script>bad()</script>';

let modeRequest;
let termEditFixture = {...libraryState.cards[0], known:true, relations:[]};
let pendingTermEdit;
let pendingQuestionEdit;
const pediaBrowseRequests = [];
let scopedPedia = libraryState.pedia_identity;
function scopedEntries(identity) {
  return identity===libraryState.pedia_identity
    ? {terms:libraryState.cards,questions:libraryState.questions,frontiers:libraryState.frontiers}
    : libraryState.other_pedia_entries[identity];
}
let pediaActivationRequests = 0;
const composerDrafts = new Map();
const server = net.createServer(socket => socket.on('data', chunk => {
  for (const line of chunk.toString().trim().split('\n')) {
    if (line.includes('"action":"send"') && JSON.parse(line).text === 'Typography smoke') typographySent = true;
    if(line.includes('"action":"save_composer_draft"')){
      const {workspace,task_id,text,files,colors}=JSON.parse(line);
      composerDrafts.set(JSON.stringify([workspace,task_id]),{text,files,colors});
    }
    if(line.includes('"action":"load_composer_draft"')){
      const {workspace,task_id,id}=JSON.parse(line);
      const draft=composerDrafts.get(JSON.stringify([workspace,task_id])) ?? {text:'',files:[]};
      socket.write(JSON.stringify({kind:'composer_draft',data:{workspace,task_id,id,...draft}})+'\n');
    }
    if(line.includes('"action":"send"') && JSON.parse(line).text.includes('](#horizon-card/term/related-term/local)')){
      socket.write(JSON.stringify({kind:'notice',data:'Card-only command received'})+'\n');
    }
    if(line.includes('"action":"report_versions"')){
      socket.write(JSON.stringify({kind:'report_versions',data:[{report_id:'old-report',version:2,title:'Earlier bulletin',task_id:'earlier-task'}]})+'\n');
    }
    if(line.includes('"action":"source_open"')){
      if(JSON.parse(line).source_id==='s-legacy'){
        socket.write(JSON.stringify({kind:'material_package',data:{material_id:'legacy-package',
          title:'Legacy archive package',source:{label:'Original',source_id:'s-legacy'},
          snapshot:{snapshot_id:'old',content_hash:'legacy',extraction_version:'1'},
          original_text:'Persisted package text',summary:null,version:1}})+'\n');
        continue;
      }
      const doc=libraryState.archive_sources.find(row=>row.source_id===JSON.parse(line).source_id);
      if(doc?.sha256){
        const original=doc.source_id==='d-pdf'?blankPdf():Buffer.from(webOriginal).toString('base64');
        if(doc.source_id==='d-pdf')socket.write(JSON.stringify({kind:'private_pdf',data:{id:doc.source_id,data:original}})+'\n');
        socket.write(JSON.stringify({kind:'archive_document',data:{document:doc,available:true,original}})+'\n');
      }
    }
    if(line.includes('"action":"pedia_link_open"')){
      const {owner,kind,id,request}=JSON.parse(line);
      const {terms,questions,frontiers}=scopedEntries(owner);
      const entry={term:terms[0],question:questions[0],frontier:frontiers[0]}[kind];
      socket.write(JSON.stringify({kind:'pedia_link',data:{owner,kind,id,request,entry,terms,progress:[]}})+'\n');
    }
    if(process.env.HORIZON_SMOKE_PEDIA_SCOPE_ONLY && line.includes('"action":"pedia_browse"')){
      const {identity}=JSON.parse(line);
      pediaBrowseRequests.push(identity);
      scopedPedia=identity;
      const owned=scopedEntries(identity);
      const other=Object.fromEntries(libraryState.pedias.filter(pedia=>pedia.identity!==identity)
        .map(pedia=>[pedia.identity,scopedEntries(pedia.identity)]));
      socket.write(JSON.stringify({kind:'storage_locations',data:{changed:'pedia',pedia:{path:'isolated'}}})+'\n');
      socket.write(JSON.stringify({kind:'state',data:{...libraryState,pedia_identity:identity,
        cards:owned.terms,questions:owned.questions,frontiers:owned.frontiers,other_pedia_entries:other}})+'\n');
    }
    if(line.includes('"action":"pedia_set_active"'))pediaActivationRequests++;
    if (line.includes('"action":"set_precision"')) modeRequest=JSON.parse(line);
    if (line.includes('"action":"retriever_sources"') || line.includes('"action":"retriever_toggle"')) {
      const cmd = JSON.parse(line);
      socket.write(JSON.stringify({kind:'retriever_sources',data:{added:[],cards:[
        {id:'public',name:'Public source',description:'Open catalog',key_label:null,configuration:'public',
          enabled:cmd.enabled ?? true,connected:true,connection:'连接成功'},
        ...(schedulePanelOnly ? [{id:'missing',name:'Missing source',description:'Requires configuration',key_label:'API Key',configuration:'missing',enabled:false,connected:false,connection:'尚未连接'}] : [])
      ]}})+'\n');
    }
    if(line.includes('"action":"archive_report_open"')&&JSON.parse(line).report_id==='r-html'){
      socket.write(JSON.stringify({kind:'archive_report',data:{report:libraryState.archive_reports[0],html:reportHtml}})+'\n');
    }
    if(line.includes('"action":"schedule_command"')){
      const cmd=JSON.parse(line);
      if (schedulePanelOnly && cmd.command.title === "Rejected timer") {
        socket.write(JSON.stringify({kind:'command_error',data:{operation_id:cmd.operation_id,code:'version_conflict',message:'Schedule changed'}})+'\n');
      } else if (schedulePanelOnly) {
        const fields = cmd.command;
        const previous = libraryState.schedules.find(schedule => schedule.schedule_id === fields.schedule_id);
        const schedule = {...previous, ...fields,
          schedule_id:previous?.schedule_id ?? 'new', version:(previous?.version ?? 0) + 1,
          status:fields.action === 'pause' ? 'paused' : fields.action === 'resume' ? 'active' : previous?.status ?? 'active'};
        libraryState.schedules = [...libraryState.schedules.filter(row => row !== previous), schedule];
        socket.write(JSON.stringify({kind:'schedule_saved',data:{operation_id:cmd.operation_id}})+'\n');
        socket.write(JSON.stringify({kind:'state',data:libraryState})+'\n');
      } else {
        socket.write(JSON.stringify({kind:'command_error',data:{operation_id:cmd.operation_id,code:'version_conflict',message:'Schedule changed'}})+'\n');
      }
    }
    if(line.includes('"action":"voyager_create"'))unexpectedDraftPlans++;
    if(line.includes('"action":"frontier_tracking"')){
      socket.write(JSON.stringify({kind:'frontier_tracking',data:{frontier_id:JSON.parse(line).frontier_id,
        progress:frontierPanelOnly ? frontierProgress : []}})+'\n');
    }
    if(line.includes('"action":"frontier_open"')){
      socket.write(JSON.stringify({kind:'frontier_view',data:{...libraryState.frontiers[0],
        operation_id:'seed',read_operation_id:JSON.parse(line).operation_id,
        description:'Board notes',relations:[]}})+'\n');
    }
    if (frontierPanelOnly && /"action":"progress_(create|update|confirm)"/.test(line)) {
      const command = JSON.parse(line);
      const emit = (kind,data) => socket.write(JSON.stringify({kind,data})+'\n');
      if (command.action !== 'progress_confirm') {
        if (command.content === 'Conflict draft') {
          emit('command_error',{operation_id:command.operation_id,code:'version_conflict',message:'Progress changed'});
          continue;
        }
        frontierRequest = command;
        frontierReview = {entity:'progress',operation_id:command.operation_id,status:'pending',expires_at:Date.now()/1000+60,
          changes:[[command.action==='progress_create'?'create':'update',command]]};
      } else {
        frontierReview = {...frontierReview,status:command.choice==='confirm'?'confirmed':'rejected'};
      }
      emit('frontier_confirmation',frontierReview);
      if (frontierReview.status === 'confirmed') {
        const previous = frontierProgress.find(row => row.progress_id === frontierRequest.progress_id);
        const saved = {...frontierRequest, version:(previous?.version??0)+1, progress_id:previous?.progress_id??'new-progress'};
        if (previous) Object.assign(previous,saved);
        else frontierProgress.push(saved);
        emit('frontier_tracking',{frontier_id:'following',progress:frontierProgress});
      }
      emit('state',{...libraryState,gui_term_confirmations:[frontierReview]});
    }
    if(process.env.HORIZON_SMOKE_TERM_ONLY && (line.includes('"action":"card_update"') || line.includes('"action":"card_confirm"'))){
      const command=JSON.parse(line);
      if(command.action==='card_update'){
        if("sources" in command)throw Error('Term save sent retired sources');
        if(command.expected_version!==termEditFixture.version)throw Error('Term save did not send the committed version');
        pendingTermEdit=command;
        const review={operation_id:command.operation_id,status:'pending',
          expires_at:Date.now()/1000+60,changes:[['update',command]]};
        socket.write(JSON.stringify({kind:'term_confirmation',data:review})+'\n');
        socket.write(JSON.stringify({kind:'state',data:{...libraryState,gui_term_confirmations:[review]}})+'\n');
      }else{
        termEditFixture={...termEditFixture,...pendingTermEdit,version:termEditFixture.version+1};
        libraryState.cards[0]=termEditFixture;
        socket.write(JSON.stringify({kind:'state',data:libraryState})+'\n');
      }
      continue;
    }
    if(line.includes('"action":"card_create"') || line.includes('"action":"card_confirm"')){
      const command=JSON.parse(line);
      const review={operation_id:command.operation_id,status:command.action==='card_create'?'pending':'confirmed',
        expires_at:Date.now()/1000+60,changes:[['create',{title:'Interaction test'}]],summaries:['Interaction test']};
      socket.write(JSON.stringify({kind:'state',data:{...libraryState,gui_term_confirmations:[review]}})+'\n');
    }
    if (!line.includes('"action":"question_open"') && !line.includes('"action":"card_open"')) continue;
    const command = JSON.parse(line);
    const view = command.action === 'question_open'
      ? {kind:'question_view',data:libraryState.questions.find(row=>row.question_id===command.question_id)}
      : {kind:'card_view',data:{
        ...(process.env.HORIZON_SMOKE_TERM_ONLY?termEditFixture:
          process.env.HORIZON_SMOKE_PEDIA_SCOPE_ONLY?scopedEntries(scopedPedia).terms.find(term=>term.card_id===command.card_id):libraryState.cards[0]),
        questionable:true,sources:[{title:'Retired source fixture'}],relations:termEditFixture.relations,known:true,read_operation_id:command.operation_id,
      }};
    socket.write(JSON.stringify(view)+'\n');
  }
  if(process.env.HORIZON_SMOKE_QUESTION_ONLY) {
    const questionLine = chunk.toString().split('\n')
      .find(line => line.includes('"action":"question_update"') || line.includes('"action":"question_confirm"'));
    if(questionLine) {
      const command=JSON.parse(questionLine);
      if(command.action==='question_update') {
        if(command.expected_version!==1 || command.term_ids.join()!=='related-term,replacement' ||
            command.answer?.includes('[[term:') || command.question.includes('[[term:'))
          throw Error('Question update did not submit clean text, references and version');
        pendingQuestionEdit=command;
        const review={entity:'question',operation_id:command.operation_id,status:'pending',
          expires_at:Date.now()/1000+60,changes:[['update',command]]};
        socket.write(JSON.stringify({kind:'question_confirmation',data:review})+'\n');
        socket.write(JSON.stringify({kind:'state',data:{...libraryState,gui_term_confirmations:[review]}})+'\n');
      }else{
        const item=libraryState.questions[0];
        const {question:prompt,answer,term_ids,certainty,tracked}=pendingQuestionEdit;
        Object.assign(item,{prompt,answer:answer??"Explains Legacy term and Related term.",term_ids,certainty,tracked,version:2});
        socket.write(JSON.stringify({kind:'question_confirmation',data:{operation_id:command.operation_id,status:'confirmed'}})+'\n');
        socket.write(JSON.stringify({kind:'question_view',data:item})+'\n');
        socket.write(JSON.stringify({kind:'state',data:libraryState})+'\n');
      }
      return;
    }
  }
  const questionLine = chunk.toString().split('\n')
    .find(line => line.includes('"action":"question_create"') || line.includes('"action":"question_confirm"'));
  if (questionLine) {
    const command = JSON.parse(questionLine);
    const confirm = command.action === 'question_confirm';
    if (confirm && command.choice !== 'confirm') return;
    const review = {entity:'question', operation_id:command.operation_id,
      status:confirm ? 'confirmed' : 'pending', expires_at:Date.now()/1000+60,
      changes:[['create',{prompt:command.prompt, answer:command.answer}]]};
    socket.write(JSON.stringify({kind:'question_confirmation',data:review}) + '\n');
    socket.write(JSON.stringify({kind:'state',data:{...libraryState,gui_term_confirmations:[review]}}) + '\n');
    return;
  }
  if (chunk.toString().includes('"action":"report_open"')) {
    socket.write(JSON.stringify({kind:'report_view',data:{
      task_id:'earlier-task', report_id:'old-report', version:2, title:'Earlier bulletin',
      claims:[{kind:'known',text:'Report body',citations:[]}],
    }}) + '\n');
  }
  if (chunk.toString().includes('"material_id":"pdf"')) {
    socket.write(JSON.stringify({kind:'private_pdf', data:{id:'pdf',data:blankPdf()}}) + '\n');
    socket.write(JSON.stringify({kind:'material_package',data:{
      material_id:'pdf', title:'Test PDF', source:{label:'Source',source_id:'source'},
      snapshot:{snapshot_id:'snap',content_hash:'hash',extraction_version:'1'},
      version:1, summary:null, original_text:'',
      pdf:{anchors:[{page:1,start:0,end:0}],status:'available',reason:''},
    }}) + '\n');
    return;
  }
  if (chunk.toString().includes('"action":"materials_open"')) {
    socket.write(JSON.stringify({kind:'material_package',data:{
      material_id:'material', title:'Test source', source:{label:'Source',source_id:'source'},
      snapshot:{snapshot_id:'snap',content_hash:'hash',extraction_version:'1'},
      version:1, summary:null, original_text:'Original HTML snapshot',
      web:{url:'https://example.com/',metadata:{},status:'available',anchors:[{id:'body',start:0,end:22}]},
    }}) + '\n');
  }
  if (chunk.toString().includes('"action":"ready"') || chunk.toString().includes('"action":"skills_get"')) {
    socket.write(JSON.stringify({kind:'skill_registry',data:{
      root:'fixture',registered:[{name:'update-term',description:'Update terms'}],
      available:[],conflicts:[],unavailable:[],error:'',
    }})+'\n');
  }
  if (!chunk.toString().includes('"action":"ready"')) return;
  if(process.env.HORIZON_SMOKE_WARNINGS_ONLY){
    for(const message of ['First warning','First warning','Second warning']){
      socket.write(JSON.stringify({kind:'command_error',data:{operation_id:'warning-test',code:'failed',message}})+'\n');
    }
  }
  socket.write(JSON.stringify({kind:'state',data:libraryState}) + '\n');
}));
server.listen(0, '127.0.0.1', () => {
  process.env.HORIZON_DESKTOP_PORT = String(server.address().port);
  process.env.HORIZON_DESKTOP_TOKEN = 'desktop-smoke';
  require('./dist/main.cjs');
});

app.on('browser-window-created', (_, win) => {
  win.webContents.on('console-message', details => {
    if (details.level === 'error') fs.appendFileSync(process.env.HORIZON_SMOKE_RESULT+'.log', details.message+'\n');
  });
});
app.on('browser-window-created', (_, win) => win.webContents.once('did-finish-load', async () => {
  try {
    win.webContents.setBackgroundThrottling(false);
    if (process.env.HORIZON_SMOKE_NARROW) win.setSize(920,760);
    win.focus();
    win.webContents.focus();
    win.webContents.debugger.attach();
    await win.webContents.debugger.sendCommand('Emulation.setFocusEmulationEnabled',{enabled:true});
    if (process.env.HORIZON_SMOKE_ACTION_MENUS) {
      await win.webContents.debugger.sendCommand('Emulation.setDeviceMetricsOverride', {width:720,height:760,deviceScaleFactor:1,mobile:false});
      await require('./smoke-dom.cjs').runScenario(win.webContents, async wait => {
        const check = (trigger, menu) => {
          if (getComputedStyle(trigger,'::after').content !== 'none') throw Error('Unexpected action indicator');
          trigger.click();
          const box = menu.getBoundingClientRect();
          if (box.width > 250 || box.width <= 0) throw Error('Unexpected action menu width ' + box.width);
          const first = menu.querySelector('button');
          const caption = first.textContent;
          first.textContent = 'LongActionName'.repeat(45);
          const long = menu.getBoundingClientRect();
          if (long.left < -1 || long.right > innerWidth + 1 || first.scrollWidth > first.clientWidth + 1 || first.offsetHeight <= 40)
            throw Error('Long action overflows ' + JSON.stringify(long));
          first.textContent = caption;
          return box;
        };
        const app = await wait(() => document.querySelector('.application-menu-trigger'));
        const applicationMenu = document.querySelector('#application-menu');
        check(app, applicationMenu);
        applicationMenu.querySelector('button').click();
        const about = await wait(() => document.querySelector('dialog[open]'));
        about.querySelector('[aria-label="关闭"]').click();
        document.querySelector('button[aria-label="知识库"]').click();
        const scope = await wait(() => document.querySelector('.pedia-scope-trigger'));
        scope.click();
        document.querySelector('.pedia-scope-popup button[value="local"]').click();
        await wait(() => document.querySelector('.pedia-options-popup button'));
        const trigger = document.querySelector('.pedia-options-trigger');
        const menu = document.querySelector('.pedia-options-popup');
        const box = check(trigger, menu);
        const right = trigger.getBoundingClientRect().right;
        const heading = trigger.closest('header');
        if (Math.abs(right - box.right) > 1 || Math.abs(heading.getBoundingClientRect().right - parseFloat(getComputedStyle(heading).paddingRight) - right) > 1)
          throw Error('Knowledge actions misaligned');
        if (menu.querySelectorAll('button').length !== 4) throw Error('Missing knowledge actions');
      });
      finish('Verified action menus, compact widths, long names and right alignment',0);
      return;
    }
    if (process.env.HORIZON_SMOKE_SELECTORS) {
      const configured = process.env.HORIZON_SMOKE_SELECTORS === 'configured';
      await require('./smoke-dom.cjs').runScenario(win.webContents, async wait => {
        const footer = await wait(() => document.querySelector('.compose-footer .precision-select')?.closest('.compose-footer'));
        for (const button of footer.querySelectorAll('select,.workspace-pedias-trigger')) {
          if (getComputedStyle(button).borderTopWidth !== '0px') throw Error('Composer selector border');
          const icon = getComputedStyle(button, button.matches('select') ? '::picker-icon' : '::after');
          if (icon.content === 'none' || icon.display === 'none') throw Error('Composer selector indicator');
        }
        const model = footer.querySelector('select[aria-label="选择模型"]');
        if (model) {
          if (getComputedStyle(model.options[1]).overflowWrap !== 'anywhere') throw Error('Model names must wrap');
          const list = model.cloneNode(true);
          list.multiple = true;
          footer.append(list);
          if (getComputedStyle(list.options[1]).overflowWrap === 'anywhere') throw Error('Persistent list adopted dropdown wrapping');
          list.remove();
        } else {
          const setup = [...footer.querySelectorAll('button')].find(button => button.textContent.trim() === '配置模型');
          if (!setup || setup.querySelector('.disclosure-indicator')) throw Error('Unexpected setup indicator');
          setup.click();
          await wait(() => document.querySelector('dialog[open]'));
        }
      });
      const hasModel = await win.webContents.executeJavaScript("!!document.querySelector('.compose-footer select[aria-label=选择模型]')");
      if (hasModel !== configured) throw Error('Incorrect model state');
      finish('Verified composer controls in ' + process.env.HORIZON_SMOKE_SELECTORS + ' state', 0);
      return;
    }
    if(process.env.HORIZON_SMOKE_WARNINGS_ONLY){
      await require('./smoke-dom.cjs').runScenario(win.webContents,async wait=>{
        for(const message of ['First warning','Second warning']){
          const dialog=await wait(()=>Array.from(document.querySelectorAll('dialog:modal')).find(item=>item.textContent.includes(message)));
          const confirm=Array.from(dialog.querySelectorAll('button')).find(button=>button.textContent==='确认');
          if(!confirm)throw Error('Warning confirmation missing');
          confirm.click();
        }
        await wait(()=>!document.querySelector('dialog[role=alertdialog]'));
      });
      finish('Warning dialog confirms unique errors in order',0);
      return;
    }
    if (process.env.HORIZON_SMOKE_OPTIONS_ONLY) {
      const {runScenario}=require('./smoke-dom.cjs');
      for (const width of [1280,720]) {
        await win.webContents.debugger.sendCommand('Emulation.setDeviceMetricsOverride',{width,height:800,deviceScaleFactor:1,mobile:false});
        await runScenario(win.webContents, async wait=>{
          const opener=await wait(()=>document.querySelector('button[aria-label="选项"]'));
          opener.click();
          const dialog=await wait(()=>document.querySelector('dialog[aria-label="选项"]:modal'));
          const rect=dialog.getBoundingClientRect();
          if(Math.abs(rect.width-Math.min(600,innerWidth*.7))>1 || Math.abs(rect.left+rect.width/2-innerWidth/2)>1 || Math.abs(rect.top+rect.height/2-innerHeight/2)>2)
            throw Error('Options geometry '+JSON.stringify(rect)+' at '+innerWidth+' x '+innerHeight);
          const picker=dialog.querySelector('select');
          if(dialog.querySelector('input[type=password]') || picker.options[picker.options.length-1].textContent!=='配置新服务商')throw Error('Unexpected initial provider controls');
          picker.value=picker.options[picker.options.length-1].value;
          picker.dispatchEvent(new Event('change',{bubbles:true}));
          const field=await wait(()=>dialog.querySelector('input[type=password]'));
          if(getComputedStyle(field).color!=='rgb(0, 0, 0)')throw Error('Expected black field text');
          Array.from(dialog.querySelectorAll('button')).find(b=>b.textContent==='取消编辑').click();
          await wait(()=>!field.isConnected);
          dialog.querySelector('button[aria-label="关闭"]').click();
          await wait(()=>!dialog.isConnected);
        });
      }
      return finish('PASS options geometry at 1280 and 720, add and cancel',0);
    }
    if (process.env.HORIZON_SMOKE_FLOATING_ONLY) {
      const contents = win.webContents;
      const widths = [];
      for (const [screenWidth, width, expected] of [[1600,1000,800], [3600,1000,900], [3600,700,700]]) {
        await contents.debugger.sendCommand('Emulation.setDeviceMetricsOverride', {
          width, height: 760, screenWidth, screenHeight: 1080, deviceScaleFactor: 1, mobile: false,
        });
        widths.push(await require('./smoke-dom.cjs').runScenario(contents, async (wait, expected) => {
          const menu = await wait(() => document.querySelector('#horizon-options'));
          if (!menu.matches(':popover-open')) document.querySelector('button[popoverTarget="horizon-options"]').click();
          await wait(() => Math.abs(menu.getBoundingClientRect().width - expected) <= 1);
          const {width,left,right} = menu.getBoundingClientRect();
          if (Math.abs(width - expected) > 1 || left < -1 || right > innerWidth + 1)
            throw Error('Options geometry ' + JSON.stringify({width,left,right,expected,screen:screen.width,viewport:innerWidth}));
          for (const button of menu.querySelectorAll('button')) {
            const rect = button.getBoundingClientRect();
            if (!menu.contains(document.elementFromPoint(rect.x + rect.width/2, rect.y + rect.height/2)))
              throw Error('Unreachable options action');
          }
          return width;
        }, expected));
      }
      return finish('PASS Electron options widths ' + widths.join(', '), 0);
    }

    if(process.env.HORIZON_SMOKE_QUESTION_ONLY){
      await require('./smoke-question.cjs').verifyQuestionEditor(win.webContents);
      return finish('PASS question modal, legacy references, confirmed save and reopen',0);
    }
    if (frontierPanelOnly) {
      await require('./smoke-frontier.cjs').verifyFrontier(win.webContents);
      return finish('PASS Frontier description, source readback and workspace eligibility', 0);
    }
    if(process.env.HORIZON_SMOKE_TERM_ONLY){
      await require('./smoke-term.cjs').verifyTermEditor(win.webContents);
      return finish('PASS term editor, draft dismissal, confirmed save and reopen', 0);
    }
    if (schedulePanelOnly) {
      await require('./smoke-schedules.cjs').verifySchedules(win.webContents);
      return finish('PASS shared source and schedule cards, legacy controls retired, timer create/edit/reopen and pause/resume', 0);
    }
    if (process.env.HORIZON_SMOKE_KNOWLEDGE_CARDS_ONLY) {
      win.setMinimumSize(800, 620);
      for (const [width, columns] of [[840, 2], [1050, 3], [1320, 4]]) {
        win.setContentSize(width, 760);
        await require('./smoke-knowledge-cards.cjs').verifyKnowledgeCards(win.webContents, width, columns);
      }
      return finish('PASS Knowledge card typography, focus, tracking and matching 2/3/4-column widths', 0);
    }
    if (process.env.HORIZON_SMOKE_LIBRARY_ONLY) {
      await require('./smoke-library.cjs').verifyLibrary(win.webContents);
      return finish('PASS library modal geometry, edit footer, draft dismissal and focus restoration', 0);
    }
    await win.webContents.executeJavaScript(`(async () => {
      for (let i = 0; i < 100 && !document.querySelector('.rich-composer[contenteditable=true]'); i++)
        await new Promise(resolve => setTimeout(resolve, 20));
      const editor = document.querySelector('.rich-composer');
      editor.focus();
      if (getComputedStyle(editor, '::before').content !== 'none')
        throw Error('Focused message editor still displays a placeholder');
      document.execCommand('insertText', false, 'x');
      document.execCommand('delete');
      editor.blur();
      if (!getComputedStyle(editor, '::before').content.includes(editor.dataset.placeholder))
        throw Error('Empty message editor lost its placeholder after blur');
    })()`);
    if (process.env.HORIZON_SMOKE_PANEL_ICONS_ONLY) {
      await require('./smoke-panel-icons.cjs').verifyPanelIcons(win.webContents, true);
      return finish('PASS panel icons, navigation geometry, conversation home, composer, tabs, options and segmented choices', 0);
    }
    const showWorkspace = workspace => win.webContents.send('event',{kind:'state',data:{...libraryState,workspace}});
    const render = code => win.webContents.executeJavaScript(code);
    const tick = () => render("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
    if (process.env.HORIZON_SMOKE_HOME_ONLY) {
      const titles = async (workspace, active, browsed) => {
        const local = {terms:libraryState.cards, questions:libraryState.questions, frontiers:libraryState.frontiers};
        win.webContents.send('event',{kind:'state',data:{...libraryState, workspace,
          pedia_identity:browsed, archive_identity:'archive', active_pedia_ids:active,
          other_pedia_entries:{local}, chats:[{task_id:workspace, title:workspace, messages:[]}]}});
        await tick();
        return render("Array.from(document.querySelectorAll('.home-card-add'), b => b.getAttribute('aria-label').slice(5)).sort().join('|')");
      };
      if (await titles('Inactive', [], 'local') || await render("!!document.querySelector('.home-board') || !document.querySelector('.rich-composer')"))
        throw Error('Empty workspace must show the composer without recommendations');
      for (const scope of ['local','other']){
        if(await titles('Active',['local'],scope)!=='Prompt marker|Related term|following')
          throw Error('Expected tracked recommendations independent of browsing scope');
      }
      return finish('PASS workspace-scoped tracked suggestions',0);
    }
    const awaitComposer = async () => {
      for(let i=0;i<50;i++){
        if(await render("!!document.querySelector('.rich-composer[contenteditable=true]')"))return;
        await tick();
      }
      throw Error('Composer draft was not loaded');
    };
    showWorkspace('A'); await tick(); await awaitComposer();
    await render("document.querySelector('[aria-label=添加附件]').click()");
    for(let i=0;i<50 && !(await render("!!document.querySelector('.chat-files')"));i++) await tick();
    if(!(await render("!!document.querySelector('.chat-files')")))throw Error('Test attachment missing');
    showWorkspace('B'); await tick(); await awaitComposer();
    if(await render("!!document.querySelector('.chat-files') || !!document.querySelector('.rich-composer').textContent"))throw Error('Draft attachment followed workspace switch');
    let finishPicker;
    delayPicker = done=>{finishPicker=done;};
    await render("document.querySelector('[aria-label=添加附件]').click()");
    for(let i=0;i<50 && !finishPicker;i++)await tick();
    showWorkspace('C'); await tick(); finishPicker(); delayPicker=null;
    for(let i=0;i<5;i++)await tick();
    if(await render("!!document.querySelector('.chat-files')"))throw Error('Late file picker populated another workspace');
    showWorkspace('A'); await tick(); await awaitComposer();
    if(!(await render("!!document.querySelector('.chat-files')")))throw Error('Original workspace lost its draft file');
    win.webContents.send('event',{kind:'state',data:libraryState}); await tick(); await awaitComposer();
    if (process.env.HORIZON_SMOKE_TYPOGRAPHY_ONLY) {
      const metrics = await render(`(() => {
        const send = document.querySelector('.compose-footer .send');
        const {width, height} = send.getBoundingClientRect();
        const radius = getComputedStyle(send).borderRadius;
        if (width !== height || radius !== '50%') throw Error('Send outline ' + [width,height,radius]);
        const control = document.querySelector('.compose-footer select');
        if (getComputedStyle(control).fontSize !== '16px') throw Error('Footer control font');
        const editor = document.querySelector('.rich-composer');
        editor.focus();
        document.execCommand('insertText', false, 'Typography smoke');
        return [width,height,radius];
      })()`);
      await tick();
      await render("document.querySelector('.compose-footer .send').click()");
      for (let attempt = 0; attempt < 50 && !typographySent; attempt++) await tick();
      if (!typographySent) throw Error('Send did not deliver the entered text');
      await render("document.querySelector('button[aria-label=白板]').click()");
      await tick();
      await render(`(() => {
        const style = selector => getComputedStyle(document.querySelector(selector));
        const section = style('.bulletin-panel .tracked-section h2');
        if (section.fontSize !== '18px' || section.fontWeight !== '700') throw Error('Board section typography');
        if (style('.brand .nav-label').fontSize !== '26px' || style('.module-title').fontSize !== '28px')
          throw Error('Brand or module heading typography');
      })()`);
      return finish('PASS board, brand, heading, send, controls and outline ' + metrics.join(', '), 0);
    }
    if (process.env.HORIZON_SMOKE_COMPOSER_PANEL_ONLY) {
      await win.webContents.executeJavaScript(`(async()=>{
        const wait = async find => {
          for (let attempt=0;attempt<80;attempt++) {
            const result=find();
            if (result) return result;
            await new Promise(resolve=>setTimeout(resolve,20));
          }
          throw Error('Timed out: '+find);
        };
        const editor=await wait(()=>document.querySelector('.rich-composer'));
        const panel=await wait(()=>document.querySelector('.composer-panel'));
        const question=panel.querySelector('.conversation-questions');
        const visible=element=>element?.checkVisibility();
        const questionIsRestored=()=>visible(question) &&
          question.textContent.includes('2 / 2') &&
          question.querySelector('textarea').value==='Persisted fixture draft';
        const menu=()=>panel.querySelector('[aria-label="引用候选"]');
        const command=()=>Array.from(panel.querySelectorAll('button')).find(button=>button.textContent.startsWith('/compact'));
        const fill=text=>{
          editor.focus();
          const range=document.createRange();
          range.selectNodeContents(editor);
          window.getSelection().removeAllRanges();
          window.getSelection().addRange(range);
          document.execCommand('insertText',false,text);
        };
        const escape=()=>editor.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
        const checkStyle=()=>{
          const box=editor.closest('.composer');
          if(panel.getBoundingClientRect().width!==box.getBoundingClientRect().width ||
            panel.getBoundingClientRect().bottom>box.getBoundingClientRect().top)
            throw Error('Question and completion frame must align above the composer');
          for (const key of ['borderRadius','backgroundColor','borderColor'])
            if(getComputedStyle(panel)[key]!==getComputedStyle(box)[key])throw Error('Frame styling differs: '+key);
        };
        await wait(questionIsRestored);
        checkStyle();
        fill('/cpt');
        const firstCommand=await wait(command);
        if(firstCommand.getAttribute('aria-current')!=='true' || !firstCommand.textContent.includes('压缩会话')) throw Error('Missing default command selection or description');
        if(visible(question))throw Error('Question remained visible during slash completion');
        checkStyle();
        escape();
        await wait(questionIsRestored);
        fill('/cmp');
        (await wait(command)).click();
        await wait(questionIsRestored);
        fill('Audit Library /upt');
        const updateTerm=await wait(()=>Array.from(panel.querySelectorAll('button')).find(button=>button.textContent.startsWith('/update-term')));
        updateTerm.click();
        await wait(questionIsRestored);
        if(editor.textContent!=='Audit Library /update-term ') throw Error('Selecting a maintenance command should only fill it');
        fill('@');
        const candidates=await wait(menu);
        const rows=[...candidates.querySelectorAll('button')];
        if(rows.slice(0,3).map(row=>row.firstElementChild.textContent).join('|')!=='Related term|Prompt marker|following')
          throw Error('Expected only terms, questions and frontiers, in order');
        const key=(key,options={})=>editor.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true,...options}));
        key('ArrowUp');
        const last=rows.at(-1);
        await wait(()=>last.getAttribute('aria-current')==='true');
        if(last.getBoundingClientRect().bottom>candidates.getBoundingClientRect().bottom+1 || document.activeElement!==editor)
          throw Error('Keyboard selection outside the menu viewport or composer lost focus');
        key('ArrowDown');
        await wait(()=>rows[0].getAttribute('aria-current')==='true');
        if(rows[0].getBoundingClientRect().top<candidates.getBoundingClientRect().top-1)throw Error('First candidate did not scroll into view');
        key('ArrowDown');
        await wait(()=>rows[1].getAttribute('aria-current')==='true');
        key('Enter',{isComposing:true});
        if(editor.textContent!=='@')throw Error('IME selection inserted a reference prematurely');
        key('Enter');
        await wait(()=>editor.querySelector('a')?.textContent==='Prompt marker');
        if(document.activeElement!==editor)throw Error('Keyboard completion lost editor focus');
        for (const title of ['Related term','Prompt marker','following']) {
          for(const fromHome of [false,true]){
            fill(fromHome?'before ':'before @');
            if(fromHome){
              const add=document.querySelector('[aria-label="加入会话：'+title+'"]');
              if(!add)throw Error('Missing home suggestion '+title);
              add.click();
            } else {
              (await wait(()=>[...(menu()?.querySelectorAll('button')||[])].find(b=>b.firstElementChild.textContent===title))).click();
            }
            const link=await wait(()=>editor.querySelector('a'));
            if(link.textContent!==title || Number(getComputedStyle(link).fontWeight)<600)throw Error('Incorrect link '+title);
            link.click();
            const dialog=await wait(()=>document.querySelector('dialog:modal'));
            const close=await wait(()=>dialog.querySelector('button:is([aria-label="关闭详情"],[aria-label="关闭"])'));
            close.click();
            await wait(()=>!dialog.open && document.activeElement===editor);
            await new Promise(resolve=>requestAnimationFrame(resolve));
            document.execCommand('insertText',false,'!');
            if(editor.textContent!=='before '+title+'!')throw Error('Caret not restored after '+title+': '+editor.textContent);
            document.execCommand('delete');
            key('Backspace');
            await wait(()=>editor.textContent==='before ' && !editor.querySelector('a'));
          }
        }
        const ref=id=>'[Ref '+id+'](#horizon-card/term/k'+id+'/local)';
        const ids=Array.from({length:101},(_,i)=>i);
        const setRefs=values=>fill(values.map(ref).join(' '));
        setRefs(ids);
        await new Promise(resolve=>requestAnimationFrame(resolve));
        const colors=()=>Array.from(editor.querySelectorAll('a'),a=>getComputedStyle(a).color);
        const first=colors(),fallback=getComputedStyle(editor).color;
        if(first.length!==101 || new Set(first.slice(0,100)).size!==100 || first[100]!==fallback)throw Error('Expected 100 assigned colors then the draft foreground: '+[first.length,new Set(first.slice(0,100)).size,first[100],fallback]);
        const luminance=rgb=>{
          const channels=rgb.match(/[0-9.]+/g).slice(0,3).map(value=>Number(value)/255)
            .map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4);
          return channels[0]*.2126+channels[1]*.7152+channels[2]*.0722;
        };
        const shell=editor.closest('.shell');
        for(const theme of ['light','dark']){
          document.documentElement.style.colorScheme=theme;
          shell.style.colorScheme=theme;
          let backdrop=editor;
          while(getComputedStyle(backdrop).backgroundColor==='rgba(0, 0, 0, 0)' && backdrop.parentElement)
            backdrop=backdrop.parentElement;
          const background=luminance(getComputedStyle(backdrop).backgroundColor);
          for(const color of colors().slice(0,100)){
            const foreground=luminance(color);
            if((Math.max(background,foreground)+.05)/(Math.min(background,foreground)+.05)<4.5)
              throw Error('Low '+theme+' contrast: '+color+' on '+getComputedStyle(backdrop).backgroundColor);
            const channels=color.match(/[0-9.]+/g).slice(0,3).map(Number);
            const maximum=Math.max(...channels);
            if(maximum/255<=.4 || 1-Math.min(...channels)/maximum>=.8)throw Error('Invalid HSV '+color);
          }
        }
        document.documentElement.style.removeProperty('color-scheme');
        shell.style.removeProperty('color-scheme');
        setRefs([...ids.slice(1),100,101]);
        await new Promise(resolve=>requestAnimationFrame(resolve));
        const next=colors();
        if(next[0]!==first[1] || next[99]!==fallback || next[100]!==fallback || next[101]!==first[0])
          throw Error('Releasing a color changed an existing destination or failed to reuse the color');
        fill('zzzz-unmatched');
        if(menu())throw Error('Unmatched text opened reference completion');
        const related=()=>Array.from(menu()?.querySelectorAll('button')||[]).find(button=>button.textContent.includes('Related term'));
        const compose=type=>editor.dispatchEvent(new CompositionEvent(type,{bubbles:true}));
        compose('compositionstart');
        fill('read r');
        if(menu())throw Error('Reference completion opened during text composition');
        compose('compositionend');
        (await wait(related)).click();
        if(!editor.textContent.startsWith('read '))throw Error('Implicit reference replaced preceding words');
        await wait(questionIsRestored);
        fill('@rltd');
        await wait(()=>Array.from(menu()?.querySelectorAll('button')||[]).find(button=>button.textContent.includes('Related term')));
        if(visible(question))throw Error('Question remained visible during reference completion');
        checkStyle();
        escape();
        await wait(questionIsRestored);
        fill('@rel');
        (await wait(()=>Array.from(menu()?.querySelectorAll('button')||[]).find(button=>button.textContent.includes('Related term')))).click();
        await wait(questionIsRestored);
        Array.from(question.querySelectorAll('button')).find(button=>button.textContent==='收起').click();
        const resume=()=>Array.from(panel.querySelectorAll('button')).find(button=>button.textContent==='继续回答问题' && visible(button));
        await wait(resume);
        fill('@rel');
        await wait(menu);
        if(resume())throw Error('Collapsed question control appeared behind the menu');
        escape();
        (await wait(resume)).click();
        await wait(()=>visible(panel.querySelector('.conversation-questions')) &&
          panel.querySelector('textarea').value==='Persisted fixture draft');
      })()`);
      const originalOwner=JSON.stringify([libraryState.workspace,libraryState.chats[0].task_id]);
      const secondOwner=JSON.stringify([libraryState.workspace,'color-draft-2']);
      const saved={text:'[Fixture](#horizon-card/term/fixture/local)',files:[],colors:{'term/fixture':42}};
      composerDrafts.set(secondOwner,saved);
      const original=composerDrafts.get(originalOwner);
      win.webContents.send('event',{kind:'state',data:{...libraryState,current:1,chats:[...libraryState.chats,{task_id:'color-draft-2',title:'Second draft',messages:[]}]}});
      await win.webContents.executeJavaScript(`(async()=>{
        for(let i=0;i<100;i++){
          const link=document.querySelector('.rich-composer a');
          if(link?.textContent==='Fixture' && link.style.color==='var(--reference-42)')return;
          await new Promise(resolve=>setTimeout(resolve,20));
        }
        throw Error('Saved color did not follow the conversation draft');
      })()`);
      win.webContents.send('event',{kind:'state',data:libraryState});
      await win.webContents.executeJavaScript(`(async()=>{
        for(let i=0;i<100;i++){
          if(!document.querySelector('.rich-composer a') && document.querySelector('.conversation-questions'))return;
          await new Promise(resolve=>setTimeout(resolve,20));
        }
        throw Error('Restored conversation inherited another draft color');
      })()`);
      if(JSON.stringify(composerDrafts.get(originalOwner))!==JSON.stringify(original))throw Error('Switching conversations overwrote the original draft');
      return finish('PASS shared composer panel, both completion menus and restored questions',0);
    }
    if(process.env.HORIZON_SMOKE_DRAFT_ONLY)return finish('PASS workspace attachment isolation',0);
    await require('./smoke-turn-activity.cjs').verifyTurnActivity(win, libraryState);

    const setSessions = chats => win.webContents.send('event',{kind:'state',data:{...libraryState,chats,current:0}});
    const selector = 'select[aria-label="Precision"], select[aria-label="精准度"]';
    const checkMode = async (value, transition, variant) => {
      const matches = await render(`new Promise(resolve => requestAnimationFrame(() => {
        const field = document.querySelector(${JSON.stringify(selector)});
        resolve(field?.value === ${JSON.stringify(value)} &&
          Array.from(field.options, option => option.value).join(',') === 'casual,serious,strict' &&
          (document.querySelector('.session-mark')?.dataset.transition || '') === ${JSON.stringify(transition)});
      }))`);
      if (!matches) throw Error('Unexpected precision selection or animation');
    if (variant && !await render(`getComputedStyle(document.querySelector('.session-mark .${variant}')).visibility === 'visible'`))
      throw Error('Unexpected Horizon Logo for ' + value);
    };
    const selectMode = value => render(`(() => {
      const field = document.querySelector(${JSON.stringify(selector)});
      field.value = ${JSON.stringify(value)};
      field.dispatchEvent(new Event('change', {bubbles:true}));
    })()`);
    setSessions([]);
    await checkMode('serious', '', 'mark-active');
    if (await render("document.querySelector('.welcome .session-mark')?.getBoundingClientRect().width") !== 160)
      throw Error('Welcome Logo must be 160px wide');
    await selectMode('strict');
    for (let i=0; i<50 && !modeRequest; i++) await tick();
    if (modeRequest?.precision !== 'strict' || modeRequest.task_id !== null) throw Error('Missing draft precision operation');
    const created = {...libraryState.chats[0],task_id:'created',operation_id:modeRequest.operation_id,precision:'strict'};
    setSessions([created]);
    await checkMode('strict', '', 'mark-active');
    setSessions([{...created,task_id:'other',operation_id:'different',precision:'casual'}]);
    await checkMode('casual', '', 'mark-outline');
    modeRequest = null;
    await selectMode('serious');
    for (let i=0; i<50 && !modeRequest; i++) await tick();
    if (modeRequest?.precision !== 'serious' || modeRequest.task_id !== 'other') throw Error('Missing session precision operation');
    win.webContents.send('event',{kind:'command_error',data:{operation_id:modeRequest.operation_id,code:'session_changed',message:'Session changed'}});
    await checkMode('casual', '', 'mark-outline');
    setSessions(libraryState.chats);
    await win.webContents.executeJavaScript("document.querySelector('dialog[role=alertdialog] button')?.click()");
    if (process.env.HORIZON_SMOKE_PEDIA_SCOPE_ONLY) {
      await require('./local-scopes.cjs').verifyPediaScopes(win.webContents);
      if(pediaBrowseRequests.join()!=='other,local,other,local,other,local,other')
        throw Error('Unexpected owner browsing from editor and creation actions: '+pediaBrowseRequests.join());
      if(pediaActivationRequests)throw Error('Browsing or creating entries changed workspace activation');
      win.webContents.send('event',{kind:'state',data:{...libraryState,pedias:[],pedia_identity:null,other_pedia_entries:{}}});
      await require('./local-scopes.cjs').verifyEmptyPedia(win.webContents);
      return finish('PASS Pedia search scopes, owned details and creation entry points',0);
    }
    if (process.env.HORIZON_SMOKE_TURN_ONLY) return finish('PASS turn activity', 0);
    if (process.env.HORIZON_SMOKE_TRACE_ONLY) {
      await require('./smoke-trace.cjs').verifyTrace(win, libraryState);
      return finish('Windows Electron trajectory checks passed', 0);
    }
    const expectedAppearance = process.env.HORIZON_SMOKE_INITIAL_APPEARANCE || 'system';
    if (nativeTheme.themeSource !== expectedAppearance) throw Error('Unexpected initial appearance '+nativeTheme.themeSource);
    const expectedColor = nativeTheme.shouldUseDarkColors ? '#0a0a12' : '#ffffff';
    if (win.getBackgroundColor().toLowerCase() !== expectedColor) throw Error('Unexpected native window background '+win.getBackgroundColor());
    const result = await win.webContents.executeJavaScript(`(async () => { try {
      const wait = async (get) => {
        for (let i = 0; i < 50; i++) {
          const value = get();
          if (value) return value;
          await new Promise(resolve => setTimeout(resolve, 50));
        }
        throw Error('Missing UI: ' + get);
      };
      const toggle = await wait(() => document.querySelector('button[aria-controls="workspace-navigation"]'));
      const navigation = document.getElementById('workspace-navigation');
      if (navigation.textContent.includes('RESEARCH') || document.querySelector('.compose-footer').textContent.includes('研究助手') ||
          document.querySelector('[aria-label="刷新模型列表"]')) throw Error('Obsolete conversation chrome is visible');
      async function measureHeader(opener, workspace) {
        opener.click();
        const panel = await wait(() => document.querySelector('.workzone[data-workspace="'+workspace+'"]'));
        const header = panel.querySelector('main header');
        const title = header?.querySelector('h1');
        if (!title) throw Error('Missing primary heading in '+workspace);
        const navIcon = (workspace === 'chat' ? navigation.querySelector('.new') : opener).querySelector('.panel-icon');
        if (opener.closest('aside')) {
          const headingIcon = title.querySelector('.panel-icon');
          if (!navIcon || !headingIcon || getComputedStyle(navIcon).maskImage !== getComputedStyle(headingIcon).maskImage ||
              headingIcon.getBoundingClientRect().width <= navIcon.getBoundingClientRect().width)
            throw Error('Missing shared panel icon or incorrect size in '+workspace);
        }
        const style = getComputedStyle(title);
        const bounds = header.getBoundingClientRect();
        const titleBounds = title.getBoundingClientRect();
        return [style.fontFamily, style.fontSize, style.fontWeight, bounds.height,
          bounds.top, titleBounds.top + titleBounds.height / 2].join('|');
      }
      const openPanel = label => navigation.querySelector('button[aria-label="'+label+'"]');
      if (openPanel('写作参考')) throw Error('Retired writing reference is still visible');
      const expectedHeading = await measureHeader(openPanel(navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language))?.toLowerCase().startsWith('en') ? 'Knowledge' : '知识库'), 'hpedia');
      for (const [label, workspace] of [['白板','bulletin'], ['资料库','materials'], ['信息源','retriever'],
          ['自动任务','schedules'], ['Smoke','chat'], ['对话','chat']]) {
        const opener = openPanel(label) || Array.from(document.querySelectorAll('.tabs button')).find(b=>b.textContent===label);
        const actual = await measureHeader(opener, workspace);
        if (workspace === 'retriever') {
          const toggle = await wait(()=>document.querySelector('.configuration-card [role="switch"]'));
          const card = toggle.closest('article');
          const left = card.querySelector('.configuration-details').getBoundingClientRect();
          const right = toggle.parentElement.getBoundingClientRect();
          if (Math.abs(left.width/(left.width+right.width)-0.9)>0.01 ||
              card.querySelector('details') || !card.textContent.includes('无需 API Key') ||
              card.querySelectorAll('.source-dot.active').length !== 2) throw Error('Source card layout or status');
          toggle.click();
          await wait(()=>toggle.getAttribute('aria-checked')==='false' && toggle.textContent.includes('已禁用'));
        }
        if (actual !== expectedHeading) throw Error(workspace+' heading '+actual+' differs from 百科 '+expectedHeading);
      }
      const homeCards = await wait(() => {
        const buttons = Array.from(document.querySelectorAll('.home-board-grid [data-result]'));
        return buttons.length === 3 && buttons;
      });
      const height=homeCards[0].getBoundingClientRect().height;
      for(const card of homeCards){
        const bounds=card.getBoundingClientRect();
        const add=card.parentElement.querySelector('.home-card-add');
        const plus=add.getBoundingClientRect();
        if (!add.querySelector('svg') || Math.abs(plus.width-bounds.width)>1 || getComputedStyle(card.closest('ul')).gridTemplateColumns.split(' ').length!==3)
          throw Error('Expected three home columns and a full-width SVG add button');
        if(Math.abs(bounds.height-height)>1 || plus.top<bounds.bottom-1 ||
           Math.abs(plus.left+plus.width/2-bounds.left-bounds.width/2)>1)
          throw Error('Home suggestions must be equal height with a centered add button underneath');
      }
      const homeTitles = homeCards.map(card => card.textContent);
      if (new Set(homeTitles).size !== 3) throw Error('Duplicate board preview');
      homeCards.find(card => card.querySelector('.workbench-result-title')?.textContent === 'Related term').click();
      const preview = await wait(() => document.querySelector('dialog[open]:has([name="content"]),dialog[open]:has(textarea)'));
      await wait(()=>[...preview.querySelectorAll('textarea')].some(input=>input.value.includes('Definition only')));
      preview.querySelector('button[aria-label="关闭"]').click();
      await wait(() => !preview.open);
      if (Array.from(document.querySelectorAll('.home-board-grid [data-result]'), b => b.textContent).join() !== homeTitles.join())
        throw Error('Closing preview resampled this home');
      const composer = document.querySelector('.composer');
      const message = composer.querySelector('[role=textbox]');
      if (!message) throw Error('Rich composer missing');
      const attachment = composer.querySelector('[aria-label=添加附件]');
      const precisionSelect = composer.querySelector('.precision-select');
      if (precisionSelect?.tagName !== 'SELECT' || precisionSelect.value !== 'serious' ||
          Array.from(precisionSelect.options, option => option.value).join(',') !== 'casual,serious,strict')
        throw Error('Missing initial precision selection');

      if (Math.abs(attachment.getBoundingClientRect().left - attachment.parentElement.getBoundingClientRect().left) > 1)
        throw Error('Attachment must align with the left edge of the composer footer');
      document.querySelector('button[aria-label="添加附件"]').click();
      await wait(()=>message.querySelector('a[data-file-id]'));
      message.focus();document.execCommand('selectAll');document.execCommand('delete');
      await wait(()=>!document.querySelector('.chat-files') && document.querySelector('button[aria-label="发送"]').disabled);

      message.focus();
      const addCard=document.querySelector('.home-board-grid button[aria-label="加入会话：Related term"]');
      if(!addCard) throw Error('Missing add-to-conversation control');
      addCard.click();
      await wait(()=>message.querySelector('a')?.textContent==='Related term');
      addCard.click();
      if(message.querySelectorAll('a').length!==1 || !window.getSelection().toString().includes('Related term'))
        throw Error('Duplicate card did not select the original reference');
      document.execCommand('delete');
      await wait(()=>!message.querySelector('a'));
      addCard.click();
      await wait(()=>message.querySelector('a'));
      composer.querySelector('button[aria-label="发送"]').click();
      await wait(()=>document.querySelector('dialog[role=alertdialog][open]')?.textContent.includes('Card-only command received'));
      document.querySelector('dialog[role=alertdialog] button').click();
      message.focus();
      document.execCommand('selectAll');
      document.execCommand('delete');
      const clipboard = new DataTransfer();
      clipboard.setData('text/plain','看 https://example.org/wiki/Example_(topic)。 **加粗** ');
      message.dispatchEvent(new ClipboardEvent('paste',{bubbles:true, cancelable:true, clipboardData:clipboard}));
      await wait(()=>message.querySelector('a')?.getAttribute('href')==='https://example.org/wiki/Example_(topic)' && message.querySelector('strong')?.textContent==='加粗');
      const mathPaste=new DataTransfer();
      mathPaste.setData('text/plain',' $x^2$ ');
      message.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:mathPaste}));
      await wait(()=>message.querySelector('math msup'));
      const strongNode=message.querySelector('strong').firstChild;
      window.getSelection().setBaseAndExtent(strongNode,1,strongNode,1);
      await wait(()=>!message.querySelector('strong') && message.innerText.includes('**加粗**'));
      message.blur();
      await wait(()=>message.querySelector('strong'));
      message.focus();
      document.execCommand('selectAll');
      document.execCommand('delete');
      document.execCommand('insertText',false,'https://typed.example');
      if(message.querySelector('a')) throw Error('Typed URL was linked');
      document.execCommand('selectAll');
      document.execCommand('insertText',false,'1. item');
      const key=(name,shiftKey=false)=>message.dispatchEvent(new KeyboardEvent('keydown',{key:name,bubbles:true,cancelable:true,shiftKey}));
      key('Enter');
      await wait(()=>message.textContent.endsWith('2. '));
      key('Tab');
      await wait(()=>message.textContent.endsWith('  2. '));
      key('Tab',true);
      key('Enter');
      await wait(()=>!message.textContent.includes('2. '));
      document.execCommand('selectAll');
      document.execCommand('delete');
      if (getComputedStyle(message).outlineStyle !== 'none' || getComputedStyle(composer).outlineStyle !== 'solid')
        throw Error('Message input should indicate focus only on the composer');
      const independentAction = composer.querySelector('button:enabled, select:enabled');
      independentAction.focus();
      if (getComputedStyle(composer).outlineStyle !== 'none' || getComputedStyle(independentAction).outlineStyle !== 'solid')
        throw Error('Composer action must show its own keyboard focus');
      const groupButton = navigation.querySelector('.group-row button');
      groupButton.click();
      await wait(()=>groupButton.getAttribute('aria-expanded')==='false');
      if(navigation.querySelector('.child-row'))throw Error('Collapsed workspace retained visible sessions');
      groupButton.click();
      const childRow = await wait(()=>navigation.querySelector('.child-row'));
      if(childRow.querySelector('.panel-icon') || childRow.getBoundingClientRect().left!==groupButton.parentElement.getBoundingClientRect().left)throw Error('Incorrect session row alignment');
      if(getComputedStyle(navigation.querySelector('.brand .nav-label')).fontStyle!=='italic')throw Error('Missing italic wordmark');
      navigation.querySelector('button[aria-label^="移除工作区 "]').click();
      const removal=await wait(()=>navigation.querySelector('dialog[open][aria-label="移除工作区"]'));
      removal.querySelector('button').click();
      await wait(()=>!removal.isConnected);
      const sessionSearchButton = navigation.querySelector('button[aria-label="搜索会话"]');
      sessionSearchButton.click();
      const sessionSearch = await wait(() => navigation.querySelector('input[aria-label="按会话标题搜索"]'));
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(sessionSearch,'Smoke');
      sessionSearch.dispatchEvent(new Event('input',{bubbles:true}));
      navigation.querySelector('button[aria-label="选项"]').click();
      const optionsDialog = await wait(() => document.querySelector('dialog[aria-label="选项"]:modal'));
      const appearancePicker = await wait(() => optionsDialog.querySelector('[role="radiogroup"][aria-label="外观"]'));
      await wait(() => appearancePicker.querySelector('input:checked')?.value === ${JSON.stringify(expectedAppearance)});
      const finalMode = ${JSON.stringify(process.env.HORIZON_SMOKE_FINAL_APPEARANCE || 'system')};
      for (const mode of ['light', 'dark', 'system', finalMode]) {
        appearancePicker.querySelector('input[value="'+mode+'"]').click();
        if (mode !== 'system') {
          await wait(() => matchMedia('(prefers-color-scheme: '+mode+')').matches);
          const expected = mode === 'dark' ? 'rgb(10, 10, 18)' : 'rgb(255, 255, 255)';
          const transparent = 'rgba(0, 0, 0, 0)';
          const text = mode === 'light' ? 'rgb(84, 84, 84)' : 'rgb(198, 197, 206)';
          const newChat = getComputedStyle(navigation.querySelector('button[aria-label="新会话"]'));
          if (newChat.backgroundColor !== 'rgb(38, 198, 218)' || newChat.color !== 'rgb(36, 36, 36)')
            throw Error('New chat must have a solid theme fill and contrasting label or icon');
          const background = selector => getComputedStyle(document.querySelector(selector)).backgroundColor;
          if (['.composer','.rich-composer','.compose-footer button:not(.send)'].some(selector => background(selector) !== transparent)) throw Error('Composer retained an incorrect control fill');
          if (document.querySelector('.welcome h1')?.textContent !== '从知识库中来，回知识库中去') throw Error('Missing new conversation welcome');
          if (getComputedStyle(document.querySelector('.composer [role=textbox]'),'::before').color !== text) throw Error('Incorrect placeholder color');

          if (getComputedStyle(document.body).backgroundColor !== expected) throw Error('Window and workspace appearance disagree');
        }
      }
      optionsDialog.querySelector('button[aria-label="关闭"]').click();
      await wait(() => document.activeElement === navigation.querySelector('button[aria-label="选项"]'));
      if (sessionSearch.value !== 'Smoke' || !sessionSearch.isConnected) throw Error('Appearance change lost the current search');
      sessionSearch.focus();
      sessionSearch.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
      await wait(() => document.activeElement === sessionSearchButton && !sessionSearch.isConnected);
      const optionsOpener=navigation.querySelector('button[aria-label="选项"]');
      optionsOpener.click();
      const modelDialog=await wait(()=>document.querySelector('dialog[aria-label="选项"]:modal'));
      if (modelDialog.querySelector('input[type=password]')) throw Error('Provider editor opened before selection');
      const picker = await wait(()=>modelDialog.querySelector('select'));
      const add = Array.from(picker.options).at(-1);
      if (add.textContent.trim() !== '配置新服务商') throw Error('Missing final configure-provider option');
      picker.value = add.value;
      picker.dispatchEvent(new Event('change',{bubbles:true}));
      await wait(()=>modelDialog.querySelector('input[type=password]'));
      const byText = text => Array.from(modelDialog.querySelectorAll('button')).find(button=>button.textContent.trim()===text);
      if (!byText('测试连接') || !byText('保存配置') || !modelDialog.textContent.includes('未测试')) throw Error('Incomplete provider form');
      byText('取消编辑').click();
      await wait(()=>!modelDialog.querySelector('input[type=password]'));
      modelDialog.dispatchEvent(new Event('cancel',{cancelable:true}));
      await wait(()=>!modelDialog.isConnected && document.activeElement===optionsOpener);
      navigation.querySelector('button[aria-label="自动任务"]').click();
      const createPlan = await wait(() => Array.from(document.querySelectorAll('main button')).find(b=>b.textContent==='新建自动任务'));
      const limitSummary = Array.from(document.querySelectorAll('main summary')).find(s=>s.textContent==='执行上限');
      if(limitSummary || document.querySelector('dialog[aria-label="新建自动任务"] form')) throw Error('Schedule list exposed configuration before a user choice');
      createPlan.focus();
      createPlan.click();
      const plan = await wait(()=>document.querySelector('dialog[aria-label="新建自动任务"] form'));
      if(plan.querySelectorAll('input,textarea').length!==4) throw Error('Schedule edit fields must be directly available together');
      const titleField=plan.querySelector('input');
      for(const [field,value] of [[titleField,'Preserved plan'],[plan.querySelector('textarea'),'Test task']]){
        Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field),'value').set.call(field,value);field.dispatchEvent(new Event('input',{bubbles:true}));
      }
      plan.requestSubmit();
      await wait(()=>document.querySelector('[role=alert]')?.textContent.includes('Schedule changed'));
      if(!plan.isConnected || titleField.value!=='Preserved plan' || titleField.matches(':disabled'))throw Error('Schedule conflict lost or locked draft');
      plan.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
      await wait(()=>document.activeElement===createPlan && !plan.isConnected);
      navigation.querySelector('.child-row button').click();
      const wide = navigation.getBoundingClientRect().width;
      toggle.click();
      await wait(() => navigation.getBoundingClientRect().width < wide);
      toggle.click();
      await wait(() => navigation.getBoundingClientRect().width === wide);
      const overlay = navigator.windowControlsOverlay?.getTitlebarAreaRect();
      if (navigator.userAgent.includes('Windows') && (!overlay?.height || overlay.width >= innerWidth)) {
        throw Error('The native caption does not reserve space for Windows window buttons');
      }
      if (navigation.querySelector('button[aria-label="词典"]')) throw Error('Dictionary still has separate navigation');
      navigation.querySelector('button:is([aria-label="知识库"],[aria-label="Knowledge"])').click();
      const entryType = await wait(() => document.querySelector('[role=radiogroup][aria-label="类型"]'));

      if (entryType.querySelector(':checked').value !== 'question') throw Error('Expected questions on entry');
      const switchType = type => {
        entryType.querySelector('input[value='+type+']').click();
      };
      const search = await wait(() => document.querySelector('form[aria-label="搜索导航栏"]'));
      const query = search.querySelector('input[type="search"]');
      const pediaScope = document.querySelector('.pedia-scope-trigger');
      if (pediaScope?.textContent.trim() !== '所有知识库') throw Error('Expected all Knowledge collections on entry');
      const searchFor = async value => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(query,value);
        query.dispatchEvent(new Event('input',{bubbles:true}));
        await new Promise(resolve=>setTimeout(resolve,0));
        search.requestSubmit();
        await new Promise(resolve=>setTimeout(resolve,0));
      };
      const results = () => cards()[0];
      const status=search.querySelector('.dictionary-scope'), tracking=search.querySelector('select[aria-label="追踪中"]');
      const queryBounds = query.getBoundingClientRect();
      for (const control of [query, entryType, status, tracking, search.querySelector('button[type=submit]')]) {
        if (Math.abs(control.getBoundingClientRect().height - 36) > 0.5) throw Error('Incorrect height: '+control.outerHTML);
      }
      const searchButton = search.querySelector('button[type=submit]').getBoundingClientRect();
      if (queryBounds.top === searchButton.top && Math.abs(searchButton.left - queryBounds.right - 8) > 1)
        throw Error('Search input and button require an 8px gap');
      const relatedTerm = search.querySelector('[role=combobox]');
      relatedTerm.focus();
      if (getComputedStyle(relatedTerm).outlineStyle !== 'none' || getComputedStyle(relatedTerm.parentElement).outlineStyle !== 'solid')
        throw Error('Related term focus mismatch: '+[document.activeElement?.outerHTML.slice(0,110), relatedTerm.disabled, getComputedStyle(relatedTerm).outlineStyle, getComputedStyle(relatedTerm.parentElement).outlineStyle, document.hasFocus()]);
      tracking.focus();
      if (getComputedStyle(relatedTerm.parentElement).outlineStyle !== 'none') throw Error('Stale related term focus ring');
      if(!tracking||tracking.value!=='all'||status.value!=='all') throw Error('Missing initial encyclopedia filters');
      const choose=async (select,value)=>{
        select.value=value;
        select.dispatchEvent(new Event('change',{bubbles:true}));
        await new Promise(resolve=>setTimeout(resolve,0));
      };
      const cards=()=>[...document.querySelectorAll('.hpedia-panel [data-result]')].filter(card=>card.checkVisibility());
      const verifyMark=(card,label)=>{
        if(!card||card.title!==label||card.getAttribute('aria-description')!==label) throw Error('Missing accessible state '+label);
        const validity=card.querySelector('.entry-validity')?.textContent;
        if ((validity || null) !== (label.match(/^状态：([^，]+)/)?.[1] || null)) throw Error('Missing visible validity '+label);
        const tracked=card.querySelector('.entry-tracking');
        if (Boolean(tracked)!==label.endsWith('追踪中：是') || (tracked && (!tracked.querySelector('svg') || !tracked.textContent.includes('追踪中')))) throw Error('Missing visible bookmark '+label);
      };
      verifyMark(cards()[0],'状态：有效，追踪中：否');
      verifyMark(cards()[1],'状态：有效，追踪中：是');
      verifyMark(cards()[2],'状态：存疑，追踪中：是');
      await choose(status,'questionable');
      await choose(tracking,'no');
      if(cards().length) throw Error('Filters must intersect');
      await choose(tracking,'yes');
      if(cards().length!==1||!cards()[0].textContent.includes('q3')) throw Error('Missing questionable followed question');
      switchType('frontier');
      await wait(()=>status.disabled && status.selectedOptions[0].textContent==='不适用');
      verifyMark(cards()[0],'状态：关注中，追踪中：是');
      if(cards().length!==1) throw Error('Lost tracking filter');
      await choose(tracking,'no');
      verifyMark(cards()[0],'状态：已暂停，追踪中：否');
      switchType('term');
      await wait(()=>!status.disabled && status.value==='questionable');
      if(cards().length) throw Error('Type switch lost validity filter');
      await choose(status,'valid');
      verifyMark(cards()[0],'状态：有效，追踪中：否');
      await choose(status,'all');
      await choose(tracking,'all');
      switchType('question');
      for (const value of ['Prompt marker','Answer marker']) {
        await searchFor(value);
        if (!results()?.textContent.includes('Prompt marker')) throw Error('Missing question for '+value);
      }
      results().click();
      const questionEditor=await wait(()=>document.querySelector('.hpedia-form'));
      if(!questionEditor.querySelector('textarea').value.includes('Prompt marker')) throw Error('Question card did not open its editor');
      (await wait(()=>document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])'))).click();
      switchType('term');
      await wait(()=>document.querySelector('[aria-label="知识库术语结果"]'));
      if(query.value!=='Answer marker'||results()) throw Error('Type switch lost query or mixed results');
      for (const value of ['Related term','Alternate name','Definition only']) {
        await searchFor(value);
        if(!results()?.textContent.includes('Related term')) throw Error('Missing term for '+value);
      }
      results().click();
      await wait(()=>Array.from(document.querySelectorAll('textarea')).some(field=>field.value==='Definition only'));
      document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])').click();
      await searchFor('');
      const queryBox = search.querySelector('input[type="search"]').getBoundingClientRect();
      const submitButton = search.querySelector('button[type="submit"]');
      const searchIcon = submitButton.getBoundingClientRect();
      if (searchIcon.left < queryBox.right || Math.abs(searchIcon.top - queryBox.top) > 1 ||
          !submitButton.querySelector('svg') || submitButton.textContent.trim()) {
        throw Error('Dictionary search icon must sit beside the query input: '+JSON.stringify([queryBox,searchIcon]));
      }
      const picker = search.querySelector('[role="combobox"]');
      picker.focus();
      picker.click();
      await wait(() => picker.getAttribute('aria-expanded') === 'true');
      picker.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));
      await wait(() => picker.getAttribute('aria-expanded') === 'false');
      pediaScope.click();
      (await wait(()=>document.querySelector('.pedia-scope-popup:popover-open button[value=local]'))).click();
      (await wait(() => document.querySelector('.pedia-create-trigger'))).click();
      (await wait(() => document.querySelector('.pedia-create-popup:popover-open [value=question]'))).click();
      await wait(() => document.querySelector('dialog:modal .hpedia-form'));
      document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])').click();
      await wait(() => !document.querySelector('dialog:has([aria-label="资料详情"])'));
      if (document.querySelector('.segmented-options :checked').value !== 'term') throw Error('Cancel lost source type');
      (await wait(() => document.querySelector('.pedia-create-trigger'))).click();
      (await wait(() => document.querySelector('.pedia-create-popup:popover-open [value=term]'))).click();
      const termField = await wait(() => Array.from(document.querySelectorAll('form label'))
        .find(label => label.textContent.trim() === '释义')?.querySelector('textarea'));
      const singleLineHeight = termField.getBoundingClientRect().height;
      termField.value = Array(10).fill('A long definition').join(String.fromCharCode(10));
      const lineHeight = Number.parseFloat(getComputedStyle(termField).lineHeight);
      if (!Number.isFinite(lineHeight) || Math.abs(termField.getBoundingClientRect().height - singleLineHeight - lineHeight * 5) > 1 ||
          termField.scrollHeight <= termField.clientHeight) {
        throw Error('Term definition did not grow to six visible lines and scroll');
      }
      const buttonByText = (root, text) => Array.from(root.querySelectorAll('button'))
        .find(button => button.textContent.trim() === text);
      const clickNamed = name => (document.querySelector('button[aria-label="' + name + '"]') || document.querySelector('dialog:modal button[aria-label=关闭]')).click();
      const press = (element, key) => element.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles:true}));
      const setField = (field, value) => {
        const proto = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype :
          field instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, 'value').set.call(field, value);
        field.dispatchEvent(new Event(field instanceof HTMLSelectElement ? 'change' : 'input', {bubbles:true}));
      };
      const termFormTitle = Array.from(termField.form.querySelectorAll('label'))
        .find(label => label.textContent.trim() === '标题').querySelector('input');
      setField(termFormTitle, 'Interaction test');
      setField(termField, 'A definition');
      const termForm = termField.form;
      termForm.querySelector('[aria-label="新增别名"]').click();
      const alias = await wait(()=>termForm.querySelector('input[aria-label="编辑别名"]'));
      setField(alias,'Term alias');
      alias.blur();
      (await wait(()=>termForm.querySelector('[aria-label="删除别名 Term alias"]'))).click();
      const relation = termForm.querySelector('[role=combobox]');
      relation.focus();
      (await wait(()=>termForm.querySelector('[role=option]'))).click();
      (await wait(()=>termForm.querySelector('.term-chip.chosen'))).click();
      termForm.requestSubmit();
      const termReview=await wait(()=>document.querySelector('article[aria-label="术语变更确认"]'));
      if(!termReview.textContent.includes('Interaction test'))throw Error('Missing term draft confirmation');
      buttonByText(termReview,'确认').click();
      await wait(()=>!termReview.querySelector('button:not(:disabled)'));
      navigation.querySelector('button[aria-label="资料库"]').click();
      await wait(() => !termForm.isConnected && !document.querySelector('main > [inert]'));

      const library=document.querySelector('section[aria-label="资料库"]');
      const type=library.querySelector('select[aria-label="资料类型"]');
      const libraryQuery=library.querySelector('input[type="search"]');
      const libraryCards=()=>Array.from(library.querySelectorAll('button[data-result]'));
      if(type!==null||!['HTML document','Test PDF','Review'].every(text=>libraryCards().some(card=>card.textContent.includes(text)))||library.textContent.includes('Legacy URL'))throw Error('Mixed Library results incorrect');
      setField(libraryQuery,'shared title');
      await wait(()=>libraryCards().length===2);
      setField(libraryQuery,'Review');
      await wait(()=>libraryCards().length===1);
      libraryCards()[0].click();
      const reportDetail = await wait(() => document.querySelector('[aria-label="报道条目"]'));
      if (!reportDetail.textContent.includes('原文件') || reportDetail.querySelector('article,details'))
        throw Error('Report detail must show the file without embedding the report or metadata');
      document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])').click();
      setField(libraryQuery,'unmatched');
      await wait(()=>library.querySelector('[role="status"]')?.textContent.includes('没有匹配'));
      setField(libraryQuery,'shared title');
      setField(libraryQuery,'HTML document');
      const material=await wait(()=>libraryCards().length===1&&libraryCards()[0]);
      const main = document.querySelector('main');
      const full = main.getBoundingClientRect().width;
      material.click();
      const detail = await wait(() => document.querySelector('dialog:has([aria-label="资料详情"])'));
      await wait(() => detail.textContent.includes('Original HTML snapshot'));
      if (main.getBoundingClientRect().width !== full || !main.contains(material)) throw Error('Library detail changed the content panel width');
      const bounds = detail.getBoundingClientRect();
      const panel = main.getBoundingClientRect();
      if (Math.abs(bounds.left - (innerWidth - bounds.width) / 2) > 2 || bounds.height > innerHeight * .8) throw Error('Library detail must be centered and fit within 80% of the viewport');
      const originalHeading = [...detail.querySelectorAll('h1')].find(item => item.textContent === 'Original HTML snapshot');
      if (getComputedStyle(originalHeading).color !== 'rgb(114, 74, 179)' ||
          getComputedStyle(originalHeading).backgroundColor !== 'rgb(245, 235, 255)')
        throw Error('Stored HTML lost its original text or background color');
      const second=Array.from(detail.querySelectorAll('p')).find(p=>p.textContent==='Second');
      if(getComputedStyle(second).color!=='rgb(25, 113, 66)')throw Error('Child and sibling selector colors lost');
      const masthead = detail.querySelector('[aria-label="文档原文"] header');
      const darkOriginal = matchMedia('(prefers-color-scheme: dark)').matches;
      if (getComputedStyle(masthead.firstElementChild).color !== (darkOriginal ? 'rgb(240, 163, 94)' : 'rgb(180, 83, 9)') ||
          getComputedStyle(masthead).borderTopColor !== (darkOriginal ? 'rgb(127, 196, 212)' : 'rgb(15, 76, 92)'))
        throw Error('Original Writer colors must follow its own preferred-color-scheme rules');
      if(detail.querySelector('script'))throw Error('Stored HTML script isolation failed');
      detail.querySelector('[aria-label="关闭"]').click();
      for (const dismiss of [
        editor => editor.querySelector('[aria-label="关闭"]').click(),
        editor => press(editor.querySelector('input'), 'Escape'),
        editor => editor.click(),
      ]) {
        await wait(()=>!document.querySelector('dialog:modal'));
        material.click();
        const editor = await wait(() => document.querySelector('dialog[aria-label="编辑资料"][open]'));
        const title = editor.querySelector('input[name="title"]');
        if (title.value !== 'Shared title') throw Error('Library editor did not load the saved title');
        const save = buttonByText(editor, '保存修改').getBoundingClientRect();
        if (Math.abs(save.width - editor.querySelector('input').getBoundingClientRect().width) > 2)
          throw Error('Library save button does not span the form');
        setField(title, 'Discarded library draft');
        dismiss(editor);
        await wait(() => !editor.isConnected);
      }
      await wait(() => main.getBoundingClientRect().width === full);

      setField(libraryQuery,'Test PDF');
      const pdf=await wait(()=>libraryCards().find(button=>button.textContent.includes('Test PDF')));
      pdf.focus();
      pdf.click();
      await wait(() => document.querySelector('[aria-label="资料详情"] canvas')?.height === 300);
      document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])').focus();
      document.querySelector('dialog:modal button:is([aria-label="关闭详情"],[aria-label="关闭"])').click();
      await wait(() => !document.querySelector('dialog:has([aria-label="资料详情"])'));
      if (document.activeElement !== pdf) throw Error('Closing the PDF should restore focus to its launcher');
      navigation.querySelector('button:is([aria-label="知识库"],[aria-label="Knowledge"])').click();
      (await wait(() => document.querySelector('.pedia-create-trigger'))).click();
      (await wait(() => document.querySelector('.pedia-create-popup:popover-open [value=question]'))).click();
      const question = await wait(() => document.querySelector('dialog:modal .hpedia-form')?.closest('form'));
      const termPicker = question.querySelector('[role=combobox]');
      const fields = question.querySelectorAll('textarea');
      setField(fields[0], 'Library smoke question');
      setField(fields[1], 'Library smoke answer');
      termPicker.focus();
      (await wait(()=>question.querySelector('[role=option]'))).click();
      await wait(()=>question.querySelector('.term-chip.chosen'));
      question.requestSubmit();
      const review = await wait(() => main.querySelector('[aria-label="知识库问题变更确认"]'));
      if (!review.textContent.includes('Library smoke answer')) throw Error('Question review payload did not reach the confirmation card');
      Array.from(review.querySelectorAll('button')).find(button => button.textContent === '确认').click();
      await wait(() => review.textContent.includes('已确认') && !review.querySelector('button'));
      navigation.querySelector('button[aria-label="白板"]').click();
      await wait(() => main.innerText.includes('前沿'));
      (await wait(() => navigation.querySelector('.child-row button'))).click();
      for (const label of ['对话']) {
        (await wait(()=>Array.from(main.querySelectorAll('.tabs button')).find(b=>b.textContent===label))).click();
        await wait(()=>document.querySelector('.workzone').dataset.workspace===(label==='对话'?'chat':'trace'));
        if (['历史报道','写作偏好','保存评分'].some(text=>main.textContent.includes(text)))
          throw Error('Retired report controls visible in '+label);
      }
      navigation.querySelector('button[aria-label="资料库"]').click();
      const historical = await wait(()=>Array.from(main.querySelectorAll('button')).find(b=>b.textContent.includes('Earlier bulletin')));
      historical.click();
      const savedVersion = await wait(()=>document.querySelector('[aria-label="报道正文"]'));
      if(!savedVersion.textContent.includes('v2') || !savedVersion.textContent.includes('Report body') || savedVersion.querySelector('form'))
        throw Error('Saved version unavailable or writable from Library');
      return 'Desktop smoke passed: appearance choices, native background and workspace palette, dictionary input sizing, inline alias editing, related Terms, modal cancellation, Library navigation, question review, caption overlay, HTML snapshot, PDF rendering, read-only historical report versions, panel resize and close'; } catch(error) {console.error(String(error)); throw error;}
    })()`);
    const renderer = script => win.webContents.executeJavaScript(script);
    await renderer("document.querySelector('button[aria-label=白板]').click()");
    const boardSections=()=>renderer("Array.from(document.querySelectorAll('.tracked-section h2'),h=>h.textContent).join(',')");
    if(await boardSections()!=='前沿,问答,术语')throw Error('Missing tracked groups');
    if(await renderer("!!document.querySelector('.bulletin-panel [role=search]')"))throw Error('Board exposes search');
    for (const kind of ['term', 'question', 'frontier']) {
      const title={term:'术语',question:'问答',frontier:'前沿'}[kind];
      await renderer(`document.querySelector('.bulletin-panel [aria-label="${title}结果"] [data-result]').click()`);
      const marker={term:'Related term',question:'Prompt marker',frontier:'following'}[kind];
      await renderer(`(async()=>{
        for(let n=0;n<100;n++){
          const body=document.querySelector('dialog:modal');
          if(body && (body.textContent.includes(${JSON.stringify(marker)}) ||
              [...body.querySelectorAll('input,textarea')].some(el=>el.value===${JSON.stringify(marker)})))return;
          await new Promise(r=>setTimeout(r,25));
        }
        throw Error('Missing original board detail '+${JSON.stringify(kind)});
      })()`);
      await renderer("document.querySelector('dialog:modal button:is([aria-label=关闭详情],[aria-label=关闭])').click()");
    }
    await renderer("document.querySelector('.bulletin-panel [data-result]').click()");
    await renderer(`(()=>{if([...document.querySelectorAll('.detail-body button')].some(b=>b.textContent.includes('在会话中检索')))throw Error('Retired Frontier retrieval action exposed');})()`);
    await renderer(`(()=>{if(document.querySelector('main')?.textContent.includes('最近 50 条检索记录'))throw Error('Retired history visible');})()`);
    if(unexpectedDraftPlans)throw Error('Opening a board entry started a retrieval plan');
    await renderer("document.querySelector('button[aria-label=白板]').click()");
    await renderer("document.querySelector('button:is([aria-label=知识库],[aria-label=Knowledge])').click()");
    await renderer("document.querySelector('button[aria-label=白板]').click()");
    if(await boardSections()!=='前沿,问答,术语')throw Error('Board sections lost after navigation');
    const mouseClick = async selector => {
      const bounds = await win.webContents.executeJavaScript(`(() => {
        const element = document.querySelector(${JSON.stringify(selector)});
        if (!element) throw new Error('Missing mouse target: ' + ${JSON.stringify(selector)});
        element.scrollIntoView({block:'nearest'});
        const bounds = element.getBoundingClientRect();
        return {x: Math.round(bounds.left + bounds.width / 2), y: Math.round(bounds.top + bounds.height / 2)};
      })()`);
      win.webContents.sendInputEvent({type:'mouseMove', ...bounds});
      win.webContents.sendInputEvent({type:'mouseDown', button:'left', clickCount:1, ...bounds});
      win.webContents.sendInputEvent({type:'mouseUp', button:'left', clickCount:1, ...bounds});
      await new Promise(resolve => setTimeout(resolve, 80));
    };
    win.show();
    win.focus();
    win.webContents.focus();

    win.webContents.debugger.detach();
    await mouseClick('#workspace-navigation button:is([aria-label="知识库"],[aria-label="Knowledge"])');
    await mouseClick('.pedia-create-trigger');
    await mouseClick('.pedia-create-popup:popover-open [value=question]');
    const termPicker = 'dialog:modal .term-picker [role=combobox]';
    await mouseClick(termPicker);
    if (!await renderer("document.querySelector('dialog:modal [role=combobox]').getAttribute('aria-expanded') === 'true'"))
      throw Error('Mouse did not open the question reference picker');
    win.webContents.sendInputEvent({type:'keyDown', keyCode:'Escape'});
    win.webContents.sendInputEvent({type:'keyUp', keyCode:'Escape'});
    await new Promise(resolve=>setTimeout(resolve,80));
    if (!await renderer("document.querySelector('dialog:modal [role=combobox]').getAttribute('aria-expanded') === 'false'"))
      throw Error('Escape did not dismiss the reference picker');
    await mouseClick('dialog:modal button[aria-label=关闭]');
    if (process.env.HORIZON_SMOKE_SCREENSHOT) {
      fs.writeFileSync(process.env.HORIZON_SMOKE_SCREENSHOT, (await win.webContents.capturePage()).toPNG());
    }
    await require('./smoke-panel-icons.cjs').verifyPanelIcons(win.webContents);
    await require('./smoke-trace.cjs').verifyTrace(win, libraryState);
    finish(result + '; visible navigation and heading artwork in light and dark themes; Library keyword search, same-title originals, empty results, all board detail links, Frontier tracking without a retrieval action', 0);
  } catch (error) {
    finish(error.stack || String(error), 1);
  }
}));
