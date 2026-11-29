// Synthetic loopback UI28 only. QA_SYNTHETIC_PASSWORD required. Original sha256 b7bf596ecde94243507261c5c70f98c7135a998bb80676e230de2e293e834932
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('fs');
const BASE='http://127.0.0.1:53007',results=[],errors=[],bad=[];
const mark=(id,detail)=>{results.push({id,status:'PASS',detail});console.log('PASS',id,detail)};
async function req(page,path,method='GET',body){
 const r=await page.evaluate(async({path,method,body})=>{const r=await fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-Requested-With':'labmediline'},body:body===undefined?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json().catch(()=>null)}},{path,method,body});
 assert(r.status<400,method+' '+path+' HTTP '+r.status);return r.data;
}
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try {
 const ctx=await browser.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul',viewport:{width:1440,height:1000}});
 await ctx.route('**/*',r=>r.request().url().startsWith(BASE+'/')?r.continue():r.abort());
 const p=await ctx.newPage();
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=500)bad.push({status:r.status(),path:new URL(r.url()).pathname})});
 await p.goto(BASE+'/login');await p.locator('#email').fill('staff.a@demo.local');await p.locator('#password').fill(process.env.QA_SYNTHETIC_PASSWORD);
 await p.locator('button[type=submit]').click();await p.waitForURL(u=>!u.pathname.startsWith('/login'));
 await p.goto(BASE+'/dashboard');
 const form=p.locator('aside.panel');await form.getByLabel('병원명',{exact:true}).fill('A28합성방문병원');
 await form.getByRole('option').filter({hasText:'A28합성방문병원'}).first().click();
 await form.getByRole('button',{name:'연락',exact:true}).click();
 const unique='A29 synthetic '+Date.now();
 await form.getByLabel('메모',{exact:true}).fill(unique);
 await form.getByLabel('업무 소요시간 및 변경 조건 입력(선택)').check();
 await form.getByLabel('신규 일정 소요시간(분)').fill('45');
 await form.getByLabel('변경 가능',{exact:true}).check();
 await form.getByLabel('확정 약속 / 변경 보호',{exact:true}).uncheck();
 const response=p.waitForResponse(r=>r.url().endsWith('/api/team/events')&&r.request().method()==='POST');
 await form.getByRole('button',{name:'추가 → 날짜 미정 목록',exact:true}).click();const created=await response;assert.equal(created.status(),200);
 const e=await created.json();
 const path='/api/schedule/events/'+e.event_id+'/planning';
 let v=await req(p,path);assert.equal(v.planning.duration_minutes,45);assert(v.planning.movable&&!v.planning.confirmed_appointment);
 mark('P01','calendar creation and planning atomic save');
 const t=await req(p,'/api/practical/tasks','POST',{request_key:'a29-'+Date.now(),title:'A29 synthetic task',kind:'CONTACT',priority:'HIGH',due_date:'2026-12-15',customer_id:e.customer_id});
 await req(p,'/api/practical/tasks/'+t.task_id+'/links','POST',{expected_revision:t.revision,kind:'event_id',ref_id:e.event_id});
 await p.locator('.undated .cal-ev').filter({hasText:'A28합성방문병원'}).last().click();
 const box=p.getByLabel('일정 계획 상세',{exact:true});
 await box.getByText('연결 업무 ID:',{exact:false}).waitFor();
 assert((await box.innerText()).includes(t.task_id));assert((await box.innerText()).includes('HIGH'));assert((await box.innerText()).includes('2026-12-15'));
 assert.equal(await box.getByLabel('기존 일정 소요시간(분)').inputValue(),'45');
 mark('P02','linked task priority deadline identity read');
 await box.getByLabel('기존 일정 소요시간(분)').fill('65');
 await box.getByLabel('확정 약속 / 변경 보호',{exact:true}).check();
 const saved=p.waitForResponse(r=>r.url().endsWith(path)&&r.request().method()==='PUT');
 await box.getByRole('button',{name:'계획 조건만 저장'}).click();assert.equal((await saved).status(),200);
 await box.getByText('연결 업무 ID:',{exact:false}).waitFor();
 v=await req(p,path);assert.equal(v.planning.duration_minutes,65);assert(v.planning.confirmed_appointment);
 assert.equal(v.task.task_id,t.task_id);assert.equal(v.task.status,'OPEN');
 mark('P03','update metadata only, task remains open');
 await p.screenshot({path:'a29-planning-desktop.png',fullPage:true});
 await p.setViewportSize({width:390,height:844});await box.getByLabel('기존 일정 소요시간(분)').waitFor();
 // The legacy dashboard calendar may be horizontally scrollable. Check the added editor only.
 const bounds=await box.boundingBox();assert(bounds&&bounds.width<=390);await p.screenshot({path:'a29-planning-mobile.png',fullPage:true});mark('P04','new planning editor fits mobile viewport');
 assert.deepEqual(errors,[]);assert.deepEqual(bad,[]);mark('P05','no page exceptions or HTTP 5xx');
}catch(e){results.push({id:'FAIL',status:'FAIL',detail:String(e)});console.log('FAIL',String(e));process.exitCode=1}
finally{fs.writeFileSync('a29-browser-result.json',JSON.stringify({results,errors,bad},null,2));await browser.close()}
})().catch(e=>{console.log('BLOCKED',String(e));process.exitCode=1});
