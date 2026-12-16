# Design System — tema roxo do Meu Desk, adaptável a qualquer marca

Os nomes das fichas (tokens) descrevem a **função**, não a cor. Para usar em outra marca, troque só os valores
da seção 2; todo o resto continua valendo.

No código, as fichas moram em `web/sistema.css`. Ao mudar um valor, mude nos dois:
`testes/teste_visual.py` reprova se eles divergirem ou se um contraste cair abaixo do mínimo.

---

## 1. Princípios

1. **Sóbrio e confiável.** Fundo escuro institucional, um tom de ação, um tom de destaque. Nada de arco-íris.
2. **Uma cor, um significado.**
   - *Ação* (roxo) = o que conclui a tela. No máximo **um** botão principal por tela.
   - *Destaque* (dourado) = marca e "está ligado/selecionado". Nunca em botão de ação.
   - *Perigo* = só para excluir, cancelar, encerrar.
3. **Títulos com personalidade, texto neutro.** Serifa elegante nos títulos e na marca; sans legível no resto.
4. **O conteúdo é o protagonista.** Agenda, tela remota, tabela: a interface recua, o conteúdo ocupa o espaço.
5. **Sem textos explicativos.** Quem usa é equipe treinada: sem "Importante…", subtítulos de ajuda ou dicas.
   Rótulo curto, ação clara. Ajuda, se precisar, num ⓘ que abre um balão.
6. **Celular parece app nativo**, não site encolhido: barra inferior, folhas que sobem de baixo, alvos de 44 px.

---

## 2. Marca — o que trocar para outra marca

Preencha a tabela. A coluna "Meu Desk" é o exemplo de referência.

| Papel | O que é | Meu Desk | Regra para escolher |
|---|---|---|---|
| `--marca-escura` | Cor institucional, fundos de destaque e cabeçalhos | `#2b1b47` (roxo-noite) | Escura (contraste ≥ 7:1 com branco) e pouco saturada |
| `--marca-escura-2` | Variação para degradês e superfícies | `#3a2760` | `--marca-escura` ~8% mais clara |
| `--acao` | Botão principal, links, foco | `#7547c0` (roxo) | Contraste ≥ 4.5:1 com branco |
| `--acao-forte` | Hover / pressionado | `#5f36a3` | `--acao` ~10% mais escura |
| `--acao-suave` | Fundo de chip/seleção da ação | `#f1ebfa` | `--acao` com ~10% de opacidade sobre branco |
| `--destaque` | Marca, selo, "ligado" | `#dcb67a` (dourado) | Tom quente, médio; nunca para texto pequeno sobre claro |
| `--creme` | Texto sobre escuro, cartão de login | `#f7f2ea` | Branco levemente quente |
| `--fonte-titulo` | Serifa da marca | Cormorant Garamond | Serifa de alto contraste; fallback `Georgia` |
| `--fonte-texto` | Sans de interface | Inter / Segoe UI | Sans neutra com algarismos tabulares |
| Inicial do selo | Letra do monograma | **M** | Inicial do nome da marca |
| Nome | Palavra da marca | **MEU** | Em maiúsculas, espaçada |

Tudo abaixo é derivado dessas fichas.

---

## 3. Fichas (tokens)

### 3.1 Cores — tema claro (sistemas, agenda, cadastros)

```css
:root {
  /* marca (seção 2) */
  --marca-escura: #2b1b47;  --marca-escura-2: #3a2760;
  --acao: #7547c0;          --acao-forte: #5f36a3;  --acao-suave: #f1ebfa;
  --destaque: #dcb67a;      --destaque-suave: #faf3e6;  --destaque-texto: #85602a;
  --creme: #f7f2ea;

  /* neutros (derivados do tom da marca, não cinza puro) */
  --fundo: #f1eff5;         /* página */
  --cartao: #ffffff;        /* superfícies */
  --texto: #2e2342;         /* principal */
  --texto-fraco: #6f6483;   /* secundário, legendas */
  --linha: #e8e4ee;         /* bordas e divisórias */
  --linha-campo: #d9d2e5;   /* borda de campos */

  /* estados */
  --sucesso: #23674a;  --sucesso-fundo: #e9f6ee;  --sucesso-borda: #c9e7d4;
  --info:    #533a82;  --info-fundo:    #f5f1fb;  --info-borda:    #ded2f0;
  --aviso:   #a67831;  --aviso-fundo:   #fff9ee;  --aviso-borda:   #f0e6d1;
  --perigo:  #b0483f;  --perigo-fundo:  #fdf1ee;  --perigo-borda:  #f2d3cc;
}
```

**Neutros com tom da marca:** misture ~5% da `--marca-escura` nos cinzas. Fica "da casa" sem chamar atenção.

