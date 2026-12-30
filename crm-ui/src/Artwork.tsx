export function Artwork({logo}: {logo?:string}) {
  return <div aria-hidden="true" className="b-art">
    <svg viewBox="0 0 640 800" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="ribbon"><stop stopColor="#4267ff"/><stop offset=".36" stopColor="#9eedff"/>
          <stop offset=".72" stopColor="#5893ff"/><stop offset="1" stopColor="#c7a6ff"/></linearGradient>
        <pattern id="pins" width="26" height="26" patternUnits="userSpaceOnUse">
          <circle cx="13" cy="13" r="1" fill="#a5ceff" opacity=".24"/></pattern>
      </defs>
      <rect width="640" height="800" fill="url(#pins)"/>
      <g fill="none" stroke="url(#ribbon)">
        {[176,225,287,362].map(r => <circle key={r} cx="320" cy="378" r={r} opacity=".22"/>)}
        {Array.from({length:46},(_,i) => <path key={i} opacity={.18+i/115} strokeWidth="1.1"
          d={`M-120 ${318+i*6} C 130 ${220+i*13} 250 ${934-i*10} 755 ${186+i*6}`}/>)}
      </g>
      <g fill="#cbfbff"><circle cx="185" cy="198" r="4"/><circle cx="539" cy="193" r="3"/>
        <circle cx="36" cy="337" r="3"/><circle cx="478" cy="301" r="4"/></g>
    </svg>
    <div className="b-orb">{logo ? <img src={logo} alt=""/> : <span>360°</span>}</div>
  </div>;
}
