const assert=require('node:assert/strict');
const vm=require('node:vm');
const {installStallProbe}=require('./stall-probe.cjs');
let now=0,tick;
const context=vm.createContext({window:{},performance:{now:()=>now},setInterval:fn=>{tick=fn;}});
vm.runInContext('('+installStallProbe.toString()+')()',context);
now=2000;context.window.__beginStallProbe(); // Prior screen finished a long task.
now=2100;tick();assert.equal(context.window.__stalls.length,0);
context.window.__beginStallProbe();
now=4400;tick();assert.equal(context.window.__stalls[0],2200); // Current screen really freezes.
context.window.__beginStallProbe();
now=4500;tick();assert.equal(context.window.__stalls.length,0);
console.log('Screen boundary isolation and real 2200ms stall detection passed');
