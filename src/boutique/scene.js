// Scrub between approved stills. No timer, autoplay or synthetic scrolling.
const scene=document.querySelector('.boutique-scene');
if(scene){
 const canvas=scene.querySelector('canvas'), ctx=canvas.getContext('2d');
 const start=document.querySelector('#bento'), motion=matchMedia('(prefers-reduced-motion: reduce)');
 const frames=new Map(), sources=import.meta.glob('./*.webp',{eager:true,query:'?url',import:'default'});
 let pending=0,lastKey='';
 const queue=()=>{if(!pending)pending=requestAnimationFrame(paint)};
 function load(index,size){
   const key=index+':'+size;
   if(!frames.has(key)){
     const image=new Image(); frames.set(key,image);
     image.onload=queue; image.decoding='async';image.src=sources['./'+(index+1)+'-'+size+'.webp'];
   }
   const image=frames.get(key);return image.complete&&image.naturalWidth?image:null;
 }
 function paint(){
   pending=0;
   const boundary=start?start.getBoundingClientRect().top:0;
   scene.style.clipPath='inset('+Math.max(0,Math.min(innerHeight,boundary))+'px 0 0)';
   if(!ctx||motion.matches||boundary>=innerHeight||document.hidden)return;
   const origin=start?scrollY+boundary:0;
   const progress=Math.max(0,Math.min(1,(scrollY-origin)/Math.max(1,document.documentElement.scrollHeight-innerHeight-origin)))*4;
   const i=Math.floor(progress),size=innerWidth<=700?768:1440;
   const first=load(i,size),next=load(Math.min(i+1,4),size);
   if(!first)return;
   // Hold each composition, then dissolve smoothly instead of snapping on scroll.
   let mix=Math.max(0,Math.min(1,(progress-i-.20)/.65));mix=mix*mix*(3-2*mix);
   if(!next)mix=0;
   const key=size+':'+i+':'+mix.toFixed(3);if(key===lastKey)return;lastKey=key;
   if(canvas.width!==first.width){canvas.width=first.width;canvas.height=first.height}
   ctx.globalAlpha=1;ctx.drawImage(first,0,0,canvas.width,canvas.height);
   if(mix){ctx.globalAlpha=mix;ctx.drawImage(next,0,0,canvas.width,canvas.height);ctx.globalAlpha=1}
   scene.dataset.frame=String(i+1);
 }
 for(const event of ['scroll','resize','pageshow'])window.addEventListener(event,queue,{passive:true});
 motion.addEventListener('change',queue);document.addEventListener('visibilitychange',queue);
 if('ResizeObserver' in window)new ResizeObserver(queue).observe(document.body);
 queue();
}
