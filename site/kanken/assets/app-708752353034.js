
(function(){
'use strict';

// =====================================================================
// ユーティリティ
// =====================================================================
function todayStr(){
  return localDateKey(new Date());
}
function daysSince(dateStr){
  if(!dateStr) return 999;
  const diff=new Date(todayStr()).getTime()-new Date(dateStr).getTime();
  return Math.floor(diff/(1000*60*60*24));
}
function fmtRate(n,d){
  if(!d) return '—';
  return Math.round(n/d*100)+'%';
}

// =====================================================================
// 1. スペースドリペティション (SRS)
// =====================================================================
// SM-2アルゴリズムを簡易実装
// srsData: { [qid]: { level:0-4, due:YYYY-MM-DD, lastSeen:YYYY-MM-DD } }
// level 0: 翌日, 1: 3日後, 2: 7日後, 3: 14日後, 4: 30日後
const SRS_INTERVALS = [1, 3, 7, 14, 30];
const SRS_KEY = 'kanken_exam_site_shell_srs_v1';

function getSrsData(){
  try{ return JSON.parse(localStorage.getItem(SRS_KEY)||'{}'); }catch(e){ return {}; }
}
function saveSrsData(data){
  try{ localStorage.setItem(SRS_KEY, JSON.stringify(data)); }catch(e){}
}

// 問題に正解した後、SRSレベルを更新
function srsOnCorrect(qid){
  const data=getSrsData();
  const item=data[qid]||{level:0,due:todayStr(),lastSeen:todayStr()};
  item.level=Math.min(4, (item.level||0)+1);
  item.lastSeen=todayStr();
  const interval=SRS_INTERVALS[item.level];
  const due=new Date(); due.setDate(due.getDate()+interval);
  item.due=localDateKey(due);
  data[qid]=item;
  saveSrsData(data);
}
// 不正解: レベルをリセット
function srsOnWrong(qid){
  const data=getSrsData();
  const item=data[qid]||{level:0,due:todayStr(),lastSeen:todayStr()};
  item.level=0;
  item.lastSeen=todayStr();
  const tmr=new Date(); tmr.setDate(tmr.getDate()+1);
  item.due=localDateKey(tmr);
  data[qid]=item;
  saveSrsData(data);
}
// 今日の復習キューを取得
function getSrsDueQueue(){
  const data=getSrsData();
  const today=todayStr();
  const u=typeof getUserData==='function'?getUserData():null;
  const answers=u?.answers||{};
  const allQ=typeof allPracticeQuestions==='function'?allPracticeQuestions():[];
  // 1. SRSに登録済みで今日以前のdue
  const srsQids=Object.keys(data).filter(qid=>data[qid].due<=today);
  // 2. さらに一度でも解いたことがある問題に限定
  const dueQids=srsQids.filter(qid=>answers[qid]);
  const dueQs=dueQids.map(qid=>{
    const q=allQ.find(qq=>String(qq.id)===qid);
    return q?{q,srs:data[qid]}:null;
  }).filter(Boolean);
  // levelの低い順（優先度高）でソート
  dueQs.sort((a,b)=>(a.srs.level||0)-(b.srs.level||0));
  return dueQs;
}
window.takkenGetSrsDueQueue=getSrsDueQueue;
// 解答済みのすべての問題をSRSに登録（初回）
function initSrsFromAnswers(){
  const data=getSrsData();
  const u=typeof getUserData==='function'?getUserData():null;
  if(!u) return;
  const answers=u.answers||{};
  let changed=false;
  Object.entries(answers).forEach(([qid,a])=>{
    if(!data[qid]){
      const isCorrect=(a.ans!==undefined);
      data[qid]={level:isCorrect?1:0,due:todayStr(),lastSeen:a.date?localDateKey(new Date(a.date)):todayStr()};
      changed=true;
    }
  });
  if(changed) saveSrsData(data);
}
window.takkenInitSrsFromAnswers=initSrsFromAnswers;

// SRSレベル名
const SRS_LEVEL_LABELS=['要復習','弱い','普通','強い','定着'];

function renderSrsBanner(container){
  if(!container) return;
  initSrsFromAnswers();
  const queue=getSrsDueQueue();
  if(!queue.length){ container.innerHTML=''; return; }
  container.innerHTML=`
  <div class="card srs-review-card" onclick="openSrsModal()">
    <div class="srs-review-kicker">スペースドリペティション</div>
    <h2 class="section-label" style="margin-bottom:6px"><svg class="sec-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><rect x="3.5" y="5" width="17" height="15.5" rx="1.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>復習スケジュール</h2>
    <p class="srs-review-lead">忘却曲線に基づく今日の復習</p>
    <div class="srs-review-card-foot">
      <span class="tag tag-blue">${queue.length}問</span>
      <span class="srs-review-action">一覧を見る ›</span>
    </div>
  </div>`;
}

function openSrsModal(){
  const queue=getSrsDueQueue();
  const el=document.getElementById('srs-queue-list');
  const overlay=document.getElementById('srs-modal-overlay');
  if(!el||!overlay) return;
  const FIELD_NAMES=Object.fromEntries(FIELDS.map(f => [f.id, f.name]));
  if(!queue.length){
    el.innerHTML='<div style="text-align:center;padding:20px 0;color:var(--text3);font-size:13px">今日の復習はすべて完了しています。</div>';
    const btn=document.getElementById('srs-start-btn');
    if(btn) btn.style.display='none';
  } else {
    const btn=document.getElementById('srs-start-btn');
    if(btn) btn.style.display='';
    el.innerHTML=queue.slice(0,15).map(({q,srs})=>`
    <div class="srs-queue-card" onclick="closeSrsModal();reviewQ(${q.id})">
      <div class="srs-queue-card-body">
        <div class="srs-queue-q">${q.text.slice(0,60)}${q.text.length>60?'…':''}</div>
        <div class="srs-queue-meta">
          <span class="srs-level-chip srs-level-${srs.level||0}">${SRS_LEVEL_LABELS[srs.level||0]}</span>
          <span class="srs-due-chip">${FIELD_NAMES[q.field]||q.field}</span>
          ${srs.lastSeen?`<span class="srs-due-chip">最終：${srs.lastSeen}</span>`:''}
        </div>
      </div>
      <div class="srs-queue-arrow">›</div>
    </div>`).join('');
    if(queue.length>15) el.innerHTML+=`<div style="text-align:center;font-size:12px;color:var(--text3);padding:8px 0">他 ${queue.length-15}問</div>`;
  }
  overlay.style.display='flex';
}
window.openSrsModal=openSrsModal;

function closeSrsModal(){
  const overlay=document.getElementById('srs-modal-overlay');
  if(overlay) overlay.style.display='none';
}
window.closeSrsModal=closeSrsModal;

function startSrsQuiz(){
  const queue=getSrsDueQueue();
  if(!queue.length) return;
  closeSrsModal();
  // 既存のquizStateを使って問題を開始
  if(typeof quizState==='undefined') return;
  quizState.queue=queue.map(({q})=>q).slice(0,20);
  quizState.idx=0;
  quizState.sessionResults=[]; quizState.scoreReplayMode=false;
  quizState.fromReview=true;
  quizState.mode='srs';
  if(typeof gotoPage==='function') gotoPage('quiz');
  if(typeof renderQ==='function') renderQ();
}
window.startSrsQuiz=startSrsQuiz;

// 既存の recordAnswer にフックしてSRSを更新
// quizの採点完了時に呼ばれる recordResult / showScore の直後に処理を差し込む
const _origShowScore=typeof window.showScore==='function'?window.showScore:null;
// answerQ / recordAnswer をラップ
function patchSrsHook(){
  // quizState.sessionResults に記録された後でSRS更新
  const origAdvance=window.advanceQ;
  if(origAdvance){
    window.advanceQ=function(){
      _flushSrsPatch();
      origAdvance.apply(this,arguments);
    };
  }
  function _flushSrsPatch(){
    if(typeof quizState==='undefined') return;
    const res=quizState.sessionResults;
    if(!res||!res.length) return;
    const last=res[res.length-1];
    if(!last||!last.q) return;
    const qid=String(last.q.id);
    if(last.correct) srsOnCorrect(qid);
    else srsOnWrong(qid);
  }
  // showScore完了時にも最終問題を処理
  const origShowScore=window.showScore;
  if(origShowScore){
    window.showScore=function(){
      if(typeof quizState!=='undefined'&&quizState.sessionResults){
        quizState.sessionResults.forEach(r=>{
          if(!r||!r.q) return;
          const qid=String(r.q.id);
          if(r.correct) srsOnCorrect(qid);
          else srsOnWrong(qid);
        });
      }
      return origShowScore.apply(this,arguments);
    };
  }
}
// DOM読み込み後にパッチ適用
setTimeout(patchSrsHook,200);

// =====================================================================
// 2. 分野別レーダーチャート
// =====================================================================
function computeFieldStats(){
  const u=typeof getUserData==='function'?getUserData():null;
  const answers=u?.answers||{};
  const allQ=typeof allPracticeQuestions==='function'?allPracticeQuestions():[];
  const fields=getFieldIds();
  const FIELD_NAMES=Object.fromEntries(FIELDS.map(f => [f.id, f.name]));
  return fields.map(f=>{
    const fqs=allQ.filter(q=>q.field===f&&answers[q.id]);
    const correct=fqs.filter(q=>answers[q.id]?.ans===q.ans).length;
    const rate=fqs.length?Math.round(correct/fqs.length*100):0;
    return{field:f,name:FIELD_NAMES[f],total:fqs.length,correct,rate};
  });
}

function renderRadarChart(containerId){
  const el=document.getElementById(containerId);
  if(!el) return;
  const stats=computeFieldStats();
  const pad=42;
  const size=292;
  const cx=size/2, cy=size/2, r=108;
  const fields=stats;
  const n=fields.length;
  const angles=fields.map((_,i)=>-Math.PI/2+(2*Math.PI/n)*i);
  function pt(angle,radius){
    return[cx+Math.cos(angle)*radius, cy+Math.sin(angle)*radius];
  }
  // グリッド
  let gridSVG='';
  [20,40,60,80,100].forEach(pct=>{
    const pts=angles.map(a=>pt(a,r*pct/100));
    gridSVG+=`<polygon points="${pts.map(p=>p.join(',')).join(' ')}" fill="none" stroke="var(--border2)" stroke-width="${pct===100?1.5:0.8}" stroke-dasharray="${pct<100?'4,3':''}"/>`;
  });
  // 軸線
  let axesSVG=angles.map(a=>{
    const[x,y]=pt(a,r);
    return`<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="var(--border2)" stroke-width="1"/>`;
  }).join('');
  // データポリゴン
  const dataPts=fields.map((f,i)=>pt(angles[i],r*f.rate/100));
  const dataSVG=`<polygon points="${dataPts.map(p=>p.join(',')).join(' ')}" fill="rgba(51,51,51,.12)" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round"/>
    ${dataPts.map(([x,y])=>`<circle cx="${x}" cy="${y}" r="4" fill="var(--ink)"/>`).join('')}`;
  // ラベル
  const LABEL_OFFSET=22;
  const labelsSVG=fields.map((f,i)=>{
    const[x,y]=pt(angles[i],r+LABEL_OFFSET);
    const anchor=x<cx-4?'end':x>cx+4?'start':'middle';
    return`<text x="${x}" y="${y}" text-anchor="${anchor}" class="radar-axis-label" dominant-baseline="middle">${f.name}<tspan x="${x}" dy="13" font-weight="700" fill="var(--text)">${f.total?f.rate+'%':'未解答'}</tspan></text>`;
  }).join('');
  // 目盛りラベル
  const scaleSVG=[20,40,60,80,100].map(pct=>{
    const[x,y]=pt(-Math.PI/2,r*pct/100);
    return`<text x="${x+4}" y="${y}" font-size="9" fill="var(--text3)" dominant-baseline="middle">${pct}%</text>`;
  }).join('');

  el.innerHTML=`
  <div class="radar-wrap">
    <svg class="radar-svg" width="${size+pad*2}" height="${size+pad*2}" viewBox="-${pad} -${pad} ${size+pad*2} ${size+pad*2}">
      ${gridSVG}${axesSVG}${dataSVG}${labelsSVG}${scaleSVG}
    </svg>
  </div>`;
}
window.renderRadarChart=renderRadarChart;

// =====================================================================
// 3. 弱点自動特定・優先出題
// =====================================================================
function getWeakAnalysis(){
  const u=typeof getUserData==='function'?getUserData():null;
  const answers=u?.answers||{};
  const allQ=typeof allPracticeQuestions==='function'?allPracticeQuestions():[];
  const FIELD_NAMES=Object.fromEntries(FIELDS.map(f => [f.id, f.name]));

  // ── 分野別の正答率 ──
  const fieldStats={};
  getFieldIds().forEach(f=>{
    const fqs=allQ.filter(q=>q.field===f&&answers[q.id]);
    const correct=fqs.filter(q=>answers[q.id]?.ans===q.ans).length;
    fieldStats[f]={total:fqs.length,correct,rate:fqs.length?Math.round(correct/fqs.length*100):null,name:FIELD_NAMES[f]};
  });

  // ── 弱点分野（正答率70%未満・5問以上解答済み） ──
  const weakFields=Object.entries(fieldStats)
    .filter(([,s])=>s.total>=5&&s.rate!==null&&s.rate<70)
    .sort(([,a],[,b])=>a.rate-b.rate)
    .map(([f])=>f);

  // ── 不正解問題・SRS定着不足問題のQIDセット ──
  const wrongQids=new Set(
    allQ.filter(q=>answers[q.id]&&answers[q.id].ans!==q.ans).map(q=>String(q.id))
  );
  const srsData=getSrsData();
  const srsWeakQids=new Set(
    Object.entries(srsData).filter(([,s])=>(s.level||0)<=1).map(([qid])=>qid)
  );

  // ── 不正解問題が属する「単元(unit)・分野(field)」を収集 ──
  // unit は過去問形式にはなく、実践演習にある。fieldは共通。
  const weakUnits=new Set();
  const weakFieldsFromWrong=new Set();
  allQ.filter(q=>wrongQids.has(String(q.id))).forEach(q=>{
    if(q.unit) weakUnits.add(q.unit);
    weakFieldsFromWrong.add(q.field);
  });
  // SRS定着不足問題の単元・分野も追加
  allQ.filter(q=>srsWeakQids.has(String(q.id))&&answers[q.id]).forEach(q=>{
    if(q.unit) weakUnits.add(q.unit);
    weakFieldsFromWrong.add(q.field);
  });

  // ── スコア計算（解答済み問題） ──
  function getWeakScore(q){
    const qid=String(q.id);
    let score=0;
    if(wrongQids.has(qid)) score+=100;       // 不正解
    if(srsWeakQids.has(qid)) score+=50;      // SRS定着不足
    if(weakFields.includes(q.field)) score+=30; // 弱点分野
    const srsLevel=srsData[qid]?.level||0;
    score+=(4-srsLevel)*10;                  // SRSレベルが低いほど優先
    return score;
  }

  // ── 関連未解答問題のスコア計算 ──
  // 不正解問題と同じ単元 or 同じ弱点分野の未解答問題を補完候補に
  function getRelatedScore(q){
    let score=0;
    if(q.unit&&weakUnits.has(q.unit)) score+=60;       // 同単元（最優先）
    else if(weakFieldsFromWrong.has(q.field)) score+=30; // 同分野
    if(weakFields.includes(q.field)) score+=20;          // 弱点分野
    return score;
  }

  // ── 解答済み弱点問題（優先度1位） ──
  const answeredWeak=allQ
    .filter(q=>answers[q.id])
    .map(q=>({q,score:getWeakScore(q),type:'answered'}))
    .filter(({score})=>score>0)
    .sort((a,b)=>b.score-a.score);

  // ── 関連未解答問題（優先度2位・補完用） ──
  const unansweredRelated=allQ
    .filter(q=>!answers[q.id])
    .map(q=>({q,score:getRelatedScore(q),type:'related'}))
    .filter(({score})=>score>0)
    .sort((a,b)=>b.score-a.score);

  // ── 最大20問を構成：解答済み弱点を先に、足りなければ関連未解答で補完 ──
  const POOL_MAX=20;
  const combined=[...answeredWeak,...unansweredRelated].slice(0,POOL_MAX);
  const weakPool=combined.map(({q})=>q);

  return{
    fieldStats,
    weakFields,
    weakPool,
    answeredWeakCount:answeredWeak.length,
    relatedCount:Math.max(0,combined.length-answeredWeak.length),
    weakUnits
  };
}

// 弱点集中対策の利用計測（GA4）。weak_card_view / weak_open / weak_start / weak_complete
function trackWeak(name, params){
  try{ if(typeof window.gtag==='function') window.gtag('event',name,params||{}); }catch(_e){}
}
let _weakCardViewAt=0;
function trackWeakCardView(unlocked, answered){
  // トップ表示時に同じカードが続けて作り直されるため、1.5秒以内の重複は数えない
  const now=Date.now();
  if(now-_weakCardViewAt<1500) return;
  _weakCardViewAt=now;
  trackWeak('weak_card_view',{weak_state:unlocked?'unlocked':'locked',answered_total:answered});
}

function openWeakMode(){
  const overlay=document.getElementById('weak-mode-overlay');
  if(!overlay) return;
  const {fieldStats,weakFields,weakPool,answeredWeakCount,relatedCount}=getWeakAnalysis();
  const el=document.getElementById('weak-mode-analysis');
  if(!el) return;
  const FIELD_NAMES=Object.fromEntries(FIELDS.map(f => [f.id, f.name]));
  // 分野別バー
  let barsHTML=Object.entries(fieldStats).map(([f,s])=>{
    const rate=s.rate!==null?s.rate:0;
    const barColor=rate>=80?'var(--green)':rate>=60?'var(--text2)':'var(--red)';
    return`<div class="weak-bar-row">
      <div class="weak-bar-label">${s.name}</div>
      <div class="weak-bar-track"><div class="weak-bar-fill" style="width:${s.total?rate:0}%;background:${barColor}"></div></div>
      <div class="weak-bar-val" style="color:${barColor}">${s.total?(rate+'%'):'—'}</div>
    </div>`;
  }).join('');
  // 弱点チップ
  let weakChipsHTML='';
  if(weakFields.length){
    weakChipsHTML=`<div class="weak-field-row">${weakFields.map(f=>`<span class="weak-field-chip bad">${FIELD_NAMES[f]}</span>`).join('')}${Object.keys(FIELD_NAMES).filter(f=>!weakFields.includes(f)&&fieldStats[f]?.total>=5).map(f=>`<span class="weak-field-chip">${FIELD_NAMES[f]}</span>`).join('')}</div>`;
  }
  // 出題内訳
  const totalCount=weakPool.length;
  const breakdown=totalCount
    ?`<div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">
        <span style="font-size:12px;background:#fee2e2;color:#b91c1c;border-radius:4px;padding:2px 8px;font-weight:600">不正解・定着不足 ${Math.min(answeredWeakCount,20)}問</span>
        ${relatedCount>0?`<span style="font-size:12px;background:#e0f2fe;color:#0369a1;border-radius:4px;padding:2px 8px;font-weight:600">関連未解答 ${relatedCount}問</span>`:''}
      </div>`
    :'';
  trackWeak('weak_open',{weak_pool:totalCount,weak_fields:weakFields.length});
  el.innerHTML=`
  <div style="margin-bottom:14px">${barsHTML}</div>
  ${weakChipsHTML}
  <div style="font-size:13px;color:var(--text2);margin-top:10px;padding:10px;background:var(--bg3);border-radius:var(--r);line-height:1.65">
    出題候補 <strong style="color:var(--text)">${totalCount}問</strong>（最大20問を出題）${breakdown}
    <div style="font-size:11px;color:var(--text3);margin-top:6px;line-height:1.7">不正解・定着が弱い問題を優先し、同じ単元・分野の未解答問題で補完します。</div>
  </div>`;
  overlay.style.display='flex';
}
window.openWeakMode=openWeakMode;

function closeWeakMode(){
  const overlay=document.getElementById('weak-mode-overlay');
  if(overlay) overlay.style.display='none';
}
window.closeWeakMode=closeWeakMode;

function startWeakModeQuiz(){
  const {weakPool}=getWeakAnalysis();
  if(!weakPool.length){
    if(typeof showToast==='function') showToast('弱点問題が見つかりませんでした','default',2000);
    closeWeakMode();
    return;
  }
  closeWeakMode();
  if(typeof quizState==='undefined') return;
  quizState.queue=weakPool.slice(0,20);
  quizState.idx=0;
  quizState.sessionResults=[]; quizState.scoreReplayMode=false;
  quizState.fromReview=false;
  quizState.mode='weak';
  trackWeak('weak_start',{question_count:quizState.queue.length,weak_pool:weakPool.length});
  if(typeof gotoPage==='function') gotoPage('quiz');
  if(typeof renderQ==='function') renderQ();
}
window.startWeakModeQuiz=startWeakModeQuiz;

// =====================================================================
// ダッシュボードの拡張（レーダーチャート）
// =====================================================================
function injectDashEnhancements(){
  // 理解度レーダー・学習日記（カレンダー）は #page-dash 内の .dash-radar-cal-row に静的配置
}

// quiz-startページに弱点モード・SRSバナーを追加
const WEAK_UNLOCK_COUNT=100; // 解放条件：100問解答

function getWeakUnlocked(){
  const u=typeof getUserData==='function'?getUserData():null;
  const total=Object.keys(u?.answers||{}).length;
  return total>=WEAK_UNLOCK_COUNT;
}

function injectQuizStartEnhancements(){
  if(typeof window.updateQuizStartModeStats==='function') window.updateQuizStartModeStats();
  const startEl=document.getElementById('page-quiz-start');
  if(!startEl||startEl.querySelector('#weak-mode-inject')) return;
  const modeList=startEl.querySelector('.mode-list-v2');
  if(!modeList) return;

  const unlocked=getWeakUnlocked();
  const u=typeof getUserData==='function'?getUserData():null;
  const total=Object.keys(u?.answers||{}).length;
  const remaining=Math.max(0,WEAK_UNLOCK_COUNT-total);
  trackWeakCardView(unlocked,total);
  const mtCard=document.getElementById('mode-mocktest-card');
  // exam-prep: 非表示の入口を除いて番号を詰める
  const _weakN=[...modeList.querySelectorAll('.mode-card-v2')].filter(c=>c.style.display!=='none'&&!c.hidden).length+1;
  const weakNum=(_weakN<10?'0':'')+_weakN;

  // 弱点モードカード（ロック状態 or 解放状態）
  const weakCard=document.createElement('div');
  weakCard.id='weak-mode-inject';
  if(unlocked){
    weakCard.innerHTML=`
    <div class="mode-card-v2" onclick="openWeakMode()">
      <div class="mode-num-v2">${weakNum}</div>
      <div class="mode-body-v2">
        <div class="mode-purpose-v2">苦手な問題を集中的に克服したい</div>
        <div class="mode-title-v2">弱点集中対策</div>
      </div>
      <div class="mode-arrow-v2">›</div>
    </div>`;
  } else {
    weakCard.innerHTML=`
    <div class="mode-card-v2" style="opacity:.55;cursor:not-allowed;pointer-events:none;position:relative">
      <div class="mode-num-v2" style="color:var(--text3)">${weakNum}</div>
      <div class="mode-body-v2">
        <div class="mode-purpose-v2" style="display:flex;align-items:center;gap:5px">
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="7" width="10" height="8" rx="2"/><path d="M5 7V5a3 3 0 016 0v2"/></svg>
          あと${remaining}問解くと解放されます
        </div>
        <div class="mode-title-v2">弱点集中対策</div>
      </div>
      <div class="mode-arrow-v2" style="color:var(--text3);display:flex;align-items:center;justify-content:center" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg></div>
    </div>`;
  }
  modeList.appendChild(weakCard);
  // 有料模試はトップ上部（#top-affiliate-banner-wrap）に案DのテキストCTAとして表示する
}

function getPaidMockExamConfig(){
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.paidMockExam)||{};
  return {
    scoreLead: String(cfg.scoreLead||'本番形式の有料の模擬問題').trim(),
    topLead: String(cfg.topLead||'本番形式で力試し。有料の模擬問題（note）').trim(),
    footnote: String(cfg.footnote||'').trim(),
    purchaseNote: String(cfg.purchaseNote||'').trim(),
    bannerImage: String(cfg.bannerImage||'').trim(),
    bannerAlt: String(cfg.bannerAlt||'').trim(),
    items: getPaidMockExamItems(),
  };
}

// 模試を配列として正規化して返す（url が空の項目は表示しない）
function getPaidMockExamItems(){
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.paidMockExam)||{};
  let raw=[];
  if(Array.isArray(cfg.items)&&cfg.items.length){
    raw=cfg.items;
  }else if(cfg.url){
    // 後方互換：単体設定を1件の配列として扱う
    raw=[{title:cfg.modeTitle,meta:cfg.scoreMeta,priceLabel:cfg.priceLabel,url:cfg.url}];
  }
  return raw.map(function(it){
    it=it||{};
    return {
      title: String(it.title||'有料の模擬問題').trim(),
      meta: String(it.meta||'PDF・3回分').trim(),
      priceLabel: String(it.priceLabel||'¥590').trim(),
      badge: String(it.badge||'').trim(),
      url: String(it.url||'').trim(),
    };
  }).filter(function(it){ return it.url; });
}

