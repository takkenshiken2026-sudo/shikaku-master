

// ===== GAMIFICATION ENGINE =====

// --- Level definitions ---
const LEVELS = [
  {lv:1,  label:'はじめの一歩',    min:0},
  {lv:2,  label:'20問チャレンジ',  min:20},
  {lv:3,  label:'50問チャレンジ',  min:50},
  {lv:4,  label:'100問達成',       min:100},
  {lv:5,  label:'180問達成',       min:180},
  {lv:6,  label:'280問達成',       min:280},
  {lv:7,  label:'400問達成',       min:400},
  {lv:8,  label:'550問達成',       min:550},
  {lv:9,  label:'750問達成',       min:750},
  {lv:10, label:'1000問達成',      min:1000},
  {lv:11, label:'1300問達成',      min:1300},
  {lv:12, label:'1700問達成',      min:1700},
  {lv:13, label:'2200問達成',      min:2200},
  {lv:14, label:'2800問達成',      min:2800},
  {lv:15, label:'3500問達成',      min:3500},
];

function tip(text){ return `<span class="tip-wrap"><span class="tip-icon">?</span><span class="tip-box">${text}</span></span>`; }

function getLevel(totalAnswered){
  for(let i=LEVELS.length-1;i>=0;i--){
    if(totalAnswered>=LEVELS[i].min) return LEVELS[i];
  }
  return LEVELS[0];
}
function getLevelNext(totalAnswered){
  const cur=getLevel(totalAnswered);
  return LEVELS.find(l=>l.lv===cur.lv+1)||null;
}

// --- Badge definitions ---
const BADGE_DEFS = [
  {id:'first_answer',   icon:'play',     name:'はじめの一問',      desc:'初めて1問解答'},
  {id:'first_correct',  icon:'check',    name:'初正解',            desc:'初めて正解'},
  {id:'total10',        icon:'stack',    name:'10問達成',          desc:'累計10問解答'},
  {id:'total50',        icon:'stack',    name:'50問達成',          desc:'累計50問解答'},
  {id:'total100',       icon:'stack',    name:'100問達成',         desc:'累計100問解答'},
  {id:'total200',       icon:'stack',    name:'200問達成',         desc:'累計200問解答'},
  {id:'total300',       icon:'stack',    name:'300問達成',         desc:'累計300問解答'},
  {id:'total500',       icon:'stack',    name:'500問達成',         desc:'累計500問解答'},
  {id:'total750',       icon:'stack',    name:'750問達成',         desc:'累計750問解答'},
  {id:'total1000',      icon:'stack',    name:'1000問達成',        desc:'累計1000問解答'},
  {id:'streak3',        icon:'zap',      name:'3連続正解',         desc:'3問連続正解'},
  {id:'streak5',        icon:'zap',      name:'5連続正解',         desc:'5問連続正解'},
  {id:'streak10',       icon:'zap',      name:'10連続正解',        desc:'10問連続正解'},
  {id:'streak20',       icon:'zap',      name:'20連続正解',        desc:'20問連続正解'},
  {id:'perfect_session',icon:'award',    name:'好調セッション',    desc:'3問以上のセットで正答率80%以上'},
  {id:'perfect10_session',icon:'award',  name:'10問チャレンジ',    desc:'10問以上のセットで正答率90%以上'},
  {id:'day3',           icon:'calendar', name:'3日連続学習',       desc:'3日間連続で学習'},
  {id:'day7',           icon:'calendar', name:'7日連続学習',       desc:'7日間連続で学習'},
  {id:'day14',          icon:'calendar', name:'14日連続学習',      desc:'14日間連続で学習'},
  {id:'day30',          icon:'calendar', name:'30日連続学習',      desc:'30日間連続で学習'},
  {id:'review_action',  icon:'review',   name:'復習を解く',        desc:'復習ページから問題に再挑戦'},
  {id:'bookmark_action',icon:'bookmark', name:'ブックマークを押す',desc:'気になる問題をブックマーク'},
  {id:'timer_action',   icon:'timer',    name:'タイマーを使う',    desc:'集中タイマーを開いて学習準備'},
  {id:'all_fields',     icon:'grid',     name:'全分野タッチ',      desc:'全分野で1問以上正解'},
  ...FIELDS.filter(f=>!(f.grade>1)).map(f => ({id:`field_master_${f.id}`, icon:'book', name:`${f.name} 得意`, desc:`${f.name}10問以上・正答率70%以上`, field:f.id})),
];

function badgeIconHTML(icon){
  const paths = {
    play:'<path d="M6 4l7 4-7 4z"/>',
    check:'<path d="M3 8.5l3 3L13 4"/>',
    stack:'<path d="M3 5l5-3 5 3-5 3z"/><path d="M3 8l5 3 5-3"/><path d="M3 11l5 3 5-3"/>',
    zap:'<path d="M9 1L4 9h4l-1 6 5-8H8z"/>',
    award:'<circle cx="8" cy="6" r="3.5"/><path d="M5.5 9l-1 5 3.5-2 3.5 2-1-5"/>',
    calendar:'<rect x="3" y="3.5" width="10" height="10" rx="1.5"/><path d="M5.5 2v3M10.5 2v3M3 6.5h10"/>',
    review:'<path d="M3 4h10M3 8h7M3 12h9"/><path d="M12 7l2 2-2 2"/>',
    bookmark:'<path d="M4 2.5h8v11L8 11l-4 2.5z"/>',
    timer:'<circle cx="8" cy="8.5" r="5.5"/><path d="M8 5.5v3l2 1.4M6 1.5h4"/>',
    grid:'<rect x="3" y="3" width="4" height="4" rx="1"/><rect x="9" y="3" width="4" height="4" rx="1"/><rect x="3" y="9" width="4" height="4" rx="1"/><rect x="9" y="9" width="4" height="4" rx="1"/>',
    book:'<path d="M4 2.5h5a3 3 0 013 3v8H7a3 3 0 00-3-3z"/><path d="M4 2.5v8"/>'
  };
  return `<svg viewBox="0 0 16 16" aria-hidden="true">${paths[icon]||paths.award}</svg>`;
}

function awardBadgeById(id, u){
  const badge = BADGE_DEFS.find(b=>b.id===id);
  if(!badge) return null;
  u = u || getUserData();
  if(!u) return null;
  u.badges = u.badges || {};
  if(u.badges[id]) return null;
  u.badges[id] = Date.now();
  saveUser(u);
  enqueueBadgeEarnPopups([badge]);
  return badge;
}

function checkAndAwardBadges(context){
  // context: {correct, sessionResults, u, prevStreakDay}
  const u = context.u;
  u.badges = u.badges || {};
  const newBadges = [];
  const total = Object.keys(u.answers||{}).length;
  const streak = u.streak||0;
  const dayStreak = u.dayStreak||0;
  const fieldRateOk = (field)=>{
    const qs=QUESTIONS.filter(q=>q.field===field&&u.answers[q.id]);
    const ok=qs.filter(q=>u.answers[q.id].ans===q.ans);
    return qs.length>=10&&(ok.length/qs.length)>=0.7;
  };

  const checkBadge = (id)=>{
    if(u.badges[id]) return false;
    let earned = false;
    if(id==='first_answer'   && total>=1) earned=true;
    if(id==='first_correct'  && total>=1 && Object.values(u.answers).some(a=>a.ans !== undefined && context.u.answers)) earned = context.correct;
    if(id==='streak3'        && streak>=3) earned=true;
    if(id==='streak5'        && streak>=5) earned=true;
    if(id==='streak10'       && streak>=10) earned=true;
    if(id==='streak20'       && streak>=20) earned=true;
    if(id==='total10'        && total>=10) earned=true;
    if(id==='total50'        && total>=50) earned=true;
    if(id==='total100'       && total>=100) earned=true;
    if(id==='total200'       && total>=200) earned=true;
    if(id==='total300'       && total>=300) earned=true;
    if(id==='total500'       && total>=500) earned=true;
    if(id==='total750'       && total>=750) earned=true;
    if(id==='total1000'      && total>=1000) earned=true;
    if(id==='day3'           && dayStreak>=3) earned=true;
    if(id==='day7'           && dayStreak>=7) earned=true;
    if(id==='day14'          && dayStreak>=14) earned=true;
    if(id==='day30'          && dayStreak>=30) earned=true;
    if(id==='perfect_session'&& context.sessionResults){
      const n=context.sessionResults.length;
      if(n>=3){
        const ok=context.sessionResults.filter(r=>r.correct).length;
        earned=ok/n>=0.8;
      }
    }
    if(id==='perfect10_session'&& context.sessionResults){
      const n=context.sessionResults.length;
      if(n>=10){
        const ok=context.sessionResults.filter(r=>r.correct).length;
        earned=ok/n>=0.9;
      }
    }
    if(id==='all_fields'){
      const fields=getFieldIds();
      earned=fields.every(f=>Object.entries(u.answers||{}).some(([qid,a])=>{
        const q=QUESTIONS.find(qq=>qq.id==qid);
        return q&&q.field===f&&a.ans===q.ans;
      }));
    }
    if(id.indexOf('field_master_')===0){
      const badge = BADGE_DEFS.find(b=>b.id===id);
      if(badge && badge.field) earned=fieldRateOk(badge.field);
    }
    if(earned){ u.badges[id]=Date.now(); return true; }
    return false;
  };
  BADGE_DEFS.forEach(b=>{ if(checkBadge(b.id)) newBadges.push(b); });
  return newBadges;
}

// --- Day streak tracker ---
function updateDayStreak(u){
  const today = new Date(); today.setHours(0,0,0,0);
  const todayKey = localDateKey(today);
  u.loginDates = u.loginDates || [];
  if(!u.loginDates.includes(todayKey)){
    u.loginDates.push(todayKey);
    // keep last 60 days
    u.loginDates = u.loginDates.slice(-60);
  }
  // calculate consecutive days（カレンダー日はローカルタイムゾーン基準）
  let streak=0;
  const d=new Date(today);
  while(true){
    const key=localDateKey(d);
    if(u.loginDates.includes(key)){ streak++; d.setDate(d.getDate()-1); }
    else break;
  }
  u.dayStreak = streak;
  return streak;
}

// --- Toast ---
let _toastTimer = null;
function showToast(msg, type='default', duration=1800){
  const wrap = document.getElementById('toast-wrap');
  if(!wrap) return;
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.textContent = msg;
  wrap.appendChild(el);
  requestAnimationFrame(()=>{ requestAnimationFrame(()=>{ el.classList.add('show'); }); });
  setTimeout(()=>{
    el.classList.remove('show');
    setTimeout(()=>el.remove(), 250);
  }, duration);
}

// --- Focus timer / ambient sound ---
const focusAudioSources={
  rain:'focus-rain.ogg',
  wave:'focus-waves.ogg',
  white:'focus-white-noise.ogg'
};
const focusState={duration:15*60,left:15*60,running:false,timer:null,sound:'off',player:null};
function fmtFocusTime(sec){
  const m=Math.floor(sec/60),s=sec%60;
  return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
}
function renderFocusTimer(){
  const timeEl=document.getElementById('focus-time');
  const btn=document.getElementById('focus-start-btn');
  if(timeEl) timeEl.textContent=fmtFocusTime(focusState.left);
  if(btn) btn.textContent=focusState.running?'一時停止':'開始';
  [15,25,50].forEach(m=>{
    const el=document.getElementById('focus-preset-'+m);
    if(el) el.classList.toggle('on',focusState.duration===m*60);
  });
}
function toggleFocusPanel(){
  const panel=document.getElementById('focus-panel');
  const btn=document.getElementById('focus-btn');
  if(!panel) return;
  const open=!panel.classList.contains('open');
  panel.classList.toggle('open',open);
  if(btn) btn.classList.toggle('on',open);
  renderFocusTimer();
  renderFocusSound();
  if(open){
    const u=getUserData();
    awardBadgeById('timer_action', u);
  }
}
function closeFocusPanel(){
  const panel=document.getElementById('focus-panel');
  const btn=document.getElementById('focus-btn');
  if(panel) panel.classList.remove('open');
  if(btn) btn.classList.remove('on');
}
function setFocusMinutes(min){
  focusState.duration=min*60;
  if(!focusState.running) focusState.left=focusState.duration;
  renderFocusTimer();
}
function toggleFocusTimer(){
  focusState.running?pauseFocusTimer():startFocusTimer();
}
function startFocusTimer(){
  if(focusState.running) return;
  focusState.running=true;
  focusState.timer=setInterval(()=>{
    focusState.left=Math.max(0,focusState.left-1);
    renderFocusTimer();
    if(focusState.left<=0){
      pauseFocusTimer();
      focusState.left=focusState.duration;
      renderFocusTimer();
      showToast('タイマーが終了しました','badge',2400);
    }
  },1000);
  renderFocusTimer();
}
function pauseFocusTimer(){
  focusState.running=false;
  if(focusState.timer) clearInterval(focusState.timer);
  focusState.timer=null;
  renderFocusTimer();
}
function resetFocusTimer(){
  pauseFocusTimer();
  focusState.left=focusState.duration;
  renderFocusTimer();
}
function clearFocusSound(){
  if(focusState.player){
    focusState.player.pause();
    focusState.player.src='';
    focusState.player.load();
  }
  focusState.player=null;
}
function playFocusSound(kind){
  clearFocusSound();
  const src=focusAudioSources[kind];
  if(!src){
    showToast('音源が見つかりません','wrong',1800);
    focusState.sound='off';
    return;
  }
  const player=new Audio(src);
  player.loop=true;
  player.preload='auto';
  player.volume=(Number(document.getElementById('focus-volume')?.value||35)/100);
  focusState.player=player;
  player.play().catch(()=>{
    focusState.sound='off';
    clearFocusSound();
    renderFocusSound();
    showToast('音を再生できませんでした','wrong',2000);
  });
}
function renderFocusSound(){
  ['rain','wave','white','off'].forEach(k=>{
    const el=document.getElementById('sound-'+k);
    if(el) el.classList.toggle('on',focusState.sound===k);
  });
}
function toggleFocusSound(kind){
  if(kind==='off' || focusState.sound===kind){
    focusState.sound='off';
    clearFocusSound();
  } else {
    focusState.sound=kind;
    playFocusSound(kind);
  }
  renderFocusSound();
}
function setFocusVolume(value){
  const v=Number(value)/100;
  if(focusState.player) focusState.player.volume=v;
}

// --- Feedback messages ---
const CORRECT_MSGS = ['ナイス！','正解！','よし！','その調子！','完璧！','バッチリ！','さすが！','完璧な一手！','読んでた！'];
const WRONG_MSGS = [
  '惜しい！もう一度確認しよう',
  '次はいける！解説を読み込もう',
  'もう一息！正解を頭に焼き付けて',
  'ファイト！ミスから学ぶのが一番速い',
  'おしい！この問題、次は絶対取れる',
  '大丈夫、解説をしっかり読めば大丈夫',
  '間違えた問題が一番の財産だよ',
  'ここで間違えられてよかった。本番じゃなくて',
  '焦らず、解説を丁寧に読み直そう',
  'ドンマイ！復習リストに追加しておこう',
  'ここが山場。理解できたら一気に伸びる',
  '引っかかりやすい問題だよ。よく出る論点',
  '似た問題がよく出る。解説の条文を確認して',
  'うっかりかも？落ち着いて読めば解ける問題',
  'この論点、試験の頻出分野だよ。要復習',
  '正解の根拠を声に出して言えるようにしよう',
  '合格者も最初は間違える。くじけないで',
  '問題文の「原則」と「例外」を意識しよう',
  '数字が出てくる問題は特に丁寧に読もう',
  'わからなかった選択肢の理由まで確認して',
];
const STREAK_MSGS  = {3:'3連続！',5:'絶好調！',7:'止まらない！',10:'無敵モード！',15:'伝説！'};
function getFeedbackMsg(correct, streak){
  if(correct){
    const sm = STREAK_MSGS[streak];
    if(sm) return sm;
    return CORRECT_MSGS[Math.floor(Math.random()*CORRECT_MSGS.length)];
  }
  return ''; // 不正解時はトーストなし
}

// --- Mission definitions (40 mission templates, picked by date hash) ---
// ミッションは4カテゴリに分類し、毎日1つずつ異なるカテゴリから選ぶ
// → 同一分野の重複なし、毎日バランスの取れた3ミッション
const MISSION_POOL = {
  // カテゴリA: 解答数系
  A: [
    {id:'solve1',   text:'まず1問解こう',     type:'solve', target:1},
    {id:'solve2',   text:'今日2問解こう',     type:'solve', target:2},
    {id:'solve3',   text:'今日3問解こう',   type:'solve', target:3},
    {id:'solve4',   text:'今日4問解こう',     type:'solve', target:4},
    {id:'solve5',   text:'今日5問解こう',   type:'solve', target:5},
    {id:'solve6',   text:'今日6問解こう',     type:'solve', target:6},
    {id:'solve8',   text:'今日8問解こう',     type:'solve', target:8},
    {id:'solve10',  text:'今日10問解こう',  type:'solve', target:10},
    {id:'solve15',  text:'今日15問解こう',  type:'solve', target:15},
    {id:'solve20',  text:'今日20問解こう',  type:'solve', target:20},
  ],
  // カテゴリB: 連続正解・パーフェクト系
  B: [
    {id:'correct1', text:'1問正解しよう',             type:'streak',  target:1},
    {id:'correct2', text:'2問連続正解しよう',         type:'streak',  target:2},
    {id:'correct3', text:'3問連続正解しよう',          type:'streak',  target:3},
    {id:'correct4', text:'4問連続正解しよう',          type:'streak',  target:4},
    {id:'correct5', text:'5問連続正解しよう',          type:'streak',  target:5},
    {id:'session1', text:'問題セットを1回完了する', type:'session_done', target:1, minTotal:3},
    {id:'orig1',    text:'実践演習を1問解こう',  type:'mode', mode:'orig', target:1},
    {id:'orig2',    text:'実践演習を2問解こう',  type:'mode', mode:'orig', target:2},
    {id:'orig3',    text:'実践演習を3問解こう',  type:'mode', mode:'orig', target:3},
    {id:'review_any1', text:'復習を1問進めよう',       type:'review', target:1},
  ],
  // カテゴリC: 分野系（site-config.json の fields から生成）
  C: [
    ...FIELDS.filter(f=>!(f.grade>1)).flatMap(f => [1,2,3,4].map(n => ({id:`field_${f.id}_${n}`, text:`${f.name}を${n}問解こう`, type:'field', field:f.id, target:n}))),
    {id:'past1',    text:'過去問形式を1問解こう',      type:'mode',  mode:'past',    target:1},
    {id:'past3',    text:'過去問形式を3問解こう',      type:'mode',  mode:'past',    target:3},
  ],
  // カテゴリD: 復習系
  D: [
    {id:'review1',  text:'復習を1問進めよう',         type:'review', target:1},
    {id:'review2',  text:'復習を2問進めよう',         type:'review', target:2},
  ],
};

// exam-prep: 解けない課題は出さない
function _examPrepMissionAvailable(m){
  var pc=(typeof CSV_IMPORTED_PRACTICE_QUESTION_COUNT==='number')?CSV_IMPORTED_PRACTICE_QUESTION_COUNT:1;
  var yc=(typeof CSV_IMPORTED_PAST_YEAR_COUNT==='number')?CSV_IMPORTED_PAST_YEAR_COUNT:1;
  if(m.type==='mode'&&m.mode==='orig') return pc>0;
  if(m.type==='mode'&&m.mode==='past') return yc>0;
  if(m.type==='field'&&pc===0&&yc===0&&typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS))
    return ICHIMONDOU_ROWS.some(function(r){return r.field===m.field;});
  return true;
}
function getTodayMissions(){
  const today=new Date();
  // シードに「年 × 大きい素数」を加えることで年をまたいでも被りにくくする
  const seed=today.getFullYear()*1000003+((today.getMonth()+1)*100)+today.getDate();
  // カテゴリA・B・C・Dからそれぞれ1つずつ選ぶ（毎日3カテゴリを選択）
  // どの3カテゴリを使うかも日付で決める
  const cats=['A','B','C','D'];
  let s=seed;
  const rng=()=>{ s=(s*1664525+1013904223)&0xffffffff; return Math.abs(s); };
  // 4カテゴリから3つ選ぶ（今日使わないカテゴリ1つを除外）
  const skipIdx=rng()%4;
  const useCats=cats.filter((_,i)=>i!==skipIdx);
  // 各カテゴリから1つ選ぶ
  return useCats.map(cat=>{
    const _all=MISSION_POOL[cat];
    const _ok=_all.filter(_examPrepMissionAvailable);
    const pool=_ok.length?_ok:_all;
    return pool[rng()%pool.length];
  });
}

function getMissionProgress(mission, u){
  const today=new Date(); today.setHours(0,0,0,0);
  const todayMs=today.getTime();
  const tomorrowMs=todayMs+86400000;
  const todayAnswers=Object.entries(u.answers||{})
    .filter(([,a])=>a.date>=todayMs&&a.date<tomorrowMs);

  if(mission.type==='solve'){
    return {cur:todayAnswers.length, target:mission.target};
  }
  if(mission.type==='streak'){
    const ordered=todayAnswers
      .map(([qid,a])=>({qid, a, t:Number(a.date)||0}))
      .sort((x,y)=>x.t-y.t);
    let cur=0;
    let best=0;
    ordered.forEach(({qid,a})=>{
      const q=findQuestionById(qid);
      const ok=q && Number(a.ans)===Number(q.ans);
      cur=ok ? cur+1 : 0;
      if(cur>best) best=cur;
    });
    return {cur:Math.min(best, mission.target), target:mission.target};
  }
  if(mission.type==='field'){
    const cur=todayAnswers.filter(([qid])=>{
      const q=QUESTIONS.find(qq=>qq.id==qid);
      return q&&q.field===mission.field;
    }).length;
    return {cur, target:mission.target};
  }
  if(mission.type==='mode'){
    const answerCur=todayAnswers.filter(([qid])=>{
      const q=findQuestionById(qid);
      if(!q) return false;
      if(mission.mode==='past') return !!q.year && !isCsvPracticePoolQuestion(q);
      if(mission.mode==='orig') return isAnyOrigQuestion(q);
      return false;
    }).length;
    // Also count completed sessions for compatibility with older stored data.
    const todaySessions=(u.sessions||[]).filter(s=>s.date>=todayMs&&s.date<tomorrowMs&&s.mode===mission.mode);
    const sessionCur=todaySessions.reduce((a,s)=>a+s.total,0);
    const cur=Math.max(answerCur, sessionCur);
    return {cur, target:mission.target};
  }
  if(mission.type==='session_done'){
    const minTotal=mission.minTotal||3;
    const done=(u.sessions||[]).filter(s=>s.date>=todayMs&&s.date<tomorrowMs&&s.total>=minTotal).length;
    return {cur:done, target:mission.target};
  }
  if(mission.type==='review'){
    const cur=(u.reviewActions||[]).filter(t=>Number(t)>=todayMs&&Number(t)<tomorrowMs).length;
    return {cur:Math.min(cur, mission.target), target:mission.target};
  }
  return {cur:0, target:mission.target};
}

function recordReviewMissionAction(u){
  if(!u) return;
  u.reviewActions=Array.isArray(u.reviewActions)?u.reviewActions:[];
  u.reviewActions.push(Date.now());
  u.reviewActions=u.reviewActions.filter(t=>Number(t)>0).slice(-200);
}

function renderDailyStatus(){
  if(typeof updateQuizStartModeStats==='function') updateQuizStartModeStats();
  const wrap=document.getElementById('daily-status-wrap');
  if(!wrap) return;
  const u=getUserData(); if(!u) return;
  const total=Object.keys(u.answers||{}).length;
  const lv=getLevel(total);
  const next=getLevelNext(total);
  const dayStreak=u.dayStreak||0;
  const missions=getTodayMissions();

  // Level + Streak 横並び
  const progressPct=next?Math.round((total-lv.min)/(next.min-lv.min)*100):100;
  const statusHTML=`<div class="lv-streak-row">
    <div class="level-badge-wrap lv-streak-half">
      <div class="level-badge-inner">
        <div class="mode-card-header"><div class="mode-icon-wrap"><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="#444" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2l1.5 3.5L13 6l-2.5 2.5.5 3.5L8 10.5 5 12l.5-3.5L3 6l3.5-.5z"/></svg></div><div class="mode-card-title">レベル <span class="tip-wrap"><span class="tip-icon">?</span><span class="tip-box">累計解答数に応じて上がる指標。Lv1〜15まであり、解いた問題数が多いほど上昇する</span></span></div></div>
        <div class="level-badge-num">Lv${lv.lv}</div>
        <div class="level-badge-sub" style="margin-top:2px">${lv.label}${next?` — 次まで${next.min-total}問`:''}</div>
        <div class="level-bar-wrap" style="margin-top:8px"><div class="level-bar-fill" style="width:${progressPct}%"></div></div>
      </div>
    </div>
    <div class="streak-bar lv-streak-half">
      <div class="streak-bar-inner">
        <div class="mode-card-header"><div class="mode-icon-wrap"><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="#444" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2c0 3-3 4-3 7a3 3 0 006 0c0-3-3-4-3-7z"/><path d="M8 11v1"/></svg></div><div class="mode-card-title">連続学習 <span class="tip-wrap"><span class="tip-icon">?</span><span class="tip-box">何日連続で1問以上解いたかを表す。毎日継続することで増加し、1日でも空くとリセット</span></span></div></div>
        <div class="streak-bar-num">${dayStreak}<span class="streak-bar-unit">日</span></div>
        <div class="streak-bar-label" style="margin-top:2px">${dayStreak>=3?'継続中':dayStreak===0?'今日から始めよう':'あと少しで3日'}</div>
      </div>
    </div>
  </div>`;

  // Missions
  const mHTML=missions.map(m=>{
    const prog=getMissionProgress(m,u);
    const done=prog.cur>=prog.target;
    return `<div class="mission-item">
      <div class="mission-check${done?' done':''}"></div>
      <div class="mission-text${done?' done':''}">${m.text}</div>
      <div class="mission-prog${done?' done':''}">${prog.cur}/${prog.target}</div>
    </div>`;
  }).join('');
  const allMissionsDone=missions.every(m=>{
    const prog=getMissionProgress(m,u);
    return prog.cur>=prog.target;
  });
  const missionShareHTML=allMissionsDone?`<div class="mission-share-row"><button type="button" class="mission-card-share" onclick="shareMissionToX()"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-4.714-6.231-5.401 6.231H2.749l7.73-8.835L1.254 2.25H8.08l4.259 5.63zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>Xに投稿する</button></div>`:'';

  const spotlight = window._missionSpotlightPending ? ' spotlight' : '';
  const calloutHTML = window._missionSpotlightPending
    ? `<div class="mission-callout"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v7"/><path d="M5 6l3 3 3-3"/><path d="M3 13h10"/></svg><span>今日のミッションはこれです。まず1つ、解いてみよう！</span></div>`
    : '';
  wrap.innerHTML=`<div class="mission-card${spotlight}" id="today-mission-card">${calloutHTML}<div class="mode-card-header"><div class="mode-icon-wrap"><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="#444" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h10M8 3l5 5-5 5"/></svg></div><div class="mode-card-title">今日のミッション</div></div>${mHTML}${missionShareHTML}</div>`;
  if(window._missionSpotlightPending){
    window._missionSpotlightPending=false;
    setTimeout(()=>{
      const card=document.getElementById('today-mission-card');
      if(!card) return;
      card.querySelector('.mission-callout')?.remove();
      card.style.transition='border-color 1.4s ease, box-shadow 1.4s ease, background 1.4s ease';
      card.style.borderColor='';
      card.style.boxShadow='';
      card.style.background='';
      card.classList.remove('spotlight');
    }, 4500);
  }
}

function renderDashLevel(){
  const el=document.getElementById('dash-level-bar');
  if(!el) return;
  const u=getUserData(); if(!u) return;
  const total=Object.keys(u.answers||{}).length;
  const lv=getLevel(total);
  const next=getLevelNext(total);
  const pct=next?Math.round((total-lv.min)/(next.min-lv.min)*100):100;
  const levelTip=`累計解答数に応じて上がる指標。全${LEVELS.length}段階（Lv1〜Lv${LEVELS.length}）で、現在はLv${lv.lv}です。`;
  el.innerHTML=`<div class="level-badge-wrap" style="margin-bottom:16px">
    <div class="level-badge-inner" style="flex-direction:row;align-items:center;gap:12px;padding:14px">
      <div class="level-badge-num" style="min-width:42px;text-align:center;letter-spacing:.04em">Lv${lv.lv}</div>
      <div class="level-badge-info" style="flex:1;min-width:0">
        <div class="level-badge-title">レベル ${tip(levelTip)} <span class="level-badge-title-sub">全${LEVELS.length}段階</span></div>
        <div class="level-badge-sub" style="margin-top:2px;color:var(--text2);font-weight:600">${lv.label}</div>
        <div class="level-badge-sub">${next?`次のレベルまで ${next.min-total}問`:''} ／ 累計${total}問</div>
        <div class="level-bar-wrap" style="margin-top:6px"><div class="level-bar-fill" style="width:${pct}%"></div></div>
      </div>
    </div>
  </div>`;
}

