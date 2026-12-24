/* Local GPA only. Cumulative projection uses the existing account quota. */
(() => {
  'use strict';
  const form=document.getElementById('cw-cgpa-r141'); if (!form) return;
  const scale=form.elements.scale, out=document.getElementById('cw-local-gpa');
  const grades=[...form.querySelectorAll('[data-credit]')];
  const tables={5:{A:5,B:4,C:3,D:2,E:1,F:0},4:{A:4,B:3,C:2,D:1,F:0}};
  function update() {
    const table=tables[scale.value]; let credits=0,points=0;
    form.elements.previous.max=scale.value;
    for (const select of grades) {
      const e=[...select.options].find(o=>o.value==='E');if(e)e.disabled=scale.value==='4';
      if(select.value && !Object.hasOwn(table,select.value))select.value='';
      const n=Number(select.dataset.credit);
      if (Object.hasOwn(table,select.value) && Number.isInteger(n) && n>0 && n<=100) { credits+=n; points+=n*table[select.value]; }
    }
    out.textContent=credits?`Local semester GPA: ${(points/credits).toFixed(2)} (${credits} units)`:'Select grades for a local semester GPA.';
  }
  form.addEventListener('change',update); update();
})();
