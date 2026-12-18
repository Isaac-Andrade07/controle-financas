// Aplica o tema antes de desenhar a página, para não piscar. O padrão é o escuro.
(() => {
  let salvo = null;
  try { salvo = localStorage.getItem("financas-tema"); } catch { /* navegação privada */ }
  document.documentElement.dataset.tema = salvo === "claro" ? "claro" : "escuro";
})();
