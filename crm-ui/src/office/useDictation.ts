import {useLayoutEffect, useRef, useState} from 'react';

type Phase = 'idle' | 'starting' | 'listening' | 'stopping';
type Issue = 'denied' | 'unsupported' | 'network' | 'silent' | 'unavailable';
// TS includes the results, but does not yet declare the browser recognition engines.
type Engine = {
  lang:string; continuous:boolean; interimResults:boolean;
  start():void; stop():void; abort():void;
  onstart:()=>void; onend:()=>void;
  onresult:(event:{results:SpeechRecognitionResultList})=>void;
  onerror:(event:{error:string})=>void;
};
type Constructor = new () => Engine;
type Session = {stop:()=>void; cancel:()=>void};

function issueFor(error:string):Issue{
  switch(error){
    case 'not-allowed': case 'service-not-allowed': case 'NotAllowedError': case 'SecurityError':return 'denied';
    case 'network':return 'network';
    case 'no-speech':return 'silent';
    case 'language-not-supported':return 'unsupported';
    default:return 'unavailable';
  }
}

export function useDictation({onText, locale}:{onText:(text:string)=>void; locale:'ar-EG'|'en-US'}){
  const browser=window as Window & {SpeechRecognition?:Constructor; webkitSpeechRecognition?:Constructor};
  const Speech=browser.isSecureContext===false ? undefined : browser.SpeechRecognition || browser.webkitSpeechRecognition;
  const [phase,setPhase]=useState<Phase>('idle');
  const [interim,setInterim]=useState('');
  const [issue,setIssue]=useState<Issue|null>(null);
  const active=useRef<Session|null>(null);

  useLayoutEffect(()=>{
    const cancel=()=>active.current?.cancel();
    const onVisibility=()=>{if(document.hidden)cancel();};
    document.addEventListener('visibilitychange',onVisibility);
    window.addEventListener('pagehide',cancel);
    return ()=>{
      document.removeEventListener('visibilitychange',onVisibility);
      window.removeEventListener('pagehide',cancel);
      cancel();
    };
  },[locale]);

  function start(){
    if(active.current || document.hidden)return;
    if(!Speech){setIssue('unsupported');return;}
    let mic:Engine;
    try{mic=new Speech();}catch{setIssue('unavailable');return;}
    let words='',stopping=false,started=false;
    let timer=window.setTimeout(()=>finish('unavailable'),15000);
    const session:Session={stop,cancel:()=>finish('cancel')};
    active.current=session;
    function finish(reason:Issue|'end'|'timeout'|'cancel'){
      if(active.current!==session)return;
      active.current=null;
      window.clearTimeout(timer);
      if(reason!=='end'){
        try{mic.abort();}catch{ /* Engine already stopped. */ }
      }
      setPhase('idle');setInterim('');
      if(reason==='end'||reason==='timeout'){
        setIssue(words?null:'silent');
        if(words&&!document.hidden)onText(words);
      }else setIssue(reason==='cancel'?null:reason);
    }
    function stop(){
      if(active.current!==session || stopping)return;
      stopping=true;setPhase('stopping');
      window.clearTimeout(timer);
      timer=window.setTimeout(()=>finish('timeout'),2500);
      try{mic.stop();}catch{finish('unavailable');}
    }
    mic.lang=locale;mic.continuous=false;mic.interimResults=true;
    mic.onstart=()=>{
      if(active.current!==session||stopping||started)return;
      started=true;setPhase('listening');
      window.clearTimeout(timer);
      timer=window.setTimeout(stop,60000);
    };
    mic.onresult=event=>{
      if(active.current!==session)return;
      // Events contain the full snapshot. Some mobile engines also repeat the last segment.
      words=Array.from(event.results,result=>result[0]?.transcript.trim())
        .filter((part,i,all)=>part && part!==all[i-1]).join(' ');
      setInterim(words);
    };
    mic.onend=()=>finish('end');
    mic.onerror=event=>finish(issueFor(event.error));
    setIssue(null);setInterim('');setPhase('starting');
    try{mic.start();}catch(error){finish(issueFor(error instanceof Error?error.name:''));}
  }
  return {phase,interim,issue,supported:!!Speech,start,
    stop:()=>active.current?.stop(),cancel:()=>active.current?.cancel()};
}
