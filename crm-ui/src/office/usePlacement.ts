import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import type {Member,Room} from './types';

// Placements live only in this office view. Never mutate the roster or presence data.
export function usePlacement(source:Member[],animate:boolean,active:string|null){
  const [placed,place]=useState(()=>new Map<string,Room>());
  const [guest,visit]=useState<{id:string;room:Room}>();
  const [visible,setVisible]=useState(!document.hidden);
  useEffect(()=>{
    const sync=()=>setVisible(!document.hidden);
    document.addEventListener('visibilitychange',sync);
    return ()=>document.removeEventListener('visibilitychange',sync);
  },[]);
  const turn=useRef(0);
  const move=useCallback((id:string,room?:Room)=>{
    visit(old=>old?.id===id?undefined:old);
    place(old=>{
      const next=new Map(old);
      if(room)next.set(id,room);else next.delete(id);
      return next;
    });
  },[]);
  const available=useMemo(()=>source.filter(m=>m.kind==='agent'&&(!m.breakInfo||m.breakInfo.phase==='ready')&&!placed.has(m.id)&&!m.metrics?.pending&&
    (m.state==='available'||(m.state==='unknown'&&m.metrics?.pending===0))).map(m=>m.id),[source,placed]);
  const choices=JSON.stringify(available);
  useEffect(()=>{
    if(!animate||!available.length||guest&&!available.includes(guest.id)){visit(undefined);return;}
    if(!visible||guest?.id===active)return;
    const candidates=available.filter(id=>id!==active);
    if(!guest&&!candidates.length)return;
    const timer=window.setTimeout(()=>{
      if(document.hidden)return;
      if(guest){visit(undefined);return;}
      visit({id:candidates[turn.current%candidates.length],room:turn.current%2?'break':'kitchen'});
      turn.current++;
    },guest?16500:turn.current?22000:7200);
    return ()=>window.clearTimeout(timer);
  },[choices,active,guest,animate,visible]);
  const members=useMemo(()=>source.map(m=>{
    const room=placed.get(m.id)??(animate&&guest?.id===m.id&&available.includes(m.id)?guest.room:undefined);
    return room?{...m,placedIn:room}:m;
  }),[source,guest,placed,animate,available]);
  return {members,move};
}