// 分野別問題集（note）。模試と同じストリップUIで、トップ/採点結果に並べて表示する。
function getPaidFieldQuizConfig(){
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.paidFieldQuiz)||{};
  return {
    scoreLead: String(cfg.scoreLead||'分野別問題集').trim(),
    topLead: String(cfg.topLead||'分野別に総点検。有料の分野別問題集（note）').trim(),
    footnote: String(cfg.footnote||'').trim(),
    purchaseNote: String(cfg.purchaseNote||'').trim(),
    items: getPaidFieldQuizItems(),
  };
}
function getPaidFieldQuizItems(){
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.paidFieldQuiz)||{};
  const raw=Array.isArray(cfg.items)?cfg.items:[];
  return raw.map(function(it){
    it=it||{};
    return {
      title: String(it.title||'分野別問題集').trim(),
      meta: String(it.meta||'PDF・分野別').trim(),
      priceLabel: String(it.priceLabel||'¥790').trim(),
      badge: String(it.badge||'').trim(),
      url: String(it.url||'').trim(),
    };
  }).filter(function(it){ return it.url; });
}

// セット商品（有料の模擬問題＋分野別問題集）。url が空なら null（表示しない）。
function getPaidBundleConfig(){
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.paidBundle)||null;
  if(!cfg) return null;
  const url=String(cfg.url||'').trim();
  const title=String(cfg.title||'').trim();
  if(!url||!title) return null;
  return {
    url, title,
    scoreLead: String(cfg.scoreLead||'有料の模擬問題＋分野別問題集のセット').trim(),
    meta: String(cfg.meta||'').trim(),
    priceLabel: String(cfg.priceLabel||'').trim(),
    regularPriceLabel: String(cfg.regularPriceLabel||'').trim(),
    badge: String(cfg.badge||'セット割').trim(),
  };
}
function paidBundleSavingYen(b){
  const reg=parseInt(String(b.regularPriceLabel||'').replace(/[^0-9]/g,''),10);
  const price=parseInt(String(b.priceLabel||'').replace(/[^0-9]/g,''),10);
  return (reg&&price&&reg>price)?reg-price:0;
}
function paidBundleStripHtml(b, opts){
  opts=opts||{};
  const save=paidBundleSavingYen(b);
  const label=`${b.title}（有料・note・${b.priceLabel}）`;
  const priceHtml=(b.priceLabel?`<span class="paid-bundle-price">${escapeHTML(b.priceLabel)}</span>`:'')
    +(b.regularPriceLabel?`<s class="paid-bundle-regular">単品合計${escapeHTML(b.regularPriceLabel)}</s>`:'')
    +(save?`<span class="paid-bundle-save">¥${save.toLocaleString('ja-JP')}お得</span>`:'');
  const badge=b.badge?`<span class="score-paid-mock-strip-badge">${escapeHTML(b.badge)}</span>`:'';
  const onclick=opts.onclick?` onclick="${opts.onclick}"`:'';
  return `<a class="score-paid-mock-strip paid-bundle-strip" href="${escapeAttr(b.url)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeAttr(label)}"${onclick}>`
    +`<span class="score-paid-mock-strip-tag">有料</span>`
    +`<span class="score-paid-mock-strip-body">`
    +`<span class="score-paid-mock-strip-title">${escapeHTML(b.title)}${badge}</span>`
    +`<span class="score-paid-mock-strip-meta">${b.meta?escapeHTML(b.meta)+' · ':''}${priceHtml}</span>`
    +`</span>`
    +`<span class="score-paid-mock-strip-cta">詳細 ↗</span>`
    +`</a>`;
}

