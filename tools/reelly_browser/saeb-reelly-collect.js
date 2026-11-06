(async () => {
  const reader=window.__saebCatalogReader;
  if(!reader?.ready())throw Error('Open an authenticated accessible project page first');
  if(window.__saebCatalogJob?.running)throw Error('A catalogue collection is already running');
  const markers=await reader.read('/api/internal/projects/markers?limit=all');
  const source=markers.data;
  if(source.next || source.results.length!==source.count)throw Error('Incomplete project index');
  const completed=new Set(window.__saebCatalogCompleted || []);
  const accessible=source.results.filter(r=>r.has_project_access===true).map(r=>r.id);
  const ids=accessible.filter(id=>!completed.has(id));
  const job=window.__saebCatalogJob={running:true,paused:false,index:source,started:new Date().toISOString(),queue:[],done:accessible.length-ids.length,failed:[],total:accessible.length,requests:0,stopped:null};
  let cursor=0, nextRequest=0;
  const delay=ms=>new Promise(r=>setTimeout(r,ms));
  const read=async path=>{
    while(job.paused || job.queue.length>20)await delay(500);
    if(job.stopped)throw Error(job.stopped);
    const due=Math.max(Date.now(),nextRequest);nextRequest=due+160;
    await delay(Math.max(0,due-Date.now()));job.requests++;
    try{return await reader.read(path);}
    catch(e){if(/access paused|not ready/.test(e.message))job.stopped=e.message;throw e;}
  };
  const paged=async path=>{
    let response=await read(path);
    if(response.status===404)return {status:404,data:null};
    const data=response.data;
    if(!data || !Array.isArray(data.results))return response;
    const expected=data.count, visited=new Set();
    while(data.next){
      const next=new URL(data.next);
      if(next.origin!=='https://api-reelly.up.railway.app'||next.pathname!==new URL(path,next.origin).pathname||visited.has(next.href))throw Error('Invalid next page');
      visited.add(next.href);
      const page=await read(next.pathname+next.search);
      if(page.status!==200||!Array.isArray(page.data.results))throw Error('Missing catalogue page');
      data.results.push(...page.data.results);data.next=page.data.next;
    }
    if(data.results.length!==expected)throw Error('Project pagination changed during collection');
    if(data.results.length&&data.results.every(v=>v&&v.id!=null)&&new Set(data.results.map(v=>String(v.id))).size!==data.results.length)throw Error('Repeated project page identities');
    return response;
  };
  const sections=['','media','points-of-interest','payment_plan','units','units/statistics','buildings/statistics','parkings','partnership-terms','sales-contacts','broker-contacts','developer-news','onboarding-video','marketing-block'];
  async function worker(){
    while(cursor<ids.length&&!job.stopped&&!job.stop_after_current){
      const id=ids[cursor++], row={id,source_url:'https://find.reelly.io/projects/'+id,started_at:new Date().toISOString(),sections:{},errors:[]};
      for(const section of sections){
        let error=null;
        for(let attempt=0;attempt<2;attempt++){
          try{row.sections[section||'project']=await paged('/api/internal/projects/'+id+(section?'/'+section:''));error=null;break;}
          catch(e){error=e.message;if(job.stopped)break;await delay(2500);}
        }
        if(error)row.errors.push({section:section||'project',error});
        if(job.stopped)break;
      }
      row.completed_at=new Date().toISOString();row.complete=row.errors.length===0;
      job.queue.push(row);job.done++;
      if(!row.complete)job.failed.push(id);
    }
  }
  job.finished=Promise.all([worker(),worker(),worker(),worker(),worker()]).finally(()=>{job.running=false;job.finished_at=new Date().toISOString();});
  return {total:job.total,remaining:ids.length,index_count:source.count};
})()
