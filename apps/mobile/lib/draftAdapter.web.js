// Only the dedicated desktop lab provides this encrypted local store.
module.exports=typeof window.barqDraft==='function' ? (...args)=>window.barqDraft(...args) : null;
