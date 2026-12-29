
(function(){
  const el=document.getElementById('g-tooltip');
  const touchUi=window.matchMedia('(hover: none) and (pointer: coarse)').matches;
  let activeIcon=null;
  function hideTip(){
    el.style.display='none';
    activeIcon=null;
  }
  function positionTip(x,y){
    const w=el.offsetWidth,h=el.offsetHeight;
    const vw=window.innerWidth,vh=window.innerHeight;
    let left=x+12,top=y-h-10;
    if(left+w>vw-8) left=x-w-12;
    if(top<8) top=y+16;
    if(top+h>vh-8) top=Math.max(8,vh-h-8);
    el.style.left=left+'px';
    el.style.top=top+'px';
  }
  function showTip(icon,x,y){
    const box=icon.parentElement.querySelector('.tip-box');
    if(!box) return;
    el.textContent=box.textContent;
    el.style.display='block';
    activeIcon=icon;
    positionTip(x,y);
  }
  if(!touchUi){
    document.addEventListener('mouseover',function(e){
      const icon=e.target.closest('.tip-icon');
      if(!icon) return;
      showTip(icon,e.clientX,e.clientY);
    });
    document.addEventListener('mousemove',function(e){
      if(el.style.display==='none') return;
      positionTip(e.clientX,e.clientY);
    });
    document.addEventListener('mouseout',function(e){
      if(e.target.closest('.tip-icon')) hideTip();
    });
  }else{
    document.addEventListener('click',function(e){
      const icon=e.target.closest('.tip-icon');
      if(icon){
        e.preventDefault();
        e.stopPropagation();
        if(activeIcon===icon && el.style.display!=='none'){ hideTip(); return; }
        const r=icon.getBoundingClientRect();
        showTip(icon,r.left+r.width/2,r.bottom);
        return;
      }
      if(el.style.display!=='none') hideTip();
    });
  }
})();
