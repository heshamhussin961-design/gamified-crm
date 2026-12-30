// Expo SecureStore on native devices. Only JSON for the outstanding receipt is retained.
const secure=require('expo-secure-store');
// A single JS runtime can have overlapping requests during a remount or logout.
// Serialize the complete read/compare/write per operator, even across hook instances.
const pending=new Map();
module.exports=function storage(operation,scope,value,_token,signal) {
  const previous=pending.get(scope)||Promise.resolve();
  const operationDone=previous.then(()=>apply(operation,scope,value,signal));
  function release() {
    if (pending.get(scope)===released) pending.delete(scope);
  }
  const released=operationDone.then(release,release);
  pending.set(scope,released);
  return operationDone;
};

async function apply(operation,scope,value,signal) {
  const key='barq360.receipt.v1.'+scope;
  const old=await secure.getItemAsync(key);
  if(operation==='read') return old;
  if(operation==='save') {
    if(old!==null && old!==value) return false;
    if(old===null) await secure.setItemAsync(key,value);
    return true;
  }
  if(operation!=='remove'||(old!==null && old!==value)) return false;
  // The user can leave while a queued cleanup waits for SecureStore. Do not
  // start a delete on behalf of a cancelled reconciliation or confirmation.
  if(signal?.aborted) return false;
  if(old!==null) await secure.deleteItemAsync(key);
  return true;
}
