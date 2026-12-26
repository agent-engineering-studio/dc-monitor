/* Rimando dal vecchio indirizzo «Dati aperti» (issue #128): i segnali della mappa vanno alla wiki, il resto al Manifesto.
   Gli indirizzi sono scritti nella pagina; dall'ancora si tiene solo un segnale conosciuto. */
(function () {
  const to = document.documentElement.dataset, hash = location.hash;
  const signal = /^#gap-(sottostimato|smentito|combustione|aria|cieco)$/.test(hash);
  location.replace(signal || hash === "#criticita" ? to.signals + (signal ? hash : "") : to.manifesto);
})();
