// Na página da notícia: o botão de compartilhar em outros apps e o de voltar.
const button = document.querySelector(".acoes button");

if (button && navigator.share) {
  button.hidden = false;
  button.addEventListener("click", () => {
    // Tudo vai no texto: alguns apps descartam o texto quando há um `url` separado.
    // Fechar o menu sem escolher um app rejeita a promessa: não é um erro.
    navigator.share({ text: button.dataset.text }).catch(() => {});
  });
}

// Veio de outra página do site: volta para ela, com os filtros e a rolagem de antes.
// Quem chegou por um link de fora vai para a lista, que é o `href`.
const back = document.querySelector(".voltar");

if (back && document.referrer.startsWith(`${location.origin}/`) && history.length > 1) {
  back.addEventListener("click", (event) => {
    event.preventDefault();
    history.back();
  });
}