function renderBadgeGrid(targetId, compact){
  const el=document.getElementById(targetId);
  if(!el) return;
  const u=getUserData(); if(!u) return;
  const badges=u.badges||{};
  const earnedCount=BADGE_DEFS.filter(b=>badges[b.id]).length;
  const html=BADGE_DEFS.map(b=>{
    const earned=!!badges[b.id];
    return `<div class="badge-item ${earned?'earned':'locked'}" title="${earned?'クリックしてXにシェア':b.desc}" ${earned?`onclick="openBadgeShare('${b.id}')" role="button" tabindex="0" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openBadgeShare('${b.id}');}"`:''}>
      <div class="badge-icon">${badgeIconHTML(b.icon)}</div>
      <div class="badge-name">${b.name}</div>
      <div class="badge-desc">${b.desc}</div>
    </div>`;
  }).join('');
  el.innerHTML=`<div class="badge-card-head">
    <div class="section-label" style="margin-bottom:0"><svg class="sec-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="9" r="5.5"/><path d="M8.5 13.3L7 21l5-2.5 5 2.5-1.5-7.7"/></svg>獲得バッジ ${tip('学習の節目や連続正解、分野ごとの達成で獲得できます。未獲得のバッジも一覧で確認できます。')}</div>
    <div class="badge-count">${earnedCount}/${BADGE_DEFS.length}</div>
  </div><div class="badge-grid">${html}</div>`;
}

// --- Evidence-based meta helpers（★は常に1〜5段階。根拠は title / ツールチップで明示）---
function escapeAttr(s){
  if(s==null||s==='') return '';
  return String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
}
function clampStarRating(n){
  const x=Number(n);
  if(!isFinite(x)) return 3;
  return Math.min(5, Math.max(1, Math.round(x)));
}
function starIconsHTML(n, max, variant){
  const cap=Math.max(1, Number(max)||5);
  const val=clampStarRating(n);
  const starClass=variant==='freq'?'freq-star':'diff-star';
  return Array.from({length:cap},(_,i)=>`<span class="${starClass} ${i<val?'on':'off'}">★</span>`).join('');
}
/** 頻出集計用：分野＋解説トピックから年度表記等を除いたクラスタキー */
function getFrequencyTopicKey(q){
  const field=q.field||'';
  let raw=(q?.kaisetsu?.topic||q?.diagram?.title||'').trim();
  raw=raw.replace(/^.{0,80}?(消防設備士|試験\s*番号|令和|平成)/,'');
  raw=raw.split(/[：:]/)[0].trim();
  let core=raw
    .replace(/\d{4}\s*年|令和\s*\d+\s*年|平成\s*\d+\s*年|昭和\s*\d+\s*年|第\s*\d+\s*問|問\s*\d+/g,'')
    .replace(/[「」『』（）()・、。,\s]/g,'')
    .replace(/に関する.*$/,'');
  if(core.length>42) core=core.slice(0,42);
  if(!core&&q.unit) return field+':unit:'+q.unit;
  if(!core) return field+':general';
  return field+':'+core;
}
function getTopicStats(){
  if(window._topicStatsCacheV4) return window._topicStatsCacheV4;
  const stats={};
  const list=(typeof collectAllBaseQuestions==='function')
    ? collectAllBaseQuestions()
    : [].concat(typeof BASE_QUESTIONS!=='undefined'?BASE_QUESTIONS:[]).concat(typeof QUESTIONS!=='undefined'?QUESTIONS:[]);
  list.forEach(q=>{
    const key=getFrequencyTopicKey(q);
    if(!key) return;
    if(!stats[key]) stats[key]={count:0,years:new Set(),noYear:0};
    stats[key].count+=1;
    if (typeof q.year === 'number' && Number.isFinite(q.year)) stats[key].years.add(q.year);
    else if (!isCsvPracticePoolQuestion(q) && (q.year == null || q.year === '')) stats[key].noYear += 1;
  });
  Object.values(stats).forEach(s=>{ s.years=[...s.years].sort((a,b)=>a-b); });
  window._topicStatsCacheV4=stats;
  return stats;
}
function getFrequencyEvidence(q){
  const key=getFrequencyTopicKey(q);
  const all=getTopicStats();
  const stat=all[key]||{count:0,years:[],noYear:0};
  const yearList=Array.isArray(stat.years)?stat.years:[];
  const yCount=yearList.length;
  const qCount=stat.count||0;
  let maxY=1,maxC=1;
  Object.values(all).forEach(s=>{
    const ly=(s.years&&s.years.length)||0;
    if(ly>maxY) maxY=ly;
    if((s.count||0)>maxC) maxC=s.count||0;
  });
  let stars=3;
  let detail='';
  if(yCount>=2&&maxY>=2){
    stars=Math.round(1+(yCount-1)*4/Math.max(1,maxY-1));
    detail=`分野「${q.field||'—'}」内クラスタでは、収録過去問形式に${yCount}種類の出題年度が登場（データ全体で最大${maxY}年度）。`;
  }else if(qCount>=2&&maxC>=2){
    stars=Math.round(1+(qCount-1)*4/Math.max(1,maxC-1));
    detail=`同一クラスタに類似論点の問題が${qCount}問収録（データ内で同一クラスタは最大${maxC}問）。`;
  }else if(typeof q.year==='number'&&Number.isFinite(q.year)){
    stars=2;
    detail=`収録データでは当該論点クラスタは主に${q.year}年度のみ確認。頻出の広さは限定的とみなします。`;
  }else{
    stars=3;
    detail=`実践演習または年度なし。過去出題年は未設定のため、類題数ベースで中立寄り（★3）に調整する場合があります。`;
  }
  stars=clampStarRating(stars);
  const yearsDisp=yearList.length?yearList.join('・')+'年':(typeof q.year==='number'&&Number.isFinite(q.year)?q.year+'年のみ':(isCsvPracticePoolQuestion(q)?'実践演習':'年度なし'));
  const title=`頻出度★${stars}（1〜5）：${detail} 参照：${yearsDisp} / クラスタキー「${key}」`;
  return {
    key,
    count:qCount,
    years:yearList.length?yearList:(q.year?[q.year]:[]),
    stars,
    title
  };
}
function getDifficultyEvidence(q){
  let stars=3;
  let title='問題データに level がないため、5段階のうち標準の★3として表示しています（編集で level を入れると★1〜5に連動します）。';
  if(q.level!=null&&q.level!==''){
    const raw=Number(q.level);
    if(isFinite(raw)){
      stars=clampStarRating(raw);
      title=`難易度は全5段階（1＝最易〜5＝最も難しい）。編集データの level に基づき★は${stars}個です。過去に1〜3のみのデータも★1〜3に対応します。`;
    }
  }
  return {
    label:'難易度',
    stars,
    title
  };
}
function metaStarsHTML(label, n, max, title, variant){
  const isFreq=variant==='freq';
  const wrapCls=isFreq?'freq-stars':'diff-stars';
  const starVar=isFreq?'freq':'diff';
  return `<span class="ichi-meta-item" title="${escapeAttr(title||'')}"><span class="ichi-meta-label">${label}</span><span class="${wrapCls}">${starIconsHTML(n,max||5,starVar)}</span></span>`;
}
function getFreqStars(q){
  return clampStarRating(getFrequencyEvidence(q).stars);
}
function freqStarsHTML(ev){
  if(typeof ev==='number'){
    return `<span class="freq-wrap" title=""><span class="q-meta-label">頻出度</span><span class="freq-stars">${starIconsHTML(ev,5,'freq')}</span></span>`;
  }
  const n=clampStarRating(ev.stars);
  return `<span class="freq-wrap" title="${escapeAttr(ev.title||'')}"><span class="q-meta-label">頻出度</span><span class="freq-stars">${starIconsHTML(n,5,'freq')}</span></span>`;
}
function getDifficultyStars(q){
  return clampStarRating(getDifficultyEvidence(q).stars);
}
function diffStarsHTML(ev){
  if(typeof ev==='number'){
    return `<span class="diff-inner" title=""><span class="diff-label">難易度</span><span class="diff-stars">${starIconsHTML(ev,5,'diff')}</span></span>`;
  }
  const n=clampStarRating(ev.stars);
  return `<span class="diff-inner" title="${escapeAttr(ev.title||'')}"><span class="diff-label">難易度</span><span class="diff-stars">${starIconsHTML(n,5,'diff')}</span></span>`;
}

// --- Past-question year history in exp ---
function buildYearHistoryHTML(q){
  if(!q.num) return '';
  if(typeof isAnyOrigQuestion==='function' && isAnyOrigQuestion(q)) return '';
  // Find other past questions with similar context (same field, nearby question numbers)
  const sameField=BASE_QUESTIONS.filter(bq=>bq.field===q.field&&bq.year&&bq.num);
  const nearby=sameField.filter(bq=>bq.id!==q.id&&Math.abs(bq.num-q.num)<=2&&bq.year!==q.year);
  if(nearby.length===0) return '';
  const years=[...new Set(nearby.map(bq=>bq.year))].sort();
  return `<div class="exp-year-history">${years.map(y=>`<span class="exp-year-pill">${y}年</span>`).join('')}</div>`;
}

// ===== PAST DATA (external): loaded via exam-site-data-past.js =====

// ===== STATE =====
let currentUser = null, db = {};
let quizState = {mode:'past',fields:FIELDS.map(f=>f.id),years:((typeof YEARS!=='undefined'&&Array.isArray(YEARS))?[...YEARS]:[]),count:10,order:'rnd',queue:[],idx:0,startTime:0,sessionResults:[],scoreReplayMode:false};

// Storage: localStorage (works in real browsers / GitHub Pages)
var _memStore = {};
function _getItem(k){ try{ return localStorage.getItem(k); }catch(e){ return _memStore[k]||null; } }
function _setItem(k,v){ try{ localStorage.setItem(k,v); }catch(e){ _memStore[k]=v; } }
function loadDB(){ try{ var s=_getItem('shobo_exam_site_shell_v1'); db=s?JSON.parse(s):{} }catch(e){db={}} }
function saveDB(){ try{ _setItem('shobo_exam_site_shell_v1',JSON.stringify(db)); }catch(e){} }
// 他試験サイト由来だった応援の手紙の文面（受け取り済みで端末に保存されたもの）を差し替える
const LEGACY_LETTER_FIXES={
  '業法を柱に育てましょう':{title:'根拠を味方にしましょう',body:'法令・制度・用語の定義など、正誤の決め手になる根拠は得点の土台になりやすいですので、今日は「なぜそうなるか」を言葉で説明できるかを確かめながら解いていきましょう。'},
  '四分野バランスを整えましょう':{title:'分野のバランスを整えましょう',body:'得意に偏りすぎると本番の得点がブレやすくなりますので、後回し分野へ一問だけ手を伸ばす勇気を、今日は称えていきましょう。'},
  '長い準備を一緒に進めましょう':{title:'長い準備を一緒に進めましょう',body:'試験日はまだ先でも、準備は日々の積み重ねですので、今日このアプリでの演習も、応援しています。'}
};
function fixLegacyLetters(letters){
  letters.forEach(function(l){
    const fix=l&&LEGACY_LETTER_FIXES[l.title];
    if(fix&&l.body!==fix.body){ l.title=fix.title; l.body=fix.body; }
  });
  return letters;
}
function normalizeUserData(u){
  if(!u) return u;
  u.answers=u.answers||{};
	  u.sessions=u.sessions||[];
	  u.bookmarks=u.bookmarks||{};
	  u.bookmarkNotes=u.bookmarkNotes||{};
	  u.letters=fixLegacyLetters(u.letters||[]);
  u.reviewActions=Array.isArray(u.reviewActions)?u.reviewActions.filter(x=>Number(x)>0).slice(-200):[];
  u.visitMarks=u.visitMarks||{};
  u.badges=u.badges||{};
  u.streak=u.streak||0;
  u.bestStreak=Math.max(0,Math.floor(Number(u.bestStreak))||0);
  u.studyDiary=u.studyDiary||{};
  const sdClean={};
  Object.keys(u.studyDiary).forEach(k=>{
    const cell=normalizeStudyDiaryCell(u.studyDiary[k]);
    if(cell.text) sdClean[k]={text:cell.text,updatedAt:cell.updatedAt||0};
  });
  u.studyDiary=sdClean;
  return u;
}
function normalizeStudyDiaryCell(v){
  if(v==null) return {text:'',updatedAt:0};
  if(typeof v==='string') return {text:String(v).trim(),updatedAt:0};
  return {text:String(v.text||'').trim(),updatedAt:Number(v.updatedAt)||0};
}
function getUserData(){ return currentUser?normalizeUserData(db[currentUser.email]):null }

/** Supabase user_learning_sync と同期する項目（メモ・結果履歴・応援レター等）。テーブル未作成時は console のみ。 */
const USER_LEARNING_SYNC_TABLE = 'user_learning_sync';
let _learningSyncTimer = null;
function _cloneUserSnapshot(obj){
  try{ return typeof structuredClone==='function' ? structuredClone(obj) : JSON.parse(JSON.stringify(obj)); }catch(e){ return {}; }
}
function _normalizeBmNoteCell(x){
  if(x==null) return {text:'', updatedAt:0};
  if(typeof x==='string') return {text:x, updatedAt:0};
  return {text:String(x.text||''), updatedAt:Number(x.updatedAt)||0};
}
function mergeBookmarkNotes(a,b){
  const out={}, ids=new Set([...Object.keys(a||{}),...Object.keys(b||{})]);
  ids.forEach(qid=>{
    const na=_normalizeBmNoteCell(a[qid]), nb=_normalizeBmNoteCell(b[qid]);
    const ha=a&&Object.prototype.hasOwnProperty.call(a,qid), hb=b&&Object.prototype.hasOwnProperty.call(b,qid);
    if(!hb) out[qid]=na;
    else if(!ha) out[qid]=nb;
    else out[qid]=na.updatedAt>=nb.updatedAt?na:nb;
  });
  return out;
}
function mergeBookmarksTs(a,b){
  const out={...a};
  Object.keys(b||{}).forEach(k=>{
    out[k]=Math.max(Number(out[k])||0, Number(b[k])||0);
  });
  return out;
}
function mergeSessionsDedupe(a,b){
  const map=new Map();
  [...(a||[]),...(b||[])].forEach(s=>{
    if(!s||typeof s.date!=='number') return;
    const k=`${s.date}|${s.correct}|${s.total}|${s.pct}|${s.mode||''}`;
    if(!map.has(k)) map.set(k,s);
  });
  return [...map.values()].sort((x,y)=>y.date-x.date).slice(0,250);
}
function mergeLettersById(a,b){
  const byId={};
  [...(b||[]),...(a||[])].forEach(l=>{
    if(!l||l.id==null) return;
    const id=String(l.id);
    const prev=byId[id];
    if(!prev||(Number(l.date)||0)>=(Number(prev.date)||0)) byId[id]=l;
  });
  return Object.values(byId).sort((x,y)=>(Number(y.date)||0)-(Number(x.date)||0)).slice(0,350);
}
function mergeBadgesTs(a,b){
  const out={...a};
  Object.keys(b||{}).forEach(id=>{
    out[id]=Math.max(Number(out[id])||0, Number(b[id])||0);
  });
  return out;
}
function mergeVisitMarksJoin(a,b){
  const keys=new Set([...Object.keys(a||{}),...Object.keys(b||{})]);
  const out={};
  keys.forEach(k=>{
    const va=a&&a[k], vb=b&&b[k];
    if(va===undefined) out[k]=vb;
    else if(vb===undefined) out[k]=va;
    else out[k]=String(va)>String(vb)?va:vb;
  });
  return out;
}
function mergeLearningPayload(localUser, remotePayload){
  const L=normalizeUserData(_cloneUserSnapshot(localUser));
  const R=remotePayload||{};
  L.bookmarkNotes=mergeBookmarkNotes(L.bookmarkNotes, R.bookmarkNotes);
  L.bookmarks=mergeBookmarksTs(L.bookmarks, R.bookmarks);
  L.sessions=mergeSessionsDedupe(L.sessions, R.sessions);
  L.letters=mergeLettersById(L.letters, R.letters);
  L.badges=mergeBadgesTs(L.badges, R.badges);
  L.visitMarks=mergeVisitMarksJoin(L.visitMarks, R.visitMarks);
  L.streak=Math.max(Number(L.streak)||0, Number(R.streak)||0);
  L.bestStreak=Math.max(Number(L.bestStreak)||0, Number(R.bestStreak)||0);
  L.studyDiary=mergeStudyDiary(L.studyDiary, R.studyDiary);
  return L;
}
function mergeStudyDiary(a,b){
  const keys=new Set([...Object.keys(a||{}),...Object.keys(b||{})]);
  const out={};
  keys.forEach(k=>{
    const ha=a&&Object.prototype.hasOwnProperty.call(a,k), hb=b&&Object.prototype.hasOwnProperty.call(b,k);
    const na=normalizeStudyDiaryCell(ha?a[k]:null), nb=normalizeStudyDiaryCell(hb?b[k]:null);
    if(!hb){ if(na.text) out[k]=na; }
    else if(!ha){ if(nb.text) out[k]=nb; }
    else{
      const pick=na.updatedAt>=nb.updatedAt?na:nb;
      if(pick.text) out[k]=pick;
    }
  });
  return out;
}
function extractLearningSyncPayload(u){
  const n=normalizeUserData(u);
  return {
    bookmarkNotes:n.bookmarkNotes||{},
    bookmarks:n.bookmarks||{},
    sessions:(n.sessions||[]).slice(0,250),
    letters:(n.letters||[]).slice(0,350),
    badges:n.badges||{},
    visitMarks:n.visitMarks||{},
    streak:n.streak||0,
    bestStreak:n.bestStreak||0,
    studyDiary:n.studyDiary||{}
  };
}
function scheduleLearningSyncToSupabase(){
  if(!currentUser?.id || currentUser.email==='__guest__') return;
  clearTimeout(_learningSyncTimer);
  _learningSyncTimer=setTimeout(()=>{ _learningSyncTimer=null; syncUserLearningToSupabaseNow(); }, 2000);
}
async function flushLearningSyncToSupabase(){
  clearTimeout(_learningSyncTimer);
  _learningSyncTimer=null;
  await syncUserLearningToSupabaseNow();
}
async function syncUserLearningToSupabaseNow(){
  if(!_sb || !currentUser?.id || currentUser.email==='__guest__') return;
  const email=currentUser.email;
  try{
    let u=normalizeUserData(_cloneUserSnapshot(db[email]||{}));
    const {data,error}=await _sb.from(USER_LEARNING_SYNC_TABLE).select('payload').eq('user_id',currentUser.id).maybeSingle();
    if(error&&error.code!=='PGRST116') console.warn('[learning-sync]',error.message);
    if(data?.payload) u=mergeLearningPayload(u,data.payload);
    db[email]=u;
    saveDB();
    const payload=extractLearningSyncPayload(u);
    const {error:upErr}=await _sb.from(USER_LEARNING_SYNC_TABLE).upsert({
      user_id:currentUser.id,
      payload,
      updated_at:new Date().toISOString()
    },{onConflict:'user_id'});
    if(upErr) console.warn('[learning-sync upload]',upErr.message);
  }catch(e){ console.warn('[learning-sync]',e); }
}
async function loadMergeUserLearningSyncFromSupabase(){
  if(!_sb || !currentUser?.id || currentUser.email==='__guest__') return;
  const email=currentUser.email;
  try{
    const {data,error}=await _sb.from(USER_LEARNING_SYNC_TABLE).select('payload').eq('user_id',currentUser.id).maybeSingle();
    if(error&&error.code!=='PGRST116'){ console.warn('[learning-sync load]',error.message); return; }
    if(!data?.payload) return;
    let u=normalizeUserData(db[email]||{});
    u=mergeLearningPayload(u,data.payload);
    db[email]=u;
    saveDB();
  }catch(e){ console.warn('[learning-sync load]',e); }
}

function saveUser(d){ if(currentUser){ db[currentUser.email]=d; saveDB(); scheduleLearningSyncToSupabase(); } }
function localDateKey(date){
  const d=(date===undefined||date===null)?new Date():(date instanceof Date?date:new Date(date));
  if(Number.isNaN(d.getTime())) return localDateKey(new Date());
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
}

// ===== MOBILE NAV =====
function openMobileDrawer(){ document.getElementById('mobile-drawer').classList.add('open'); document.body.style.overflow='hidden'; }
function closeMobileDrawer(){ document.getElementById('mobile-drawer').classList.remove('open'); document.body.style.overflow=''; }
function openSidebar(){ openMobileDrawer(); }
function closeSidebar(){ closeMobileDrawer(); }

// ===== SUPABASE =====
// ダッシュボード Settings → API の「Copy」で貼る（手入力禁止）。i と l、qql と qqsl に注意。
// 本番のみ GitHub Actions の secrets（SUPABASE_URL / SUPABASE_KEY）で上書きする場合は .github/workflows/deploy-pages.yml を参照。
const SUPABASE_URL = '';
const SUPABASE_KEY = '';
const _sb = (SUPABASE_URL && SUPABASE_KEY && window.supabase) ? window.supabase.createClient(SUPABASE_URL, SUPABASE_KEY) : null;

function isValidPassword(p){
  return typeof p === 'string' && p.length >= 6 && /[A-Za-z]/.test(p) && /\d/.test(p);
}

function passwordRuleMessage(){
  return 'パスワードは英字と数字を両方含む6文字以上にしてください';
}

async function loadAnswersFromSupabase(){
  if(!_sb || !currentUser?.id) return;
  const u=getUserData();
  if(!u) return;
  const {data,error}=await _sb
    .from('user_answers')
    .select('*')
    .eq('user_id',currentUser.id);
  if(error){
    console.warn('Supabaseから回答履歴を読み込めませんでした', error.message);
    return;
  }
  (data||[]).forEach(row=>{
    if(row.question_id==null || row.answer==null) return;
    const answeredAt=row.answered_at||row.created_at||row.updated_at;
    u.answers[row.question_id]={
      ans:Number(row.answer),
      time:Number(row.time_sec ?? row.time_spent ?? 0),
      date:answeredAt?new Date(answeredAt).getTime():Date.now()
    };
  });
  saveUser(u);
}

async function saveAnswerToSupabase(q,picked,correct,elapsed){
  if(!_sb || !currentUser?.id) return;
  const {error}=await _sb.from('user_answers').insert({
    user_id:currentUser.id,
    question_id:q.id,
    answer:picked,
    is_correct:correct,
    time_sec:elapsed,
    answered_at:new Date().toISOString()
  });
  if(error) console.warn('Supabaseに回答を保存できませんでした', error.message);
}

// ===== AUTH =====
const LOGIN_UI_ENABLED = false; // 再開時は true に戻す
function switchAuthTab(tab){
  document.querySelectorAll('.auth-tab').forEach((t,i)=>t.classList.toggle('active',(tab==='login'&&i===0)||(tab==='register'&&i===1)));
  document.getElementById('auth-login').style.display=tab==='login'?'':'none';
  document.getElementById('auth-register').style.display=tab==='register'?'':'none';
  document.getElementById('auth-reset').style.display='none';
}
async function doLogin(){
  if(!_sb){ alert('ログイン機能を使うには Supabase の設定を index.html に追加してください。'); return; }
  const e=document.getElementById('login-email').value.trim(),p=document.getElementById('login-pw').value;
  if(!e||!p){document.getElementById('login-err').textContent='メールとパスワードを入力してください';return}
  document.getElementById('login-err').textContent='ログイン中...';
  let data, error;
  try{
    ({data,error}=await _sb.auth.signInWithPassword({email:e,password:p}));
  }catch(net){
    const m=net&&net.message?String(net.message):String(net);
    document.getElementById('login-err').textContent=m.includes('fetch')||m.includes('Failed')
      ? 'ログインできませんでした: Supabase に接続できていません。URL・拡張機能を確認してください。'
      : ('ログインできませんでした: '+m);
    console.error('[signIn]',net);
    return;
  }
  if(error){
    const msg = error.message || '';
    document.getElementById('login-err').textContent =
      msg.includes('Email not confirmed') ? '確認メール内のリンクを開いてからログインしてください。' :
      msg.includes('Invalid login credentials') ? 'メールアドレスまたはパスワードが違います。' :
      msg.includes('Invalid API key') ? 'Supabaseの公開キーが正しくありません。' :
      `ログインできませんでした: ${msg}`;
    return;
  }
  loadDB();
  const u=normalizeUserData(db[e]||{name:e,plan:'free',answers:{},sessions:[],bookmarks:{},streak:0});
  if(!db[e]){db[e]=u;saveDB();}
  currentUser={id:data.user.id,email:e,name:u.name};
  await loadAnswersFromSupabase();
  await loadMergeUserLearningSyncFromSupabase();
  await syncUserLearningToSupabaseNow();
  enterApp();
}
async function doRegister(){
  if(!_sb){ alert('ログイン機能を使うには Supabase の設定を index.html に追加してください。'); return; }
  const n=document.getElementById('reg-name').value.trim(),e=document.getElementById('reg-email').value.trim(),p=document.getElementById('reg-pw').value;
  if(!n||!e||!p){document.getElementById('reg-err').textContent='すべての項目を入力してください';return}
  if(!isValidPassword(p)){document.getElementById('reg-err').textContent=passwordRuleMessage();return}
  document.getElementById('reg-err').textContent='登録中...';
  let data, error;
  try{
    ({data,error}=await _sb.auth.signUp({email:e,password:p,options:{data:{name:n}}}));
  }catch(net){
    const m=net&&net.message?String(net.message):String(net);
    document.getElementById('reg-err').textContent=m.includes('fetch')||m.includes('Failed')
      ? '登録できませんでした: ブラウザが Supabase に接続できていません。ページソースで SUPABASE_URL が …qqsl…（qq の直後に s）か確認し、…qql…（s 抜け）になっていないか・本番デプロイが最新かを確認してください。'
      : ('登録できませんでした: '+m);
    console.error('[signUp]',net);
    return;
  }
  if(error){
    const rmsg = error.message || '';
    document.getElementById('reg-err').textContent =
      rmsg.includes('User already registered') ? 'このメールアドレスはすでに登録されています。' :
      rmsg.includes('Password should be') ? 'パスワードが短すぎます。6文字以上で入力してください。' :
      rmsg.includes('Invalid email') ? 'メールアドレスの形式が正しくありません。' :
      `登録できませんでした: ${rmsg}`;
    return;
  }
  loadDB();
  db[e]=normalizeUserData({name:n,plan:'free',answers:{},sessions:[],bookmarks:{},streak:0});
  saveDB();
  currentUser={id:data.user?.id,email:e,name:n};
  if(data.session){
    if(currentUser.id){
      await loadAnswersFromSupabase();
      await loadMergeUserLearningSyncFromSupabase();
      await syncUserLearningToSupabaseNow();
    }
    enterApp();
  }else{
    document.getElementById('reg-err').textContent='確認メールを送信しました。メール内のリンクを開いてからログインしてください。';
  }
}
function demoLogin(){
  loadDB(); const email='demo@example.com';
  if(!db[email]){
    const now=Date.now(),day=86400000, ans={};
    QUESTIONS.forEach((q,i)=>{ ans[q.id]={ans:q.ans,time:10+Math.random()*20,date:now-(4-Math.floor(i/4))*day}; });
    db[email]={name:'デモユーザー',plan:'free',answers:ans,bookmarks:{},
      sessions:[{date:now-5*day,correct:3,total:5,pct:60},{date:now-4*day,correct:4,total:5,pct:80},
                {date:now-3*day,correct:5,total:5,pct:100},{date:now-2*day,correct:3,total:5,pct:60},
                {date:now-1*day,correct:4,total:5,pct:80}],streak:3,bestStreak:3};
    saveDB();
  }
  currentUser={email,name:'デモユーザー'}; enterApp();
}
async function doLogout(){
  if(!_sb) return;
  await flushLearningSyncToSupabase();
  await _sb.auth.signOut();
  currentUser=null;
  // ゲストとして再入場
  loadDB();
  const guestEmail='__guest__';
  if(!db[guestEmail]){db[guestEmail]={name:'ゲスト',plan:'free',answers:{},sessions:[],bookmarks:{},streak:0};saveDB();}
  currentUser={email:guestEmail,name:'ゲスト'};
  enterApp();
}

async function sendPasswordReset(){
  if(!_sb){ alert('ログイン機能を使うには Supabase の設定を index.html に追加してください。'); return; }
  const e=document.getElementById('login-email').value.trim();
  const errEl=document.getElementById('login-err');
  if(!e){errEl.textContent='メールアドレスを入力してから押してください';return}
  errEl.textContent='再設定メールを送信中...';
  const redirectTo=location.origin && location.origin !== 'null'
    ? location.origin + location.pathname
    : undefined;
  const {error}=await _sb.auth.resetPasswordForEmail(e, redirectTo?{redirectTo}:undefined);
  if(error){errEl.textContent='再設定メールを送れませんでした: '+error.message;return}
  errEl.textContent='パスワード再設定メールを送信しました。メールを確認してください。';
}

function showPasswordResetForm(){
  document.getElementById('login-modal').style.display='flex';
  document.getElementById('auth-login').style.display='none';
  document.getElementById('auth-register').style.display='none';
  document.getElementById('auth-reset').style.display='';
  document.querySelectorAll('.auth-tab').forEach(t=>t.classList.remove('active'));
  document.getElementById('reset-err').textContent='新しいパスワードを入力してください。';
}

async function updatePassword(){
  if(!_sb){ alert('ログイン機能を使うには Supabase の設定を index.html に追加してください。'); return; }
  const p=document.getElementById('reset-pw').value;
  const errEl=document.getElementById('reset-err');
  if(!isValidPassword(p)){errEl.textContent=passwordRuleMessage();return}
  errEl.textContent='更新中...';
  const {error}=await _sb.auth.updateUser({password:p});
  if(error){errEl.textContent='更新できませんでした: '+error.message;return}
  errEl.textContent='パスワードを更新しました。次回から新しいパスワードでログインできます。';
  setTimeout(()=>closeLoginModal(),1200);
}

function openLoginModal(){ if(!_sb){ alert('ログイン機能を使うには Supabase の設定を index.html に追加してください。'); return; }
  document.getElementById('login-modal').style.display='flex';
  document.getElementById('auth-login').style.display='';
  document.getElementById('auth-register').style.display='none';
  document.getElementById('auth-reset').style.display='none';
  document.querySelectorAll('.auth-tab').forEach((t,i)=>t.classList.toggle('active',i===0));
  document.getElementById('login-err').textContent='';
  document.getElementById('reg-err').textContent='';
}
function closeLoginModal(){
  document.getElementById('login-modal').style.display='none';
}
	function resetData(){ const u=getUserData();u.answers={};u.sessions=[];u.bookmarks={};u.bookmarkNotes={};u.streak=0;u.bestStreak=0;saveUser(u);gotoPage('quiz-start'); }

function enterApp(){
  document.getElementById('auth-screen').style.display='none';
  document.getElementById('app').style.display='block';
  closeLoginModal();
  const isGuest = currentUser && currentUser.email === '__guest__';
  const loginBtn = document.getElementById('topnav-login-btn');
  const logoutBtn = document.getElementById('topnav-logout-btn');
  if(loginBtn) loginBtn.style.display = (LOGIN_UI_ENABLED && isGuest) ? '' : 'none';
  if(logoutBtn) logoutBtn.style.display = isGuest ? 'none' : '';
  const u=getUserData();
  syncBestStreakFromHistory(u);
  updateDayStreak(u);
  saveUser(u);
  document.getElementById('sb-avatar').textContent=currentUser.name.charAt(0);
  document.getElementById('sb-name').textContent=currentUser.name;
  buildIchiFieldChips(); buildFieldChips(); buildYearGrid(); selIchiCount(10);
  gotoPage(_resolveInitialPage());
  const pastPlay = location.hash.match(/^#past-play-(\d+)$/);
  if (pastPlay) reviewQ(parseInt(pastPlay[1], 10));
  handleDailyFirstVisit();
}

const PAGE_TITLES={'past-config':'過去問形式','quiz':'問題','score':'結果','review':'復習','orig':'実践演習','ichimondou':'一問一答','ichimondou-score':'一問一答・結果'};
const NAV_PAGE_MAP = {'orig':'orig','quiz-start':'quiz-start','review':'review','ichimondou':'ichimondou'};

/*INDEX_SPA_PAGE_SEO*/
// ページごとのSEOメタ情報（SITE_CONFIG から組み立て）
function _cfgBrand(){ return (window.SITE_CONFIG && SITE_CONFIG.brandName) || '消防設備士試験対策マスター'; }
function _cfgExam(){ return (window.SITE_CONFIG && SITE_CONFIG.examName) || '消防設備士'; }
function _cfgQuizStartTitle(){ return '「' + _cfgExam() + '」の問題を解く'; }
function _cfgSiteLabel(){ return _cfgBrand() + '（' + _cfgExam() + '）'; }
function _pageTitleFor(id){ return id === 'quiz-start' ? _cfgQuizStartTitle() : (PAGE_TITLES[id] || ''); }
function _pageSeo(pageTitle, descTemplate, path, hash) {
  const exam = _cfgExam();
  return {
    title: pageTitle + '｜' + _cfgSiteLabel(),
    desc: String(descTemplate).replace(/\{exam\}/g, exam),
    path: path,
    hash: hash || ''
  };
}
// トップ（quiz-start）は <head> に静的に書いた title / description をそのまま使う
// （検索エンジンはJS実行後の値を採用するため、ここで別の文言に書き換えない）。
const _HOME_STATIC_TITLE = document.title;
const _HOME_STATIC_H1 = (document.getElementById('doc-main-h1') || {}).textContent || '';
const _HOME_STATIC_DESC = (document.querySelector('meta[name="description"]') || {}).content || '';
const _HOME_SEO_FALLBACK = _pageSeo(_cfgQuizStartTitle(), '{exam}の学習モードを選択。実践演習・過去問形式・一問一答から選んで学習スタート。', '/', '');
const PAGE_SEO = {
  'quiz-start': { title: _HOME_STATIC_TITLE || _HOME_SEO_FALLBACK.title, desc: _HOME_STATIC_DESC || _HOME_SEO_FALLBACK.desc, path: '/', hash: '' },
  'past-config': _pageSeo('過去問形式の問題', '{exam}の過去問形式の問題を、区分・回・科目別に絞り込んで解けます。', '/#past', '#past'),
  'orig': _pageSeo('実践演習', '{exam}対策の実践演習問題。分野別データで弱点克服。', '/#orig', '#orig'),
  'review': _pageSeo('復習', '不正解・未解答の演習問題を分野別にまとめて復習。弱点問題を集中的に解いて定着率を上げる。', '/#review', '#review'),
  'ichimondou': _pageSeo('一問一答', '{exam}の重要知識を一問一答形式で確認。短時間で基礎知識の定着を進められます。', '/#ichimondou', '#ichimondou')
};
/*/INDEX_SPA_PAGE_SEO*/

function publicCanonicalUrl(seoPath) {
  const base = String((window.SITE_CONFIG && SITE_CONFIG.siteOrigin) || 'https://shikaku-master.jp/shobosetsubishi').replace(/\/$/, '');
  const p = (seoPath || '/').trim();
  if (!p || p === '/' || p === '/index.html') return base + '/';
  // SPA の /#past 等はトップに正規化（ハッシュは別URLとして扱わない）
  if (p.startsWith('/#')) return base + '/';
  if (p.includes('#')) {
    const pathOnly = p.split('#')[0];
    return pathOnly ? base + pathOnly : base + '/';
  }
  return base + (p.startsWith('/') ? p : '/' + p);
}

function _updatePageMeta(id, opts) {
  const skipHistory = opts && opts.skipHistory;
  const seo = PAGE_SEO[id] || PAGE_SEO['quiz-start'];
  // titleを更新
  document.title = seo.title;
  // canonicalを現在のパスに更新（ハッシュのみの仮想パスはトップへ）
  const canonicalEl = document.getElementById('canonical-link');
  if (canonicalEl) canonicalEl.href = publicCanonicalUrl(seo.path);
  // 常設h1を更新（クローラー向け・現在ページを正確に反映）
  const docH1 = document.getElementById('doc-main-h1');
  if (docH1) docH1.textContent = (id === 'quiz-start' && _HOME_STATIC_H1) ? _HOME_STATIC_H1 : seo.title;
  // meta descriptionを更新（なければ作成）
  let metaDesc = document.querySelector('meta[name="description"]');
  if (!metaDesc) { metaDesc = document.createElement('meta'); metaDesc.name = 'description'; document.head.appendChild(metaDesc); }
  metaDesc.content = seo.desc;
  // OGP / Twitter Card も更新（SNS再共有・ブラウザタブ用）
  const ogTitle = document.querySelector('meta[property="og:title"]');
  const ogDesc  = document.querySelector('meta[property="og:description"]');
  const ogUrl   = document.querySelector('meta[property="og:url"]');
  const twTitle = document.querySelector('meta[name="twitter:title"]');
  const twDesc  = document.querySelector('meta[name="twitter:description"]');
  const twAlt   = document.querySelector('meta[name="twitter:image:alt"]');
  if (ogTitle) ogTitle.content = seo.title;
  if (ogDesc)  ogDesc.content  = seo.desc;
  if (ogUrl)   ogUrl.content   = publicCanonicalUrl(seo.path);
  if (twTitle) twTitle.content = seo.title;
  if (twDesc)  twDesc.content  = seo.desc;
  if (twAlt)   twAlt.content   = seo.title;
  // GitHub Pagesでは /review/ のような仮想パスをリロードすると404になるため、
  // 公開環境では常に /#review のようなハッシュURLにする。
  if (!skipHistory && !['quiz','score','ichimondou-score'].includes(id)) {
    if (typeof location !== 'undefined' && location.protocol === 'file:') {
      // file:// では pushState も hash 更新も、環境によって Chrome が
      // 「Unsafe attempt to load URL … from frame」と出すことがあるため URL は触らない
    } else {
      try {
        const hash = seo.hash || '';
        const url = location.pathname.replace(/\/(quiz|dashboard|review).*/, '/') + hash;
        history.pushState({ page: id }, seo.title, url);
      } catch(e) { /* その他 pushState 不可環境 */ }
    }
  }
}


// ===== 一問一答 =====
const FIELD_LABELS = Object.fromEntries(FIELDS.map(f => [f.id, f.name]));
let ichiState = {
  sourcePool: [],
  questions: [],
  idx: 0,
  score: 0,
  attempts: 0,
  answered: false,
  fieldFilter: null,
  count: 10,
  sessionResults: [],
  active: false
};

function selectIchiField(el) {
  el.parentElement.querySelectorAll('.chip').forEach(c => c.classList.remove('on'));
  el.classList.add('on');
}

function syncIchiPageVisibility() {
  const cfg = document.getElementById('ichi-config');
  const play = document.getElementById('ichi-play-wrap');
  if (!cfg || !play) return;
  const showPlay = !!ichiState.active;
  cfg.style.display = showPlay ? 'none' : 'block';
  play.style.display = showPlay ? 'block' : 'none';
}

function shuffleArray(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function collectPracticeQuestionsFlat() {
  if (typeof PRACTICE_QUESTIONS === 'undefined') return [];
  const o = PRACTICE_QUESTIONS;
  return [].concat(o[1] || [], o[2] || [], o[3] || []);
}

/** 問題を解くトップ：目的文に掲載数を括弧で付与（CSV 再生成で更新） */
function formatQuizCountJa(n) {
  return Number(n).toLocaleString('ja-JP');
}
function updateQuizStartModeStats() {
  const pastPurpose = document.getElementById('mode-past-purpose');
  const origPurpose = document.getElementById('mode-orig-purpose');
  let years = 0;
  if (typeof CSV_IMPORTED_PAST_YEAR_COUNT === 'number') {
    years = CSV_IMPORTED_PAST_YEAR_COUNT;
  } else if (typeof YEARS !== 'undefined' && Array.isArray(YEARS)) {
    years = YEARS.length;
  } else if (typeof CSV_IMPORTED_YEAR_LABELS === 'object' && CSV_IMPORTED_YEAR_LABELS) {
    years = Object.keys(CSV_IMPORTED_YEAR_LABELS).length;
  }
  let practiceN = 0;
  if (typeof CSV_IMPORTED_PRACTICE_QUESTION_COUNT === 'number') {
    practiceN = CSV_IMPORTED_PRACTICE_QUESTION_COUNT;
  } else {
    practiceN = collectPracticeQuestionsFlat().length;
  }
  if (pastPurpose) {
    pastPurpose.textContent = years > 0
      ? '本番と同じ科目の並びで解きたい（1440問掲載）'
      : '本番と同じ科目の並びで解きたい';
  }
  // exam-prep: 過去問形式0問なら過去問形式の入口を隠し、モード番号を振り直す
  (function () {
    var hidePast = !(years > 0);
    var card = document.getElementById('mode-past-card');
    if (card) card.style.display = hidePast ? 'none' : '';
    // exam-prep: 実践演習0問なら実践演習の入口も隠す
    var hideOrig = !(practiceN > 0);
    var origCard = document.getElementById('mode-orig-card');
    if (origCard) origCard.style.display = hideOrig ? 'none' : '';
    ['tnav-orig', 'mnav-orig'].forEach(function (id) {
      var el = document.getElementById(id); if (el) el.style.display = hideOrig ? 'none' : '';
    });
    ['tnav-past', 'mnav-past'].forEach(function (id) {
      var el = document.getElementById(id); if (el) el.style.display = hidePast ? 'none' : '';
    });
    if (card && card.parentNode) {
      var n = 0;
      card.parentNode.querySelectorAll('.mode-card-v2').forEach(function (c) {
        if (c.style.display === 'none') return;
        var num = c.querySelector('.mode-num-v2'); n += 1;
        if (num) num.textContent = (n < 10 ? '0' : '') + n;
      });
    }
  })();
  if (origPurpose) {
    origPurpose.textContent = practiceN > 0
      ? '本格的に実力をつけたい（' + formatQuizCountJa(practiceN) + '問以上掲載）'
      : '本格的に実力をつけたい';
  }
  try { applyStudyGradeHash(); renderGradeChips(); } catch (e) {} /* exam-prep: 級のタブと級ごとの問題数 */
}
window.updateQuizStartModeStats = updateQuizStartModeStats;

/** 過去問形式（BASE_QUESTIONS / QUESTIONS）と実践演習を id で重複除去して合体（一問一答・ブックマーク等で共通利用） */
function collectAllBaseQuestions() {
  const seen = new Set();
  const out = [];
  function pushUnique(q) {
    if (!q || q.id == null || seen.has(q.id)) return;
    seen.add(q.id);
    out.push(q);
  }
  (typeof BASE_QUESTIONS !== 'undefined' ? BASE_QUESTIONS : []).forEach(pushUnique);
  if (typeof QUESTIONS !== 'undefined') {
    QUESTIONS.forEach(pushUnique);
  }
  collectPracticeQuestionsFlat().forEach(pushUnique);
  return out;
}
function getBaseQuestionById(id) {
  if(id==null) return undefined;
  const sid=String(id);
  return collectAllBaseQuestions().find(b=>b!=null&&String(b.id)===sid);
}

/** 出題用プール：分野で絞ったうえで全件をシャッフル（セッション開始時・各周回の頭で順序を変える） */
function isIchiConvertibleQuestion(q) {
  const stem = String(q && q.text ? q.text : '');
  const opts = Array.isArray(q && q.opts) ? q.opts.map(o => String(o || '').trim()) : [];
  // 個数問題・組合せ問題は、選択肢が「正しい記述は二つ」等になり、○×の一文として成立しにくい。
  if (/いくつあるか|何個|個数|組合せ|組み合わせ/.test(stem)) return false;
  if (opts.length && opts.every(o => /^(?:正しい|誤っている|誤りのある|適切な|不適切な)?記述は(?:一|二|三|四|ない|[0-9０-９]+)つ/.test(o))) return false;
  if (opts.length && opts.every(o => /^[アイウエオ](?:と[アイウエオ])*$/.test(o))) return false;
  return true;
}

function buildIchiSourcePool(fieldFilter) {
  if (typeof ICHIMONDOU_ROWS !== 'undefined' && Array.isArray(ICHIMONDOU_ROWS) && ICHIMONDOU_ROWS.length) {
    let rows = ICHIMONDOU_ROWS;
    if (fieldFilter) rows = rows.filter(function (r) { return r.field === fieldFilter; });
    else rows = rows.filter(function (r) { return fieldGrade(r.field) === studyGrade; }); /* exam-prep: 全分野は選んだ級の中だけ */
    const items = rows.map(function (r) {
      return {
        _fromIchimondouCsv: true,
        id: r.id,
        field: r.field,
        statement: String(r.statement || '').trim(),
        correctAnswer: !!r.correctAnswer,
        exp: r.exp || '',
        publicPath: r.publicPath || '',
        level: 1,
      };
    });
    return shuffleArray(items);
  }
  const all = collectAllBaseQuestions().filter(q => {
    if (fieldFilter && q.field !== fieldFilter) return false;
    if (!isIchiConvertibleQuestion(q)) return false;
    const opts = Array.isArray(q.opts) ? q.opts : [];
    const a = Number(q.ans);
    return opts.length >= 2 && Number.isFinite(a) && a >= 0 && a < opts.length;
  });
  return shuffleArray(all.slice());
}

/** 過去問形式stemに残る「正しいものはどれか」等の4択指示を、○×の一問一答向けに取り除く */
function adaptStemMcInstructionsForIchimondou(text){
  if(!text||typeof text!=='string') return text;
  let s=text;
  const strips=[
    /次の記述のうち[、,　\s]*誤りがあるものはどれか[。．]?/g,
    /次の記述のうち[、,　\s]*誤っているものはどれか[。．]?/g,
    /次の記述のうち[、,　\s]*正しいものはどれか[。．]?/g,
    /次の記述について[、,　\s]*誤っているものはどれか[。．]?/g,
    /次の記述について[、,　\s]*正しいものはどれか[。．]?/g,
    /次の各記述のうち[、,　\s]*誤っているものはどれか[。．]?/g,
    /次の各記述のうち[、,　\s]*正しいものはどれか[。．]?/g,
    /次の各記述について[、,　\s]*正しいものはどれか[。．]?/g,
    /次のうち[、,　\s]*誤っているものはどれか[。．]?/g,
    /次のうち[、,　\s]*正しいものはどれか[。．]?/g,
    /次の記述について[、,　\s]*適切なものはどれか[。．]?/g,
    /誤っている記述はどれか[。．]?/g,
    /誤りがあるものはどれか[。．]?/g,
    /正しい記述はどれか[。．]?/g,
    /誤っているものはどれか[。．]?/g,
    /誤りのあるものはどれか[。．]?/g,
    /適切なものはどれか[。．]?/g,
    /妥当なものはどれか[。．]?/g,
    /正しくないものはどれか[。．]?/g,
    /正しいものはどれか[。．]?/g,
  ];
  strips.forEach(re=>{ s=s.replace(re,''); });
  // 「〜を選びなさい」「〜はどれか」が残ると、一問一答で文が途切れるため追加除去する。
  s=s
    .replace(/以下の(?:1から4までの|１から４までの)?記述のうち[、,　\s]*[^。．]*(?:を選びなさい|はどれか|どれか)[。．]?/g,'')
    .replace(/次の(?:1から4までの|１から４までの)?記述のうち[、,　\s]*[^。．]*(?:を選びなさい|はどれか|どれか)[。．]?/g,'')
    .replace(/(?:正しい|誤っている|適切な|不適切な|妥当な|正しくない)もの(?:がいくつあるか)?(?:を選びなさい|はどれか|どれか)[。．]?/g,'')
    .replace(/(?:正しい|誤っている|適切な|不適切な|妥当な|正しくない)記述(?:がいくつあるか)?(?:を選びなさい|はどれか|どれか)[。．]?/g,'')
    .replace(/(?:誤り|誤りのある|誤りがある)もの(?:がいくつあるか)?(?:を選びなさい|はどれか|どれか)[。．]?/g,'')
    .replace(/(?:組合せ|組み合わせ)(?:はどれか|を選びなさい)[。．]?/g,'')
    .replace(/([^。．]+?)(?:もの|記述|項目|内容|の)はどれか[。．]?/g,'$1ものとして')
    .replace(/([^。．]+?)に含まれるのはどれか[。．]?/g,'$1に含まれるものとして')
    .replace(/([^。．]+?)はどれか[。．]?/g,'$1として')
    .replace(/についての\s*$/g,'について')
    .replace(/に関する\s*$/g,'に関して');
  s=s.replace(/[、，]\s*$/gm,'').replace(/\n{3,}/g,'\n\n').replace(/([。．!?！？])\s*\1+/g,'$1').trim();
  return s;
}

/** 一問一答：選択肢テキストだけでは文脈が欠けることがあるため、問題文（stem）と組み立てる */
function composeIchiJudgementStatement(baseQ, optIdx){
  const opt=(baseQ.opts&&baseQ.opts[optIdx]!=null)?String(baseQ.opts[optIdx]).trim():'';
  const stemRaw=(baseQ.text||'').trim();
  const stem=stemRaw?adaptStemMcInstructionsForIchimondou(formatExamQuestionBodyText(stemRaw)).trim():'';
  if(!stem) return normalizeIchiOptionAsSentence(opt);
  if(!opt) return stem;
  const norm=s=>s.replace(/[\s　\r\n]+/g,'');
  if(norm(opt).length > 12 && norm(stem).includes(norm(opt))) return normalizeIchiOptionAsSentence(stem);
  return buildIchiJudgementSentence(stem,opt);
}

function normalizeIchiOptionAsSentence(opt){
  const body=String(opt||'').trim();
  if(!body) return '';
  if(/[。．!?！？]$/.test(body)) return body;
  return body+'。';
}

function buildIchiJudgementSentence(stem,opt){
  const s=String(stem||'').trim().replace(/[、，。．\s　]+$/,'');
  const o=String(opt||'').trim().replace(/[。．\s　]+$/,'');
  if(!s) return normalizeIchiOptionAsSentence(o);
  if(!o) return normalizeIchiOptionAsSentence(s);
  // 「〜として」「〜について」など、選択肢だけでは述語が欠ける見出し型のstemは判定文に包む。
  if(/(として|について|に関して|に関する|の場合|において|に関する判例の立場として)$/.test(s)){
    return s+'、「'+o+'」という記述は正しい。';
  }
  // 選択肢が名詞句・体言止めに近い場合も、○×判定できる一文にする。
  if(!/[。．!?！？]$/.test(opt) && !/(である|できる|できない|必要がある|必要はない|該当する|該当しない|有効である|無効である|正しい|誤りである)$/.test(o)){
    return s+'、「'+o+'」という記述は正しい。';
  }
  return s+'、「'+o+'」という記述は正しい。';
}

function getIchiAnswerTruthForBase(q) {
  const stem = String(q && q.text ? q.text : '');
  // 個数・組合せ問題は「その選択肢が結論として合っているか」を問うため、正解肢を○として扱う。
  if (/組合せ|組み合わせ|いくつ|何個|個数/.test(stem)) return true;
  // 「誤っているもの」「不適切なもの」系は、元問の正解肢そのものが誤文なので○×を反転する。
  if (/誤っている|誤りがある|誤りのある|正しくない|不適切|妥当でない/.test(stem)) return false;
  return true;
}

function buildIchiItemFromBase(q) {
  const opts = Array.isArray(q.opts) ? q.opts : [];
  const ansIdx = Number(q.ans);
  const answerTruth = getIchiAnswerTruthForBase(q);
  const wrongIdxs = opts.map((_, i) => i).filter(i => i !== ansIdx);
  let optIdx, correctAnswer;
  if (wrongIdxs.length && Math.random() < 0.5) {
    optIdx = wrongIdxs[Math.floor(Math.random() * wrongIdxs.length)];
    correctAnswer = !answerTruth;
  } else {
    optIdx = ansIdx;
    correctAnswer = answerTruth;
  }
  const statement = composeIchiJudgementStatement(q, optIdx);
  const freqEvidence = getFrequencyEvidence(q);
  return {
    id: q.id,
    field: q.field,
    statement,
    correctAnswer,
    exp: q.exp || '',
    level: q.level,
    ans: q.ans,
    optIdx,
    freqEvidence
  };
}

/** ○×の合否から、既存の4択ログ（u.answers / バッジ / ミッション）と整合する選択肢インデックスを決める（正解なら本命肢、不正解ならそれ以外の肢） */
function computeIchiStoredMcAnsIndex(ichiItem, userAnswer){
  const baseQ=getBaseQuestionById(ichiItem.id);
  if(!baseQ||baseQ.ans==null||baseQ.ans==='') return 0;
  const correctIdx=Number(baseQ.ans);
  const ok=userAnswer===ichiItem.correctAnswer;
  if(ok) return correctIdx;
  const opts=Array.isArray(baseQ.opts)?baseQ.opts:[];
  for(let i=0;i<opts.length;i++) if(i!==correctIdx) return i;
  return correctIdx===0?1:0;
}

function ensureIchiQuestionAt(idx) {
  const L = ichiState.sourcePool.length;
  if (!L) return;
  while (ichiState.questions.length <= idx) {
    const pos = ichiState.questions.length;
    if (pos > 0 && pos % L === 0) {
      ichiState.sourcePool = shuffleArray(ichiState.sourcePool.slice());
    }
    const base = ichiState.sourcePool[pos % L];
    if (base && base._fromIchimondouCsv) {
      ichiState.questions.push({
        id: base.id,
        field: base.field,
        statement: base.statement,
        correctAnswer: base.correctAnswer,
        exp: base.exp,
        publicPath: base.publicPath,
        level: base.level,
        ans: null,
        optIdx: null,
        freqEvidence: null,
      });
    } else {
      ichiState.questions.push(buildIchiItemFromBase(base));
    }
  }
}

function updateIchiSessionHud() {
  const n = ichiState.idx + 1;
  document.getElementById('ichi-prog-label').textContent = '第 ' + n + ' 問';
  const att = ichiState.attempts;
  const el = document.getElementById('ichi-rate');
  if (el) {
    el.textContent = att > 0
      ? '正答率 ' + Math.round((100 * ichiState.score) / att) + '%（' + ichiState.score + '/' + att + '）'
      : '正答率 —';
  }
  const poolLen = Math.max(ichiState.sourcePool.length, 1);
  const fill = document.getElementById('ichi-prog-fill');
  if (fill) {
    const cycle = ((ichiState.idx % poolLen) + poolLen) % poolLen;
    fill.style.width = (cycle / poolLen * 100) + '%';
  }
}

function selIchiCount(n) {
  ichiState.count = n;
  [5, 10, 30, 0].forEach(v => {
    const el = document.getElementById('icb' + v);
    if (el) el.classList.toggle('on', v === n);
  });
}

function beginIchimondouSession() {
  const chip = document.querySelector('#ichi-field-chips .chip.on');
  const raw = chip ? chip.getAttribute('data-field') : '';
  const fieldFilter = raw === '' || raw == null ? null : raw;
  const pool = buildIchiSourcePool(fieldFilter);
  if (!pool.length) {
    alert('この分野に問題データがありません。別の分野を選んでください。');
    return;
  }
  ichiState.sourcePool = pool;
  ichiState.questions = [];
  ichiState.idx = 0;
  ichiState.score = 0;
  ichiState.attempts = 0;
  ichiState.answered = false;
  ichiState.sessionResults = [];
  ichiState.fieldFilter = fieldFilter;
  ichiState.active = true;
  syncIchiPageVisibility();
  document.body.classList.add('is-solving');
  showIchiQuestion();
}

function startIchimondou() {
  ichiState.active = false;
  ichiState.sourcePool = [];
  ichiState.questions = [];
  ichiState.idx = 0;
  ichiState.score = 0;
  ichiState.attempts = 0;
  ichiState.answered = false;
  ichiState.sessionResults = [];
  gotoPage('ichimondou');
  syncIchiPageVisibility();
}

function continueIchiSession() {
  syncMissionPopupBaseline();
  const fieldFilter = ichiState.fieldFilter;
  const pool = buildIchiSourcePool(fieldFilter);
  if (!pool.length) {
    alert('この分野に問題データがありません。別の分野を選んでください。');
    return;
  }
  ichiState.sourcePool = pool;
  ichiState.questions = [];
  ichiState.idx = 0;
  ichiState.score = 0;
  ichiState.attempts = 0;
  ichiState.answered = false;
  ichiState.sessionResults = [];
  ichiState.active = true;
  syncIchiPageVisibility();
  document.body.classList.add('is-solving');
  gotoPage('ichimondou');
  showIchiQuestion();
}

function retryWrongIchi() {
  const wrong = (ichiState.sessionResults || []).filter(r => !r.correct).map(r => r.q);
  if (!wrong.length) return;
  syncMissionPopupBaseline();
  ichiState.questions = wrong.slice();
  ichiState.sourcePool = wrong.slice();
  ichiState.idx = 0;
  ichiState.score = 0;
  ichiState.attempts = 0;
  ichiState.answered = false;
  ichiState.sessionResults = [];
  ichiState.count = wrong.length;
  ichiState.active = true;
  syncIchiPageVisibility();
  document.body.classList.add('is-solving');
  gotoPage('ichimondou');
  showIchiQuestion();
}

function formatIchiStatementLead(statement) {
  return (statement || '').trim();
}

function showIchiQuestion() {
  ensureIchiQuestionAt(ichiState.idx);
  const q = ichiState.questions[ichiState.idx];
  document.getElementById('ichi-field').textContent = FIELD_LABELS[q.field] || q.field;
  document.getElementById('ichi-statement').textContent = formatIchiStatementLead(q.statement);
  updateBookmarkButton(q, 'ichi-bookmark-btn');
  document.getElementById('ichi-btn-maru').disabled = false;
  document.getElementById('ichi-btn-batu').disabled = false;
  document.getElementById('ichi-btn-maru').className = 'ichi-btn maru';
  document.getElementById('ichi-btn-batu').className = 'ichi-btn batu';
  document.getElementById('ichi-btns')?.classList.remove('answered');
  const result = document.getElementById('ichi-result');
  result.className = 'ichi-result';
  document.getElementById('ichi-next-btn').className = 'ichi-next-btn';
  ichiState.answered = false;
  ichiState.qStarted = Date.now();
  updateIchiSessionHud();
  updateIchiKeyHint(true);
  syncIchiMobileLayout();
  renderBookmarkNote(q, 'ichi-bookmark-note-wrap');
}
function syncIchiMobileLayout(){
  const wrap=document.getElementById('ichi-play-wrap');
  const page=document.getElementById('page-ichimondou');
  if(!wrap) return;
  const mobile=window.matchMedia && window.matchMedia('(max-width: 700px)').matches;
  const active=typeof ichiState!=='undefined' && ichiState.active;
  const unanswered=active && !ichiState.answered;
  wrap.classList.toggle('ichi-play-wrap--fixed-ops', !!(mobile && unanswered));
  if(page) page.classList.toggle('ichi-fixed-ops-page', !!(mobile && unanswered));
}
window.addEventListener('resize', syncIchiMobileLayout, {passive:true});
function updateIchiKeyHint(show){
  const el=document.getElementById('ichi-key-hint');
  if(!el) return;
  if(!show){ el.hidden=true; el.innerHTML=''; return; }
  el.innerHTML='<span class="opts-key-hint-label">キーボード</span><span class="opts-key-cap" aria-hidden="true">1</span><span class="opts-key-hint-label">○</span><span class="opts-key-cap" aria-hidden="true">2</span><span class="opts-key-hint-label">×</span><span class="opts-key-hint-label">で回答</span>';
  el.hidden=false;
}

function toggleIchiBookmark() {
  const q = ichiState.questions[ichiState.idx];
  toggleBookmarkForQuestion(q, { btnId: 'ichi-bookmark-btn', noteWrapId: 'ichi-bookmark-note-wrap' });
}

/** 一問一答は○×のみ。4択比較や「誤りの〜」などのメタ文言は削除し、条文・論点の説明中心に整える */
function adaptExplanationForIchimondou(text) {
  if (!text || typeof text !== 'string') return '';
  const CUT = ''; // 番号・アイウエ除去などにのみ使用（「他の選択肢」を空にしない→主語欠落を防ぐ）
  let s = text;
  const pairs = [
    [/正解の選択肢/g, '論点として正しいこと'],
    [/不正解の選択肢/g, '誤りとされる記述'],
    [/誤答選択肢/g, '誤りとされる記述'],
    [/誤りの選択肢/g, '誤りとされる記述'],
    [/他の選択肢/g, 'その他の記述'],
    [/選択肢\s*[1-4１-４]\s*(?:番(?:目)?)?/g, 'この記述'],
    [/選択肢\s*[０-９0-9]+\s*(?:番(?:目)?)?/g, 'この記述'],
    [/各選択肢について/g, 'この論点について'],
    [/各選択肢は/g, '要件として'],
    [/各選択肢を/g, '条文の趣旨として'],
    [/各選択肢が/g, '各要件が'],
    [/各選択肢に/g, '各要件に'],
    [/各選択肢の/g, '要件ごとの'],
    [/各選択肢/g, '各要件'],
    [/選択肢のうち/g, '要件としては'],
    [/選択肢の/g, 'この文の'],
    [/選択肢を/g, '記述を'],
    [/選択肢は/g, 'この記述は'],
    [/選択肢が/g, 'この記述が'],
    [/選択肢に/g, 'この記述に'],
    [/選択肢も/g, 'この記述も'],
    [/選択肢や/g, 'この記述や'],
    [/選択肢など/g, 'この記述など'],
    [/選択肢と/g, 'この記述と'],
    [/選択肢（/g, '記述（'],
    [/選択肢/g, 'この記述'],
  ];
  for (let i = 0; i < pairs.length; i++) {
    s = s.replace(pairs[i][0], pairs[i][1]);
  }
  // 元の4択の番号・アイウエ（「4は誤り」「正解は3」「イは正しい」等）を一問一答向けに除去
  const nz = '(?<![0-9０-９])';
  [
    [/正解[：:]\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/正解[：:]\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/正解(は|が|も)[,，、]?\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/正解(は|が|も)[,，、]?\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/答え[：:]\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/答え[：:]\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/答え(は|が|も)[,，、]?\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/答え(は|が|も)[,，、]?\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/解答[：:]\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/解答[：:]\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/解答(は|が|も)[,，、]?\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/解答(は|が|も)[,，、]?\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/不正解[：:]\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/不正解[：:]\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/不正解(は|が|も)[,，、]?\s*([1-4１-４])(?:\s*番(?:目)?)?(?:\s*(?:のみ|だけ))?/g, CUT],
    [/不正解(は|が|も)[,，、]?\s*([アイウエオ])(?:\s*(?:のみ|だけ))?/g, CUT],
    [/([アイウエオ])(は|が|も)\s*誤り/g, CUT],
    [/([アイウエオ])(は|が|も)\s*正しい/g, CUT],
    [/([アイウエオ])(は|が|も)\s*不正解/g, CUT],
    [/([アイウエオ])(は|が|も)\s*正解(?=[。．、，：；\s\n\r）】〕]|$)/g, CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:番|問目)?\\s*(は|が|も)\\s*誤り', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:番|問目)?\\s*(は|が|も)\\s*正しい', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:番|問目)?\\s*(は|が|も)\\s*不正解', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:のみ|だけ)\\s*誤り', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:のみ|だけ)\\s*正しい', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:のみ|だけ)\\s*正解(?=[。．、，：；\\s\\n\\r）】〕]|$)', 'g'), CUT],
    [new RegExp(nz + '([1-4１-４])\\s*(?:番|問目)?\\s*(は|が|も)\\s*正解(?=[。．、，：；\\s\\n\\r）】〕]|$)', 'g'), CUT],
    [/「\s*([1-4１-４])\s*」(は|が)\s*誤り/g, CUT],
    [/「\s*([1-4１-４])\s*」(は|が)\s*正しい/g, CUT],
    [/[（(]\s*([1-4１-４])\s*[）)]\s*(は|が)\s*誤り/g, CUT],
    [/[（(]\s*([1-4１-４])\s*[）)]\s*(は|が)\s*正しい/g, CUT],
  ].forEach(([re, rep]) => { s = s.replace(re, rep); });
  // 旧「選択肢→別の文」由来の破綻文・孤立した番号を除去
  s = s.replace(/正解は別の文[^。．\n]*[。．]?/g, '')
    .replace(/不正解は別の文[^。．\n]*[。．]?/g, '')
    .replace(/この記述\s*[1-4１-４](?:番(?:目)?)?/g, 'この記述');
  // 「他の選択肢」を空に置換した際の残骸「は、主体・手続…」などを除去
  let prevOrphan;
  do {
    prevOrphan = s;
    s = s.replace(/^[、，。\s　]*(は|も|が)[、，][^。\n]{2,400}[。．]/u, '');
    s = s.replace(/(^|[。．])\s*(は|も|が)[、，][^。\n]{2,400}[。．]/gu, '$1');
  } while (prevOrphan !== s);
  s = s
    .replace(/[　 \t\r\n]{2,}/g, ' ')
    .replace(/、+/g, '、')
    .replace(/\s*、\s*、+/g, '、')
    .replace(/、[。．]+/g, '。')
    .replace(/。\s*。+/g, '。')
    .replace(/(^|[。．])\s*、+/g, '$1')
    .replace(/^\s*[、，。\s．]+/, '')
    .replace(/[、，。\s]+$/, '')
    .trim();
  let prevParen;
  do {
    prevParen = s;
    s = s
      .replace(/（(?:[、。．・…\s　])*）/g, '')
      .replace(/\((?:[,.\uff0e…\s]|　)*\)/g, '')
      .replace(/[（(]\s*[）)]\s*/g, '');
  } while (prevParen !== s);
  s = s
    .replace(/^[、，。．）】〕\s]+/, '')
    .replace(/^[）】〕]\s+/g, '')
    .replace(/[、，。\s　]+$/, '')
    .replace(/\s*[、，]+\s*[、，。]+/g, '、')
    .replace(/\s+/g, ' ')
    .replace(/[（(]\s*$/g, '')
    .replace(/^\s*[）)]/g, '')
    .trim();
  if (!s.replace(/[。．\s　]/g, '')) return '論点となる法令・条文の要件を確認し、問題文との対応を整理してください。';
  return s;
}

function answerIchi(userAnswer) {
  if (!ichiState.active || ichiState.answered) return;
  ichiState.answered = true;
  const q = ichiState.questions[ichiState.idx];
  const correct = userAnswer === q.correctAnswer;
  ichiState.attempts++;
  if (correct) ichiState.score++;
  ichiState.sessionResults = ichiState.sessionResults || [];
  ichiState.sessionResults.push({ q, correct });
  const baseQ = getBaseQuestionById(q.id);
  const elapsed = ichiState.qStarted ? (Date.now() - ichiState.qStarted) / 1000 : 0;
  const pickedIdx = baseQ
    ? computeIchiStoredMcAnsIndex(q, userAnswer)
    : (userAnswer === q.correctAnswer ? 0 : 1);
  const u = getUserData();
  if (u) {
    bumpDailyAnswerAttemptCount(u);
  }
  if (u) {
    u.answers = u.answers || {};
    u.answers[q.id] = { ans: pickedIdx, time: elapsed, date: Date.now() };
    if (correct) {
      u.streak = (u.streak || 0) + 1;
      u.bestStreak = Math.max(u.bestStreak || 0, u.streak);
    } else {
      u.streak = 0;
    }
    saveUser(u);
    if (baseQ) {
      saveAnswerToSupabase(baseQ, pickedIdx, correct, elapsed);
    }
    const newBadges = checkAndAwardBadges({ correct, sessionResults: [], u });
    if (newBadges.length) saveUser(u);
    enqueueBadgeEarnPopups(newBadges);
    checkMissionAllComplete();
  }
  if (u) {
    saveUser(u);
    scheduleStudyDiaryNudgeCheck();
  }
  document.getElementById('ichi-btn-maru').disabled = true;
  document.getElementById('ichi-btn-batu').disabled = true;
  document.getElementById('ichi-btns')?.classList.add('answered');
  if (q.correctAnswer === true) {
    document.getElementById('ichi-btn-maru').className += ' correct-hl';
    if (!correct) document.getElementById('ichi-btn-batu').className += ' wrong-hl';
  } else {
    document.getElementById('ichi-btn-batu').className += ' correct-hl';
    if (!correct) document.getElementById('ichi-btn-maru').className += ' wrong-hl';
  }
  const badge = document.getElementById('ichi-result-badge');
  const exp = document.getElementById('ichi-result-exp');
  badge.className = 'ichi-result-badge ' + (correct ? 'ok' : 'ng');
  badge.textContent = correct ? '✓ 正解' : '✗ 不正解';
  badge.textContent += '　（' + (q.correctAnswer ? '正解は○' : '正解は×') + '）';
  exp.textContent = adaptExplanationForIchimondou(q.exp || '');
  const resultBox = document.getElementById('ichi-result');
  resultBox.className = 'ichi-result show ' + (correct ? 'ok' : 'ng');
  document.getElementById('ichi-next-btn').className = 'ichi-next-btn show';
  updateIchiSessionHud();
  updateIchiKeyHint(false);
  syncIchiMobileLayout();
  renderBookmarkNote(q, 'ichi-bookmark-note-wrap');
}

function nextIchi() {
  if (ichiState.count > 0 && ichiState.attempts >= ichiState.count) {
    showIchiScore();
    return;
  }
  ichiState.idx++;
  window.scrollTo({ top: 0, behavior: 'instant' });
  showIchiQuestion();
}

function endIchimondouSession() {
  if (!ichiState.active) return;
  if (ichiState.attempts === 0 && !confirm('まだ1問も解答していません。終了してよいですか？')) return;
  showIchiScore();
}

function showIchiScore() {
  ichiState.active = false;
  syncIchiMobileLayout();
  const s = ichiState.score;
  const att = ichiState.attempts;
  const u = getUserData();
  if (u && att > 0) {
    const pct = Math.round(s / att * 100);
    u.sessions = u.sessions || [];
    u.sessions.push({ date: Date.now(), correct: s, total: att, pct, mode: 'ichi' });
    saveUser(u);
    const ichiResults = [
      ...Array.from({ length: s }, () => ({ correct: true })),
      ...Array.from({ length: att - s }, () => ({ correct: false })),
    ];
    const newBadges = checkAndAwardBadges({ correct: s === att, sessionResults: ichiResults, u });
    if (newBadges.length) saveUser(u);
    enqueueBadgeEarnPopups(newBadges);
    checkMissionAllComplete();
  }
  gotoPage('ichimondou-score');
  document.getElementById('ichi-score-num').textContent = s;
  const denom = document.getElementById('ichi-score-denom');
  if (denom) denom.textContent = '/ ' + att + '問中';
  const attEl = document.getElementById('ichi-score-attempts');
  if (attEl) attEl.textContent = String(att);
  const pctEl = document.getElementById('ichi-score-pct');
  if (pctEl) pctEl.textContent = att > 0 ? Math.round(s / att * 100) + '%' : '—';
  const labels = ['まずは継続が大事！', '少しずつ定着してきています', '半分以上正解！', '良い調子です', 'かなり身についています！', '完璧です！'];
  const ratio = att > 0 ? s / att : 0;
  const li = Math.min(Math.floor(ratio * (labels.length - 0.001)), labels.length - 1);
  document.getElementById('ichi-score-label').textContent = labels[Math.max(0, li)];
  const wrongIchi = (ichiState.sessionResults || []).filter(r => !r.correct).length;
  const retryIchiBtn = document.getElementById('btn-retry-wrong-ichi');
  if (retryIchiBtn) {
    retryIchiBtn.style.display = wrongIchi > 0 ? '' : 'none';
    retryIchiBtn.textContent = '間違えた' + wrongIchi + '問を復習';
  }
  renderScorePaidMockPromo({ wrapId: 'ichi-score-paid-mock-wrap', variant: 'ichi', scorePct: att > 0 ? Math.round(s / att * 100) : null });
}
function shareIchiResultToX(){
  const s = ichiState.score;
  const att = ichiState.attempts;
  const pct = att > 0 ? Math.round(s / att * 100) : 0;
  openTwitterShareIntent(getSiteShareLabel() + `で一問一答を解きました。\n正答率 ${pct}%（${s}/${att}問）\n合格を目指して学習を続けています。`);
}

function gotoPage(id, opts){
  if(id==='ichimondou') syncIchiPageVisibility();
  if(id!=='quiz') showNextBtn(false, null);
  document.body.classList.toggle('is-solving', id==='quiz' || (id==='ichimondou' && ichiState.active));
  document.querySelectorAll('.page').forEach(p=>p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n=>n.classList.remove('active'));
  document.getElementById('page-'+id).classList.add('active');
  document.getElementById('topbar-title').textContent=_pageTitleFor(id);
  // SEOメタ情報・URL更新
  _updatePageMeta(id, opts);
  // top nav active state
  // topnav: orig / past / dash / review
  {
    const fromOrig = (id==='quiz'||id==='score') && quizState.mode==='orig';
    const fromPastNav = !fromOrig && (id==='past-config'||(id==='quiz'&&quizState.mode==='past')||(id==='score'&&quizState.mode==='past'));
    const map = {
      'orig':     id==='orig' || fromOrig,
      'past':     fromPastNav,
      'ichimondou': id==='ichimondou' || id==='ichimondou-score',
      'review':   id==='review',
    };
    Object.entries(map).forEach(([k,active])=>{
      const tn = document.getElementById('tnav-'+k);
      if(tn) tn.classList.toggle('active', active);
      const mn = document.getElementById('mnav-'+k);
      if(mn) mn.classList.toggle('active', active);
    });
  }
  // mnav-top: TOPページ（quiz-start）のときだけアクティブ
  const mnavTop = document.getElementById('mnav-top');
  if(mnavTop) mnavTop.classList.toggle('active', id==='quiz-start');
  // mnav-quiz-start（過去問形式）: past-config / 過去問形式モードの quiz・score のときアクティブ
  const mnavPast = document.getElementById('mnav-quiz-start');
  if(mnavPast){
    const fromPast = (id==='quiz'||id==='score') && quizState.mode==='past';
    mnavPast.classList.toggle('active', id==='past-config' || fromPast);
  }
  closeSidebar();
  if(id==='review')      renderReview();
  if(id==='orig')        renderOrigPage();
  // renderTopAffiliateBanner は後段の <script> で定義されるため、初回表示（__bootApp）時は未定義。
  // 未定義のまま呼ぶと例外で gotoPage 以降（GA4 の page_view・ログイン状態の復元）が止まる。初回分は init() が描画する。
  if(id==='quiz-start')  { renderDailyStatus(); updateQuizStartModeStats(); if(typeof renderTopAffiliateBanner==='function') renderTopAffiliateBanner(); }
  if(id==='past-config') buildYearGrid();
  try {
    if (typeof window.ga4PageView === "function") {
      window.ga4PageView(location.pathname + location.search + location.hash, document.title);
    }
  } catch (_ga4e) {}
  window.scrollTo(0,0);
}

// ブラウザの戻る/進むボタン対応
window.addEventListener('popstate', function(e) {
  if (e.state && e.state.page) {
    gotoPage(e.state.page, {skipHistory: true});
    return;
  }
  const initial = _resolveInitialPage();
  if (initial && initial !== 'quiz-start') gotoPage(initial, {skipHistory: true});
});

// URLハッシュに基づいた初期ページ解決
function _resolveInitialPage() {
  const hash = location.hash || '';
  const path = location.pathname || '';
  const pathMap = {
    '/quiz/past/':   'past-config',
    '/quiz/orig/':   'orig',
    '/quiz/ichimondou/': 'ichimondou',
    '/review/':      'review'
  };
  const hashMap = {
    '#past':'past-config','#orig':'orig','#ichimondou':'ichimondou',
    '#review':'review','#mocktest':'mocktest'
  };
  if (/^#past-g\d+$/.test(hash)) return 'past-config';
  if (/^#orig-g\d+$/.test(hash)) return 'orig';
  if (/^#ichimondou-g\d+$/.test(hash)) return 'ichimondou';
  return pathMap[path] || hashMap[hash] || 'quiz-start';
}

// ===== STATS =====
let dashPeriodMode = 'all';
function getDashPeriodRange(){
  const now=new Date();
  let from=null, to=null;
  if(dashPeriodMode==='today'){
    from=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime();
    to=new Date(now.getFullYear(),now.getMonth(),now.getDate()+1).getTime();
  }else if(dashPeriodMode==='month'){
    from=new Date(now.getFullYear(),now.getMonth(),1).getTime();
    to=new Date(now.getFullYear(),now.getMonth()+1,1).getTime();
  }else if(dashPeriodMode==='week'){
    const start=startOfWeek(now);
    from=start.getTime();
    const end=new Date(start); end.setDate(start.getDate()+7);
    to=end.getTime();
  }else if(dashPeriodMode==='custom'){
    const fromVal=document.getElementById('dash-date-from')?.value;
    const toVal=document.getElementById('dash-date-to')?.value;
    if(fromVal) from=new Date(fromVal+'T00:00:00').getTime();
    if(toVal){
      const end=new Date(toVal+'T00:00:00');
      end.setDate(end.getDate()+1);
      to=end.getTime();
    }
  }
  return {from,to};
}
function isInDashPeriod(ts){
  if(!ts) return false;
  const {from,to}=getDashPeriodRange();
  if(from!==null && ts<from) return false;
  if(to!==null && ts>=to) return false;
  return true;
}
function setDashPeriod(mode){
  dashPeriodMode=mode;
  if(mode==='custom'){
    const fromEl=document.getElementById('dash-date-from');
    const toEl=document.getElementById('dash-date-to');
    if(fromEl && toEl && !fromEl.value && !toEl.value){
      const now=new Date();
      fromEl.value=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-01`;
      toEl.value=localDateKey(now);
    }
  }
  ['all','today','month','week','custom'].forEach(m=>{
    document.getElementById('dash-period-'+m)?.classList.toggle('on',m===mode);
  });
  document.getElementById('dash-period-custom-row')?.classList.toggle('open',mode==='custom');
  if(typeof renderDashPeriodStats==='function') renderDashPeriodStats();
}
function answeredInPeriod(u,q){
  const a=u?.answers?.[q.id];
  return a && (dashPeriodMode==='all' || isInDashPeriod(a.date));
}
function fieldStats(fid){
  const u=getUserData(), qs=allPracticeQuestions().filter(q=>q.field===fid);
  const ans=qs.filter(q=>answeredInPeriod(u,q)), ok=ans.filter(q=>u.answers[q.id].ans===q.ans);
  return {total:qs.length,answered:ans.length,correct:ok.length,pct:ans.length>0?Math.round(ok.length/ans.length*100):null};
}
function yearStats(y){
  const u=getUserData(), qs=QUESTIONS.filter(q=>q.year===y);
  const ans=qs.filter(q=>answeredInPeriod(u,q)), ok=ans.filter(q=>u.answers[q.id].ans===q.ans);
  return {total:qs.length,answered:ans.length,correct:ok.length,pct:ans.length>0?Math.round(ok.length/ans.length*100):null};
}
function performanceTagHTML(pct){
  if(pct===null) return '';
  let label='苦手', cls='tag-red';
  if(pct>=85){ label='得意'; cls='tag-green'; }
  else if(pct>=70){ label='順調'; cls='tag-blue'; }
  else if(pct>=50){ label='要復習'; cls='tag-gray'; }
  return `<span class="tag ${cls}" style="font-size:9px;margin-left:4px">${label}</span>`;
}
function renderFieldBars(cid){
  const el=document.getElementById(cid); if(!el)return;
  /* exam-prep: 中級・上級の区分は解いたことがあるときだけ出す */
  el.innerHTML=FIELDS.filter(f=>!(f.grade&&f.grade!==16)||fieldStats(f.id).pct!==null).map(f=>{
    const s=fieldStats(f.id), pct=s.pct!==null?s.pct:0;
    return `<div class="field-row"><div class="field-row-head">
      <span class="field-row-name">${f.name}${performanceTagHTML(s.pct)}</span>
      <span class="field-row-pct">${s.pct!==null?s.pct+'%':'—'}</span>
    </div><div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${f.color}"></div></div></div>`;
  }).join('');
}

