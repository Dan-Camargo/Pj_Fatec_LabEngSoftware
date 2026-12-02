"use strict";
/* ======================================================================
   CodeTracer — rastreador de execução sincronizado ao passo a passo.

   Componente reutilizável (CodeTracer.create): numera as linhas do
   pseudocódigo do algoritmo, destaca a linha ativa (activeLine) com
   rolagem automática suave, exibe o estado das variáveis principais e
   uma descrição curta do passo.

   Os passos (Step) são estendidos na camada de replay do front-end —
   onde as operações ({t:"c"|"s"|"w"|"p"|"d"} da ordenação,
   {t:"r"|"m"|"f"|"nf"} da busca e as fases visitado→caminho dos grafos)
   viram passos visuais — recebendo:
     activeLine: número da linha no código exibido
     variables:  estado relevante naquele instante (i, j, pivô, lo/hi…)
     description: explicação curta da operação

   Os mapas linha↔operação ficam junto das listagens, derivados do
   mesmo formato emitido pelo backend — uma única fonte de verdade.
   ====================================================================== */

const ct$ = (s, el) => el.querySelector(s);
const ctEsc = s => String(s ?? "").replace(/[&<>"]/g,
  ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));

function ctFmt(v) {
  if (Array.isArray(v)) return "[" + v.join(", ") + "]";
  return String(v);
}

/* ------------------------- pseudocódigos -------------------------------- */
/* A numeração EXATA destas listagens é referenciada pelos mapas de linha
   abaixo — alterar uma linha aqui exige revisar o mapa correspondente.   */
const CODE_LISTINGS = {
  bubble: [
    "para fim ← n-1 até 1 (decrescente):",
    "  trocou ← falso",
    "  para i ← 0 até fim-1:",
    "    se a[i] > a[i+1]:               // compara",
    "      troca a[i] ↔ a[i+1]",
    "      trocou ← verdadeiro",
    "  marca a[fim] como ordenado",
    "  se trocou = falso: interrompe",
    "marca a[0] como ordenado",
  ],
  insertion: [
    "para i ← 1 até n-1:",
    "  chave ← a[i];  j ← i-1",
    "  enquanto j ≥ 0:",
    "    se a[j] > chave:                // compara",
    "      a[j+1] ← a[j]   (desloca)",
    "      j ← j-1",
    "  a[j+1] ← chave                    // insere",
  ],
  selection: [
    "para i ← 0 até n-2:",
    "  m ← i   (índice do menor)",
    "  para j ← i+1 até n-1:",
    "    se a[j] < a[m]:                 // compara",
    "      m ← j",
    "  se m ≠ i:",
    "    troca a[i] ↔ a[m]",
    "  marca a[i] como ordenado",
    "marca a[n-1] como ordenado",
  ],
  merge: [
    "mergeSort(lo, hi):",
    "  se hi - lo < 1: retornar",
    "  meio ← ⌊(lo+hi)/2⌋",
    "  mergeSort(lo, meio)               // esquerda",
    "  mergeSort(meio+1, hi)             // direita",
    "  intercala: i ← lo; j ← meio+1",
    "    se a[i] ≤ a[j]: ...             // compara",
    "    senão: ...",
    "  copia o restante que sobrou",
    "  copia tmp de volta em a",
  ],
  quick: [
    "quickSort(lo, hi):",
    "  se lo > hi: retornar",
    "  se lo = hi: marca a[lo]           // caso base",
    "  pivô ← a[hi]",
    "  i ← lo",
    "  para j ← lo até hi-1:",
    "    se a[j] < pivô:                 // compara",
    "      troca a[i] ↔ a[j]",
    "    i ← i+1",
    "  troca a[i] ↔ a[hi]                // pivô ao lugar",
    "  marca a[i] como ordenado",
    "  quickSort(lo, i-1); quickSort(i+1, hi)",
  ],
  heap: [
    "constrói max-heap: para i ← n/2-1 até 0: sift(i, n)",
    "para end ← n-1 até 1:",
    "  troca a[0] ↔ a[end]               // maior vai pro fim",
    "  marca a[end] como ordenado",
    "  sift: enquanto houver filhos:",
    "    escolhe o maior filho           // compara",
    "    se a[pai] ≥ maior filho: retorna",
    "    troca a[pai] ↔ maior filho",
    "marca a[0] como ordenado",
  ],
  binary: [
    "lo ← 0;  hi ← n-1",
    "enquanto lo ≤ hi:",
    "  meio ← ⌊(lo+hi)/2⌋",
    "  se a[meio] = alvo:",
    "    encontrado em meio",
    "    interrompe",
    "  se a[meio] < alvo: lo ← meio+1",
    "  senão: hi ← meio-1",
    "não encontrado",
  ],
  bfs: [
    "fila ← [início];  visitado ← {início}",
    "enquanto a fila não está vazia:",
    "  atual ← fila.removeDoInício()      // visita",
    "  se atual = destino: interrompe",
    "  para cada vizinho (↑ ↓ ← →):",
    "    se dentro da grade, sem parede e não visitado:",
    "      marca como visitado e enfileira",
    "reconstrói o caminho de trás pra frente",
  ],
  dfs: [
    "pilha ← [início]",
    "enquanto a pilha não está vazia:",
    "  atual ← pilha.removeDoTopo()       // visita",
    "  se atual já visitado: continua",
    "  marca atual como visitado",
    "  se atual = destino: interrompe",
    "  empilha os vizinhos válidos",
    "reconstrói o caminho de trás pra frente",
  ],
  astar: [
    "g[início] ← 0;  abertos ← [(h(início), início)]",
    "enquanto houver abertos:",
    "  atual ← aberto de menor g+h        // visita",
    "  se atual = destino: interrompe",
    "  para cada vizinho ortogonal:",
    "    novoG ← g[atual] + 1",
    "    se novoG < g[vizinho]:",
    "      g[vizinho] ← novoG; pai[vizinho] ← atual",
    "      insere vizinho com prioridade g+h",
    "reconstrói o caminho de trás pra frente",
  ],
};

