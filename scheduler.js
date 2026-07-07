/* ============================================================
   EAET 2026 · Generador automático de la matriz de puestos
   Lógica de rotación + bloqueo estricto de evaluaciones.
   ============================================================ */

// --- Definición de módulos (editable) ---
// practices = turnos prácticos ; hasEval = si tiene turno de evaluación (PRUEBA)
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

// Nº total de turnos = suma de prácticas + nº de módulos con evaluación
const TOTAL_PRACTICES = MODULES.reduce((s,m)=>s+m.practices,0);           // 23
const EVAL_MODULES     = MODULES.filter(m=>m.hasEval).map(m=>m.id);        // 6
const TOTAL_TURNS      = TOTAL_PRACTICES + EVAL_MODULES.length;            // 29

// --- Calendario día-día-libre-libre (2 on / 2 off) ---
function workDates(startISO, n){
  const out=[]; const d=new Date(startISO+'T00:00:00'); let on=0;
  while(out.length<n){
    out.push(new Date(d));
    on++;
    if(on===2){ d.setDate(d.getDate()+3); on=0; }   // trabaja 2, libra 2
    else       d.setDate(d.getDate()+1);
  }
  return out;
}
function fmtDate(dt){
  const dias=['DOM','LUN','MAR','MIÉ','JUE','VIE','SÁB'];
  const p=x=>String(x).padStart(2,'0');
  return `${dias[dt.getDay()]} ${p(dt.getDate())}-${p(dt.getMonth()+1)}`;
}

// --- Secuencia canónica de prácticas (turnos 1..22, sin contar Familiarización) ---
// Distribuye los módulos "especiales" (no-PAS) de forma pareja y rellena con PAS.
function buildPracticeSequence(){
  const specials=[];
  // 2 de cada uno de CTRL,PCA,CAR,BHS + 1 EJE, intercalados para no repetir seguido
  const pools = { CTRL:2, PCA:2, CAR:2, BHS:2, EJE:1 };
  const order = ['CTRL','PCA','CAR','BHS','EJE','CTRL','PCA','CAR','BHS'];
  order.forEach(id=>{ if(pools[id]>0){ specials.push(id); pools[id]--; } });

  const len = TOTAL_PRACTICES - MOD.FAM.practices; // 22
  const seq = new Array(len).fill('PAS');
  const nSp = specials.length;                     // 9
  for(let k=0;k<nSp;k++){
    const pos = Math.round(k*len/nSp);
    seq[Math.min(pos,len-1)] = specials[k];
  }
  return seq; // longitud 22
}

const mod = (a,b)=>((a%b)+b)%b;

// --- Asignación de puesto(s) para una visita ---
function puestoFor(m, studentIdx, turn, visitNo){
  const P=m.puestos, p=P.length;
  if(m.pair){
    const a = P[mod(studentIdx+turn, p)];
    const b = P[mod(studentIdx+turn+3, p)];
    return `${a} / ${b}`;
  }
  if(!m.rotate) return P[0];
  return P[mod(studentIdx+visitNo+turn, p)];
}

// --- Genera la matriz para una lista de estudiantes ---
function generateMatrix(students){
  const seq = buildPracticeSequence();       // turnos 1..22
  const L = seq.length;                       // 22
  const grid = students.map(()=>new Array(TOTAL_TURNS).fill(null));
  const visitCount = students.map(()=>({}));  // conteo de visitas prácticas por módulo

  students.forEach((st,i)=>{
    // Turno 0: Familiarización (todos)
    grid[i][0] = { text: MOD.FAM.label, mod:'FAM', evalT:false };

    // Turnos 1..22: prácticas (cuadrado latino desplazado por estudiante)
    for(let t=1;t<=L;t++){
      const id = seq[ mod(t-1 + i, L) ];
      const m = MOD[id];
      visitCount[i][id] = (visitCount[i][id]||0)+1;
      const v = visitCount[i][id];
      const pu = puestoFor(m, i, t, v);
      grid[i][t] = { text:`${v}. ${pu}`, mod:id, evalT:false };
    }

    // Turnos 23..28: evaluaciones (una por turno, orden rotado por estudiante)
    const evOrder = EVAL_MODULES.map((_,k)=>EVAL_MODULES[mod(k+i, EVAL_MODULES.length)]);
    evOrder.forEach((id,k)=>{
      const m = MOD[id];
      const turn = TOTAL_PRACTICES + k;   // 23..28
      let pu;
      if(m.pair){
        const P=m.puestos,p=P.length;
        pu = `${P[mod(i,p)]} / ${P[mod(i+3,p)]}`;
      } else if(m.rotate){
        pu = m.puestos[mod(i+k, m.puestos.length)];
      } else pu = m.puestos[0];
      grid[i][turn] = { text:`${pu} (PRUEBA)`, mod:id, evalT:true };
    });
  });

  return grid;
}

// --- Validación: cada estudiante completa todo y las pruebas van al final ---
function validate(grid){
  const issues=[];
  grid.forEach((row,i)=>{
    const counts={}; let firstEvalTurn=99, lastPracTurn=-1;
    row.forEach((c,t)=>{
      if(!c){ issues.push(`Estudiante ${i+1}: celda vacía en turno ${t+1}`); return; }
      counts[c.mod]=(counts[c.mod]||0)+(c.evalT?0:1);
      if(c.evalT) firstEvalTurn=Math.min(firstEvalTurn,t);
      else        lastPracTurn=Math.max(lastPracTurn,t);
    });
    MODULES.forEach(m=>{
      if((counts[m.id]||0)!==m.practices)
        issues.push(`Estudiante ${i+1}: ${m.label} tiene ${counts[m.id]||0}/${m.practices} prácticas`);
    });
    if(firstEvalTurn<=lastPracTurn)
      issues.push(`Estudiante ${i+1}: una evaluación quedó antes de terminar sus prácticas`);
  });
  // Regla estricta de grupo: ninguna prueba antes de que TODOS terminen las prácticas
  let groupLastPractice=-1, groupFirstEval=99;
  grid.forEach(row=>row.forEach((c,t)=>{
    if(!c) return;
    if(c.evalT) groupFirstEval=Math.min(groupFirstEval,t);
    else groupLastPractice=Math.max(groupLastPractice,t);
  }));
  const gatingOK = groupFirstEval>groupLastPractice;
  if(!gatingOK) issues.push('Bloqueo de grupo: hay pruebas antes de que todo el grupo termine las prácticas');
  return { ok:issues.length===0, issues, gatingOK, groupLastPractice, groupFirstEval };
}

if(typeof window!=='undefined'){
  window.EAET = { MODULES, MOD, TOTAL_TURNS, TOTAL_PRACTICES, workDates, fmtDate, generateMatrix, validate };
}
