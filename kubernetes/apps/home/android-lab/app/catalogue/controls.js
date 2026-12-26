if(location.protocol==='https:'){
 $('lab').hidden=false;
 document.querySelector('thead th:last-child').textContent='Play Lab';
 const byId=new Map(all.map(r=>[r.id,r]));
 const selected=new Set();
 const bar=el('div','',$('lab'),'labbar');
 const approve=el('button','Approve selected',bar),install=el('button','Install selected',bar,'primary');
 const clear=el('button','Clear',bar),pause=el('button','Pause queue',bar);
 const archive=el('button','History',bar),out=el('button','Sign out',bar);
 const health=el('small','',$('lab'));
 const market=el('button','Market review',bar);
 const info=el('dialog','',$('lab'));
 const heading=el('h2','',info),contents=el('div','',info);
 el('button','Close',info).onclick=()=>info.close();
 function popup(title){heading.textContent=title;contents.replaceChildren();info.showModal()}
 function selection(){
  const items=[...selected].map(id=>byId.get(id));
  approve.disabled=!items.length||items.some(x=>x.approved);
  install.disabled=!items.length||items.some(x=>!x.approved);
  clear.textContent='Clear ('+items.length+'/5)';
  clear.disabled=!items.length;
 }
 function batch(action){
  const items=[...selected].map(id=>byId.get(id));
  ask(action,{title:items.length+' selected apps',id:items.map(x=>x.id).join(','),publisher:''},items);
 }
 approve.onclick=()=>batch('approve');
 install.onclick=()=>batch('install');
 clear.onclick=()=>{selected.clear();selection();render()};
 out.onclick=async()=>{try{await api('logout');location.replace('/login')}catch(e){$('feedback').textContent=e.message}};
 archive.onclick=async()=>{
  try{
   const jobs=await api('jobs');
   popup('All install requests');
   if(!jobs.length)el('p','No requests yet.',contents);
   for(const [n,id,status,stamp] of jobs)el('p','#'+n+' · '+id+' · '+status+' · '+stamp+' UTC',contents);
  }catch(e){$('feedback').textContent=e.message}
 };
 selection();
 const messages={
  approve:['Approve','Allow scans of this package and future versions. This does not install the app.'],
  install:['Queue install','Google Play will associate this install with the signed-in test account. The worker checks the title and publisher, then scans the installed version. Leave the emulator idle during installation.'],
  revoke:['Revoke approval','Stop future scans. This keeps the installed app and previous evidence.'],
  cancel:['Cancel request','Remove this waiting request from the queue. Approval stays in place.']
 };
 let last='',busy=false,revision;
 async function api(action,id){
  const headers={'X-Play-Lab':'dashboard','Content-Type':'application/json'};
  const response=await fetch('/api/lab',{headers,...(action?{method:'POST',body:JSON.stringify({action,id})}:{})});
  if(response.status===403)throw Error('Session expired. Reload this page to sign in again.');
  const value=await response.json();
  if(!response.ok)throw Error(value.error||'Check the queue and try again.');
  return value;
 }
 function ask(action,r,items=[]){
  const [label,message]=messages[action];
  $('operation').textContent=label+'?';
  $('appName').textContent=r.title;
  $('publisher').textContent=r.publisher;
  $('packageId').textContent=r.id;
  if(items.length){
   $('packageId').replaceChildren();
   for(const a of items)el('p',a.title+' · '+a.publisher+' · '+a.id,$('packageId'));
  }
  $('explain').textContent=message;
  $('commit').textContent=label;
  $('dismiss').onclick=()=>$('confirmLab').close();
  $('commit').onclick=async()=>{
   if(busy)return;
   busy=true;
   $('commit').disabled=true;
   try{
    await api(action,r.id);
    selected.clear();selection();last='';
    $('feedback').textContent=r.title+' · '+({approve:'Approved for scanning',install:'Install queued',revoke:'Approval removed',cancel:'Request cancelled'})[action];
   }catch(e){$('feedback').textContent=e.message;$('jobList').close()}
   finally{
    $('commit').disabled=false;
    $('confirmLab').close();
    busy=false;
    await update();
   }
  };
  $('confirmLab').showModal();
  $('dismiss').focus();
 }
 function display(s){
  market.onclick=()=>{
   popup('US chart review');
   if(!s.market?.captured){el('p','Waiting for the first weekly snapshot.',contents);return}
   el('small','Staged '+s.market.captured+' · Approval list unchanged',contents);
   for(const [key,ids] of Object.entries(s.market.changes)){
    el('p',key+' · '+ids.length+' new packages'+(ids.length>=40?' · Large change':''),contents);
    for(const id of ids)el('small',id,contents);
   }
   el('p','US store versions · Up to 30 approved packages',contents);
   for(const [id,v] of Object.entries(s.market.versions))el('small',id+' · '+(v.version||'Unavailable'),contents);
  };
  pause.textContent=s.pause?'Resume queue':'Pause queue';
  pause.onclick=async()=>{
   try{await api(s.pause?'resume':'pause');await update()}catch(e){$('feedback').textContent=e.message}
  };
  const gib=n=>(n/1073741824).toFixed(1)+' GiB';
  health.textContent=[s.pause,Date.now()/1000-s.last_ok>1800?'Inventory overdue':'','Android '+gib(s.guest)+' free','Ceph '+gib(s.ceph)+' free',all.filter(x=>x.scan==='Incomplete').length+' incomplete',all.filter(x=>!x.checked).length+' unscanned'].filter(Boolean).join(' · ');
  const approved=new Set(s.approved),base=new Set(s.baseline);
  const installed=new Map(s.inventory.apps.map(a=>[a.id,a.status]));
  const active=new Map(s.jobs.filter(j=>['queued','running','awaiting scan'].includes(j[2])).map(j=>[j[1],j[2]]));
  for(const r of all)r.approved=approved.has(r.id);
  selection();
  $('intro').textContent=fmt(all.length)+' unique packages · '+all.filter(x=>x.checked).length+' scanned · '+approved.size+' approved for Play Lab';
  $('updated').textContent=s.inventory.checked_at?'Inventory checked '+new Date(s.inventory.checked_at).toLocaleString():'Waiting for inventory';
  $('queue').textContent='Install queue · '+active.size+' active';
  $('jobs').replaceChildren();
  if(!s.jobs.length)el('p','No install requests yet.',$('jobs'));
  for(const [num,id,status,stamp] of s.jobs){
   const r=byId.get(id)||{id,title:id,publisher:''};
   const box=el('div','',$('jobs'));
   if(status==='queued')el('button','Cancel',box,'copy').onclick=()=>ask('cancel',r);
   el('strong',r.title,box);
   el('small','#'+num+' · '+status+' · '+stamp,box);
   if(status==='review')el('small','Check Google Play in the emulator before requesting another install.',box);
  }
  controls=(r,c,copy)=>{
   c.className='labcell';
   if(!active.has(r.id)&&r.price==='Free'&&!['ready','verify_installer'].includes(installed.get(r.id))){
    const box=el('input','',c);
    box.type='checkbox';box.checked=selected.has(r.id);box.setAttribute('aria-label','Select '+r.title);
    box.onchange=()=>{
     if(box.checked&&selected.size>=5){box.checked=false;$('feedback').textContent='Select up to five apps.';return}
     if(box.checked)selected.add(r.id);else selected.delete(r.id);
     selection();
    };
   }
   const add=(action,label,cls='primary')=>{
    const b=el('button',label,c,'manage '+cls);
    b.onclick=()=>ask(action,r);
   };
   const state=active.get(r.id),device=installed.get(r.id);
   if(state==='queued')add('cancel','Cancel queued');
   else if(state)el('b',state==='running'?'Installing…':'Awaiting scan',c,'tag');
   else if(r.approved){
    if(device==='ready')el('b','Installed',c,'tag neg');
    else if(device==='verify_installer'||device==='review')el('b','Check device',c,'tag');
    else if(r.price==='Free')add('install','Install');
    else el('b','Check listing',c,'tag');
    if(!base.has(r.id))add('revoke','Revoke','copy');
   }else if(r.price==='Free')add('approve','Approve');
   else el('b',r.price==='Paid'?'Paid app':'Check listing',c,'tag');
   c.append(copy);
   if(r.checked){
    el('button','Versions',c,'copy').onclick=async()=>{
     try{
      const versions=await api('history',r.id);
      popup(r.title);
      for(const v of versions){
       const item=el('p','',contents);
       link(item,'Version '+v.version+' · Scanner '+v.revision,v.file);
       el('small',v.checked+' · '+v.result.replaceAll('_',' '),item);
      }
     }catch(e){$('feedback').textContent=e.message}
    };
   }
  };
  const scroller=document.querySelector('.scroller'),top=scroller.scrollTop,old=page;
  filter();
  if(old){page=old;render()}
  scroller.scrollTop=top;
 }
 let polling=false;
 async function update(){
  if(polling||busy)return;
  polling=true;
  try{
   const s=await api();
   if(revision!==s.revision){
    const response=await fetch('/catalogue/master.json');
    if(!response.ok)throw Error('Could not refresh scan results.');
    for(const item of (await response.json()).apps){
     const r=byId.get(item.id);
     if(r)Object.assign(r,item);
    }
    revision=s.revision;
   }
   const key=JSON.stringify(s);
   if(last!==key){display(s);last=key}
  }catch(e){$('feedback').textContent=e.message}
  finally{polling=false}
 }
 $('queue').onclick=()=>{$('jobList').showModal();update()};
 $('closeJobs').onclick=()=>$('jobList').close();
 $('refresh').onclick=()=>{last='';$('feedback').textContent='';update()};
 function toggle(on){
  onlyApproved=on;
  $('approvedOnly').classList.toggle('primary',on);
  $('approvedOnly').setAttribute('aria-pressed',on);
  filter();
 }
 $('approvedOnly').onclick=()=>toggle(!onlyApproved);
 $('reset').onclick=()=>{toggle(false);reset()};
 update();
 setInterval(()=>{if(!document.hidden&&!$('confirmLab').open)update()},10000);
}