// ===== DASHBOARD =====
let analyticsCalendarMonth = null;
let analyticsCalendarWeek = null;
let analyticsCalendarMode = 'month';
let studyDiaryEditingDate = null;
function renderFieldBarsWrap(){
  renderFieldBars('field-bars-wrap');
}
/** 期間フィルタ適用時の連続正解（最新から連続して正解した件数） */
function computeAnswerStreakForDash(u){
  if(!u||dashPeriodMode==='all') return u.streak||0;
  const items=[];
  allPracticeQuestions().forEach(q=>{
    const a=u.answers[q.id];
    if(!a||typeof a.ans==='undefined'||!a.date||!isInDashPeriod(a.date)) return;
    items.push({t:new Date(a.date).getTime(), ok:a.ans===q.ans});
  });
  items.sort((a,b)=>b.t-a.t);
  let streak=0;
  for(let i=0;i<items.length;i++){
    if(items[i].ok) streak++; else break;
  }
  return streak;
}
/** 期間フィルタ適用時の連続学習日数（直近から連続したカレンダー日） */
function computeDayStreakForDash(u){
  if(!u||dashPeriodMode==='all') return u.dayStreak||0;
  const keys=[];
  Object.values(u.answers||{}).forEach(a=>{
    if(!a||!a.date||!isInDashPeriod(a.date)) return;
    keys.push(localDateKey(new Date(a.date)));
  });
  const uniq=[...new Set(keys)].sort((a,b)=>b.localeCompare(a));
  if(!uniq.length) return 0;
  let streak=1;
  for(let i=0;i<uniq.length-1;i++){
    const cur=new Date(uniq[i]+'T12:00:00');
    const nxt=new Date(uniq[i+1]+'T12:00:00');
    if((cur-nxt)/(864e5)===1) streak++; else break;
  }
  return streak;
}
function renderDashPeriodStats(){
  const u=getUserData();
  const practiceQs=allPracticeQuestions();
  const all=practiceQs.filter(q=>answeredInPeriod(u,q)),ok=all.filter(q=>u.answers[q.id].ans===q.ans);
  const wrong=practiceQs.filter(q=>answeredInPeriod(u,q)&&u.answers[q.id].ans!==q.ans);
  const dsEl=document.getElementById('d-day-streak');
  if(dsEl) dsEl.textContent=String(computeDayStreakForDash(u));
  document.getElementById('d-total').textContent=all.length;
  const badgeMap=u.badges||{};
  const earnedBadges=BADGE_DEFS.filter(b=>badgeMap[b.id]).length;
  const de=document.getElementById('d-badge-earned');
  if(de) de.textContent=String(earnedBadges);
  const dbs=document.getElementById('d-badge-sub');
  if(dbs) dbs.textContent=`/ ${BADGE_DEFS.length}種`;
  document.getElementById('d-rate').textContent=all.length>0?Math.round(ok.length/all.length*100)+'%':'—';
  document.getElementById('d-streak').textContent=String(computeAnswerStreakForDash(u));
  const dsb=document.getElementById('d-streak-best');
  if(dsb) dsb.textContent=String(Math.max(0,Number(u.bestStreak)||0));
  document.getElementById('d-review-cnt').textContent=wrong.length;
  renderFieldBarsWrap();
  if(typeof renderRadarChart==='function') renderRadarChart('radar-chart-container');
}
function renderDash(){
  const u=getUserData();
  renderDashPeriodStats();
  const h=new Date().getHours();
  document.getElementById('dash-greeting').textContent=`${h<12?'おはようございます':'おかえりなさい'}、${currentUser.name}さん`;
  renderBadgeGrid('dash-badge-grid');
}
function renderTrendChart(svgId,sessions){
  const svg=document.getElementById(svgId); if(!svg)return;
  const W=svg.parentElement.offsetWidth||700,H=220;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
  svg.setAttribute('preserveAspectRatio','none');
  if(!sessions.length){svg.innerHTML=`<text x="${W/2}" y="${H/2}" text-anchor="middle" fill="var(--text3)" font-size="14" font-family="var(--font)">データなし</text>`;return}
  const data=sessions.slice(-14);
  const LEFT=46,BOTTOM=44,TOP=20;
  const plotW=W-LEFT-16,plotH=H-BOTTOM-TOP;
  const pts=data.map((s,i)=>({
    x:LEFT+i*plotW/(Math.max(data.length-1,1)),
    y:TOP+plotH-(s.pct/100)*plotH,
    pct:s.pct,
    date:s.date
  }));
  const line=pts.map((p,i)=>(i===0?`M${p.x},${p.y}`:`L${p.x},${p.y}`)).join(' ');
  const area=line+`L${pts[pts.length-1].x},${TOP+plotH}L${pts[0].x},${TOP+plotH}Z`;
  const dateLabels=pts.map((p,i)=>{
    if(data.length<=8||i===0||i===data.length-1||i%Math.ceil(data.length/6)===0){
      const d=new Date(p.date);
      const label=`${d.getMonth()+1}/${d.getDate()}`;
      return `<text x="${p.x}" y="${H-6}" text-anchor="middle" fill="var(--text3)" font-size="11" font-family="var(--mono)">${label}</text>`;
    }
    return '';
  }).join('');
  const dataLabels=pts.map(p=>{
    const labelY=p.y<=TOP+18?p.y+18:p.y-8;
    return `<text x="${p.x}" y="${labelY}" text-anchor="middle" fill="var(--ink)" font-size="13" font-weight="700" font-family="var(--mono)">${p.pct}%</text>`;
  }).join('');
  svg.innerHTML=`<defs><linearGradient id="tg${svgId}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#444" stop-opacity="0.12"/><stop offset="100%" stop-color="#444" stop-opacity="0"/></linearGradient></defs>
  <line x1="${LEFT}" y1="${TOP+plotH}" x2="${W-16}" y2="${TOP+plotH}" stroke="var(--border2)" stroke-width="1"/>
  ${[0,25,50,75,100].map(v=>`<line x1="${LEFT}" y1="${TOP+plotH-(v/100)*plotH}" x2="${W-16}" y2="${TOP+plotH-(v/100)*plotH}" stroke="var(--border)" stroke-width="0.8" stroke-dasharray="4,5"/>
    <text x="${LEFT-8}" y="${TOP+plotH-(v/100)*plotH+4}" text-anchor="end" fill="var(--text3)" font-size="11" font-family="var(--mono)">${v}</text>`).join('')}
  <path d="${area}" fill="url(#tg${svgId})"/>
  <path d="${line}" fill="none" stroke="#333" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  ${pts.map(p=>`<circle cx="${p.x}" cy="${p.y}" r="4" fill="#fff" stroke="#333" stroke-width="2"/>`).join('')}
  ${dataLabels}
  ${dateLabels}`;
}