// 案D：有料模試を1件のテキストCTA（ストリップ）として描画
// opts.onclick を渡すとクリック計測用の onclick 属性を付与する
function paidMockStripHtml(it, opts){
  opts=opts||{};
  const label=`${it.title}（有料・note・${it.priceLabel}）`;
  // 価格アンカリング：1回あたりの単価を併記（例「¥980（1回あたり約327円）」）
  const price=parseInt(String(it.priceLabel).replace(/[^0-9]/g,''),10);
  const roundsM=String(it.meta).match(/([0-9]+)\s*回/);
  const rounds=roundsM?parseInt(roundsM[1],10):0;
  const priceText=(price&&rounds>0)?`${it.priceLabel}（1回あたり約${Math.round(price/rounds)}円）`:it.priceLabel;
  const meta=[it.meta,priceText].filter(Boolean).join(' · ');
  const badge=it.badge?`<span class="score-paid-mock-strip-badge">${escapeHTML(it.badge)}</span>`:'';
  const onclick=opts.onclick?` onclick="${opts.onclick}"`:'';
  return `<a class="score-paid-mock-strip" href="${escapeAttr(it.url)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeAttr(label)}"${onclick}>`
    +`<span class="score-paid-mock-strip-tag">有料</span>`
    +`<span class="score-paid-mock-strip-body">`
    +`<span class="score-paid-mock-strip-title">${escapeHTML(it.title)}${badge}</span>`
    +`<span class="score-paid-mock-strip-meta">${escapeHTML(meta)}</span>`
    +`</span>`
    +`<span class="score-paid-mock-strip-cta">詳細 ↗</span>`
    +`</a>`;
}

