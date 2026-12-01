# Como executar o SGI

Guia completo para rodar o Sistema Gráfico Interativo (Trabalho 1.1+) e sua suíte de testes.

## Pré-requisitos

- **[uv](https://docs.astral.sh/uv/)** — gerenciador de pacotes/ambiente Python. Instalação:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh   # macOS / Linux
  # ou: brew install uv
  ```
- O uv cuida do resto: baixa a versão certa do Python e cria o ambiente virtual sozinho.
  Não é preciso instalar Python nem criar `venv` à mão.

## Dependências

Declaradas em [`pyproject.toml`](../pyproject.toml):

- **Runtime:** `PyQt6` — GUI; `numpy` — framebuffer e iluminação por pixel (Trabalho 3.0);
  `PyOpenGL` — OpenGL do Trabalho 4.0.
- **Dev:** `pytest` — testes.

A primeira execução de qualquer comando `uv run` resolve e instala tudo automaticamente em `.venv/`
e grava o lock em `uv.lock`. Para forçar a instalação antes de rodar:

```bash
uv sync
```

## Rodar a aplicação

```bash
uv run python src/main.py
```

Abre a janela do SGI. A interface tem:

- **Canvas (esquerda):** área de desenho. A viewport desenha **apenas com ponto e linha**
  (requisito da spec — nada de `drawPolygon`).
- **Barra lateral (direita):** lista de objetos, botão **Add object** e controles de **pan/zoom**.

### Interações

| Ação | Como |
|------|------|
| **Adicionar objeto** | Botão *Add object* → informe nome, tipo (point/line/wireframe) e coordenadas |
| **Pan (teclas)** | Botões *Left/Right/Up/Down* na barra lateral |
| **Pan (mouse)** | Arrastar com o **botão do meio** do mouse sobre o canvas |
| **Zoom (botões)** | *Zoom in* / *Zoom out* |
| **Zoom (mouse)** | **Scroll** do mouse sobre o canvas |
| **Orbitar (3D, 1.7)** | Arrastar com o **botão esquerdo** sobre o canvas: gira a window (yaw/pitch) em torno do VRP |
| **Rotacionar a window (1.7)** | Sidebar *Window rotation*: eixo (*Roll* = VPN, *Pitch*, *Yaw*), ângulo, *Rotate window* / *Rotate opposite* |
| **Reset view (1.7)** | Botão *Reset view*: volta VRP, VPN, VUP e zoom iniciais |
| **Transformar objeto** | Selecione na lista → *Transform*: translação (dx, dy, dz), escala (sx, sy, sz) e rotação em torno do eixo X/Y/Z ou de um eixo arbitrário, passando pelo centro do objeto, pela origem ou por um ponto |
| **Modelos 3D** | *Samples → 3D models* (eixos, cubo, pirâmide, paralelepípedo, casa 3D, rua, superfícies de Bézier e B-Spline; malhas do 3.0: esfera, toro e a cena do Z-buffer) |
| **Projeção (1.8)** | Sidebar *Projection*: *Parallel orthogonal* (a do 1.7, padrão) ou *Perspective* |
| **Centro de projeção (1.8)** | Slider ou campo *COP distance d* (só em perspectiva): d curto = grande angular, d longo = teleobjetiva. O COP e o campo de visão aparecem na margem inferior do canvas |
| **Superfície de Bézier (1.9)** | *Add object* → tipo *surface*: pontos de controle 16 a 16, linhas da matriz separadas por `;` (ver abaixo); ou *Samples → 3D models → Bezier Surface* (3 retalhos, lida de um `.obj`) |
| **Modo de renderização (3.0)** | Sidebar *Rendering*: *Wireframe* (o SGI do módulo 1, padrão), *Raster (no depth)*, *Z-buffer* ou *Phong* (ver abaixo) |
| **Luz e material (3.0)** | Sidebar *Rendering*: posição da luz pontual (*Light x, y, z*, em coordenadas do mundo), as intensidades *Il* (da luz) e *Ia* (da luz ambiente) e os coeficientes de Phong *ka*, *kd*, *ks* e *n* |
| **Superfície B-Spline (1.10)** | *Add object* → tipo *bspline_surface*: a matriz de controle inteira, de 4×4 a 20×20, linhas separadas por `;` (ver abaixo); ou *Samples → 3D models → Bspline Surface* (16 retalhos, lida de um `.obj`) |

### Perspectiva (Trabalho 1.8)

O centro de projeção (COP) é virtual: fica atrás da window, na normal que passa pelo centro dela, a uma
distância `d` do lado do observador (`COP = VRP + d·VPN`), e acompanha a window na navegação. O que está no
plano da window aparece igual nas duas projeções; o que está além encolhe e o que está entre a window e o COP
cresce. O clipping continua 2D, contra a window, depois da projeção.

Roteiro rápido:

1. *Samples → 3D models → Street* (rua com prédios, meio-fio e faixas recuando em −z) — de frente, na
   paralela, a profundidade some.
2. *Projection → Perspective*: as arestas ao longo de z convergem para o ponto de fuga no centro.
3. Arraste o slider *COP distance d*: para a esquerda (*wide-angle*, d curto) a convergência fica forte; para
   a direita (*telephoto*, d longo) a profundidade achata e a imagem tende à paralela.
4. *File → Import .obj...* com `samples/3d/parallelepiped.obj` (ou *Samples → 3D models → Parallelepiped*)
   carrega o paralelepípedo de um arquivo; orbite com o botão esquerdo para vê-lo em perspectiva.

### Superfícies bicúbicas de Bézier (Trabalho 1.9)

Uma superfície é uma lista de retalhos, e cada retalho é a sua matriz de geometria: 4×4 pontos de controle.
Cada ponto `Q(s,t) = S·M_B·G·M_Bᵀ·Tᵀ` é a soma das 16 *blending functions* `B_i(s)·B_j(t)` vezes os pontos
de controle, e o retalho é desenhado como uma grade de curvas (passo 0,1 em s e em t). Como tudo até agora,
o clipping é 2D, contra a window, depois da projeção.

Exemplo pronto para colar (*Add object* → tipo *surface*): o Dataset 1 do exercício "Plotagem de Superfície
Bézier Bicúbica", escalado por 0,2 e centrado — um retalho de 60×60 em z = 0 com uma elevação no meio:

```
(-30,-30,0),(-30,-10,0),(-30,10,0),(-30,30,0);(-10,-30,0),(-10,-10,20),(-10,10,20),(-10,30,0);(10,-30,0),(10,-10,20),(10,10,20),(10,30,0);(30,-30,0),(30,-10,0),(30,10,0),(30,30,0)
```

Roteiro rápido:

1. *Samples → 3D models → Bezier Surface*: um "terreno" ondulado de 3 retalhos lido de
   `samples/3d/bezier_surface.obj` — de frente aparece o perfil da onda.
2. Orbite com o botão esquerdo (ou *Window rotation* → *Pitch*, 30°): aparece a malha dos 3 retalhos, com
   junções suaves.
3. *Projection → Perspective* e o slider *COP distance d*: as partes mais próximas do COP crescem.
4. Zoom e pan até a superfície cruzar a borda vermelha: as linhas são cortadas na borda.
5. *Add object* → tipo *surface* → cole o exemplo acima e orbite: um retalho com a elevação no meio.
6. Com 15 pontos (ou 5 linhas) aparece o aviso *Invalid object* e nada é adicionado.
7. *File → Export .obj...* e depois *File → Import .obj...*: a mesma superfície volta (gravada com `surf`).

### Superfícies B-Spline (Trabalho 1.10)

O usuário digita **uma** matriz de pontos de controle, de 4×4 até 20×20 (retangular vale), e o SGI a divide
sozinho em sub-matrizes 4×4 deslizantes: uma matriz m×n vira (m−3)·(n−3) retalhos, e retalhos vizinhos dividem
pontos de controle, então se juntam com suavidade. Cada retalho é desenhado por **Forward Differences** — o
`DrawSurfaceFwdDif` de Foley & van Dam com as correções do professor: primeiro as curvas de s constante, depois
as de t constante, só com somas. Como a curva B-Spline do 1.6, a superfície **não passa** pelos pontos de
controle da borda. O clipping continua 2D.

Exemplos prontos para colar (*Add object* → tipo *bspline_surface*):

- O Dataset 1 da seção anterior, agora como B-Spline: um retalho só, e menor — de −10 a 10 em vez de −30 a
  30, porque a B-Spline não interpola a rede:

  ```
  (-30,-30,0),(-30,-10,0),(-30,10,0),(-30,30,0);(-10,-30,0),(-10,-10,20),(-10,10,20),(-10,30,0);(10,-30,0),(10,-10,20),(10,10,20),(10,30,0);(30,-30,0),(30,-10,0),(30,10,0),(30,30,0)
  ```

- Uma matriz 4×6 (4 linhas de 6 pontos, uma folha ondulada em y), que o SGI divide em 3 retalhos:

  ```
  (-75,0,-45),(-45,40,-45),(-15,0,-45),(15,-40,-45),(45,0,-45),(75,40,-45);(-75,0,-15),(-45,40,-15),(-15,0,-15),(15,-40,-15),(45,0,-15),(75,40,-15);(-75,0,15),(-45,40,15),(-15,0,15),(15,-40,15),(45,0,15),(75,40,15);(-75,0,45),(-45,40,45),(-15,0,45),(15,-40,45),(45,0,45),(75,40,45)
  ```

Roteiro rápido:

1. *Samples → 3D models → Bspline Surface*: um morro sobre uma rede 7×7 (16 retalhos) lido de
   `samples/3d/bspline_surface.obj` — de frente aparece o perfil.
2. Orbite com o botão esquerdo (ou *Window rotation* → *Pitch*, 30°): aparece a malha suave dos 16 retalhos.
3. *Projection → Perspective* e o slider *COP distance d*: as partes mais próximas do COP crescem.
4. Zoom e pan até a superfície cruzar a borda vermelha: as linhas são cortadas na borda.
5. *Add object* → tipo *bspline_surface* → cole o Dataset 1: um retalho pequeno dentro da rede (o tipo
   *surface*, com a mesma matriz, chega aos cantos); cole a matriz 4×6: 3 retalhos.
6. Uma matriz 3×4, 21×4 ou com linhas de tamanhos diferentes: aviso *Invalid object*, e nada é adicionado.
7. *File → Export .obj...* e depois *File → Import .obj...*: superfícies e curvas voltam iguais (a superfície
   B-Spline gravada como um `surf` só, as curvas como `curv`).
8. *Samples → Curves* (lê `samples/curves.obj`): uma curva de Bézier e uma B-Spline, ambas lidas do arquivo.

### Pixel shading: rasterização, Z-buffer e Phong (Trabalho 3.0)

Nos modos *raster* o SGI desenha cada pixel ele mesmo, num **framebuffer** próprio (buffer de cor + buffer
de profundidade), e a GUI só exibe a imagem pronta dentro do subcanvas. O framebuffer tem as funções da spec:
**limpar** (cor e profundidade), **desenhar pixel**, **desenhar linha** (Bresenham), **desenhar trapézio
alinhado** (a primitiva de preenchimento), **desenhar triângulo** (dois trapézios, cortados no vértice do
meio) e **desenhar polígono** (pilha de trapézios, regra par-ímpar — vale para côncavo e auto-intersectante).

| Modo | O que faz |
|------|-----------|
| *Wireframe* | O SGI do módulo 1, desenhado com as primitivas do Qt (padrão) |
| *Raster (no depth)* (3.1) | Pontos, retas, polígonos preenchidos e as faces das malhas, rasterizados no framebuffer na ordem do display file, **sem** checar profundidade |
| *Z-buffer* (3.2) | O mesmo, com as faces das malhas testadas no **Z-buffer**: em cada pixel fica a superfície mais próxima. Limpar o framebuffer também limpa as profundidades |
| *Phong* (3.3) | O mesmo, com as faces das malhas iluminadas **por pixel** pelo modelo de Phong: `I = Ia·ka + Il·[kd·(N·L) + ks·(R·V)ⁿ]`, normais interpoladas (*Phong shading*) |

Malhas (*mesh*) são os objetos `.obj` feitos de faces (`f`), como os exportados pelo Blender. No modo
*Wireframe* elas aparecem como antes (as arestas); nos modos *raster*, preenchidas. Só as faces das malhas
passam pelo Z-buffer e pelo Phong: pontos, retas, curvas, superfícies (que são desenhadas como retas) e
polígonos preenchidos entram no framebuffer na ordem do display file, sem profundidade nem iluminação. A luz
não se atenua com a distância (`fatt = 1`). Numa cena pesada (quadro raster acima de 0,2 s, como o toro em
Phong), o arrasto do mouse mostra o wireframe e a imagem raster volta ao soltar o botão.

Roteiro rápido:

1. *Samples → 3D models → Zbuffer Scene*: uma bola atravessando um bloco.
2. *Rendering → Raster (no depth)*: o bloco, desenhado por último, cobre a bola inteira — sem profundidade, vale
   a ordem de desenho.
3. *Rendering → Z-buffer*: a bola aparece na frente e o bloco corta a parte dela que fica atrás — cada pixel
   mostra a superfície mais próxima, em qualquer ordem de desenho.
4. *Rendering → Phong*: a bola ganha volume e brilho especular; o bloco, cujas faces têm vértices próprios, fica
   com faces chapadas e arestas vivas. Orbite com o botão esquerdo: a luz é fixa no mundo, então a iluminação
   muda conforme a vista.
5. Mude *Light x, y, z* (por exemplo z = −300, atrás da cena: só a luz ambiente), *Il* e *Ia* (as
   intensidades da luz e da luz ambiente) e *ka*, *kd*, *ks*, *n* (n grande concentra o brilho).
6. *Samples → 3D models → Sphere* e *Torus* (Clear world antes): o toro esconde a própria metade de trás;
   em *Perspective* a interpolação continua correta (corrigida pela perspectiva).
7. Um polígono preenchido (*Add object* → *wireframe* + *Filled*) e qualquer objeto do módulo 1 também
   aparecem nos modos *raster*, desenhados pelo framebuffer.

### Formato das coordenadas

Padrão exigido pela spec, aceito no campo *Coordinates*:

```
(x1, y1),(x2, y2),...
```

- **point** → exatamente 1 coordenada: `(0, 0)`
- **line** → exatamente 2 coordenadas: `(-10, 0),(10, 0)`
- **wireframe** → 2 ou mais; com 3+ o polígono é fechado automaticamente:
  `(-10,-10),(10,-10),(10,10),(-10,10)`

O parsing usa `list(eval(...))` (diretiva da spec), isolado em
[`src/persistence/parser.py`](../src/persistence/parser.py).

Desde o Trabalho 1.7 o mundo é 3D: todo tipo aceita `(x, y, z)`, e um `(x, y)` vale `(x, y, 0)`.

- **object3d** (modelo de arame) → pontos em **pares**, um segmento por par:
  `(0,0,0),(50,0,0),(0,0,0),(0,50,0),(0,0,0),(0,0,50)` (três arestas saindo da origem)
- **surface** (superfície bicúbica de Bézier, 1.9) → as **linhas** da matriz de geometria separadas por `;`,
  4 pontos por linha; cada 4 linhas (16 pontos) formam um retalho:
  `(x11,y11,z11),(x12,y12,z12),(x13,y13,z13),(x14,y14,z14);(x21,y21,z21),...;...`
- **bspline_surface** (superfície bicúbica B-Spline, 1.10) → a matriz de controle **inteira**, de 4×4 a
  20×20, linhas separadas por `;`; o SGI a divide sozinho em sub-matrizes 4×4:
  `(x11,y11,z11),(x12,y12,z12),...;(x21,y21,z21),(x22,y22,z22),...;...(xij,yij,zij)`

## Trabalho 4.0 — Bípede animado (modelos hierárquicos)

Um personagem bípede modelado como uma hierarquia de juntas e animado em OpenGL (pipeline fixo, pilha de
matrizes `glPushMatrix`/`glPopMatrix`), com os dois movimentos pedidos — **andar** e **correr** — e mais
**pular** e **parado** — e um jogo: pegar todos os peixes no largo de uma vila piscatória açoriana,
contra o relógio.
São dois personagens, trocados com **C**:

- **Pescador açoriano** (o padrão): personagem original **modelado no Blender** e movido pela **captura de
  movimentos da turma** (INE 5420, 2018.1): parado, andar, correr e pular são trechos dessas capturas.
- **Robô**: o mesmo esqueleto procedural do começo do trabalho, com marchas por trajetória dos pés e
  cinemática inversa.

É um programa à parte do SGI; rode da raiz do repositório:

```bash
uv run python -m trabalho4.main
```

| Ação | Como |
|------|------|
| **Andar** para um lado | segurar **W A S D** ou as **setas** — o lado é o da tela: **W**/**↑** para dentro dela, **S**/**↓** para a câmera, **A**/**←** e **D**/**→** para os lados; duas teclas juntas dão a diagonal |
| **Correr** | segurar **Shift** junto com a direção |
| **Parar** | soltar as teclas de direção |
| **Pular** | **Espaço** |
| **Nova rodada** | **R** |
| **Trocar personagem** | **C** (pescador ↔ robô) |
| **Texturas da IA no pescador** | **T** (liga/desliga: cores chapadas ↔ texturas geradas por IA) |
| **Orbitar a câmera** | arrastar com o botão esquerdo |
| **Zoom** | scroll do mouse |

O personagem gira até o lado pedido (360°/s) enquanto anda. A barra de status mostra o personagem, a
marcha atual e a velocidade; a câmera acompanha o personagem. Se a janela perde o foco, ele para.

Roteiro rápido:

1. O **pescador** abre parado, respirando como o ator da captura. Ande (**W**), corra (**Shift**) e pule
   (**Espaço**): cada marcha é um trecho da captura de movimentos, em laço sem emenda (o andar tem duas
   passadas), e o personagem desloca-se com a velocidade que o ator tinha na captura. Parado, o pulo é
   um salto com giro: uma volta inteira no ar, e ele fica virado para onde pousou. Andando ou correndo,
   é um salto reto: ele freia no agachamento e voa à frente à velocidade que tinha, como o robô. Os dois
   alcançam os atuns. Nas curvas ele gira sobre o pé apoiado; trocar de direção ou de marcha no
   meio de uma transição continua de onde ela está. As peças do modelo do Blender seguem os ossos do
   esqueleto capturado pela pilha de matrizes. Aperte **T** para tirar as texturas geradas por IA (o
   pescador volta às cores chapadas do modelo) e **T** de novo para recolocá-las. Aperte **C** para o
   robô; os passos seguintes descrevem o robô.
2. Robô parado: membros esquerdos em laranja, direitos em azul. A hierarquia é
   pelve → tronco → cabeça e braços (ombro → cotovelo → mão), e pelve → coxa → canela → pé.
3. Segure **W** (andar, ~1,1 m/s): os passos começam no lugar e se alongam; o pé de apoio fica cravado
   no chão enquanto o corpo passa sobre ele (não patina), sempre há um pé no chão e, nas trocas de apoio,
   os dois; o quadril sobe e desce ~3 cm.
4. Segure **Shift** também (correr, ~3,2 m/s): tronco inclinado, braços dobrados, joelho do balanço até
   ~110°. Na sombra aparece a **fase aérea**: duas vezes por passada os dois pés saem do chão.
5. Solte as teclas: os passos encurtam até o robô parar de pé, sem voltar para trás nem arrastar o pé
   (~0,4 m andando, ~0,9 m correndo). Alterne andar e correr a qualquer instante: a pose passa de uma
   marcha à outra suavemente e, se o robô estiver no ar, ele completa o voo antes de pousar.
6. **A**/**D** e as diagonais: o robô vira para o lado pedido girando sobre o pé apoiado. Arraste para ver
   de frente, de lado ou de cima — as direções seguem a câmera.
7. **Espaço**: salto com os dois pés — agacha com os braços para trás, impulsiona na ponta dos pés
   balançando os braços para cima, voa ~0,5 s (o quadril sobe ~35 cm, joelhos encolhidos), pousa
   amortecendo e volta ao que as teclas pedem. Correndo, o mesmo pulo vira salto em distância: no ar o
   corpo segue à velocidade da corrida (~1,8 m de voo). Apertado no ar, entre duas passadas da corrida,
   o pulo sai no próximo toque do pé.
8. **Jogo:** o largo da vila é de calçada portuguesa (ondas de basalto e uma rosa dos ventos) e abre para
   o cais, com os barcos de pesca balançando, o molhe e o farol; nos outros lados, muros de pedra com
   hortênsias, as casas caiadas com cunhais de basalto, a igreja, o moinho girando num monte, pastos com
   vacas e, do outro lado do mar, o Pico; gaivotas circulam sobre o porto. Tudo montado com a pilha de
   matrizes (arraste a câmera para ver por cima). Há 12 peixes nadando no ar: as 8 douradas, na altura
   da cintura, se pegam andando ou correndo; os 4 atuns estão alto demais e só com um pulo embaixo deles
   (a sombra no chão mostra onde ficar). A barra de status mostra os peixes pegos e o tempo, que para
   quando todos foram pegos; **R** recomeça. O cais e os muros seguram o
   personagem dentro do largo.

O programa não precisa do Blender: o modelo (`trabalho4/assets/fisherman.obj`/`.mtl`) e as capturas em
BVH (`trabalho4/assets/mocap/`) já estão no repositório. Para regerá-los com o Blender instalado:

```bash
blender -b --factory-startup --python trabalho4/blender/fbx_to_bvh.py -- captura.fbx captura.bvh
```

```bash
blender -b --factory-startup --python trabalho4/blender/make_fisherman.py -- trabalho4/assets/mocap/walk.bvh trabalho4/assets/fisherman.obj trabalho4/blender/fisherman.blend
```

O arquivo `trabalho4/blender/fisherman.blend` abre o modelo no Blender.

As **texturas do pescador** (`trabalho4/assets/textures/`: lã, lona, couro, borracha, palha e vime) foram
geradas por **IA gerativa** com um modelo aberto, o Stable Diffusion Turbo, rodando no próprio Mac. O
processo, os prompts e as imagens intermediárias estão em
[`docs/design/trabalho-4.0-modelo-hierarquico.md`](design/trabalho-4.0-modelo-hierarquico.md#ia-gerativa-no-personagem-as-texturas-do-pescador).
O jogo só lê as imagens. Para regerá-las (na primeira vez o uv baixa o PyTorch e ~2,6 GB de pesos do
modelo), gere as candidatas e copie as escolhidas (`CHOSEN` no script) para os assets:

```bash
uv run --script trabalho4/genai/make_textures.py candidates
```

```bash
uv run --script trabalho4/genai/make_textures.py pick
```

O desenho do modelo (hierarquia, marchas, cinemática inversa das pernas, ancoragem dos pés, captura de
movimentos e o modelo do Blender):
[`docs/design/trabalho-4.0-modelo-hierarquico.md`](design/trabalho-4.0-modelo-hierarquico.md).

## Rodar os testes

```bash
uv run pytest
```

Cobrem o núcleo geométrico sem precisar de GUI: `geometry`, `viewport` (incluindo a garantia de
**não-distorção**: quadrado continua quadrado), `display_file`/objetos e `parser`. A camada GUI é só
borda (PyQt) e não é coberta por testes automatizados.

Os testes do Trabalho 4.0 (`tests/trabalho4/`) cobrem o núcleo do robô, também sem OpenGL: a hierarquia
(composição das matrizes, isolamento push/pop), as marchas (antifase, laço sem saltos, braços contra as
pernas, duty factors) e o animador (pé de apoio sem deslizar e no chão, ritmo constante, fase aérea,
transições sem saltos nem pé deslizando, virar sobre o pé apoiado, direção pelas teclas, partir e
parar sem passo para trás, salto), as regras do jogo (pegar peixes, os atuns só com pulo, relógio,
limites do largo) e o pescador (leitura de BVH, reprodução dos trechos da captura, peças do modelo nas juntas,
texturas pelo `map_Kd` com coordenadas por projeção planar).

## Notas de ambiente

- **Python:** o uv seleciona uma versão com wheels do PyQt6 disponíveis (atualmente 3.13). O código
  exige `>=3.11`.
- **Binding Qt:** usamos **PyQt6** (e não PyQt5) por ter wheels pré-compiladas mais atuais. Se algum dia
  for preciso trocar de binding, a mudança fica contida na camada `src/gui/` — o domínio não importa Qt.
- **Headless / CI:** para rodar a GUI sem display (só para checar import/render), use
  `QT_QPA_PLATFORM=offscreen uv run python src/main.py`.
- **OpenGL (Trabalho 4.0):** usa o pipeline fixo (OpenGL 2.1, perfil de compatibilidade — o padrão do
  `QOpenGLWidget`), presente no macOS, Windows e Linux. Precisa de display: o modo `offscreen` não
  cria contexto OpenGL.

## Estrutura executável

```
src/
  domain/        núcleo gráfico (Python puro, testável)
  persistence/   parsing de entrada (.obj virá no 1.3)
  app/           controller + render_pipeline (a espinha dorsal)
  gui/           PyQt6 (só as bordas)
  main.py        ponto de entrada
trabalho4/       Trabalho 4.0 (robô bípede), à parte do SGI
  hierarchy/     esqueleto, marchas e animador (Python puro, testável)
  game.py        regras do jogo: peixes, relógio, limites do largo (Python puro, testável)
  fisherman.py   o pescador: trechos da captura usados como marchas, modelo do Blender
  assets/        modelo (OBJ/MTL), texturas geradas por IA e capturas de movimento (BVH)
  blender/       scripts do Blender (FBX → BVH, modelo do pescador) e o .blend
  genai/         texturas e conceito do pescador por IA gerativa (Stable Diffusion Turbo, local)
  scenery.py     a vila açoriana em volta do largo (modelos hierárquicos, texturas pintadas)
  gl_shapes.py   sólidos unitários, pilha de matrizes ao vivo ou "assada", texturas
  fish_models.py os peixes do jogo: douradas e atuns (modelos hierárquicos, cauda que balança)
  gl_view.py     desenho OpenGL (QOpenGLWidget): câmera, luz, sombras, personagem e peixes
  main.py        janela, relógio e teclado
tests/           testes do núcleo (os do Trabalho 4.0 em tests/trabalho4/)
```

Detalhes de arquitetura e do plano 2D→3D: [`docs/design/trabalho-1.1-sketch.md`](design/trabalho-1.1-sketch.md).
