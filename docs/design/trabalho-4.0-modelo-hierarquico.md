# Trabalho 4.0 — Modelo hierárquico de um robô bípede

Robô humanoide animado em OpenGL com dois tipos de movimento, **andar** e **correr** (mais **parado**),
controlado pelo teclado. Como rodar e roteiro da demonstração: [`docs/executar.md`](../executar.md#trabalho-40--robô-bípede-modelos-hierárquicos).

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
    skeleton.py   árvore de juntas, a caminhada push/pop e uma pilha de matrizes em Python puro
    gaits.py      marchas: tempo da passada, trajetória dos pés + cinemática inversa, curvas
    animator.py   estado no mundo: fase, pose, transição, posição/rumo, pés ancorados, voo
  gl_view.py      QOpenGLWidget: câmera, chão, luz, sombra, desenho do robô
  main.py         janela, relógio (~60 fps) e teclado
tests/trabalho4/  test_skeleton.py, test_gaits.py, test_animator.py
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

`skeleton.walk(junta, pose, pilha, visita)` percorre a árvore em profundidade como no OpenGL: `push`,
translada até a junta, gira pelo ângulo da pose, visita (desenha), desce nos filhos, `pop`. O movimento
de uma junta carrega os filhos e nunca vaza para os irmãos. A mesma função roda contra duas pilhas:

- no `gl_view.py`, a do OpenGL: `push=glPushMatrix`, `translate=glTranslatef`, `rotate=glRotatef`,
  `pop=glPopMatrix`; a visita desenha a caixa da junta (cubo unitário escalado, numa display list);
- no domínio, `MatrixStack`, a gêmea em Python puro (mesma matriz do `glRotate`), que devolve o frame de
  cada junta no mundo — usada pelos testes e para saber onde estão os pés.

Assim o percurso que desenha é o mesmo que é testado.

## As marchas

Uma **passada** é um ciclo completo das duas pernas, com fase de 0 a 1. O pé esquerdo toca o chão na fase
0 e o direito meia passada depois; as duas pernas compartilham uma descrição, lida com meia passada de
defasagem, e cada braço balança com a perna oposta.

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
tornozelo 2…23; correr — quadril −16…65, joelho 25…108.

## O animador

A cada quadro (`update(dt)`): avança a fase, calcula a pose da marcha e posiciona o corpo pelos pés.

- **Pé ancorado.** O corpo avança exatamente o quanto o ponto de contato do pé de apoio (o mais baixo
  dele) deslizou para trás sob a pelve — medido com a `MatrixStack`. Logo, o pé no chão não patina.
- **Chão.** A altura da pelve põe o ponto mais baixo dos pés em y = 0.
- **Voo (correr).** Sem pé no chão, o corpo segue na velocidade da decolagem num arco balístico
  (gravidade 9,81 m/s²) que liga a altura da decolagem à do próximo toque, pousando o pé exatamente no
  chão.
- **Transição.** Trocar de marcha faz um cross-fade de 0,3 s (smoothstep) da pose atual para a nova; a fase
  é compartilhada, então as pernas continuam onde estavam. Se a troca acontece no ar, o voo termina antes
  do pouso na nova marcha.
- **Rumo.** As setas giram o rumo em torno de y; o deslocamento segue o rumo.

## Desenho (OpenGL)

Pipeline fixo: luz direcional com `GL_COLOR_MATERIAL`, `GL_NORMALIZE` (as caixas são cubos escalados),
cubo e chão quadriculado em display lists. O chão acompanha o robô em múltiplos de dois ladrilhos,
parecendo infinito. A **sombra** é o mesmo percurso hierárquico desenhado sob uma matriz que projeta tudo
no chão na direção da luz (sombra planar projetada): os pés encostam nela ao pisar e se afastam dela nas
fases aéreas da corrida. A câmera orbita o robô (arrastar) e o segue.

## Testes (`uv run pytest tests/trabalho4`)

Três seams, combinadas antes de escrever os testes:

1. **Esqueleto** (`build_biped`, `joint_frames`): flexionar o quadril leva a perna inteira para a frente;
   o joelho dobra no referencial já girado pelo quadril; mover uma junta não mexe nas outras (push/pop);
   braço à frente + cotovelo dobrado aponta o antebraço para cima; inclinar o tronco leva cabeça e braços,
   não as pernas; nomes únicos.
2. **Marchas** (`WALK`/`RUN`/`IDLE`): lado direito repete o esquerdo meia passada depois; laço sem saltos;
   braço contra a perna do mesmo lado; correr tem passada mais rápida e amplitudes maiores; duty factors
   da tabela do professor; andar sempre com um pé no chão, correr com voo; parado numa pose só.
3. **Animador**: pé de apoio sem deslizar e no chão (andar e correr); ritmo constante; os dois pés no
   chão na troca de apoio da caminhada; fase aérea sem afundar no chão ao pousar; transições sem saltos
   (um salto tem o mesmo tamanho em qualquer taxa de quadros); virar; parar.

A camada OpenGL/Qt não tem teste automático; foi conferida rodando o programa.

## Limitações conhecidas

- Virar gira o corpo no lugar: durante a curva o pé de apoio escorrega um pouco em volta da pelve.
- Na transição de 0,3 s a pose é uma mistura de ângulos, não uma trajetória de pé: o pé pode deslizar um
  pouco até a nova marcha assumir.
