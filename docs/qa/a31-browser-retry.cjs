// Executed only on synthetic isolated loopback. First attempt created the QA event, retry reused it.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('fs');
const BASE='http://127.0.0.1:53007',results=[],errors=[],bad=[];
const day=n=>{let d=new Date(new Date().toLocaleString('en-US',{timeZone:'Asia/Seoul'}));d.setDate(d.getDate()+n);return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
function mark(id,detail){results.push({id,status:'PASS',detail});console.log('PASS',id,detail)}
async function req(p,path,method='GET',body){
 let r=await p.evaluate(async({path,method,body})=>{let res=await fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-Requested-With':'labmediline'},body:body===undefined?undefined:JSON.stringify(body)});return {status:res.status,data:await res.json().catch(()=>null)}},{path,method,body});
 assert(r.status<400,method+' '+path+' HTTP '+r.status);return r.data
}
(async()=>{let b=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});try{
 let ctx=await b.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul',viewport:{width:1440,height:1000}});
 await ctx.route('**/*',r=>r.request().url().startsWith(BASE+'/')?r.continue():r.abort());
 let p=await ctx.newPage();p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=500)bad.push({status:r.status(),path:new URL(r.url()).pathname})});
 await p.goto(BASE+'/login');await p.locator('#email').fill('staff.a@demo.local');await p.locator('#password').fill(process.env.QA_SYNTHETIC_PASSWORD);await p.locator('button[type=submit]').click();await p.waitForURL(u=>!u.pathname.startsWith('/login'));await p.locator('nav.side').waitFor();
 const existing=(await req(p,'/api/team/events?start='+day(60)+'&end='+day(60))).items.filter(x=>x.title.startsWith('A31-QA 합성 ')&&x.start_date===day(60));assert.equal(existing.length,1);const e=existing[0],title=e.title;
 const s=await req(p,'/api/sessions','POST',{title:'A31 synthetic browser QA'});
 await p.goto(BASE+'/chat?s='+s.session_id);await p.locator('nav.side').waitFor();
 async function send(t){const input=p.locator('#q');await input.fill(t);await p.getByRole('button',{name:'보내기',exact:true}).click()}
 await send('A31-QA 조회');await p.getByText('모의 Planner · 실제 AI 아님',{exact:true}).waitFor({timeout:30000});
 await p.getByText(title,{exact:false}).first().waitFor();mark('A31-B01','model-scripted query shows real SQL and DEMO label');
 await p.reload();await p.getByText(title,{exact:false}).first().waitFor();
 await send('A31-QA 후속 변경');
 const button=p.getByRole('button',{name:'이 일정 제안 확정',exact:true});
 await button.waitFor({timeout:30000});let events=await req(p,'/api/team/events?start='+day(60)+'&end='+day(61));
 assert.equal(events.items.find(x=>x.event_id===e.event_id).start_date,day(60));
 mark('A31-B02','reloaded session restores prior query, proposal does not mutate');
 await p.screenshot({path:'a31-proposal-desktop.png',fullPage:true});
 await button.click();await p.getByText('사용자 확정 · 서버 실행',{exact:true}).waitFor({timeout:30000});
 events=await req(p,'/api/team/events?start='+day(60)+'&end='+day(61));
 const m=events.items.filter(x=>x.event_id===e.event_id);assert.equal(m.length,1);assert.equal(m[0].start_date,day(61));assert.equal(m[0].start_time,'15:30');
 mark('A31-B03','explicit UI confirmation applies same event exactly once');
 await button.click();await p.getByText('확정할 현재 일정 제안이 없습니다.',{exact:false}).waitFor({timeout:30000});
 events=await req(p,'/api/team/events?start='+day(60)+'&end='+day(61));assert.equal(events.items.filter(x=>x.event_id===e.event_id).length,1);
 mark('A31-B04','old approval button replay rejected');
 assert.deepEqual(errors,[]);assert.deepEqual(bad,[]);mark('A31-B05','no page exceptions or HTTP 5xx');
}catch(e){console.log('FAIL',String(e));results.push({id:'FAIL',status:'FAIL',detail:String(e)});process.exitCode=1}
finally{fs.writeFileSync('a31-browser-result-retry.json',JSON.stringify({results,errors,bad},null,2));await b.close()}})().catch(e=>{console.log('BLOCKED',String(e));process.exitCode=1});
