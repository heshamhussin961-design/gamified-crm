import type {Layout,Seat,Zone} from './types';

type Point={x:number;z:number};
export function zoneAt(plan:Layout,p:Point){
  return plan.zones.find(zone=>Math.abs(p.x-zone.x)<=zone.w/2&&Math.abs(p.z-zone.z)<=zone.d/2);
}

// From the shared corridor to a seat. Reverse these points when leaving a room.
function approach(zone:Zone,p:Point,hall:number){
  const {x,z,d,w,room}=zone;
  const side=z<0?-1:1;
  const inside=z-side*(d/2-.38);
  const path:Point[]=[{x,z:hall},{x,z:inside}];
  if(room==='kitchen'){
    path.push({x,z:p.z});
  }else if(room==='meeting'&&zone.rows===2){
    const lane=x+(p.x<x?-1:1)*(w/2-.56);
    const end=z+(p.z<z?-1:1)*1.85;
    if(p.z>z)path.push({x:lane,z:inside},{x:lane,z:end});
    path.push({x:p.x,z:end});
  }else if(room==='break'&&zone.rows===2&&zone.cols===2){
    const lane=x+1.36,end=z+(p.z<z?-1:1)*(d/2-1.61);
    path.push({x:lane,z:inside},{x:lane,z:end},{x:p.x,z:end});
  }else{
    const step=(w-.78)/zone.cols;
    const lane=x-w/2+.39+Math.round((p.x-x+w/2-.39)/step)*step;
    path.push({x:lane,z:inside},{x:lane,z:p.z});
  }
  return path;
}

export function route(plan:Layout,origin:Point,dest:Seat){
  const hall=plan.zones[0].z+plan.zones[0].d/2+.975;
  const a=zoneAt(plan,origin),b=plan.zones.find(zone=>zone.room===dest.room)!;
  const path=a?.room===b.room?[]:[
    ...(a?approach(a,origin,hall).reverse():[{x:origin.x,z:hall}]),...approach(b,dest,hall),
  ];
  path.push({x:dest.x,z:dest.z});
  return path.filter((p,i)=>{const prev=i?path[i-1]:origin;return Math.hypot(p.x-prev.x,p.z-prev.z)>.005;});
}
