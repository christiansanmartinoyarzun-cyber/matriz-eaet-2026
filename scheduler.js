/* ============================================================
   EAET 2026 · Generador automático de la matriz de puestos
   Asignación día a día con reparto balanceado (fair-share),
   evaluaciones progresivas e interladas por estudiante.
   ============================================================ */

// --- Definición de módulos (editable) ---
const MODULES = [
  { id:'FAM',  label:'Familiarización U.A.',              practices:1,  hasEval:false, rotate:false, pair:false,
    puestos:['FAMILIARIZACIÓN U.A.'] },
  { id:'PAS',  label:'Pasajeros y equipaje de mano',      practices:13, hasEval:true,  rotate:true,  pair:true,
    puestos:['NACIONAL ORIENTE','NACIONAL PONIENTE','INTERNACIONAL','TRANSBORDO','PROVEEDORES ORIENTE','PROVEEDORES PONIENTE'] },
  { id:'CTRL', label:'Control y monitoreo',               practices:2,  hasEval:true,  rotate:true,  pair:false,
    puestos:['FISCA T1','FISCA T2'] },
  { id:'PCA',  label:'Inspección de personas y vehículos',practices:2,  hasEval:true,  rotate:true,  pair:false,
    puestos:['PCA 1','PCA 4','PCA 5'] },
  { id:'CAR',  label:'Carga',                             practices:2,  hasEval:true,  rotate:false, pair:false,
    puestos:['CARGA'] },
  { id:'BHS',  label:'Equipaje de bodega (BHS)',          practices:2,  hasEval:true,  rotate:true,  pair:false,
    puestos:['NIVEL 2','OVERSIZE','CBRA T1','CBRA PONIENTE T2','AVI T2','OSR T2'] },
  { id:'EJE',  label:'Ejercicios prácticos',              practices:1,  hasEval:true,  rotate:false, pair:false,
    puestos:['EJERCICIOS PRÁCTICOS'] },
];
const MOD = Object.fromEntries(MODULES.map(m=>[m.id,m]));

const TOTAL_PRACTICES = MODULES.reduce((s,m)=>s+m.practices,0);      // 23 (incluye FAM)
const EVAL_MODULES     = MODULES.filter(m=>m.hasEval).map(m=>m.id);  // 6
const TOTAL_TURNS      = TOTAL_PRACTICES + EVAL_MODULES.length;      // 29

// --- Parámetros de programación (editables) ---
const CFG = {
  ejeStart: 3,        // Ejercicios prácticos no antes de este turno (idx base-1)
  earliestEval: 4,    // ninguna prueba antes de este turno
  evalLead: 2,        // procura terminar las pruebas de cada módulo N días antes del final
  pasFinishStart: 22, // 1ers estudiantes terminan las prácticas de Pasajeros en este turno
  pasFinishSpread: 6, // los demás se escalonan en esta cantidad de turnos (22..28)
};

// --- Calendario día-día-libre-libre (2 on / 2 off) ---
function workDates(startISO, n){
  const out=[]; const d=new Date(startISO+'T00:00:00'); let on=0;
  while(out.length<n){
    out.push(new Date(d)); on++;
    if(on===2){ d.setDate(d.getDate()+3); on=0; } else d.setDate(d.getDate()+1);
  }
  return out;
}
function fmtDate(dt){
  const dias=['DOM','LUN','MAR','MIÉ','JUE','VIE','SÁB'];
  const p=x=>String(x).padStart(2,'0');
  return `${dias[dt.getDay()]} ${p(dt.getDate())}-${p(dt.getMonth()+1)}`;
}

const mod=(a,b)=>((a%b)+b)%b;

function puestoFor(m, i, turn, visitNo){
  const P=m.puestos, p=P.length;
  if(m.pair){ return `${P[mod(i+turn,p)]} / ${P[mod(i+turn+3,p)]}`; }
  if(!m.rotate) return P[0];
  return P[mod(i+visitNo+turn, p)];
}

