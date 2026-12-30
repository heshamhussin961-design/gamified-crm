import * as THREE from 'three';

type XYZ = [number, number, number];

type Activity = 'work'|'meeting'|'break'|'kitchen'|'walk'|'still'|'call';
type Limb = {
  side:number; thigh:THREE.Bone; shin:THREE.Bone; shoe:THREE.Bone;
  arm:THREE.Bone; forearm:THREE.Bone;
};
type Rig = {
  pelvis:THREE.Bone; chest:THREE.Bone; head:THREE.Bone; cup:THREE.Bone;
  limbs:Limb[]; hip:number; offset:number; seated:boolean;
};
const rigs = new WeakMap<THREE.Group,Rig>();

// Local-space +Z faces the desk. Both poses share the same identity and wardrobe.
export function makeFigure(seed: string, agent: boolean, seated: boolean): THREE.Group {
  let hash = 2166136261;
  for (let i = 0; i < seed.length; i++) hash = Math.imul(hash ^ seed.charCodeAt(i), 16777619);
  const pick = <T>(choices: T[]) => {
    hash ^= hash << 13;
    hash ^= hash >>> 17;
    hash ^= hash << 5;
    return choices[(hash >>> 0) % choices.length];
  };
  const skin = pick([0xf6bf94, 0xa56644, 0xf2ac78, 0xe6a36d, 0xc78764, 0x945638]);
  const hair = pick([0x241d2a, 0x403039, 0x282034, 0x62362b, 0x363044, 0xa35c36, 0x212638]);
  const shirt = pick([0x327cf0, 0x0da39a, 0xff765e, 0x795add, 0x32548d, 0xef993b, 0x12a0ca, 0xce5082]);
  const trousers = pick([0x243853, 0x283346, 0x355677, 0x364368]);
  const style = pick(['wave', 'bob', 'bun', 'curls', 'short', 'quiff']);
  const white = 0xf4faff;
  const ink = 0x162341;
  const blue = 0x008bff;
  const top = seated ? 1.045 : 1.225;

  // Rigid, single-joint skinning keeps the whole character in one draw, including the headset.
  const bones:THREE.Bone[] = [], rests:XYZ[] = [], limbs:Limb[] = [];
  const joints:number[] = [], weights:number[] = [];
  let binding=0;
  function joint(parent:THREE.Bone|null, at:XYZ) {
    const node=new THREE.Bone();
    node.position.set(...at);
    if(parent){
      node.position.sub(new THREE.Vector3(...rests[bones.indexOf(parent)]));
      parent.add(node);
    }
    binding=bones.length;
    bones.push(node);rests.push(at);
    return node;
  }
  const positions: number[] = [], normals: number[] = [], colors: number[] = [], indices: number[] = [];
  const sphere = new THREE.SphereGeometry(1, 12, 8);
  const detail = new THREE.SphereGeometry(1, 7, 5);
  const transform = new THREE.Matrix4(), normal = new THREE.Matrix3();
  const point = new THREE.Vector3(), color = new THREE.Color();
  const identity = new THREE.Quaternion();
  function oval(tint: number, center: XYZ, radii: XYZ, rotation = identity, surface: THREE.BufferGeometry = detail) {
    const offset = positions.length / 3;
    transform.compose(new THREE.Vector3(...center), rotation, new THREE.Vector3(...radii));
    normal.getNormalMatrix(transform);
    color.setHex(tint);
    const { position, normal: n } = surface.attributes;
    for (let i = 0; i < position.count; i++) {
      point.fromBufferAttribute(position, i).applyMatrix4(transform);
      positions.push(point.x, point.y, point.z);
      point.fromBufferAttribute(n, i).applyNormalMatrix(normal);
      normals.push(point.x, point.y, point.z);
      colors.push(color.r, color.g, color.b);
      joints.push(binding,0,0,0); weights.push(255,0,0,0);
    }
    for (const index of surface.index!.array) indices.push(offset + index);
  }
  function link(tint: number, a: XYZ, b: XYZ, width: number) {
    const start = new THREE.Vector3(...a), end = new THREE.Vector3(...b);
    const length = start.distanceTo(end);
    const mid = start.clone().lerp(end, .5);
    const direction = end.sub(start).normalize();
    const angle = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction);
    oval(tint, [mid.x, mid.y, mid.z], [width, length / 2 + width * .65, width], angle);
  }

  const shoulder = top - .305;
  const hip = seated ? .535 : .595;
  const body = (shoulder + hip) / 2;
  const pelvis=joint(null,[0,hip,0]);
  oval(trousers, [0, hip, 0], [.172, .096, .136]);
  const chest=joint(pelvis,[0,hip,0]);
  oval(shirt, [0, body, 0], [.19, (shoulder - hip) / 2 + .069, .143], identity, sphere);
  oval(white, [0, shoulder + .03, .054], [.117, .039, .108]);
  oval(skin, [0, top - .247, 0], [.102, .097, .103]);
  for (const s of [-1, 1]) {
    const knee: XYZ = [s * .108, seated ? .494 : .341, seated ? .303 : 0];
    const ankle: XYZ = [s * .117, .105, seated ? .27 : 0];
    const thigh=joint(pelvis,[s*.086,hip,0]);
    link(trousers, [s * .086, hip, 0], knee, .088);
    const shin=joint(thigh,knee);
    link(trousers, knee, ankle, .076);
    const shoe=joint(shin,ankle);
    oval(ink, [ankle[0], .093, ankle[2] + .044], [.086, .073, .126]);
    oval(white, [ankle[0], .036, ankle[2] + .055], [.09, .036, .128]);
    const elbow: XYZ = [s * .225, seated ? .715 : .734, seated ? .12 : -.018];
    const wrist: XYZ = [s * .214, seated ? .786 : .576, seated ? .333 : .055];
    const arm=joint(chest,[s*.147,shoulder,.007]);
    link(shirt, [s * .147, shoulder, .007], elbow, .081);
    const forearm=joint(arm,elbow);
    limbs.push({side:s,thigh,shin,shoe,arm,forearm});
    link(shirt, elbow, wrist, .068);
    oval(skin, [wrist[0], wrist[1], wrist[2] + (seated ? .034 : 0)], [.058, .06, .073]);
  }

  // Oversized toy proportions stay legible above the desk in the overhead view.
  const head=joint(chest,[0,top-.19,0]);
  oval(skin, [0, top, .025], [.292, .272, .271], identity, sphere);
  oval(skin, [0, top - .048, .292], [.032, .031, .026]);
  for (const s of [-1, 1]) {
    oval(skin, [s * .274, top - .018, .016], [.056, .069, .043]);
    oval(ink, [s * .104, top - .015, .275], [.023, .034, .014]);
    oval(white, [s * .104 - .004, top - .004, .287], [.007, .009, .005]);
    link(hair, [s * .076, top + .048, .276], [s * .123, top + .046, .26], .011);
    link(0x944946, [0, top - .119, .267], [s * .039, top - .106, .268], .008);
  }
  oval(hair, [0, top + .109, -.016], [.308, .215, .304], identity, sphere);
  oval(hair, [0, top + .013, -.124], [.285, .236, .194], identity, sphere);
  if (style === 'curls') {
    for (let i = 0; i < 8; i++) {
      const a = Math.PI * i / 4;
      oval(hair, [.224 * Math.cos(a), top + .151, .212 * Math.sin(a)], [.109, .121, .106]);
    }
  } else if (style !== 'short') {
    link(hair, [-.214, top + .096, .177], [.085, top + .199, .168], .107);
    link(hair, [.096, top + .18, .145], [.24, top + .085, .133], .088);
    if (style === 'bob') {
      for (const s of [-1, 1]) oval(hair, [s * .235, top - .041, -.052], [.098, .247, .219]);
    } else if (style === 'bun') {
      oval(hair, [0, top + .142, -.314], [.152, .147, .153], identity, sphere);
    } else if (style === 'quiff') {
      oval(hair, [.092, top + .22, .136], [.157, .108, .136]);
    }
  }
  if (agent) {
    const band = 0x1e5fd3;
    for (const s of [-1, 1]) {
      link(band, [0, top + .324, .012], [s * .209, top + .256, .012], .029);
      link(band, [s * .209, top + .256, .012], [s * .309, top + .117, .016], .03);
      link(band, [s * .309, top + .117, .016], [s * .317, top, .026], .031);
      oval(ink, [s * .306, top, .036], [.065, .112, .106]);
      oval(blue, [s * .342, top, .038], [.065, .095, .091]);
      oval(0x9cf6ff, [s * .401, top, .039], [.011, .045, .043]);
    }
    link(ink, [.342, top - .041, .078], [.259, top - .12, .25], .016);
    link(ink, [.259, top - .12, .25], [.105, top - .124, .292], .014);
    oval(blue, [.103, top - .124, .292], [.039, .024, .022]);
  }
  // The mug is part of the hand rig and collapses inside the palm outside the kitchen.
  const wristY=seated?.786:.576, wristZ=seated?.367:.055;
  const cup=joint(limbs[1].forearm,[.214,wristY,wristZ]);
  const cylinder=new THREE.CylinderGeometry(1,1,2,12);
  oval(0xffb030,[.148,wristY+.035,wristZ+.055],[.09,.091,.09],identity,cylinder);
  oval(white,[.148,wristY+.124,wristZ+.055],[.093,.01,.093],identity,cylinder);
  oval(0x60372a,[.148,wristY+.135,wristZ+.055],[.077,.003,.077],identity,cylinder);
  cylinder.dispose();
  sphere.dispose();
  detail.dispose();
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setAttribute('skinIndex',new THREE.Uint16BufferAttribute(joints,4));
  geometry.setAttribute('skinWeight',new THREE.Uint8BufferAttribute(weights,4,true));
  geometry.setIndex(indices);
  const mesh = new THREE.SkinnedMesh(geometry, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .72 }));
  mesh.add(pelvis);
  const skeleton=new THREE.Skeleton(bones);
  mesh.bind(skeleton);
  mesh.boundingSphere=new THREE.Sphere(new THREE.Vector3(0,.8,0),1.16);
  geometry.addEventListener('dispose',()=>skeleton.dispose());
  cup.scale.setScalar(.001);
  mesh.castShadow = mesh.receiveShadow = true;
  const group = new THREE.Group();
  group.add(mesh);
  rigs.set(group,{pelvis,chest,head,cup,limbs,hip,offset:(hash>>>0)%1741/100,seated});
  return group;
}

