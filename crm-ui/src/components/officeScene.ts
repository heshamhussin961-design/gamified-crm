import * as THREE from 'three';

export type DeskPosition = { id: string; x: number; y: number };
const chairs = [0x316779, 0x55629c, 0x26786d, 0x99633d, 0x823f61];
const skins = [0xba815e, 0xe2b18b, 0xad704c, 0xc99070];

export function mountOffice(host: HTMLElement, ids: string[],
  project: (positions: DeskPosition[]) => void, pick: (id: string) => void) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  renderer.setClearColor(0x101f30, 0);
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-12, 12, 9, -9, .1, 100);
  camera.position.set(4, 19, 23);
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  const box = new THREE.BoxGeometry(1, 1, 1);
  const sphere = new THREE.SphereGeometry(.5, 12, 10);
  const materials = new Map<number, THREE.MeshStandardMaterial>();
  function shape(x:number, y:number, z:number, w:number, h:number, d:number, color:number, round=false) {
    if (!materials.has(color)) materials.set(color, new THREE.MeshStandardMaterial({color, roughness:.86}));
    const mesh = new THREE.Mesh(round ? sphere : box, materials.get(color));
    mesh.position.set(x,y,z);
    mesh.scale.set(w,h,d);
    scene.add(mesh);
    return mesh;
  }
  scene.add(new THREE.HemisphereLight(0xfff5dc, 0xb1c4e4, 2.4));
  const sun = new THREE.DirectionalLight(0xffe5c1, 2.2);
  sun.position.set(-5, 14, 9);
  scene.add(sun);
  const cols = Math.min(4, ids.length);
  const rows = Math.ceil(ids.length/cols);
  const width = cols*3.9+1.2, depth = rows*3.6+1.1;
  shape(0,-.22,0,width,.4,depth,0x34414b);
  shape(0,.02,0,width-.18,.12,depth-.18,0xb6906e);
  for(let i=1;i<depth/.65;i++) shape(0,.089,i*.65-depth/2,width-.2,.01,.018,0x97765b);
  shape(0,1,-depth/2,width,2,.18,0x506e77);
  for(let i=0;i<cols;i++) {
    const x=(i-(cols-1)/2)*3.9;
    shape(x,1.27,-depth/2+.11,2.78,1.16,.07,0x263f4b);
    shape(x,1.27,-depth/2+.16,2.55,.95,.05,0xa9d3d1);
    shape(x,1.27,-depth/2+.2,.06,1,.05,0x4d6b72);
  }
  const seats = ids.map((id,i) => {
    const x=(i%cols-(cols-1)/2)*3.9, z=(Math.floor(i/cols)-(rows-1)/2)*3.6;
    const hit:THREE.Object3D[]=[];
    function part(dx:number,y:number,dz:number,w:number,h:number,d:number,color:number,round=false) {
      const item=shape(x+dx,y,z+dz,w,h,d,color,round);
      item.userData.desk=id; hit.push(item); return item;
    }
    part(0,.10,0,3.28,.04,2.84,0x6a7a7a);
    part(-.99,.54,-.23,.14,.91,.85,0x314752);
    part(.99,.54,-.23,.14,.91,.85,0x314752);
    part(0,1.04,-.23,2.58,.15,1.19,0xe4be89);
    part(0,1.34,-.57,.10,.48,.11,0x293f4b);
    part(0,1.60,-.56,1.09,.63,.09,0x22333e);
    part(0,1.60,-.50,.94,.48,.025,0x85bfbf);
    part(0,1.13,.04,.76,.04,.28,0x47616b);
    part(0,.64,.84,.76,.18,.76,0x364e58);
    part(0,1,.74,.64,.81,.50,chairs[i%chairs.length],true);
    part(0,1.60,.71,.49,.54,.47,skins[i%skins.length],true);
    part(0,1.78,.70,.50,.24,.49,0x423732,true);
    part(0,.91,1.09,.75,.62,.13,0x3a5360);
    for(const side of [-1,1])part(side*.31,1.08,.48,.18,.18,.49,chairs[i%chairs.length],true);
    return {id,hit,anchor:new THREE.Vector3(x,.12,z+1.51)};
  });
  for(const side of [-1,1]) {
    const x=side*(width/2-.5),z=-depth/2+.59;
    shape(x,.3,z,.55,.53,.55,0xd9c3a1);
    shape(x,.95,z,.70,1.12,.70,0x447866,true);
  }
  const points=seats.flatMap(s=>s.hit);
  const ray=new THREE.Raycaster();
  const canvas=renderer.domElement;
  canvas.setAttribute('aria-hidden','true');
  host.appendChild(canvas);
  function click(e:MouseEvent) {
    const b=canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2((e.clientX-b.left)/b.width*2-1,1-(e.clientY-b.top)/b.height*2),camera);
    const target=ray.intersectObjects(points,false)[0]?.object.userData.desk;
    if(target)pick(target);
  }
  canvas.addEventListener('click',click);
  function draw() {
    const w=host.clientWidth,h=host.clientHeight;
    if(!w||!h)return;
    const aspect=w/h, half=Math.max(depth*.49+1.25,(width*.53+1.4)/aspect);
    camera.left=-half*aspect;camera.right=half*aspect;camera.top=half;camera.bottom=-half;
    camera.updateProjectionMatrix();renderer.setSize(w,h,false);renderer.render(scene,camera);
    project(seats.map(s=>{const p=s.anchor.clone().project(camera);return {id:s.id,x:(p.x+1)*50,y:(1-p.y)*50};}));
  }
  const observer=new ResizeObserver(draw);observer.observe(host);draw();
  return ()=>{observer.disconnect();canvas.removeEventListener('click',click);canvas.remove();
    box.dispose();sphere.dispose();materials.forEach(m=>m.dispose());renderer.dispose();renderer.forceContextLoss();};
}