// Reparto entero por resto mayor (Σ = total)
function largestRemainder(weights, total){
  const sum=weights.reduce((a,b)=>a+b,0)||1;
  const raw=weights.map(w=>w/sum*total);
  const base=raw.map(x=>Math.floor(x));
  let left=total-base.reduce((a,b)=>a+b,0);
  const order=raw.map((x,i)=>[x-base[i],i]).sort((a,b)=>b[0]-a[0]);
  for(let k=0;k<left;k++) base[order[k%order.length][1]]++;
  return base;
}

// --- Motor principal ---
function generateMatrix(students){
  const N=students.length;
  const grid=students.map(()=>new Array(TOTAL_TURNS).fill(null));

  // Estado por estudiante
  const pracRem=students.map(()=>{const o={};MODULES.forEach(m=>o[m.id]=m.practices);o.FAM=0;return o;});
  const evalPend=students.map(()=>{const o={};EVAL_MODULES.forEach(id=>o[id]=true);return o;});
  const visit=students.map(()=>({}));      // conteo de prácticas por módulo (para etiqueta)

  // Turno 1 (idx 0): Familiarización para todos
  for(let i=0;i<N;i++){ grid[i][0]={text:MOD.FAM.label,mod:'FAM',evalT:false}; }

  const practiceMods=MODULES.filter(m=>m.id!=='FAM').map(m=>m.id); // PAS,CTRL,PCA,CAR,BHS,EJE
  const smallMods=['CTRL','PCA','CAR','BHS','EJE'];
  // Cada estudiante tiene un ORDEN de foco distinto entre los módulos chicos → escalona los términos
  const smallPriority=students.map((_,i)=>smallMods.map((_,k)=>smallMods[mod(k+i,smallMods.length)]));
  const focusRank=(i,id)=>{const r=smallPriority[i].indexOf(id);return r<0?99:r;};
  // DEADLINE (turno) para terminar las 13 prácticas de PAS, escalonado por estudiante (≈T18..T27)
  // → sus pruebas de PAS caen en turnos distintos y no se amontonan el último día.
  const nP=MOD.PAS.practices;
  const pasFinish=students.map((_,i)=>CFG.pasFinishStart+Math.round(CFG.pasFinishSpread*(i/Math.max(1,N-1))));

  for(let t=1;t<TOTAL_TURNS;t++){                 // turnos 2..29 (idx 1..28)
    const turnNo=t+1;
    const remainingDays=TOTAL_TURNS-t;            // días que faltan (incluye este)

    // Unidades pendientes globales por módulo
    const remUnits={}, remEvalElig={};
    practiceMods.forEach(id=>{remUnits[id]=0;remEvalElig[id]=0;});
    for(let i=0;i<N;i++){
      practiceMods.forEach(id=>{
        remUnits[id]+=pracRem[i][id];
        if(evalPend[i][id]) remUnits[id]+=1;
        if(evalPend[i][id] && pracRem[i][id]===0) remEvalElig[id]+=1;
      });
    }

    // Metas del día por módulo (fair-share) y sub-meta de evaluaciones
    const ids=practiceMods;
    const target=Object.fromEntries(ids.map((id,k)=>[id,0]));
    largestRemainder(ids.map(id=>remUnits[id]), N).forEach((v,k)=>target[ids[k]]=v);
    const evalTarget={};
    ids.forEach(id=>{
      const canEval=turnNo>=CFG.earliestEval;
      // pacing algo agresivo: intenta vaciar las pruebas elegibles unos días antes del final
      let et=canEval?Math.ceil(remEvalElig[id]/Math.max(1,remainingDays-CFG.evalLead)):0;
      et=Math.min(et,remEvalElig[id]);
      evalTarget[id]=Math.max(0,et);
    });

    const assigned=new Array(N).fill(null);
    const dayCount=Object.fromEntries(ids.map(id=>[id,0]));   // carga en vivo del día

    // Elegibilidad
    const canPractice=(i,id)=> pracRem[i][id]>0 && (id!=='EJE' || turnNo>=CFG.ejeStart);
    const canEvalNow =(i,id)=> evalPend[i][id] && pracRem[i][id]===0 && turnNo>=CFG.earliestEval;

    // Urgencia: unidades restantes del estudiante / días restantes
    const remUnitsOf=i=>{let s=0;practiceMods.forEach(id=>{s+=pracRem[i][id]+(evalPend[i][id]?1:0);});return s;};
    const orderStud=[...Array(N).keys()].sort((a,b)=>remUnitsOf(b)-remUnitsOf(a));

    // Paso 0 — DEADLINE de PAS: fuerza PAS a quien DEBE hacerlo hoy para no pasarse de su fecha.
    // Va primero para que un módulo chico no le "robe" el turno y termine amontonando pruebas de PAS al final.
    {
      const daysToDeadline=i=>pasFinish[i]-turnNo+1;
      orderStud.filter(i=>assigned[i]===null && canPractice(i,'PAS') && pracRem[i].PAS>=daysToDeadline(i))
               .forEach(i=>{assigned[i]='P:PAS';dayCount.PAS++;});
    }

    // Paso 1 — Evaluaciones (repartidas): prioriza a quien lleva más pruebas pendientes
    ids.forEach(id=>{
      let cap=evalTarget[id]; if(cap<=0) return;
      const elig=orderStud.filter(i=>assigned[i]===null && canEvalNow(i,id))
        .sort((a,b)=>{const ea=EVAL_MODULES.filter(m=>evalPend[a][m]&&pracRem[a][m]===0).length,
                            eb=EVAL_MODULES.filter(m=>evalPend[b][m]&&pracRem[b][m]===0).length;return eb-ea;});
      for(let k=0;k<elig.length && cap>0;k++){ assigned[elig[k]]='E:'+id; dayCount[id]++; cap--; }
    });

    // Paso 2a — Prácticas de módulos CHICOS hacia la meta, priorizando a quien los tiene en su FOCO
    // (así cada estudiante avanza un módulo chico a la vez y los términos se escalonan → pruebas repartidas)
    smallMods.forEach(id=>{
      let cap=target[id]-dayCount[id]; if(cap<=0) return;
      const elig=orderStud.filter(i=>assigned[i]===null && canPractice(i,id))
        .sort((a,b)=>(focusRank(a,id)-focusRank(b,id))||(pracRem[a][id]-pracRem[b][id]));
      for(let k=0;k<elig.length && cap>0;k++){ assigned[elig[k]]='P:'+id; dayCount[id]++; cap--; }
    });
    // Paso 2b — PAS: completa la meta del día con el resto, priorizando a los más atrasados a su ritmo
    {
      let cap=target.PAS-dayCount.PAS;
      if(cap>0){
        const pasDeficit=i=>{const done=nP-pracRem[i].PAS;
          const req=nP*Math.min(1,(turnNo-1)/Math.max(1,pasFinish[i]-1));return req-done;};
        const elig=orderStud.filter(i=>assigned[i]===null && canPractice(i,'PAS'))
                            .sort((a,b)=>pasDeficit(b)-pasDeficit(a));
        for(let k=0;k<elig.length && cap>0;k++){ assigned[elig[k]]='P:PAS'; dayCount.PAS++; cap--; }
      }
    }

    // Paso 3 — Fallback: rellena al puesto MENOS cargado que el estudiante aún necesite
    for(const i of orderStud){
      if(assigned[i]!==null) continue;
      // práctica pendiente en el puesto menos cargado (evita EJE temprano si hay alternativa)
      let best=null,bestLoad=Infinity;
      for(const id of practiceMods){
        if(pracRem[i][id]>0 && (id!=='EJE'||turnNo>=CFG.ejeStart) && dayCount[id]<bestLoad){best=id;bestLoad=dayCount[id];}
      }
      if(best){assigned[i]='P:'+best;dayCount[best]++;continue;}
      for(const id of practiceMods){ if(pracRem[i][id]>0){assigned[i]='P:'+id;dayCount[id]++;best=id;break;} }
      if(assigned[i]!==null) continue;
      // sin prácticas: evaluación elegible en el puesto menos cargado
      let bId=null,bL=Infinity;
      for(const id of EVAL_MODULES){ if(canEvalNow(i,id)&&dayCount[id]<bL){bId=id;bL=dayCount[id];} }
      if(bId){assigned[i]='E:'+bId;dayCount[bId]++;continue;}
      for(const id of EVAL_MODULES){ if(evalPend[i][id] && pracRem[i][id]===0){assigned[i]='E:'+id;dayCount[id]++;break;} }
    }

    // Escribir celdas y actualizar estado
    for(let i=0;i<N;i++){
      const a=assigned[i]; if(!a){ grid[i][t]={text:'—',mod:'',evalT:false}; continue; }
      const [kind,id]=a.split(':'); const m=MOD[id];
      if(kind==='E'){
        let pu;
        if(m.pair){const P=m.puestos,p=P.length;pu=`${P[mod(i,p)]} / ${P[mod(i+3,p)]}`;}
        else if(m.rotate) pu=m.puestos[mod(i+t,m.puestos.length)];
        else pu=m.puestos[0];
        grid[i][t]={text:`${pu} (PRUEBA)`,mod:id,evalT:true};
        evalPend[i][id]=false;
      } else {
        visit[i][id]=(visit[i][id]||0)+1; const v=visit[i][id];
        const pu=puestoFor(m,i,t,v);
        grid[i][t]={text:`${v}. ${pu}`,mod:id,evalT:false};
        pracRem[i][id]--;
      }
    }
  }
  return grid;
}

