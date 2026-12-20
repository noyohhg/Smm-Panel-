const qs=new URLSearchParams(location.search);
let BOT=+(qs.get('bot')||1), TOKEN=localStorage.getItem('tok')||'', ROLE=localStorage.getItem('role')||'';
let CFG=null,SERVICES=[],ME=null,PLATFORM='all',KIND='smm',PAY='bkash',ORD_FILTER='';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2800)}
async function api(path,opts={}){
  const r=await fetch(path,{headers:{'Content-Type':'application/json',...(TOKEN?{Authorization:'Bearer '+TOKEN}:{})},...opts});
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(d.error||('HTTP '+r.status));
  return d;
}
const post=(p,b)=>api(p,{method:'POST',body:JSON.stringify(b||{})});
async function demoLogin(role){
  try{const d=await post('/api/auth/demo',{role,bot:BOT});
    TOKEN=d.token;ROLE=role;localStorage.setItem('tok',TOKEN);localStorage.setItem('role',ROLE);
    toast('🧪 Demo login: '+role);await loadAll();
    if(role==='owner')openAdmin(); if(role==='master')openMaster();
  }catch(e){toast(e.message)}
}
const PLAT_ICON={all:'▦',facebook:'📘',instagram:'📸',youtube:'▶️',tiktok:'🎵',telegram:'✈️',x:'𝕏',whatsapp:'💬',other:'📊'};
async function loadAll(){
  CFG=await api('/api/config?bot='+BOT);
  $('panelName').textContent=CFG.panel_name||'SMM PANEL';
  document.title=CFG.panel_name||'SMM PANEL';
  if(CFG.panel_logo){$('panelLogo').src=CFG.panel_logo;$('panelLogo').classList.remove('hidden')}
  else $('panelLogo').classList.add('hidden');
  document.documentElement.style.setProperty('--theme',CFG.theme_color||'#22c55e');
  $('banners').innerHTML=(CFG.banners||[]).map(b=>`<img class="banner" src="${esc(b.image_url)}">`).join('');
  SERVICES=(await api('/api/services?bot='+BOT)).services;
  renderPlatforms();renderCats();renderServices();renderPay();renderMenu();
  $('amtChips').innerHTML=[50,100,200,500,1000,2000].map(a=>`<button onclick="document.getElementById('depAmt').value=${a}">৳${a}</button>`).join('');
  $('resFeeNote').textContent=`রিসেলার বট তৈরির ফি: ৳${CFG.reseller_fee||10} (ব্যালেন্স থেকে কাটবে)। Token দিলে automatic mini app link তৈরি হবে।`;
  if(TOKEN){try{ME=await api('/api/me');renderMe();await loadOrders()}catch(e){}}
  $('roleTag').textContent=ROLE?('• '+ROLE+' • bot '+BOT):'';
  const tab=qs.get('tab'); if(tab)showTab(tab);
  if(qs.get('view')==='admin'&&ROLE)openAdmin();
}
function renderPlatforms(){
  const plats=['all',...new Set(CFG.categories.map(c=>c.platform))];
  $('platforms').innerHTML=plats.map(p=>{
    const cat=CFG.categories.find(c=>c.platform===p);
    const logo=cat&&cat.logo_url;
    return `<button class="plat ${PLATFORM===p?'on':''}" onclick="PLATFORM='${p}';renderPlatforms();renderCats();renderServices()">
      ${logo?`<img src="${esc(logo)}">`:`<span class="ic">${PLAT_ICON[p]||'📦'}</span>`}${esc(p)}</button>`}).join('');
}
function renderCats(){
  const cats=CFG.categories.filter(c=>PLATFORM==='all'||c.platform===PLATFORM);
  $('catSel').innerHTML='<option value="">সব ক্যাটাগরি</option>'+cats.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
}
function filteredServices(){
  const q=($('svcSearch').value||'').toLowerCase(),cat=$('catSel').value;
  return SERVICES.filter(s=>(PLATFORM==='all'||s.platform===PLATFORM)&&(!cat||s.cat_id==cat)
    &&(!q||s.name.toLowerCase().includes(q)||String(s.id)===q||String(s.provider_id)===q));
}
function renderServices(){
  const list=filteredServices();
  $('svcSel').innerHTML=list.length?list.map(s=>`<option value="${s.id}">[${s.id}] ${esc(s.name)} — ৳${s.rate}/1000</option>`).join('')
    :'<option value="">কোনো সার্ভিস নেই</option>';
  svcInfo();
}
function curSvc(){return SERVICES.find(s=>s.id==$('svcSel').value)}
function svcInfo(){
  const s=curSvc();if(!s){$('svcInfo').innerHTML='সার্ভিস সিলেক্ট করুন';return}
  const qty=+$('ordQty').value||0,charge=(s.rate*qty/1000);
  $('svcInfo').innerHTML=`
    ${s.logo_url?`<img class="svc-logo" src="${esc(s.logo_url)}"> `:''}<b>${esc(s.name)}</b>
    <div class="kv"><span>🏷 RATE (1000)</span><b>৳${s.rate}</b></div>
    <div class="kv"><span>↔ LIMIT (MIN-MAX)</span><b>${s.min} - ${s.max}</b></div>
    <div class="kv"><span>🕐 AVERAGE TIME</span><b>${esc(s.avg_time||'—')}</b></div>`;
  $('ordCharge').textContent='৳'+charge.toFixed(2);
}
function setKind(el,k){KIND=k;el.parentElement.querySelectorAll('button').forEach(b=>b.classList.remove('on'));el.classList.add('on');toast(k==='smm'?'SMM Service':'Other Service (Phase 2-তে আরও আসবে)')}
async function placeOrder(){
  if(!TOKEN)return toast('আগে Demo Login করুন');
  const s=curSvc();if(!s)return toast('সার্ভিস সিলেক্ট করুন');
  try{const d=await post('/api/order',{service_id:s.id,link:$('ordLink').value,quantity:+$('ordQty').value});
    toast(`✅ অর্ডার #${d.order_id} হয়েছে, চার্জ ৳${d.charge}`);ME=await api('/api/me');renderMe();loadOrders();showTab('orders');
  }catch(e){toast('❌ '+e.message)}
}
async function loadOrders(){
  if(!TOKEN)return;
  const d=await api('/api/my/orders');
  window._orders=d.orders;renderOrders();
}
function filterOrders(el,f){ORD_FILTER=f;el.parentElement.querySelectorAll('button').forEach(b=>b.classList.remove('on'));el.classList.add('on');renderOrders()}
function renderOrders(){
  const list=(window._orders||[]).filter(o=>!ORD_FILTER||o.status===ORD_FILTER);
  $('ordersList').innerHTML=list.length?list.map(o=>`<div class="card order">
    <b>#${o.id}</b> ${esc(o.service_name)} <span class="badge ${o.status}">${o.status}</span>
    <div class="kv"><span>লিংক</span><b>${esc(o.link)}</b></div>
    <div class="kv"><span>পরিমাণ / চার্জ</span><b>${o.quantity} / ৳${o.charge}</b></div>
    <div class="kv"><span>তারিখ</span><b>${esc((o.created||'').slice(0,10))}</b></div></div>`).join('')
    :'<div class="card">কোনো অর্ডার নেই</div>';
}
function renderMe(){
  if(!ME)return;
  $('fundBal').textContent='৳'+(+ME.balance).toFixed(2);
  $('apiUrl').value=ME.api_url;$('apiKey').value=ME.api_key;
  $('refLink').value=`https://t.me/${CFG.bot.username}?start=ref_${ME.tg_id}`;
  $('referProfile').innerHTML=`<b style="font-size:19px">${esc(ME.name)}</b> ✔<br>
    <span class="mut">@${esc(ME.username)} • ID: ${esc(ME.tg_id)}</span>`;
  $('referStats').innerHTML=[
    ['মোট রেফারেল',ME.referrals+' জন','#fff','#123'],['রেফার ব্যালেন্স','৳'+(+ME.ref_balance).toFixed(2),'#fff','#16a34a'],
    ['প্রতি রেফার বোনাস','৳'+CFG.refer_bonus,'#fff','#16a34a'],['অর্ডার কমিশন',CFG.order_commission+'% লাইফটাইম','#fff','#f59e0b']]
    .map(x=>`<div class="stat" style="background:${x[2]};color:${x[3]};border:1px solid #e2f2de"><small>${x[0]}</small><b>${x[1]}</b></div>`).join('');
  $('profileCard').innerHTML=`<b style="font-size:20px">${esc(ME.name)}</b> ✔<br>
    <span class="mut">@${esc(ME.username)}<br>ইউজার আইডি: ${esc(ME.tg_id)}<br>👑 লেভেল: ${esc(ME.level)} সদস্য • জয়েন: ${esc((ME.created||'').slice(0,10))}</span>
    <div class="progress"><div style="width:56%"></div></div>
    <span class="mut">অগ্রগতি: 56% • পরবর্তী Bronze হতে আরও খরচ করুন</span>`;
  const stats=[['💳 মেইন ব্যালেন্স','৳'+(+ME.balance).toFixed(2),'#10b981'],['➕ মোট ডিপোজিট','৳'+(+ME.total_deposit).toFixed(2),'#0ea5e9'],
    ['🧾 মোট খরচ','৳'+(+ME.total_spent).toFixed(2),'#ef4444'],['🛒 মোট অর্ডার',ME.orders_count+' টি','#8b5cf6'],
    ['🎁 রেফার ব্যালেন্স','৳'+(+ME.ref_balance).toFixed(2),'#14b8a6'],['🪙 মোট XP',ME.xp+' XP','#f97316']];
  $('statCards').innerHTML=stats.map(s=>`<div class="stat" style="background:${s[2]}"><small>${s[0]}</small><b>${s[1]}</b></div>`).join('');
}
function renderMenu(){
  const sec=(t,items)=>`<div class="menu-sec">${t}</div>`+items.map(i=>
    `<button class="menu-item" onclick="${i[2]}"><span class="mic">${i[0]}</span>${i[1]}<span class="arr">›</span></button>`).join('');
  $('settingsMenu').innerHTML=
    sec('অ্যাকাউন্ট',[['📊','ড্যাশবোর্ড',"showTab('settings')"],['🏆','মাসিক লিডারবোর্ড',"toast('Phase 2')"],
      ['👑','ভিআইপি লেভেল ও সুবিধাসমূহ',"toast('Phase 2')"],['👥','আমার টিম',"showTab('refer')"],
      ['🔑','রিসেলার API এক্সেস',"showTab('reseller')"]])+
    sec('সার্ভিস ও টপ-আপ',[['👑','টেলিগ্রাম প্রিমিয়াম ও স্টারস',"showTab('home')"],
      ['💎','Premium Subscription',"toast('Phase 2')"],['🎮','গেম টপআপ সার্ভিস',"showTab('home')"]])+
    sec('ওয়ালেট ও পেমেন্ট',[['➕','ব্যালেন্স যোগ করুন',"showTab('funds')"],['🕐','ব্যালেন্স যোগের ইতিহাস',"showTx()"],
      ['⇄','ব্যালেন্স ট্রান্সফার',"showTab('funds')"],['🎟','রিডিম কোড',"showTab('funds')"]])+
    sec('অর্ডার ও রিফান্ড',[['🛒','আমার অর্ডারসমূহ',"showTab('orders')"],['💲','রিফান্ড চেক করুন',"showTab('orders')"],
      ['🔄','রিফিল চেক করুন',"showTab('orders')"]])+
    sec('আয় ও রিওয়ার্ড',[['💲','কমিশন হিস্ট্রি',"showTx()"]])+
    sec('সাপোর্ট ও তথ্য',[['🎧','গ্রাহক সেবা (সাপোর্ট)',"openTicket()"]]);
}
async function showTx(){
  if(!TOKEN)return toast('আগে Demo Login করুন');
  const d=await api('/api/my/transactions');
  alert(d.transactions.length?d.transactions.map(t=>`${t.created.slice(0,10)} ${t.type} ৳${t.amount} ${t.note}`).join('\n'):'কোনো হিস্ট্রি নেই');
}
function setPay(m){PAY=m;$('pm-bkash').classList.toggle('on',m==='bkash');$('pm-nagad').classList.toggle('on',m==='nagad');renderPay()}
function renderPay(){
  if(!CFG)return;
  $('payNumLbl').textContent=(PAY==='bkash'?'বিকাশ':'নগদ')+' পার্সোনাল নাম্বার';
  $('payNum').value=PAY==='bkash'?CFG.bkash_number:CFG.nagad_number;
}
async function submitDeposit(){
  if(!TOKEN)return toast('আগে Demo Login করুন');
  try{const d=await post('/api/deposit',{method:PAY,amount:+$('depAmt').value,trx_id:$('depTrx').value});
    toast('✅ '+d.msg)}catch(e){toast('❌ '+e.message)}
}
async function redeem(){
  try{const d=await post('/api/redeem',{code:$('redeemCode').value});
    toast('🎉 ৳'+d.amount+' যোগ হয়েছে');ME=await api('/api/me');renderMe()}catch(e){toast('❌ '+e.message)}
}
async function transfer(){
  try{await post('/api/transfer',{to_tg_id:$('trTo').value,amount:+$('trAmt').value});
    toast('✅ ট্রান্সফার হয়েছে');ME=await api('/api/me');renderMe()}catch(e){toast('❌ '+e.message)}
}
async function createResellerBot(){
  if(!TOKEN)return toast('আগে Demo Login করুন');
  try{const d=await post('/api/reseller/create-bot',{name:$('resBotName').value,bot_token:$('resToken').value});
    $('resResult').innerHTML=`<div class="card">✅ বট তৈরি হয়েছে!<br>Bot ID: ${d.bot_id}<br>
      Username: @${esc(d.username)}<br>Mini App: <a href="${esc(d.mini_app_link)}">${esc(d.mini_app_link)}</a><br>
      Admin: <a href="${esc(d.admin_link)}">${esc(d.admin_link)}</a><br>Status: ${esc(d.status)}</div>`;
    ME=await api('/api/me');renderMe();
  }catch(e){toast('❌ '+e.message)}
}
async function openTicket(){
  if(!TOKEN)return toast('আগে Demo Login করুন');
  const msg=prompt('সাপোর্টে আপনার সমস্যা লিখুন:');if(!msg)return;
  try{await post('/api/ticket',{subject:'Support',message:msg});toast('✅ টিকেট খোলা হয়েছে')}catch(e){toast(e.message)}
}
function copyVal(id){const el=$(id);el.select();navigator.clipboard&&navigator.clipboard.writeText(el.value);toast('📋 কপি হয়েছে')}
function showNotices(){alert((CFG.notices||[]).map(n=>n.text).join('\n')||'কোনো নোটিশ নেই')}
function showTab(t){
  ['home','orders','refer','funds','settings','reseller'].forEach(x=>$('tab-'+x).classList.toggle('hidden',x!==t));
  document.querySelectorAll('#tabbar button').forEach(b=>b.classList.toggle('on',b.dataset.tab===t));
  window.scrollTo(0,0);
}

