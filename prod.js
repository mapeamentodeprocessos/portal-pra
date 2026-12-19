/* Portal de dados da PRA fora do Claude (GitHub Pages + Supabase).
   No Claude, o portal usa recursos da plataforma: banco de dados, downloads e IA.
   Aqui eles são trocados por equivalentes próprios, sem mudar o restante do código:
   - banco:     análises de garantia (data/analises.json + as feitas neste navegador) e
                registro das perguntas que o assistente não resolveu (tabela no Supabase, só inserção);
   - downloads: download direto pelo navegador;
   - IA:        Gemini, chamado pela função "assistente-ia" do Supabase (a chave fica só lá).
   As notas da equipe ficam desligadas: o portal é aberto, sem login. */
(() => {
  if (window.claude) return;                       // dentro do Claude, usa os recursos da plataforma
  const C = window.PORTAL_CONFIG || {};
  document.documentElement.classList.add('prod');
  const SB = C.supabaseUrl && C.supabaseAnonKey ? { url: C.supabaseUrl.replace(/\/+$/, ''), k: C.supabaseAnonKey } : null;
  /* chave nova (sb_publishable_…) vai só no cabeçalho apikey; a antiga (anon, JWT) também em Authorization */
  const auth = () => SB ? (SB.k.startsWith('sb_') ? { apikey: SB.k } : { apikey: SB.k, Authorization: 'Bearer ' + SB.k }) : {};
  const cab = () => ({ ...auth(), 'Content-Type': 'application/json' });
  const falha = (msg, code = 'unavailable') => Object.assign(new Error(msg), { code });
  const lsGet = k => { try { return JSON.parse(localStorage.getItem('pra-local-' + k) || 'null'); } catch { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem('pra-local-' + k, JSON.stringify(v)); } catch {} };
  /* tira CPF, e-mail, telefone e SIAPE do que sai do navegador */
  const mascara = t => String(t || '')
    .replace(/\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b/g, '[cpf]')
    .replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, '[e-mail]')
    .replace(/\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b/g, '[telefone]')
    .replace(/\bsiape\s*:?\s*\d{6,8}\b/gi, 'SIAPE [número]');

  /* ---------- banco ---------- */
  let ANL = null;
  const analises = async () => {
    if (ANL) return ANL;
    try { ANL = await (await fetch('data/analises.json', { cache: 'no-cache' })).json(); } catch { ANL = {}; }
    Object.assign(ANL, lsGet('analises') || {});
    return ANL;
  };
  const doc = (id, data) => ({ id, exists: data != null, data: () => data });
  const db = {
    doc(path) {
      const [col, id] = String(path).split('/');
      return {
        async get() { return col === 'analises' ? doc(id, (await analises())[id] ?? null) : doc(id, null); },
        async set(data) {
          if (col === 'analises') {                // fica neste navegador; a rotina semanal não apaga
            (await analises())[id] = data;
            const l = lsGet('analises') || {}; l[id] = data; lsSet('analises', l);
            return;
          }
          if (col === 'assistente') {
            if (!SB) throw falha('Supabase não configurado');
            const r = await fetch(SB.url + '/rest/v1/perguntas_assistente', {
              method: 'POST', headers: { ...cab(), Prefer: 'return=minimal' },
              body: JSON.stringify({ pergunta: mascara(data.q).slice(0, 300), motivo: String(data.motivo || '').slice(0, 40) })
            });
            if (!r.ok) throw falha('registro recusado');
            return;
          }
          throw falha('indisponível neste ambiente');
        },
        async delete() { throw falha('indisponível neste ambiente'); }
      };
    },
    collection(col) {
      const q = {
        async get() {
          if (col === 'analises') return { docs: Object.entries(await analises()).map(([id, d]) => doc(id, d)) };
          throw falha('indisponível neste ambiente');   // notas e perguntas registradas não são lidas pelo público
        },
        where() { return q; }, orderBy() { return q; }, limit() { return q; }
      };
      return q;
    }
  };

  /* ---------- downloads ---------- */
  const downloads = {
    async save({ filename, data }) {
      const b = data instanceof Blob ? data : new Blob([data]);
      const u = URL.createObjectURL(b), a = document.createElement('a');
      a.href = u; a.download = filename; document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(u), 5000);
    }
  };

  /* ---------- IA (Gemini pela função do Supabase) ---------- */
  const SES = (() => { try { let s = sessionStorage.getItem('pra-ses'); if (!s) { s = Math.random().toString(36).slice(2) + Date.now().toString(36); sessionStorage.setItem('pra-ses', s); } return s; } catch { return 'sem-sessao'; } })();
  const OK = new Set(['type', 'description', 'properties', 'required', 'items', 'enum', 'format', 'nullable', 'minimum', 'maximum', 'minItems', 'maxItems']);
  const limpa = s => {
    if (Array.isArray(s)) return s.map(limpa);
    if (!s || typeof s !== 'object') return s;
    const o = {};
    for (const [k, v] of Object.entries(s)) {
      if (!OK.has(k)) continue;
      if (k === 'properties') o[k] = Object.fromEntries(Object.entries(v).map(([p, d]) => [p, limpa(d)]));
      else if (k === 'items') o[k] = limpa(v);
      else if (k === 'type') o[k] = String(Array.isArray(v) ? v.find(x => x !== 'null') : v).toUpperCase();
      else o[k] = v;
    }
    return o;
  };
  async function sample(messages, { tools = [], onText } = {}) {
    if (!C.iaUrl) throw falha('IA não configurada');
    const decl = tools.map(t => ({ name: t.name, description: String(t.description || '').slice(0, 1500), parameters: limpa(t.inputSchema || { type: 'object', properties: {} }) }));
    const contents = messages.map(m => ({ role: m.role === 'assistant' ? 'model' : 'user', parts: [{ text: m.role === 'assistant' ? String(m.content) : mascara(m.content) }] }));
    for (let volta = 0; volta < 6; volta++) {
      let r, j;
      try {
        r = await fetch(C.iaUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', ...auth() }, body: JSON.stringify({ sessao: SES, contents, tools: decl }) });
        j = await r.json();
      } catch { throw falha('IA fora do ar'); }
      if (r.status === 429 || j.erro === 'limite') throw falha('limite de uso da IA', 'rate_limited');
      if (!r.ok || !j.candidates) throw falha(j.erro || 'falha da IA');
      const parts = j.candidates[0]?.content?.parts || [];
      contents.push({ role: 'model', parts });
      const chamadas = parts.filter(p => p.functionCall);
      if (!chamadas.length) {
        const text = parts.filter(p => !p.thought).map(p => p.text || '').join('').trim();
        onText?.({ text });
        return { text };
      }
      const resp = [];
      for (const p of chamadas) {
        const t = tools.find(x => x.name === p.functionCall.name);
        let out;
        try { out = t ? await t.execute(p.functionCall.args || {}) : { erro: 'ferramenta desconhecida' }; } catch (e) { out = { erro: String(e?.message || e) }; }
        let s = typeof out === 'string' ? out : JSON.stringify(out);
        if (s.length > 30000) s = s.slice(0, 30000) + '…';
        resp.push({ functionResponse: { name: p.functionCall.name, response: { resultado: s } } });
      }
      contents.push({ role: 'user', parts: resp });
    }
    throw falha('a IA não concluiu a resposta');
  }

  const recursos = { db, downloads, sample: C.iaUrl ? sample : null };
  window.claude = { use: async nome => recursos[nome] ?? null, prod: true };

  /* app instalável: guarda a página e as bibliotecas para abrir mais rápido */
  if ('serviceWorker' in navigator && location.protocol === 'https:') addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
})();
