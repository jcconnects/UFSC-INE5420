# Trabalho 4.0 — Modelo hierárquico de um bípede

Bípede animado em OpenGL com dois tipos de movimento, **andar** e **correr**, mais **pular** e **parado**,
dirigido pelo teclado (W A S D ou setas, Shift para correr, Espaço para pular), num jogo: pegar os
peixes — douradas e atuns — espalhados pelo largo de uma vila piscatória açoriana, contra o relógio. Dois personagens, trocados com **C**:
um **pescador açoriano modelado no Blender, vestido com texturas geradas por IA e movido pela captura de
movimentos da turma** e o **robô
procedural**, com marchas por trajetória dos pés e cinemática inversa. Como rodar e roteiro da
demonstração: [`docs/executar.md`](../executar.md#trabalho-40--bípede-animado-modelos-hierárquicos).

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
    bvh.py        leitura de captura de movimentos BVH; cada junta vira uma cadeia de juntas de um eixo
    mocap.py      trechos da captura como marchas (laço sem emenda, movimento da raiz) e o MocapAnimator
    rotation.py   mistura de orientações das juntas pelo arco mais curto (quatérnios, slerp)
    parts.py      peças do modelo (OBJ/MTL), agrupadas pela junta em que se penduram
  fisherman.py    o pescador: trechos da captura escolhidos e o modelo do Blender
  game.py         regras do jogo: peixes, alcance do personagem, relógio, limites do largo
  scenery.py      a vila açoriana: largo, cais, barcos, casas, igreja, moinho, gaivotas, texturas
  gl_shapes.py    sólidos unitários, a pilha de matrizes (OpenGL ou "assada" em Python), texturas
  fish_models.py  os peixes do jogo: douradas e atuns, com a cauda que balança presa ao corpo
  gl_view.py      QOpenGLWidget: câmera, luz, névoa, sombras, desenho do personagem e dos peixes
  main.py         janela, relógio (~60 fps), teclado (direção relativa à câmera), troca de personagem
  assets/         fisherman.obj/.mtl (modelo), textures/*.jpg (geradas por IA) e mocap/*.bvh (capturas)
  blender/        fbx_to_bvh.py, make_fisherman.py e fisherman.blend
  genai/          make_textures.py: texturas e conceito do pescador por IA gerativa (Stable Diffusion Turbo)
tests/trabalho4/  test_skeleton.py, test_gaits.py, test_animator.py, test_game.py,
                  test_bvh.py, test_mocap.py, test_parts.py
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
- **Pulo.** `jump()` precisa de um pé no chão para impulsionar: pedido no ar, entre duas passadas da
  corrida, espera o próximo toque do pé. Um cross-fade rápido (0,12 s, para não engolir o
  agachamento) leva à marcha de pulo, que roda um ciclo e devolve o robô ao que a direção pedir —
  andar, correr ou ficar parado — começando com os passos no lugar. Os pés ficam cravados no
  agachamento, mas no ar o corpo voa à velocidade que tinha ao pular: correndo, é um salto em distância
  (~1,8 m de voo).

## Controles (`main.py`)

A janela guarda as teclas seguradas (ignorando a repetição automática). A cada quadro, W/↑ e S/↓ somam
"para dentro da tela" e "para a câmera", A/← e D/→ somam "para os lados"; o rumo é o da câmera
(`yaw + 180°`) menos o ângulo dessa soma, então as direções seguem a câmera orbitada. Sem tecla de direção,
`steer(None)`; Shift segurado pede correr; Espaço chama `jump()`; C troca o personagem; T liga e desliga
as texturas geradas por IA do pescador. Se a janela perde o foco, as teclas são esquecidas (a soltura
não chegaria) e o robô para.

## O jogo (`game.py`)

Doze peixes nadando no ar do largo: oito douradas num anel de 4 m, na altura da cintura, e quatro atuns
num anel de 7 m, a 2,1 m do chão. Um peixe é pego quando está a menos de 0,6 m do eixo do personagem e
dentro do seu alcance vertical — dos pés (1 m abaixo da pelve) ao topo da cabeça (0,9 m acima). Em pé a
cabeça chega a ~1,9 m, então os atuns só caem com um pulo, quando a pelve sobe ~35 cm. O relógio corre
até o último peixe; **R** começa uma rodada nova. O largo tem 24 m de lado: o cais de um lado e muros baixos de pedra
nos outros três, a 12 m do centro, seguram o personagem dentro (encostado neles, ele marcha no lugar).

## O pescador: modelo do Blender e captura de movimentos

![O pescador no Blender, na pose de repouso do esqueleto capturado](trabalho-4.0-pescador.png)

**Personagem.** Original: um pescador açoriano estilizado — chapéu de palha com fita, barba, camisa
listrada com as mangas arregaçadas, calça dobrada sobre botas amarelas de borracha, samburá de vime nas
costas — tema da cultura local, como a vila em volta dele. Os Pokémon dos exemplos da disciplina não foram usados
(são personagens com direitos autorais).

**Captura de movimentos.** As capturas da turma de INE 5420 de 2018.1 (página "Trabalhando com Captura de
Movimentos" da disciplina) vêm em FBX. `trabalho4/blender/fbx_to_bvh.py` as importa no Blender — com
*Automatic Bone Orientation*, como no tutorial da disciplina — e exporta em BVH, o formato texto de
captura de movimentos que o programa lê. Foram usadas quatro capturas do mesmo ator, com esqueleto
idêntico (mesmos ossos e comprimentos), o mesmo sobre o qual o modelo foi construído.

**Leitura do BVH** (`bvh.py`). HIERARCHY aninha as juntas, cada uma com OFFSET e CHANNELS; MOTION traz os
quadros. Uma junta com canais de posição usa-os no lugar do OFFSET (na raiz, é a posição na sala);
rotações aplicam-se na ordem dos canais; centímetros viram metros; o prefixo da captura
(`Joao:Solving:`) cai. Cada junta BVH vira uma **cadeia de juntas de um eixo**, uma por canal de rotação:
o mesmo `traverse` com push/pop e a mesma `MatrixStack` do robô posam o esqueleto capturado, sem código
novo de hierarquia.

**Trechos usados como marchas** (`fisherman.py`), escolhidos pelo perfil de velocidade da raiz (trechos
retos e estáveis) e, nos laços, terminando no quadro cuja pose mais se parece com a do início (menor
diferença RMS dos ângulos):

| Marcha | Captura (2018.1) | Quadros | Duração | Velocidade | Diferença no laço |
|---|---|---|---|---|---|
| Parado | Cycle_Idle | 90–153 | 2,5 s | ~0 | 1,3° |
| Andar | Cycle_WalkInit | 70–125 | 2,2 s (2 passadas) | 1,46 m/s | 4,5° |
| Correr | Cycle_Walk_Turn001 | 123–143 | 0,8 s (1 passada) | 3,28 m/s | 6,4° |
| Pular em movimento | Jump | 310–344 (uma vez) | 1,4 s | — | reto: quadril 0,69 → 1,38 m, 0,52 s no ar |
| Pular parado | Jump | 352–400 (uma vez) | 1,9 s | — | com giro: uma volta inteira no ar, pousa virado 79° |

A captura de pulo tem também dois saltos correndo (no ar nos quadros 206–216 e 602–611), mas sobem pouco
(quadril a 1,16 m) e não alcançam os atuns. Por isso o pulo em movimento é um salto parado,
mais alto, com a velocidade da corrida somada enquanto o corpo está no ar, como no robô: o que sobe
reto. Parado, o pescador pula com o outro, que dá uma volta inteira no ar e pousa virado 79°; ao fim do
trecho ele passa a olhar para onde pousou. O rumo e a frente do corpo capturado giram juntos, então
nada se mexe na tela, e a transição seguinte não o desvira.

**Reprodução** (`mocap.py`). Um trecho interpola entre quadros. O movimento da raiz é separado em três: o
avanço ao longo da linha de deslocamento do trecho vira velocidade (o personagem anda para onde o jogador
mandar, à velocidade que o ator tinha), o desvio lateral e a altura ficam (o corpo continua balançando).
O corpo capturado é girado para que essa linha seja a frente do personagem. Laços não têm emenda: nos
últimos 8 quadros o trecho mistura-se com o mesmo instante um ciclo antes na captura, que leva direto ao
primeiro quadro. `MocapAnimator` tem a mesma interface do `Animator` do robô (`steer`, `jump`, `update`,
`place`): troca de trecho com cross-fade de 0,3 s; o pulo toca uma vez e devolve à marcha pedida. Mudar
de ideia no meio de um cross-fade (soltar uma tecla e apertar outra, teclas opostas, um toque de Shift)
parte do que está na tela: voltar à marcha que ainda está sumindo a retoma de onde ela está, sem
recomeçar a passada; ir a uma terceira parte da pose da tela, parada, como faz o robô. As misturas —
entre dois quadros da captura, na emenda do laço e de um trecho para outro — giram cada junta pelo arco
mais curto (`rotation.py`): cada junta vira um quatérnio, os dois se misturam
por slerp e o resultado volta a ângulos nos mesmos eixos. Misturar ângulo por ângulo falhava porque a
mesma orientação tem dois jeitos de escrever os ângulos e as capturas nem sempre usam o mesmo: o
antebraço da corrida está escrito (107°, −101°, 136°) e o do andar (−12°, −21°, 3°), e no meio da mistura
a mão dava um salto de 40–60 cm num quadro. Entre dois quadros o problema aparecia no pulo com giro: a
volta do quadril passa pelo travamento de eixos (Y = −90°) e os pés davam um tranco de 19 cm. Cada
trecho marca, quadro a quadro, quando o corpo está no ar (a junta mais baixa a mais de 6 cm do chão); no
pulo, só nesses quadros o personagem segue à velocidade que tinha ao pular, então freia no agachamento e
voa à frente, sem os pés deslizarem no chão. Virar pivota o corpo
sobre a junta de pé que está no chão (a mais baixa): numa curva de 90° andando, o pé apoiado desliza
3 cm no total, o mesmo que a própria captura em linha reta (girando em torno da pelve eram 44 cm).

A corrida tem uma passada só porque as capturas do Joao correm em linha reta por no máximo uma passada e
meia; encadear passadas de trechos diferentes deixa emendas de ~22°. A captura do Luca (2017.1) tem uma
corrida reta de 2 s e as mesmas juntas, mas a pose de repouso do esqueleto dele é outra (virada e com as
pernas para cima): copiar os ângulos daria poses erradas, e transferi-los exigiria converter as rotações
entre as poses de repouso.

**Modelo no Blender** (`make_fisherman.py`, rodado sem interface). O script lê a captura de andar, calcula a
pose de repouso do esqueleto (T-pose: todos os ângulos zero) e monta o pescador com primitivas do Blender
em volta dos ossos — 52 peças, cada uma marcada com a junta em que se pendura. Exporta cada peça em OBJ no
**referencial da sua junta** (na pose de repouso os referenciais são só translações) com as cores (e as
texturas, ver abaixo) no MTL,
salva `fisherman.blend` e renderiza a prévia acima. No programa, cada junta com peça desenha a sua display
list no referencial que o percurso push/pop acabou de montar.

## IA gerativa no personagem: as texturas do pescador

![O pescador antes (cores chapadas) e depois (texturas geradas por IA), de frente e de costas](trabalho-4.0-ia/antes-depois.jpg)

**Por quê.** A disciplina dá até 2 pontos a mais no trabalho do personagem pelo uso efetivo de IA
gerativa, com **modelo aberto**, na criação do personagem ou das suas texturas, documentado com o
processo de geração. Seguimos o roteiro da página de IA gerativa do LAPIX
([lapix.ufsc.br/stablediffusion](https://lapix.ufsc.br/stablediffusion/)):
1. visualizar o personagem com img2img;
2. gerar as texturas;
3. aplicá-las no modelo.

A IA entrou só na aparência. A forma do modelo, o esqueleto, a captura de movimentos e o código continuam os
mesmos.

**Modelo.** [Stable Diffusion Turbo](https://huggingface.co/stabilityai/sd-turbo), de pesos abertos (licença
Stability AI Community), rodando localmente na GPU do Mac (PyTorch + MPS, meia precisão) pela biblioteca
`diffusers`. Gera imagens de 512×512 em 4 passos, sem *classifier-free guidance*, já que o Turbo foi
destilado para isso. O script é `trabalho4/genai/make_textures.py`; prompts, sementes e escolhas estão nele
e na tabela abaixo.

**1. Conceito (img2img).** O render de prévia do Blender, de cores chapadas, passou por img2img (força 0,55)
com o prompt de um pescador açoriano realista: a IA sugere o tricô, a lona e o couro que a cor chapada só
indicava. Essa leitura guiou os prompts das texturas.

![Render do Blender e 4 variações por img2img](trabalho-4.0-ia/conceito.jpg)

**2. Texturas sem emenda (texto → imagem).** Um prompt por material, com 4 sementes cada. Para a imagem
repetir sem emenda, toda convolução da U-Net e do VAE passa a usar *padding* circular: a borda direita
"enxerga" a esquerda e a de cima, a de baixo, então a imagem gerada já sai periódica.

![As 4 candidatas de cada material](trabalho-4.0-ia/candidatas.jpg)

Todo prompt termina com *"seamless tileable texture, flat top-down close-up, even soft lighting, highly
detailed, photorealistic"*.

| Material | Prompt | Semente escolhida |
|---|---|---|
| `shirt` (camisa) | cream white hand-knitted wool of a fisherman sweater, knit stitches | 22 |
| `stripe` (listras) | plain navy blue knitted wool fabric, uniform stockinette stitch | 22 |
| `trousers` (calça) | brown cotton canvas cloth of worn work trousers | 11 |
| `belt` (cinto) | dark brown worn leather with fine creases | 22 |
| `boot` (botas) | smooth glossy bright yellow rubber surface, uniform plain material | 44 |
| `straw` (chapéu) | golden woven straw of a straw hat | 22 |
| `wicker` (samburá) | brown wicker basket weave of willow | 33 |

A escolha favoreceu a candidata mais uniforme, que repete melhor, e de cor mais próxima da do modelo.
A primeira rodada ([`candidatas-v1.jpg`](trabalho-4.0-ia/candidatas-v1.jpg)) teve dois prompts ruins:
- nas listras (*"navy blue hand-knitted wool of a sweater"*), saiu uma rede de corda creme sobre o azul;
- nas botas (*"glossy yellow rubber of a fisherman boot"*), saíram sapatos inteiros ou manchas.

Esses dois foram reescritos para pedir o material liso e gerados de novo (`candidates stripe boot`).
Pele, barba, olhos, fita do chapéu e punhos ficam com a cor do MTL.

**3. Aplicação no modelo.** As escolhidas vão para `trabalho4/assets/textures/`, e o MTL ganha
`map_Kd textures/<material>.jpg`. O `make_fisherman.py` escreve essa linha para todo material que tem
textura. As peças são primitivas escaladas, sem UV que sirva, então as coordenadas de textura são
calculadas na carga (`parts.py`, `planar_uvs`):
- cada face é projetada no plano para o qual a sua normal mais aponta, descartando o eixo de maior |n|;
- as duas coordenadas que sobram, em metros no referencial da junta, divididas por 0,25 m, viram (u, v).

Assim a escala do tecido é a mesma em todas as peças, e a textura acompanha a peça rígida. Onde a
normal troca de eixo dominante (a ~45° nos cilindros dos membros) fica uma costura, que no tricô e na
lona quase não aparece.

**4. Desenho.** `gl_view.py` sobe cada imagem uma vez (`upload_texture`: mipmaps e `GL_REPEAT`), e a
display list de cada peça grava o `glBindTexture` e um `glTexCoord2f` por vértice. A face texturizada é
branca e a textura a modula (`GL_MODULATE`), então a iluminação do pipeline fixo continua valendo sobre
o tecido. A sombra usa a mesma geometria, sem cor nem textura. Cada peça tem ainda uma terceira display
list, só com as cores do MTL: a tecla **T** troca, ao vivo, entre o pescador com as texturas da IA e o de
antes, de cores chapadas.

**Tema.** O tema sugerido para os personagens é o imaginário de Franklin Cascaes, que registrou a
cultura açoriana da Ilha de Santa Catarina. O pescador açoriano e a vila piscatória vêm dessa mesma
cultura.

## Desenho (OpenGL)

![A vila: o largo, a igreja, os barcos no cais](trabalho-4.0-vila.png)

Pipeline fixo: luz direcional com `GL_COLOR_MATERIAL` e `GL_NORMALIZE` (os sólidos são unitários e
escalados), névoa linear que funde as colinas, o mar e o Pico no horizonte, e uma cúpula de céu em
degradê desenhada atrás de tudo. A câmera orbita o personagem (arrastar) e o segue.

**Os peixes** (`fish_models.py`) também são modelos hierárquicos: o corpo, com olhos e barbatanas, e a
cauda pendurada no fim do corpo. A dourada é alta e achatada, dourada, com a faixa de ouro na testa que
lhe dá o nome e a cauda bifurcada; o atum é um torpedo de dorso azul-escuro e ventre prateado, com as
pínulas amarelas e a cauda em meia-lua. Cada um nada no ar em volta do seu lugar: dá voltas pequenas,
sobe e desce, o corpo ondula e a cauda balança mais — o atum mais devagar. Corpo e cauda são assados
uma vez (coloridos e sem cor, para a sombra), e a sombra no chão mostra onde ficar para pular até um
atum.

**A vila** (`scenery.py`), no tema do pescador — e da herança açoriana das vilas de pescadores da Ilha. O
largo onde se joga é de calçada portuguesa — ondas de basalto negro sobre calcário branco, moldura e rosa
dos ventos — e abre para o cais: muro de basalto, meio-fio, cabeços de amarração, barcos de pesca
amarrados, um molhe com enrocamento e farol. Nos outros três lados, muros baixos de pedra seca com
hortênsias e, além da rua de paralelepípedos, casas caiadas com cunhais, soco, cornija e molduras de
basalto, portas e janelas coloridas e telhado de telha; a igreja com pilastras de basalto, frontão, óculo
e torre sineira; redes a secar, covos, caixas e barris no cais. Mais longe, um moinho de vento num monte,
criptomérias, pastos divididos por muros de pedra, vacas e, do outro lado do mar, o cone do Pico entre
nuvens.

Tudo é modelo hierárquico, como os personagens: sólidos unitários (cubo, cilindro, cone, esfera, empena)
colocados pela pilha de matrizes, partes penduradas em partes. Uma casa é paredes, cunhais, janelas,
porta, telhado e chaminé no referencial da casa; cada casa é a mesma função posta num lugar e girada para
a rua. As velas do moinho giram no eixo preso ao capelo; a asa da gaivota bate no ombro e a ponta dobra no
pulso; o barco arfa, balança e caturra e leva consigo bancos e mastro ou casaria. As texturas (calçada,
paralelepípedos, pasto, mar, basalto, telha) são pintadas no início com `QPainter` e enviadas com
mipmaps; a do mar desliza pela matriz de textura, e as ondas andam.

**Cena parada "assada"** (`gl_shapes.py`). As mesmas funções de modelagem rodam de dois jeitos. Ao vivo,
cada `push`/`translate`/`rotate`/`scale` vai para a pilha do OpenGL — assim são desenhados a cada quadro
os barcos, as velas e as gaivotas. Assadas, vão para uma pilha de matrizes em Python que leva os vértices
de cada sólido para o mundo (as normais pela inversa transposta); tudo é agrupado por textura e gravado
com vertex arrays em poucas display lists. Com milhares de sólidos colocados, o quadro caiu de ~14 ms
(uma `glCallList` por sólido) para ~7 ms.

**Sombras.** O personagem e a vila (casas, igreja, muros, hortênsias...) são redesenhados sob uma matriz
que projeta tudo no chão na direção da luz (sombra planar projetada), numa cor escura translúcida: os pés
encostam na sombra ao pisar e se afastam dela nas fases aéreas da corrida. O stencil buffer deixa a sombra
cair só no chão — o mar não a recebe — e escurecer cada ponto uma vez só, mesmo onde duas sombras se
sobrepõem.

## Testes (`uv run pytest tests/trabalho4`)

Três seams combinadas antes de escrever os testes, uma quarta para o jogo, acrescentada depois, e três
para o pescador, combinadas antes de começar:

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
   pousa de pé, ignorado no ar, devolve à direção pedida, sem deslizar; correndo, voa mais de 1 m e sai
   apertado em qualquer instante da passada); um quadro de tempo zero não muda nada.
4. **Jogo** (`Game`): andar até um peixe o pega; o atum, lá no alto, só com pulo, também para o
   pescador com o pulo capturado; pulando correndo, os dois personagens pegam o atum; o relógio para
   quando todos foram pegos; o cais e os muros seguram o personagem.
5. **BVH** (`load_bvh`): hierarquia sem o prefixo e quadros; a raiz move e gira os filhos, em metros;
   rotações na ordem dos canais.
6. **Reprodução** (`Clip`, `MocapAnimator`): velocidade e linha de deslocamento tiradas da raiz; laço sem
   emenda mesmo quando o fim difere do início; o personagem anda para o rumo pedido à velocidade do
   trecho; o pulo toca uma vez e devolve à marcha pedida; em movimento o pulo leva a velocidade de antes
   só enquanto o corpo está no ar; o pescador vira em torno do pé apoiado; mudar de ideia no meio de um
   cross-fade não dá salto na pose; a mistura gira cada junta pelo caminho mais curto, mesmo com os
   ângulos das duas capturas escritos de jeitos diferentes, e também entre dois quadros da captura;
   parado, o pulo é o giro, e depois dele o personagem fica virado para onde pousou, sem desvirar nem
   sair do lugar.
7. **Peças** (`load_parts`): faces agrupadas por junta, com cor e normal; toda peça do pescador pendura-se
   numa junta do esqueleto capturado. Um material com `map_Kd` dá às suas faces a imagem (relativa à pasta
   do MTL) e as coordenadas da projeção planar (um quadrado de 0,25 m vai de (0, 0) a (1, 1)); a projeção
   descarta o eixo para onde a face olha; o pescador veste as 7 texturas geradas por IA e todas estão nos
   assets.

A camada OpenGL/Qt não tem teste automático; foi conferida rodando o programa.

## Limitações conhecidas

- Robô: o pulo é com os dois pés; pular correndo freia o corpo no agachamento e só então voa à frente.
  Disparado no meio de uma passada, o pé de trás junta-se ao da frente com um arrasto de 2–3 cm.
- Parar ainda balança o corpo alguns milímetros para trás enquanto os pés rolam marchando no lugar.
- Vila: nada nela tem colisão, por isso o largo fica livre e os limites são só o cais e os muros.
  Afastada (roda do mouse) perto da borda do largo, a câmera pode ficar atrás de uma casa.
- Pescador: as peças são rígidas, presas aos ossos (sem pele que deforma), então as articulações mostram
  as emendas. As trocas de trecho misturam as orientações das juntas, não as posições dos pés: durante a
  mistura um pé pode escorregar. A corrida repete uma passada só (ver acima). Pular em movimento freia o
  pescador no agachamento antes de voar, como o robô: o salto correndo capturado não chega aos atuns. Começado, o pulo vai até o fim: 1,4 s em movimento, 1,9 s o giro, que termina com ele se
  assentando depois de pousar.
- Na transição de 0,3 s a pose é uma mistura de ângulos, não uma trajetória de pé. O robô se apoia no pé
  que estiver no chão, que pode não ser o pé de apoio da nova marcha: esse fica no ar (até ~8 cm no meio
  da troca) e só pousa quando a mistura termina. O pé que começa a se erguer ainda raspa no chão até
  ~1 cm.
