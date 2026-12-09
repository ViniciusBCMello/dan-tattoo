'use strict';

// ── modal ────────────────────────────────────────────────────
const modal      = document.getElementById('img-modal');
const modalImg   = document.getElementById('modal-img');
const modalClose = document.getElementById('modal-close');
const modalPrev  = document.getElementById('modal-prev');
const modalNext  = document.getElementById('modal-next');

let galeria  = [];
let indexAtual = 0;

function openModal(src, alt, index) {
  // monta lista de todas as imagens visíveis no grid
  galeria = Array.from(
    document.querySelectorAll('.gallery-item img')
  ).map(img => ({ src: img.src, alt: img.alt }));

  indexAtual = (index !== undefined) ? index : 0;
  renderModal();
  modal.classList.add('open');
  document.body.style.overflow = 'hidden';
}

function renderModal() {
  const item = galeria[indexAtual];
  if (!item) return;
  modalImg.style.opacity = '0';
  setTimeout(() => {
    modalImg.src = item.src;
    modalImg.alt = item.alt || '';
    modalImg.style.opacity = '1';
  }, 100);

  if (modalPrev) modalPrev.style.opacity = indexAtual === 0 ? '0.2' : '1';
  if (modalNext) modalNext.style.opacity = indexAtual === galeria.length - 1 ? '0.2' : '1';
}

function closeModal() {
  modal.classList.remove('open');
  document.body.style.overflow = '';
}

function prevImg() {
  if (indexAtual > 0) { indexAtual--; renderModal(); }
}

function nextImg() {
  if (indexAtual < galeria.length - 1) { indexAtual++; renderModal(); }
}

if (modal) {
  modalClose.addEventListener('click', closeModal);
  modal.addEventListener('click', e => {
    if (e.target === modal) closeModal();
  });
  if (modalPrev) modalPrev.addEventListener('click', prevImg);
  if (modalNext) modalNext.addEventListener('click', nextImg);

  // teclado
  document.addEventListener('keydown', e => {
    if (!modal.classList.contains('open')) return;
    if (e.key === 'Escape')     closeModal();
    if (e.key === 'ArrowLeft')  prevImg();
    if (e.key === 'ArrowRight') nextImg();
  });

  // swipe mobile
  let touchStartX = 0;
  modal.addEventListener('touchstart', e => {
    touchStartX = e.changedTouches[0].clientX;
  }, { passive: true });
  modal.addEventListener('touchend', e => {
    const dx = e.changedTouches[0].clientX - touchStartX;
    if (Math.abs(dx) > 50) {
      dx < 0 ? nextImg() : prevImg();
    }
  }, { passive: true });
}

// atribuir index a cada gallery-item ao carregar
document.querySelectorAll('.gallery-item').forEach((item, i) => {
  item.addEventListener('click', () => {
    const img = item.querySelector('img');
    if (img) openModal(img.src, img.alt, i);
  });
});