// ===== QUIZ START =====
/** 過去問形式の年度表示（CSV取り込み時は人間可読ラベル） */
function formatPastYearLabel(y){
  if(y==null||y==='')return'';
  if(y==='orig')return'実践演習';
  const L=(typeof CSV_IMPORTED_YEAR_LABELS!=='undefined'&&CSV_IMPORTED_YEAR_LABELS)?CSV_IMPORTED_YEAR_LABELS:null;
  if(L&&L[y])return L[y];
  return y+'年';
}
/** CSV 取り込みの実践演習プール（内部 year が CSV_IMPORTED_PRACTICE_POOL_YEARS に含まれる。year は "orig"） */
function isCsvPracticePoolQuestion(q){
  return !!(q && q.year != null && q.year !== '' && typeof CSV_IMPORTED_PRACTICE_POOL_YEARS !== 'undefined'
    && Array.isArray(CSV_IMPORTED_PRACTICE_POOL_YEARS) && CSV_IMPORTED_PRACTICE_POOL_YEARS.includes(q.year));
}
function isLegacyOrigQuestion(q){ return !!(q && q.unit); }
function isAnyOrigQuestion(q){ return isLegacyOrigQuestion(q) || isCsvPracticePoolQuestion(q); }
/* shobo: 学習する区分（甲種・乙種と類）。一問一答・実践演習・過去問形式で共通にし、ブラウザに保存する。
   #past-g16・#orig-g16・#ichimondou-g16 のように区分を指定して開ける。
   過去問形式の year は「区分×10＋回」（乙種第6類の第1回＝161）。区分を選んでから回を選ぶ */
