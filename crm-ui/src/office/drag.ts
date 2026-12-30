import * as T from 'three';
import {zoneAt} from './walk';
import type {Layout,Room} from './types';

// Resolve the pointer onto the office floor, even while zoomed. The alternative
// room selector in the card also works with a keyboard or without WebGL.
export function roomDrag(host:HTMLElement,camera:T.OrthographicCamera,options:{
  plan:()=>Layout; reset:()=>void; drop:(id:string,room:Room)=>void;
  highlight:(room?:Room)=>void; busy:()=>boolean;
}){
  const floor=new T.Plane(new T.Vector3(0,1,0),-.07);
  const ray=new T.Raycaster(),point=new T.Vector3();
  let drag:{pointer:number;id:string;x:number;y:number;tag:HTMLElement;going:boolean;viaBody:boolean}|null=null;
  let suppress=false, timer=0;
  function pick(e:PointerEvent){
    const box=host.getBoundingClientRect(),x=e.clientX-box.left,y=e.clientY-box.top;
    if(x<0||y<0||x>box.width||y>box.height)return;
    const labels=host.querySelectorAll<HTMLElement>('[data-zone]:not([hidden])');
    for(const label of labels){
      const b=label.getBoundingClientRect();
      if(e.clientX>=b.left&&e.clientX<=b.right&&e.clientY>=b.top&&e.clientY<=b.bottom)return label.dataset.zone as Room;
    }
    ray.setFromCamera(new T.Vector2(2*x/box.width-1,1-2*y/box.height),camera);
    if(ray.ray.intersectPlane(floor,point))return zoneAt(options.plan(),point)?.room;
  }
  function hit(e:PointerEvent){
    const target=e.target as HTMLElement;
    if(target.closest('[data-person]'))return target.closest<HTMLElement>('[data-person]');
    if(target.tagName!=='CANVAS')return null;
    const u=host.clientWidth/(camera.right-camera.left);
    let best:HTMLElement|null=null, nearest=Infinity;
    const tags=host.querySelectorAll<HTMLElement>('[data-person]:not([hidden])');
    for(const tag of tags){
      const b=tag.getBoundingClientRect(),x=e.clientX-b.left-b.width/2,y=e.clientY-b.top-b.height/2;
      if(Math.abs(x)>Math.max(8,.34*u)||y<0||y>u*1.25+8)continue;
      const distance=Math.hypot(x,y*.42-.27*u);
      if(distance<nearest){nearest=distance;best=tag;}
    }
    return best;
  }
  function down(e:PointerEvent){
    if(!e.isPrimary||e.button!==0||drag||options.busy())return;
    const tag=hit(e);
    if(!tag)return;
    const target=e.target as HTMLElement;
    drag={pointer:e.pointerId,id:tag.dataset.person!,tag,x:e.clientX,y:e.clientY,going:false,viaBody:target.tagName==='CANVAS'};
    target.setPointerCapture(e.pointerId);
    e.stopPropagation();
  }
  function move(e:PointerEvent){
    if(!drag||drag.pointer!==e.pointerId)return;
    if(drag.tag.dataset.resting)return;
    if(!drag.going){
      if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<7)return;
      drag.going=true;options.reset();
      host.dataset.drag=drag.tag.querySelector('span')?.textContent||'';
      drag.tag.classList.add('vo-dragging');
    }
    const box=host.getBoundingClientRect();
    host.style.setProperty('--drag-x',(e.clientX-box.left)+'px');
    host.style.setProperty('--drag-y',(e.clientY-box.top)+'px');
    options.highlight(pick(e));
  }
  function end(e?:PointerEvent){
    if(!drag||(e&&e.pointerId!==drag.pointer))return;
    const {going,id,tag,viaBody}=drag;
    const released=e?.type==='pointerup';
    const room=going&&released?pick(e):undefined;
    drag=null;
    if(!going){
      if(released&&viaBody)tag.click();
      return;
    }
    tag.classList.remove('vo-dragging'); delete host.dataset.drag;
    options.highlight();
    suppress=true;
    window.clearTimeout(timer);timer=window.setTimeout(()=>{suppress=false;},280);
    if(room&&tag.isConnected&&!tag.hidden&&!tag.dataset.resting)options.drop(id,room);
  }
  function click(e:MouseEvent){
    if(suppress&&e.detail!==0){e.preventDefault();e.stopPropagation();suppress=false;}
  }
  function escape(e:KeyboardEvent){
    if(drag&&e.key==='Escape'){end();e.stopPropagation();}
  }
  const cancel=()=>end();
  host.addEventListener('pointerdown',down,true);
  host.addEventListener('pointermove',move,true);
  host.addEventListener('pointerup',end,true);
  host.addEventListener('pointercancel',end,true);
  host.addEventListener('lostpointercapture',end,true);
  host.addEventListener('click',click,true);
  window.addEventListener('keydown',escape,true);
  window.addEventListener('blur',cancel);
  return ()=>{
    end();window.clearTimeout(timer);
    host.removeEventListener('pointerdown',down,true);
    host.removeEventListener('pointermove',move,true);
    host.removeEventListener('pointerup',end,true);
    host.removeEventListener('pointercancel',end,true);
    host.removeEventListener('lostpointercapture',end,true);
    host.removeEventListener('click',click,true);
    window.removeEventListener('keydown',escape,true);
    window.removeEventListener('blur',cancel);
  };
}