const PATH_END_LINE = { bfs: 8, dfs: 8, astar: 10 };

/* ------------------- construção do Step estendido ----------------------- */
/* Deriva {activeLine, variables, description} de cada operação no
   momento da reprodução — o estado (st.values) já está aplicado.          */
function sortStepInfo(st, op) {
  const vals = st.values;
  const next = st.ops[st.idx];                       // lookahead
  if (st.tstateOps !== st.ops) { st.tstate = {}; st.tstateOps = st.ops; }
  const ts = st.tstate;
  const n = (st.initial && st.initial.length) || vals.length;
  const va = vals[op.a], vb = vals[op.b];
  const done = (line, vars, desc) => ({ line, variables: vars, description: desc });

  switch (st.algo) {
    case "bubble":
      if (op.t === "c") return done(4, { i: op.a, "a[i]": va, "a[i+1]": vb },
        `Comparando a[${op.a}] = ${va} com a[${op.b}] = ${vb} — ${va > vb ? "fora de ordem" : "em ordem"}`);
      if (op.t === "s") return done(5, { i: op.a, "a[i]": vals[op.a], "a[i+1]": vals[op.b] },
        `Troca: a[${op.a}] ↔ a[${op.b}]`);
      if (op.t === "w") return done(5, { pos: op.a, valor: op.v }, `Escrita em a[${op.a}] ← ${op.v}`);
      if (op.t === "d") return done(op.a === 0 ? 9 : 7, { posição: op.a, valor: vals[op.a] },
        `a[${op.a}] está definitivamente ordenado ✓`);
      break;

    case "insertion":
      if (op.t === "c") {
        if (op.b > (ts.i ?? -1)) { ts.i = op.b; ts.chave = vals[op.b]; }
        return done(4, { i: ts.i, j: op.a, chave: ts.chave, "a[j]": va },
          `a[${op.a}] = ${va} ${va > ts.chave ? ">" : "≤"} chave (${ts.chave}) — ${va > ts.chave ? "desloca" : "insere aqui"}`);
      }
      if (op.t === "w") {
        const insere = op.v === ts.chave;
        return done(insere ? 7 : 5, { pos: op.a, valor: op.v },
          insere ? `Insere a chave ${op.v} em a[${op.a}]` : `Desloca: a[${op.a}] ← ${op.v}`);
      }
      break;

    case "selection":
      if (op.t === "c") return done(4, { m: op.a, j: op.b, "a[m]": va, "a[j]": vb },
        `a[${op.b}] = ${vb} < a[${op.a}] = ${va}? ${vb < va ? "novo menor!" : "mantém m"}`);
      if (op.t === "s") return done(7, { i: op.a, m: op.b, "a[i]": vals[op.a], "a[m]": vals[op.b] },
        `Move o menor (${vals[op.b]}) para a posição ${op.a}`);
      if (op.t === "d") return done(op.a === n - 1 ? 9 : 8, { posição: op.a, valor: vals[op.a] },
        `a[${op.a}] definitivamente ordenado ✓`);
      break;

    case "merge":
      if (op.t === "c") return done(7, { i: op.a, j: op.b, "a[i]": va, "a[j]": vb },
        `Intercala: a[${op.a}] = ${va} ≤ a[${op.b}] = ${vb}?`);
      if (op.t === "w") return done(10, { pos: op.a, valor: op.v },
        `Copia o temporário de volta: a[${op.a}] ← ${op.v}`);
      break;

    case "quick":
      if (op.t === "p") { ts.pivIdx = op.a; ts.pivVal = va; ts.sawPivot = true;
        return done(4, { pivô: va, pos: op.a }, `Novo pivô: a[${op.a}] = ${va}`); }
      if (op.t === "c") return done(7, { j: op.a, "a[j]": va, pivô: ts.pivVal },
        `a[${op.a}] = ${va} < pivô (${ts.pivVal})? ${va < ts.pivVal ? "sim" : "não"}`);
      if (op.t === "s") return done(op.b === ts.pivIdx ? 10 : 8, { i: op.a, j: op.b },
        op.b === ts.pivIdx ? `Posiciona o pivô: a[${op.a}] ↔ a[${op.b}]` : `Particiona: troca a[${op.a}] ↔ a[${op.b}]`);
      if (op.t === "d") { const linha = ts.sawPivot ? 11 : 3; ts.sawPivot = false;
        return done(linha, { posição: op.a, valor: vals[op.a] }, `a[${op.a}] fixado na posição final ✓`); }
      break;

    case "heap":
      if (op.t === "c") return done(6, { pai: op.b, filho: op.a, "a[pai]": vb, "a[filho]": va },
        `Filho a[${op.a}] = ${va} vs candidato a[${op.b}] = ${vb}`);
      if (op.t === "s") {
        const raiz = next && next.t === "d";
        return done(raiz ? 3 : 8, { i: op.a, j: op.b },
          raiz ? `Move o maior para o fim: a[${op.a}] ↔ a[${op.b}]` : `Corrige o heap: troca pai ↔ filho`);
      }
      if (op.t === "d") return done(op.a === 0 ? 9 : 4, { posição: op.a, valor: vals[op.a] },
        `a[${op.a}] definitivamente ordenado ✓`);
      break;
  }
  return { line: 1, variables: {}, description: "" };
}

