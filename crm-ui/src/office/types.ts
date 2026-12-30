export type Room = 'management'|'sales'|'marketing'|'support'|'finance'|'meeting'|'break'|'kitchen';
export type State = 'available'|'working'|'meeting'|'call'|'break'|'blocked'|'pending'|'offline'|'unknown';
export type BreakInfo={phase:'ready'|'pending'|'active';minutes?:number;until?:string;canManage:boolean};
export type Member = {
  breakInfo?:BreakInfo;
  placedIn?:Room; // A local map position only. Never overwrites CRM status.
  id:string; ref:string; name:string; kind:'human'|'agent'; role:string; room:Room; state:State;
  updatedAt?:string; task?:string; progress?:number; workflowId?:string; workflowStatus?:string;
  metrics?:Partial<Record<'calls'|'leads'|'meetings'|'deals'|'done'|'pending',number>>;
};
export type Snapshot = {members:Member[]; generatedAt:string; partial?:boolean};
export const colors = {
  available:'#0aad86',working:'#3679f4',meeting:'#8e5ede',call:'#e88d2d',break:'#d6a027',
  blocked:'#e44765',pending:'#d99432',offline:'#687891',unknown:'#a1acbd',
};
export const rooms:Room[]=['management','marketing','finance','support','meeting','sales','break','kitchen'];
export function getRoom(m:Member):Room {
  if (m.kind==='agent'&&m.breakInfo?.phase==='active') return 'break';
  if (m.placedIn) return m.placedIn;
  if (m.state==='meeting' || m.state==='break') return m.state;
  return rooms.includes(m.room) ? m.room : 'support';
}
export type Zone = {room:Room;x:number;z:number;w:number;d:number;cols:number;rows:number};
export type Seat = {id:string;room:Room;slot:number;x:number;z:number;angle:number;seated:boolean};
export type Layout = {zones:Zone[];seats:Seat[];width:number;depth:number};
export const roomColors:Record<Room,string>={
  management:'#3265b4',marketing:'#975294',support:'#187772',finance:'#237699',sales:'#2754ba',meeting:'#6f4ab3',break:'#a4632b',kitchen:'#237263',
};

// A larger department extends its own row. No artificial staff or stacked seats.
export function planOffice(members:Member[],previous?:Layout):Layout {
  const zones:Zone[]=[],seats:Seat[]=[];
  const old=new Map(previous?.seats.map(seat=>[seat.id,seat]));
  const groups=rooms.map(room=>members.filter(m=>getRoom(m)===room).sort((a,b)=>a.id.localeCompare(b.id)));
  const dims=groups.map((list,i)=>{
    const count=list.length;
    const room=rooms[i];
    const cols=room==='meeting'&&count<=12?Math.max(2,Math.ceil(count/2)):
      room==='break'&&count<=6?2:Math.max(room==='sales'?4:2, count>4?Math.ceil(Math.sqrt(count*1.2)):2);
    const rows=room==='break'&&count<=6?2:Math.max(2,Math.ceil(count/cols));
    return {cols, rows,w:Math.max(i===5?8.7:i===4?6.4:5.45,cols*2.15+1.05),d:rows*2.14+1.25};
  });
  const bands=[dims.slice(0,4),dims.slice(4)];
  const widths=bands.map(b=>b.reduce((s,d)=>s+d.w,0));
  const depths=bands.map(b=>Math.max(...b.map(d=>d.d)));
  const width=Math.max(...widths),depth=depths[0]+depths[1]+1.95;
  bands.forEach((band,row)=>{
    let x=-width/2;
    const d=depths[row],z=(row?1:-1)*(depth-d)/2;
    band.forEach(({cols,rows,w:base},idx)=>{
      const i=(row?4:0)+idx, room=rooms[i], w=base*width/widths[row];
      const zone={room,x:x+w/2,z,w,d,cols,rows};
      zones.push(zone);
      const lounge=room==='break'&&rows===2&&cols===2;
      const board=room==='meeting'&&rows===2;
      const available=new Set(Array.from({length:lounge?6:rows*cols},(_,j)=>j));
      const retained=new Map<string,number>();
      for(const {id} of groups[i]){
        const prev=old.get(id);
        if(prev?.room===room&&available.delete(prev.slot))retained.set(id,prev.slot);
      }
      const free=available.values();
      for(const {id} of groups[i]){
        const slot=retained.get(id)??free.next().value!;
        const c=slot%cols, r=Math.floor(slot/cols);
        const center=x+.39+(c+.5)*(w-.78)/cols;
        const desk=z-d/2+.66+(r+.5)*(d-1.32)/rows;
        const seat={id,slot,room};
        if(room==='kitchen'){
          const standing=cols===2&&rows===2?
            [[1,1.57,Math.PI],[w-.79,1.68,Math.PI],[w-1.55,3.05,Math.PI/2],[1,3.55,Math.PI/2]][slot]:
            [.85+c*(w-2.36)/(cols-1),1.6+r*(d-2.4)/(rows-1),Math.PI/2];
          seats.push({...seat,x:x+standing[0],z:z-d/2+standing[1],angle:standing[2],seated:false});
        }else if(lounge){
          const side=slot<3?-1:1;
          seats.push({...seat,x:zone.x-.49+((slot+1)%3-1)*.895,z:z+side*(d/2-.94),angle:side===1?Math.PI:0,seated:true});
        }else seats.push({...seat,x:center,z:board?z+(r?1.14:-1.14):desk+(room==='break'?0:-.49),
          angle:board&&r?Math.PI: (c%2===0?.12:-.12),seated:room!=='break'});
      }
      x+=w;
    });
  });
  return {zones,seats,width,depth};
}