### 3.2 Cores — tema escuro (ferramentas de tela cheia, ex.: Meu Desk)

```css
[data-tema="escuro"] {
  --fundo: #1a1129;   --sup-1: #2b1b47;  --sup-2: #3a2760;  --sup-3: #4b3579;
  --linha: #5d4a85;   --texto: #f7f2ea;  --texto-fraco: #b9adcd;
  --acao: #7547c0;    --acao-forte: #8558cf;   /* no escuro, hover CLAREIA */
  --destaque: #dcb67a;  --perigo: #f0a49c;     /* perigo mais claro para ler no escuro */
  --foco: var(--destaque);                     /* o roxo da ação some sobre o fundo escuro */
}
```

### 3.3 Tipografia

| Uso | Estilo |
|---|---|
| Título de página | `600 33px/1.13 var(--fonte-titulo)`, letter-spacing −0.5px |
| Título de cartão/diálogo | `600 24–27px/1.1 var(--fonte-titulo)` |
| Palavra da marca | `600 26px/1 var(--fonte-titulo)`, letter-spacing 6px, MAIÚSCULAS |
| Sobrelinha (eyebrow) | `800 10px`, letter-spacing 1.8px, MAIÚSCULAS, cor `--acao` |
| Texto | `400 14px/1.5 var(--fonte-texto)` (celular: 15–16px) |
| Rótulo de campo | `650 12.5px`, cor `--texto-fraco` escurecido |
| Números (KPIs, horários) | `750`, `font-variant-numeric: tabular-nums` |

Campos de texto no celular sempre **16px** (abaixo disso o iPhone dá zoom).

### 3.4 Espaço, raio, sombra

```css
:root {
  --passo: 4px;            /* todo espaço é múltiplo de 4 */
  --raio-p: 9px;           /* botões, chips quadrados, campos do sistema */
  --raio-m: 13px;          /* campos grandes, botões de login */
  --raio-g: 18px;          /* cartões, folhas, diálogos */
  --raio-xg: 22px;         /* cartão de login */
  --sombra: 0 1px 2px rgb(43 27 71 / .05), 0 6px 20px rgb(43 27 71 / .06);
  --sombra-alta: 0 30px 80px rgb(17 8 34 / .5);    /* login, diálogos sobre escuro */
  --alvo: 34px;            /* altura mínima com mouse */
}
@media (pointer: coarse) { :root { --alvo: 44px; } }   /* no Meu Desk: body.toque, pelo último uso */
```

Sombras usam a **cor da marca** com baixa opacidade, nunca preto puro.

---

## 4. Marca visual

### 4.1 Selo (monograma)
Círculo com a inicial em serifa, anel na cor de destaque. Usado no login, no topo do app e em ícones.

```css
.selo { width: 52px; height: 52px; border-radius: 50%; display: grid; place-items: center;
  font: 600 30px/1 var(--fonte-titulo); color: #f7f2ea;
  border: 1.5px solid rgb(220 182 122 / .75);                 /* --destaque a 75% */
  box-shadow: inset 0 0 0 4px rgb(220 182 122 / .12); }
```

Ao lado: **PALAVRA** (serifa, espaçada) e, embaixo, um rótulo curto em `9px`, `letter-spacing 3.2px`,
cor de destaque, **centralizado** sob a palavra (ex.: "DESK"). Compense o espaçamento da última letra com
`margin-right` negativo igual ao `letter-spacing` para o centro ficar exato.

### 4.2 Ícone de app
- Fundo `--marca-escura` sangrando até a borda (serve como ícone "maskable" no Android).
- Moldura quadrada arredondada em `--destaque`, ~9/512 de espessura, margem de ~12%.
- Inicial em serifa na cor creme, centralizada.
- Variações de produto acrescentam **um** símbolo de traço (ex.: monitor no Meu Desk), na mesma cor creme e com traço
  arredondado, mantendo moldura e inicial. Assim a família é reconhecível e os apps não se confundem.

### 4.3 Fundo institucional (login, telas de boas-vindas, faixas "hero")
```css
background:
  radial-gradient(1100px 600px at 12% -10%, rgb(220 182 122 / .16), transparent 60%),  /* brilho do destaque */
  radial-gradient(900px 700px at 110% 110%, rgb(133 88 207 / .3), transparent 60%),    /* brilho da ação */
  linear-gradient(160deg, #2b1b47 0%, #332154 48%, #1a1129 100%);                       /* marca escura */
```
É o **único** lugar com degradê. Dentro do sistema, superfícies são lisas.

---

## 5. Componentes