// 複数の模試ストリップを縦に並べる
function paidMockStripListHtml(items, opts){
  if(!items||!items.length) return '';
  return `<div class="score-paid-mock-list">${items.map(function(it){return paidMockStripHtml(it,opts);}).join('')}</div>`;
}

// ===== バナー A/B テスト（画像版 vs テキストCTA版） =====
// 訪問者を image / text に 50/50 で振り分け、localStorage で固定する。
function getPromoVariant(){
  try{
    let v=localStorage.getItem('kanken_promoABVariant');
    if(v!=='image'&&v!=='text'){
      v=Math.random()<0.5?'image':'text';
      localStorage.setItem('kanken_promoABVariant',v);
    }
    return v;
  }catch(_e){
    // ストレージ不可（プライベートモード等）でも約50/50を維持
    return Math.random()<0.5?'image':'text';
  }
}
// GA4 計測イベント（promo_impression / promo_click）
function trackPromo(action, slot, variant){
  try{
    if(typeof window.gtag==='function'){
      window.gtag('event','promo_'+action,{
        promo_slot:slot,
        promo_variant:variant,
        promo_experiment:'banner_image_vs_text'
      });
    }
  }catch(_e){}
}
window.trackPromoClick=function(slot,variant){ trackPromo('click',slot,variant); };