/* ---------- ADMIN ---------- */
const ADMIN_MENU=[
 ['dashboard','🏠','ড্যাশবোর্ড','লাইভ পরিসংখ্যান ও র‍্যাংক'],
 ['profit','📈','প্রফিট ও রিনিউ','প্রফিট মার্জিন ও মেয়াদ'],
 ['services','▦','সার্ভিস ম্যানেজার','অন/অফ, নাম, লোগো ও অটো সিংক'],
 ['logos','🖼','লোগো ম্যানেজার','প্যানেল/ক্যাটাগরি/সার্ভিস লোগো লিংক'],
 ['theme','🎨','Theme, Feature ও XP','থিম কালার সেটিং'],
 ['users','👥','ইউজার ম্যানেজ','ব্যালেন্স দেওয়া/কাটা, ব্যান'],
 ['deposits','💳','ডিপোজিট ম্যানেজ','Approve / Reject'],
 ['payment','⚡','অটো পেমেন্ট সেটআপ','নাম্বার ও পেমেন্ট সুইচ'],
 ['tickets','🎟','ইউজার টিকেট','সাপোর্ট টিকেট ও রিপ্লাই'],
 ['banner','🖼','হোম ব্যানার','স্লাইডার ইমেজ কন্ট্রোল'],
 ['miniapp','🚀','Mini App সেটআপ','বট মেনু বাটন ও লিংক'],
 ['refer','🎁','রেফার সেটিংস','বোনাস ও কমিশন'],
 ['redeem','🎟','রিডিম কোড','গিফট কোড তৈরি ও ম্যানেজ'],
 ['notice','📢','নোটিশ ম্যানেজ','ইউজারদের নোটিশ'],
 ['commands','⌨️','কমান্ড সেটিংস','বট কমান্ড গাইড'],
];
let ADMIN_PAGE='dashboard',ADMIN_DATA=null;
function toggleDrawer(){$('drawer').classList.toggle('open')}
function exitAdmin(){$('adminView').classList.add('hidden');$('masterView').classList.add('hidden');
  $('memberView').classList.remove('hidden');$('drawerBtn').classList.add('hidden')}
