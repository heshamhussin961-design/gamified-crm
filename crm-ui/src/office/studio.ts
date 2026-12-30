import * as T from 'three';
import type {Layout} from './types';

// Batch repeated furniture and fittings so an extra desk doesn't cost dozens of draw calls.
export function studio(plan:Layout,dark=false) {
  const root=new T.Group(), mat=new T.MeshStandardMaterial({roughness:.87});
  const shapes={box:new T.BoxGeometry(),round:new T.CylinderGeometry(.5,.5,1,16),ball:new T.SphereGeometry(.5,10,7),glass:new T.BoxGeometry(),lit:new T.BoxGeometry()};
  const batches=new Map<keyof typeof shapes,Array<[T.Matrix4,T.Color]>>();
  const tmp=new T.Object3D();
  function part(k:keyof typeof shapes,x:number,y:number,z:number,w:number,h:number,d:number,c:string,yaw=0,lean=0,pitch=0) {
    tmp.position.set(x,y,z);tmp.rotation.set(pitch,yaw,lean);tmp.scale.set(w,h,d);tmp.updateMatrix();
    if(!batches.has(k))batches.set(k,[]);
    batches.get(k)!.push([tmp.matrix.clone(),new T.Color(c)]);
  }
  const box=(x:number,y:number,z:number,w:number,h:number,d:number,c:string,angle=0)=>part('box',x,y,z,w,h,d,c,angle);
  const pot=(x:number,z:number,size=1,base=0)=>{
    part('round',x,base+.22*size,z,.48*size,.46*size,.48*size,'#fff3dc');
    part('round',x,base+.45*size,z,.41*size,.035,.41*size,'#675035');
    for(let i=0;i<8;i++){
      const a=i*2.4;
      const radial=(i<5?.2:.085)*size;
      part('ball',x+Math.sin(a)*radial,base+(.75+(i%4)*.08)*size,z+Math.cos(a)*radial,.26*size,(i<5?.85:1.13)*size,.16*size,
      ['#3e9966','#259374','#7bbc58','#4fa568'][i%4],a,0,i<5?.54:.22);
    }
  };
  // Slate casework, pale oak and cool glass. Self-lit details share one instanced batch.
  const navy=dark?'#18273e':'#354964',white=dark?'#90a2b9':'#eef2f4';
  const oak=dark?'#b88662':'#d8b087',steel=dark?'#738aa7':'#748aa1';
  const timber=dark?['#665347','#574a44','#605047','#605049']:['#dcc9b5','#e1cfbd','#e6d6c4','#dfcebd'];
  const carpet=dark?
    {management:'#374e70',marketing:'#5c465e',support:'#285659',finance:'#315566',sales:'#394d70',meeting:'#494069',break:'#6a5043'}:
    {management:'#b5c7d9',marketing:'#d9beca',support:'#aad2cb',finance:'#adc9d5',sales:'#bdc9df',meeting:'#c4bfd8',break:'#e3c6aa'};
  const chair=(x:number,z:number,flip=false,c='#395375')=>{
    const f=flip?-1:1;
    part('round',x,.063,z,.55,.06,.55,navy);
    part('round',x,.27,z,.098,.39,.098,steel);
    box(x,.45,z,.59,.12,.56,c);
    box(x,.73,z-f*.28,.59,.57,.115,c);
    for(const t of [-1,1])box(x+t*.305,.62,z,.06,.18,.28,navy);
  };
  const screen=(x:number,z:number,flip=1)=>{
    box(x,.798,z,.28,.04,.2,steel);box(x,.903,z,.063,.23,.045,navy);
    box(x,1.097,z,.74,.422,.05,navy);
    part('lit',x,1.11,z-.031*flip,.68,.341,.02,dark?'#88a6eb':'#9cc4da');
    box(x,1.04,z+.03*flip,.08,.04,.014,'#c6dae9');
    box(x,.79,z-.247*flip,.458,.024,.151,'#77869e');
  };
  const desk=(x:number,z:number,i:number)=>{
    for(const t of [-1,1])box(x+t*.69,.36,z,.079,.72,.68,white);
    box(x,.727,z,1.68,.092,.81,i%3?white:oak);
    box(x,.45,z+.302,1.37,.45,.054,dark?'#546984':'#b5c5d5');
    screen(x-.04,z+.092);
    if(i%3===0)pot(x+.6,z+.02,.295,.786);
    else part('round',x+.57,.868,z-.07,.129,.176,.129,i%2?'#3181ef':'#f2a340');
    box(x-.612,.807,z-.037,.224,.052,.325,i%2?'#5978cf':'#5cb6aa',.19);
    chair(x,z-.68,false,i%3===2?'#3960ac':'#385572');
  };
  const W=plan.width,D=plan.depth, x0=-W/2,z0=-D/2;
  box(0,-.42,0,W+.24,.34,D+.24,dark?'#111c31':'#647f9a');
  box(0,-.207,0,W+.25,.23,D+.25,dark?'#344c69':'#c2d2e1');
  box(0,-.066,0,W+.08,.13,D+.08,dark?'#384558':'#d4dce6');
  // Both cutaway exterior walls, brushed aluminium frames and blue-tinted glazing.
  function exterior(len:number,side:boolean) {
    function wall(u:number,y:number,s:number,w:number,h:number,d:number,c:string){
      if(side)box(x0+s,y,u,d,h,w,c);else box(u,y,z0+s,w,h,d,c);
    }
    wall(0,1.48,-.01,len+.23,3,.18,dark?'#304359':'#d5dfe7');
    wall(0,.195,.102,len,.35,.089,steel);
    wall(0,2.993,0,len+.225,.11,.32,white);
    wall(0,2.823,.126,len,.095,.07,oak);
    if(side)part('lit',x0+.16,2.768,0,.035,.047,len,dark?'#fac68d':'#fff1d8');
    else part('lit',0,2.768,z0+.16,len,.047,.035,dark?'#fac68d':'#fff1d8');
    const count=Math.max(5,Math.floor(len/1.48));
    for(let i=0;i<count;i++){
      const step=(len-.34)/count, u=-len/2+.17+(i+.5)*step;
      if(!side && Math.abs(u)<2.15)continue;
      wall(u,1.704,.11,step-.07,2.02,.023,dark?'#192d48':'#789bb7');
      wall(u,1.7,.13,step-.123,1.855,.025,dark?(i%2?'#274467':'#2d4c74'):(i%2?'#a7cee5':'#b3d3e6'));
      wall(u,1.05,.148,step-.123,.51,.022,dark?'#467191':'#94b5ca');
      for(let j=0;j<3;j++){
        const h=.26+((i*7+j*11)%9)*.085;
        const cx=u+(j-1)*step*.26;
        wall(cx,.78+h/2,.168,step*.216,h,.012,dark?'#172d49':'#84a4bf');
        if(dark&&(i+j)%3!==0){
          const tint=j===1?'#89baba':'#ffcd94';
          if(side)part('lit',x0+.18,.63+h,cx,.017,.067,.106,tint);
          else part('lit',cx,.63+h,z0+.18,.106,.067,.017,tint);
        }
      }
      wall(u,1.706,.19,.035,1.9,.056,white);
      wall(u,.74,.16,step,.076,.235,white);
    }
  }
  exterior(W,false);exterior(D,true);
  function sign(){
    const c=document.createElement('canvas');c.width=1024;c.height=268;
    const ctx=c.getContext('2d')!;
    ctx.fillStyle=dark?'#22375c':'#304e84';ctx.fillRect(0,0,1024,268);ctx.fillStyle='#f2f7ff';
    ctx.font='900 158px Arial';ctx.textAlign='center';ctx.fillText('BARQ',465,193);
    ctx.fillStyle='#8adddd';ctx.fillText('360',825,193);
    ctx.beginPath();ctx.moveTo(168,26);ctx.lineTo(64,156);ctx.lineTo(123,156);ctx.lineTo(93,242);ctx.lineTo(210,104);ctx.lineTo(151,104);ctx.closePath();ctx.fill();
    const tex=new T.CanvasTexture(c);tex.colorSpace=T.SRGBColorSpace;
    const face=new T.Mesh(new T.PlaneGeometry(4,1.06),new T.MeshBasicMaterial({map:tex}));
    for(let i=-9;i<=9;i++)box(i*.235,1.8,z0+.16,.122,1.83,.08,oak);
    face.position.set(0,1.95,z0+.309);root.add(face);box(0,1.95,z0+.224,4.11,1.16,.15,white);
  }
  sign();
  function kitchen(left:number,right:number,back:number,depth:number){
    const width=right-left,x=(left+right)/2,z=back+depth/2;
    // A porcelain floor with narrow grout lines. Cost scales with perimeter, not area.
    box(x,.022,z,width-.1,.04,depth-.1,dark?'#345256':'#c1d7d1');
    const nx=Math.round(width/.8),nz=Math.round(depth/.8);
    for(let i=1;i<nx;i++)box(left+width*i/nx,.044,z,.024,.005,depth-.1,dark?'#58757a':'#91aeaa');
    for(let i=1;i<nz;i++)box(x,.045,back+depth*i/nz,width-.1,.005,.024,dark?'#58757a':'#91aeaa');
    const jade='#388584',teal='#234e54',coral='#d26849',brass='#dfb26b';
    function mug(cx:number,cy:number,cz:number,color:string){
      part('round',cx,cy+.094,cz,.176,.188,.176,color);
      part('round',cx,cy+.19,cz,.135,.008,.135,'#6e3b24');
      part('ball',cx+.094,cy+.095,cz,.09,.105,.052,color);
    }

    // Coffee bar and shelf to the left of the open doorway.
    const bar=left+1;
    box(bar,.47,back+.55,1.64,.86,.74,teal);
    for(const dx of [-.402,.402]){
      box(bar+dx,.49,back+.928,.788,.769,.045,jade);
      box(bar+dx*.48,.72,back+.969,.234,.045,.045,brass);
    }
    box(bar,.926,back+.55,1.72,.09,.88,white);
    box(bar,1.55,back+.19,1.66,1.14,.08,dark?'#a78163':'#ebd1ac');
    box(bar,1.937,back+.33,1.7,.065,.35,oak);
    for(let i=0;i<3;i++)mug(bar-.55+i*.36,1.97,back+.34,[white,coral,jade][i]);
    pot(bar+.54,back+.33,.28,1.97);
    const machine=bar-.269;
    box(machine,1.305,back+.49,.814,.658,.427,coral);
    box(machine,1.257,back+.707,.685,.437,.043,navy);
    box(machine,1.565,back+.606,.847,.221,.614,coral);
    for(const dx of [-.24,.24])part('round',machine+dx,1.568,back+.924,.109,.05,.109,white,0,0,Math.PI/2);
    box(machine,1.414,back+.804,.173,.104,.134,steel);
    box(machine,1.007,back+.816,.742,.066,.303,steel);
    mug(machine,1.04,back+.816,white);
    for(let i=0;i<2;i++){
      const cx=bar+.335+i*.262,cy=1.29-.082*i;
      part('round',cx,(cy+.97)/2,back+.49,.231,cy-.97,.231,i?white:navy);
      part('round',cx,cy,back+.49,.246,.046,.246,oak);
    }
    mug(bar+.466,.972,back+.812,brass);

    // Two-door fridge on the opposite side, with space in front to stand.
    const fridge=right-.77;
    box(fridge,1.06,back+.593,1.03,2,.862,'#497f89');
    for(const [y,h] of [[.747,1.333],[1.756,.594]]){
      box(fridge,y,back+1.035,1.027,h,.115,dark?'#579990':'#89c4b6');
      box(fridge-.284,y+h*.247,back+1.119,.308,.076,.078,white);
    }
    box(fridge+.16,1.74,back+1.101,.255,.289,.024,'#fff2b9');
    part('ball',fridge+.16,1.83,back+1.129,.1,.098,.064,coral);
    box(fridge+.073,.811,back+1.101,.32,.161,.023,'#588dd6');

    // Low sideboard with a steel basin, tap, herb pot and fruit bowl.
    const counter=right-.525, sink=back+3.05;
    box(counter,.455,back+3.59,.76,.81,2.58,teal);
    for(let i=0;i<3;i++){
      box(counter-.389,.478,back+2.73+i*.86,.054,.726,.836,jade);
      box(counter-.438,.7,back+2.73+i*.86,.05,.053,.284,brass);
    }
    box(counter,.888,back+3.59,.895,.096,2.65,white);
    box(counter-.067,.959,sink,.591,.047,.778,steel);
    box(counter-.067,.99,sink,.47,.022,.671,navy);
    box(counter-.067,1.006,sink,.414,.015,.615,'#88baca');
    part('round',counter+.286,1.139,sink,.07,.406,.07,steel);
    box(counter+.158,1.33,sink,.324,.061,.075,steel);
    part('round',counter+.019,1.287,sink,.06,.094,.06,steel);
    pot(counter,back+3.864,.394,.941);
    part('round',counter,1.014,back+4.486,.579,.146,.579,'#d0824a');
    for(let i=0;i<4;i++){
      part('ball',counter+Math.cos(i*2.1)*.15,1.127+(i===3?.153:0),back+4.486+Math.sin(i*2.1)*.147,
        .221,.228,.218,[coral,'#ffb334','#8fbe3d','#fbd458'][i]);
    }
  }
  function partition(x:number,z:number,len:number,side:boolean){
    const w=side?.04:len,d=side?len:.04;
    part('glass',x,.68,z,w,1.29,d,dark?'#6c9cbb':'#80b1cc');
    box(x,1.347,z,w+.045,.042,d+.045,steel);
    box(x,.107,z,w+.09,.2,d+.09,white);
    const n=Math.ceil(len/1.75);
    for(let i=0;i<=n;i++){
      const a=len*(i/n-.5);box(x+(side?0:a),.728,z+(side?a:0),.052,1.248,.052,steel);
    }
  }
  for(const zone of plan.zones) {
    const {room,x,z,w,d,cols,rows}=zone;
    const rear=z<0;
    const board=room==='meeting'&&rows===2;
    const highDensity=plan.seats.length>55;
    const left=x-w/2, right=x+w/2, back=z-d/2;
    if(left>x0+.2)partition(left,z,d-.2,true);
    const corridor=z+(rear?1:-1)*d/2;
    const wing=(w-1.65)/2;
    for(const t of [-1,1])partition(x+t*(wing+1.65)/2,corridor,wing,false);
    // Recessed thresholds leave the actual aisle and every drag target clear.
    part('lit',x,.059,corridor,1.48,.014,.066,dark?'#92d6d6':'#f5fbff');
    if(!rear)box(x,.09,z+d/2-.05,w-.09,.169,.095,dark?'#657a93':'#becbd9');
    if(room==='kitchen'){
      kitchen(left,right,back,d);
      continue;
    }
    const count=Math.ceil(w/.43);
    for(let k=0;k<count;k++){
      const shade=timber[k%timber.length];
      box(left+(k+.5)*w/count,.008,z,w/count-.009,.02,d-.07,shade);
    }
    box(x,.03,z,w-.93,.031,d-1,carpet[room]);
    for(let i=0;i<2;i++)box(x,.049,z+(i?1:-1)*(d/2-.635),w-1.27,.009,.035,white);
    pot(left+.51,back+.57,.84);
    if(room==='break'&& rows===2 && cols===2){
      const far=right-.48;
      box(far,.46,z,.76,.93,d-1.12,'#946e60');
      box(far,.972,z,.848,.118,d-1.025,white);
      box(far,1.33,z-.62,.51,.57,.66,navy);
      box(far-.24,1.31,z-.62,.09,.352,.53,steel);
      for(let j=0;j<3;j++)part('round',far,1.134,z+.12+j*.31,.159,.208,.159,j===1?'#e69050':white);
      for(const offset of [-1,1]){
        const sideZ=z+offset*(d/2-.94);
        box(x-.49,.235,sideZ,2.92,.41,.81,'#b56547');
        box(x-.49,.67,sideZ+offset*.4,2.95,.61,.27,'#d97f55');
        for(let j=-1;j<=1;j++)box(x-.49+j*.895,.48,sideZ,.862,.16,.76,'#e49a69');
      }
      part('round',x-.5,.449,z,1.02,.082,1.02,white);
      part('round',x-.5,.224,z,.3,.44,.3,oak);
      pot(x-.5,z,.415,.491);pot(far,z+1.32,.47,1.056);
    }else if(room==='break'){
      for(let j=1;j<cols;j++)pot(left+j*w/cols,back+.45,.7);
    }else if(board){
      box(x,.72,z,w-2.01,.116,1.46,oak);
      for(const off of [-1,1])box(x+off*(w/2-1.54),.35,z,.135,.691,1.12,navy);
      for(let i=0;i<cols;i++){
        const at=left+.39+(i+.5)*(w-.78)/cols;
        for(const t of [-1,1])chair(at,z+t*1.14,t===1,'#645998');
        box(at,.794,z,.322,.035,.407,white,.13);
      }
      box(x0+.255,1.555,z,.1,1.4,2.55,navy);
      box(x0+.319,1.55,z,.041,1.234,2.36,dark?'#354d82':'#4e73a4');
      for(let i=0;i<6;i++)part('lit',x0+.344,1.25+i*.042,z-.75+i*.285,.018,.22+i*.085,.16,'#91ded8');
    }else{
      for(let r=0;r<rows;r++) for(let c=0;c<cols;c++){
        const dx=left+.39+(c+.5)*(w-.78)/cols,dz=back+.66+(r+.5)*(d-1.32)/rows;
        if(highDensity){
          box(dx,.724,dz+.19,1.62,.094,.8,white);box(dx,.35,dz+.29,1.34,.69,.29,steel);
          box(dx,1.005,dz+.289,.7,.432,.05,navy);
        }else desk(dx,dz+.19,r*cols+c);
      }
    }
    if(rear && w>4){
      box(x,.419,back+.364,w-2,.82,.522,dark?'#364a64':'#99aec0');box(x,.861,back+.364,w-1.92,.06,.525,white);
      for(let i=0;i<4;i++)box(x+(i-1.5)*(w-2)/4,.446,back+.64,(w-2)/4-.028,.68,.026,i%2===1?white:(dark?'#73879e':'#dee9ef'));
      pot(right-.67,back+.595,.964);
      for(let j=0;j<5;j++)box(x-.75+j*.122,1.054,back+.36,.109,.28+j%3*.095,.312,['#2680a7','#d69a63','#5273ac'][j%3]);
    }
  }
  const aisle=plan.zones[0].z+plan.zones[0].d/2+.975;
  for(const t of [-1,1])pot(t*(W/2-.64),aisle,1.14);
  for(let i=0;i<2;i++)box(0,.02,aisle+(i?1:-1)*.802,W-.46,.024,.063,dark?'#7289a8':'#a7b9ca');
  for(const [type,items] of batches){
    const solid=type!=='glass'&&type!=='lit';
    const material=type==='glass'?new T.MeshStandardMaterial({opacity:dark?.18:.22,transparent:true,depthWrite:false}):
      type==='lit'?new T.MeshBasicMaterial():mat;
    const mesh=new T.InstancedMesh(shapes[type],material,items.length);
    items.forEach(([matrix,color],i)=>{mesh.setMatrixAt(i,matrix);mesh.setColorAt(i,color);});
    mesh.castShadow=solid;mesh.receiveShadow=solid;root.add(mesh);
  }
  return root;
}
