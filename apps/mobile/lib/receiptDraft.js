// One outstanding synthetic receipt per product/operator. Never store login or contact data.
function validateDraft(item) {
  if (!item || Object.keys(item).sort().join() !== 'amountMinor,customerId,customerRef,reference' ||
      !Number.isSafeInteger(item.amountMinor) || item.amountMinor <= 0 || item.amountMinor > 999999999999 ||
      !Number.isSafeInteger(item.customerId) || item.customerId < 1 ||
      typeof item.reference !== 'string' || !/^[A-Z0-9][A-Z0-9._/-]{2,63}$/.test(item.reference) ||
      typeof item.customerRef !== 'string' || !/^[A-Z0-9][A-Z0-9_-]{0,31}$/.test(item.customerRef)) {
    throw Error('Check the local draft');
  }
  return item;
}

function receiptDraft(product, login, storage) {
  const scope=product+'.'+login.operator;
  if (!/^(company|estate)\.[AB][12]$/.test(scope) || login.operator[0]!==login.workspace)
    throw Error('Unknown local operator');
  const read=async()=>{
    const raw=await storage('read',scope,null,login.token);
    return raw==null ? null : validateDraft(JSON.parse(raw));
  };
  return {
    read,
    async save(action, customers) {
      const customer=customers.find(c=>c.id===action.customerId);
      const data=validateDraft({customerId:action.customerId,amountMinor:action.amountMinor,
        reference:action.reference,customerRef:customer?.reference});
      if (!await storage('save',scope,JSON.stringify(data),login.token)) throw Error('Review existing draft');
      return data;
    },
    async clear(data,signal) {
      if (!await storage('remove',scope,JSON.stringify(validateDraft(data)),login.token,signal))
        throw Error('Draft has changed');
    },
    async reconcile(customers, signal) {
      const data=await read();
      // A native read can finish after logout, remount, or the request deadline.
      // Defer cleanup until an active session can confirm the receipt again.
      if (signal?.aborted) throw Error('Lab reconciliation cancelled');
      if (!data) return null;
      const customer=customers.find(c=>c.id===data.customerId && c.reference===data.customerRef);
      if (customer?.payments?.some(p=>p.reference===data.reference && p.amountMinor===data.amountMinor)) {
        await this.clear(data,signal);
        return null;
      }
      return data;
    },
  };
}
module.exports={receiptDraft};
