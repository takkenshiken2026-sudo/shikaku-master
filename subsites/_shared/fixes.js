
// ===== 対策サイト共通の使いやすさの修正（subsites/_shared/fixes.js） =====
// tools/subsite_assets.py が、学習アプリの JavaScript の末尾に足す（全分野サイト共通）。
// デザインは変えず、操作のしやすさ・分かりやすさだけを直す（CLAUDE.md のルール）。
(function(){
  // 1) 学習モードのカード（div に onclick）を、キーボードと読み上げソフトでも押せるボタンとして扱う
  function fixModeCards(){
    document.querySelectorAll('.mode-card-v2[onclick]').forEach(function(el){
      if(!el.hasAttribute('role')) el.setAttribute('role','button');
      if(!el.hasAttribute('tabindex')) el.setAttribute('tabindex','0');
      if(el.__smKey) return;
      el.__smKey = true;
      el.addEventListener('keydown', function(e){
        if(e.target !== el) return;
        if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); el.click(); }
      });
    });
  }

  // 2) 選ぶボタン（級・出題数・分野・年度など）の「選択中」を読み上げソフトにも伝える
  var PICK = '.grade-tab,.count-btn,.chip,.field-chip,.orig-unit-btn,.year-btn';
  function syncPressed(el){
    if(!el.matches || !el.matches(PICK) || el.tagName !== 'BUTTON') return;
    var on = el.classList.contains('on') ? 'true' : 'false';
    if(el.getAttribute('aria-pressed') !== on) el.setAttribute('aria-pressed', on);
  }
  function syncAll(){ document.querySelectorAll(PICK).forEach(syncPressed); }

  // 3) 一問一答の進み具合に全体の問題数を出す（エンドレスは従来どおり「第 n 問」）
  var origHud = window.updateIchiSessionHud;
  if(typeof origHud === 'function'){
    window.updateIchiSessionHud = function(){
      var r = origHud.apply(this, arguments);
      try{
        var total = (typeof ichiState !== 'undefined' && ichiState) ? ichiState.count : 0;
        var el = document.getElementById('ichi-prog-label');
        if(el && total > 0) el.textContent = '第 ' + (ichiState.idx + 1) + ' 問 / 全 ' + total + ' 問';
      }catch(e){}
      return r;
    };
  }

  function init(){
    fixModeCards();
    syncAll();
    try{
      new MutationObserver(function(list){
        list.forEach(function(m){
          if(m.type === 'attributes') syncPressed(m.target);
          else m.addedNodes.forEach(function(n){
            if(n.nodeType !== 1) return;
            syncPressed(n);
            if(n.querySelectorAll) n.querySelectorAll(PICK).forEach(syncPressed);
          });
        });
      }).observe(document.body, {subtree:true, childList:true, attributes:true, attributeFilter:['class']});
    }catch(e){}
  }
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true});
  else init();
})();
