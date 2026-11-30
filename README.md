# INE5420 — Computação Gráfica

Plano de ensino: https://programas-planos.inf.ufsc.br/planos/5297

## Disciplina

- **Código:** INE5420 — Computação Gráfica
- **Turma:** 05208 (Ciências da Computação)
- **Semestre:** 2026.2
- **Carga horária:** 72h (36h teóricas + 36h práticas)
- **Professor:** Aldo von Wangenheim — aldo.vw@ufsc.br
- **Horário:** Terças e Quintas, 08:20

## Avaliação

- Prova teórica individual — 30% (e-Exam/Moodle)
- 4 projetos práticos em dupla — 70%
  - Projeto 1 (sistema gráfico básico): 40% da nota prática
  - 3 melhores dos demais: 30% cada
- Isenção da prova se média prática da turma > 7.0

### Projetos

1. Sistema gráfico interativo básico — wireframe 3D em Python 3
2. Pixel shading — shaders sobre o sistema gráfico
3. Renderização realista — raytracer ou game engine
4. Animação — modelo hierárquico (OpenGL/WebGL/game engine)

## Dados 2026.2

### Salas de aula físicas

- **Terças:** Auditório do INE (INE 105)
- **Quintas:** Laboratório INE 313/314
- **Sala de meios (trabalhos):** Sextas 13:00–18:00, Lab INE 314 _(a confirmar)_

### Atendimento a alunos

- Video call: https://conferenciaweb.rnp.br/ufsc/lapix

### Defesas de trabalhos

- Link: https://conferenciaweb.rnp.br/ufsc/lapix

### Presença

- Link: https://presencial.moodle.ufsc.br/mod/attendance/view.php?id=1563067

### Estagiários de Docência

- Brenda Silva Machado — brendamachado29016@gmail.com
- Vicente Knobel Borges — vicentekborges@gmail.com

### Grupos e projetos

- Planilha: https://bit.ly/planilhaCG20262

## Como executar

Requer [uv](https://docs.astral.sh/uv/) (ele instala Python e dependências sozinho).

```bash
uv run python src/main.py         # abre a GUI do SGI
uv run python -m trabalho4.main   # Trabalho 4.0: pescador (MoCap + Blender) e robô andando, correndo e pulando (OpenGL)
uv run pytest                     # roda os testes do núcleo
```

Guia detalhado (interface, formato de coordenadas, notas de ambiente): [`docs/executar.md`](docs/executar.md).

## Entregas de trabalhos

Os trabalhos são incrementais. Cada entrega é marcada em Git:

- **Branch de desenvolvimento:** `trabalho/N.M` (ex.: `trabalho/1.1`)
- **Tag de entrega:** `entrega-N.M` — snapshot imutável do que foi submetido (ex.: `entrega-1.1`)

`git tag -n 'entrega-*'` lista todas as entregas com seus resumos. Convenção completa em [`CLAUDE.md`](CLAUDE.md#trabalho-deliveries).

## Pré-requisitos

- **Comp:** INE5408, MTM3120, MTM3121
- **Mat:** INE5408, MTM3422

## Bibliografia

- _Fundamentals of Interactive Computer Graphics_ — Foley, van Dam, Feiner, Angel (Addison Wesley, 1995)
- _Computação Gráfica — Teoria e Prática_ — Azevedo, Conci (Campus, 2003)
- _Computação Gráfica — Vol. 2_ — Conci, Leta, Azevedo (Campus, 2007)
