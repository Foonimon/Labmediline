// A25 browser smoke/integration, synthetic UI25 DB and loopback only.
const { chromium }=require('playwright');
const assert=require('node:assert/strict');
const fs=require('fs');
const BASE='http://127.0.0.1:53006';
const results=[], errors=[], bad=[], blocked=[];
let browser;
const mark=(id,detail)=>{results.push({id,result:'PASS',detail});console.log('PASS',id,detail)};
async function login(page,email){
 await page.goto(BASE+'/login');
 await page.locator('#email').fill(email);
 await page.locator('#password').fill(process.env.QA_SYNTHETIC_PASSWORD);
 await page.locator('button[type=submit]').click();
 await page.waitForURL(u=>!u.pathname.startsWith('/login'),{timeout:30000});
 await page.locator('nav.side').waitFor();
}
async function logout(page){
 await page.getByRole('button',{name:'로그아웃',exact:true}).click();
 await page.waitForURL('**/login');
}
async function json(page,path){
 return page.evaluate(async path=>{let r=await fetch(path,{credentials:'same-origin',cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);return r.json()},path);
}
async function send(page,text,contains){
 const box=page.getByPlaceholder('업무 요청을 입력하세요');
 await box.fill(text);
 await page.getByRole('button',{name:'요청 전송',exact:true}).click();
 await page.getByText(contains,{exact:false}).waitFor({timeout:25000});
}
(async()=>{
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const ctx=await browser.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul',viewport:{width:1440,height:1000}});
 await ctx.route('**/*',route=>{if(!route.request().url().startsWith(BASE+'/')){blocked.push(route.request().url());return route.abort()}return route.continue()});
 const page=await ctx.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 page.on('response',r=>{if(r.status()>=500)bad.push({status:r.status(),url:r.url()})});
 try{
  await login(page,'staff.a@demo.local');
  const nav=(await page.locator('nav.side a').allTextContents()).map(x=>x.trim());
  assert.deepEqual(nav.slice(0,4),['AI 업무 채팅','개인 에이전트','대시보드','업무 현황']);
  await page.locator('nav.side').getByRole('link',{name:'개인 에이전트',exact:true}).click();
  await page.getByRole('heading',{name:'개인 에이전트',exact:true}).waitFor();
  await page.getByRole('heading',{name:'자동 실행 설정'}).waitFor();
  mark('UI01','navigation and personal page');
  const before=await json(page,'/api/personal-agent');
  assert.equal(before.settings.briefing_time,'08:00');
  assert.equal(before.settings.briefing_enabled,false);
  await page.getByLabel('업무 제목').fill('A25 합성 실무 업무');
  await page.getByRole('button',{name:'업무 등록',exact:true}).click();
  await page.getByText('A25 합성 실무 업무',{exact:true}).waitFor();
  let t=(await json(page,'/api/practical/tasks')).items.find(t=>t.title==='A25 합성 실무 업무');
  assert(t&&t.status==='OPEN');
  mark('UI02','practical task created with durable task_id');
  await send(page,'오늘 오후 3:30 일정 잡아줘','팀 일정에 등록했습니다');
  await send(page,'오늘 오후 일정 알려줘','내 일정 1건');
  await send(page,'첫 번째 일정을 내일로 옮겨줘','확정하기 전에는 변경되지 않습니다');
  await send(page,'일정 변경 확정','일정을 변경했습니다');
  await send(page,'아까 변경한 일정 취소해줘','일정 취소 요청입니다');
  await send(page,'일정 취소 확정','일정을 취소했습니다');
  assert.equal((await json(page,'/api/practical/tasks')).summary.total,1);
  mark('UI03','personal chat calendar create/read/propose/confirm move/cancel; no new practical task');
  await page.getByRole('button',{name:'새로고침'}).click();
  await page.getByText('A25 합성 실무 업무',{exact:true}).waitFor();
  const article=page.locator('article').filter({hasText:'A25 합성 실무 업무'});
  await article.getByText('상태·기한·처리 결과 수정',{exact:true}).click();
  await article.getByLabel('상태',{exact:true}).selectOption('IN_PROGRESS');
  await article.getByRole('button',{name:'변경 저장',exact:true}).click();
  await page.waitForFunction(async()=>{const r=await fetch('/api/practical/tasks');return (await r.json()).items.some(t=>t.title==='A25 합성 실무 업무'&&t.status==='IN_PROGRESS')});
  await page.locator('nav.side').getByRole('link',{name:'업무 현황',exact:true}).click();
  await page.getByText('A25 합성 실무 업무',{exact:true}).waitFor();
  const team=await json(page,'/api/practical/team');
  assert.equal(team.scope,'SELF_ONLY');assert.equal(team.items[0].task_id,t.task_id);
  mark('UI04','shared practical task identity and read-only team preview');
  await page.locator('nav.side').getByRole('link',{name:'기존 데이터 현황',exact:true}).click();
  await page.getByRole('heading',{name:'기존 데이터 현황',exact:true}).waitFor();
  mark('UI05','legacy data overview preserved');
  await page.locator('nav.side').getByRole('link',{name:'개인 에이전트',exact:true}).click();
  await page.getByRole('heading',{name:'자동 실행 설정'}).waitFor();
  await page.getByLabel('일일 브리핑').check();
  await page.getByLabel('기한 초과 알림').check();
  await page.getByLabel('후속 조치 제안').check();
  await page.getByRole('button',{name:'저장',exact:true}).click();
  await page.waitForFunction(async()=>{const r=await fetch('/api/personal-agent');return (await r.json()).settings.briefing_enabled});
  await logout(page);
  mark('UI06','briefing opt-in saved; browser logged out');
  // No browser session required. Verify after scheduler has had one sweep.
  await page.waitForTimeout(33000);
  await login(page,'staff.a@demo.local');
  await page.locator('nav.side').getByRole('link',{name:'개인 에이전트',exact:true}).click();
  await page.getByRole('heading',{name:'업무 브리핑 이력'}).waitFor();
  await page.getByText('DB 기본 브리핑 · 실제 LLM 아님',{exact:true}).waitFor({timeout:15000});
  const briefs=await json(page,'/api/personal-agent/briefings');
  assert.equal(briefs.items.length,1);
  assert.equal(briefs.items[0].payload.mode,'DETERMINISTIC_DB');
  assert(briefs.items[0].payload.tasks.some(x=>x.task_id===t.task_id));
  await page.getByRole('button',{name:'읽음 처리',exact:true}).click();
  await page.waitForFunction(async()=>{const r=await fetch('/api/personal-agent/briefings');return Boolean((await r.json()).items[0]?.read_at)});
  mark('UI07','server-generated briefing while logged out, read acknowledgement');
  await page.screenshot({path:'a25-personal-agent.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('heading',{name:'개인 에이전트',exact:true}).waitFor();
  await page.screenshot({path:'a25-personal-agent-mobile.png',fullPage:true});
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
  assert(!overflow,'mobile horizontal overflow');
  mark('UI08','mobile no horizontal document overflow');
  await page.setViewportSize({width:1440,height:1000});
  await logout(page);await login(page,'admin@demo.local');
  await page.locator('nav.side').getByRole('link',{name:'업무 현황',exact:true}).click();
  await page.getByRole('heading',{name:'업무 현황',exact:true}).waitFor();
  const a=await json(page,'/api/practical/team');assert(!a.items.some(x=>x.task_id===t.task_id));
  mark('UI09','admin not automatically granted other staff private tasks');
  assert.deepEqual(errors,[]);assert.deepEqual(bad,[]);
  mark('UI10','no uncaught page errors or HTTP 5xx');
 }catch(e){results.push({id:'BLOCK_OR_FAIL',result:'FAIL',detail:String(e)});console.log('FAIL',String(e));await page.screenshot({path:'a25-browser-failure.png',fullPage:true}).catch(()=>{});process.exitCode=1}
 finally{fs.writeFileSync('a25-browser-result.json',JSON.stringify({base:BASE,results,errors,bad,blocked_count:blocked.length},null,2));await browser.close()}
})().catch(e=>{console.log('BLOCKED',String(e));process.exitCode=1});
