// The original topic directory also hosted Power Grammar. Preserve its shared links.
(() => {
  function followPowerGrammarLink() {
    const hash = location.hash;
    if (/^#power-grammar(?:-(?:set-)?[0-9]+)?$/.test(hash)) {
      const exercise = hash === '#power-grammar' ? '' : hash;
      location.replace('power-grammar.html' + location.search + exercise);
    }
  }
  followPowerGrammarLink();
  window.addEventListener('hashchange', followPowerGrammarLink);
})();