async function openAdmin(){
  if(!TOKEN||!['owner','master'].includes(ROLE))return toast('Bot Owner demo login করুন');
  $('memberView').classList.add('hidden');$('masterView').classList.add('hidden');
  $('adminView').classList.remove('hidden');$('drawerBtn').classList.remove('hidden');
  $('drawerName').textContent=CFG.panel_name;
  $('drawerMenu').innerHTML='<div class="mut" style="color:#93a4c7">কন্ট্রোল মেনু</div>'+ADMIN_MENU.map(m=>
    `<button class="drawer-item ${ADMIN_PAGE===m[0]?'on':''}" onclick="adminPage('${m[0]}')">
     <span class="mic">${m[1]}</span><span>${m[2]}<small>${m[3]}</small></span></button>`).join('');
  await adminPage(ADMIN_PAGE);
}
async function adminPage(p){
  ADMIN_PAGE=p;$('drawer').classList.remove('open');
  document.querySelectorAll('.drawer-item').forEach((el,i)=>el.classList.toggle('on',ADMIN_MENU[i][0]===p));
  const B=$('adminBody');
  try{
    if(p==='dashboard'){
      const d=await api('/api/admin/dashboard');
      B.innerHTML=`<div class="api-bal">⚡ এপিআই ব্যালেন্স (প্রোভাইডার)<br><b>৳${esc(d.provider_balance)}</b>
        <div>🏆 প্রফিট মার্জিন: ${d.profit_margin}%</div></div>
        <h3 class="sec">💰 লাভ ও আয়ের পরিসংখ্যান</h3><div class="grid2">
        ${[['আজকের লাভ','+৳'+d.today_profit],['আজকের অর্ডার',d.today_orders+' টি'],
           ['এই মাসের লাভ','+৳'+d.month_profit],['সর্বমোট লাভ','+৳'+d.total_profit],
           ['প্রসেসিং অর্ডার',d.processing+' টি'],['কমপ্লিট অর্ডার',d.completed+' টি'],
           ['মোট ইউজার',d.total_users+' জন'],['মোট ইউজার ব্যালেন্স','৳'+d.total_user_balance],
           ['Pending ডিপোজিট',d.pending_deposits+' টি']]
          .map(x=>`<div class="stat" style="background:#fff;color:#123;border:1px solid #e2f2de"><small>${x[0]}</small><b style="color:#16a34a">${x[1]}</b></div>`).join('')}
        </div>`;
    }
    else if(p==='services'||p==='logos'){
      ADMIN_DATA=await api('/api/admin/services');
      const d=ADMIN_DATA;
      let h=`<h3 class="sec">▦ সার্ভিস ম্যানেজার</h3>
      <div class="card"><h4>🔄 Provider Auto Sync</h4>
        <input id="provUrl" placeholder="Provider API URL (https://panel.com/api/v2)">
        <input id="provKey" placeholder="Provider API Key">
        <button class="bigbtn" onclick="providerSync()">🔄 Sync করুন (সব সার্ভিস Import)</button></div>
      <div class="card"><h4>➕ ম্যানুয়াল সার্ভিস যোগ</h4>
        <input id="nsName" placeholder="সার্ভিসের নাম"><input id="nsCost" type="number" placeholder="Cost /1000 (৳)">
        <input id="nsLogo" placeholder="লোগো ইমেজ লিংক (https://...)">
        <select id="nsCat">${d.categories.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select>
        <button class="bigbtn alt" onclick="addService()">যোগ করুন</button></div>`;
      if(p==='logos'){
        h+=`<div class="card"><h4>🖼 প্যানেল লোগো</h4>
          ${d.panel_logo?`<img class="svc-logo" src="${esc(d.panel_logo)}">`:''}
          <div class="copyrow"><input id="panelLogoUrl" value="${esc(d.panel_logo)}" placeholder="লোগো ইমেজ লিংক বসান">
          <button onclick="saveLogo('panel',0,'panelLogoUrl')">সেট করুন</button></div>
          <p class="mut">লিংক বসালেই হেডারে লোগো সেট হয়ে যাবে। খালি রাখলে default আইকন।</p></div>
        <div class="card"><h4>🖼 ক্যাটাগরি / প্ল্যাটফর্ম লোগো</h4>
          ${d.categories.map(c=>`<div class="kv"><span>${c.logo_url?`<img class="svc-logo" src="${esc(c.logo_url)}">`:PLAT_ICON[c.platform]||'📦'} ${esc(c.name)}</span></div>
            <div class="copyrow"><input id="catLogo${c.id}" value="${esc(c.logo_url)}" placeholder="লোগো লিংক">
            <button onclick="saveLogo('category',${c.id},'catLogo${c.id}')">সেট</button></div>`).join('')}</div>`;
      }
      h+=`<div class="card"><h4>সব সার্ভিস (${d.services.length})</h4><table>
        <tr><th>সার্ভিস</th><th>Cost</th><th>Rate</th><th>On/Off</th></tr>
        ${d.services.map(s=>`<tr><td>${s.logo_url?`<img class="svc-logo" src="${esc(s.logo_url)}"> `:''}
          <b>[${s.id}]</b> ${esc(s.name)}<br><small class="mut">${esc(s.cat_name||'')}</small>
          <div class="copyrow" style="margin-top:6px"><input id="svcLogo${s.id}" value="${esc(s.logo_url)}" placeholder="সার্ভিস লোগো লিংক">
          <button onclick="saveLogo('service',${s.id},'svcLogo${s.id}')">লোগো সেট</button></div>
          <div class="copyrow"><input id="svcPrice${s.id}" type="number" value="${s.price_override??''}" placeholder="আলাদা দাম /1000 (খালি=margin)">
          <button onclick="saveSvcPrice(${s.id})">দাম সেট</button></div></td>
          <td>৳${s.cost}</td><td><b>৳${s.rate}</b></td>
          <td><button class="mini ${s.active?'red':''}" onclick="toggleSvc(${s.id},${s.active?0:1})">${s.active?'OFF করুন':'ON করুন'}</button></td></tr>`).join('')}
        </table></div>`;
      B.innerHTML=h;
    }
    else if(p==='users'){
      const d=await api('/api/admin/users');
      B.innerHTML=`<h3 class="sec">👥 ইউজার ম্যানেজ</h3><div class="card"><table>
        <tr><th>ইউজার</th><th>ব্যালেন্স</th><th>অ্যাকশন</th></tr>
        ${d.users.map(u=>`<tr><td><b>${esc(u.name)}</b><br><small>@${esc(u.username)} • ${esc(u.tg_id)}${u.banned?' • 🚫 ব্যান':''}</small></td>
          <td>৳${(+u.balance).toFixed(2)}</td>
          <td><button class="mini" onclick="userBal(${u.id},1)">+ ব্যালেন্স</button>
          <button class="mini red" onclick="userBal(${u.id},-1)">− কাটুন</button>
          <button class="mini blue" onclick="userBan(${u.id},${u.banned?0:1})">${u.banned?'Unban':'Ban'}</button></td></tr>`).join('')}
        </table></div>`;
    }
    else if(p==='deposits'){
      const d=await api('/api/admin/deposits');
      B.innerHTML=`<h3 class="sec">💳 ডিপোজিট ম্যানেজ</h3>`+(d.deposits.length?d.deposits.map(x=>
        `<div class="card"><b>${esc(x.user_name)}</b> • ${esc(x.method)} • <b>৳${x.amount}</b>
         <span class="badge ${x.status==='pending'?'pending':''}">${x.status}</span>
         <div class="kv"><span>TrxID</span><b>${esc(x.trx_id)}</b></div>
         ${x.status==='pending'?`<button class="mini" onclick="depAction(${x.id},'approve')">✅ Approve</button>
         <button class="mini red" onclick="depAction(${x.id},'reject')">❌ Reject</button>`:''}</div>`).join('')
        :'<div class="card">কোনো ডিপোজিট নেই</div>');
    }
    else{
      const st=await api('/api/admin/settings');
      const F=(k,label,type='text')=>`<label class="lbl">${label}</label><input id="set_${k}" type="${type}" value="${esc(st[k]??'')}">`;
      const saveBtn=`<button class="bigbtn" onclick="saveSettings()">💾 সেভ করুন</button>`;
      if(p==='profit')B.innerHTML=`<h3 class="sec">📈 প্রফিট ও রিনিউ</h3><div class="card">
        ${F('profit_margin','প্রফিট মার্জিন % (সব সার্ভিসে)','number')}${F('reseller_fee','রিসেলার বট ফি (৳)','number')}
        ${saveBtn}<p class="mut">নির্দিষ্ট সার্ভিসের আলাদা দাম সার্ভিস ম্যানেজার থেকে সেট করা যাবে।</p></div>`;
      else if(p==='theme')B.innerHTML=`<h3 class="sec">🎨 Theme ও সেটিংস</h3><div class="card">
        ${F('panel_name','প্যানেলের নাম')}${F('panel_logo','প্যানেল লোগো ইমেজ লিংক')}
        ${F('theme_color','থিম কালার (hex)')}${F('welcome_pic','ওয়েলকাম ছবির লিংক')}
        ${F('support_username','সাপোর্ট ইউজারনেম')}${saveBtn}</div>`;
      else if(p==='payment')B.innerHTML=`<h3 class="sec">⚡ পেমেন্ট সেটআপ</h3><div class="card">
        ${F('bkash_number','বিকাশ নাম্বার')}${F('nagad_number','নগদ নাম্বার')}
        ${F('manual_payment','ম্যানুয়াল পেমেন্ট (on/off)')}${F('auto_payment','অটো পেমেন্ট SMS (on/off)')}
        ${saveBtn}<p class="mut">অটো পেমেন্ট (SMS) Phase 2-তে আসবে।</p></div>`;
      else if(p==='refer')B.innerHTML=`<h3 class="sec">🎁 রেফার সেটিংস</h3><div class="card">
        ${F('refer_bonus','প্রতি রেফার বোনাস (৳)','number')}${F('order_commission','অর্ডার কমিশন %','number')}${saveBtn}</div>`;
      else if(p==='redeem')B.innerHTML=`<h3 class="sec">🎟 রিডিম কোড</h3><div class="card">
        <input id="rcCode" placeholder="কোড (খালি রাখলে auto)"><input id="rcAmt" type="number" placeholder="অ্যামাউন্ট ৳">
        <input id="rcMax" type="number" placeholder="কতবার ব্যবহার হবে" value="1">
        <button class="bigbtn" onclick="createRedeem()">কোড তৈরি করুন</button>
        ${st.redeem_codes.map(r=>`<div class="kv"><span>${esc(r.code)}</span><b>৳${r.amount} • ${r.used}/${r.max_use}</b></div>`).join('')}</div>`;
      else if(p==='banner')B.innerHTML=`<h3 class="sec">🖼 হোম ব্যানার</h3><div class="card">
        <input id="bnUrl" placeholder="ব্যানার ইমেজ লিংক"><input id="bnLink" placeholder="ক্লিক লিংক (optional)">
        <button class="bigbtn" onclick="addBanner()">ব্যানার যোগ করুন</button>
        ${st.banners.map(bn=>`<div class="kv"><span><img class="svc-logo" src="${esc(bn.image_url)}"></span>
          <button class="mini red" onclick="delBanner(${bn.id})">ডিলিট</button></div>`).join('')}</div>`;
      else if(p==='notice')B.innerHTML=`<h3 class="sec">📢 নোটিশ ম্যানেজ</h3><div class="card">
        <textarea id="ntText" placeholder="নোটিশ লিখুন"></textarea>
        <button class="bigbtn" onclick="addNotice()">নোটিশ পাঠান</button>
        ${st.notices.map(n=>`<div class="kv"><span>${esc(n.text)}</span><b>${esc(n.created.slice(0,10))}</b></div>`).join('')}</div>`;
      else if(p==='tickets')B.innerHTML=`<h3 class="sec">🎟 ইউজার টিকেট</h3>`+(st.tickets.length?st.tickets.map(t=>
        `<div class="card"><b>${esc(t.user_name)}</b> — ${esc(t.subject)} <span class="badge">${t.status}</span>
         <p>${esc(t.message)}</p>${t.reply?`<p class="mut">Reply: ${esc(t.reply)}</p>`:''}
         <div class="copyrow"><input id="tk${t.id}" placeholder="রিপ্লাই লিখুন">
         <button onclick="replyTicket(${t.id})">পাঠান</button></div></div>`).join(''):'<div class="card">কোনো টিকেট নেই</div>');
      else if(p==='miniapp')B.innerHTML=`<h3 class="sec">🚀 Mini App সেটআপ</h3><div class="card">
        <label class="lbl">Member Mini App লিংক</label>
        <div class="copyrow"><input id="maLink" readonly value="${location.origin}/?bot=${BOT}"><button onclick="copyVal('maLink')">কপি</button></div>
        <label class="lbl">Admin Panel লিংক (/admin)</label>
        <div class="copyrow"><input id="adLink" readonly value="${location.origin}/?bot=${BOT}&view=admin"><button onclick="copyVal('adLink')">কপি</button></div>
        <label class="lbl">Webhook URL</label>
        <div class="copyrow"><input id="whLink" readonly value="${location.origin}/webhook/${BOT}"><button onclick="copyVal('whLink')">কপি</button></div>
        <p class="mut">রিসেলার বট তৈরি হলে webhook ও মেনু বাটন automatic সেট হয়।</p></div>`;
      else if(p==='commands')B.innerHTML=`<h3 class="sec">⌨️ কমান্ড সেটিংস</h3><div class="card">
        <div class="kv"><span>/start</span><b>ওয়েলকাম + Open App</b></div>
        <div class="kv"><span>/admin</span><b>অ্যাডমিন প্যানেল (শুধু বট ওনার)</b></div></div>`;
      else B.innerHTML='<div class="card">Phase 2-তে আসবে</div>';
    }
  }catch(e){B.innerHTML='<div class="card">❌ '+esc(e.message)+'</div>'}
}
async function saveSettings(){
  const body={};document.querySelectorAll('[id^="set_"]').forEach(el=>body[el.id.slice(4)]=el.value);
  try{await post('/api/admin/settings',body);toast('✅ সেভ হয়েছে');await loadAll()}catch(e){toast(e.message)}
}
async function saveLogo(kind,id,inputId){
  try{await post('/api/admin/logo',{kind,id,logo_url:$(inputId).value});
    toast('🖼 লোগো সেট হয়েছে');await loadAll();adminPage(ADMIN_PAGE)}catch(e){toast('❌ '+e.message)}
}
async function providerSync(){
  toast('🔄 Sync হচ্ছে...');
  try{const d=await post('/api/admin/provider-sync',{provider_url:$('provUrl').value,provider_key:$('provKey').value});
    toast(`✅ Sync শেষ: নতুন ${d.added}, update ${d.updated}, off ${d.turned_off}`);
    await loadAll();adminPage('services')}catch(e){toast('❌ '+e.message)}
}
async function addService(){
  const cat=ADMIN_DATA.categories.find(c=>c.id==$('nsCat').value);
  try{await post('/api/admin/service-save',{name:$('nsName').value,cost:+$('nsCost').value,
    logo_url:$('nsLogo').value,cat_id:+$('nsCat').value,platform:cat?cat.platform:'other',active:true});
    toast('✅ সার্ভিস যোগ হয়েছে');await loadAll();adminPage('services')}catch(e){toast(e.message)}
}
async function toggleSvc(id,active){
  await post('/api/admin/service-toggle',{id,active:!!active});await loadAll();adminPage('services');
}
async function saveSvcPrice(id){
  const s=ADMIN_DATA.services.find(x=>x.id==id);const v=$('svcPrice'+id).value;
  await post('/api/admin/service-save',{...s,price_override:v===''?null:+v});
  toast('✅ দাম সেট হয়েছে');await loadAll();adminPage('services');
}
async function userBal(uid,sign){
  const amt=prompt(sign>0?'কত টাকা যোগ করবেন?':'কত টাকা কাটবেন?');if(!amt)return;
  await post('/api/admin/user-balance',{user_id:uid,amount:sign*Math.abs(+amt)});adminPage('users');
}
async function userBan(uid,banned){await post('/api/admin/user-ban',{user_id:uid,banned:!!banned});adminPage('users')}
async function depAction(id,action){try{await post('/api/admin/deposit-action',{deposit_id:id,action});
  toast('✅ '+action);adminPage('deposits')}catch(e){toast(e.message)}}
