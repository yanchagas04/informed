// Envia o formulário do painel sem trocar de página e mostra o andamento no aviso.
// Sem JavaScript, o formulário é enviado normalmente e abre a página de resultado.
const panel = document.querySelector("#painel-teste");
const toast = document.querySelector(".teste-aviso");

if (panel && toast && HTMLElement.prototype.showPopover) {
  const form = panel.querySelector("form");
  const text = toast.querySelector("p");
  const status = document.querySelector("#teste-status");
  const MIN_MS = 700; // abaixo disso, o preenchimento nem é visto
  let timer = 0;
  let sending = false;

  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const say = (message) => {
    text.textContent = message;
    status.textContent = message;
  };

  const show = () => {
    clearTimeout(timer);
    // Acima do painel; se ele estiver fechado, acima do botão.
    const anchor = panel.matches(":popover-open") ? panel : document.querySelector(".teste-botao");
    // offsetTop ignora o `transform` da animação, que distorceria a medida.
    toast.style.bottom = `${innerHeight - anchor.offsetTop + 8}px`;
    if (toast.matches(":popover-open")) toast.hidePopover(); // volta ao topo da pilha
    toast.dataset.state = "";
    toast.showPopover();
    void toast.offsetWidth; // o preenchimento recomeça do zero
    toast.dataset.state = "sending";
  };

  const request = async (body) => {
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body,
      });
      if (!response.ok) return { error: `O servidor respondeu ${response.status}` };
      return await response.json();
    } catch {
      return { error: "Sem resposta do servidor" };
    }
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending) return;
    sending = true;
    const body = new URLSearchParams(new FormData(form, event.submitter));

    show();
    say("Enviando…");
    const [result] = await Promise.all([request(body), wait(MIN_MS)]);
    sending = false;

    toast.dataset.state = result.error ? "error" : "done";
    say(result.error || `Enviado para ${result.chat}`);
    if (!result.error && body.get("kind") === "texto") form.elements.text.value = "";
    // O erro fica mais tempo, para dar para ler.
    timer = setTimeout(() => toast.hidePopover(), result.error ? 6000 : 2500);
  });
}