function searchStepInfo(op, sstate, target, values) {
  if (op.t === "r") {
    sstate.lo = op.a; sstate.hi = op.b;
    return { line: 2, variables: { lo: sstate.lo, hi: sstate.hi, alvo: target },
      description: `Novo intervalo ativo: [${sstate.lo}..${sstate.hi}]` };
  }
  if (op.t === "m") {
    const v = values[op.a];
    return { line: 3, variables: { lo: sstate.lo, hi: sstate.hi, meio: op.a, "a[meio]": v, alvo: target },
      description: `meio = ${op.a} → a[meio] = ${v} ${v < target ? "<" : v > target ? ">" : "="} alvo (${target})` };
  }
  if (op.t === "f") {
    return { line: 5, variables: { meio: op.a, valor: values[op.a], alvo: target },
      description: `Encontrado: a[${op.a}] = ${values[op.a]} = alvo ✓` };
  }
  if (op.t === "nf") {
    return { line: 9, variables: { lo: sstate.lo ?? "–", hi: sstate.hi ?? "–", alvo: target },
      description: `Intervalo esgotado — ${target} não está na lista` };
  }
  return { line: 1, variables: {}, description: "" };
}

function pathStepInfo(phase, cell, visitedN, pathN, algo) {
  const vars = {
    fase: phase === "vis" ? "exploração" : "caminho",
    atual: `(${cell[0]}, ${cell[1]})`,
    visitadas: visitedN,
  };
  if (phase === "path") vars.caminho = pathN;
  const base = phase === "vis"
    ? ({ bfs: "Desenfileira e visita a célula",
         dfs: "Desempilha e visita a célula",
         astar: "Expande o estado de menor custo" }[algo] || "Visita a célula")
    : "Traça o caminho de volta até o início";
  return { line: phase === "vis" ? 3 : PATH_END_LINE[algo],
           variables: vars, description: `${base} (${cell[0]}, ${cell[1]})` };
}