function renderTopAffiliateBanner(){
  renderTopPromoBanners();
}

function renderTopPromoBanners(){
  const wrap=document.getElementById('top-affiliate-banner-wrap');
  if(!wrap) return;
  const variant=getPromoVariant();
  const parts=[];
  const shown=[]; // [slot, 実際に表示した版] の記録（インプレッション計測用）

  // セット商品（slot: bundle）。url があるときだけ先頭に出す。
  const bundle=getPaidBundleConfig();
  if(bundle){
    parts.push(`<div class="top-paid-mock">${paidBundleStripHtml(bundle,{onclick:"trackPromoClick('bundle','text')"})}</div>`);
    shown.push(['bundle','text']);
  }

  // 有料模試（slot: mock）
  const paid=getPaidMockExamConfig();
  if(paid.items.length){
    if(variant==='image' && paid.bannerImage){
      const alt=paid.bannerAlt||`${paid.items[0].title}（有料・note）`;
      parts.push(
        `<a class="paid-mock-banner" href="${escapeAttr(paid.items[0].url)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeAttr(alt)}" onclick="trackPromoClick('mock','image')">`
        +`<img src="${escapeAttr(paid.bannerImage)}" alt="${escapeAttr(alt)}" width="1672" height="941" loading="eager" decoding="async">`
        +`</a>`
      );
      shown.push(['mock','image']);
    }else{
      // リード文（topLead）はトップでは非表示。ストリップのみ表示する。
      const note=paid.purchaseNote?`<p class="paid-mock-note">${escapeHTML(paid.purchaseNote)}</p>`:'';
      parts.push(`<div class="top-paid-mock">${paidMockStripListHtml(paid.items,{onclick:"trackPromoClick('mock','text')"})}${note}</div>`);
      shown.push(['mock','text']);
    }
  }

  // 分野別問題集（slot: field）。画像バナーは持たないので常にテキストストリップで表示する。
  const field=getPaidFieldQuizConfig();
  if(field.items.length){
    // リード文（topLead）はトップでは非表示。ストリップのみ表示する。
    const fnote=field.purchaseNote?`<p class="paid-mock-note">${escapeHTML(field.purchaseNote)}</p>`:'';
    parts.push(`<div class="top-paid-mock">${paidMockStripListHtml(field.items,{onclick:"trackPromoClick('field','text')"})}${fnote}</div>`);
    shown.push(['field','text']);
  }

  // スタディング等の講座（slot: studying）
  const cfg=(window.SITE_CONFIG&&window.SITE_CONFIG.topAffiliateBanner)||{};
  const url=String(cfg.url||'').trim();
  const title=String(cfg.title||'').trim();
  const image=String(cfg.image||'').trim();
  if(url && (title || image)){
    const alt=String(cfg.imageAlt||title||'おすすめ講座').trim();
    const pixel=String(cfg.pixel||'').trim();
    const pixelHtml=pixel
      ? `<img class="top-affiliate-banner-pixel" src="${escapeAttr(pixel)}" width="1" height="1" alt="" loading="eager" decoding="async">`
      : '';
    const useImage=(variant==='image' && image);
    if(!useImage && title){
      const meta=String(cfg.meta||'').trim();
      const tag=String(cfg.tag||'').trim();
      const ctaLabel=String(cfg.ctaLabel||'くわしく見る').trim();
      parts.push(
        `<a class="top-affiliate-cta" href="${escapeAttr(url)}" target="_blank" rel="nofollow sponsored noopener noreferrer" aria-label="${escapeAttr(alt)}" onclick="trackPromoClick('studying','text')">`
        +(tag?`<span class="top-affiliate-cta-tag">${escapeHTML(tag)}</span>`:'')
        +`<span class="top-affiliate-cta-body">`
        +`<span class="top-affiliate-cta-title">${escapeHTML(title)}</span>`
        +(meta?`<span class="top-affiliate-cta-meta">${escapeHTML(meta)}</span>`:'')
        +`</span>`
        +`<span class="top-affiliate-cta-link">${escapeHTML(ctaLabel)} ↗</span>`
        +`</a>${pixelHtml}`
      );
      shown.push(['studying','text']);
    }else{
      parts.push(
        `<a class="top-affiliate-banner" href="${escapeAttr(url)}" target="_blank" rel="nofollow sponsored noopener noreferrer" aria-label="${escapeAttr(alt)}" onclick="trackPromoClick('studying','image')">`
        +`<img src="${escapeAttr(image)}" alt="${escapeAttr(alt)}" width="1672" height="941" loading="eager" decoding="async">`
        +`</a>${pixelHtml}`
      );
      shown.push(['studying','image']);
    }
  }

  if(!parts.length){
    wrap.hidden=true;
    wrap.className='top-promo-banners';
    wrap.innerHTML='';
    return;
  }
  wrap.hidden=false;
  // 画像版は従来の2カラム、テキスト版は縦積み1カラム
  if(variant==='image'){
    wrap.className='top-promo-banners'+(parts.length===1?' top-promo-banners--single':'');
  }else{
    wrap.className='top-promo-banners top-promo-banners--single';
  }
  wrap.innerHTML=parts.join('');

  // インプレッション計測（表示したスロットごとに1回）
  for(let i=0;i<shown.length;i++){
    trackPromo('impression', shown[i][0], shown[i][1]);
  }
}