var GRADE_LABEL={"16": "乙種第6類", "14": "乙種第4類", "11": "乙種第1類", "17": "乙種第7類", "15": "乙種第5類", "12": "乙種第2類", "21": "甲種第1類", "24": "甲種第4類", "25": "甲種第5類", "22": "甲種第2類", "13": "乙種第3類", "23": "甲種第3類", "20": "甲種特類"};var GRADE_ORDER=[16, 14, 11, 17, 15, 12, 21, 24, 25, 22, 13, 23, 20];var GRADE_KIND={"16": "乙種", "14": "乙種", "11": "乙種", "17": "乙種", "15": "乙種", "12": "乙種", "21": "甲種", "24": "甲種", "25": "甲種", "22": "甲種", "13": "乙種", "23": "甲種", "20": "甲種"};
var studyGrade=(function(){var v=Number(_getItem('shobo_study_grade'));return GRADE_LABEL[v]?v:16;})(), studyGradeHashUsed=false;
function studyGrades(){return [...new Set(FIELDS.map(f=>f.grade||16))].sort((a,b)=>GRADE_ORDER.indexOf(a)-GRADE_ORDER.indexOf(b));}
function fieldGrade(fid){const f=FIELDS.find(x=>x.id===fid);return f?(f.grade||16):16;}
function pastYearGrade(y){return Math.floor(Number(y)/10);}
function gradeKinds(){return [...new Set(studyGrades().map(g=>GRADE_KIND[g]))];}
function applyStudyGradeHash(){
  if(!studyGrades().includes(studyGrade)) studyGrade=studyGrades()[0]||16;
  if(studyGradeHashUsed)return; studyGradeHashUsed=true;
  const m=(location.hash||'').match(/^#(?:past|orig|ichimondou)-g(\d+)$/);
  if(m&&studyGrades().includes(Number(m[1]))){studyGrade=Number(m[1]);_setItem('shobo_study_grade',String(studyGrade));}
}
function gradeCounts(g){
  const past=(typeof QUESTIONS!=='undefined'?QUESTIONS:[]).filter(q=>q&&typeof q.year==='number'&&pastYearGrade(q.year)===g).length;
  const prac=(typeof collectPracticeQuestionsFlat==='function'?collectPracticeQuestionsFlat():[]).filter(q=>q&&fieldGrade(q.field)===g).length;
  const ichi=(typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS)?ICHIMONDOU_ROWS:[]).filter(r=>fieldGrade(r.field)===g).length;
  return {past,prac,ichi};
}
function gradeTabsHTML(withCount){
  const gs=studyGrades(), kinds=gradeKinds();
  const btn=g=>{
    const n=withCount?gradeCounts(g):null;
    const sub=n?`<span class="grade-tab-n">${n.past+n.prac+n.ichi}問</span>`:'';
    const label=kinds.length>1?String(GRADE_LABEL[g]||g).replace(GRADE_KIND[g],''):(GRADE_LABEL[g]||g);
    return `<button type="button" class="grade-tab ${g===studyGrade?'on':''}" role="tab" aria-selected="${g===studyGrade}" data-grade="${g}" onclick="setStudyGrade(${g})">${label}${sub}</button>`;
  };
  if(kinds.length<=1) return gs.map(btn).join('');
  /* 甲種と乙種があるときは、上の段で種類、下の段で類を選ぶ */
  const cur=GRADE_KIND[studyGrade];
  const kindRow=kinds.map(k=>{const first=gs.includes(studyGrade)&&GRADE_KIND[studyGrade]===k?studyGrade:gs.find(g=>GRADE_KIND[g]===k);
    return `<button type="button" class="grade-tab ${k===cur?'on':''}" role="tab" aria-selected="${k===cur}" onclick="setStudyGrade(${first})">${k}</button>`;}).join('');
  return `<div class="grade-tabs" role="tablist" aria-label="種類">${kindRow}</div>`
    +`<div class="grade-tabs" role="tablist" aria-label="類" style="margin-top:6px">${gs.filter(g=>GRADE_KIND[g]===cur).map(btn).join('')}</div>`;
}
function renderGradeChips(){
  const gs=studyGrades(), two=gradeKinds().length>1;
  [['ichi-grade-chips-wrap','ichi-grade-chips',false],['orig-grade-chips-wrap','orig-grade-chips',false],['grade-chips-wrap','grade-chips',false],['home-grade-wrap','home-grade-tabs',true]].forEach(function(a){
    const w=document.getElementById(a[0]),c=document.getElementById(a[1]);
    if(c){c.innerHTML=gradeTabsHTML(a[2]);c.classList.toggle('grade-tabs',!two);}
    if(w){ if(a[0]==='home-grade-wrap') w.hidden=gs.length<=1; else w.style.display=gs.length>1?'':'none'; }
  });
  updateGradeModeStats();
}
function updateGradeModeStats(){
  if(studyGrades().length<=1)return;
  const n=gradeCounts(studyGrade), L=GRADE_LABEL[studyGrade]||'';
  const set=(id,t)=>{const el=document.getElementById(id); if(el) el.textContent=t;};
  set('mode-ichi-purpose',`${L}：隙間時間に知識を定着させたい（${n.ichi}問）`);
  set('mode-past-purpose',`${L}：本番と同じ科目の並びで解きたい（${n.past}問）`);
  set('mode-orig-purpose',`${L}：科目別に実力をつけたい（${n.prac}問）`);
}
function setStudyGrade(g){
  studyGrade=g; _setItem('shobo_study_grade',String(g));
  pastGrade=g; quizState.fields=FIELDS.map(f=>f.id);
  origState.fields=FIELDS.filter(f=>(f.grade||16)===g).map(f=>f.id);
  buildIchiFieldChips(); buildYearGrid(); renderOrigPage(); renderGradeChips();
}
let pastGrade=null;
function buildYearGrid(){
  applyStudyGradeHash();
  pastGrade=studyGrade;
  const ys=getPastOnlyYearsSorted().filter(y=>pastYearGrade(y)===pastGrade).sort((a,b)=>a-b);
  quizState.years=[...ys];
  renderGradeChips();
  const grid=document.getElementById('year-grid'), kw=document.getElementById('kai-wrap');
  if(grid) grid.innerHTML=ys.map(y=>`<button type="button" class="year-btn on" id="yb${y}" onclick="toggleYear(${y})">${String(formatPastYearLabel(y)).replace(/^.*\s(第\d+回)$/,'$1')}</button>`).join('');
  if(kw) kw.style.display=ys.length>1?'':'none';
  buildFieldChips();
}
function selectPastGrade(y){ setStudyGrade(y); }
function getPastOnlyYearsSorted(){
  const origSet=(typeof CSV_IMPORTED_PRACTICE_POOL_YEARS!=='undefined'&&Array.isArray(CSV_IMPORTED_PRACTICE_POOL_YEARS))
    ? new Set(CSV_IMPORTED_PRACTICE_POOL_YEARS):new Set();
  return [...new Set(QUESTIONS.map(q=>q.year).filter(y=>y!=null&&!origSet.has(y)))].sort((a,b)=>b-a);
}
function toggleYear(y){
  const idx=quizState.years.indexOf(y);
  const allYears=getPastOnlyYearsSorted();
  if(idx>-1){if(quizState.years.length===1)return;quizState.years.splice(idx,1);document.getElementById('yb'+y).classList.remove('on');}
  else{quizState.years.push(y);document.getElementById('yb'+y).classList.add('on');}
}
function selectAllYears(){ const allYears=getPastOnlyYearsSorted();quizState.years=[...allYears];allYears.forEach(y=>{const b=document.getElementById('yb'+y);if(b)b.classList.add('on');}); }
function clearAllYears(){ const allYears=getPastOnlyYearsSorted();if(!allYears.length)return;quizState.years=[allYears[0]];allYears.forEach(y=>{const b=document.getElementById('yb'+y);if(b)b.classList.toggle('on',y===allYears[0]);}); }

function buildIchiFieldChips(){
  const el=document.getElementById('ichi-field-chips');
  if(!el)return;
  /* exam-prep: 選んだ級の分野のうち、問題のある分野だけを出す（級名の【中級】などは省く） */
  applyStudyGradeHash(); renderGradeChips();
  const _gf=FIELDS.filter(f=>(f.grade||16)===studyGrade);
  el.innerHTML='<button type="button" class="chip on" data-field="" onclick="selectIchiField(this)">全分野</button>'
    +((typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS)&&ICHIMONDOU_ROWS.length)?_gf.filter(f=>ICHIMONDOU_ROWS.some(r=>r.field===f.id)):_gf).map(f=>`<button type="button" class="chip" data-field="${f.id}" onclick="selectIchiField(this)">${f.name.replace(/^【[^】]*】/,'')}</button>`).join('');
}
function buildFieldChips(){
  /* exam-prep: 選んだ級に問題がある分野だけを出す（級名の【中級】などは省く） */
  const ys=quizState.years||[];
  const has=new Set((Array.isArray(QUESTIONS)?QUESTIONS:[]).filter(q=>ys.includes(q.year)).map(q=>q.field));
  const fs=has.size?FIELDS.filter(f=>has.has(f.id)):FIELDS;
  document.getElementById('field-chips').innerHTML=fs.map(f=>
    `<div class="chip ${quizState.fields.includes(f.id)?'on':''}" id="chip-${f.id}" onclick="toggleChip('${f.id}')">${f.name.replace(/^【[^】]*】/,'')}</div>`).join('');
}
function toggleChip(fid){
  const idx=quizState.fields.indexOf(fid);
  if(idx>-1){if(document.querySelectorAll('#field-chips .chip.on').length<=1)return;quizState.fields.splice(idx,1);document.getElementById('chip-'+fid).classList.remove('on');}
  else{quizState.fields.push(fid);document.getElementById('chip-'+fid).classList.add('on');}
}
function selMode(m){
  quizState.mode=m;
  document.getElementById('mc-past').classList.toggle('selected',m==='past');
  document.getElementById('mc-orig').classList.toggle('selected',m==='orig');
  if(m==='orig') gotoPage('orig');
}
function selCount(n){quizState.count=n;[5,10,30,0].forEach(v=>document.getElementById('cb'+v).classList.toggle('on',v===n));}
function selOrder(o){quizState.order=o;['seq','rnd'].forEach(v=>{const el=document.getElementById('order-'+v);if(el)el.classList.toggle('on',v===o);});}

// → exam-site-data-practice.js（実践演習）

let origState = {fields: getFieldIds(), count: 10};
function buildOrigFieldChips(){
  const el=document.getElementById('orig-field-chips');
  if(!el)return;
  /* exam-prep: 選んだ級の分野のうち、問題のある分野だけを出す（級名の【中級】などは省く） */
  applyStudyGradeHash(); renderGradeChips();
  const _pq=collectPracticeQuestionsFlat();
  const _gf=FIELDS.filter(f=>(f.grade||16)===studyGrade);
  const _fs=_pq.length?_gf.filter(f=>_pq.some(q=>q.field===f.id)):_gf;
  if(_pq.length){const _ids=_fs.map(f=>f.id);origState.fields=origState.fields.filter(x=>_ids.includes(x));if(!origState.fields.length)origState.fields=_ids;}
  el.innerHTML=_fs.map(f=>
    `<div class="chip ${origState.fields.includes(f.id)?'on':''}" id="ochip-${f.id}" onclick="toggleOrigChip('${f.id}')">${f.name.replace(/^【[^】]*】/,'')}</div>`
  ).join('');
}
function toggleOrigChip(fid){
  const idx=origState.fields.indexOf(fid);
  if(idx>-1){
    if(origState.fields.length===1)return;
    origState.fields.splice(idx,1);
    const c=document.getElementById('ochip-'+fid);
    if(c)c.classList.remove('on');
  }else{
    origState.fields.push(fid);
    const c=document.getElementById('ochip-'+fid);
    if(c)c.classList.add('on');
  }
  updateOrigSelSummary();
}
function getCsvOrigPracticePool(){
  return collectPracticeQuestionsFlat().filter(q => origState.fields.includes(q.field));
}
function updateOrigSelSummary(){
  const sumEl=document.getElementById('orig-sel-summary');
  if(!sumEl)return;
  const pool=getCsvOrigPracticePool();
  sumEl.textContent=`分野 ${origState.fields.length}・該当 ${pool.length}問`;
}

function renderOrigPage(){
  buildOrigFieldChips();
  updateOrigSelSummary();
}

function selOrigCount(n){
  origState.count=n;
  [5,10,30,0].forEach(v=>{const el=document.getElementById('ocb'+v);if(el)el.classList.toggle('on',v===n);});
}

function beginOrigQuiz(){
  syncMissionPopupBaseline();
  showNextBtn(false, null);
  const pool=getCsvOrigPracticePool();
  if(!pool.length){
    alert('条件に該当する実践演習がありません。data/practice_questions.csv の有無・内容と、分野の選択を確認してください。');
    return;
  }
  const ordered = shuffleArray(pool.slice());
  quizState.queue=origState.count===0?ordered:ordered.slice(0,origState.count);
  quizState.idx=0;quizState.sessionResults=[];quizState.scoreReplayMode=false;
  quizState.mode='orig';
  gotoPage('quiz'); renderQ();
}

function continueSession(){
  if(quizState.mode==='orig'){ beginOrigQuiz(); return; }
  if(quizState.mode==='past'){ beginQuiz(); return; }
  gotoPage('quiz-start');
}

function retryWrongQuestions(){
  const wrong=quizState.sessionResults.filter(r=>!r.correct).map(r=>r.q);
  if(!wrong.length) return;
  syncMissionPopupBaseline();
  showNextBtn(false, null);
  quizState.queue=wrong.slice();
  quizState.idx=0;
  quizState.sessionResults=[];
  quizState.scoreReplayMode=false;
  quizState.fromReview=false;
  gotoPage('quiz');
  renderQ();
}

function getDailyGoalRemaining(u){
  if(!u) return null;
  const missions=getTodayMissions();
  let total=0;
  let hasGoal=false;
  missions.forEach(m=>{
    if(m.type==='streak'||m.type==='session_done') return;
    const p=getMissionProgress(m,u);
    if(p.cur>=p.target) return;
    total+=(p.target-p.cur);
    hasGoal=true;
  });
  if(!hasGoal) return 0;
  return total;
}

function renderScoreGoal(elId){
  const el=document.getElementById(elId||'score-goal');
  if(!el) return;
  const u=getUserData();
  const remain=getDailyGoalRemaining(u);
  if(remain===null){ el.innerHTML=''; el.className='score-goal'; return; }
  if(remain<=0){
    el.className='score-goal done';
    el.textContent='今日の目標を達成しました！';
    return;
  }
  el.className='score-goal';
  el.textContent='今日の目標まであと'+remain+'問';
}

function beginQuiz(){
  syncMissionPopupBaseline();
  showNextBtn(false, null);
  const pool=QUESTIONS.filter(q=>quizState.fields.includes(q.field)&&quizState.years.includes(q.year)&&!isCsvPracticePoolQuestion(q));
  if(!pool.length){alert('選択された条件に該当する問題がありません。');return}
  const ordered = quizState.order==='rnd' ? [...pool].sort(()=>Math.random()-.5) : [...pool];
  quizState.queue=quizState.count===0?ordered:ordered.slice(0,quizState.count);
  quizState.idx=0;quizState.sessionResults=[];quizState.scoreReplayMode=false;
  quizState.mode='past';
  gotoPage('quiz'); renderQ();
}

// ===== QUIZ =====
let timer=null;
function allPracticeQuestions(){
  const out = Array.isArray(QUESTIONS) ? QUESTIONS.slice() : [];
  const seen = new Set(out.filter(q => q && q.id != null).map(q => String(q.id)));
  collectPracticeQuestionsFlat().forEach(q => {
    if (!q || q.id == null) return;
    const sid = String(q.id);
    if (seen.has(sid)) return;
    seen.add(sid);
    out.push(q);
  });
  return out;
}
function findQuestionById(qid){
  const s=String(qid);
  const hit=QUESTIONS.find(qq=>String(qq.id)===s);
  if(hit)return hit;
  if(typeof PRACTICE_QUESTIONS==='undefined')return null;
  for(const lv of [1,2,3]){
    const q=(PRACTICE_QUESTIONS[lv]||[]).find(qq=>String(qq.id)===s);
    if(q)return q;
  }
  return null;
}
/** 解答日時順で見たときの最大連続正解（既存データから bestStreak を補完するため） */
function computeMaxHistoricStreakFromAnswers(u){
  if(!u||!u.answers) return 0;
  const qMap=new Map();
  allPracticeQuestions().forEach(q=>{ if(q&&q.id!=null) qMap.set(String(q.id),q); });
  const items=[];
  Object.keys(u.answers).forEach(id=>{
    const q=qMap.get(String(id));
    const a=u.answers[id];
    if(!q||!a||typeof a.ans==='undefined'||!a.date) return;
    items.push({t:new Date(a.date).getTime(), ok:Number(a.ans)===Number(q.ans)});
  });
  items.sort((a,b)=>a.t-b.t);
  let cur=0,max=0;
  for(let i=0;i<items.length;i++){
    if(items[i].ok){ cur++; if(cur>max) max=cur; }
    else cur=0;
  }
  return max;
}
function syncBestStreakFromHistory(u){
  if(!u||typeof computeMaxHistoricStreakFromAnswers!=='function') return;
  const hm=computeMaxHistoricStreakFromAnswers(u);
  if(hm>(u.bestStreak||0)) u.bestStreak=hm;
}
function escapeHTML(value){
  return String(value||'').replace(/[&<>"']/g, ch=>({
    '&':'&amp;',
    '<':'&lt;',
    '>':'&gt;',
    '"':'&quot;',
    "'":'&#39;'
  }[ch]));
}
function isBookmarked(qid){
  const u=getUserData();
  return !!(u?.bookmarks && u.bookmarks[qid]);
}
function getBookmarkNote(qid){
  const u=getUserData();
  const note=u?.bookmarkNotes?.[qid];
  return typeof note==='string' ? {text:note, updatedAt:0} : (note||{text:'', updatedAt:0});
}
function saveBookmarkNote(qid, text, inputEl){
  const u=getUserData();
  if(!u || !qid) return;
  u.bookmarkNotes=u.bookmarkNotes||{};
  const trimmed=String(text||'').slice(0,1200);
  if(trimmed){
    u.bookmarkNotes[qid]={text:trimmed, updatedAt:Date.now()};
  }else{
    delete u.bookmarkNotes[qid];
  }
  saveUser(u);
  const status=inputEl?.closest('.bookmark-note-panel')?.querySelector('.bookmark-note-status') || document.querySelector('.bookmark-note-status');
  if(status) status.textContent=trimmed?'保存済み':'未入力';
}
function isBookmarkNoteContextAnswered(wrapId){
  if(wrapId==='ichi-bookmark-note-wrap'){
    return typeof ichiState!=='undefined' && ichiState.answered;
  }
  if(typeof quizState!=='undefined' && quizState.scoreReplayMode) return true;
  const opt0=document.getElementById('opt0');
  return !!(opt0 && opt0.classList.contains('disabled'));
}
function renderBookmarkNote(q, wrapId='bookmark-note-wrap'){
  const wrap=document.getElementById(wrapId);
  if(!wrap) return;
  if(!q?.id){
    wrap.innerHTML='';
    return;
  }
  if(!isBookmarked(q.id)){
    wrap.innerHTML='';
    return;
  }
  const note=getBookmarkNote(q.id);
  const hasNote=!!note.text;
  const answered=isBookmarkNoteContextAnswered(wrapId);
  const placeholder=answered
    ? 'なぜ間違えた？ 次に見るポイントは？'
    : 'あとで見返すポイントをメモ（回答後も編集できます）';
  wrap.innerHTML=`<div class="bookmark-note-panel">
    <div class="bookmark-note-head">
      <div class="bookmark-note-title">復習メモ</div>
      <div class="bookmark-note-status">${hasNote?'保存済み':'未入力'}</div>
    </div>
    <textarea class="bookmark-note-input" maxlength="1200" placeholder="${escapeHTML(placeholder)}" oninput="saveBookmarkNote(${JSON.stringify(String(q.id))}, this.value, this)">${escapeHTML(note.text)}</textarea>
    <div class="bookmark-note-help">例：問題文の「例外」を読み飛ばした／一次予防と二次予防を混同した</div>
  </div>`;
}
function updateBookmarkButton(q, btnId='q-bookmark-btn'){
  const btn=document.getElementById(btnId);
  if(!btn) return;
  const canBookmark=!!(q&&q.id);
  btn.style.display=canBookmark?'':'none';
  if(!canBookmark) return;
  const on=isBookmarked(q.id);
  btn.classList.toggle('on',on);
  btn.setAttribute('aria-label',on?'ブックマークを解除':'ブックマークに追加');
  btn.setAttribute('title',on?'ブックマークを解除':'ブックマークに追加');
  const labelEl=btn.querySelector('.bookmark-btn-label');
  if(labelEl) labelEl.textContent=on?'保存済み':'ブックマーク';
}
function toggleBookmarkForQuestion(q, options={}){
  if(!q||!q.id) return;
  const u=getUserData();
  u.bookmarks=u.bookmarks||{};
  if(u.bookmarks[q.id]){
    delete u.bookmarks[q.id];
  } else {
    u.bookmarks[q.id]=Date.now();
    awardBadgeById('bookmark_action', u);
  }
  saveUser(u);
  updateBookmarkButton(q, options.btnId || 'q-bookmark-btn');
  renderBookmarkNote(q, options.noteWrapId || 'bookmark-note-wrap');
}
function toggleCurrentBookmark(){
  const q=quizState.queue[quizState.idx];
  toggleBookmarkForQuestion(q);
}
/** 問題文にア〜オで列記された肢があるとき、見出しの前で改行（読み込みは textContent + pre-line） */
function formatExamQuestionBodyText(raw){
  if(!raw||typeof raw!=='string')return '';
  let t=raw.replace(/\r/g,'').replace(/\u00a0/g,' ');
  const afterMk='(?=[\\s\\u3000\\n]|[\\u4e00-\\u9fff\\u3040-\\u309f]|$)';
  t=t.replace(new RegExp('([。．!?！？\\uFF1F])[ \\t\\u3000]*([アイウエオ])'+afterMk,'g'),'$1\n\n$2');
  const reJ=/([\u4e00-\u9fff\u3040-\u309f\u3041-\u3096ー）」])\s*([アイウエオ])(?=[\s\u3000\n]|[\u4e00-\u9fff\u3040-\u309f]|$)/gu;
  for(let g=0;g<15;g++){
    const n=t.replace(reJ,'$1\n$2');
    if(n===t)break;
    t=n;
  }
  return t.replace(/\n{4,}/g,'\n\n').trim();
}
function updateOptsKeyHint(show,optCount){
  const el=document.getElementById('opts-key-hint');
  if(!el) return;
  if(!show||!optCount||optCount<1){ el.hidden=true; el.innerHTML=''; return; }
  const keys=Array.from({length:optCount},(_,i)=>`<span class="opts-key-cap" aria-hidden="true">${i+1}</span>`).join('');
  el.innerHTML=`<span class="opts-key-hint-label">キーボードの番号キー</span>${keys}<span class="opts-key-hint-label">で回答できます</span>`;
  el.hidden=false;
}
function renderQScoreReplay(sr){
  const q=sr.q,i=sr.picked,correct=sr.correct,elapsed=sr.time;
  const total=quizState.queue.length,idx=quizState.idx;
  document.getElementById('qp-label').textContent=`${idx+1} / ${total}`;
  document.getElementById('qp-fill').style.width=Math.round(idx/total*100)+'%';
  const f=FIELDS.find(f=>f.id===q.field)||{name:'—'};
  const sourceLabel=quizState.mode==='past'?'':((q.year!=null&&q.year!=='')?formatPastYearLabel(q.year):'実践演習');const yearHTML=sourceLabel?`<span class="q-meta-item q-meta-year"><span class="q-meta-value">${sourceLabel}</span></span>`:'';
  const showStars=!['past','orig'].includes(quizState.mode);
  const starsHTML=showStars?`
    <span class="q-meta-item diff-wrap">${diffStarsHTML(getDifficultyEvidence(q))}</span>
    <span class="q-meta-item freq-item">${freqStarsHTML(getFrequencyEvidence(q))}</span>`:'';
  document.getElementById('q-meta').innerHTML=`
    <span class="q-meta-item q-meta-field"><span class="q-meta-label">${f.name}</span></span>
    ${yearHTML}${starsHTML}`;
  updateBookmarkButton(q);
  document.getElementById('q-body').textContent=formatExamQuestionBodyText(q.text||'');
  document.getElementById('opts').innerHTML=q.opts.map((o,j)=>
    `<div class="opt disabled" id="opt${j}"><span class="opt-num">${j+1}</span><span>${o}</span></div>`).join('');
  updateOptsKeyHint(false);
  document.querySelectorAll('.opt').forEach((el,j)=>{
    if(j===q.ans) el.classList.add('correct');
    else if(j===i&&!correct) el.classList.add('wrong');
  });
  const diagramHTML=q.diagram?buildDiagram(q.diagram):'';
  const kaisetsuHTML=(quizState.mode==='past'||!q.kaisetsu)?'':buildKaisetsu(q.kaisetsu,q);
  const isOrig=!!q.unit;
  const expHTML=isOrig?buildRichExp(q.exp,q.opts,q.ans):`<div class="exp-text">${q.exp}</div>`;
  const yearHistHTML=(quizState.mode!=='past'&&!isAnyOrigQuestion(q)&&q.year)?buildYearHistoryHTML(q):'';
  const feedbackLabel=correct
    ? `<div class="answer-feedback correct">正解</div>`
    : `<div class="answer-feedback wrong">不正解</div>`;
  document.getElementById('q-result').innerHTML=`
    <div class="exp-box ${correct?'exp-correct':'exp-wrong'}">
      ${feedbackLabel}
      ${expHTML}
      ${yearHistHTML}
      ${diagramHTML}
      <div class="exp-time">解答時間: ${elapsed.toFixed(1)}s</div>
    </div>
    ${kaisetsuHTML}`;
  showNextBtn(true,null);
  renderBookmarkNote(q, 'bookmark-note-wrap');
  if(timer)clearInterval(timer);
  timer=null;
  updateScoreReplayBackBtn();
}

function openScoreQuestion(questionIndex){
  const res=quizState.sessionResults;
  if(!res||questionIndex<0||questionIndex>=res.length)return;
  if(!quizState.queue||!quizState.queue[questionIndex])return;
  quizState.idx=questionIndex;
  quizState.scoreReplayMode=true;
  gotoPage('quiz');
  renderQ();
}
window.openScoreQuestion=openScoreQuestion;

function renderQ(){ window.scrollTo({top:0,behavior:"instant"});
  if(quizState.scoreReplayMode){
    const sr=quizState.sessionResults[quizState.idx];
    if(sr){ renderQScoreReplay(sr); return; }
  }
  const q=quizState.queue[quizState.idx],total=quizState.queue.length,idx=quizState.idx;
  document.getElementById('qp-label').textContent=`${idx+1} / ${total}`;
  document.getElementById('qp-fill').style.width=Math.round(idx/total*100)+'%';
  const f=FIELDS.find(f=>f.id===q.field)||{name:'—'};
  const sourceLabel=quizState.mode==='past'?'':((q.year!=null&&q.year!=='')?formatPastYearLabel(q.year):'実践演習');const yearHTML=sourceLabel?`<span class="q-meta-item q-meta-year"><span class="q-meta-value">${sourceLabel}</span></span>`:'';
  const showStars=!['past','orig'].includes(quizState.mode);
  const starsHTML=showStars?`
	    <span class="q-meta-item diff-wrap">${diffStarsHTML(getDifficultyEvidence(q))}</span>
	    <span class="q-meta-item freq-item">${freqStarsHTML(getFrequencyEvidence(q))}</span>`:'';
	  document.getElementById('q-meta').innerHTML=`
	    <span class="q-meta-item q-meta-field"><span class="q-meta-label">${f.name}</span></span>
	    ${yearHTML}${starsHTML}`;
	  updateBookmarkButton(q);
	  document.getElementById('q-body').textContent=formatExamQuestionBodyText(q.text||'');
  document.getElementById('opts').innerHTML=q.opts.map((o,i)=>
    `<div class="opt" id="opt${i}" onclick="pickOpt(${i})"><span class="opt-num">${i+1}</span><span>${o}</span></div>`).join('');
  updateOptsKeyHint(true,q.opts.length);
  document.getElementById('q-result').innerHTML='';
  showNextBtn(false, null);
  renderBookmarkNote(q, 'bookmark-note-wrap');
  quizState.startTime=Date.now();
  if(timer)clearInterval(timer);
  timer=setInterval(()=>{ /* elapsed tracked silently for answer recording */ },100);
  updateScoreReplayBackBtn();
}

function pickOpt(i){
  if(quizState.scoreReplayMode)return;
  if(document.getElementById('opt0').classList.contains('disabled'))return;
  clearInterval(timer);
  const q=quizState.queue[quizState.idx];
  const elapsed=(Date.now()-quizState.startTime)/1000, correct=i===q.ans;
  const u=getUserData();
  u.answers[q.id]={ans:i,time:elapsed,date:Date.now()};
  if(quizState.fromReview) recordReviewMissionAction(u);
  if(correct){
    u.streak=(u.streak||0)+1;
    u.bestStreak=Math.max(u.bestStreak||0,u.streak);
  }else{
    u.streak=0;
  }
  bumpDailyAnswerAttemptCount(u);
  saveUser(u); quizState.sessionResults.push({q,picked:i,correct,time:elapsed});
  scheduleStudyDiaryNudgeCheck();
  saveAnswerToSupabase(q,i,correct,elapsed);
  updateOptsKeyHint(false);
  document.querySelectorAll('.opt').forEach((el,j)=>{
    el.classList.add('disabled');
    if(j===q.ans)el.classList.add('correct');
    else if(j===i&&!correct)el.classList.add('wrong');
  });
  const diagramHTML = q.diagram ? buildDiagram(q.diagram) : '';
  const kaisetsuHTML = (quizState.mode === 'past' || !q.kaisetsu) ? '' : buildKaisetsu(q.kaisetsu, q);
  const isOrig = !!q.unit;
  const expHTML = isOrig ? buildRichExp(q.exp, q.opts, q.ans) : `<div class="exp-text">${q.exp}</div>`;
  const yearHistHTML = (quizState.mode !== 'past' && !isAnyOrigQuestion(q) && q.year) ? buildYearHistoryHTML(q) : '';
  // Answer feedback text
  const feedbackLabel = correct
    ? `<div class="answer-feedback correct">${STREAK_MSGS[u.streak||0]||'正解'}</div>`
    : `<div class="answer-feedback wrong">不正解</div>`;
  document.getElementById('q-result').innerHTML=`
    <div class="exp-box ${correct?'exp-correct':'exp-wrong'}">
      ${feedbackLabel}
      ${expHTML}
      ${yearHistHTML}
      ${diagramHTML}
      <div class="exp-time">解答時間: ${elapsed.toFixed(1)}s</div>
    </div>
    ${kaisetsuHTML}`;
  showNextBtn(true, null);
  // Badge check (per-answer)
  const newBadges=checkAndAwardBadges({correct,sessionResults:quizState.sessionResults,u});
  if(newBadges.length) saveUser(u);
  enqueueBadgeEarnPopups(newBadges);
  checkMissionAllComplete();
  renderBookmarkNote(q, 'bookmark-note-wrap');
}

function buildDiagram(d){
  if(!d)return '';
  let inner='';
  if(d.type==='table'){
    const head=d.head.map(h=>`<th>${h}</th>`).join('');
    const rows=d.rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('');
    inner=`<table class="d-table"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table>`;
    if(d.note)inner+=`<div style="font-size:11px;color:var(--text3);margin-top:7px">${d.note}</div>`;
  } else if(d.type==='flow'){
    const steps=d.steps.map((s,i)=>{
      const isLast=i===d.steps.length-1;
      const cls=i===0?'d-box-blue':isLast?'d-box-green':'d-box-gray';
      return `<span class="d-box ${cls}">${s}</span>${!isLast?'<span class="d-arrow">→</span>':''}`;
    }).join('');
    inner=`<div class="d-flow">${steps}</div>`;
    if(d.note)inner+=`<div style="font-size:11px;color:var(--text3);margin-top:7px">${d.note}</div>`;
  }
  return `<div class="diagram"><div class="diagram-title">${d.title}</div>${inner}</div>`;
}


