/* A screen measurement starts with a fresh clock, not the previous screen's tick. */
function installStallProbe() {
  let last = performance.now();
  window.__stalls = [];
  window.__beginStallProbe = () => {
    last = performance.now();
    window.__stalls = [];
  };
  setInterval(() => {
    const now = performance.now();
    const delay = now - last - 100;
    if (delay > 250) window.__stalls.push(Math.round(delay));
    last = now;
  }, 100);
}
module.exports = { installStallProbe };
