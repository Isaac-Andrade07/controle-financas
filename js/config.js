// Endereço da API. Rodando localmente (python -m uvicorn), a própria API entrega o site,
// então o caminho é relativo. No GitHub Pages, o site chama a API hospedada no Render.
const PRODUCAO = "https://minhas-financas-api-uado.onrender.com";

export const API_URL = globalThis.location?.hostname?.endsWith("github.io") ? PRODUCAO : "";
