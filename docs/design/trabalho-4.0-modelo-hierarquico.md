# Trabalho 4.0 — Modelo hierárquico de um robô bípede

Robô humanoide animado em OpenGL com dois tipos de movimento, **andar** e **correr**, mais **pular** e
**parado**, dirigido pelo teclado (W A S D ou setas, Shift para correr, Espaço para pular), num jogo:
pegar os cristais espalhados pelo pátio de uma fortaleza, contra o relógio. Como rodar e roteiro da demonstração: [`docs/executar.md`](../executar.md#trabalho-40--robô-bípede-modelos-hierárquicos).

## Escolhas

- **Personagem:** bípede humanoide (um dos temas da página do professor sobre locomoção).
- **Plataforma:** OpenGL com pipeline fixo via **PyOpenGL**, num `QOpenGLWidget` do **PyQt6** — o mesmo
  Python 3 + Qt do SGI. A pilha de matrizes do OpenGL (`glPushMatrix`/`glPopMatrix`) é o próprio conceito
  de modelo hierárquico.
- **Separado do SGI:** pacote `trabalho4/` na raiz, sem tocar em `src/`. Domínio sem Qt nem OpenGL
  (`trabalho4/hierarchy/`), testado sem display; OpenGL e Qt só nas bordas (`gl_view.py`, `main.py`).

```
trabalho4/
  hierarchy/
    skeleton.py   árvore de juntas, medidas da perna, o percurso push/pop e uma pilha de matrizes em Python puro
    gaits.py      marchas: tempo da passada, trajetória dos pés + cinemática inversa, curvas
    animator.py   estado no mundo: fase, pose, transição, direção, passo, pulo, posição/rumo, pés ancorados, voo
  game.py         regras do jogo: cristais, alcance do robô, relógio, muralhas
  gl_view.py      QOpenGLWidget: câmera, chão, fortaleza, cristais, luz, sombra, desenho do robô
  main.py         janela, relógio (~60 fps) e teclado (direção relativa à câmera)
tests/trabalho4/  test_skeleton.py, test_gaits.py, test_animator.py, test_game.py
```

## A hierarquia

Cada junta guarda onde fica no referencial do pai (`offset`), o eixo em que gira e a caixa da peça que
carrega. Frame: y para cima, o robô olha para +z, a esquerda dele é +x; medidas em metros. Todas as juntas
animadas giram em torno do eixo lateral (x), o plano sagital da marcha, com o sinal escolhido para que
ângulo positivo seja a flexão anatômica.

```
pelvis (raiz: posição, altura e rumo vêm do animador)
├── waist   tronco      ângulo > 0 inclina para a frente
│   ├── neck  cabeça    > 0 abaixa a cabeça
│   │   └── visor       (fixo: marca a frente do robô)
│   ├── left_shoulder   braço       > 0 leva o braço à frente
│   │   └── left_elbow  antebraço   > 0 dobra o cotovelo
│   │       └── left_wrist  mão
│   └── right_shoulder → right_elbow → right_wrist
├── left_hip    coxa     > 0 leva a coxa à frente
│   └── left_knee   canela   > 0 dobra o joelho (para trás)
│       └── left_ankle  pé   > 0 levanta a ponta do pé
└── right_hip → right_knee → right_ankle
```

Membros esquerdos são desenhados em laranja e os direitos em azul, para a antifase saltar aos olhos.

### A pilha de matrizes

`skeleton.traverse(junta, pose, pilha, visita)` percorre a árvore em profundidade como no OpenGL: `push`,
translada até a junta, gira pelo ângulo da pose, visita (desenha), desce nos filhos, `pop`. O movimento
de uma junta carrega os filhos e nunca vaza para os irmãos. A mesma função roda contra duas pilhas:

- no `gl_view.py`, a do OpenGL: `push=glPushMatrix`, `translate=glTranslatef`, `rotate=glRotatef`,
  `pop=glPopMatrix`; a visita desenha a caixa da junta (cubo unitário escalado, numa display list);
- no domínio, `MatrixStack`, a gêmea em Python puro (mesma matriz do `glRotate`), que devolve o frame de
  cada junta no mundo — usada pelos testes e para saber onde estão os pés.

Assim o percurso que desenha é o mesmo que é testado.

## As marchas

Uma **passada** é um ciclo completo das duas pernas, com fase de 0 a 1. O pé esquerdo toca o chão na fase
0 e, no andar e no correr, o direito meia passada depois; as duas pernas compartilham uma descrição, lida
com meia passada de defasagem (no pulo, sem defasagem: as pernas andam juntas), e cada braço balança com a
perna oposta.

O tempo segue a tabela de locomoção bípede do professor: o **duty factor** é a fração da passada em que
cada pé fica no chão.

| | Andar | Correr |
|---|---|---|
| Duty factor | 0,6 (sempre 1 ou 2 pés no chão) | 0,36 (1 pé ou nenhum: 2 fases aéreas por passada) |
| Período da passada | 1,0 s | 0,7 s |
| Velocidade | 1,1 m/s | 3,2 m/s |
| Comprimento da passada | 1,1 m | 2,25 m |
| Altura do quadril | oscila 3 cm (mais alto no meio do apoio) | mais baixa, afunda no meio do apoio |
| Tronco / braços | quase ereto, cotovelos soltos | inclinado 12°, cotovelos a ~90° |

**Pular** é uma marcha com as duas pernas em fase (`leg_offset = 0`) e período de 1,1 s, escrita como um
laço que começa no pouso: amortece, fica de pé, agacha com os braços para trás e o tronco inclinado,
impulsiona na ponta dos pés balançando os braços para cima, voa com os joelhos encolhidos e pousa. Um pulo
toca o laço uma vez, de pé (`JUMP_START`) a de pé. Metade do ciclo é voo (0,55 s): o quadril sobe ~35 cm.
A postura de pé do pulo deixa os joelhos um pouco dobrados (~21°): com a perna esticada, o alvo da
cinemática inversa fica na borda do alcance, onde o ângulo do joelho salta com qualquer variação.

**Passo.** A pose recebe também o tamanho do passo (`stride`, de 0 a 1), que escala o trilho dos pés: 1 é
a marcha inteira, 0 é marchar no lugar. É o que permite partir e parar sem arrastar os pés (veja o
animador).

**Pernas por trajetória do pé + cinemática inversa.** Em vez de tabelas de ângulos, cada marcha diz onde
o pé deve estar:

- **apoio:** o ponto de giro do pé (o calcanhar logo após o toque, a ponta quando o calcanhar sobe)
  desliza para trás sob o quadril num trilho reto, a velocidade constante — exatamente a velocidade com
  que o corpo vai passar sobre ele —, sempre na altura do chão;
- **balanço:** o pé volta à frente num arco (Hermite cúbica na horizontal + um seno de altura), chegando
  ao toque com a velocidade do trilho, para pousar sem raspar.

A cinemática inversa de dois elos (lei dos cossenos) transforma a posição do tornozelo nos ângulos de
quadril e joelho, e o ângulo do tornozelo dá a inclinação do pé (uma curva por marcha). Como todo pé
apoiado anda no mesmo trilho, na mesma profundidade abaixo do quadril, a caminhada passa o peso de um pé
ao outro com os dois no chão, e o corpo anda em ritmo constante. As tentativas com tabelas de ângulos
interpoladas deixavam o pé da frente pairando 7–8 cm acima do chão na troca de apoio e faziam o corpo
acelerar e frear a cada passo (0,4–2,6 m/s).

**Curvas.** Inclinação do pé, braços, tronco e altura do quadril são curvas em laço: chaves
(fase, valor) unidas por segmentos de Hermite cúbica com tangentes de Catmull-Rom, sem emenda ao passar
de 1 para 0.

Ângulos resultantes (graus), na faixa das curvas de marcha humana: andar — quadril −8…40, joelho 6…70,
tornozelo 2…23; correr — quadril −16…65, joelho 25…108. As curvas da perna esquerda ao longo da passada
(o pé esquerdo toca o chão na fase 0; a perna direita repete tudo meia passada depois, e o braço esquerdo
acompanha a perna direita):

**Andar**

| Fase | Quadril | Joelho | Tornozelo | Ombro | Cotovelo | Apoio |
|---|---|---|---|---|---|---|
| 0.0 | 25 | 19 | 2 | −14 | 12 | esq. |
| 0.1 | 23 | 28 | 6 | −11 | 13 | esq. |
| 0.2 | 14 | 25 | 11 | −3 | 17 | esq. |
| 0.3 | 2 | 16 | 15 | 5 | 20 | esq. |
| 0.4 | −6 | 12 | 17 | 13 | 24 | esq. |
| 0.5 | −3 | 33 | 21 | 16 | 25 | dir. (esq. ainda no chão) |
| 0.6 | −8 | 35 | 14 | 13 | 24 | dir. |
| 0.7 | 5 | 56 | 21 | 5 | 20 | dir. |
| 0.8 | 30 | 70 | 20 | −3 | 17 | dir. |
| 0.9 | 39 | 52 | 13 | −11 | 13 | dir. |

**Correr**

| Fase | Quadril | Joelho | Tornozelo | Ombro | Cotovelo | Apoio |
|---|---|---|---|---|---|---|
| 0.0 | 31 | 25 | −1 | −28 | 72 | esq. |
| 0.1 | 27 | 47 | 20 | −21 | 75 | esq. |
| 0.2 | 10 | 45 | 35 | −5 | 82 | esq. |
| 0.3 | −1 | 48 | 21 | 15 | 90 | esq. |
| 0.4 | −15 | 43 | 7 | 31 | 97 | no ar |
| 0.5 | −7 | 67 | 14 | 38 | 100 | dir. |
| 0.6 | 18 | 97 | 13 | 31 | 97 | dir. |
| 0.7 | 50 | 108 | 12 | 15 | 90 | dir. |
| 0.8 | 65 | 89 | 9 | −5 | 82 | dir. |
| 0.9 | 55 | 56 | 5 | −21 | 75 | no ar |

## O animador

A cada quadro (`update(dt)`): avança a fase, calcula a pose da marcha e posiciona o corpo pelos pés.

- **Pé ancorado.** O ponto dos pés que está no chão — numa marcha estável, o calcanhar ou a ponta do pé
  de apoio — fica parado: o corpo avança exatamente o quanto esse ponto deslizou para trás sob a pelve,
  medido com a `MatrixStack`. Logo, o pé no chão não patina, nem durante uma troca de marcha, quando o pé
  no chão pode ser o outro.
- **Chão.** A altura da pelve põe o ponto mais baixo dos pés em y = 0.
- **Voo (correr).** Sem pé no chão, o corpo segue na velocidade da decolagem num arco balístico
  (gravidade 9,81 m/s²) que liga a altura da decolagem à do próximo toque, pousando o pé exatamente no
  chão.
- **Transição.** Trocar de marcha faz um cross-fade de 0,3 s (smoothstep) da pose atual para a nova; a fase
  é compartilhada, então as pernas continuam onde estavam. Se a troca acontece no ar, o voo termina antes
  do pouso na nova marcha.
- **Direção.** `steer(rumo, correr)` pede uma direção: o robô gira até ela a no máximo 360°/s, pelo
  caminho mais curto, pivotando o corpo sobre o ponto do pé que está no chão; o deslocamento segue o
  rumo. `steer(None)` pede para parar.
- **Partir e parar.** Mudar entre marchas mistura ângulos, e uma mistura entre a pose de pés juntos e a de
  pés afastados faz um dos pés arrastar ou o corpo voltar para trás (até 40 cm). Por isso partir e parar
  mudam o tamanho do passo, não a marcha: ao partir, os passos começam no lugar e se alongam em 0,6 s; ao
  parar, encurtam até zero e só então o robô fica de pé. O passo só muda com no máximo um pé no chão —
  com os dois apoiados, os dois teriam de concordar. Parar leva ~0,4 m andando e ~0,9 m correndo.
- **Pulo.** `jump()` só vale com um pé no chão: um cross-fade rápido (0,12 s, para não engolir o
  agachamento) leva à marcha de pulo, que roda um ciclo e devolve o robô ao que a direção pedir —
  andar, correr ou ficar parado — começando com os passos no lugar.

## Controles (`main.py`)

A janela guarda as teclas seguradas (ignorando a repetição automática). A cada quadro, W/↑ e S/↓ somam
"para dentro da tela" e "para a câmera", A/← e D/→ somam "para os lados"; o rumo é o da câmera
(`yaw + 180°`) menos o ângulo dessa soma, então as direções seguem a câmera orbitada. Sem tecla de direção,
`steer(None)`; Shift segurado pede correr; Espaço chama `jump()`. Se a janela perde o foco, as teclas
são esquecidas (a soltura não chegaria) e o robô para.

## O jogo (`game.py`)

Doze cristais no pátio: oito dourados num anel de 4 m, na altura da cintura, e quatro azuis num anel de
7 m, a 2,1 m do chão. Um cristal é pego quando está a menos de 0,6 m do eixo do robô e dentro do seu
alcance vertical — dos pés (1 m abaixo da pelve) ao topo da cabeça (0,9 m acima). Em pé a cabeça chega a
~1,9 m, então os azuis só caem com um pulo, quando a pelve sobe ~35 cm. O relógio corre até o último
cristal; **R** começa uma rodada nova. As muralhas ficam a 12 m do centro e seguram o robô dentro do
pátio (encostado nelas, ele marcha no lugar).

## Desenho (OpenGL)

Pipeline fixo: luz direcional com `GL_COLOR_MATERIAL`, `GL_NORMALIZE` (as caixas são cubos escalados),
cubo, chão quadriculado e fortaleza em display lists. A fortaleza — no estilo das fortalezas coloniais
da Ilha: muralhas de pedra com ameias, uma guarita em cada canto, um portão — também é um modelo
hierárquico: uma muralha com a guarita do canto é modelada uma vez e girada de 90° em 90° pela pilha de
matrizes. As muralhas são baixas (1,3 m) para a câmera enxergar por cima delas. Os cristais giram e
flutuam. O chão acompanha o robô em múltiplos de dois ladrilhos,
parecendo infinito. A **sombra** é o mesmo percurso hierárquico desenhado sob uma matriz que projeta tudo
no chão na direção da luz (sombra planar projetada): os pés encostam nela ao pisar e se afastam dela nas
fases aéreas da corrida. A câmera orbita o robô (arrastar) e o segue.

## Testes (`uv run pytest tests/trabalho4`)

Três seams combinadas antes de escrever os testes, e uma quarta para o jogo, acrescentada no fim:

1. **Esqueleto** (`build_biped`, `joint_frames`): flexionar o quadril leva a perna inteira para a frente;
   o joelho dobra no referencial já girado pelo quadril; mover uma junta não mexe nas outras (push/pop);
   braço à frente + cotovelo dobrado aponta o antebraço para cima; inclinar o tronco leva cabeça e braços,
   não as pernas; nomes únicos.
2. **Marchas** (`WALK`/`RUN`/`IDLE`/`JUMP`): lado direito repete o esquerdo meia passada depois; laço sem
   saltos; braço contra a perna do mesmo lado; correr tem passada mais rápida e amplitudes maiores; duty
   factors da tabela do professor; andar sempre com um pé no chão, correr com voo; parado numa pose só;
   no pulo pernas e braços juntos, começo de pé, agachamento fundo e voo; o próximo toque depois de uma
   decolagem.
3. **Animador**: pé de apoio sem deslizar e no chão (andar e correr); ritmo constante; os dois pés no
   chão na troca de apoio da caminhada; fase aérea sem afundar no chão ao pousar; transições sem saltos
   (um salto tem o mesmo tamanho em qualquer taxa de quadros) e sem o pé no chão deslizar; virar
   pivotando no pé apoiado; parar; direção (andar e correr para um rumo, girar pelo lado mais curto a
   velocidade limitada); partir e parar sem passo para trás nem pé arrastado; pulo (tempo no ar, altura,
   pousa de pé, ignorado no ar, devolve à direção pedida, sem deslizar).
4. **Jogo** (`Game`): andar até um cristal o pega; o alto só com pulo; o relógio para quando todos foram
   pegos; as muralhas seguram o robô.

A camada OpenGL/Qt não tem teste automático; foi conferida rodando o programa.

## Limitações conhecidas

- O pulo é parado, com os dois pés: pular andando ou correndo freia o corpo e salta no lugar (não há salto
  em distância). Disparado no meio de uma passada, o pé de trás junta-se ao da frente com um arrasto de
  2–3 cm.
- Parar ainda balança o corpo alguns milímetros para trás enquanto os pés rolam marchando no lugar.
- Na transição de 0,3 s a pose é uma mistura de ângulos, não uma trajetória de pé. O robô se apoia no pé
  que estiver no chão, que pode não ser o pé de apoio da nova marcha: esse fica no ar (até ~8 cm no meio
  da troca) e só pousa quando a mistura termina. O pé que começa a se erguer ainda raspa no chão até
  ~1 cm.
