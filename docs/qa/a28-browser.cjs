// Reproduction: isolated UI28 seed, QA_SYNTHETIC_PASSWORD environment, Playwright installed. Original runtime script sha256 540a2d5363c753eb3364f8ecfef062ebb5bab74d157db4483289057d7cd92130
const {chromium}=require('playwright');
const assert=require('node:assert/strict'), fs=require('fs');
const BASE='http://127.0.0.1:53007', results=[],errors=[],bad=[],blocked=[];
const mark=(id,detail)=>{results.push({id,status:'PASS',detail});console.log('PASS',id,detail)};
const day=(n)=>{const d=new Date();const k=new Date(d.toLocaleString('en-US',{timeZone:'Asia/Seoul'}));k.setDate(k.getDate()+n);return [k.getFullYear(),String(k.getMonth()+1).padStart(2,'0'),String(k.getDate()).padStart(2,'0')].join('-')};
async function login(page,email){
 await page.goto(BASE+'/login');await page.locator('#email').fill(email);await page.locator('#password').fill(process.env.QA_SYNTHETIC_PASSWORD);
 await page.locator('button[type=submit]').click();await page.waitForURL(u=>!u.pathname.startsWith('/login'),{timeout:30000});await page.locator('nav.side').waitFor();
}
async function req(page,path,method='GET',body){
 const r=await page.evaluate(async({path,method,body})=>{const r=await fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-Requested-With':'labmediline'},body:body===undefined?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json().catch(()=>null)}},{path,method,body});
 if(r.status>=400)throw Error(method+' '+path+' HTTP '+r.status+' '+JSON.stringify(r.data));return r.data;
}
async function send(page,message,expected){
 await page.getByPlaceholder('업무 요청을 입력하세요').fill(message);await page.getByRole('button',{name:'요청 전송',exact:true}).click();
 await page.getByText(expected,{exact:false}).waitFor({timeout:30000});
}
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{
 const context=async()=>{const c=await browser.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul',viewport:{width:1440,height:1000}});await c.route('**/*',r=>{if(!r.request().url().startsWith(BASE+'/')){blocked.push(1);return r.abort()}return r.continue()});return c};
 const sc=await context(),ac=await context(),p=await sc.newPage(),a=await ac.newPage();
 for(const x of [p,a]){x.on('pageerror',e=>errors.push(e.message));x.on('response',r=>{if(r.status()>=500)bad.push({status:r.status(),path:new URL(r.url()).pathname})})}
 await login(p,'staff.a@demo.local');await login(a,'admin@demo.local');
 const cs=await req(p,'/api/customers?q=A28');assert.equal(cs.items.length,1);const cid=cs.items[0].customer_id;
 const det=await req(p,'/api/customers/'+cid);assert.equal(det.customer.customer_id,cid);
 const nav=(await p.locator('nav.side a').allTextContents()).map(s=>s.trim());assert.deepEqual(nav.slice(0,4),['AI 업무 채팅','개인 에이전트','대시보드','업무 현황']);
 mark('B01','login/customer read/navigation');
 const mk=(body)=>req(p,'/api/team/events','POST',body);
 const contact=await mk({title:'A28합성연락',kind:'CONTACT',start_date:day(1),start_time:'15:30',note:'A28 synthetic only'});
 await p.goto(BASE+'/personal-agent');await p.getByRole('heading',{name:'개인 에이전트',exact:true}).waitFor();
 await send(p,day(1)+' 일정에 A28합성연락 있는데 그거 '+day(2)+'로 변경해줘.','일정을 변경했습니다');
 const getevents=()=>req(p,'/api/team/events?start='+day(0)+'&end='+day(14));
 let es=(await getevents()).items;let moved=es.find(e=>e.event_id===contact.event_id);assert.equal(moved.start_date,day(2));assert.equal(moved.start_time,'15:30');assert.equal(moved.note,'A28 synthetic only');assert.equal(es.filter(e=>e.title==='A28합성연락').length,1);
 mark('B02','direct calendar move retains event ID, time and note');
 await p.goto(BASE+'/dashboard');await p.getByText('A28합성연락',{exact:false}).first().waitFor();mark('B03','dashboard sees moved calendar event');
 // Create an existing morning appointment before approving a restriction.
 const v=await mk({customer_id:cid,kind:'VISIT',start_date:day(0),start_time:'09:00'});
 await mk({title:'A28합성연락2',kind:'CONTACT',start_date:day(1),start_time:'14:00'});
 await mk({title:'A28합성연락3',kind:'CONTACT',start_date:day(3),start_time:'14:00'});
 const note=await req(p,'/api/customers/'+cid+'/notes','POST',{content:'A28 합성: 오전에 방문하지 말 것.'});
 const rule=await req(p,'/api/schedule/visit-rules','POST',{source_note_id:note.note_id,kind:'FORBID',daypart:'MORNING'});
 assert.equal(rule.status,'DRAFT');await req(a,'/api/schedule/visit-rules/'+rule.rule_id+'/approve','POST',{});
 const rec=await req(p,'/api/schedule/recommend/'+cid+'?start='+day(1));assert.equal(rec.plan_a.date,day(4));assert.equal(rec.plan_a.daypart,'AFTERNOON');assert.equal(rec.plan_b,null);
 const before=(await getevents()).items.length;
 await p.goto(BASE+'/personal-agent');await p.getByRole('heading',{name:'개인 에이전트',exact:true}).waitFor();
 await send(p,'A28합성방문병원 방문 일정 잡아줘.','A 기존 일정 유지:');
 assert.equal((await getevents()).items.length,before);mark('B04','approved restriction and A recommendation, no automatic creation');
 await p.getByLabel('후속 조치 제안').check();await p.getByRole('button',{name:'저장',exact:true}).click();
 await p.getByText('방문 조건 확인 필요 · VISIT_RULE_CONFLICT',{exact:true}).waitFor({timeout:15000});
 const ov=await req(p,'/api/personal-agent');assert(ov.schedule_issues.some(x=>x.event_id===v.event_id));assert.equal((await getevents()).items.find(e=>e.event_id===v.event_id).start_time,'09:00');
 await p.screenshot({path:'a28-schedule-desktop.png',fullPage:true});mark('B05','personal UI displays issue and candidate without rescheduling');
 await p.getByLabel('일일 브리핑').check();await p.getByRole('button',{name:'저장',exact:true}).click();
 // 00:00 trigger on synthetic DB to test actual scheduler; not production configuration.
 await req(p,'/api/personal-agent/settings','PATCH',{briefing_time:'00:00',briefing_enabled:true,suggestion_enabled:true});
 await p.waitForTimeout(33000);
 await p.reload();await p.getByText('DB 기본 브리핑 · 실제 LLM 아님',{exact:true}).first().waitFor({timeout:30000});
 const bs=await req(p,'/api/personal-agent/briefings');assert.equal(bs.items.length,1);assert(bs.items[0].payload.schedule_issues.some(x=>x.event_id===v.event_id));
 mark('B06','scheduled deterministic briefing contains same issue');
 await p.setViewportSize({width:390,height:844});await p.getByRole('heading',{name:'개인 에이전트',exact:true}).waitFor();
 assert(!(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)));await p.screenshot({path:'a28-schedule-mobile.png',fullPage:true});mark('B07','mobile layout');
 await p.setViewportSize({width:1440,height:1000});
 await p.goto(BASE+'/practical-team');await p.getByRole('heading',{name:'업무 현황',exact:true}).waitFor();
 const team=await req(p,'/api/practical/team');assert.equal(team.scope,'SELF_ONLY');mark('B08','team preview remains SELF_ONLY');
 assert.deepEqual(errors,[]);assert.deepEqual(bad,[]);mark('B09','no page exceptions or HTTP 5xx');
}catch(e){results.push({id:'FAIL',status:'FAIL',detail:String(e)});console.log('FAIL',String(e));process.exitCode=1}
finally{fs.writeFileSync('a28-browser-result.json',JSON.stringify({results,errors,bad,external_requests_blocked:blocked.length},null,2));await browser.close()}
})().catch(e=>{console.log('BLOCKED',String(e));process.exitCode=1});