function backToScoreFromReplay(){
  if(!quizState.scoreReplayMode) return;
  quizState.scoreReplayMode=false;
  showNextBtn(false,null);
  gotoPage('score');
}
function updateScoreReplayBackBtn(){
  const b=document.getElementById('btn-back-to-score');
  if(b) b.style.display=quizState.scoreReplayMode?'inline-flex':'none';
}

// ===== Floating Next Button =====
let _nextFloatCallback = null;
function showNextBtn(show, cb, label){
  const floatEl=document.getElementById('btn-next-float');
  const inlineEl=document.getElementById('btn-next-inline');
  if(!floatEl && !inlineEl) return;
  const isMobile=window.matchMedia && window.matchMedia('(max-width: 700px)').matches;
  const baseLabel=label || '次へ →';
  if(show){
    if(cb) _nextFloatCallback = cb;
    if(isMobile){
      if(floatEl){
        floatEl.textContent=baseLabel;
        floatEl.classList.add('show');
        floatEl.style.animation='none'; floatEl.offsetHeight; floatEl.style.animation='';
      }
      if(inlineEl) inlineEl.classList.remove('show');
    }else{
      if(floatEl) floatEl.classList.remove('show');
      if(inlineEl){
        inlineEl.innerHTML=`${baseLabel} <span class="next-key-hint">Enter</span>`;
        inlineEl.classList.add('show');
      }
    }
  }else{
    if(floatEl) floatEl.classList.remove('show');
    if(inlineEl) inlineEl.classList.remove('show');
    _nextFloatCallback = null;
  }
  const quizPage=document.getElementById('page-quiz');
  if(quizPage) quizPage.classList.toggle('quiz-has-next-float', !!(show && isMobile));
}
function isNextBtnVisible(){
  const floatEl=document.getElementById('btn-next-float');
  const inlineEl=document.getElementById('btn-next-inline');
  return (floatEl && floatEl.classList.contains('show')) || (inlineEl && inlineEl.classList.contains('show'));
}
function handleNextFloat(){
  if(_nextFloatCallback){
    const cb = _nextFloatCallback;
    _nextFloatCallback = null;
    cb();
  } else {
    advanceQ();
  }
}
function advanceQ(){
  showNextBtn(false,null);
  if(quizState.scoreReplayMode){
    quizState.idx++;
    if(quizState.idx>=quizState.queue.length){
      quizState.scoreReplayMode=false;
      gotoPage('score');
    }else{
      window.scrollTo({top:0,behavior:'instant'});
      renderQ();
    }
    return;
  }
  quizState.idx++;
  if(quizState.idx>=quizState.queue.length)showScore();
  else{ window.scrollTo({top:0,behavior:'instant'}); renderQ(); }
}

// ===== KEYBOARD: 4択 1–4 / 一問一答 1–2 / Enter で次へ =====
function parseQuizOptionKey(e){
  if(e.key>='1'&&e.key<='9') return parseInt(e.key,10);
  const m=/^Numpad([1-9])$/.exec(e.code||'');
  return m?parseInt(m[1],10):null;
}
function tryPickOptByKey(e){
  const n=parseQuizOptionKey(e);
  if(n==null) return false;
  const page=document.getElementById('page-quiz');
  if(!page||!page.classList.contains('active')||quizState.scoreReplayMode) return false;
  const opt0=document.getElementById('opt0');
  if(!opt0||opt0.classList.contains('disabled')) return false;
  const idx=n-1;
  if(!document.getElementById('opt'+idx)) return false;
  e.preventDefault();
  pickOpt(idx);
  return true;
}
function tryAnswerIchiByKey(e){
  const page=document.getElementById('page-ichimondou');
  if(!page||!page.classList.contains('active')) return false;
  if(typeof ichiState==='undefined'||!ichiState.active||ichiState.answered) return false;
  let ans=null;
  if(e.key==='1'||e.code==='Numpad1') ans=true;
  else if(e.key==='2'||e.code==='Numpad2') ans=false;
  if(ans===null) return false;
  e.preventDefault();
  answerIchi(ans);
  return true;
}
document.addEventListener('keydown', function(e){
  const target=e.target;
  if(target && (target.tagName==='TEXTAREA' || target.tagName==='INPUT' || target.isContentEditable)) return;
  if(tryPickOptByKey(e)) return;
  if(tryAnswerIchiByKey(e)) return;
  if(e.key !== 'Enter') return;
  // 一問一答で回答済み→次へ
  if(document.getElementById('page-ichimondou').classList.contains('active') && ichiState.answered){
    nextIchi(); return;
  }
  // 通常クイズで次へボタンが表示中
  if(isNextBtnVisible()){
    handleNextFloat(); return;
  }
});

// ===== MISSION COMPLETE POPUP =====
let _missionWasAllDone = false; // クイズ開始時点で今日のミッションがすべて達成済みなら true（そのセッションでは完了ポップアップを出さない）

function missionsAllCompleteNow(){
  const u=getUserData();
  if(!u) return false;
  const missions=getTodayMissions();
  return missions.every(m=>{
    const p=getMissionProgress(m,u);
    return p.cur>=p.target;
  });
}
function syncMissionPopupBaseline(){
  _missionWasAllDone=missionsAllCompleteNow();
}

function checkMissionAllComplete(){
  const u = getUserData(); if(!u) return;
  const missions = getTodayMissions();
  const allDone = missions.every(m => {
    const p = getMissionProgress(m, u);
    return p.cur >= p.target;
  });
  if(allDone){
    renderDailyStatus();
    if(!_missionWasAllDone){
      showMissionPopup();
      _missionWasAllDone = true;
    }
  }
}

function showMissionPopup(){
  document.getElementById('mission-popup-overlay').classList.add('open');
  // 少し遅らせてCanvasを描画（フォントロード待ち）
  setTimeout(drawMissionCert, 120);
}

function drawMissionCert(){
  const canvas = document.getElementById('mission-cert-canvas');
  if(!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = 720, H = 480;
  canvas.width = W; canvas.height = H;

  const now = new Date();
  const yyyy = now.getFullYear();
  const mm = now.getMonth()+1;
  const dd = now.getDate();
  const dateStr = `${yyyy}年${mm}月${dd}日`;
  const weekDay = ['日','月','火','水','木','金','土'][now.getDay()];

  // 背景グラデーション（深みのある紺→黒）
  const bgGrad = ctx.createLinearGradient(0,0,W,H);
  bgGrad.addColorStop(0,'#0f1a2e');
  bgGrad.addColorStop(1,'#1a0a0a');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0,0,W,H);

  // 外枠（金色二重線）
  const drawBorder = (inset, lw, color) => {
    ctx.strokeStyle = color; ctx.lineWidth = lw;
    const r = 14;
    ctx.beginPath();
    ctx.roundRect(inset, inset, W-inset*2, H-inset*2, r);
    ctx.stroke();
  };
  drawBorder(12, 3, '#c8960c');
  drawBorder(20, 1, '#e8c840');

  // コーナー装飾
  const corners = [[30,30],[W-30,30],[30,H-30],[W-30,H-30]];
  corners.forEach(([cx,cy]) => {
    ctx.save();
    ctx.translate(cx,cy);
    for(let i=0;i<4;i++){
      ctx.rotate(Math.PI/2*i);
      ctx.strokeStyle='#c8960c'; ctx.lineWidth=2;
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(20,0); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(0,20); ctx.stroke();
    }
    ctx.restore();
  });

  // 上部の星装飾
  const drawStar = (x,y,r,color) => {
    ctx.save(); ctx.translate(x,y); ctx.fillStyle=color;
    ctx.beginPath();
    for(let i=0;i<5;i++){
      ctx.lineTo(Math.cos((i*4*Math.PI/5)-Math.PI/2)*r, Math.sin((i*4*Math.PI/5)-Math.PI/2)*r);
    }
    ctx.closePath(); ctx.fill(); ctx.restore();
  };
  [W/2-140,W/2-70,W/2,W/2+70,W/2+140].forEach((x,i) => {
    drawStar(x, 55, i===2?10:7, i===2?'#f0d060':'#c8960c');
  });

  // 「達成証明書」タイトル帯
  ctx.fillStyle = 'rgba(200,150,12,0.15)';
  ctx.fillRect(40,72,W-80,46);
  ctx.strokeStyle = '#c8960c'; ctx.lineWidth = 1;
  ctx.strokeRect(40,72,W-80,46);

  ctx.fillStyle = '#e8d080';
  ctx.font = 'bold 24px serif';
  ctx.textAlign = 'center';
  ctx.letterSpacing = '0.2em';
  ctx.fillText('達　成　証　明　書', W/2, 105);
  ctx.letterSpacing = '0';

  // トロフィー絵文字
  ctx.font = '52px serif';
  ctx.fillText('🏆', W/2, 175);

  // メインテキスト
  ctx.fillStyle = '#ffffff';
  ctx.font = 'bold 32px sans-serif';
  ctx.fillText(SITE_CONFIG.brandName || '消防設備士試験対策マスター', W/2, 210);
  ctx.font = 'bold 15px sans-serif';
  ctx.fillText('消防設備士', W/2, 238);
  ctx.font = 'bold 28px sans-serif';
  ctx.fillText('本日のミッション全完了', W/2, 278);

  // 区切り線
  const lineGrad = ctx.createLinearGradient(W/2-160,0,W/2+160,0);
  lineGrad.addColorStop(0,'transparent');
  lineGrad.addColorStop(0.3,'#c8960c');
  lineGrad.addColorStop(0.7,'#c8960c');
  lineGrad.addColorStop(1,'transparent');
  ctx.strokeStyle = lineGrad; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(W/2-160,298); ctx.lineTo(W/2+160,298); ctx.stroke();

  // 日付（大きく）
  ctx.fillStyle = '#f0d060';
  ctx.font = 'bold 42px sans-serif';
  ctx.fillText(dateStr, W/2, 348);
  ctx.fillStyle = '#c8a030';
  ctx.font = '20px sans-serif';
  ctx.fillText(`（${weekDay}曜日）`, W/2, 378);

  // 下部のメッセージ
  ctx.fillStyle = 'rgba(255,255,255,0.5)';
  ctx.font = '18px sans-serif';
  ctx.fillText('継続が合格への最短距離', W/2, 417);

  // サイト名
  ctx.fillStyle = 'rgba(200,150,12,0.7)';
  ctx.font = '16px sans-serif';
  ctx.fillText(SITE_CONFIG.brandName || '消防設備士試験対策マスター', W/2, 452);
  ctx.font = '13px sans-serif';
  ctx.fillText('消防設備士', W/2, 472);
}

function saveMissionCert(){
  const canvas = document.getElementById('mission-cert-canvas');
  if(!canvas) return;
  const now = new Date();
  const fname = `sample-master-${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}.png`;
  const a = document.createElement('a');
  a.download = fname;
  a.href = canvas.toDataURL('image/png');
  a.click();
}

function dismissMissionPopup(){
  document.getElementById('mission-popup-overlay')?.classList.remove('open');
  setTimeout(tryOpenNextBadgeEarnPopup, 40);
}
function closeMissionPopup(e){
  const ov = document.getElementById('mission-popup-overlay');
  if (!ov) return;
  if (e && e.target !== ov) return;
  dismissMissionPopup();
}

function canvasToBlob(canvas){
  return new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
}
/** PNG をクリップボードへ（X Web の投稿欄へ ⌘V / Ctrl+V で画像添付できる環境向け） */
async function copyImageBlobToClipboard(blob){
  if(!blob||typeof ClipboardItem==='undefined'||!navigator.clipboard?.write)return false;
  try{
    await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);
    return true;
  }catch(_){ return false; }
}

let currentBadgeShareId = null;
/** バッジ獲得モーダルを順に出すキュー（ミッション完了・レベルアップと競合しないよう遅延表示） */
let _badgeEarnQueue = [];
function anyBadgeBlockingOverlayOpen(){
  const ids = ['mission-popup-overlay','level-up-share-overlay','support-letter-overlay','study-diary-nudge-overlay','study-diary-overlay','study-diary-timeline-overlay'];
  for (let i = 0; i < ids.length; i++) {
    const el = document.getElementById(ids[i]);
    if (el && el.classList.contains('open')) return true;
  }
  return false;
}
function enqueueBadgeEarnPopups(newBadges){
  if (!newBadges || !newBadges.length) return;
  newBadges.forEach(function (b) { _badgeEarnQueue.push(b.id); });
  setTimeout(tryOpenNextBadgeEarnPopup, 80);
}
function tryOpenNextBadgeEarnPopup(){
  const badgeOv = document.getElementById('badge-share-overlay');
  if (badgeOv && badgeOv.classList.contains('open')) return;
  if (anyBadgeBlockingOverlayOpen()) return;
  if (!_badgeEarnQueue.length) return;
  const id = _badgeEarnQueue.shift();
  openBadgeShare(id);
}

