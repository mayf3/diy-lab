// 由 build_case_viewer.py 生成：G2-0 外壳查看器（勿手改）
const cv=document.getElementById('cv'),ctx=cv.getContext('2d');
const panel=document.getElementById('panel');
const DATA=typeof ASM_DATA!=='undefined'?ASM_DATA:{};
let visible={},rotX=-0.55,rotZ=0.55,zoom=1,NSCALE=1;
function norm(meshes){
  let mn=[1e9,1e9,1e9],mx=[-1e9,-1e9,-1e9];
  for(const k in meshes)for(const t of meshes[k].tris)for(let i=0;i<3;i++){
    const p=[t[i*3],t[i*3+1],t[i*3+2]];
    for(let a=0;a<3;a++){mn[a]=Math.min(mn[a],p[a]);mx[a]=Math.max(mx[a],p[a]);}
  }
  const c=[(mn[0]+mx[0])/2,(mn[1]+mx[1])/2,(mn[2]+mx[2])/2];
  const s=2/Math.max(mx[0]-mn[0],mx[1]-mn[1],mx[2]-mn[2]);
  NSCALE=s;
  for(const k in meshes){
    const z=meshes[k].z=[],nx=meshes[k].nx=[],ny=[],nz=[],tr=meshes[k].tris;
    for(const t of tr){
      const P=[];
      for(let i=0;i<3;i++){
        const x=(t[i*3]-c[0])*s,y=(t[i*3+1]-c[1])*s,zz=(t[i*3+2]-c[2])*s;
        P.push([x,y,zz]);
      }
      z.push((P[0][2]+P[1][2]+P[2][2])/3);
      const u=[P[1][0]-P[0][0],P[1][1]-P[0][1],P[1][2]-P[0][2]],
            v=[P[2][0]-P[0][0],P[2][1]-P[0][1],P[2][2]-P[0][2]];
      nx.push(u[1]*v[2]-u[2]*v[1]);ny.push(u[2]*v[0]-u[0]*v[2]);
      nz.push(u[0]*v[1]-u[1]*v[0]);
    }
    meshes[k].ny=ny;meshes[k].nz=nz;
  }
  return c;
}
const center=norm(DATA);
function render(){
  const dpr=devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
  if(cv.width!==Math.round(W*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle='#12131a';ctx.fillRect(0,0,W,H);
  const cx=W/2,cy=H/2,sc=Math.min(W,H)*0.42*zoom,cosX=Math.cos(rotX),sinX=Math.sin(rotX),
        cosZ=Math.cos(rotZ),sinZ=Math.sin(rotZ);
  const faces=[];
  for(const k in DATA){
    if(!visible[k])continue;
    const m=DATA[k],tr=m.tris,nx=m.nx,ny=m.ny,nz=m.nz||[];
    const rgb=[parseInt(m.color.slice(0,2),16),parseInt(m.color.slice(2,4),16),parseInt(m.color.slice(4,6),16)];
    for(let i=0;i<tr.length;i++){
      // 背面剔除：法线随视角旋转后朝向观察者（z2n>0）才绘制
      if(nz.length){
        const x1n=cosZ*nx[i]-sinZ*ny[i],y1n=sinZ*nx[i]+cosZ*ny[i];
        if(sinX*y1n+cosX*nz[i]<=0)continue;
      }
      const t=tr[i];
      if(typeof clip!=='undefined'&&clip.on&&(t[2]+t[5]+t[8])/3>clip.z)continue;const P=[];
      for(let j=0;j<3;j++){
        let x=(t[j*3]-center[0])*NSCALE,y=(t[j*3+1]-center[1])*NSCALE,zz=(t[j*3+2]-center[2])*NSCALE;
        let x1=cosZ*x-sinZ*y,y1=sinZ*x+cosZ*y;
        let y2=cosX*y1-sinX*zz,z2=sinX*y1+cosX*zz;
        P.push([cx+x1*sc,cy-y2*sc,z2]);
      }
      const depth=(P[0][2]+P[1][2]+P[2][2])/3;
      let nyr=sinZ*nx[i]+cosZ*ny[i];
      let shade=0.55+0.45*Math.abs(nyr)/(Math.hypot(nx[i],ny[i])+1e-9);
      faces.push({depth,p:P,c:rgb.map(v=>Math.max(0,Math.min(255,v*shade)))});
    }
  }
  faces.sort((a,b)=>a.depth-b.depth);
  for(const f of faces){
    ctx.fillStyle=`rgb(${f.c[0]|0},${f.c[1]|0},${f.c[2]|0})`;
    ctx.strokeStyle=ctx.fillStyle;ctx.lineWidth=0.6;
    ctx.beginPath();ctx.moveTo(f.p[0][0],f.p[0][1]);
    ctx.lineTo(f.p[1][0],f.p[1][1]);ctx.lineTo(f.p[2][0],f.p[2][1]);ctx.closePath();
    ctx.fill();ctx.stroke();
  }
}
for(const k in DATA){
  visible[k]=true;
  const b=document.createElement('button');b.textContent=DATA[k].label;
  b.onclick=()=>{visible[k]=!visible[k];b.classList.toggle('off');render();};
  panel.appendChild(b);
}
// 尺寸来源表 + 几何检查表（数据来自 dims.json / checks.json）

// ── G4-1：步骤动画（与验证器同源：shift + vector×t）──────────────────────
const STEPS=(typeof ASM_STEPS!=='undefined'?ASM_STEPS.steps:[])||[];
const STEPS_FOR_TABLE=STEPS;
let stepIdx=-1, stepT=1.0, playing=false, clip={on:false,z:30.0};
const COLOR_BAD='d64545';
function stepOffset(part){
  let dx=0,dy=0,dz=0;
  if(stepIdx>=0){
    const s=STEPS[stepIdx];
    const sh=(s.shift||{})[part];
    if(sh) dz+=sh;
    if(s.move && (s.move.of||[]).indexOf(part)>=0){
      const v=s.move.vector,t=stepT;
      dx+=v[0]*t;dy+=v[1]*t;dz+=v[2]*t;
    }
  }
  if(typeof exploded!=='undefined'&&exploded)dz+=(EXPLODE[part]||0);
  return [dx,dy,dz];
}
function applyAll(){
  for(const k in DATA){
    if(!ORIG[k])continue;
    const o=stepOffset(k);
    DATA[k].tris=ORIG[k].map(t2=>[t2[0]+o[0],t2[1]+o[1],t2[2]+o[2],
                                   t2[3]+o[0],t2[4]+o[1],t2[5]+o[2],
                                   t2[6]+o[0],t2[7]+o[1],t2[8]+o[2]]);
    let bad=false;
    if(stepIdx>=0){
      const s=STEPS[stepIdx];
      if(s.status==='collision' && s.worst_pair && s.worst_pair.indexOf(k)>=0) bad=true;
    }
    DATA[k].color = bad?COLOR_BAD:(DATA[k].baseColor||DATA[k].color);
  }
  norm(DATA); render();
}
for(const k in DATA){ DATA[k].baseColor=DATA[k].color; }
const sbar=document.createElement('div');
sbar.style.cssText='padding:10px 22px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#171926;border-top:1px solid #33364a';
STEPS.forEach((s,i)=>{
  const b=document.createElement('button');
  b.textContent=s.id+' '+s.name.slice(0,10);
  b.title=s.name+'（'+s.status+'）';
  b.onclick=()=>{stepIdx=i;stepT=0.0;sl.value=0;applyAll();};
  sbar.appendChild(b);
});
const sl=document.createElement('input');sl.type='range';sl.min='0';sl.max='100';sl.value='0';
sl.style.cssText='width:180px';
sl.oninput=()=>{if(stepIdx<0){stepIdx=Math.max(0,STEPS.length-1);}stepT=sl.value/100;applyAll();};
sbar.appendChild(sl);
const pb=document.createElement('button');pb.textContent='▶ 播放';
pb.onclick=()=>{if(stepIdx<0)stepIdx=0;playing=!playing;pb.textContent=playing?'⏸ 暂停':'▶ 播放';
  if(playing)playLoop();};
function playLoop(){
  if(!playing)return;
  stepT+=0.02; if(stepT>1){stepT=0;stepIdx=(stepIdx+1)%Math.max(1,STEPS.length);}
  sl.value=Math.round(stepT*100); applyAll();
  setTimeout(playLoop,40);
}
sbar.appendChild(pb);
const cb=document.createElement('label');cb.style.cssText='color:#9aa0b5;font-size:13px;display:flex;gap:6px;align-items:center';
cb.innerHTML='<input type="checkbox" id="clipchk"> 剖切（z 下限）';
sbar.appendChild(cb);
const cz=document.createElement('input');cz.type='range';cz.min='-5';cz.max='45';cz.value='30';
cz.style.cssText='width:140px';
cz.oninput=()=>{clip.z=parseFloat(cz.value);render();};
sbar.appendChild(cz);
document.body.insertBefore(sbar, document.getElementById('tables'));
setTimeout(()=>{const chk=document.getElementById('clipchk'); if(chk) chk.onchange=e=>{clip.on=e.target.checked;render();};},0);

(function(){
  const host=document.getElementById('tables');
  const D=ASM_DRAFT, C=ASM_CHECKS, M=C.measured||{};
  const rows=[]; const tr=c=>'<tr>'+c.join('')+'</tr>';
  const ch=D.stack_chain||{};
  const names={'floor':'底座地板面','dev_bottom_cmp':'DevKitC 底面元件','dev_board':'DevKitC 板',
    'header':'母排（8.5）','carrier':'载板（1.6）','switch_top':'轴顶','stub':'键帽 stub',
    'cap':'键帽','usb_opening':'USB 开孔','screw_tip':'螺丝尖端','insert':'M3×4×5 镶件'};
  let chain=tr(['<th>层（自下而上）</th><th>z 区间</th><th>数值</th>']);
  for(const k in ch){const c=ch[k];
    let v='',zr='';
    if(Array.isArray(c)){zr=Math.round(c[0]*10)/10+' → '+Math.round(c[1]*10)/10;} else {v=c;}
    chain+=tr(['<th>'+(names[k]||k)+'</th><td>'+zr+'</td><td>'+(v||'')+'</td>']);
  }
  chain+=tr(['<th>螺纹啮合</th><td></td><td>'+(ch.engagement||'')+' mm（≥3.5）</td>']);
  rows.push('<table><caption>G4-1 完整数字样机 · 高度链（DRAFT-UNFROZEN）</caption>'+chain+'</table>');

  let steps='<tr><th>步骤</th><th>状态</th><th>最大干涉 mm³</th><th>说明</th></tr>';
  for(const s of STEPS_FOR_TABLE){
    steps+=tr(['<th>'+s.id+' '+s.name+'</th>',
      "<td class='"+(s.status==='collision'?'warn':'ok')+"'>"+s.status+'</td>',
      '<td>'+(s.max_interference==null?0:s.max_interference)+'</td><td>'+(s.note||'')+'</td>']);
  }
  rows.push('<table><caption>逐步装配路径验证（0.5mm 保守采样；check_assembly.py v2 生成）</caption>'+steps+'</table>');

  let clr='<tr><th>接口</th><th>最小间隙 mm</th></tr>';
  for(const k in (M.min_clearance_mm||{})) clr+=tr(['<th>'+k+'</th><td>'+M.min_clearance_mm[k]+'</td>']);
  rows.push('<table><caption>关键最小间隙（STEP 实算）</caption>'+clr+'</table>');

  let tol='<tr><th>配合</th><th>名义</th><th>最坏情况</th><th>结论</th></tr>';
  const T=M.tolerance_tables||{};
  tol+=tr(['<th>键帽×键孔（每侧）</th>','<td>'+(T.keycap_side_clearance||{}).nominal_mm_per_side+'mm</td>','<td>'+(T.keycap_side_clearance||{}).worst_case_mm_per_side+'mm</td>','<td>'+(T.keycap_side_clearance||{}).verdict+'</td>']);
  tol+=tr(['<th>壳×底座托盘（每侧）</th>','<td>'+(T.body_pocket_clearance||{}).nominal_mm_per_side+'mm</td>','<td>'+(T.body_pocket_clearance||{}).worst_case_mm_per_side+'mm</td>','<td>'+(T.body_pocket_clearance||{}).verdict+'</td>']);
  tol+=tr(['<th>USB 插头对中裕量</th>','<td>'+(T.usb_plug_alignment||{}).nominal_margin_mm+'mm</td>','<td>公差和 '+(T.usb_plug_alignment||{}).tol_sum_contributors_mm+'mm</td>','<td>'+(T.usb_plug_alignment||{}).note+'</td>']);
  tol+=tr(['<th>螺丝位置堆叠</th>','<td>径向 '+(T.screw_position||{}).carrier_hole_radial_mm+'mm</td>','<td>位置误差 '+(T.screw_position||{}).position_error_worst_mm+'mm</td>','<td>'+(T.screw_position||{}).verdict+'</td>']);
  rows.push('<table><caption>最坏情况公差（公差为假设值，待厂家规范/实测）</caption>'+tol+'</table>');

  const MC=M.monte_carlo||{};
  rows.push('<table><caption>Monte Carlo（'+(MC.samples||0)+' 次；假设分布，非失效概率证据）</caption>'
    +tr(['<th>USB 对中失败率（假设）</th><td>'+(MC.usb_alignment_fail_rate!=null?(MC.usb_alignment_fail_rate*100).toFixed(1)+'%':'—')+'</td>'])
    +tr(['<th>键帽侧向过盈率（假设）</th><td>'+(MC.keycap_side_interference_rate!=null?(MC.keycap_side_interference_rate*100).toFixed(1)+'%':'—')+'</td>'])
    +tr(['<th>说明</th><td>'+(MC.assumption||'')+'</td>'])+'</table>');

  const DFA=M.dfa||{};
  rows.push('<table><caption>DFA 指标</caption>'
    +tr(['<th>零件数</th><td>'+DFA.part_count+'</td>'])
    +tr(['<th>紧固件</th><td>'+(DFA.fasteners||'')+'（'+(DFA.fastener_spec||'')+'）</td>'])
    +tr(['<th>装配步数 / 工具</th><td>'+(DFA.assembly_steps||'')+' 步 / '+(DFA.tool||'')+'</td>'])
    +tr(['<th>插装方向</th><td>'+((DFA.insertion_directions||[]).join(' '))+'</td>'])+'</table>');

  const MO=M.mount_option_comparison||{};
  const ov=MO.over_mount||{};
  rows.push('<table><caption>上下装方案对比</caption>'
    +tr(['<th>下装（本方案）</th><td>'+(MO.under_mount||'')+'</td>'])
    +tr(['<th>上装</th><td>判定：'+(ov.verdict||'')+'；与键区重叠 '+(ov.switch_conflict_mm3||0)+'mm³，板顶 z='+(ov.dev_top_z||'')+'（内腔顶 30）</td>'])
    +tr(['<th>反插风险</th><td>'+(M.reverse_insert_note||'')+'</td>'])+'</table>');

  host.innerHTML=rows.join('');
})();
// 爆炸视图（G4-1 分层）
let exploded=false;
const ORIG={}; for(const k in DATA){ ORIG[k]=DATA[k].tris.map(r=>r.slice()); }
const xb=document.createElement('button'); xb.textContent='爆炸视图';
xb.onclick=()=>{ exploded=!exploded; applyAll(); };
panel.appendChild(xb);
let drag=null;
cv.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY};cv.setPointerCapture(e.pointerId);});
cv.addEventListener('pointermove',e=>{if(!drag)return;
  rotZ+=(e.clientX-drag.x)*0.011;rotX+=(e.clientY-drag.y)*0.011;
  rotX=Math.max(-1.4,Math.min(1.4,rotX));drag={x:e.clientX,y:e.clientY};render();});
cv.addEventListener('pointerup',()=>drag=null);
cv.addEventListener('wheel',e=>{e.preventDefault();
  zoom=Math.max(0.4,Math.min(4,zoom*(e.deltaY<0?1.12:0.9)));render();},{passive:false});
addEventListener('resize',render);
render();
