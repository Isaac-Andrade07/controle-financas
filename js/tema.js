// Aplica o tema salvo antes de a página aparecer (evita piscar). Fica num arquivo separado
// porque a política de segurança (CSP) do site não permite scripts escritos dentro do HTML.
try {
  document.documentElement.dataset.tema = localStorage.getItem("financas-tema") || "claro";
} catch {
  /* sem armazenamento */
}