const SHARE_URL = (SITE_CONFIG.siteOrigin || 'https://shikaku-master.jp/shobosetsubishi');
function twitterHashtagToken(value){
  return String(value||'').trim().replace(/#/g,'').replace(/\s+/g,'');
}
function getShareTwitterHashtagList(){
  const tags=[
    twitterHashtagToken(SITE_CONFIG.examName),
    twitterHashtagToken(SITE_CONFIG.brandName),
    '資格マスター',
  ].filter(Boolean);
  return [...new Set(tags)].map(tag=>'#'+tag);
}
function buildTwitterShareText(bodyCore){
  const body=String(bodyCore||'').trim();
  const tags=getShareTwitterHashtagList();
  const parts=[body, SHARE_URL];
  if(tags.length) parts.push(tags.join('\n'));
  return parts.join('\n\n');
}
function getSiteShareLabel(){
  return _cfgSiteLabel();
}
/** X Web Intent：投稿欄の並びは 本文 → URL → ハッシュタグ */
function openTwitterShareIntent(bodyCore){
  const params=new URLSearchParams();
  params.set('text', buildTwitterShareText(bodyCore));
  window.open(`https://twitter.com/intent/tweet?${params.toString()}`,'_blank','noopener,noreferrer');
}
let lastSessionShareData = null;
function buildSessionShareText(data){
  if(!data) return getSiteShareLabel() + 'で問題演習をしました。';
  const modeLabel = data.mode==='orig' ? '実践演習' : '過去問形式';
  const line = data.pct>=80
    ? 'この調子で合格に向けて積み上げます。'
    : data.pct>=60
      ? '間違えた問題を復習して、次につなげます。'
      : '解説を読み直して、一問ずつ固めます。';
  return getSiteShareLabel() + `で${modeLabel}を解きました。\n正答率 ${data.pct}%（${data.correct}/${data.total}問）\n${line}`;
}
function shareSessionResultToX(){
  openTwitterShareIntent(buildSessionShareText(lastSessionShareData));
}
function getBadgeShareText(badge){
  return getSiteShareLabel() + `で「${badge.name}」バッジを獲得しました。\n${badge.desc}\n合格を目指して学習を続けています。`;
}
function dismissBadgeShareOverlay(){
  document.getElementById('badge-share-overlay')?.classList.remove('open');
  setTimeout(tryOpenNextBadgeEarnPopup, 40);
}
function openBadgeShare(id){
  const u=getUserData();
  if(!u || !u.badges || !u.badges[id]) return;
  const badge=BADGE_DEFS.find(b=>b.id===id);
  if(!badge) return;
  currentBadgeShareId=id;
  const title=document.getElementById('badge-share-title');
  const sub=document.getElementById('badge-share-sub');
  if(title) title.textContent=`${badge.name} バッジ獲得`;
  if(sub) sub.textContent=`${badge.desc}。証明画像は保存できます。投稿文とリンクは「Xに投稿する」で投稿画面に入ります。`;
  document.getElementById('badge-share-overlay')?.classList.add('open');
  setTimeout(()=>drawBadgeShareCard(badge), 80);
}
function closeBadgeShare(e){
  const overlay=document.getElementById('badge-share-overlay');
  if(!e || e.target===overlay) dismissBadgeShareOverlay();
}

const SUPPORT_LETTER_DEPRECATED_IDS = new Set([
  'first_step',
  'first_correct_letter',
  'ten_answers',
  'fifty_answers',
  'hundred_answers',
  'bookmark_letter',
  'timer_letter',
  'three_days',
  'rights_letter',
  'law_letter',
  'limit_tax_letter',
  'review_courage',
  'hard_day',
  'perfect_letter',
  'return_letter'
]);

function getStoredLetterDef(letter){
  if(SUPPORT_LETTER_DEPRECATED_IDS.has(letter.id)) return null;
  return {
    id:letter.id,
    title:letter.title||'今日の応援レター',
    when:letter.when||'毎日の最初の訪問',
    body:letter.body||''
  };
}
function getSupportLetterBody(def){
  return def?.body ? String(def.body) : '';
}
function formatLetterDate(ts){
  const d=new Date(ts||Date.now());
  return `${d.getFullYear()}年${d.getMonth()+1}月${d.getDate()}日`;
}

const SUPPORT_LETTER_DAILY_AUTO_LIMIT = 2;

function getSupportLetterAutoState(u){
  u.letterAutoState = u.letterAutoState || {};
  const key = localDateKey();
  if(u.letterAutoState.date !== key){
    u.letterAutoState = {date:key, count:0, lastShownAt:0};
  }
  return u.letterAutoState;
}
function forceShowDailyFirstVisitLetter(u, letterId){
  const state = getSupportLetterAutoState(u);
  if(state.count >= SUPPORT_LETTER_DAILY_AUTO_LIMIT) return false;
  markSupportLetterAutoShown(u);
  saveUser(u);
  setTimeout(()=>showSupportLetter(letterId, true), 520);
  return true;
}
function markSupportLetterAutoShown(u){
  const state = getSupportLetterAutoState(u);
  state.count += 1;
  state.lastShownAt = Date.now();
}
function showSupportLetter(id, isNew){
  const u=getUserData();
  const stored=(u?.letters||[]).find(l=>l.id===id);
  if(!stored) return;
  const def=getStoredLetterDef(stored);
  if(!def) return;
  const title=document.getElementById('support-letter-title');
  const sub=document.getElementById('support-letter-sub');
  const body=document.getElementById('support-letter-body');
  if(title) title.textContent=def.title;
  if(sub) sub.textContent=isNew?'応援レターが届きました':def.when;
  if(body) body.textContent=getSupportLetterBody(def);
  document.getElementById('support-letter-overlay')?.classList.add('open');
}
function closeSupportLetter(e){
  const overlay=document.getElementById('support-letter-overlay');
  if(!e || e.target===overlay) overlay?.classList.remove('open');
}

function buildDailyVisitLetter(){
  const variants=[
    {
      title:'一問から始めましょう',
      body:'今日ここを開いてくださった時点で、もう一歩前に進んでいますので、無理のない範囲でまず一問から、一緒にペースを作っていきましょう。'
    },
    {
      title:'今日の分を積み重ねましょう',
      body:'昨日の結果はいったん脇に置いて大丈夫ですので、今日は負担にならない量で問題に触れ、小さな前進を積み重ねていきましょう。'
    },
    {
      title:'始めた事実を大切にしましょう',
      body:'学習は「始めた」ことが土台になりますので、短い時間でもよいので今日の分を残し、自分自身を励ましてあげましょう。'
    },
    {
      title:'また続きから進めましょう',
      body:'空きがあっても今日戻ってこれたこと自体が力になりますので、挽回に走らず、無理のない分量からまた歩みを再開しましょう。'
    },
    {
      title:'無理のない量で続けましょう',
      body:'量が少なくても解答と確認は確実に積み上がりますので、完璧を目指さず、今日も続けられるペースを一緒に保ちましょう。'
    },
    {
      title:'反復で慣れていきましょう',
      body:'一度で覚えきれなくても自然なことですので、一問でも復習に回し、次に少し楽になる感覚を信じて積み重ねていきましょう。'
    },
    {
      title:'根拠を一つずつ確認しましょう',
      body:'焦りが出やすい日ほどスピードより「根拠を一つ」が味方になりますので、ゆっくりでも丁寧に、今日の問題を確かめ合いましょう。'
    },
    {
      title:'今日できる分を楽しみましょう',
      body:'調子は日によりますが、開けてくださった今日の時間は貴重ですので、できる範囲の演習を前向きに進めていきましょう。'
    },
    {
      title:'苦手を味方につけましょう',
      body:'繰り返す論点ほど点数に効きやすく、後から強みにもなりますので、ひとつずつ解説込みで味方になるまで付き合いましょう。'
    },
    {
      title:'長い準備を一緒に進めましょう',
      body:'試験日はまだ先でも、準備は日々の積み重ねですので、今日このアプリでの演習も、応援しています。'
    },
    {
      title:'解説まで味わいましょう',
      body:'正解でも不正解でも、解説を読んだ分だけ定着しますので、「なぜか」をひとつ拾い上げて、自分のものにしていきましょう。'
    },
    {
      title:'ゆっくり反復しましょう',
      body:'完璧をその日に求めなくて大丈夫ですので、同じ論点に何度でも触れる前提で、焦らず信頼して続けていきましょう。'
    },
    {
      title:'続けられることを祝いましょう',
      body:'資格への道は続けられること自体が武器になりますので、今日のセッションも自分の計画への励ましとして前向きに位置づけましょう。'
    },
    {
      title:'迷いをメモに残しましょう',
      body:'選べなかった問題ほど復習の宝になりますので、正誤にかかわらずひとことメモを残し、あとから笑い話にできるまで付き合いましょう。'
    },
    {
      title:'数字も仲良くしましょう',
      body:'期間や割合は演習を重ねれば慣れてきますので、語呂や表でもよいので、自分に優しい復習の仕方で一緒になじませていきましょう。'
    },
    {
      title:'本番の作法を試しましょう',
      body:'最後まで読む・一度止まる・見直しの型などは日々の癖になりますので、今日の問題でもひとつ試し、自分を応援しましょう。'
    },
    {
      title:'休んだあとも歓迎しましょう',
      body:'毎日フル続けは無理でも普通のことですので、再開できたなら拍手です、今日は軽めの分量からまた歩調をあわせていきましょう。'
    },
    {
      title:'問題文を味方につけましょう',
      body:'キーフレーズには論点のヒントがありますので、「原則・例外」など言い換えに敏感になる練習を、今日も一問から励まし合いましょう。'
    },
    {
      title:'分野のバランスを整えましょう',
      body:'得意に偏りすぎると本番の得点がブレやすくなりますので、後回し分野へ一問だけ手を伸ばす勇気を、今日は称えていきましょう。'
    },
    {
      title:'過去問形式の問題で力試ししましょう',
      body:'頻出論点が形を変えて戻ってくる前提で復習できれば強いので、論点単位で振り返り、自分の応援団にしてあげましょう。'
    },
    {
      title:'なぜかを話せるようにしましょう',
      body:'感触だけの正答はモヤモヤになりがちですので、一問でも「なぜその肢か」を言葉にし、自分を安心させていきましょう。'
    },
    {
      title:'今日は丁寧さを増やしましょう',
      body:'処理より根拠のほうが覚えにくくなるのを遅らせますので、今日は丁寧さを一段プラスして、自分の努力を応援しましょう。'
    },
    {
      title:'短くてもゼロにしないでいきましょう',
      body:'調子が重い日は時間を絞って構いませんので、一問でも解答まで伴走できればそれで勝ちです、今日もよく来てくださいました。'
    },
    {
      title:'地道な日々を応援しましょう',
      body:'試験日の奇跡より、事前の繰り返しが頼れる味方になりますので、今日の一枚も積み上げとして誇ってよいので、一息ついて続けていきましょう。'
    },
    {
      title:'わからない型も味方にしましょう',
      body:'最初はモヤモヤでも型を覚えるだけで十分ですので、あとからの反復で晴れていきます、今日は焦らず「出会い」として受け止めましょう。'
    },
    {
      title:'誤答を宝の地図にしましょう',
      body:'点数は一時的でも、誤答位置は宝の地図になりますので、論点メモに落として次の味方に変え、前向きに次へ進みましょう。'
    },
    {
      title:'根拠を味方にしましょう',
      body:'法令・制度・用語の定義など、正誤の決め手になる根拠は得点の土台になりやすいですので、今日は「なぜそうなるか」を言葉で説明できるかを確かめながら解いていきましょう。'
    },
    {
      title:'小さな記録を残しましょう',
      body:'一行メモでも継続の地図になりますので、今日やったことを短く残し、未来の自分へエールを送ってあげましょう。'
    },
    {
      title:'今の余裕を活かしましょう',
      body:'時間に余裕があるうちに根拠まで踏み込めると直前が楽になりますので、今日は理由の確認を厚めにして、未来の自分を助けてあげましょう。'
    },
    {
      title:'自分のペースを信じましょう',
      body:'毎日同じ量でなくても続く人が多いですので、ムリのない自分専用リズムを尊重し、今日も励まし合いながら進みましょう。'
    },
    {
      title:'今日の更新を大切にしましょう',
      body:'同じ問題でも「今日解いた」は記憶の更新になりますので、可能な範囲で本日の演習に含め、積み重ねを祝いましょう。'
    }
  ];
  const idx=(new Date().getDate()+new Date().getMonth()*3)%variants.length;
  return variants[idx];
}

function handleDailyFirstVisit(){
  const u=getUserData();
  if(!u) return;
  u.visitMarks=u.visitMarks||{};
  const key=localDateKey();
  if(u.visitMarks.firstVisitDate===key) return;
  u.visitMarks.firstVisitDate=key;
  u.visitMarks.missionSpotlightDate=key;
  const daily=buildDailyVisitLetter();
  const letterId=`daily_visit_${key}`;
  u.letters=u.letters||[];
  if(!u.letters.some(l=>l.id===letterId)){
    u.letters.unshift({
      id:letterId,
      title:daily.title,
      when:'毎日の最初の訪問',
      body:daily.body,
      date:Date.now()
    });
  }
  saveUser(u);
  window._missionSpotlightPending=true;
  // quiz-startが既に表示中なら即反映、そうでなければgotoPage('quiz-start')時に拾う
  const quizStartActive=document.getElementById('page-quiz-start')?.classList.contains('active');
  if(quizStartActive) renderDailyStatus();
  window.__smPendingLetter = letterId; // 表示は解き終えて画面を移ったとき（tools/subsite_assets.py）
}

function getBadgeShareColors(badge){
  const palette=[
    ['#2f6f5e','#edf8f3'],
    ['#d06a2f','#fff3ea'],
    ['#4a6fd9','#eef3ff'],
    ['#b24aa0','#fbecf8']
  ];
  const idx=Math.max(0, BADGE_DEFS.findIndex(b=>b.id===badge.id));
  return palette[idx % palette.length];
}
function ctxRoundRectPath(ctx,x,y,w,h,r){
  const rr=Math.min(Math.max(0,r),w/2,h/2);
  ctx.moveTo(x+rr,y);
  ctx.arcTo(x+w,y,x+w,y+h,rr);
  ctx.arcTo(x+w,y+h,x,y+h,rr);
  ctx.arcTo(x,y+h,x,y,rr);
  ctx.arcTo(x,y,x+w,y,rr);
  ctx.closePath();
}
function drawCanvasBadgeIcon(ctx, icon, x, y, size, color){
  ctx.save();
  const s=size/16;
  ctx.translate(x,y);
  ctx.scale(s,s);
  ctx.strokeStyle=color;
  ctx.fillStyle=color;
  ctx.lineWidth=1.85;
  ctx.lineCap='round';
  ctx.lineJoin='round';
  ctx.beginPath();
  if(icon==='play'){
    ctx.moveTo(5,3.5); ctx.lineTo(12,8); ctx.lineTo(5,12.5); ctx.closePath(); ctx.fill();
  }else if(icon==='check'){
    ctx.moveTo(3,8.5); ctx.lineTo(6.2,11.5); ctx.lineTo(13,4); ctx.stroke();
  }else if(icon==='stack'){
    [[3,5,8,2,13,5,8,8],[3,8,8,11,13,8],[3,11,8,14,13,11]].forEach((p,i)=>{
      ctx.beginPath(); ctx.moveTo(p[0],p[1]); ctx.lineTo(p[2],p[3]); ctx.lineTo(p[4],p[5]); if(i===0){ctx.lineTo(p[6],p[7]); ctx.closePath();} ctx.stroke();
    });
  }else if(icon==='zap'){
    ctx.moveTo(9,1.5); ctx.lineTo(4,9); ctx.lineTo(8,9); ctx.lineTo(7,14.5); ctx.lineTo(12,7); ctx.lineTo(8,7); ctx.closePath(); ctx.fill();
  }else if(icon==='calendar'){
    ctx.beginPath(); ctxRoundRectPath(ctx,3,3.5,10,10,1.5); ctx.stroke(); ctx.beginPath(); ctx.moveTo(5.5,2); ctx.lineTo(5.5,5); ctx.moveTo(10.5,2); ctx.lineTo(10.5,5); ctx.moveTo(3,6.5); ctx.lineTo(13,6.5); ctx.stroke();
  }else if(icon==='review'){
    ctx.beginPath(); ctx.moveTo(3,4); ctx.lineTo(13,4); ctx.moveTo(3,8); ctx.lineTo(10,8); ctx.moveTo(3,12); ctx.lineTo(12,12); ctx.moveTo(12,7); ctx.lineTo(14,9); ctx.lineTo(12,11); ctx.stroke();
  }else if(icon==='bookmark'){
    ctx.beginPath(); ctx.moveTo(4,2.5); ctx.lineTo(12,2.5); ctx.lineTo(12,13.5); ctx.lineTo(8,11); ctx.lineTo(4,13.5); ctx.closePath(); ctx.stroke();
  }else if(icon==='timer'){
    ctx.beginPath(); ctx.arc(8,8.5,5.5,0,Math.PI*2); ctx.stroke(); ctx.beginPath(); ctx.moveTo(8,5.5); ctx.lineTo(8,8.5); ctx.lineTo(10,9.9); ctx.moveTo(6,1.5); ctx.lineTo(10,1.5); ctx.stroke();
  }else if(icon==='grid'){
    [[3,3],[9,3],[3,9],[9,9]].forEach(([gx,gy])=>{ctx.beginPath(); ctxRoundRectPath(ctx,gx,gy,4,4,1); ctx.stroke();});
  }else if(icon==='book'){
    ctx.beginPath(); ctx.moveTo(4,2.5); ctx.lineTo(9,2.5); ctx.quadraticCurveTo(12,2.5,12,5.5); ctx.lineTo(12,13.5); ctx.lineTo(7,13.5); ctx.quadraticCurveTo(4,13.5,4,10.5); ctx.closePath(); ctx.stroke(); ctx.beginPath(); ctx.moveTo(4,2.5); ctx.lineTo(4,10.5); ctx.stroke();
  }else if(icon==='award'){
    ctx.beginPath(); ctx.arc(8,6,3.5,0,Math.PI*2); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(5.5,9); ctx.lineTo(4.5,14); ctx.lineTo(8,12); ctx.lineTo(11.5,14); ctx.lineTo(10.5,9); ctx.closePath(); ctx.stroke();
  }else{
    ctx.beginPath(); ctx.arc(8,6,3.5,0,Math.PI*2); ctx.stroke(); ctx.beginPath(); ctx.moveTo(5.5,9); ctx.lineTo(4.5,14); ctx.lineTo(8,12); ctx.lineTo(11.5,14); ctx.lineTo(10.5,9); ctx.stroke();
  }
  ctx.restore();
}
function drawWrappedCanvasText(ctx, text, x, y, maxWidth, lineHeight, maxLines){
  const chars=[...String(text || '')];
  let line='', lines=[];
  chars.forEach(ch=>{
    const test=line+ch;
    if(ctx.measureText(test).width>maxWidth && line){ lines.push(line); line=ch; }
    else line=test;
  });
  if(line) lines.push(line);
  lines.slice(0,maxLines).forEach((l,i)=>ctx.fillText(l, x, y+i*lineHeight));
}
function drawBadgeShareCard(badge){
  const canvas=document.getElementById('badge-share-canvas');
  if(!canvas || !badge) return null;
  const ctx=canvas.getContext('2d');
  const W=1200, H=675;
  const [accent, soft]=getBadgeShareColors(badge);
  canvas.width=W; canvas.height=H;

  ctx.fillStyle='#f6f7f8';
  ctx.fillRect(0,0,W,H);
  const grad=ctx.createLinearGradient(0,0,W,H);
  grad.addColorStop(0, soft);
  grad.addColorStop(0.62, '#ffffff');
  grad.addColorStop(1, '#f4f4f5');
  ctx.fillStyle=grad;
  ctx.fillRect(0,0,W,H);

  ctx.fillStyle='#ffffff';
  ctx.beginPath();
  ctxRoundRectPath(ctx,80,72,W-160,H-144,36);
  ctx.fill();
  ctx.strokeStyle='rgba(17,17,17,.10)';
  ctx.lineWidth=2;
  ctx.stroke();

  ctx.textAlign='center';
  ctx.fillStyle='#555555';
  ctx.font='700 28px "Noto Sans JP", sans-serif';
  ctx.fillText(SITE_CONFIG.brandName || '消防設備士試験対策マスター', W/2, 128);
  ctx.font='600 17px "Noto Sans JP", sans-serif';
  ctx.fillText('消防設備士', W/2, 154);
  ctx.fillStyle=accent;
  ctx.font='700 34px "Noto Sans JP", sans-serif';
  ctx.fillText('学習バッジ獲得', W/2, 198);

  ctx.fillStyle=accent;
  ctx.beginPath();
  ctxRoundRectPath(ctx,W/2-74,232,148,148,34);
  ctx.fill();
  drawCanvasBadgeIcon(ctx, badge.icon, W/2-45, 255, 90, '#ffffff');

  ctx.fillStyle='#111111';
  ctx.font='800 58px "Noto Sans JP", sans-serif';
  ctx.fillText(badge.name, W/2, 450);
  ctx.fillStyle='#555555';
  ctx.font='500 30px "Noto Sans JP", sans-serif';
  drawWrappedCanvasText(ctx, badge.desc, W/2, 498, 860, 42, 2);

  const u=getUserData()||{};
  const total=Object.keys(u.answers||{}).length;
  ctx.fillStyle=soft;
  ctx.beginPath();
  ctxRoundRectPath(ctx,W/2-238,570,476,52,26);
  ctx.fill();
  ctx.fillStyle='#333333';
  ctx.font='700 24px "Noto Sans JP", sans-serif';
  ctx.fillText(`累計${total}問解答 ・ Lv${getLevel(total).lv}`, W/2, 604);
  return canvas;
}

let currentLevelUpShare=null;
function getLevelUpShareText(lu){
  if(!lu) return '';
  return getSiteShareLabel() + `でレベルアップしました！\nLv${lu.prevLv}「${lu.prevLabel}」→ Lv${lu.newLv}「${lu.newLabel}」\n累計${lu.totalAnswered}問の解答を重ねて、一歩ずつ前に進んでいます。合格を目指して学習を続けています。`;
}
function drawLevelUpShareCard(lu){
  const canvas=document.getElementById('level-up-share-canvas');
  if(!canvas||!lu) return null;
  const ctx=canvas.getContext('2d');
  const W=1200,H=675;
  const accent='#2f6f5e';
  const soft='#edf8f3';
  canvas.width=W; canvas.height=H;
  ctx.fillStyle='#f6f7f8';
  ctx.fillRect(0,0,W,H);
  const grad=ctx.createLinearGradient(0,0,W,H);
  grad.addColorStop(0, soft);
  grad.addColorStop(0.62, '#ffffff');
  grad.addColorStop(1, '#f4f4f5');
  ctx.fillStyle=grad;
  ctx.fillRect(0,0,W,H);
  ctx.fillStyle='#ffffff';
  ctx.beginPath();
  ctxRoundRectPath(ctx,80,72,W-160,H-144,36);
  ctx.fill();
  ctx.strokeStyle='rgba(17,17,17,.10)';
  ctx.lineWidth=2;
  ctx.stroke();
  ctx.textAlign='center';
  ctx.fillStyle='#555555';
  ctx.font='700 28px "Noto Sans JP", sans-serif';
  ctx.fillText(SITE_CONFIG.brandName || '消防設備士試験対策マスター', W/2, 124);
  ctx.font='600 17px "Noto Sans JP", sans-serif';
  ctx.fillText('消防設備士', W/2, 150);
  ctx.fillStyle=accent;
  ctx.font='700 38px "Noto Sans JP", sans-serif';
  ctx.fillText('レベルアップ', W/2, 196);
  ctx.fillStyle='#111111';
  ctx.font='700 48px "Noto Sans JP", sans-serif';
  ctx.fillText(`Lv${lu.prevLv}  →  Lv${lu.newLv}`, W/2, 282);
  ctx.fillStyle='#555555';
  ctx.font='600 26px "Noto Sans JP", sans-serif';
  drawWrappedCanvasText(ctx, `「${lu.prevLabel}」から「${lu.newLabel}」へ`, W/2, 326, 900, 32, 2);
  ctx.fillStyle=accent;
  ctx.font='800 56px "Noto Sans JP", sans-serif';
  ctx.fillText(`Lv${lu.newLv}`, W/2, 412);
  ctx.fillStyle='#444444';
  ctx.font='600 28px "Noto Sans JP", sans-serif';
  drawWrappedCanvasText(ctx, lu.newLabel, W/2, 462, 920, 34, 2);
  ctx.fillStyle=soft;
  ctx.beginPath();
  ctxRoundRectPath(ctx,W/2-280,542,560,52,26);
  ctx.fill();
  ctx.fillStyle='#333333';
  ctx.font='700 24px "Noto Sans JP", sans-serif';
  ctx.fillText(`累計 ${lu.totalAnswered} 問解答`, W/2, 576);
  return canvas;
}
function dismissLevelUpShareOverlay(){
  document.getElementById('level-up-share-overlay')?.classList.remove('open');
  setTimeout(tryOpenNextBadgeEarnPopup, 40);
}
function openLevelUpShare(lu){
  if(!lu) return;
  currentLevelUpShare=lu;
  const title=document.getElementById('level-up-share-title');
  const sub=document.getElementById('level-up-share-sub');
  if(title) title.textContent=`レベルアップ！ Lv${lu.newLv}`;
  if(sub) sub.textContent=`Lv${lu.prevLv}「${lu.prevLabel}」→ Lv${lu.newLv}「${lu.newLabel}」`;
  document.getElementById('level-up-share-overlay')?.classList.add('open');
  setTimeout(()=>drawLevelUpShareCard(lu), 80);
}
function closeLevelUpShare(e){
  const overlay=document.getElementById('level-up-share-overlay');
  if(!e || e.target===overlay) dismissLevelUpShareOverlay();
}
function shareLevelUpToX(){
  const lu=currentLevelUpShare;
  if(!lu) return;
  openTwitterShareIntent(getLevelUpShareText(lu));
}
window.openLevelUpShare=openLevelUpShare;
window.closeLevelUpShare=closeLevelUpShare;
window.shareLevelUpToX=shareLevelUpToX;

function saveLevelUpShareImage(){
  const lu=currentLevelUpShare;
  if(!lu) return;
  const canvas=document.getElementById('level-up-share-canvas');
  if(!canvas) return;
  drawLevelUpShareCard(lu);
  const fname=`sample-master-levelup-Lv${lu.newLv}-${new Date().toISOString().slice(0,10)}.png`;
  const a=document.createElement('a');
  a.download=fname;
  a.href=canvas.toDataURL('image/png');
  a.click();
}

function shareBadgeToX(){
  const badge=BADGE_DEFS.find(b=>b.id===currentBadgeShareId);
  if(!badge) return;
  openTwitterShareIntent(getBadgeShareText(badge));
}

function saveBadgeShareImage(){
  const badge=BADGE_DEFS.find(b=>b.id===currentBadgeShareId);
  if(!badge) return;
  const canvas=document.getElementById('badge-share-canvas');
  if(!canvas) return;
  drawBadgeShareCard(badge);
  const now=new Date();
  const fname=`sample-master-badge-${badge.id}-${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}.png`;
  const a=document.createElement('a');
  a.download=fname;
  a.href=canvas.toDataURL('image/png');
  a.click();
}

async function shareMissionToX(){
  const now = new Date();
  const dateStr = `${now.getMonth()+1}月${now.getDate()}日`;
  openTwitterShareIntent(`${getSiteShareLabel()}で今日のミッションをすべてクリアしました。\n${dateStr}も合格を目指して学習を続けています。`);
}
function buildKaisetsu(k, q){
  if(!k) return '';

  // 条文バッジ・数字強調のユーティリティ
  function tagLaw(t){
    return t.replace(/（((?:[^）]{1,34}(?:法|令|規則|条例|省令|告示|規程))[^）]{0,16}?)）/g,(_,m)=>`<span class="ks-law">${m}</span>`);
  }
  function tagNums(t){
    return t.replace(/(\d+(?:\.\d+)?(?:年|か月|ヶ月|週間|日|%|円|万円|億円|㎡|条|号|分の\d+|以上|以下|超|未満))/g,
      m=>`<strong class="ks-num-em">${m}</strong>`);
  }
  function fmt(t){ return tagNums(tagLaw(t)); }

  // ① 正解の根拠
  const s1 = `<div class="ks-body">
    <p>${fmt(k.basis.text)}</p>
    ${k.basis.example ? `<div class="ks-example"><div class="ks-example-label">具体例</div>${fmt(k.basis.example)}</div>` : ''}
  </div>`;

  // ② なぜこのルールがあるか（立法趣旨・保護法益など）— reason.text が空の問題はデータ側で未入力のことが多い
  const reasonText = k.reason && String(k.reason.text || '').trim();
  const s2 = reasonText ? `<div class="ks-body"><p>${fmt(reasonText)}</p></div>` : '';

  // ③ 図解（SVG）
  const s3 = `<div class="ks-body">
    <div class="ks-svg-wrap">${k.svg}</div>
  </div>`;

  // ④ 各選択肢がなぜ×か
  const wrongChoices = (k.choices || []).map(c => `
    <div class="ks-choice">
      <div class="ks-choice-q">「${c.label}」</div>
      <div class="ks-choice-body">
        <p>${fmt(c.reason)}</p>
        ${c.caution ? `<div class="ks-caution"><div class="ks-caution-label">混同注意</div>${fmt(c.caution)}</div>` : ''}
      </div>
    </div>`).join('');
  const s4 = `<div class="ks-body">${wrongChoices}</div>`;

  // ⑤ まとめ表
  const tableRows = (k.summary.rows || []).map(r =>
    `<tr>${r.map((c,i)=> i===0 ? `<td class="ks-td-em">${fmt(c)}</td>` : `<td>${fmt(c)}</td>`).join('')}</tr>`
  ).join('');
  const s5 = `<div class="ks-body">
    <table class="ks-table">
      <thead><tr>${k.summary.head.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
      <tbody>${tableRows}</tbody>
    </table>
  </div>`;

  const nums = ['①','②','③','④','⑤','⑥','⑦','⑧'];
  const sections = [];
  sections.push({ title:'正解の根拠', body: s1 });
  if (reasonText) sections.push({ title:'なぜこのルールがあるか', body: s2 });
  if (k.svg && String(k.svg).trim()) sections.push({ title:'図解', body: s3 });
  if ((k.choices || []).length) sections.push({ title:'各選択肢がなぜ×か', body: s4 });
  if (k.summary && k.summary.head && k.summary.rows && k.summary.rows.length) sections.push({ title:'まとめ', body: s5 });

  const sectionsHTML = sections.map((s,i) => `
    <div class="ks-section" id="ks-sec-${i}">
      <div class="ks-section-head" onclick="toggleKsSec(${i})">
        <div class="ks-num">${nums[i]||String(i+1)}</div>
        <div class="ks-title">${s.title}</div>
        <span class="ks-chevron">▼</span>
      </div>
      ${s.body}
    </div>`).join('');

  return `<div class="ks-wrap">
    <div class="ks-header">
      <div class="ks-header-label">詳細解説</div>
      <div class="ks-header-title">${k.topic || ''}</div>
    </div>
    ${sectionsHTML}
  </div>`;
}
function toggleKsSec(i){
  const el = document.getElementById('ks-sec-'+i);
  if(el) el.classList.toggle('collapsed');
}

// ===== RICH EXPLANATION BUILDER (実践演習専用・API不使用) =====
function buildRichExp(expText, opts, ans){
  // 1. 法令条文をバッジ化（民法○条、法令・制度○条など）
  function tagLaw(t){
    return t.replace(/（((?:[^）]{1,34}(?:法|令|規則|条例|省令|告示|規程))[^）]{0,16}?)）/g,(_,m)=>`<span class="rich-law">${m}</span>`);
  }
  // 2. 重要数字・期間・割合をハイライト
  function tagNums(t){
    return t.replace(/(\d+(?:\.\d+)?(?:年|か月|ヶ月|週間|日|%|円|万円|億円|㎡|m|条|号|割|分の\d+|以上|以下|超|未満))/g,
      m=>`<strong class="rich-num">${m}</strong>`);
  }
  // 3. 「ではなく」「ではない」「ではありません」を含む文を抽出（注意ポイント）
  function extractCautions(sentences){
    return sentences.filter(s=>
      /ではなく|ではない|ではありません|誤り|違い|注意|気をつけ|混同/.test(s)
    );
  }
  // 文分割（。区切り）
  const sentences = expText.split(/。/).map(s=>s.trim()).filter(Boolean);
  const cautions = extractCautions(sentences);
  // メイン解説（全文、装飾付き）
  const mainText = tagNums(tagLaw(expText));
  // 正解の根拠（最初の1〜2文を「根拠」として）
  const reasonText = tagNums(tagLaw(sentences.slice(0,2).join('。') + '。'));
  // 注意点（「ではなく」などを含む文）
  const cautionHTML = cautions.length ? `
    <div class="rich-caution">
      <div class="rich-caution-label">注意：間違えやすいポイント</div>
      <ul class="rich-caution-list">${cautions.map(c=>`<li>${tagNums(tagLaw(c))}。</li>`).join('')}</ul>
    </div>` : '';
  // 正解選択肢の確認
  const correctOptText = opts && ans !== undefined ? `<div class="rich-correct-opt">正解：${opts[ans]}</div>` : '';
  return `
    <div class="rich-exp">
      ${correctOptText}
      <div class="rich-reason">
        <div class="rich-label">根拠</div>
        <div class="rich-reason-text">${reasonText}</div>
      </div>
      ${sentences.length > 2 ? `
      <div class="rich-detail">
        <details>
          <summary class="rich-detail-summary">全文を見る</summary>
          <div class="rich-detail-body">${mainText}</div>
        </details>
      </div>` : ''}
      ${cautionHTML}
    </div>`;
}
function reviewQ(qid){
  const q=allPracticeQuestions().find(q=>q.id===qid);
  if(!q) return;
  syncMissionPopupBaseline();
  awardBadgeById('review_action');
  const u=getUserData();
  quizState.queue=[q];quizState.idx=0;quizState.sessionResults=[];quizState.scoreReplayMode=false;quizState.fromReview=true;quizState.mode=isAnyOrigQuestion(q)?'orig':'past';gotoPage('quiz');renderQ();
}

// ===== SCORE =====

// --- Session-end feedback ---
function getSessionFeedback(pct, total, res, u){
  const correct = res.filter(r=>r.correct).length;
  const dayStreak = u.dayStreak||0;
  const totalAnswered = Object.keys(u.answers||{}).length;
  const lv = getLevel(totalAnswered);

  // メッセージ候補を条件で絞り込んで選ぶ
  let msg = '';

  if(pct===100){
    const perfects = [
      '全問正解！この調子で本番に向けて積み上げよう。',
      '満点達成。今日の集中力は本物でした。',
      '全問正解。解説をさっと流し読みしておくと、さらに盤石になります。',
      '完璧なセッション。この感覚を本番でも再現できるように。',
    ];
    msg = perfects[Math.floor(Math.random()*perfects.length)];
  } else if(pct>=80){
    const goods = [
      'しっかり力がついてきています。この積み重ねが合格につながります。',
      'いいペースです。あとは苦手な数問を潰すだけ。',
      '8割超えは安定合格圏のサインです。継続してください。',
      '着実に仕上がっています。間違えた問題を重点的に確認しましょう。',
    ];
    msg = goods[Math.floor(Math.random()*goods.length)];
  } else if(pct>=60){
    const middles = [
      '合格圏まであと一歩。今日気づいた弱点が、明日の得点源になります。',
      '6割は「土台ができている」証拠。あとは精度を上げるだけです。',
      '間違えた問題には、伸びるヒントが詰まっています。',
      'ここから上がる人は、必ず復習を丁寧にやっています。',
    ];
    msg = middles[Math.floor(Math.random()*middles.length)];
  } else {
    const lows = [
      '難しい問題も含まれていました。解説を丁寧に読むと必ず理解できます。',
      '今日間違えた問題が、本番で正解になります。一問ずつ消化していきましょう。',
      '点数より「なぜ間違えたかを知ること」が大事な段階です。',
      '本試験は繰り返し解いた分だけ伸びます。焦らず続けていきましょう。',
    ];
    msg = lows[Math.floor(Math.random()*lows.length)];
  }

  // 連続学習ボーナスメッセージ
  let streakNote = '';
  if(dayStreak>=7) streakNote = `${dayStreak}日連続学習中！習慣が力になっています。`;
  else if(dayStreak>=3) streakNote = `${dayStreak}日連続！ このペースが合格を引き寄せます。`;

  // レベルアップ検知
  const prevTotal = totalAnswered - total;
  const prevLv = getLevel(prevTotal);
  let lvUpNote = '';
  let levelUp = null;
  if(lv.lv > prevLv.lv){
    lvUpNote = `Lv${prevLv.lv} → Lv${lv.lv}「${lv.label}」にレベルアップ！`;
    levelUp = {
      prevLv: prevLv.lv,
      prevLabel: prevLv.label,
      newLv: lv.lv,
      newLabel: lv.label,
      totalAnswered
    };
  }

  return { msg, streakNote, lvUpNote, levelUp };
}
function interruptQuiz(){
  if(quizState.scoreReplayMode){
    backToScoreFromReplay();
    return;
  }
  if(timer) clearInterval(timer);
  timer=null;
  showNextBtn(false,null);
  const res=quizState.sessionResults||[];
  if(!res.length){
    if(!confirm('まだ1問も解答していません。中断してよいですか？')) return;
    gotoPage('quiz-start');
    return;
  }
  quizState.scoreReplayMode=false;
  quizState.fromReview=false;
  showScore();
}

function showScore(){
  const res=quizState.sessionResults, correct=res.filter(r=>r.correct).length;
  const pct=Math.round(correct/res.length*100);
  window.__lastQuizPct=pct; // 得点連動CTA用に直近の正答率を保持
  lastSessionShareData={mode:quizState.mode,correct,total:res.length,pct};
  const u=getUserData(); u.sessions=u.sessions||[];u.sessions.push({date:Date.now(),correct,total:res.length,pct,mode:quizState.mode});saveUser(u);
  // session-end badge check
  const sessionNewBadges=checkAndAwardBadges({correct,sessionResults:res,u});
  if(sessionNewBadges.length) saveUser(u);
  if(sessionNewBadges.length){
    sessionNewBadges.forEach(function(b){ _badgeEarnQueue.push(b.id); });
  }
  // 復習からの場合はスコア画面をスキップして復習リストに戻る
  if(quizState.fromReview){
    quizState.fromReview=false;
    gotoPage('review');
    if(sessionNewBadges.length) setTimeout(tryOpenNextBadgeEarnPopup, 400);
    return;
  }
  gotoPage('score');
  // Session-end message
  const fb = getSessionFeedback(pct, res.length, res, u);
  const msgEl = document.getElementById('score-session-msg');
  if(msgEl){
    const extras = [fb.streakNote, fb.lvUpNote].filter(Boolean);
    msgEl.innerHTML = `<div class="session-msg-card">
      <div class="session-msg-main">${fb.msg}</div>
      ${extras.map(e=>`<div class="session-msg-extra">${e}</div>`).join('')}
    </div>`;
  }
  const color=pct>=80?'var(--green)':pct>=60?'var(--text2)':'var(--red)';
  const circ=2*Math.PI*50;
  document.getElementById('score-ring-wrap').innerHTML=`
    <div class="score-ring"><svg width="120" height="120" viewBox="0 0 120 120">
      <circle cx="60" cy="60" r="50" fill="none" stroke="var(--bg4)" stroke-width="8"/>
      <circle cx="60" cy="60" r="50" fill="none" stroke="${color}" stroke-width="8"
        stroke-dasharray="${circ}" stroke-dashoffset="${circ*(1-pct/100)}" stroke-linecap="round"/>
    </svg>
    <div class="score-ring-label"><div class="score-ring-pct" style="color:${color}">${pct}%</div><div class="score-ring-sub">正答率</div></div></div>`;
  const det=document.getElementById('score-details');
  if(det){
    det.className='score-detail-grid';
    det.innerHTML='';
  }
  const wrongCount=res.filter(r=>!r.correct).length;
  const retryBtn=document.getElementById('btn-retry-wrong');
  if(retryBtn){
    retryBtn.style.display=wrongCount>0?'':'none';
    retryBtn.textContent='間違えた'+wrongCount+'問を復習';
  }
  // Show newly earned badges
  const earnedEl=document.getElementById('score-badges-earned');
  if(earnedEl&&sessionNewBadges.length){
    earnedEl.innerHTML='<div class="section-label" style="margin-bottom:8px"><svg class="sec-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="9" r="5.5"/><path d="M8.5 13.3L7 21l5-2.5 5 2.5-1.5-7.7"/></svg>バッジ獲得</div><div class="score-badges-row">'
      +sessionNewBadges.map(b=>`<div class="score-earned-badge"><span class="badge-icon" style="width:24px;height:24px;border-radius:6px">${badgeIconHTML(b.icon)}</span>${b.name}</div>`).join('')+'</div>';
  }else if(earnedEl){ earnedEl.innerHTML=''; }
  const scoreAccordion=document.getElementById('score-q-accordion');
  if(scoreAccordion) scoreAccordion.open=false;
  const scoreAccordionMeta=document.getElementById('score-q-accordion-meta');
  if(scoreAccordionMeta) scoreAccordionMeta.textContent='全'+res.length+'問';
  document.getElementById('score-q-list').innerHTML=res.map((r,idx)=>`
    <div class="score-q-item score-q-click" role="button" tabindex="0" onclick="openScoreQuestion(${idx})" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openScoreQuestion(${idx});}">
      <div class="score-q-icon">${r.correct?'○':'×'}</div>
      <div class="score-q-text">${r.q.text.slice(0,40)}…</div>
      <div class="score-q-time">${r.time.toFixed(1)}s</div>
    </div>`).join('');
  if(fb.levelUp){
    setTimeout(()=>openLevelUpShare(fb.levelUp), 380);
  } else if(sessionNewBadges.length){
    setTimeout(tryOpenNextBadgeEarnPopup, 450);
  }
}

// ===== REVIEW（自動おすすめ） =====
const RECOMMENDED_REVIEW_MAX=30;
/** この件数以上の候補があるときのみ、下限〜最大の間でランダムに本数を決める（毎回同じ件数になりにくくする） */
const RECOMMENDED_REVIEW_MIN_VARIED=20;
function pickRecommendedReviewTakeCount(poolLen){
  if(poolLen<=0) return 0;
  if(poolLen<RECOMMENDED_REVIEW_MIN_VARIED) return poolLen;
  const cap=Math.min(poolLen, RECOMMENDED_REVIEW_MAX);
  return RECOMMENDED_REVIEW_MIN_VARIED+Math.floor(Math.random()*(cap-RECOMMENDED_REVIEW_MIN_VARIED+1));
}
function getReviewRecommendationFieldScores(u, allQ){
  const bookmarkMap=u.bookmarks||{};
  const answers=u.answers||{};
  const srsFn=typeof window.takkenGetSrsDueQueue==='function'?window.takkenGetSrsDueQueue:null;
  const srsQueue=srsFn?srsFn():[];
  const srsByField={};
  srsQueue.forEach(({q})=>{
    srsByField[q.field]=(srsByField[q.field]||0)+1;
  });
  const wrongByField={};
  const bmByField={};
  const staleSumByField={};
  allQ.forEach(q=>{
    const fid=q.field;
    if(bookmarkMap[q.id]) bmByField[fid]=(bmByField[fid]||0)+1;
    const a=answers[q.id];
    if(a&&a.ans!==q.ans){
      wrongByField[fid]=(wrongByField[fid]||0)+1;
      const days=a.date?(Date.now()-a.date)/864e5:0;
      staleSumByField[fid]=(staleSumByField[fid]||0)+Math.min(days,120);
    }
  });
  return FIELDS.map(f=>{
    const fid=f.id;
    const wrong=wrongByField[fid]||0;
    const bm=bmByField[fid]||0;
    const srs=srsByField[fid]||0;
    const staleAvg=wrong?Math.min(40,(staleSumByField[fid]||0)/wrong):0;
    const score=wrong*14+bm*9+srs*11+staleAvg;
    return {fieldId:fid,fieldName:f.name,wrong,bm,srs,score};
  }).filter(x=>x.score>0).sort((a,b)=>b.score-a.score);
}
function buildRecommendedReviewQueue(u, allQ, fieldScores){
  const bookmarkMap=u.bookmarks||{};
  const answers=u.answers||{};
  const srsFn=typeof window.takkenGetSrsDueQueue==='function'?window.takkenGetSrsDueQueue:null;
  const srsQueue=srsFn?srsFn():[];
  const rankQ=q=>{
    const srsEntry=srsQueue.find(s=>String(s.q.id)===String(q.id));
    let s=0;
    if(srsEntry) s+=95-(srsEntry.srs.level||0)*14;
    const a=answers[q.id];
    if(a&&a.ans!==q.ans){
      s+=52;
      const days=a.date?(Date.now()-a.date)/864e5:0;
      s+=Math.min(28,days/3.5);
    }
    if(bookmarkMap[q.id]) s+=22;
    return s;
  };
  const topFields=new Set((fieldScores.length?fieldScores:[]).slice(0,3).map(x=>x.fieldId));
  if(topFields.size){
    const pool=[];
    const seen=new Set();
    const push=q=>{
      if(!q||seen.has(q.id)) return;
      seen.add(q.id);
      pool.push(q);
    };
    srsQueue.filter(({q})=>topFields.has(q.field)).forEach(({q})=>push(q));
    allQ.filter(q=>topFields.has(q.field)&&answers[q.id]&&answers[q.id].ans!==q.ans).forEach(push);
    allQ.filter(q=>topFields.has(q.field)&&bookmarkMap[q.id]).forEach(push);
    pool.sort((a,b)=>rankQ(b)-rankQ(a));
    if(pool.length) return pool.slice(0,pickRecommendedReviewTakeCount(pool.length));
  }
  const pool=[];
  const seen=new Set();
  srsQueue.forEach(({q})=>{
    if(seen.has(q.id)) return;
    seen.add(q.id);
    pool.push(q);
  });
  allQ.filter(q=>answers[q.id]&&answers[q.id].ans!==q.ans).forEach(q=>{
    if(seen.has(q.id)) return;
    seen.add(q.id);
    pool.push(q);
  });
  allQ.filter(q=>bookmarkMap[q.id]).forEach(q=>{
    if(seen.has(q.id)) return;
    seen.add(q.id);
    pool.push(q);
  });
  pool.sort((a,b)=>rankQ(b)-rankQ(a));
  return pool.slice(0,pickRecommendedReviewTakeCount(pool.length));
}
function buildReviewRecommendationHTML(scores, queueLen){
  if(!queueLen) return '';
  return `<div class="review-rec-block"><button type="button" class="review-rec-btn" id="btn-review-rec-start" onclick="startRecommendedReviewQuiz()">おすすめの${queueLen}問を解く</button></div>`;
}
function startRecommendedReviewQuiz(){
  const ids=window.__reviewRecQueueIds;
  if(!ids||!ids.length){
    if(typeof showToast==='function') showToast('おすすめ対象の問題がありません','info',1600);
    return;
  }
  const allQ=allPracticeQuestions();
  const queue=ids.map(id=>allQ.find(q=>String(q.id)===String(id))).filter(Boolean);
  if(!queue.length) return;
  quizState.queue=queue;
  quizState.idx=0;
  quizState.sessionResults=[]; quizState.scoreReplayMode=false;
  quizState.fromReview=true;
  quizState.mode='recommended';
  gotoPage('quiz');
  renderQ();
}
window.startRecommendedReviewQuiz=startRecommendedReviewQuiz;

// ===== REVIEW =====
function toggleReviewGroup(id){
  const body=document.getElementById('rg-body-'+id);
  const chev=document.getElementById('rg-chev-'+id);
  if(!body||!chev) return;
  body.classList.toggle('open');
  chev.classList.toggle('open');
}
function renderReview(){
  const u=getUserData();
  const allQ=allPracticeQuestions();
  if(typeof window.takkenInitSrsFromAnswers==='function') window.takkenInitSrsFromAnswers();

  const recScores=getReviewRecommendationFieldScores(u, allQ);
  const recQueue=buildRecommendedReviewQueue(u, allQ, recScores);
  window.__reviewRecQueueIds=recQueue.map(q=>q.id);
  const htmlRec=buildReviewRecommendationHTML(recScores, recQueue.length);

  const wrongQs=allQ.filter(q=>u.answers[q.id]&&u.answers[q.id].ans!==q.ans);
	  const bookmarkMap=u.bookmarks||{};
		  const bookmarkedQs=allQ
		    .filter(q=>bookmarkMap[q.id])
		    .sort((a,b)=>{
		      const an=getBookmarkNote(a.id);
		      const bn=getBookmarkNote(b.id);
		      if(!!bn.text!==!!an.text) return bn.text?1:-1;
		      if(an.text&&bn.text) return (bn.updatedAt||0)-(an.updatedAt||0);
		      return (bookmarkMap[b.id]||0)-(bookmarkMap[a.id]||0);
		    });

	  const fmt=d=>new Date(d).toLocaleDateString('ja',{month:'numeric',day:'numeric'});

	  // カード生成
		  function makeCard(q,isWrong,isBookmarkedCard=false,noteFocused=false){
		    const dateStr=u.answers[q.id]?.date?fmt(u.answers[q.id].date):'';
		    const isOrig=!!q.unit;
		    const note=getBookmarkNote(q.id);
			    const noteLimit=noteFocused?150:72;
		    const notePreview=note.text
		      ? `<div class="review-note-preview"><span>メモ</span><div>${escapeHTML(note.text.length>noteLimit?note.text.slice(0,noteLimit)+'…':note.text)}</div></div>`
		      : '';
		    const sourceTag=isOrig
		      ?`<span class="tag tag-gray">実践演習</span>`
		      :`<span class="tag tag-gray">${(q.year!=null&&q.year!=='')?formatPastYearLabel(q.year):''}</span>`;
		    return `<div class="review-card${note.text?' has-note':''}" onclick="reviewQ(${q.id})">
		      <div class="review-indicator" style="background:${noteFocused&&note.text?'var(--ink)':'var(--bg4)'}"></div>
	      <div class="review-body">
	        <div class="review-q">${q.text}</div>
	        <div class="review-meta">
	          ${sourceTag}
	          ${isWrong?'<span class="tag tag-gray">不正解</span>':''}
		          ${isBookmarkedCard?'<span class="tag tag-blue">ブックマーク</span>':''}
		          ${note.text?'<span class="tag tag-gray">メモあり</span>':''}
		          ${dateStr?`<span style="font-size:12px;color:var(--text3);margin-left:auto">${dateStr}</span>`:''}
		        </div>
		        ${notePreview}
	      </div>
      <div class="review-arrow">›</div>
    </div>`;
  }

	  // 分野→単元/年度でグループ化して描画（折りたたみ対応）
		  function renderGroup(qs,isWrong,isBookmarkedGroup=false,groupKey='',noteFocused=false,startOpen=true){
		    let html='';
	    FIELDS.forEach(f=>{
	      const fqs=qs.filter(q=>q.field===f.id);
	      if(!fqs.length) return;
	      const gid='field-'+(groupKey||isWrong)+'-'+f.id;
	      html+=`<div class="review-group-header" onclick="toggleReviewGroup('${gid}')">
	        <div class="review-group-header-left">
	          <span class="review-group-chevron${startOpen?' open':''}" id="rg-chev-${gid}">›</span>
	          <span>${f.name}</span>
	          <span style="font-weight:400;color:var(--text3)">${fqs.length}問</span>
	        </div>
	      </div>
	      <div class="review-group-body${startOpen?' open':''}" id="rg-body-${gid}">`;
      // 実践演習（practice_questions.csv）
      const csvOrigQs=fqs.filter(q=>isCsvPracticePoolQuestion(q));
      if(csvOrigQs.length){
        const years=[...new Set(csvOrigQs.map(q=>q.year))].filter(Boolean).sort((a,b)=>b-a);
        years.forEach(y=>{
          const yqs=csvOrigQs.filter(q=>q.year===y);
          const ylabel=formatPastYearLabel(y)||(y+'年');
          html+=`<div style="font-size:12px;font-weight:600;color:var(--text3);margin:10px 0 5px;padding-left:2px">${ylabel}（${yqs.length}問）</div>`;
	          html+=`<div class="review-grid" style="margin-bottom:4px">${yqs.map(q=>makeCard(q,isWrong,isBookmarkedGroup,noteFocused)).join('')}</div>`;
        });
      }
      // 過去問形式（本試形式プール）
      const pastQs=fqs.filter(q=>!q.unit&&!isCsvPracticePoolQuestion(q)&&q.year);
      if(pastQs.length){
        const years=[...new Set(pastQs.map(q=>q.year))].filter(Boolean).sort((a,b)=>b-a);
        years.forEach(y=>{
          const yqs=pastQs.filter(q=>q.year===y);
          const ylabel=formatPastYearLabel(y)||(y+'年');
          html+=`<div style="font-size:12px;font-weight:600;color:var(--text3);margin:10px 0 5px;padding-left:2px">${ylabel}（${yqs.length}問）</div>`;
	          html+=`<div class="review-grid" style="margin-bottom:4px">${yqs.map(q=>makeCard(q,isWrong,isBookmarkedGroup,noteFocused)).join('')}</div>`;
        });
      }
      html+=`</div>`;
    });
    return html;
  }

	  let htmlBookmarks='';
	  if(bookmarkedQs.length){
		    htmlBookmarks=renderGroup(bookmarkedQs,false,true,'bookmarks',true,false);
	  }

	  let htmlWrong='';
	  if(wrongQs.length){
	    htmlWrong=renderGroup(wrongQs,true,false,'wrong',false,false);
	  } else {
	    htmlWrong='<p class="review-section-empty" role="status">いま不正解として記録されている問題はありません。</p>';
	  }

	  const reviewIntroRecommended='過去の学習履歴などから、復習すべきテーマを自動で抽出します。';

	  const reviewIntroBookmark='問題画面でブックマークした問題の一覧です。';

	  const reviewIntroWrong='一度誤答した問題です。解説を確認してから、もう一度チャレンジしましょう。';

	  const htmlBookmarkSection=`<section class="review-page-section" aria-labelledby="review-head-bm">
	      <h2 id="review-head-bm" class="review-section-heading">ブックマーク</h2>
	      <p class="review-section-desc">${reviewIntroBookmark}</p>
	      ${bookmarkedQs.length ? htmlBookmarks : '<p class="review-section-empty" role="status">ブックマークしている問題はありません。</p>'}
	    </section>`;

	  document.getElementById('review-list').innerHTML=`
	    <section class="review-page-section" aria-labelledby="review-head-rec">
	      <h2 id="review-head-rec" class="review-section-heading">おすすめの再学習テーマ</h2>
	      <p class="review-section-desc">${reviewIntroRecommended}</p>
	      ${htmlRec}
	      <div id="srs-review-wrap"></div>
	    </section>
	    ${htmlBookmarkSection}
	    <section class="review-page-section" aria-labelledby="review-head-wrong">
	      <h2 id="review-head-wrong" class="review-section-heading">不正解</h2>
	      <p class="review-section-desc">${reviewIntroWrong}</p>
	      ${htmlWrong}
	    </section>`;

	  renderSrsBanner(document.getElementById('srs-review-wrap'));
}

// ===== ANALYTICS =====
/** 当日の解答がこの回数以上なら学習日記を促す（同一日はロックで1回のみ・ログイン済み・メモなし・ミュートなしのときのみ） */
const STUDY_DIARY_NUDGE_MIN_ANSWERS_TODAY = 50;

/** 通常クイズ・一問一答など、解答ボタン1回につき1増やす（同一問題のやり直しもカウント。学習日記のしきい値用） */
function bumpDailyAnswerAttemptCount(u){
  if(!u) return 0;
  const k=localDateKey();
  const m=u.dailyAnswerAttemptCountByDate=u.dailyAnswerAttemptCountByDate||{};
  m[k]=(m[k]||0)+1;
  return m[k];
}
/** 日別の解答「回数」と、履歴上のユニーク問題数の大きい方（移行直後も含め漏れにくくする） */
function getEffectiveDailyAnsweredCount(u, isoDate){
  const map=(u?.dailyAnswerAttemptCountByDate||{})[isoDate]||0;
  const uniq=getStudyDayAnswerStats(isoDate).answered;
  return Math.max(map, uniq);
}

/** 連続解答でタイマーが多重起動しないよう遅延し、表示直前に条件を再評価する */
function scheduleStudyDiaryNudgeCheck(){
  clearTimeout(window._studyDiaryNudgeDebounceTimer);
  window._studyDiaryNudgeDebounceTimer=setTimeout(()=>tryOpenStudyDiaryNudgePopup(),500);
}
function tryOpenStudyDiaryNudgePopup(){
  try{
    if(!currentUser) return;
    const u=getUserData();
    if(!u) return;
    const todayKey=localDateKey();
    if((u.studyDiaryPromptMutedDate||'')===todayKey) return;
    if((u.studyDiaryNudgeLastPromptDate||'')===todayKey) return;
    const threshold=STUDY_DIARY_NUDGE_MIN_ANSWERS_TODAY;
    if(getEffectiveDailyAnsweredCount(u,todayKey)<threshold) return;
    if(studyDiaryHasEntry(todayKey)) return;
    const overlay=document.getElementById('study-diary-nudge-overlay');
    if(!overlay){ console.warn('[study-diary-nudge] overlay not found'); return; }
    window._studyDiaryNudgeDate=todayKey;
    const answeredNow=getEffectiveDailyAnsweredCount(u,todayKey);
    const sub=document.getElementById('study-diary-nudge-sub');
    if(sub) sub.textContent=`きょうすでに${answeredNow}回解答しています。一行でもよければ、この日の学習日記へ振り返りを残しますか？あとから記録・分析画面（学習カレンダー）からいつでも見返せます。（※1日につき1回まで表示します／${threshold}回以上解答したとき）`;
    overlay.classList.add('open');
    overlay.setAttribute('aria-hidden','false');
    /** モーダルが実際に開いた日以降だけ再通知しない（タイマーだけ先にロックして表示失敗すると当日は二度と出なかった不具合の修正） */
    u.studyDiaryNudgeLastPromptDate=todayKey;
    saveUser(u);
  }catch(err){
    console.warn('[study-diary-nudge]',err);
  }
}
function closeStudyDiaryNudgeOverlay(){
  const el=document.getElementById('study-diary-nudge-overlay');
  if(el){
    el.classList.remove('open');
    el.setAttribute('aria-hidden','true');
  }
}
function studyDiaryNudgeBackdropClose(e){
  if(e&&e.target!==e.currentTarget) return;
  closeStudyDiaryNudgeOverlay();
}
function studyDiaryNudgeOpenEditor(){
  const iso=window._studyDiaryNudgeDate||localDateKey();
  closeStudyDiaryNudgeOverlay();
  openStudyDiaryModal(null, iso);
}
function studyDiaryNudgeMuteRestOfToday(){
  const u=getUserData();
  if(u){
    u.studyDiaryPromptMutedDate=localDateKey();
    saveUser(u);
  }
  closeStudyDiaryNudgeOverlay();
}

function renderAnalytics(){
  renderStudyCalendar();
}
function getDailyAnswerCounts(){
  const u=getUserData();
  const counts={};
  Object.values(u?.answers||{}).forEach(a=>{
    if(!a.date) return;
    const d=new Date(a.date);
    if(Number.isNaN(d.getTime())) return;
    const key=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
    counts[key]=(counts[key]||0)+1;
  });
  return counts;
}
function dateKey(d){
  return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
}
function studyDiaryHasEntry(isoKey){
  const u=getUserData();
  if(!u?.studyDiary?.[isoKey]) return false;
  return normalizeStudyDiaryCell(u.studyDiary[isoKey]).text.length>0;
}
function openStudyDiaryModal(ev, isoDate){
  if(ev && typeof ev.stopPropagation==='function') ev.stopPropagation();
  if(!currentUser){
    if(typeof showToast==='function') showToast('学習日記を使うにはログインしてください','badge',2800);
    return;
  }
  studyDiaryEditingDate=isoDate;
  const u=getUserData();
  const cell=u?.studyDiary?.[isoDate] ? normalizeStudyDiaryCell(u.studyDiary[isoDate]) : {text:''};
  const ta=document.getElementById('study-diary-text');
  if(ta) ta.value=cell.text;
  const [y,m,d]=isoDate.split('-').map(Number);
  const wd=['日','月','火','水','木','金','土'][new Date(y,m-1,d).getDay()];
  const dateEl=document.getElementById('study-diary-modal-date');
  if(dateEl) dateEl.textContent=`${y}年${m}月${d}日（${wd}）`;
  document.getElementById('study-diary-overlay')?.classList.add('open');
  setTimeout(()=>{ try{ ta?.focus(); }catch(_){ } }, 80);
}
function closeStudyDiaryModal(e){
  const overlay=document.getElementById('study-diary-overlay');
  if(!e || e.target===overlay) overlay?.classList.remove('open');
}
function saveStudyDiary(){
  const u=getUserData();
  if(!u || !studyDiaryEditingDate) return;
  const ta=document.getElementById('study-diary-text');
  const text=(ta?.value||'').trim();
  u.studyDiary=u.studyDiary||{};
  if(!text) delete u.studyDiary[studyDiaryEditingDate];
  else u.studyDiary[studyDiaryEditingDate]={text,updatedAt:Date.now()};
  saveUser(u);
  document.getElementById('study-diary-overlay')?.classList.remove('open');
  renderStudyCalendar();
  if(typeof showToast==='function') showToast('保存しました','badge',2200);
  scheduleLearningSyncToSupabase();
}
/** 指定日（YYYY-MM-DD）に記録された解答の件数・正解数・正答率 */
function getStudyDayAnswerStats(isoKey){
  const u=getUserData();
  const answers=u?.answers||{};
  let answered=0,correct=0;
  let qById=null;
  try{
    qById=new Map(allPracticeQuestions().map(q=>[String(q.id),q]));
  }catch(_){ qById=new Map(); }
  Object.entries(answers).forEach(([qid,a])=>{
    if(!a||a.date==null) return;
    const d=new Date(a.date);
    if(Number.isNaN(d.getTime())) return;
    const key=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
    if(key!==isoKey) return;
    answered++;
    const q=qById.get(String(qid));
    if(q && Number(a.ans)===Number(q.ans)) correct++;
  });
  const pct=answered?Math.round(correct/answered*100):0;
  return {answered,correct,pct};
}
function buildStudyDiaryShareText(isoKey){
  let raw='';
  const ta=document.getElementById('study-diary-text');
  const overlay=document.getElementById('study-diary-overlay');
  if(overlay?.classList.contains('open')&&studyDiaryEditingDate===isoKey&&ta){
    raw=(ta.value||'').trim();
  }else{
    const u=getUserData();
    raw=u?.studyDiary?.[isoKey]?normalizeStudyDiaryCell(u.studyDiary[isoKey]).text:'';
  }
  const {answered,correct,pct}=getStudyDayAnswerStats(isoKey);
  const lines=[];
  if(raw) lines.push(raw);
  lines.push(`【${_cfgBrand()}｜${_cfgExam()}｜この日の記録（${isoKey}）】`);
  lines.push(`解答 ${answered}問／正解 ${correct}問／正答率 ${pct}%`);
  lines.push('合格を目指して学習を続けています。');
  return lines.join('\n\n');
}
function shareStudyDiaryToX(){
  if(!studyDiaryEditingDate) return;
  openTwitterShareIntent(buildStudyDiaryShareText(studyDiaryEditingDate));
}
/** 解答または日記メモがある日付を収集し新しい順で返す */
function getStudyDiaryTimelineDates(){
  const u=getUserData();
  if(!u) return [];
  const counts=getDailyAnswerCounts();
  const keySet=new Set();
  Object.keys(counts||{}).forEach(k=>{ if((counts[k]||0)>0) keySet.add(k); });
  Object.keys(u.studyDiary||{}).forEach(k=>{
    if(normalizeStudyDiaryCell(u.studyDiary[k]).text) keySet.add(k);
  });
  return [...keySet].sort((a,b)=>b.localeCompare(a));
}
function renderStudyDiaryTimelineList(){
  const container=document.getElementById('study-diary-timeline-list');
  if(!container) return;
  const dates=getStudyDiaryTimelineDates();
  if(!dates.length){
    container.innerHTML='<p class="study-diary-tl-empty">まだ記録がありません。カレンダーの日付をタップして解答やメモを残すと、ここに表示されます。</p>';
    return;
  }
  const u=getUserData();
  container.innerHTML=dates.map(iso=>{
    const [y,m,d]=iso.split('-').map(Number);
    const wd=['日','月','火','水','木','金','土'][new Date(y,m-1,d).getDay()];
    const memo=u?.studyDiary?.[iso]?normalizeStudyDiaryCell(u.studyDiary[iso]).text:'';
    const {answered,correct,pct}=getStudyDayAnswerStats(iso);
    const memoBlock=memo
      ? `<div class="study-diary-tl-memo">${escapeHTML(memo)}</div>`
      : `<div class="study-diary-tl-memo empty">メモなし · タップで編集</div>`;
    return `<div class="study-diary-tl-item" role="button" tabindex="0" onclick="editStudyDiaryFromTimeline('${iso}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();editStudyDiaryFromTimeline('${iso}');}" aria-label="${y}年${m}月${d}日の学習日記を開く">
      <div class="study-diary-tl-head">
        <span class="study-diary-tl-date">${y}年${m}月${d}日（${wd}）</span>
        <span class="study-diary-tl-stats">解答${answered} · 正${correct} · ${pct}%</span>
      </div>
      ${memoBlock}
    </div>`;
  }).join('');
}
function openStudyDiaryTimeline(){
  if(!currentUser){
    if(typeof showToast==='function') showToast('一覧を表示するにはログインしてください','badge',2600);
    return;
  }
  renderStudyDiaryTimelineList();
  document.getElementById('study-diary-timeline-overlay')?.classList.add('open');
}
function closeStudyDiaryTimeline(e){
  const overlay=document.getElementById('study-diary-timeline-overlay');
  if(!e||e.target===overlay) overlay?.classList.remove('open');
}
function editStudyDiaryFromTimeline(iso){
  document.getElementById('study-diary-timeline-overlay')?.classList.remove('open');
  openStudyDiaryModal(null, iso);
}
window.openStudyDiaryTimeline=openStudyDiaryTimeline;
window.closeStudyDiaryTimeline=closeStudyDiaryTimeline;
window.editStudyDiaryFromTimeline=editStudyDiaryFromTimeline;
function startOfWeek(d){
  const day=new Date(d.getFullYear(),d.getMonth(),d.getDate());
  day.setDate(day.getDate()-day.getDay());
  return day;
}
function makeStudyCalendarDay(d,counts,today){
  const key=dateKey(d);
  const cnt=counts[key]||0;
  const hasDiary=studyDiaryHasEntry(key);
  const cls=[
    'study-cal-day',
    cnt>0?'studied':'',
    d.getTime()===today.getTime()?'today':'',
    d.getTime()>today.getTime()?'future':'',
    hasDiary?'has-diary':''
  ].filter(Boolean).join(' ');
  const diaryHint=hasDiary?'（日記あり）':'';
  return {
    cnt,
    html:`<div class="${cls}" title="${d.toLocaleDateString('ja-JP')} ${cnt}問${diaryHint}" role="button" tabindex="0" onclick="openStudyDiaryModal(event,'${key}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openStudyDiaryModal(event,'${key}');}">
      <span class="study-cal-date">${d.getDate()}</span>
      <span class="study-cal-count">${cnt}</span>
    </div>`
  };
}
function switchAnalyticsCalendarMode(mode){
  analyticsCalendarMode=mode;
  const now=new Date();
  if(!analyticsCalendarMonth) analyticsCalendarMonth=new Date(now.getFullYear(),now.getMonth(),1).getTime();
  if(!analyticsCalendarWeek) analyticsCalendarWeek=startOfWeek(now).getTime();
  renderStudyCalendar();
}
function shiftAnalyticsCalendar(delta){
  const now=new Date();
  if(analyticsCalendarMode==='week'){
    const base=analyticsCalendarWeek?new Date(analyticsCalendarWeek):startOfWeek(now);
    base.setDate(base.getDate()+delta*7);
    analyticsCalendarWeek=startOfWeek(base).getTime();
  } else {
    const base=analyticsCalendarMonth?new Date(analyticsCalendarMonth):new Date();
    base.setMonth(base.getMonth()+delta,1);
    analyticsCalendarMonth=new Date(base.getFullYear(),base.getMonth(),1).getTime();
  }
  renderStudyCalendar();
}
function renderStudyCalendar(){
  const el=document.getElementById('an-calendar');
  if(!el) return;
  const now=new Date();
  if(!analyticsCalendarMonth) analyticsCalendarMonth=new Date(now.getFullYear(),now.getMonth(),1).getTime();
  if(!analyticsCalendarWeek) analyticsCalendarWeek=startOfWeek(now).getTime();
  const today=new Date(now.getFullYear(),now.getMonth(),now.getDate());
  const counts=getDailyAnswerCounts();
  const isWeek=analyticsCalendarMode==='week';
  let label='', gridHTML='', total=0, studiedDays=0;
  if(isWeek){
    const weekStart=new Date(analyticsCalendarWeek);
    const weekEnd=new Date(weekStart); weekEnd.setDate(weekStart.getDate()+6);
    label=`${weekStart.getFullYear()}.${String(weekStart.getMonth()+1).padStart(2,'0')}.${String(weekStart.getDate()).padStart(2,'0')} - ${String(weekEnd.getMonth()+1).padStart(2,'0')}.${String(weekEnd.getDate()).padStart(2,'0')}`;
    const days=[];
    for(let i=0;i<7;i++){
      const d=new Date(weekStart); d.setDate(weekStart.getDate()+i);
      const day=makeStudyCalendarDay(d,counts,today);
      if(day.cnt>0){ total+=day.cnt; studiedDays++; }
      days.push(day.html);
    }
    gridHTML=days.join('');
  } else {
    const monthDate=new Date(analyticsCalendarMonth);
    const year=monthDate.getFullYear(), month=monthDate.getMonth();
    const first=new Date(year,month,1);
    const last=new Date(year,month+1,0);
    const blanks=Array.from({length:first.getDay()},()=>'<div class="study-cal-day empty" aria-hidden="true"></div>');
    const days=[];
    label=`${year}.${String(month+1).padStart(2,'0')}`;
    for(let dayNum=1;dayNum<=last.getDate();dayNum++){
      const d=new Date(year,month,dayNum);
      const day=makeStudyCalendarDay(d,counts,today);
      if(day.cnt>0){ total+=day.cnt; studiedDays++; }
      days.push(day.html);
    }
    gridHTML=blanks.join('')+days.join('');
  }
  const weekLabels=['日','月','火','水','木','金','土'].map(w=>`<div class="study-cal-weekday">${w}</div>`).join('');
  el.innerHTML=`<div class="study-cal-head">
      <div class="study-cal-month">${label}</div>
      <div class="study-cal-tools">
        <div class="study-cal-tabs" role="group" aria-label="カレンダー表示">
          <button class="study-cal-tab ${!isWeek?'on':''}" onclick="switchAnalyticsCalendarMode('month')">月</button>
          <button class="study-cal-tab ${isWeek?'on':''}" onclick="switchAnalyticsCalendarMode('week')">週</button>
        </div>
        <div class="study-cal-nav">
          <button class="study-cal-btn" onclick="shiftAnalyticsCalendar(-1)" aria-label="${isWeek?'前の週':'前の月'}">‹</button>
          <button class="study-cal-btn" onclick="shiftAnalyticsCalendar(1)" aria-label="${isWeek?'次の週':'次の月'}">›</button>
        </div>
      </div>
    </div>
    <div class="study-cal-weekdays">${weekLabels}</div>
    <div class="study-cal-grid">${gridHTML}</div>
    <div class="study-cal-summary"><span>この${isWeek?'週':'月'}の学習日 <strong>${studiedDays}</strong>日</span><span>解答数 <strong>${total}</strong>問</span></div>
    <div class="study-cal-diary-hint">日付をタップしてメモを書けます。「時系列一覧」で過去を一覧できます。モーダルから解答数つきでXに投稿できます。</div>`;
}

function renderSupportLetterList(){
  const el=document.getElementById('support-letter-list');
  if(!el) return;
  const u=getUserData();
  const allLetters=(u?.letters||[]).filter(l=>getStoredLetterDef(l));
  if(!allLetters.length){
    el.innerHTML='<div class="letter-empty">学習の節目に、あなた宛ての応援レターが届きます。届いたレターはここで読み返せます。</div>';
    return;
  }
  el.innerHTML=`<div class="letter-list">${allLetters.map(l=>{
    const def=getStoredLetterDef(l);
    return `<button class="letter-item" onclick="showSupportLetter('${l.id}', false)">
      <div class="letter-item-title">${def.title}</div>
      <div class="letter-item-meta">${formatLetterDate(l.date)} ・ ${def.when}</div>
    </button>`;
  }).join('')}</div>`;
}

// ===== PREMIUM =====
function openPremium(){document.getElementById('premium-modal').classList.add('open')}
function closePremium(){document.getElementById('premium-modal').classList.remove('open')}
function mockUpgrade(){const u=getUserData();u.plan='premium';saveUser(u);closePremium();gotoPage('quiz-start')}

loadDB();
// 問題データ(exam-site-data-*.js)は defer 読み込みのため、
// DOMContentLoaded（defer スクリプト実行完了後に発火）でアプリ本体を起動する。
function __bootApp(){
// ゲストとしてまず入場
(function(){
  const guestEmail='__guest__';
  if(!db[guestEmail]){db[guestEmail]={name:'ゲスト',plan:'free',answers:{},sessions:[],streak:0};saveDB();}
  currentUser={email:guestEmail,name:'ゲスト'};
  enterApp();
  renderOrigPage();
  // URLハッシュ（例: #past）があればその画面を初期表示する。
  // ハッシュが無い通常訪問では _resolveInitialPage() が 'quiz-start' を返す。
  gotoPage(_resolveInitialPage());
})();
// Supabaseセッションがあればログイン済みユーザーに切り替え
(async function(){
  const session = _sb ? (await _sb.auth.getSession()).data.session : null;
  const hash = location.hash || '';
  if(hash.includes('type=recovery') || hash.includes('access_token=')){
    showPasswordResetForm();
  }
  if(session){
    const e=session.user.email;
    const u=normalizeUserData(db[e]||{name:e,plan:'free',answers:{},sessions:[],bookmarks:{},streak:0});
    if(!db[e]){db[e]=u;saveDB();}
    currentUser={id:session.user.id,email:e,name:u.name};
    await loadAnswersFromSupabase();
    await loadMergeUserLearningSyncFromSupabase();
    await syncUserLearningToSupabaseNow();
    enterApp();
  }
})();
}
if((document.readyState==='loading'||!window.__smDomReady)){
  document.addEventListener('DOMContentLoaded', __bootApp, {once:true});
} else {
  __bootApp();
}
// 試験日は地域等で異なるため、日数カウント表示は廃止（旧 DAILY_MSGS は削除）


// ===== 演習中の窓を後ろにずらす（tools/subsite_assets.py が追加） =====
(function(){
  var missionPending = false;
  function solving(){ return document.body.classList.contains('is-solving'); }
  function wrap(name, make){
    var orig = window[name];
    if(typeof orig !== 'function') return;
    window[name] = make(orig);
  }
  // 解いている間はバッジ獲得の窓を出さない（取っておいた分は _badgeEarnQueue に残る）
  wrap('tryOpenNextBadgeEarnPopup', function(orig){
    return function(){ if(solving()) return; return orig.apply(this, arguments); };
  });
  // 解いている間はミッション達成の窓を出さない
  wrap('showMissionPopup', function(orig){
    return function(){ if(solving()){ missionPending = true; return; } return orig.apply(this, arguments); };
  });
  function release(){
    if(solving()) return;
    if(missionPending){
      missionPending = false;
      if(!anyBadgeBlockingOverlayOpen()){ showMissionPopup(); return; }
    }
    if(_badgeEarnQueue.length){ tryOpenNextBadgeEarnPopup(); return; }
    var id = window.__smPendingLetter;
    if(!id) return;
    var badgeOv = document.getElementById('badge-share-overlay');
    if(anyBadgeBlockingOverlayOpen() || (badgeOv && badgeOv.classList.contains('open'))) return;
    window.__smPendingLetter = null;
    try{ var u = getUserData(); if(u) forceShowDailyFirstVisitLetter(u, id); }catch(e){}
  }
  var wasSolving = false;
  wrap('gotoPage', function(orig){
    return function(){
      var r = orig.apply(this, arguments);
      var now = solving();
      if(wasSolving && !now) setTimeout(release, 650);
      wasSolving = now;
      return r;
    };
  });
  // 一問一答は gotoPage を通らずに解き始めることがあるので、答えたときにも状態を拾う
  ['pickOpt','answerIchi'].forEach(function(n){
    wrap(n, function(orig){ return function(){ var r = orig.apply(this, arguments); wasSolving = wasSolving || solving(); return r; }; });
  });
})();
