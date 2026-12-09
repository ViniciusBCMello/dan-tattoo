'use strict';

// abre a pergunta indicada no endereço (#pergunta-12) depois de salvar
(() => {
  const alvo = location.hash && document.querySelector(location.hash);
  if (alvo && alvo.tagName === 'DETAILS') { alvo.open = true; alvo.scrollIntoView({ block: 'center' }); }
})();