### Botões
| Classe | Aparência | Uso |
|---|---|---|
| `.bt` | Fundo cartão, borda `--linha`, texto `--texto` | Padrão |
| `.bt-principal` | Fundo `--acao`, texto branco; hover `--acao-forte` | Uma por tela |
| `.bt-perigo` | Texto `--perigo`, borda `--perigo-borda` | Excluir, cancelar, sair |
| `.bt-quieto` | Sem fundo nem borda | Cabeçalhos, listas |
| `.bt-escuro` | Fundo `--marca-escura`, texto branco | Ação secundária forte |

Altura `--alvo`, raio `--raio-p`, peso 700–800, `:active { transform: translateY(1px) }`.
Botão do login: 50px de altura, raio `--raio-m`, liso.
Estado ligado: `aria-pressed="true"` mostra um filete de 3px na cor de destaque embaixo.

### Campos
Fundo branco, borda 1–1.5px `--linha-campo`, raio `--raio-p` (sistema) ou `--raio-m` (login).
Foco: `border-color: --acao` + `box-shadow: 0 0 0 4px` da ação a 14%. Ícone à esquerda opcional, cor `--texto-fraco`.

### Chips / etiquetas
Pílula, `10px 800`, fundo suave + texto escuro do mesmo tom:
`ação` (roxo), `destaque` (dourado), `info` (azul `#eceffb`/`#4a5a9c`), `perigo`, `neutro`.
Selo de ambiente (ex.: "AMBIENTE DE TESTES"): chip dourado, maiúsculas espaçadas.

### Cartões
`--cartao`, borda 1px `--linha`, raio 14–18px, `--sombra`, padding 20px.
Cabeçalho: título em `13px 850` (ou serifa em destaque) + ações à direita.

### Faixa de destaque (hero)
Fundo `linear-gradient(115deg, --marca-escura, um tom acima)`, texto creme, título em serifa.
Ornamento opcional: círculos concêntricos finos no canto, na cor de destaque a ~20%.

### Diálogo e folha inferior
- Desktop: diálogo centralizado, máx. 570px, raio 17px, véu `--marca-escura` a 68%.
- Celular: **folha que sobe de baixo** (bottom sheet), raio 18px só em cima, alça visível.

### Avisos
Caixa com raio 12px e as trincas de estado da seção 3.1 (`fundo / borda / texto`).
Toast: canto inferior (no Meu Desk, no alto: embaixo ficam o teclado e a linha do terminal), fundo `--marca-escura` (erro: `--perigo`), some sozinho.

### Tabelas
Cabeçalho `9px` maiúsculo espaçado, `--texto-fraco`; linhas com divisória `--linha`; sem listras.

### Indicadores de agenda/tempo
Evento: barra lateral de 3px + fundo suave da categoria (ação, destaque, neutro para bloqueio).
Espaço livre: borda tracejada `--linha`.

---

## 6. Celular

- Navegação por **barra inferior** com 2–4 destinos (ícone + rótulo curto). Gestão e relatórios ficam no computador.
- Topo escuro (`--marca-escura`) com selo + nome do produto; botões do topo viram ícones redondos de 40px.
- Respeitar `env(safe-area-inset-*)`.
- O elemento principal (ex.: calendário) ocupa a tela; contadores e buscas vão para um ⓘ.
- Toque em um item abre folha inferior com dados e **todas** as ações.

---

## 7. Texto e voz

- Português direto, frases curtas, sem jargão técnico.
- Rótulos de botão com verbo: "Salvar", "Conectar", "Cancelar horário".
- Erros dizem o que fazer: "Senha incorreta. Tente de novo."
- Sem textos de ajuda permanentes, sem pontos de exclamação, sem emojis na interface.

---

## 8. Acessibilidade (não negociável)

- Contraste: texto ≥ 4.5:1; títulos grandes ≥ 3:1. Dourado não é cor de texto pequeno sobre claro.
- Foco visível sempre (`outline 2px` na ação ou no destaque, deslocado 2px). Sobre fundo escuro, use o destaque.
- Alvos ≥ 44px no toque.
- Estado nunca só por cor: acompanhe com ícone, texto ou `aria-pressed`.
- `prefers-reduced-motion`: desligue transições de deslocamento.

---

## 9. Checklist para aplicar em uma nova marca

1. Preencher a tabela da seção 2 (6 cores, 2 fontes, inicial e nome).
2. Gerar os neutros puxando ~5% da cor escura da marca.
3. Conferir contrastes (ação com branco, texto com fundo).
4. Gerar o ícone (seção 4.2) em 192 e 512px.
5. Montar login com fundo institucional + selo + cartão creme.
6. Revisar textos: cortar toda explicação que a equipe não precisa.
