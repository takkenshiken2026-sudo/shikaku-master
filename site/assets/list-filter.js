(function(){
  // 分野別・特集ページの一覧表の絞り込み・並び替え（判定はトップの search.js と同じ区分）
  function norm(s){
    s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    s=s.replace(/[\s・･·()（）　]/g,'');
    return s.replace(/試験|資格/g,'');
  }
  function passNum(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+(?:\.[0-9]+)?)\s*%/);return m?parseFloat(m[1]):null;}
  function studyLow(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+)/);return m?parseInt(m[1],10):null;}
  function appNum(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+)\s*[人名]/);return m?parseInt(m[1],10):null;}
  function freqBucket(f){
    f=(f||'').trim();
    if(!f)return 'unknown';
    if(/休止/.test(f))return 'other';
    if(/通年|随時|CBT|ネット/i.test(f))return 'anytime';
    if(/年5回|年6回|年複数|年[34]回/.test(f))return '3plus';
    if(/年2回/.test(f))return 'twice';
    if(/年1回/.test(f))return 'once';
    return 'other';
  }
  function bandHit(v,band){
    if(v===null)return false;
    if(band==='80-')return v>=80;
    var p=band.split('-'),lo=parseFloat(p[0]),hi=p[1]===''?Infinity:parseFloat(p[1]);
    return v>=lo&&v<hi;
  }
  function fmtN(n){return Number(n).toLocaleString('ja-JP');}
  document.querySelectorAll('.list-filter').forEach(function(box){
    var wrap=box.nextElementSibling;
    var tb=wrap&&wrap.querySelector('tbody');if(!tb)return;
    var empty=wrap.nextElementSibling;
    if(!empty||!empty.classList.contains('list-filter-empty'))empty=null;
    function el(k){return box.querySelector('[data-lf="'+k+'"]');}
    var q=el('q'),major=el('major'),study=el('study'),pass=el('pass'),freq=el('freq'),
        sort=el('sort'),count=el('count'),clear=el('clear');
    var rows=[].slice.call(tb.querySelectorAll('tr.cert-row')).map(function(tr,i){
      var d=tr.dataset;
      return {tr:tr,i:i,kw:norm(d.kw)+'|'+norm(d.yomi),major:d.major||'',
        study:studyLow(d.study),pass:passNum(d.pass),freq:freqBucket(d.freq),app:appNum(d.app)};
    });
    var total=rows.length;
    function render(){
      var t=norm((q&&q.value||'').trim()),mj=major?major.value:'',sb=study.value,pb=pass.value,
          fb=freq.value,sk=sort.value;
      var shown=0;
      rows.forEach(function(r){
        var ok=true;
        if(t&&r.kw.indexOf(t)<0)ok=false;
        else if(mj&&r.major!==mj)ok=false;
        else if(sb&&!bandHit(r.study,sb))ok=false;
        else if(pb&&(pb==='unknown'?r.pass!==null:!bandHit(r.pass,pb)))ok=false;
        else if(fb&&r.freq!==fb)ok=false;
        r.tr.classList.toggle('is-filtered-out',!ok);
        if(ok)shown++;
      });
      var order=rows.slice();
      if(sk){
        var key=sk.split('-')[0],asc=/-asc$/.test(sk);
        order.sort(function(a,b){
          var va=a[key],vb=b[key];
          if(va===null&&vb===null)return a.i-b.i;
          if(va===null)return 1;if(vb===null)return -1;
          return (asc?va-vb:vb-va)||(a.i-b.i);
        });
      }
      var frag=document.createDocumentFragment();
      order.forEach(function(r){frag.appendChild(r.tr);});
      tb.appendChild(frag);
      var any=t||mj||sb||pb||fb||sk;
      if(count)count.innerHTML=any?('全 '+fmtN(total)+' 件中 <strong>'+fmtN(shown)+'</strong> 件を表示'):('全 <strong>'+fmtN(total)+'</strong> 件');
      if(clear)clear.hidden=!any;
      if(empty)empty.hidden=shown>0;
      wrap.classList.toggle('is-filtered-out',shown===0);
    }
    [q,major,study,pass,freq,sort].forEach(function(c){
      if(!c)return;
      c.addEventListener(c===q?'input':'change',render);
    });
    if(q)q.addEventListener('keydown',function(e){if(e.key==='Enter')e.preventDefault();});
    if(clear)clear.addEventListener('click',function(){
      [q,major,study,pass,freq,sort].forEach(function(c){if(c)c.value='';});
      render();if(q)q.focus();
    });
    render();
  });
})();
