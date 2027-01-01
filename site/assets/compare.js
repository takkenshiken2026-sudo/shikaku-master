(function(){
  var p=new URLSearchParams(location.search);
  var ids=(p.get('ids')||'').split(',').filter(Boolean);
  var root=document.getElementById('cmp');
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  var MAX=4,MAP={},CUR=[];
  // この画面では下の「資格を追加・入れ替える」で選び直せるので、画面下の比較リストの帯は出さない（表に重なるため）
  document.documentElement.classList.add('is-compare-page');
  function nrm(s){s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    return s.replace(/[\s・･·()（）　]/g,'');}
  function label(x){return x.display_name||x.name;}
  function appN(x){var m=(x.applicants||'').replace(/,/g,'').match(/([0-9]+)\s*[人名]/);return m?parseInt(m[1],10):0;}
  // 比較する資格を選び直したら、比較リスト（画面下の帯）にも同じ内容を入れて、選んだ資格で表示し直す
  function go(list){
    var nm={};try{nm=JSON.parse(localStorage.getItem('cmpNames')||'{}');}catch(e){}
    var keep={};list.forEach(function(s){keep[s]=1;if(MAP[s])nm[s]=label(MAP[s]);});
    Object.keys(nm).forEach(function(k){if(!keep[k])delete nm[k];});
    try{localStorage.setItem('cmp',JSON.stringify(list));localStorage.setItem('cmpNames',JSON.stringify(nm));}catch(e){}
    location.href='compare.html'+(list.length?'?ids='+list.join(','):'');
  }
  function addBtn(x){return '<button type="button" class="cmp-pick-add" data-cmp-add="'+esc(x.slug)+'">＋ '+esc(label(x))+'</button>';}
  function picker(all,cur,empty){
    var h='<section class="cmp-picker" aria-labelledby="cmpPickerH"><h2 class="cmp-verdict-title" id="cmpPickerH">'+(empty?'比較する資格を選ぶ':'資格を追加・入れ替える')+'</h2>';
    if(empty)h+='<p class="muted cmp-pick-note">資格名を入れて選ぶと、この画面で並べて比べられます（最大'+MAX+'件）。各資格のページの「＋ 比較」からも選べます。</p>';
    if(cur.length){
      h+='<ul class="cmp-picked">'+cur.map(function(x){return '<li><span>'+esc(label(x))+'</span><button type="button" data-cmp-del="'+esc(x.slug)+'" aria-label="'+esc(label(x))+'を比較から外す">×</button></li>';}).join('')+'</ul>';
      if(empty)h+='<p><a class="btn btn-sm" href="compare.html?ids='+cur.map(function(x){return x.slug;}).join(',')+'">比較リストの'+cur.length+'件を比べる →</a></p>';
      else if(cur.length===1)h+='<p class="muted cmp-pick-note">もう1件以上選ぶと、並べて比べられます。</p>';
    }
    if(cur.length>=MAX)h+='<p class="muted cmp-pick-note">比較できるのは'+MAX+'件までです。入れ替えるときは、×で外してから選んでください。</p>';
    else{
      h+='<div class="cmp-pick-box"><label for="cmpPickQ" class="sr-only">比較に追加する資格名</label>'+
        '<input id="cmpPickQ" class="cmp-pick-q" type="search" placeholder="資格名で探す（例: 宅建、簿記、FP）" autocomplete="off" enterkeyhint="search">'+
        '<div class="cmp-pick-list" id="cmpPickList" hidden></div></div>';
      if(empty){
        var sel={};cur.forEach(function(x){sel[x.slug]=1;});
        var pop=all.filter(function(x){return x.popular&&!sel[x.slug];}).sort(function(a,b){return appN(b)-appN(a);}).slice(0,12);
        if(pop.length)h+='<p class="cmp-pick-pop-lbl">受験者の多い資格から選ぶ</p><div class="cmp-pick-pop">'+pop.map(addBtn).join('')+'</div>';
      }
    }
    return h+'</section>';
  }
  function suggest(all,q){
    var n=nrm(q);if(!n)return [];
    var sel={};CUR.forEach(function(s){sel[s]=1;});
    var hit=[];
    all.forEach(function(x){
      if(sel[x.slug])return;
      var keys=[x.name,x.display_name,x.reading].concat(x.aliases||[]).map(nrm),best=-1;
      keys.forEach(function(k){if(!k)return;var i=k.indexOf(n);if(i<0)return;var sc=i===0?2:1;if(sc>best)best=sc;});
      if(best>=0)hit.push([best+(x.popular?1:0),appN(x),x]);
    });
    hit.sort(function(a,b){return b[0]-a[0]||b[1]-a[1];});
    return hit.slice(0,8).map(function(h){return h[2];});
  }
  function bindPicker(all){
    var q=document.getElementById('cmpPickQ'),list=document.getElementById('cmpPickList');
    if(q&&list){
      q.addEventListener('input',function(){
        var r=suggest(all,q.value);
        if(!q.value.trim()){list.hidden=true;list.innerHTML='';return;}
        list.innerHTML=r.length?r.map(addBtn).join(''):'<p class="muted cmp-pick-none">該当する資格が見つかりません。別の言い方でお試しください。</p>';
        list.hidden=false;
      });
      q.addEventListener('keydown',function(e){
        if(e.key!=='Enter')return;e.preventDefault();
        var b=list.querySelector('[data-cmp-add]');if(b)b.click();
      });
    }
  }
  document.addEventListener('click',function(e){
    var t=e.target.closest?e.target:null;if(!t)return;
    var a=t.closest('[data-cmp-add]');
    if(a){e.preventDefault();var s=a.getAttribute('data-cmp-add');if(CUR.indexOf(s)<0&&CUR.length<MAX)go(CUR.concat([s]));return;}
    var d=t.closest('[data-cmp-del]');
    if(d){e.preventDefault();var s2=d.getAttribute('data-cmp-del');go(CUR.filter(function(x){return x!==s2;}));}
  });
  function feeNum(x){var m=(x.fee||'').replace(/,/g,'').match(/([0-9]+)\s*円/);return m?parseInt(m[1],10):null;}
  function passNum(x){var m=(x.pass_rate||'').replace(/,/g,'').match(/([0-9]+(?:\.[0-9]+)?)\s*%/);return m?parseFloat(m[1]):null;}
  function studyNum(x){var a=(x.study_hours||'').replace(/,/g,'').match(/[0-9]+/g);if(!a)return null;var m=0;a.forEach(function(n){n=parseInt(n,10);if(n>m)m=n;});return m||null;}
  function clamp(v){return Math.max(0,Math.min(100,v));}
  function easeScore(x){var t=x.tags||[],s=35;
    if(t.indexOf('受験資格なし')>=0||/(なし|不問|制限なし)/.test(x.eligibility||''))s+=35;
    if(t.indexOf('CBT・ネット試験')>=0||/CBT|ネット/.test(x.exam_format||''))s+=20;
    if(/通年|随時|年[3-9]回|年複数/.test(x.frequency||''))s+=10;
    return clamp(s);}
  var RADAR_AXES=['難易度','学習量','合格率','受験しやすさ','年収期待'];
  function radarVals(x){
    var hn=(typeof x.hensa==='number')?x.hensa:null;
    var hr=studyNum(x),pp=passNum(x),su=(typeof x.salary_upper==='number')?x.salary_upper:null;
    return [
      hn===null?null:clamp((hn-25)/50*100),
      hr===null?null:clamp((Math.log(hr)/Math.LN10-1)/(Math.log(1200)/Math.LN10-1)*100),
      pp===null?null:clamp(pp),
      easeScore(x),
      su===null?null:clamp((su-300)/1200*100)
    ];
  }
  var RADAR_COLORS=['#0b57d0','#b8860b','#0b7a3b','#c0392b'];
  function buildRadar(items){
    var elig=items.map(radarVals);
    var usable=items.filter(function(_x,i){return elig[i].filter(function(v){return v!==null;}).length>=3;});
    if(usable.length<2)return '';
    var W=380,H=340,cx=W/2,cy=H/2+2,R=118,n=RADAR_AXES.length;
    function pt(i,frac){var a=-Math.PI/2+i*2*Math.PI/n;return [cx+R*frac*Math.cos(a),cy+R*frac*Math.sin(a)];}
    var s='<svg class="radar-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="選択した資格の特性レーダー比較">';
    [0.25,0.5,0.75,1].forEach(function(g){
      var pts=[];for(var i=0;i<n;i++){var p=pt(i,g);pts.push(p[0].toFixed(1)+','+p[1].toFixed(1));}
      s+='<polygon points="'+pts.join(' ')+'" class="radar-ring"/>';});
    for(var i=0;i<n;i++){var e=pt(i,1);s+='<line x1="'+cx+'" y1="'+cy+'" x2="'+e[0].toFixed(1)+'" y2="'+e[1].toFixed(1)+'" class="radar-spoke"/>';
      var l=pt(i,1.14),anc='middle';if(l[0]>cx+8)anc='start';else if(l[0]<cx-8)anc='end';
      s+='<text x="'+l[0].toFixed(1)+'" y="'+(l[1]+4).toFixed(1)+'" text-anchor="'+anc+'" class="radar-label">'+esc(RADAR_AXES[i])+'</text>';}
    items.forEach(function(x,idx){
      var v=elig[idx];if(v.filter(function(z){return z!==null;}).length<3)return;
      var c=RADAR_COLORS[idx%RADAR_COLORS.length],pts=[];
      for(var i=0;i<n;i++){var p=pt(i,(v[i]||0)/100);pts.push(p[0].toFixed(1)+','+p[1].toFixed(1));}
      s+='<polygon points="'+pts.join(' ')+'" fill="'+c+'" fill-opacity="0.14" stroke="'+c+'" stroke-width="2"/>';
    });
    s+='</svg>';
    var leg=items.map(function(x,idx){var v=elig[idx];if(v.filter(function(z){return z!==null;}).length<3)return '';
      var c=RADAR_COLORS[idx%RADAR_COLORS.length];
      return '<span class="radar-leg"><span class="radar-leg-key" style="background:'+c+'"></span>'+esc(x.display_name||x.name)+'</span>';}).join('');
    return '<section class="cmp-radar"><h2 class="cmp-verdict-title">特性レーダー比較</h2>'+
      '<div class="radar-wrap radar-wrap--cmp">'+s+'</div><p class="radar-leg-row">'+leg+'</p>'+
      '<p class="muted radar-note">難易度・学習量・合格率・受験しやすさ・年収期待の5軸。難易度・学習時間・想定年収は編集部の目安（非公式）。3軸以上のデータがある資格のみ表示。</p></section>';
  }
  var FIELDS=[['区分','type'],['分野','major'],['カテゴリ','category'],
    ['実施団体','authority'],['受験資格','eligibility'],['試験形式','exam_format'],
    ['受験料','fee'],['合格率','pass_rate'],['実施頻度','frequency']];
  var TYPE_BADGE={国家:['国家資格','badge-national'],公的:['公的資格','badge-public'],
    民間:['民間資格','badge-private'],要確認:['区分要確認','badge-unknown'],
    海外:['海外資格','badge-overseas']};
  function typeBadge(t){
    var b=TYPE_BADGE[t]||['区分要確認','badge-unknown'];
    return '<span class="badge '+b[1]+'">'+esc(b[0])+'</span>';
  }
  fetch('data/certifications.json').then(function(r){return r.json();}).then(function(all){
    var map=MAP;all.forEach(function(x){map[x.slug]=x;});
    all=all.filter(function(x){return x.status==='published';});
    var seenId={};
    var items=ids.map(function(s){return map[s];}).filter(function(x){if(!x||seenId[x.slug])return false;seenId[x.slug]=1;return true;}).slice(0,MAX);
    if(!items.length){
      // 比較する資格がまだ無いときは、この画面で選べるようにする（比較リストに入っている資格があれば、それも出す）
      var stored=[];try{stored=JSON.parse(localStorage.getItem('cmp')||'[]');}catch(e){}
      var cur=stored.map(function(s){return map[s];}).filter(Boolean).slice(0,MAX);
      CUR=cur.map(function(x){return x.slug;});
      root.innerHTML=(ids.length?'<p class="muted">指定された資格が見つかりませんでした。</p>':'')+picker(all,cur,true);
      bindPicker(all);
      return;
    }
    CUR=items.map(function(x){return x.slug;});
    var below=document.getElementById('cmpPicker');
    if(below){below.innerHTML=picker(all,items,false);bindPicker(all);}
    var v=[],seen={};
    function card(label,x,why){if(!x||seen[label+x.slug])return;seen[label+x.slug]=1;
      v.push('<div class="cmp-verdict-card"><div class="pick">'+label+'</div>'+
        '<div class="pickname"><a href="c/'+x.slug+'.html">'+esc(x.name)+'</a></div>'+
        '<div class="why">'+why+'</div></div>');}
    if(items.length>=2){
      var cheap=items.filter(function(x){return feeNum(x)!==null;}).sort(function(a,b){return feeNum(a)-feeNum(b);})[0];
      if(cheap)card('費用を抑えたいなら',cheap,'受験料が最も安い：'+esc(cheap.fee));
      var hp=items.filter(function(x){return passNum(x)!==null;}).sort(function(a,b){return passNum(b)-passNum(a);})[0];
      if(hp)card('合格しやすさなら',hp,'公表合格率が最も高い：'+esc(hp.pass_rate));
      var nr=items.filter(function(x){return /(なし|不問|制限なし)/.test(x.eligibility||'');})[0];
      if(nr)card('誰でも受けたいなら',nr,'受験資格の制限なし');
    }
    var vhtml=v.length?('<section class="cmp-verdict"><h2 class="cmp-verdict-title">選び方の目安（掲載データに基づく簡易判定）</h2><div class="cmp-verdict-grid">'+v.join('')+'</div></section>'):'';
    var vroot=document.getElementById('cmpVerdict'); if(vroot)vroot.innerHTML=vhtml;
    var rroot=document.getElementById('cmpRadar'); if(rroot)rroot.innerHTML=buildRadar(items);
    var h='<table class="cmp" style="min-width:'+(88+items.length*135)+'px"><colgroup><col class="cmp-col-label">';
    items.forEach(function(){h+='<col class="cmp-col-cert">';});
    h+='</colgroup><thead><tr><th><span class="sr-only">項目</span></th>';
    items.forEach(function(x){h+='<th><a href="c/'+x.slug+'.html">'+esc(x.display_name||x.name)+'</a></th>';});
    h+='</tr></thead><tbody>';
    FIELDS.forEach(function(f){
      h+='<tr><th>'+f[0]+'</th>';
      items.forEach(function(x){
        var v;
        if(f[1]==='type')v=typeBadge(x.type);
        else v=x[f[1]]?esc(x[f[1]]):'<span class="muted">公式で確認</span>';
        h+='<td>'+v+'</td>';
      });
      h+='</tr>';
    });
    h+='<tr><th>公式サイト</th>';
    items.forEach(function(x){
      h+='<td>'+(x.official_url?'<a href="'+esc(x.official_url)+'" target="_blank" rel="nofollow noopener">公式サイト</a>':'<span class="muted">未登録</span>')+'</td>';
    });
    h+='</tr></tbody></table>';
    root.innerHTML=h;
  });
})();