// 得点連動CTA：採点結果の正答率に応じて誘導文を出し分ける
function scorePaidMockLeadHtml(m, variant, pct){
  const lead=`<strong>${escapeHTML(m.scoreLead)}</strong>`;
  if(typeof pct==='number' && isFinite(pct)){
    if(pct>=80) return `正答率${pct}%、good！ ${lead}で仕上がりを確かめませんか？`;
    if(pct<50)  return `あと一歩。${lead}で弱点をつぶして底上げしませんか？`;
  }
  if(variant==='ichi'){
    return `一問一答の次は、${lead}で力試ししませんか？`;
  }
  return `実践演習の次は、${lead}で本番と同じ120問の時間配分を確かめませんか？`;
}

function renderScorePaidMockPromo(opts){
  opts=opts||{};
  const wrapId=opts.wrapId||'score-paid-mock-wrap';
  const wrap=document.getElementById(wrapId);
  if(!wrap) return;
  const m=getPaidMockExamConfig();
  const field=getPaidFieldQuizConfig();
  const bundle=getPaidBundleConfig();
  // 計測用の版（通常のセット演習 or 一問一答）
  const sv=(opts.variant==='ichi')?'ichi':'set';
  const shown=[];
  if(!m.items.length && !field.items.length && !bundle){
    wrap.hidden=true;
    wrap.innerHTML='';
    return;
  }
  const pct=(typeof opts.scorePct==='number')?opts.scorePct
    :(typeof window.__lastQuizPct==='number'?window.__lastQuizPct:null);
  let html='';
  // 有料の模擬問題（得点連動の誘導文つき）
  if(m.items.length){
    const leadHtml=opts.leadHtml!=null?opts.leadHtml:scorePaidMockLeadHtml(m,opts.variant,pct);
    const note=m.purchaseNote?`<p class="paid-mock-note">${escapeHTML(m.purchaseNote)}</p>`:'';
    html+=`
    <p class="score-paid-mock-lead">${leadHtml}</p>
    ${paidMockStripListHtml(m.items,{onclick:"trackPromoClick('score_mock','"+sv+"')"})}
    ${note}`;
    shown.push('score_mock');
  }
  // セット商品（有料の模擬問題の直後）
  if(bundle){
    const save=paidBundleSavingYen(bundle);
    const blead=`まとめて揃えるなら、<strong>${escapeHTML(bundle.scoreLead)}</strong>${save?`が単品合計より¥${save.toLocaleString('ja-JP')}お得です。`:'もあります。'}`;
    html+=`
    <p class="score-paid-mock-lead score-paid-field-lead">${blead}</p>
    <div class="score-paid-mock-list">${paidBundleStripHtml(bundle,{onclick:"trackPromoClick('score_bundle','"+sv+"')"})}</div>`;
    shown.push('score_bundle');
  }
  // 分野別問題集
  if(field.items.length){
    const flead=`<strong>${escapeHTML(field.scoreLead)}</strong>で弱点分野をまとめて補強しませんか？`;
    const fnote=field.purchaseNote?`<p class="paid-mock-note">${escapeHTML(field.purchaseNote)}</p>`:'';
    html+=`
    <p class="score-paid-mock-lead score-paid-field-lead">${flead}</p>
    ${paidMockStripListHtml(field.items,{onclick:"trackPromoClick('score_field','"+sv+"')"})}
    ${fnote}`;
    shown.push('score_field');
  }
  wrap.hidden=false;
  wrap.innerHTML=html;
  for(let i=0;i<shown.length;i++) trackPromo('impression', shown[i], sv);
}
window.renderScorePaidMockPromo=renderScorePaidMockPromo;
// 本番形式テスト（後段の独立スクリプト）から使う
window.__paidPromo={getPaidMockExamConfig,getPaidFieldQuizConfig,getPaidBundleConfig,paidMockStripListHtml,paidBundleStripHtml,trackPromo};

