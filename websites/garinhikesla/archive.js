const nav = document.querySelector('nav');
const bar = document.querySelector('.navigation-top');
const hero = document.querySelector('.custom-header');
const toggle = nav.querySelector('button');
toggle.onclick = () => toggle.setAttribute('aria-expanded',nav.classList.toggle('toggled-on'));
function pin(){
  bar.classList.toggle('site-navigation-fixed',innerWidth>=768 && hero.getBoundingClientRect().bottom<=0);
}
function layout(){
  const height = innerWidth>=768 ? bar.offsetHeight : 0;
  document.documentElement.style.setProperty('--nav',height+'px');
  document.querySelector('.site-branding').style.marginBottom=height+'px';
  pin();
}
addEventListener('resize',layout);
addEventListener('scroll',pin,{passive:true});
layout();
document.fonts.ready.then(layout);
const box=document.querySelector('dialog');
const photo=box.querySelector('img');
const [closeButton,prev,next]=box.querySelectorAll('button');
let group,index;
function show(i){
  index=(i+group.length)%group.length;
  photo.src=group[index].href;
  photo.alt=group[index].firstElementChild.alt;
}
document.querySelectorAll('.gallery-row').forEach(row=>{
  Array.from(row.children).forEach((link,i)=>link.onclick=e=>{
    if (!box.showModal || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    group=row.children;
    show(i);
    box.showModal();
  });
});
closeButton.onclick=()=>box.close();
box.onclick=e=>{if(e.target===box) box.close()};
prev.onclick=()=>show(index-1);
next.onclick=()=>show(index+1);
box.onkeydown=e=>{
  if(e.key==='ArrowLeft') prev.click();
  if(e.key==='ArrowRight') next.click();
};