// One full cycle advances two 37 cm steps. During stance, the shoe moves backwards
// locally by exactly the distance travelled. The swing leg clears the floor via two-link IK.
function walkLeg(limb:Limb, progress:number, drop:number) {
  const cycle = (progress+(limb.side>0?0:.5))%1;
  const swing = cycle>=.5;
  const angle = (cycle-.5)*2*Math.PI;
  const forward = swing ? -.185*Math.cos(angle) : .185-.74*cycle;
  const lift = swing ? Math.sin(angle)**2 : 0;
  const down=.49-drop-.098*lift;
  const a=.254,b=.236;
  const knee=Math.acos(THREE.MathUtils.clamp((down*down+forward*forward-a*a-b*b)/(2*a*b),-1,1));
  const hip=-Math.atan2(forward,down)-Math.atan2(b*Math.sin(knee),a+b*Math.cos(knee));
  limb.thigh.rotation.x=hip;
  limb.shin.rotation.x=knee;
  limb.shoe.rotation.x=-hip-knee+.27*lift;
  limb.arm.rotation.x=forward*1.95;
  limb.forearm.rotation.x=-.18+forward*.53;
}

// Seconds drive independent gestures. Stride follows distance, not frame rate.
export function animateFigure(group:THREE.Group,time:number,activity:Activity,distance=0):void {
  const rig=rigs.get(group);
  if(!rig)return;
  const {pelvis,chest,head,cup,limbs,hip,offset,seated}=rig;
  const t=time+offset;
  const walk=activity==='walk'&&!seated;
  const cycle=Math.abs(distance/.74)%1;
  const legZ=.185-.74*(cycle%.5);
  const drop=walk?.49-Math.sqrt(.49*.49-legZ*legZ):0;
  const stride=walk?Math.cos(2*Math.PI*cycle):0;
  const still=activity==='still';
  const breathe=still||walk?0:Math.sin(t*2.2);
  const turn=still||walk?0:Math.sin(t*1.34)*(.5+.5*Math.sin(t*.83));
  const sip=activity==='kitchen'?THREE.MathUtils.smoothstep(Math.cos(t*1.32),.07,.82):0;
  const meeting=activity==='meeting';
  const gesture=meeting?THREE.MathUtils.smoothstep(Math.sin(t*1.54),-.3,.84):0;
  const rest=activity==='break';
  const call=activity==='call';
  pelvis.position.y=hip-drop;
  chest.rotation.set(walk?.11:.032*breathe-.065*sip, stride*.115+turn*.086,rest?.064*turn:0);
  chest.position.y=.008*breathe;
  head.rotation.set(.05*breathe+.16*sip+.1*gesture*Math.sin(t*7),
    (meeting?.5:rest?.65:.34)*turn-stride*.095,call?-.14:.034*breathe);
  cup.scale.setScalar(activity==='kitchen'?1:.001);
  cup.rotation.x=0;
  for(const limb of limbs){
    const {arm,forearm,side}=limb;
    arm.rotation.set(0,0,0);
    forearm.rotation.set(0,0,0);
    if(walk){walkLeg(limb,cycle,drop);continue;}
    limb.thigh.rotation.x=limb.shin.rotation.x=limb.shoe.rotation.x=0;
    if(still)continue;
    if(activity==='kitchen'&&side>0){
      arm.rotation.x=seated?-.41*sip:-.55-.79*sip;
      forearm.rotation.x=seated?-.27*sip:-.3-.34*sip;
      cup.rotation.x=-arm.rotation.x-forearm.rotation.x-.33*sip;
    }else if(call&&side>0){
      arm.rotation.x=seated?-1.08:-1.93;
      arm.rotation.z=.23;
      forearm.rotation.x=seated?-1.02:-.81;
    }else if(meeting&&side>0){
      arm.rotation.x=-gesture*(seated?.37:1.02);
      arm.rotation.y=.33*gesture;
      forearm.rotation.x=-gesture*(.52+.33*Math.sin(t*5));
    }else if(seated&&activity==='work'){
      const keys=.5+.5*Math.sin(t*.88);
      arm.rotation.x=-.07+.14*keys*Math.sin(t*11+side*1.5);
      forearm.rotation.x=-.075+.145*keys*Math.cos(t*13+side);
      forearm.rotation.y=.16*Math.sin(t*2.8+side);
    }else{
      arm.rotation.x=.075*side*breathe;
      arm.rotation.z=side*(.08+.04*turn);
      forearm.rotation.x=rest?-.25-.15*breathe:0;
    }
  }
}
