const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.main-nav');

menuButton?.addEventListener('click', () => {
  const isOpen = nav.classList.toggle('open');
  menuButton.setAttribute('aria-expanded', String(isOpen));
  menuButton.setAttribute('aria-label', isOpen ? 'Fechar menu' : 'Abrir menu');
});

nav?.querySelectorAll('a').forEach(link => {
  link.addEventListener('click', () => {
    nav.classList.remove('open');
    menuButton?.setAttribute('aria-expanded', 'false');
  });
});

const searchForm = document.querySelector('#site-search');
const searchInput = document.querySelector('#search-input');
const feedback = document.querySelector('#search-feedback');

searchForm?.addEventListener('submit', event => {
  event.preventDefault();
  const term = searchInput.value.trim();
  if (!term) {
    feedback.textContent = 'Digite um tema, bairro, rua ou assunto para iniciar a busca.';
    searchInput.focus();
    return;
  }
  feedback.textContent = 'A busca integrada ainda está em preparação. Enquanto isso, consulte as fontes oficiais abaixo.';
  document.querySelector('#fontes').scrollIntoView({ behavior: 'smooth', block: 'start' });
});