// 復習ページ：旧レイアウトで #review-list の外にあった SRS ノードを除去
function injectReviewEnhancements(){
  const list=document.getElementById('review-list');
  if(!list) return;
  const prev=list.previousElementSibling;
  if(prev && prev.id==='srs-review-wrap') prev.remove();
}

// =====================================================================
// 既存の renderDash / gotoPage にフック
// =====================================================================
const _origRenderDash=window.renderDash;
window.renderDash=function(){
  if(_origRenderDash) _origRenderDash.apply(this,arguments);
  // 少し遅らせてDOM生成後に実行（レーダーは renderDashPeriodStats 内で描画済み）
  setTimeout(()=>{
    injectDashEnhancements();
  },50);
};

const _origRenderDashLevel=window.renderDashLevel;
window.renderDashLevel=function(){
  if(_origRenderDashLevel) _origRenderDashLevel.apply(this,arguments);
};

const _origGotoPage=window.gotoPage;
window.gotoPage=function(id){
  if(_origGotoPage) _origGotoPage.apply(this,arguments);
  setTimeout(()=>{
    if(id==='quiz-start'){
      if(typeof window.updateQuizStartModeStats==='function') window.updateQuizStartModeStats();
      // 弱点カードが既にある場合は解放状態が変わっていれば再描画
      const existingWeak=document.getElementById('weak-mode-inject');
      if(existingWeak) existingWeak.remove();
      injectQuizStartEnhancements();
    }
    if(id==='review'){
      injectReviewEnhancements();
    }
    if(id==='dash'){
      injectDashEnhancements();
      if(typeof window.renderRadarChart==='function'){
        window.renderRadarChart('radar-chart-container');
      }
    }
  },80);
};