async function createRedeem(){const d=await post('/api/admin/redeem-create',
  {code:$('rcCode').value,amount:+$('rcAmt').value,max_use:+$('rcMax').value});
  toast('🎟 কোড: '+d.code);adminPage('redeem')}
async function addBanner(){await post('/api/admin/banner-add',{image_url:$('bnUrl').value,link:$('bnLink').value});
  toast('✅ ব্যানার যোগ হয়েছে');await loadAll();adminPage('banner')}
async function delBanner(id){await post('/api/admin/banner-delete',{id});await loadAll();adminPage('banner')}
async function addNotice(){await post('/api/admin/notice-add',{text:$('ntText').value});toast('📢 নোটিশ পাঠানো হয়েছে');adminPage('notice')}
async function replyTicket(id){await post('/api/admin/ticket-reply',{ticket_id:id,reply:$('tk'+id).value});toast('✅ রিপ্লাই গেছে');adminPage('tickets')}
/* ---------- MASTER ---------- */
async function openMaster(){
  if(ROLE!=='master')return toast('Master Owner demo login করুন');
  $('memberView').classList.add('hidden');$('adminView').classList.add('hidden');
  $('masterView').classList.remove('hidden');
  const d=await api('/api/master/bots');
  $('masterBots').innerHTML=d.bots.map(b=>`<div class="card">
    <b>${esc(b.name)}</b> <span class="badge ${b.active?'':'pending'}">${b.active?'ON':'OFF'}</span>
    <div class="kv"><span>Username</span><b>@${esc(b.username)}</b></div>
    <div class="kv"><span>ইউজার / অর্ডার</span><b>${b.users} / ${b.orders}</b></div>
    <div class="kv"><span>প্রফিট</span><b>৳${(+b.profit).toFixed(2)}</b></div>
    <div class="kv"><span>মেয়াদ</span><b>${esc(b.expiry||'—')}</b></div>
    <button class="mini" onclick="masterToggle(${b.id},${b.active?0:1})">${b.active?'OFF করুন':'ON করুন'}</button>
    <button class="mini blue" onclick="masterRenew(${b.id})">+৩০ দিন রিনিউ</button>
    <a class="mini" href="/?bot=${b.id}&view=admin">প্যানেল খুলুন</a>
    ${b.id!==1?`<button class="mini red" onclick="masterDelete(${b.id})">ডিলিট</button>`:''}
    </div>`).join('');
}
async function masterToggle(id,active){await post('/api/master/bot-toggle',{bot_id:id,active:!!active});openMaster()}
async function masterRenew(id){const d=await post('/api/master/bot-renew',{bot_id:id,days:30});
  toast('✅ মেয়াদ: '+d.expiry);openMaster()}
async function masterDelete(id){if(!confirm('বটটি ডিলিট করবেন? সব ডাটা মুছে যাবে।'))return;
  await post('/api/master/bot-delete',{bot_id:id});openMaster()}
/* init */
if(window.Telegram&&Telegram.WebApp){Telegram.WebApp.ready();Telegram.WebApp.expand()}
loadAll().catch(e=>toast(e.message));
