import * as T from 'three';
import {roomDrag} from './drag';
import {route} from './walk';
import {makeFigure,animateFigure} from './figure';
import {studio} from './studio';
import {planOffice, getRoom, type Member, type Room, type Seat} from './types';

export type Controls = {
  update:(m:Member[],ids:Set<string>,target:string|null,animate:boolean)=>void;
  zoom:(v:number)=>void;
  reset:()=>void;
  focus:(id:string)=>void;
  dispose:()=>void;
};

function disposeTree(root:T.Object3D) {
  const materials=new Set<T.Material>(),geometry=new Set<T.BufferGeometry>();
  root.traverse(o=>{
    if(o instanceof T.Mesh){
      if(o instanceof T.InstancedMesh)o.dispose();
      geometry.add(o.geometry);
      for(const m of [o.material].flat())materials.add(m);
    }
  });
  materials.forEach(m=>{if('map' in m && m.map instanceof T.Texture)m.map.dispose();m.dispose();});
  geometry.forEach(g=>g.dispose());
}

export function createOffice(host:HTMLDivElement,canvas:HTMLCanvasElement,fail:()=>void,drop:(id:string,room:Room)=>void):Controls{
  const mobile=matchMedia('(max-width:760px)').matches;
  const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:'low-power'});
  renderer.setPixelRatio(mobile?1:Math.min(devicePixelRatio,1.5));
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false; // Idle gestures reuse the room's cached shadow map.
  const world=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,600);
  const light=new T.DirectionalLight(0xfff1da,2.01);
  light.position.set(5,18,8);light.castShadow=true;
  const mapSize=mobile?768:1536;
  light.shadow.mapSize.set(mapSize,mapSize);light.shadow.bias=-.00028;light.shadow.normalBias=.023;light.shadow.radius=2;
  const ambient=new T.HemisphereLight();
  world.add(light,ambient);
  const fill=new T.DirectionalLight(0xd3eaff,.61);fill.position.set(-16,8,-9);world.add(fill);
  const ring=new T.Mesh(new T.RingGeometry(.455,.554,42),new T.MeshBasicMaterial({color:0x1068ff,side:T.DoubleSide}));
  ring.rotation.x=-Math.PI/2;ring.visible=false;world.add(ring);
  let plan=planOffice([]),layoutKey='',floor:T.Group|undefined;
  type Figure={node:T.Group;member:Member;seat:Seat;dest:T.Vector3;seated:boolean;tag:HTMLElement;
    path:Array<{x:number;z:number}>;distance:number;speed:number};
  const people=new Map<string,Figure>();
  let rooms:HTMLElement[]=[], width=0,height=0,scale=1,unit=1,px=0,py=0,frame=0,dead=false;
  let active:string|null=null,shown=new Set<string>();
  let centerAfterResize:string|null=null;
  const origin=new T.Vector3(),v=new T.Vector3();
  camera.position.set(80,121,142);camera.lookAt(origin);camera.updateMatrixWorld();
  let lastFrame=0,wake=0,animated=true,visible=true;
  let highlight:Room|undefined;
  const landing=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({color:0x2785ff,transparent:true,opacity:.32,depthWrite:false}));
  landing.rotation.x=-Math.PI/2;landing.visible=false;world.add(landing);

  let dark=false,dirty=true,shadowAt=0;
  function replaceRoom(layout:ReturnType<typeof planOffice>){
    if(floor){world.remove(floor);disposeTree(floor);}
    floor=studio(layout,dark);world.add(floor);
    renderer.shadowMap.needsUpdate=true;
  }
  function setTheme(){
    dark=document.documentElement.dataset.theme==='dark';
    ambient.color.setHex(dark?0xc5d7ff:0xf5f8ff);
    ambient.groundColor.setHex(dark?0x7883b7:0xdfebfc);
    ambient.intensity=dark?1.53:1.7;
    light.color.setHex(dark?0xffdeb5:0xfff1dc);
    light.intensity=dark?1.65:1.96;
    fill.color.setHex(dark?0x95c9ff:0xcbe1ff);
    fill.intensity=dark?.96:.64;
    ring.material.color.setHex(dark?0x72e3d2:0x3568e8);
    landing.material.color.setHex(dark?0x69d8cf:0x447de6);
    if(floor){replaceRoom(plan);requestDraw();}
  }
  setTheme();
  const themeObserver=new MutationObserver(setTheme);
  themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});

  function arrive(f:Figure){
    f.path=[];
    if(f.seated!==f.seat.seated){
      world.remove(f.node);disposeTree(f.node);
      f.node=makeFigure(f.member.id,f.member.kind==='agent',f.seat.seated);
      f.seated=f.seat.seated;world.add(f.node);
    }
    f.node.position.copy(f.dest);f.node.rotation.y=f.seat.angle;
    delete f.tag.dataset.walking;
  }
  function advance(f:Figure,dt:number){
    let remaining=dt*f.speed;
    const node=f.node;
    while(f.path.length&&remaining>0){
      const next=f.path[0], dx=next.x-node.position.x,dz=next.z-node.position.z;
      const len=Math.hypot(dx,dz);
      const step=Math.min(len,remaining);
      if(len>.001){
        node.rotation.y=Math.atan2(dx,dz);
        node.position.x+=dx*step/len;node.position.z+=dz*step/len;
        f.distance+=step;remaining-=step;
      }
      if(len<=step+.001)f.path.shift();
    }
    if(!f.path.length)arrive(f);
  }
  function onVisible(){
    lastFrame=0;
    if(!visible||document.hidden){
      window.clearTimeout(wake);cancelAnimationFrame(frame);frame=0;
    }else requestDraw();
  }
  document.addEventListener('visibilitychange',onVisible);
  const inView=typeof IntersectionObserver==='undefined'?null:new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting;onVisible();
  });
  inView?.observe(host);
  function size(){
    if(dead)return;
    const nextWidth=host.clientWidth,nextHeight=host.clientHeight;
    if(!nextWidth||!nextHeight)return;
    if(width!==nextWidth||height!==nextHeight){
      width=nextWidth;height=nextHeight;renderer.setSize(width,height,false);
    }
    const a=Math.atan2(80,142),e=Math.atan2(121,Math.hypot(80,142));
    const w=plan.width*Math.cos(a)+plan.depth*Math.sin(a);
    const h=(plan.width*Math.sin(a)+plan.depth*Math.cos(a))*Math.sin(e)+3.4*Math.cos(e);
    unit=Math.min((width-24)/w,(height-44)/h);
    if(centerAfterResize)focus(centerAfterResize);
    requestDraw();
  }
  function requestDraw(reproject=true){
    if(reproject)dirty=true;
    if(!dead&&!frame&&visible&&!document.hidden)frame=requestAnimationFrame(draw);
  }
  function position(tag:HTMLElement,p:T.Vector3,dx:number,dy:number){
    v.copy(p);v.project(camera);
    const x=(v.x+1)*width/2+dx,y=(1-v.y)*height/2+dy;
    tag.style.transform='translate3d('+x.toFixed(1)+'px,'+y.toFixed(1)+'px,0) translate(-50%,-50%)';
    return [x,y];
  }
  function draw(now:number) {
    frame=0;window.clearTimeout(wake);
    if(document.hidden||!visible||dead || width<=24 || height<=44 || unit<=0)return;
    const dt=lastFrame?Math.min(.16,Math.max(0,(now-lastFrame)/1000)):0;
    lastFrame=now;
    let walking=false;
    for(const f of people.values()){
      if(f.path.length){
        advance(f,dt);walking=true;
        if(centerAfterResize===f.member.id)center(f.node.position);
      }
    }
    // Skeleton-only frames never project labels or touch the DOM.
    const reproject=dirty||walking;
    if(reproject){projectScene();dirty=false;}
    let idle=false, inTransit=false;
    for(const [id,f] of people){
      if(!f.node.visible)continue;
      const room=f.seat.room;
      const moving=f.path.length>0;
      if(moving)inTransit=true;
      const animateHere=animated&&(people.size<=75||id===active||moving);
      if(!animateHere&&!reproject)continue;
      const activity=!animateHere?'still':moving?'walk':
        room==='meeting'||room==='break'||room==='kitchen'?room:f.member.state==='call'?'call':'work';
      animateFigure(f.node,now/1000,activity,f.distance);
      if(animateHere)idle=true;
    }
    if(walking&&(!inTransit||now-shadowAt>(mobile?145:90)))renderer.shadowMap.needsUpdate=true;
    if(renderer.shadowMap.needsUpdate)shadowAt=now;
    renderer.render(world,camera);
    if(animated&&(walking||idle)){
      wake=window.setTimeout(()=>requestDraw(false),walking?(mobile?28:20):mobile?110:73);
    }
  }
  function projectScene(){
    const u=unit*scale;
    px=T.MathUtils.clamp(px,-plan.width*u*.63,plan.width*u*.63);
    py=T.MathUtils.clamp(py,-plan.depth*u*.75,plan.depth*u*.75);
    const dy=py+u*.84;
    camera.left=(-width/2-px)/u;camera.right=(width/2-px)/u;
    camera.top=(height/2+dy)/u;camera.bottom=(-height/2+dy)/u;
    camera.updateProjectionMatrix();
    ring.visible=false;
    const tags:Array<{el:HTMLElement;x:number;y:number;selected:boolean}>=[];
    for(const [id,f] of people){
      const {node,tag}=f;
      if(id===active){
        ring.visible=true;ring.position.copy(node.position);ring.position.y=.075;
      }
      node.visible=shown.has(id);
      if(tag.hidden===node.visible)tag.hidden=!node.visible;
      if(tag.hidden)continue;
      const [x,y]=position(tag,node.position,0,-u*1.31-8);
      if(id===active){
        host.style.setProperty('--vo-x',x.toFixed(1)+'px');
        host.style.setProperty('--vo-y',y.toFixed(1)+'px');
      }
      tags.push({el:tag,x,y,selected:id===active});
    }
    const taken:number[][]=[];
    tags.sort((a,b)=>Number(b.selected)-Number(a.selected)||a.y-b.y);
    for(const {el,x,y,selected} of tags){
      const small=!selected&&(u<21 || (u<31 && people.size>23)||taken.some(([a,b])=>Math.abs(a-x)<54&&Math.abs(b-y)<19));
      el.classList.toggle('vo-small',small);
      if(!small)taken.push([x,y]);
    }
    landing.visible=false;
    plan.zones.forEach(({x,z,d,w,room},i)=>{
      if(!rooms[i])return;
      const tag=rooms[i],point=origin.set(x,.11,z+d/2-.11);
      tag.classList.toggle('vo-target',highlight===room);
      if(host.hasAttribute('data-drag')){
        tag.hidden=false;position(tag,origin.set(x,.07,z),0,0);
        if(highlight===room){
          landing.visible=true;landing.position.set(x,.068,z);landing.scale.set(w-.05,d-.05,1);
        }
        return;
      }
      let occupied=true;
      for(const [dx,dy] of [[0,3],[-23,-3],[25,-5],[0,-16],[-36,-14],[36,9]]){
        const [cx,cy]=position(tag,point,dx,dy);
        occupied=taken.some(([a,b])=>Math.abs(a-cx)<61&&Math.abs(b-cy)<20);
        if(!occupied){taken.push([cx,cy]);break;}
      }
      tag.hidden=u<19||occupied;
    });
  }
  function reset(){centerAfterResize=null;scale=1;px=0;py=0;requestDraw();}
  function zoom(delta:number,x=0,y=0){
    centerAfterResize=null;
    const next=T.MathUtils.clamp(scale*delta,.85,Math.max(4,95/unit));
    px=x+(px-x)*next/scale;py=y+(py-y)*next/scale;scale=next;requestDraw();
  }
  function focus(id:string){
    const p=people.get(id);if(!p||unit<=0)return;
    centerAfterResize=id;
    scale=Math.max(1.35,Math.min(95/unit,Math.max(2,68/unit)));
    center(p.node.position);requestDraw();
  }
  function center(point:T.Vector3){
    v.copy(point).applyMatrix4(camera.matrixWorldInverse);
    px=-v.x*unit*scale;py=(v.y-.12)*unit*scale+(height<315?17:0);
  }
  function update(members:Member[],ids:Set<string>,target:string|null,animate:boolean){
    if(animated!==animate||ids.size!==shown.size||[...ids].some(id=>!shown.has(id))){
      renderer.shadowMap.needsUpdate=true;
    }
    animated=animate;shown=ids;active=target;
    if(centerAfterResize&&centerAfterResize!==active)reset();
    const byID=new Map(members.map(m=>[m.id,m]));
    const key=JSON.stringify(members.map(m=>[m.id,getRoom(m)]));
    const changed=key!==layoutKey;
    if(changed){
      layoutKey=key;
      renderer.shadowMap.needsUpdate=true;
      const next=planOffice(members,plan);
      if(!floor||JSON.stringify(next.zones)!==JSON.stringify(plan.zones)){
        replaceRoom(next);
        const a=(next.width+next.depth)*.55;
        Object.assign(light.shadow.camera,{left:-a,right:a,top:a,bottom:-a,far:a*4});
        light.position.set(.38*a,1.3*a,.61*a);light.shadow.camera.updateProjectionMatrix();
      }
      for(const [id,fig] of people)if(!byID.has(id)){world.remove(fig.node);disposeTree(fig.node);people.delete(id);}
      plan=next;
      size();
    }
    rooms=Array.from(host.querySelectorAll<HTMLElement>('[data-zone]'));
    const labels=new Map(Array.from(host.querySelectorAll<HTMLElement>('[data-person]')).map(el=>[el.dataset.person!,el]));
    for(const seat of plan.seats){
      const id=seat.id,m=byID.get(id),prev=people.get(id),tag=labels.get(id);
      if(!m||!tag)continue;
      const dest=new T.Vector3(seat.x,seat.room==='break'&&seat.seated?.098:.055,seat.z);
      if(prev&&prev.seat.room===seat.room&&prev.dest.distanceTo(dest)<.01&&prev.seat.seated===seat.seated){
        prev.tag=tag;prev.member=m;
        if(!animated&&prev.path.length)arrive(prev);
        continue;
      }
      const from=prev?.node.position.clone()||dest.clone();
      const path=animated&&prev&&prev.seat.room!==seat.room?route(plan,from,seat):[];
      const seated=seat.seated&&!path.length;
      const reuse=prev&&prev.seated===seated;
      if(!reuse&&prev){world.remove(prev.node);disposeTree(prev.node);}
      const node=reuse?prev.node:makeFigure(id,m.kind==='agent',seated);
      if(!reuse)world.add(node);
      const speed=Math.max(3.25,from.distanceTo(dest)/5);
      const fig={node,member:m,seat,dest,seated,tag,path,speed,distance:0};
      if(path.length){
        node.position.set(from.x,.055,from.z);tag.dataset.walking='true';
      }else arrive(fig);
      people.set(id,fig);
    }
    requestDraw();
  }
  const obs=new ResizeObserver(size);obs.observe(host);
  const pointers=new Map<number,T.Vector2>();
  const detach=roomDrag(host,camera,{
    plan:()=>plan,reset,drop,busy:()=>pointers.size>0,
    highlight:room=>{highlight=room;requestDraw();},
  });
  const distance=()=>{const a=[...pointers.values()];return a[0].distanceTo(a[1]);};
  function down(e:PointerEvent){
    if(e.button!==0)return;canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,new T.Vector2(e.clientX,e.clientY));
  }
  function move(e:PointerEvent){
    const p=pointers.get(e.pointerId);if(!p)return;
    if(pointers.size===1){centerAfterResize=null;px+=e.clientX-p.x;py+=e.clientY-p.y;requestDraw();}
    const old=pointers.size===2?distance():0;
    p.set(e.clientX,e.clientY);
    if(old>1)zoom(distance()/old);
  }
  function up(e:PointerEvent){pointers.delete(e.pointerId);}
  function wheel(e:WheelEvent){
    if(!e.ctrlKey&&!e.shiftKey)return;
    e.preventDefault();
    const rect=host.getBoundingClientRect();
    zoom(Math.exp(-e.deltaY*.003),e.clientX-rect.left-width/2,e.clientY-rect.top-height/2);
  }
  canvas.addEventListener('pointerdown',down);canvas.addEventListener('pointermove',move);
  canvas.addEventListener('lostpointercapture',up);canvas.addEventListener('wheel',wheel,{passive:false});
  canvas.addEventListener('webglcontextlost',fail);
  return {update,focus,zoom,reset,dispose:()=>{
    dead=true;cancelAnimationFrame(frame);obs.disconnect();inView?.disconnect();themeObserver.disconnect();
    window.clearTimeout(wake);detach();document.removeEventListener('visibilitychange',onVisible);
    canvas.removeEventListener('pointerdown',down);canvas.removeEventListener('pointermove',move);
    canvas.removeEventListener('lostpointercapture',up);canvas.removeEventListener('wheel',wheel);
    canvas.removeEventListener('webglcontextlost',fail);
    light.shadow.dispose();disposeTree(world);renderer.dispose();
  }};
}
