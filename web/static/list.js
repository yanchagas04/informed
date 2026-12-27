// Segurar o dedo em uma notícia da lista abre uma prévia no meio da tela; soltar fecha.
// Sem JavaScript, o toque continua abrindo a notícia.
const HOLD_MS = 350;
const SLOP = 10; // quanto o dedo pode se mexer antes de virar rolagem, em px

const list = document.querySelector(".lista");

if (list && HTMLElement.prototype.showPopover) {
  const peek = document.createElement("div");
  peek.className = "espiada";
  peek.popover = "manual";
  peek.setAttribute("aria-hidden", "true"); // repete o que já está na lista
  document.body.append(peek);

  let timer = 0;
  let start = null;

  const isOpen = () => peek.matches(":popover-open");

  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text; // os textos vêm dos feeds: nunca como HTML
    return node;
  };

  const open = (item) => {
    const card = element("div", "espiada-cartao", "");
    const photo = item.querySelector(".foto img");
    if (photo) {
      const image = element("img", "", "");
      image.alt = "";
      image.referrerPolicy = "no-referrer";
      image.onerror = () => image.remove();
      image.src = photo.src;
      card.append(image);
    }
    card.append(element("p", "espiada-titulo", item.querySelector("h3").textContent.trim()));
    const summary = item.querySelector(".resumo");
    if (summary) card.append(element("p", "espiada-resumo", summary.textContent));
    const when = [...item.querySelectorAll("time span")].map((span) => span.textContent);
    card.append(element("p", "jornal", item.querySelector(".jornal").textContent));
    card.append(element("p", "espiada-data", when.join(", ")));
    peek.replaceChildren(card);
    peek.showPopover();
  };

  const close = () => {
    clearTimeout(timer);
    start = null;
    if (isOpen()) peek.hidePopover();
  };

  list.addEventListener("touchstart", (event) => {
    close();
    const item = event.target.closest(".noticia");
    if (!item || event.touches.length > 1) return;
    start = event.touches[0];
    timer = setTimeout(open, HOLD_MS, item);
  }, { passive: true });

  list.addEventListener("touchmove", (event) => {
    if (isOpen()) {
      event.preventDefault(); // com a prévia aberta, a página não rola
    } else if (start) {
      const { clientX, clientY } = event.touches[0];
      if (Math.hypot(clientX - start.clientX, clientY - start.clientY) > SLOP) close();
    }
  }, { passive: false });

  list.addEventListener("touchend", (event) => {
    if (isOpen()) event.preventDefault(); // soltar fecha a prévia, sem abrir a notícia
    close();
  });
  list.addEventListener("touchcancel", close);
  // O toque longo não deve abrir o menu do navegador; o botão direito do mouse continua.
  list.addEventListener("contextmenu", (event) => {
    if (start) event.preventDefault();
  });
  window.addEventListener("pagehide", close);
}