// --- Validación + métricas de balance ---
function validate(grid){
  const issues=[]; const N=grid.length;
  grid.forEach((row,i)=>{
    const prac={},evalTurn={},lastPrac={};
    row.forEach((c,t)=>{
      if(!c||!c.mod){issues.push(`Estudiante ${i+1}: turno ${t+1} sin asignar`);return;}
      if(c.evalT) evalTurn[c.mod]=t; else {prac[c.mod]=(prac[c.mod]||0)+1; lastPrac[c.mod]=t;}
    });
    MODULES.forEach(m=>{
      if((prac[m.id]||0)!==m.practices) issues.push(`Estudiante ${i+1}: ${m.label} ${prac[m.id]||0}/${m.practices} prácticas`);
      if(m.hasEval){
        if(evalTurn[m.id]===undefined) issues.push(`Estudiante ${i+1}: falta evaluación de ${m.label}`);
        else if(evalTurn[m.id]<=(lastPrac[m.id]??-1)) issues.push(`Estudiante ${i+1}: evaluación de ${m.label} antes de terminar prácticas`);
      }
    });
  });

  // Métricas de carga diaria por módulo (turnos 2..29) y dispersión de pruebas
  const load={}; const evalDays={};
  MODULES.forEach(m=>{load[m.id]=[];evalDays[m.id]=new Set();});
  for(let t=1;t<TOTAL_TURNS;t++){
    const c={}; MODULES.forEach(m=>c[m.id]=0);
    grid.forEach(row=>{const cell=row[t]; if(cell&&cell.mod){c[cell.mod]++; if(cell.evalT)evalDays[cell.mod].add(t);}});
    MODULES.forEach(m=>load[m.id].push(c[m.id]));
  }
  const stats=MODULES.filter(m=>m.id!=='FAM').map(m=>{
    const arr=load[m.id];const nz=arr.filter(x=>x>0);
    const avg=nz.length?nz.reduce((a,b)=>a+b,0)/nz.length:0;
    return {id:m.id,label:m.label,min:Math.min(...nz,0),max:Math.max(...arr),avg:Math.round(avg*10)/10,
            evalDays:evalDays[m.id].size};
  });
  return { ok:issues.length===0, issues, stats };
}

if(typeof window!=='undefined'){
  window.EAET={MODULES,MOD,TOTAL_TURNS,TOTAL_PRACTICES,CFG,workDates,fmtDate,generateMatrix,validate};
}