/* --------------------------- componente --------------------------------- */
const CodeTracer = {
  create(mount, opts = {}) {
    const root = document.createElement("div");
    root.className = "code-tracer" + (opts.compact ? " compact" : "");
    root.innerHTML =
      '<div class="ct-head">📜 Código · <b class="ct-algo">–</b></div>' +
      '<div class="ct-code"></div>' +
      '<div class="ct-vars"><span class="ct-vars-label">Variáveis</span>' +
      '<span class="ct-vars-body">–</span></div>' +
      '<div class="ct-desc">Aguardando execução…</div>';
    mount.appendChild(root);
    const codeEl = ct$(".ct-code", root);
    const varsEl = ct$(".ct-vars-body", root);
    const descEl = ct$(".ct-desc", root);
    let activeLine = null;

    return {
      el: root,

      render(algoId, title) {
        const listing = CODE_LISTINGS[algoId] || [];
        ct$(".ct-algo", root).textContent = title || algoId;
        codeEl.innerHTML = listing.map((txt, i) =>
          `<div class="ct-line" data-line="${i + 1}">` +
          `<span class="ct-ln">${i + 1}</span><code>${ctEsc(txt)}</code></div>`).join("");
        this.clear();
      },

      setStep(info) {
        if (!info) return;
        if (info.line != null && info.line !== activeLine) {
          const prev = ct$(".ct-line.active", root);
          if (prev) prev.classList.remove("active");
          const el = ct$(`.ct-line[data-line="${info.line}"]`, root);
          if (el) {
            el.classList.add("active");
            el.scrollIntoView({ block: "nearest", behavior: "smooth", inline: "nearest" });
            activeLine = info.line;
          }
        }
        if (info.variables) {
          const entries = Object.entries(info.variables);
          varsEl.innerHTML = entries.length
            ? entries.map(([k, v]) =>
                `<span class="ct-var"><b>${ctEsc(k)}</b> = ${ctEsc(ctFmt(v))}</span>`).join("")
            : "–";
        }
        if (info.description != null) descEl.textContent = info.description;
      },

      clear() {
        const prev = ct$(".ct-line.active", root);
        if (prev) prev.classList.remove("active");
        activeLine = null;
        varsEl.textContent = "–";
        descEl.textContent = "Aguardando execução…";
      },
    };
  },
};