// showScore後にquiz-startへ戻ったとき弱点カードを更新するため
// 既存showScoreにフック（30問達成直後の再描画）
const _origShowScore2=window.showScore;
window.showScore=function(){
  try{
    if(typeof quizState!=='undefined' && quizState.mode==='weak' && !quizState.fromReview){
      const res=quizState.sessionResults||[];
      const correct=res.filter(r=>r.correct).length;
      trackWeak('weak_complete',{
        answered:res.length,
        question_count:(quizState.queue||[]).length,
        correct,
        pct:res.length?Math.round(correct/res.length*100):0,
        finished:res.length>=(quizState.queue||[]).length?1:0
      });
    }
  }catch(_e){}
  if(_origShowScore2) _origShowScore2.apply(this,arguments);
  renderScorePaidMockPromo();
};

// =====================================================================
// 初期化
// =====================================================================
function init(){
  injectDashEnhancements();
  injectQuizStartEnhancements();
  injectReviewEnhancements();
  renderTopAffiliateBanner();
  const activePage=document.querySelector('.page.active');
  if(activePage){
    const id=activePage.id.replace('page-','');
    if(id==='dash'){
      setTimeout(()=>{
        injectDashEnhancements();
        if(typeof window.renderRadarChart==='function'){
          window.renderRadarChart('radar-chart-container');
        }
      },120);
    }
  }
}

// 問題データ(exam-site-data-*.js)は defer 読み込みのため、
// DOMContentLoaded（defer スクリプト実行完了後に発火）で初期化する。
function __bootInit(){
  // defer で読み込んだ問題データを quizState に反映（同期読み込み時と同じ初期状態にする）
  try{
    if(typeof YEARS!=='undefined' && Array.isArray(YEARS) && (!quizState.years || quizState.years.length===0)){
      quizState.years=[...YEARS];
    }
  }catch(e){}
  // getUserData が利用可能になってから初期化
  if(typeof getUserData==='function'){
    init();
  } else {
    setTimeout(init,400);
  }
}
if((document.readyState==='loading'||!window.__smDomReady)){
  document.addEventListener('DOMContentLoaded', __bootInit, {once:true});
} else {
  __bootInit();
}

})();
