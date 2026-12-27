// Marca no palco qual passo está na tela; as mudanças visuais ficam em home.css.
const story = document.querySelector(".historia");
const steps = [...story.querySelectorAll(".passo")];
const narrow = matchMedia("(max-width: 44rem)");
let observer;

function watch() {
  observer?.disconnect();
  // Uma linha na altura em que o texto é lido: abaixo do palco no celular, no meio da tela no resto.
  const line = narrow.matches ? "-72% 0px -28% 0px" : "-50% 0px -50% 0px";
  observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) story.dataset.passo = steps.indexOf(entry.target);
      }
    },
    { rootMargin: line },
  );
  steps.forEach((step) => observer.observe(step));
}

story.classList.add("viva");
story.dataset.passo = 0;
narrow.addEventListener("change", watch);
watch();

// A linha do tempo se desenha quando aparece.
const path = document.querySelector(".rumo ol");
path.classList.add("espera");
new IntersectionObserver(
  ([entry], self) => {
    if (!entry.isIntersecting) return;
    path.classList.remove("espera");
    self.disconnect();
  },
  { threshold: 0.25 },
).observe(path);
