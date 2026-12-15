(function(){
  var tip=document.getElementById('tip');
  document.querySelectorAll('svg').forEach(function(svg){
    var cross=svg.querySelector('.cross'),cdot=svg.querySelector('.cdot');
    svg.addEventListener('mousemove',function(e){
      var el=e.target.closest('[data-tip]');
      if(!el){hide();return}
      tip.textContent=el.getAttribute('data-tip');
      tip.style.opacity=1;
      tip.style.left=Math.min(e.clientX+12,innerWidth-tip.offsetWidth-8)+'px';
      tip.style.top=(e.clientY-34)+'px';
      var x=el.getAttribute('data-x'),y=el.getAttribute('data-y');
      cross.setAttribute('x1',x);cross.setAttribute('x2',x);
      cdot.setAttribute('cx',x);cdot.setAttribute('cy',y);
    });
    svg.addEventListener('mouseleave',hide);
    function hide(){tip.style.opacity=0;cross.setAttribute('x1',-9);cross.setAttribute('x2',-9);cdot.setAttribute('cx',-9)}
  });
})();
