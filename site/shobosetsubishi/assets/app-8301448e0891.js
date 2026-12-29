
/* =====================================================================
   本番形式テスト（無料・#mocktest）
   - SITE_CONFIG.mockTest がある種だけ表示（II種のみ設定。III種・I種は非表示）
   - 過去問形式から分野の比率どおりに questionCount 問を出題し、minutes 分の制限時間で解く
   - 解答中は正解・解説を出さず、採点後に100点満点の得点・合否の目安・分野別の正答率を表示
   - 結果画面で得点の帯（fail / border / pass）に応じて有料の模擬問題・問題集・セットへ誘導
   - GA4: mocktest_start / mocktest_resume / mocktest_submit、promo_impression / promo_click
     （promo_slot=mocktest_bundle|mocktest_mock|mocktest_field、promo_variant=得点の帯）
   ===================================================================== */
(function(){
  const CFG=(window.SITE_CONFIG&&window.SITE_CONFIG.mockTest)||null;
  const STATE_KEY='shobo_mocktest_state_v1';
  const HIST_KEY='shobo_mocktest_history_v1';
  function enabled(){ return !!(CFG && CFG.questionCount>0 && CFG.minutes>0); }

  const card=document.getElementById('mode-mocktest-card');
  if(!enabled()){
    if(card) card.remove();
    const mtPage=document.getElementById('page-mocktest');
    if(mtPage) mtPage.remove();
    // #mocktest で直接来た場合はトップを表示する。URL の #mocktest は残す
    // （公開直後に古い設定ファイルが読まれた場合でも、自動の再読み込みでテストを開けるように）
    const _g=window.gotoPage;
    window.gotoPage=function(id,opts){
      if(id==='mocktest') return _g.call(this,'quiz-start',Object.assign({},opts,{skipHistory:true}));
      return _g.call(this,id,opts);
    };
    return;
  }
  if(card){
    card.hidden=false;
    const meta=card.querySelector('[data-mt-meta]');
    if(meta) meta.textContent='実践演習・一問一答と同じ問題｜'+CFG.questionCount+'問・'+CFG.minutes+'分・'+CFG.maxScore+'点満点';
  }
  document.querySelectorAll('[data-mt-title]').forEach(function(el){ el.textContent=CFG.title; });

  // 受験の解放条件: 一問一答・過去問形式・実践演習の合計で unlockAnswers 問以上解いていること
  const UNLOCK=Math.max(0,Number(CFG.unlockAnswers)||0);
  function answeredTotal(){
    try{ const u=getUserData(); return u&&u.answers?Object.keys(u.answers).length:0; }catch(_e){ return 0; }
  }
  function remainingToUnlock(){ return Math.max(0,UNLOCK-answeredTotal()); }
  function isUnlocked(){ return remainingToUnlock()===0; }
  function lockIcon(){ return '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="3" y="7" width="10" height="8" rx="2"/><path d="M5 7V5a3 3 0 016 0v2"/></svg>'; }
  // トップのカードを解放状態に合わせて更新（未解放ならクリックできない）
  function updateCard(){
    const c=document.getElementById('mode-mocktest-card');
    if(!c) return;
    const purpose=c.querySelector('.mode-purpose-v2');
    const arrow=c.querySelector('.mode-arrow-v2');
    const rest=remainingToUnlock();
    const locked=rest>0;
    c.classList.toggle('is-locked',locked);
    c.setAttribute('aria-disabled',locked?'true':'false');
    c.tabIndex=locked?-1:0;
    if(purpose){
      if(locked) purpose.innerHTML=lockIcon()+' あと'+rest+'問解くと受けられます';
      else purpose.textContent='合格点に届くか、本番形式で診断したい';
    }
    if(arrow) arrow.innerHTML=locked?lockIcon():'›';
  }
  const FIXED=!!CFG.fixedSet;
  const SET_ID=String(CFG.setId||'default');

  // 初回表示時のカード（問題データ・学習記録の読み込み後にも更新する）
  updateCard();
  document.addEventListener('DOMContentLoaded',function(){ setTimeout(updateCard,500); });

  // SPA の画面タイトル・SEO（ハッシュ #mocktest）
  try{
    PAGE_TITLES.mocktest=CFG.title;
    PAGE_SEO.mocktest=_pageSeo(
      CFG.title+'（'+CFG.questionCount+'問・'+CFG.minutes+'分）',
      '{exam}の実践演習・一問一答と同じ問題から、本番の筆記と同じ四肢択一（'+CFG.questionCount+'問・'+CFG.minutes+'分）で出題する無料の'+CFG.title+'。'+CFG.maxScore+'点満点の得点と合格点（'+CFG.passScore+'点）に届くか、分野別の正答率がわかります。',
      '/#mocktest','#mocktest'
    );
  }catch(_e){}

  function lsGet(k){ try{ const v=localStorage.getItem(k); return v?JSON.parse(v):null; }catch(_e){ return null; } }
  function lsSet(k,v){ try{ localStorage.setItem(k,JSON.stringify(v)); }catch(_e){} }
  function lsDel(k){ try{ localStorage.removeItem(k); }catch(_e){} }
  function ga(name,params){ try{ if(typeof window.gtag==='function') window.gtag('event',name,params||{}); }catch(_e){} }
  function root(){ return document.getElementById('mt-root'); }
  function pageActive(){ const p=document.getElementById('page-mocktest'); return !!(p&&p.classList.contains('active')); }
  function limitMs(){ return CFG.minutes*60000; }
  function fieldName(id){ const f=FIELDS.find(x=>x.id===id); return f?f.name:(id||'—'); }
  function yen(n){ return '¥'+Number(n).toLocaleString('ja-JP'); }

  const mt={view:'intro',qs:[],answers:[],flags:[],idx:0,usedMs:0,lastTick:0,timer:null,startedAt:0,result:null,paletteOpen:false};

  // ---- 出題 ----
  function pool(){
    const all=(typeof QUESTIONS!=='undefined'&&Array.isArray(QUESTIONS))?QUESTIONS:[];
    return all.filter(q=>q&&Array.isArray(q.opts)&&q.opts.length>1&&typeof q.ans==='number'&&!isCsvPracticePoolQuestion(q));
  }
  // 分野ごとの出題数（最大剰余法で questionCount 問を各分野の過去問形式の比率に配分）
  function fieldQuota(p,n){
    const by={};
    p.forEach(q=>{ (by[q.field]=by[q.field]||[]).push(q); });
    const ids=FIELDS.map(f=>f.id).filter(id=>by[id]).concat(Object.keys(by).filter(id=>!FIELDS.some(f=>f.id===id)));
    const qs=ids.map(id=>{ const exact=n*by[id].length/p.length; return {id,n:Math.floor(exact),rem:exact-Math.floor(exact)}; });
    let left=n-qs.reduce((a,b)=>a+b.n,0);
    qs.slice().sort((a,b)=>b.rem-a.rem).forEach(q=>{ if(left>0){ q.n++; left--; } });
    return {by,qs};
  }
  // 固定セット用: setId から決まる乱数（同じ setId なら全員・毎回同じ並び）
  function seededRandom(seed){
    let h=1779033703^seed.length;
    for(let i=0;i<seed.length;i++){ h=Math.imul(h^seed.charCodeAt(i),3432918353); h=h<<13|h>>>19; }
    let a=h>>>0;
    return function(){
      a=a+0x6D2B79F5|0;
      let t=Math.imul(a^a>>>15,1|a);
      t=t+Math.imul(t^t>>>7,61|t)^t;
      return ((t^t>>>14)>>>0)/4294967296;
    };
  }
  function seededShuffle(arr,rnd){
    const a=arr.slice();
    for(let i=a.length-1;i>0;i--){ const j=Math.floor(rnd()*(i+1)); [a[i],a[j]]=[a[j],a[i]]; }
    return a;
  }
  // 難易度（★1〜5）ごとの出題数の設定（levelMix）。合計が問題数と違うときは比率として扱う
  const LEVEL_MIX=(function(){
    const m=CFG.levelMix&&typeof CFG.levelMix==='object'?CFG.levelMix:{};
    return Object.keys(m).map(k=>({lv:Number(k),n:Number(m[k])})).filter(x=>x.lv>=1&&x.lv<=5&&x.n>0).sort((a,b)=>b.lv-a.lv);
  })();
  function qLevel(q){ const v=Number(q&&q.level); return v>=1&&v<=5?v:3; }
  // 最大剰余法で total を weights の比率に配分する
  function apportion(total,weights){
    const sum=weights.reduce((a,b)=>a+b,0);
    if(!sum||total<=0) return weights.map(()=>0);
    const ex=weights.map(w=>total*w/sum), out=ex.map(Math.floor);
    let left=total-out.reduce((a,b)=>a+b,0);
    ex.map((e,i)=>({i,r:e-Math.floor(e)})).sort((a,b)=>b.r-a.r).forEach(x=>{ if(left>0){ out[x.i]++; left--; } });
    return out;
  }
  // 分野ごとの出題数（qs）を守りつつ、難易度ごとの出題数を levelMix に近づける。
  // 足りない難易度は、同じ分野の次に難しい問題で補う。
  function levelPlan(by,qs,n){
    const targets=apportion(n,LEVEL_MIX.map(x=>x.n));
    const plan={}; // plan[field][lv]=出題数
    const room={};  // 分野ごとの残り枠
    qs.forEach(qt=>{ plan[qt.id]={}; room[qt.id]=qt.n; });
    const avail=(id,lv)=>by[id].filter(q=>qLevel(q)===lv).length-(plan[id][lv]||0);
    LEVEL_MIX.forEach((m,i)=>{
      let want=targets[i];
      const share=apportion(want,qs.map(qt=>qt.n));
      qs.forEach((qt,j)=>{
        const k=Math.min(share[j],room[qt.id],avail(qt.id,m.lv));
        if(k>0){ plan[qt.id][m.lv]=(plan[qt.id][m.lv]||0)+k; room[qt.id]-=k; want-=k; }
      });
      // 割り当てきれなかった分は、枠と問題が残っている分野へ
      while(want>0){
        const cand=qs.filter(qt=>room[qt.id]>0&&avail(qt.id,m.lv)>0).sort((a,b)=>room[b.id]-room[a.id])[0];
        if(!cand) break;
        plan[cand.id][m.lv]=(plan[cand.id][m.lv]||0)+1; room[cand.id]--; want--;
      }
    });
    // 残りの枠は、その分野の難しい問題から順に埋める
    qs.forEach(qt=>{
      for(let lv=5;lv>=1&&room[qt.id]>0;lv--){
        const k=Math.min(room[qt.id],avail(qt.id,lv));
        if(k>0){ plan[qt.id][lv]=(plan[qt.id][lv]||0)+k; room[qt.id]-=k; }
      }
    });
    return plan;
  }
  function pickQuestions(){
    const p=pool();
    const n=Math.min(CFG.questionCount,p.length);
    const {by,qs}=fieldQuota(p,n);
    const out=[];
    const rnd=FIXED?seededRandom(SET_ID):null;
    const shuffle=arr=>FIXED?seededShuffle(arr,rnd):shuffleArray(arr);
    const plan=LEVEL_MIX.length?levelPlan(by,qs,n):null;
    // 本番と同じく分野（公式テキストの章）順に並べ、分野内は問題番号順
    qs.forEach(qt=>{
      const src=by[qt.id].slice().sort((a,b)=>String(a.id).localeCompare(String(b.id)));
      let picked;
      if(plan){
        picked=[];
        Object.keys(plan[qt.id]).map(Number).sort((a,b)=>b-a).forEach(lv=>{
          picked.push(...shuffle(src.filter(q=>qLevel(q)===lv)).slice(0,plan[qt.id][lv]));
        });
      }else{
        picked=shuffle(src).slice(0,qt.n);
      }
      picked.sort((a,b)=>(a.num||0)-(b.num||0)||String(a.id).localeCompare(String(b.id)));
      out.push(...picked);
    });
    return out;
  }

  // ---- 途中保存・再開 ----
  function save(){
    if(mt.view!=='exam') return;
    lsSet(STATE_KEY,{v:1,ids:mt.qs.map(q=>q.id),answers:mt.answers,flags:mt.flags,idx:mt.idx,usedMs:Math.round(mt.usedMs),startedAt:mt.startedAt});
  }
  function loadSaved(){
    const s=lsGet(STATE_KEY);
    if(!s||!Array.isArray(s.ids)||!s.ids.length) return null;
    const qs=s.ids.map(id=>findQuestionById(id)).filter(Boolean);
    if(qs.length!==s.ids.length) return null;
    if(!(Number(s.usedMs)<limitMs())) return null;
    return {
      qs,
      answers:qs.map((_,i)=>(Array.isArray(s.answers)&&typeof s.answers[i]==='number')?s.answers[i]:null),
      flags:qs.map((_,i)=>!!(Array.isArray(s.flags)&&s.flags[i])),
      idx:Math.min(Math.max(0,Number(s.idx)||0),qs.length-1),
      usedMs:Number(s.usedMs)||0,
      startedAt:Number(s.startedAt)||Date.now()
    };
  }
  function history(){ const h=lsGet(HIST_KEY); return Array.isArray(h)?h:[]; }
  // 固定セットの受験回数（この端末）
  function attemptsOfSet(){ return history().filter(h=>h&&h.setId===SET_ID).length; }

  // ---- 時間 ----
  // 画面を開いている間だけ時間を数える（閉じている間・別画面にいる間は止まる）。
  function startTimer(){
    stopTimer();
    mt.lastTick=Date.now();
    mt.timer=setInterval(tick,1000);
  }
  function stopTimer(){
    if(mt.timer) clearInterval(mt.timer);
    mt.timer=null;
    mt.lastTick=0;
  }
  let _saveCounter=0;
  function tick(){
    const now=Date.now();
    if(mt.view!=='exam'||!pageActive()){ stopTimer(); return; }
    if(document.hidden){ mt.lastTick=now; return; }
    if(mt.lastTick) mt.usedMs+=Math.min(Math.max(0,now-mt.lastTick),5000);
    mt.lastTick=now;
    updateClock();
    if((++_saveCounter)%10===0) save();
    if(mt.usedMs>=limitMs()) submit('timeup');
  }
  function fmtRemain(ms){
    const s=Math.max(0,Math.ceil(ms/1000));
    const h=Math.floor(s/3600), m=Math.floor(s%3600/60), sec=s%60;
    return (h?h+':'+String(m).padStart(2,'0'):String(m))+':'+String(sec).padStart(2,'0');
  }
  function updateClock(){
    const el=document.getElementById('mt-clock');
    if(!el) return;
    const remain=limitMs()-mt.usedMs;
    el.textContent='残り '+fmtRemain(remain);
    el.classList.toggle('mt-clock--warn',remain<=10*60000);
  }

  // ---- 画面: 未解放 ----
  function renderLocked(){
    document.body.classList.remove('is-solving');
    const done=answeredTotal(), rest=remainingToUnlock();
    root().innerHTML=`
      <h2 class="page-title">${escapeHTML(CFG.title)}<span class="mt-free-tag">無料</span></h2>
      <div class="page-sub">実践演習・一問一答と同じ問題を、本番の筆記と同じ四肢択一（${CFG.questionCount}問・${CFG.minutes}分）で解き、合格点（${CFG.passScore}点）に届くかを診断します。</div>
      <div class="mt-locked">
        <p class="mt-locked-title">${lockIcon()} あと${rest}問解くと受けられます</p>
        <p class="mt-locked-text">${escapeHTML(CFG.title)}は、一問一答・過去問形式・実践演習で合計${UNLOCK}問以上解いた方が受けられます（現在 ${done}問）。基礎を一通り固めてから受けると、より正確に実力を測れます。</p>
        <div class="mt-locked-bar" role="progressbar" aria-valuemin="0" aria-valuemax="${UNLOCK}" aria-valuenow="${Math.min(done,UNLOCK)}"><span style="width:${Math.min(100,Math.round(done/UNLOCK*100))}%"></span></div>
        <div class="score-btns">
          <button type="button" class="btn-primary" onclick="startIchimondou()">一問一答で解く</button>
          <button type="button" class="btn-ghost" onclick="gotoPage('past-config')">過去問形式の問題を解く</button>
          <button type="button" class="btn-ghost" onclick="gotoPage('orig')">実践演習を解く</button>
        </div>
      </div>`;
  }

  // ---- 画面: 説明 ----
  function renderIntro(){
    mt.view='intro';
    // 未解放で、解答途中のテストも無いとき: 開始ボタンの代わりに解放条件を案内する
    if(!isUnlocked()&&!loadSaved()){ renderLocked(); return; }
    document.body.classList.remove('is-solving');
    const saved=loadSaved();
    const p=pool();
    const n=Math.min(CFG.questionCount,p.length);
    const {qs}=fieldQuota(p,n);
    const pp=n?CFG.maxScore/n:0;
    const dist=qs.map(q=>escapeHTML(fieldName(q.id))+' '+q.n+'問').join('・');
    const hist=history().slice(-5).reverse();
    let resumeHtml='';
    if(saved){
      const answered=saved.answers.filter(a=>a!=null).length;
      resumeHtml=`<div class="mt-resume">
        <p class="mt-resume-text">解答途中のテストがあります（${answered} / ${saved.qs.length}問 解答済み・残り${fmtRemain(limitMs()-saved.usedMs)}）。</p>
        <div class="score-btns">
          <button type="button" class="btn-primary" onclick="mtResume()">続きから再開する</button>
          <button type="button" class="btn-ghost" onclick="mtDiscardAndStart()">破棄して新しく始める</button>
        </div>
      </div>`;
    }
    const histHtml=hist.length?`<div class="mt-history">
        <div class="section-label">これまでの結果（この端末）</div>
        <ul class="mt-history-list">${hist.map(h=>{
          const d=new Date(h.date);
          const ok=h.score>=CFG.passScore;
          return `<li><span class="mt-history-date">${d.getMonth()+1}/${d.getDate()}</span><span class="mt-history-score ${ok?'is-pass':'is-fail'}">${h.score}点</span><span class="mt-history-verdict">${ok?'合格点以上':'合格点未満'}</span></li>`;
        }).join('')}</ul>
      </div>`:'';
    root().innerHTML=`
      <h2 class="page-title">${escapeHTML(CFG.title)}<span class="mt-free-tag">無料</span></h2>
      <div class="page-sub">本番の筆記と同じ四肢択一（${CFG.questionCount}問・${CFG.minutes}分）で、合格点（${CFG.passScore}点）に届くかを診断します。</div>
      <dl class="mt-facts">
        <div><dt>出題元</dt><dd>実践演習・一問一答と同じ問題</dd></div>
        <div><dt>問題数</dt><dd>${FIXED?`${n}問（全員共通）`:`${n}問（毎回ちがう組み合わせ）`}</dd></div>
        <div><dt>分野の内訳</dt><dd>${dist}</dd></div>
        <div><dt>制限時間</dt><dd>${CFG.minutes}分</dd></div>
        <div><dt>配点</dt><dd>1問${Number.isInteger(pp)?pp:pp.toFixed(1)}点・${CFG.maxScore}点満点</dd></div>
        <div><dt>合格の目安</dt><dd>${CFG.passScore}点以上</dd></div>
      </dl>
      <ul class="mt-notes">
        <li>解いている間は正解・解説を表示しません。採点後にまとめて確認できます。</li>
        <li>前の問題に戻って解答を変えられます。迷った問題には「見直し」の印を付けられます。</li>
        <li>途中で画面を閉じても、この端末に保存され、続きから再開できます（閉じている間は時間を数えません）。</li>
        ${FIXED?'<li>何度受けても同じ問題です。2回目以降は、点数が実力より高く出やすくなります。</li>':''}
      </ul>
      ${resumeHtml||`<div class="score-btns"><button type="button" class="btn-primary mt-start-btn" onclick="mtStart()">テストを始める</button></div>`}
      ${histHtml}`;
  }

  // ---- 画面: 解答 ----
  function renderExam(){
    document.body.classList.add('is-solving');
    const q=mt.qs[mt.idx], n=mt.qs.length;
    if(!q){ renderIntro(); return; }
    const answered=mt.answers.filter(a=>a!=null).length;
    const picked=mt.answers[mt.idx];
    const isLast=mt.idx===n-1;
    root().innerHTML=`
      <div class="mt-bar" id="mt-bar">
        <span class="mt-clock" id="mt-clock"></span>
        <span class="mt-progress">解答 ${answered} / ${n}</span>
        <button type="button" class="btn-ghost mt-bar-btn" onclick="mtTogglePalette()" aria-expanded="${mt.paletteOpen?'true':'false'}" aria-controls="mt-palette">問題一覧</button>
        <button type="button" class="btn-primary mt-bar-btn" onclick="mtConfirmSubmit()">採点する</button>
      </div>
      <div class="mt-palette" id="mt-palette"${mt.paletteOpen?'':' hidden'}>
        <div class="mt-palette-legend"><span class="mt-lg mt-lg--done">解答済み</span><span class="mt-lg mt-lg--flag">見直し</span><span class="mt-lg">未解答</span></div>
        <div class="mt-palette-grid">${mt.qs.map((_,i)=>{
          const cls=['mt-pal-btn'];
          if(mt.answers[i]!=null) cls.push('is-done');
          if(mt.flags[i]) cls.push('is-flag');
          if(i===mt.idx) cls.push('is-current');
          return `<button type="button" class="${cls.join(' ')}" onclick="mtGo(${i})" aria-label="問${i+1}${mt.answers[i]!=null?'（解答済み）':'（未解答）'}${mt.flags[i]?'（見直し）':''}">${i+1}</button>`;
        }).join('')}</div>
      </div>
      <div class="q-card">
        <div class="mt-qhead">
          <span class="mt-qnum">問${mt.idx+1}<span class="mt-qnum-total"> / ${n}</span></span>
          <span class="q-meta-item q-meta-field"><span class="q-meta-label">${escapeHTML(fieldName(q.field))}</span></span>
          <label class="mt-flag"><input type="checkbox" ${mt.flags[mt.idx]?'checked':''} onchange="mtToggleFlag(this.checked)"> 見直し</label>
        </div>
        <div class="q-text" id="mt-qtext"></div>
      </div>
      <div class="opts-list" role="radiogroup" aria-label="選択肢">${q.opts.map((o,i)=>
        `<div class="opt mt-opt${picked===i?' is-selected':''}" role="radio" tabindex="0" aria-checked="${picked===i?'true':'false'}" onclick="mtPick(${i})" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();mtPick(${i});}"><span class="opt-num">${i+1}</span><span>${o}</span></div>`
      ).join('')}</div>
      <div class="mt-nav">
        <button type="button" class="btn-ghost" onclick="mtGo(${mt.idx-1})"${mt.idx===0?' disabled':''}>← 前へ</button>
        ${isLast
          ?`<button type="button" class="btn-primary" onclick="mtConfirmSubmit()">採点する</button>`
          :`<button type="button" class="btn-primary" onclick="mtGo(${mt.idx+1})">次へ →</button>`}
      </div>
      <p class="mt-key-hint">キーボード: 1〜${q.opts.length} で選択、← → で移動</p>`;
    document.getElementById('mt-qtext').textContent=formatExamQuestionBodyText(q.text||'');
    const nav=document.querySelector('.topnav');
    const bar=document.getElementById('mt-bar');
    if(bar&&nav) bar.style.top=(nav.getBoundingClientRect().height||0)+'px';
    updateClock();
  }

  function begin(state){
    mt.qs=state.qs; mt.answers=state.answers; mt.flags=state.flags; mt.idx=state.idx;
    mt.usedMs=state.usedMs; mt.startedAt=state.startedAt; mt.result=null; mt.view='exam'; mt.paletteOpen=false;
    save();
    renderExam();
    window.scrollTo(0,0);
    startTimer();
  }
  window.mtStart=function(){
    if(!isUnlocked()){ renderLocked(); return; }
    const qs=pickQuestions();
    if(!qs.length){ alert('出題できる問題がありません。'); return; }
    lsDel(STATE_KEY);
    begin({qs,answers:qs.map(()=>null),flags:qs.map(()=>false),idx:0,usedMs:0,startedAt:Date.now()});
    ga('mocktest_start',{question_count:qs.length,minutes:CFG.minutes});
  };
  window.mtResume=function(){
    const s=loadSaved();
    if(!s){ window.mtStart(); return; }
    begin(s);
    ga('mocktest_resume',{answered:s.answers.filter(a=>a!=null).length});
  };
  window.mtDiscardAndStart=function(){
    if(!confirm('解答途中のテストを破棄して、新しい問題で始めますか？')) return;
    lsDel(STATE_KEY);
    window.mtStart();
  };
  window.mtPick=function(i){
    if(mt.view!=='exam') return;
    mt.answers[mt.idx]=i;
    save();
    renderExam();
  };
  window.mtGo=function(i){
    if(mt.view!=='exam'||i<0||i>=mt.qs.length) return;
    mt.idx=i;
    save();
    renderExam();
    window.scrollTo({top:0,behavior:'instant'});
  };
  window.mtToggleFlag=function(on){
    if(mt.view!=='exam') return;
    mt.flags[mt.idx]=!!on;
    save();
    renderExam();
  };
  window.mtTogglePalette=function(){
    mt.paletteOpen=!mt.paletteOpen;
    renderExam();
  };
  window.mtConfirmSubmit=function(){
    if(mt.view!=='exam') return;
    const blank=mt.answers.filter(a=>a==null).length;
    const flagged=mt.flags.filter(Boolean).length;
    const parts=[];
    if(blank) parts.push('未解答が'+blank+'問');
    if(flagged) parts.push('見直しの印が'+flagged+'問');
    const msg=parts.length?parts.join('、')+'あります。採点しますか？（未解答は不正解になります）':'採点しますか？';
    if(!confirm(msg)) return;
    submit('manual');
  };

  // ---- 採点 ----
  function submit(reason){
    if(mt.view!=='exam') return;
    stopTimer();
    const n=mt.qs.length;
    let correct=0, answered=0;
    const byField={};
    mt.qs.forEach((q,i)=>{
      const a=mt.answers[i];
      const f=byField[q.field]=byField[q.field]||{id:q.field,total:0,correct:0};
      f.total++;
      if(a!=null) answered++;
      if(a===q.ans){ correct++; f.correct++; }
    });
    const score=n?Math.round(correct*CFG.maxScore/n):0;
    const fields=FIELDS.map(f=>byField[f.id]).filter(Boolean)
      .concat(Object.values(byField).filter(f=>!FIELDS.some(x=>x.id===f.id)));
    fields.forEach(f=>{ f.pct=f.total?Math.round(f.correct/f.total*100):0; });
    const weakest=fields.slice().sort((a,b)=>a.pct-b.pct||b.total-a.total)[0]||null;
    const usedMin=Math.max(1,Math.round(mt.usedMs/60000));
    mt.result={score,correct,answered,total:n,fields,weakest:weakest?weakest.id:'',reason,usedMin,date:Date.now()};
    mt.view='result';
    lsDel(STATE_KEY);
    const h=history(); h.push({date:mt.result.date,score,correct,total:n,setId:SET_ID}); lsSet(HIST_KEY,h.slice(-20));
    mt.result.attempt=FIXED?attemptsOfSet():1;

    // 学習記録（ダッシュボード・復習に反映）
    try{
      const u=getUserData();
      if(u){
        const now=Date.now();
        const per=answered?mt.usedMs/1000/answered:0;
        mt.qs.forEach((q,i)=>{
          const a=mt.answers[i];
          if(a==null) return;
          u.answers[q.id]={ans:a,time:per,date:now};
          bumpDailyAnswerAttemptCount(u);
          saveAnswerToSupabase(q,a,a===q.ans,per);
        });
        u.sessions=u.sessions||[];
        u.sessions.push({date:now,correct,total:n,pct:n?Math.round(correct/n*100):0,mode:'mock'});
        saveUser(u);
      }
    }catch(_e){}

    ga('mocktest_submit',{score,passed:score>=CFG.passScore?1:0,correct,answered,total:n,minutes_used:usedMin,reason,attempt:mt.result.attempt,set_id:FIXED?SET_ID:'random'});
    document.body.classList.remove('is-solving');
    renderResult(true);
    window.scrollTo(0,0);
  }

  function band(score){
    if(score<CFG.passScore) return 'fail';
    if(score<CFG.passScore+10) return 'border';
    return 'pass';
  }

  function ctaHtml(r){
    const api=window.__paidPromo;
    if(!api) return '';
    const b=band(r.score);
    const bundle=api.getPaidBundleConfig();
    const mock=api.getPaidMockExamConfig();
    const field=api.getPaidFieldQuizConfig();
    const pp=r.total?CFG.maxScore/r.total:1;
    const weakName=r.weakest?fieldName(r.weakest):'';
    let lead='';
    if(b==='fail'){
      const gap=CFG.passScore-r.score;
      lead=`合格点（${CFG.passScore}点）まで<strong>あと${gap}点（${Math.ceil(gap/pp)}問）</strong>です。`
        +(weakName?`正答率が最も低かった「${escapeHTML(weakName)}」を分野別問題集で補強し、`:'弱点の分野を分野別問題集で補強し、')
        +`本番前に<strong>有料の模擬問題3回分</strong>で${CFG.passScore}点を超えるか確かめましょう。`;
    }else if(FIXED&&r.attempt>=2){
      lead=`${b==='border'?'合格点付近です。':'合格圏です。'}ただし、同じ問題を解き直した点数です。`
        +`<strong>初めて見る問題でも${CFG.passScore}点を取れるか</strong>、本番想定の有料の模擬問題3回分で確かめましょう。`;
    }else if(b==='border'){
      lead=`合格点付近です。ただし、解いたことのある問題も含まれます。`
        +`<strong>初めて見る問題でも${CFG.passScore}点を取れるか</strong>、本番想定の有料の模擬問題3回分で確かめましょう。`;
    }else{
      lead=`合格圏です。ただし、解いたことのある問題も含まれます。`
        +`<strong>初めて見る問題でも同じ点を取れるか</strong>、本番想定の有料の模擬問題3回分で仕上げましょう。`;
    }
    const blocks=[];
    function strip(kind,html){ blocks.push({kind,html}); }
    const oc=kind=>({onclick:`trackPromoClick('mocktest_${kind}','${b}')`});
    const mockHtml=mock.items.length?api.paidMockStripListHtml(mock.items,oc('mock')):'';
    const fieldHtml=field.items.length?api.paidMockStripListHtml(field.items,oc('field')):'';
    const bundleHtml=bundle?api.paidBundleStripHtml(bundle,oc('bundle')):'';
    if(b==='fail'){
      if(bundleHtml) strip('bundle',bundleHtml);
      if(fieldHtml) strip('field',fieldHtml);
      if(mockHtml) strip('mock',mockHtml);
    }else{
      if(mockHtml) strip('mock',mockHtml);
      if(bundleHtml) strip('bundle',bundleHtml);
      else if(fieldHtml) strip('field',fieldHtml);
    }
    if(!blocks.length) return '';
    setTimeout(function(){ blocks.forEach(x=>api.trackPromo('impression','mocktest_'+x.kind,b)); },0);
    return `<div class="mt-cta">
      <p class="score-paid-mock-lead">${lead}</p>
      <div class="score-paid-mock-list">${blocks.map(x=>x.html).join('')}</div>
      <p class="paid-mock-note">※ note で販売する有料コンテンツです。サイト内の無料演習とは別商品です。</p>
    </div>`;
  }

  function renderResult(fresh){
    const r=mt.result;
    if(!r){ mt.view='intro'; renderIntro(); return; }
    document.body.classList.remove('is-solving');
    const b=band(r.score);
    const diff=r.score-CFG.passScore;
    const verdict=diff>=0
      ?`合格点（${CFG.passScore}点）を<strong>${diff}点</strong>上回りました`
      :`合格点（${CFG.passScore}点）まで<strong>あと${-diff}点</strong>です`;
    const wrongCount=r.total-r.correct;
    const fieldRows=r.fields.map(f=>`
      <div class="mt-field-row${f.id===r.weakest&&r.fields.length>1?' is-weak':''}">
        <div class="mt-field-name">${escapeHTML(fieldName(f.id))}${f.id===r.weakest&&r.fields.length>1?'<span class="mt-weak-tag">最も低い分野</span>':''}</div>
        <div class="mt-field-bar"><span style="width:${f.pct}%"></span></div>
        <div class="mt-field-val">${f.correct} / ${f.total}問（${f.pct}%）</div>
      </div>`).join('');
    const reviewItems=mt.qs.map((q,i)=>{
      const a=mt.answers[i];
      const ok=a===q.ans;
      const mine=a==null?'未解答':(a+1)+'. '+q.opts[a];
      return `<details class="mt-review-item ${ok?'is-ok':'is-ng'}">
        <summary><span class="mt-review-mark">${ok?'○':'×'}</span><span class="mt-review-num">問${i+1}</span><span class="mt-review-text">${escapeHTML(String(q.text||'').slice(0,46))}…</span></summary>
        <div class="mt-review-body">
          <div class="q-text">${escapeHTML(formatExamQuestionBodyText(q.text||''))}</div>
          <p class="mt-review-ans"><span>あなたの解答</span>${mine}</p>
          <p class="mt-review-ans"><span>正解</span>${q.ans+1}. ${q.opts[q.ans]}</p>
          <div class="exp-text">${q.exp||''}</div>
        </div>
      </details>`;
    }).join('');
    root().innerHTML=`
      <h2 class="page-title">${escapeHTML(CFG.title)}の結果</h2>
      <div class="mt-score-card mt-score-card--${b}">
        <div class="mt-score-num">${r.score}<span>点 / ${CFG.maxScore}点</span></div>
        <div class="mt-verdict">${verdict}</div>
        <div class="mt-score-sub">正解 ${r.correct} / ${r.total}問・未解答 ${r.total-r.answered}問・解答時間 ${r.usedMin}分</div>
        ${r.reason==='timeup'?`<div class="mt-score-sub">制限時間（${CFG.minutes}分）になったため、自動で採点しました。</div>`:''}
        ${(FIXED&&r.attempt>=2)?`<div class="mt-score-sub">${r.attempt}回目の受験です。同じ問題のため、点数は実力より高く出やすくなります。</div>`:''}
      </div>
      <div class="section-label">分野別の正答率</div>
      <div class="mt-fields">${fieldRows}</div>
      ${ctaHtml(r)}
      <div class="score-btns mt-result-btns">
        ${wrongCount?`<button type="button" class="btn-primary" onclick="mtRetryWrong()">間違えた${wrongCount}問を復習する</button>`:''}
        <button type="button" class="btn-ghost" onclick="mtAgain()">${FIXED?`もう一度受ける（同じ${r.total}問）`:`もう一度受ける（別の${r.total}問）`}</button>
      </div>
      <details class="score-q-accordion mt-review">
        <summary class="score-q-accordion-summary">
          <span class="score-q-accordion-title">解答と解説</span>
          <span class="score-q-accordion-meta">全${r.total}問</span>
          <span class="score-q-accordion-chevron" aria-hidden="true">▼</span>
        </summary>
        <div class="mt-review-list">${reviewItems}</div>
      </details>`;
  }

  window.mtAgain=function(){
    mt.result=null; mt.view='intro';
    window.mtStart();
  };
  window.mtRetryWrong=function(){
    const wrong=mt.qs.filter((q,i)=>mt.answers[i]!==q.ans);
    if(!wrong.length) return;
    syncMissionPopupBaseline();
    showNextBtn(false,null);
    quizState.queue=wrong.slice();
    quizState.idx=0;
    quizState.sessionResults=[];
    quizState.scoreReplayMode=false;
    quizState.fromReview=false;
    quizState.mode='past';
    gotoPage('quiz');
    renderQ();
  };

  // ---- 画面遷移 ----
  function onShow(){
    if(mt.view==='exam'){ renderExam(); startTimer(); return; }
    if(mt.view==='result'&&mt.result){ renderResult(); return; }
    renderIntro();
  }
  const _goto=window.gotoPage;
  window.gotoPage=function(id,opts){
    if(id!=='mocktest'&&mt.view==='exam'){ save(); stopTimer(); }
    // 結果画面から離れたら、次に開いたときは説明画面（これまでの結果つき）から始める
    if(id!=='mocktest'&&mt.view==='result'){ mt.view='intro'; mt.result=null; }
    const r=_goto.apply(this,arguments);
    if(id==='mocktest') onShow();
    if(id==='quiz-start') updateCard();
    return r;
  };
  document.addEventListener('visibilitychange',function(){
    if(mt.view!=='exam') return;
    if(document.hidden) save();
    else mt.lastTick=Date.now();
  });
  window.addEventListener('pagehide',function(){ if(mt.view==='exam') save(); });

  // キーボード: 1〜9 で選択、← → で前後
  document.addEventListener('keydown',function(e){
    if(mt.view!=='exam'||!pageActive()) return;
    const t=e.target;
    if(t&&(t.tagName==='TEXTAREA'||t.tagName==='INPUT'||t.isContentEditable)) return;
    if(e.altKey||e.ctrlKey||e.metaKey) return;
    const n=parseQuizOptionKey(e);
    const q=mt.qs[mt.idx];
    if(n!=null&&q&&n<=q.opts.length){ e.preventDefault(); window.mtPick(n-1); return; }
    if(e.key==='ArrowRight'){ e.preventDefault(); window.mtGo(mt.idx+1); return; }
    if(e.key==='ArrowLeft'){ e.preventDefault(); window.mtGo(mt.idx-1); }
  },true);

  // 通常の採点結果画面に、本番形式テストへの1行導線を出す
  const _showScore=window.showScore;
  window.showScore=function(){
    const r=_showScore.apply(this,arguments);
    try{
      const wrap=document.getElementById('score-paid-mock-wrap');
      if(wrap&&!document.getElementById('score-mocktest-link')){
        const p=document.createElement('p');
        p.id='score-mocktest-link';
        p.className='mt-score-link';
        wrap.parentNode.insertBefore(p,wrap);
      }
      const link=document.getElementById('score-mocktest-link');
      if(link){
        const rest=remainingToUnlock();
        link.innerHTML=rest>0
          ?`<span class="mt-score-link-locked">あと${rest}問解くと、${CFG.questionCount}問・${CFG.minutes}分の${escapeHTML(CFG.title)}（無料）が受けられます</span>`
          :`<a href="#mocktest" onclick="event.preventDefault();gotoPage('mocktest')">本番形式の${escapeHTML(CFG.title)}（無料・${CFG.questionCount}問・${CFG.minutes}分）で、合格点に届くか測る →</a>`;
      }
    }catch(_e){}
    return r;
  };
})();
