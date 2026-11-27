# Esboço de arquitetura — SGI (base no Trabalho 1.1, preparada para 3D)

> Documento de projeto (sketch). Descreve **como** o sistema será estruturado, não o código final.
> Objetivo: Clean Code + baixo acoplamento + modularização. O núcleo gráfico (domínio) não conhece a GUI.
>
> **Escopo imediato (1.1):** CG 2D com display file (ponto, reta, wireframe), transformada de viewport,
> panning e zoom do window.
>
> **Escopo futuro considerado no desenho** (specs em `docs/trabalhos/`): transformações 2D (1.2),
> rotação de window + coordenadas normalizadas SCN + I/O `.obj` (1.3), clipping + polígono preenchido (1.4),
> curvas 2D (1.5/1.6), **3D: Point3D/Object3D + projeção paralela (1.7) e perspectiva (1.8)**,
> superfícies bicúbicas (1.9/1.10). Os trabalhos 2.0 e 4.0 saem do SGI (Blender, OpenGL); o 3.0
> (*pixel shading*, na variante que estende o SGI) volta a ele e só acrescenta o estágio `RASTER` no fim do
> pipeline (ver "Estado no 3.0").

## 1. A decisão central: 2D→3D é uma mudança de *pipeline*, não de reescrita

O arco inteiro do módulo 1 converge para **uma única espinha dorsal**: um pipeline de renderização com
estágios fixos. Cada trabalho **insere um estágio** ou **acrescenta um tipo de objeto** — nunca reescreve
o que já existe. Sair de 2D para 3D é **inserir o estágio de projeção**, não trocar o sistema.

```
coords do mundo (2D hoje → 3D no 1.7)
   → [transformações do objeto]         (1.2 2D, 1.7 3D)
   → [normalização / view → SCN]        (1.3: rotação da window mora aqui)
   → [projeção 3D→2D]                    (1.7 paralela, 1.8 perspectiva)   ← estágio que "não existe" em 2D
   → [clipping 2D]                       (1.4; curvas/superfícies 1.5+)
   → [transformada de viewport]          (1.1)
   → desenhar SÓ ponto/linha             (1.1, para sempre — exigência da spec)
   → [RASTER: pixels no framebuffer]     (3.0, só nos modos raster: o SGI desenha cada pixel)
```

Consequência de projeto: o controller **não** tem um método `render` monolítico. Tem uma **lista ordenada
de estágios**. Em 2D a lista é `[normalize?, clip, viewport]`. Em 3D vira `[..., project, clip, viewport]`.
Passar de 2D a 3D = inserir um item na lista + trocar o tipo de coordenada. Nada mais.

## 2. Princípios que guiam o desenho

- **Camadas com dependência para dentro:** `gui` → `app` → `domain`. O domínio nunca importa Qt.
- **Uma responsabilidade por módulo.**
- **Matemática pura e testável:** matrizes, projeção e transformada de viewport são funções puras.
  Desenho e eventos Qt ficam nas bordas.
- **Coordenadas homogêneas, dimensão-agnósticas:** um ponto é um vetor homogêneo. Em 2D `[x, y, 1]`,
  em 3D `[x, y, z, 1]`. **Nada de `Point2D` no nome** — a base já nasce genérica para o 1.7 não exigir
  renomear tudo (ver §3.1).
- **O renderer sempre desenha só ponto e linha.** Todo objeto complexo (wireframe, curva, superfície,
  3D projetado) sabe se **decompor em segmentos** antes de chegar no desenho. A restrição da spec
  ("só drawPoint/drawLine") vira a garantia que mantém a GUI trivial para sempre.
- **No premature abstraction:** só criamos os seams que os specs *comprovadamente* exigem (pipeline,
  hierarquia de objetos, estratégia de projeção). Não construímos máquinas 3D agora — deixamos a costura
  pronta e cortada, sem material dentro.

## 3. Mapa de camadas

```
┌───────────────────────────────────────────────────────────────┐
│  gui/            (PyQt — bordas: eventos, pixels, botões)       │
│    main_window.py       janela, menus, lista de objetos         │
│    viewport_widget.py   canvas: SÓ drawPoint/drawLine           │
│    object_dialog.py     diálogo "adicionar objeto" (+cor, +fill)│
│    transform_dialog.py  entrada de transformações (a partir 1.2)│
│    (3.0: nos modos raster o canvas só exibe o framebuffer)     │
└───────────────▲───────────────────────────────────────────────┘
                │ depende de
┌───────────────┴───────────────────────────────────────────────┐
│  app/            (orquestração — sem Qt; pixels só no RASTER)   │
│    controller.py        estado + monta e roda o pipeline        │
│    render_pipeline.py   lista ordenada de estágios (a espinha)  │
│    rasterizer.py        estágio RASTER: comandos → pixels (3.0) │
└───────────────▲───────────────────────────────────────────────┘
                │ depende de
┌───────────────┴───────────────────────────────────────────────┐
│  domain/         (núcleo gráfico — Python puro, testável)       │
│    geometry.py          vetor homogêneo n-D + matrizes n×n      │
│    transforms.py        fábricas de matriz (translate/scale/rot)│
│    objects.py           GraphicObject: Point/Line/Wireframe/... │
│    curves.py            blending functions de Bézier (1.5)      │
│    bspline.py           B-Spline uniforme, Forward Diff. (1.6)  │
│    surfaces.py          retalhos bicúbicos de Bézier (1.9)      │
│    bspline_surface.py   superfícies B-Spline por FD (1.10)      │
│    display_file.py      coleção nomeada + cache de coords SCN   │
│    window.py            região de mundo + pan/zoom/rotate       │
│    normalization.py     mundo → SCN (view transform)            │
│    projection.py        3D→2D (estratégia: paralela/perspectiva)│
│    clipping.py          ponto/linha/polígono/curva              │
│    viewport.py          SCN/2D → tela (sem distorcer)           │
│    framebuffer.py       cor + Z-buffer, pixel/reta/trapézio (3.0)│
│    lighting.py          iluminação de Phong por pixel (3.0)     │
│  persistence/    (nome `persistence`, não `io`: `io` colidiria │
│    obj_descriptor.py    com a stdlib) — leitura/escrita .obj    │
│    parser.py            parse de "(x,y[,z]),..." e de ";" (1.9) │
└────────────────────────────────────────────────────────────────┘
```

> **1.1 não cria tudo isto.** Cria só `geometry`, `objects` (3 tipos), `display_file`, `window`, `viewport`,
> `parser`, `controller`, e a GUI mínima. Os demais módulos são **onde** cada trabalho futuro entra — listados
> agora para que o 1.1 já ponha as coisas no lugar certo e nada precise mudar de lugar depois.

> **Estado no 1.2 (implementado).** As duas costuras que o 1.2 pedia foram preenchidas **sem** reescrever
> estágio algum: nasceu `domain/transforms.py` (fábricas de matriz + `apply` genérico, §4.2) e
> `gui/transform_dialog.py` (lista de transformações a compor, §6). A composição da lista em uma única
> matriz mora em `app/transform_request.py` (value objects `Translate`/`Scale`/`Rotate` + `build_matrix`),
> mantendo a GUI fina e o domínio sem Qt. Cor por objeto entrou como atributo RGB em `GraphicObject`
> (default preto) e viaja até a GUI pelos comandos neutros `DrawPoint`/`DrawLine`, que agora carregam `color`
> — o pipeline (§5) não mudou de forma, só passou a ler `obj.color`.

> **Estado no 1.3 (implementado).** As três costuras que o 1.3 pedia estavam pré-cortadas e foram apenas
> preenchidas, sem reescrever estágio algum. (1) **Rotação da window:** `domain/window.py` ganhou `angle`,
> `rotate(dθ)` e os vetores de base (`up_vector`/`right_vector`); o `pan` passou a mover ao longo dos eixos
> da window (respeita o "para cima" do usuário) — em θ=0 é idêntico ao 1.2, sem regressão. (2) **Sistema de
> Coordenadas Normalizado (SCN):** nasceu `domain/normalization.py` (§4.6) com `world_to_scn_matrix` =
> `compose(translate(-centro), rotation(-angle), scaling(2/w, 2/h))`; é ele que gira o mundo na direção
> contrária à da window. O estágio `normalize` foi **inserido** no pipeline (§5) entre `to_segments` e
> `viewport` — a lista virou `[to_segments, normalize(SCN), viewport]`, exatamente o desenho previsto.
> **Decisão:** o SCN é recalculado **a cada frame** no pipeline (a spec permite "na cache *ou* na hora do
> desenho"); escolhido por simplicidade/corretude, sem risco de cache stale. As coordenadas de mundo em
> `obj.coordinates` **nunca** mudam com a rotação — `display_file.py` não precisou mudar. (3) **Viewport
> desacoplado da window:** `domain/viewport.py` agora mapeia o quadrado fixo `[-1,1]²` (não mais os limites
> da window), mantendo o fit isotrópico anti-distorção. **I/O `.obj`:** `persistence/obj_descriptor.py`
> (§4.10) transcreve/lê Wavefront `.obj` (`o`/`v`/`p`/`l`, índices 1-based globais); cor **não** é gravada
> (fica no default preto na leitura) para manter o arquivo 100% padrão. GUI: campo de ângulo + botões de
> rotação na sidebar e menu *File → Import/Export .obj*; o `viewport_widget` continua desenhando só
> `drawPoint`/`drawLine` — imune à mudança, como projetado.

> **Estado no 1.4 (implementado).** A costura que o 1.4 pedia — o estágio de **clipping** — estava pré-cortada
> em §4.8 e foi apenas preenchida: nasceu `domain/clipping.py` (funções puras, sobre `Point`) e o estágio
> `CLIP` foi **inserido** no pipeline (§5) entre `normalize` e `viewport`, virando
> `[to_segments, normalize(SCN), CLIP, viewport]`. Clipa-se em **espaço SCN** contra o quadrado fixo `[-1,1]²`
> (que já é a moldura do subcanvas em pixels), então a transformada de viewport recebe **só** o que sobra do
> clip — exigência da spec. Três técnicas: **clipagem de pontos** (`clip_point`), **duas** de reta
> intercambiáveis por radio button — **Cohen-Sutherland** e **Liang-Barsky** (enum `LineClipper`, selecionado
> no `Controller` e lido pelo pipeline a cada frame) —, e **polígono** por **Sutherland-Hodgman**
> (`sutherland_hodgman`). **Moldura/viewport menor que a área de desenho:** já existia desde 1.3 (o subcanvas
> com `margin=20`), então nada mudou aqui — geometria fora da window vazava na margem e agora **some** na
> borda vermelha, provando o clip. **Polígono preenchido:** `GraphicObject` ganhou o atributo `filled` (default
> `False`, escolhido na criação via checkbox no `ObjectDialog`; só vale para wireframe). Aqui está a **única**
> exceção ao "só `drawPoint`/`drawLine`": a spec 1.4 pede explicitamente as primitivas de preenchimento, então
> um wireframe `filled` é clipado por Sutherland-Hodgman e emitido como o comando neutro **`DrawPolygon`**, que
> a GUI pinta com `drawPolygon`; wireframes não preenchidos continuam saindo como `DrawLine`. `filled` **não**
> é gravado no `.obj` (fica geometria pura, coerente com a decisão de cor do 1.3).

> **Estado no 1.5 (implementado).** As duas costuras que o 1.5 pedia estavam pré-cortadas e foram apenas
> preenchidas, sem reescrever estágio algum. (1) **Novo tipo de objeto `Curva2D`:** nasceu `domain/curves.py`
> (matemática pura das *blending functions* de Bézier — a matriz `M_B` da Eq. 5.22 dos slides, amostragem
> incremental com passo `t = 1/k`) e `objects.py` ganhou `ObjectType.CURVE` + a subclasse `Curve2D`. Uma
> `Curve2D` guarda a lista de **pontos de controle** (4, 7, 10, …: 4 no 1º segmento, +3 por segmento extra,
> ponto de junção compartilhado ⇒ continuidade **G(0)** no mínimo, exatamente o que a spec pede) e implementa
> `to_segments()` amostrando a curva — então ela desenha e clipa como qualquer outro objeto, **sem** tocar na
> GUI (que continua só `drawPoint`/`drawLine`). (2) **Clipping da curva pelo método dos slides (5.6):** é
> **clipagem de pontos** sobre os pontos gerados, não clipagem de segmentos contra a borda. O pipeline (§5)
> ganhou o ramo `_clip_curve_object`: amostra a curva, leva cada ponto a SCN, testa com `clip_point`, e emite
> `DrawLine` só nos trechos em que **ambos** os extremos sobrevivem — a curva é desenhada "até onde quero" e
> some ao sair da window. A lista de estágios não mudou de forma; a curva é só mais uma fonte de comandos
> neutros. **Entrada:** o `ObjectDialog` já itera `ObjectType`, então "curve" aparece sozinho; o placeholder
> das coordenadas vira dinâmico avisando o formato `(x1,y1),…` com contagem 4/7/10/… O parser (`eval` da spec)
> aceita a lista sem mudança. **`.obj`:** curvas são **puladas** na exportação (o subconjunto `p`/`l` usado
> não expressa pontos de controle sem a extensão pesada `curv`/`cstype`; coerente com cor/`filled` também não
> gravados). O 1.5 não exige `.obj` para curvas. **Amostragem (`k`)** é constante (`Curve2D.STEPS_PER_SEGMENT`),
> não exposta na GUI — a spec pede a curva e seu clipping, não uma resolução ajustável. **Samples de curva:**
> como o `.obj` não carrega pontos de controle, os exemplos de curva moram em código (`gui/curve_samples.py`,
> dados puros) e o menu *Samples → Curves (Bézier)* os adiciona pelo mesmo caminho de uma curva digitada
> (string `(x,y),…` → `controller.add_object`). `Controller.unique_name` virou público para o segundo clique
> num mesmo sample ganhar nome novo em vez de colidir.

> **Estado no 1.6 (implementado).** O 1.6 **acrescentou um tipo de objeto** —
> B-Spline cúbica uniforme por **Forward Differences** — sem reescrever estágio
> algum, exatamente o mesmo movimento do 1.5. Nasceu `domain/bspline.py`
> (matemática pura, sem numpy) e `objects.py` ganhou `ObjectType.BSPLINE` + a
> subclasse `BSpline`. **Duas diferenças de projeto em relação à Bézier**, e só
> elas: (1) **Método de amostragem.** A `Curve2D` avalia `T·M_B·G` por `t`; a
> B-Spline **não** — a spec pede Forward Differences, então `bspline.py`
> precomputa o estado de diferenças `[f, Δf, Δ²f, Δ³f]` (matriz base `M_BS`,
> `M_BS·G` por eixo) e avança a cúbica **só com somas**. É um motor de amostragem
> novo, por isso módulo separado de `curves.py` — fundir esconderia o método que
> está sendo avaliado. (2) **Estrutura de segmentos.** A Bézier encadeia de 3 em
> 3 (4/7/10…); a B-Spline uniforme usa **janela deslizante de 4**: `N` pontos ⇒
> `N-3` segmentos, qualquer `N≥4`, e **não interpola** os extremos (começa em
> `(P1+4P2+P3)/6`). **Reuso sem mudança de forma:** `BSpline` expõe
> `generated_points()`/`to_segments()` como a `Curve2D`, então o ramo
> `_clip_curve_object` do pipeline (§5) passou a atender `CURVE` **e** `BSPLINE`
> — clipagem por point-clipping dos pontos gerados (slides 5.6), sem estágio novo.
> A GUI continua só `drawPoint`/`drawLine`. **Entrada:** o `ObjectDialog` já itera
> `ObjectType` ⇒ "bspline" aparece sozinho; o placeholder vira dinâmico avisando
> "4 or more points". **`.obj`:** B-Splines são **puladas** na exportação, como as
> curvas de Bézier (o subconjunto `p`/`l` não expressa pontos de controle).
> **Samples:** `gui/curve_samples.py` ganhou `BSPLINE_SAMPLES` (os 10 pontos do
> exercício 1.4.3 escalados + o caso mínimo de 4 pontos) e o menu *Samples →
> B-Splines* os adiciona pelo mesmo caminho de uma B-Spline digitada.

> **Estado no 1.7 (implementado).** As duas costuras do plano 2D→3D (§8) foram usadas exatamente como
> previstas. (1) **Coordenada dimensão-agnóstica:** o **Ponto3D** da spec é o próprio `geometry.Point` com
> 3 coordenadas — nenhum tipo renomeado. Ele ganhou `transformed(matriz)`; as 3 transformações básicas são
> matrizes 4×4 de `transforms.py` (`translation(dx,dy,dz)`, `scaling(sx,sy,sz)` e as novas
> `rotation_x/y/z`). **O mundo passou a ser 3D:** o controller eleva a entrada `(x, y)` para `(x, y, 0)`
> (`Point.lifted`) e o `.obj` passou a manter o z, então todo objeto criado na GUI aceita transformações 3D;
> o mundo 2D dos trabalhos anteriores vive no plano z = 0. Os passos de transformação (`Translate`/`Scale`/
> `Rotate`) seguem a dimensão do objeto, então objetos planares ainda recebem as matrizes 3×3 do 1.2.
> (2) **Projeção como estágio:** nasceu `domain/projection.py` (§4.7) com o algoritmo de **projeção paralela
> ortogonal** visto em aula: `view_matrix` translada o VRP para a origem, `transforms.angles_to_z` determina
> os ângulos do VPN com X e Y, rotações em X e Y alinham o VPN com Z — **ao final o VPN é (0, 0, 1)**, coberto
> por teste — e uma rotação em Z alinha o VUP com Y (é o "−ângulo" da rotação de window do 1.3);
> `parallel_orthogonal` é a matriz que zera z ("ignore todas as coordenadas Z").
> `normalization.world_to_scn_matrix` compõe view → **PROJECT** → normalização (2/w, 2/h) numa única matriz
> 4×4, agora construída **uma vez por frame** no pipeline (antes era refeita a cada ponto); `map_to_scn`
> devolve o ponto SCN já em 2D, então clipping, viewport e GUI não mudaram, e todos os testes de SCN do 1.3
> passam sem alteração. **Objeto3D:** `objects.Object3D` (`ObjectType.OBJECT3D`) guarda literalmente a lista
> de segmentos (pares de pontos 3D), achatada em `coordinates` para o `transform` herdado mover tudo com uma
> matriz; `center()` usa os vértices distintos (a média crua dos extremos pesaria cada canto pelo número de
> arestas). Ele desenha pelo ramo de clipagem de retas, como um wireframe — nenhum ramo novo no pipeline.
> **Rotação em torno de eixo arbitrário:** `transforms.rotation_about_axis(ponto, direção, θ)` leva o eixo à
> origem, alinha com Z (a **mesma** `alignment_with_z` da projeção), roda θ em Z e desfaz; os eixos
> principais são casos particulares. Validada contra a fórmula de Rodrigues. **Window 3D:** `window.py`
> virou VRP, VPN, VUP, largura e altura. O VRP é o **centro** da window (a spec permite usar um ponto da window
> como VRP; o centro faz toda rotação pivotar no meio da vista). O construtor por limites do 1.1–1.3 continua
> valendo (window no plano z = 0 olhando para +z), por isso o mundo 2D aparece igual. Navegação: `pan` ao
> longo dos eixos da própria window em 3D, `zoom`, e `rotate(Δ, eixo)` em torno dos eixos da window — roll
> (VPN, a rotação do 1.3), pitch (vetor direita) e yaw (VUP) —, aplicando à window a própria rotação em eixo
> arbitrário, como o 1.3 sugeria ("considere a window como um objeto gráfico qualquer"); VPN/VUP são
> reortonormalizados a cada giro. **GUI:** diálogo de transformação 3D (dz/sz; eixo X/Y/Z/arbitrário passando
> pelo pivô), tipo `object3d` no diálogo de objeto (pontos em pares, um segmento por par), combo de eixo +
> *Reset view* na sidebar, órbita com arrasto do botão **esquerdo** (o do meio continua sendo pan) e leitura de
> VRP/VPN na margem do canvas. **`.obj`:** elementos agrupados por `o`; um objeto de um só `p`/`l` mantém o
> mapeamento do 1.3, um objeto com vários elementos ou com faces `f` (export do Blender) vira `Object3D` com
> arestas deduplicadas; a exportação do `Object3D` escreve os vértices distintos e um `l i j` por segmento.
> Samples em `samples/3d/` (eixos, cubo em faces, pirâmide, paralelepípedo, casa 3D — que vista de frente é a
> casa 2D) no menu *Samples → 3D models*. **Correção:** B-Splines agora são de fato puladas na exportação,
> como a decisão do 1.6 dizia (antes viravam um wireframe dos pontos de controle).

> **Estado no 1.8 (implementado).** A costura que o 1.8 pedia — trocar a translação da view (COP em vez de
> VRP) e a matriz do passo PROJECT — estava pré-cortada em `projection.py` e foi preenchida sem estágio novo.
> **Projeção como estratégia:** nasceu a interface `Projection` (`view_origin` = o ponto levado à origem no
> passo 1, `projection_matrix` = o passo 4, `matrix(window)` = passos 1–4 compostos) com duas implementações:
> `ParallelProjection` (o 1.7, intocado) e `PerspectiveProjection(cop_distance)`, o algoritmo da aula:
> **transladar o COP para a origem**, determinar os ângulos do VPN com X e Y e alinhá-lo com Z (a mesma
> `view_matrix` da paralela) e **projetar com a matriz de perspectiva**, dividindo por W. **COP virtual atrás
> do plano de projeção:** o COP fica na normal da window, pelo centro, a uma distância `d` do lado do
> observador — `COP = VRP + d·VPN`; nunca é desenhado e acompanha a window em pan/órbita/zoom. Como o VPN
> deste SGI aponta da window para o observador (mão direita, desde o 1.7), após o alinhamento a cena fica em
> −z e a window em `z = −d`: a matriz é a da aula com `d → −d`, `W = −z/d` (profundidade/d) e
> `x_p = x/W`, `y_p = y/W` (semelhança de triângulos). Pontos no plano da window têm W = 1 e não mudam — o
> mundo 2D (z = 0) aparece idêntico nas duas projeções. **Normalização:** a imagem cai no plano da window,
> centrada no centro dela, então a mesma escala `2/w, 2/h` serve; `world_to_scn_matrix(window, projection)`
> continua sendo **uma** matriz 4×4 por frame, e a única parte não linear é a divisão por W ao mapear cada
> ponto (`geometry.homogeneous_product` expõe o vetor com W antes da divisão). **O que fica atrás do COP:** a
> divisão só vale na frente do COP (W ≤ 0 espelharia a geometria ou dividiria por zero), então
> `trim_segment_to_front`/`trim_polygon_to_front` cortam antes da divisão o que está atrás dele — no espaço
> homogêneo, onde interpolar equivale a interpolar no mundo, porque as matrizes são lineares —, e um ponto
> atrás do COP não é projetado. Isso **não** é clipping contra a window: o clipping continua **2D**, em SCN,
> depois da projeção, como a spec pede. Na paralela W ≡ 1 e nada é cortado. **Pipeline (§5):** a lista de
> estágios não mudou; `render(..., projection)` recebe a projeção escolhida e os ramos ponto/curva/reta/
> polígono só passaram a usar os mapeadores que respeitam o COP (`map_to_scn` devolve `None` atrás dele,
> `map_segment_to_scn`/`map_polygon_to_scn` aparam). **Grande angular × teleobjetiva:** `d` curto ⇒ campo de
> visão largo e convergência forte; `d` longo ⇒ campo estreito e profundidade achatada, tendendo à paralela.
> **GUI:** seção *Projection* na sidebar (rádio *Parallel orthogonal* / *Perspective*, slider logarítmico de
> `d` entre 25 e 5000 com as pontas *wide-angle* ↔ *telephoto*, sincronizado com um campo numérico) e leitura
> do COP e do FOV horizontal na margem inferior do canvas. O `Controller` guarda a projeção (default:
> paralela, então 1.1–1.7 seguem iguais) e expõe `set_projection`, `center_of_projection` e `field_of_view`.
> **Samples:** `samples/3d/street.obj`, uma rua com 8 prédios (paralelepípedos), meio-fio e faixas recuando
> em −z: em perspectiva as arestas ao longo de z convergem para o ponto de fuga no centro; na paralela de
> frente colapsam em pontos. O `samples/3d/parallelepiped.obj` do 1.7 atende ao "carregar um paralelepípedo
> de um .obj". **Testes:** o exercício do tetraedro em sala (COP (50, 250, 40)) reproduzido numericamente, a
> imagem como interseção do projetor com o plano da window, projetores convergindo no COP, `d → ∞` tendendo à
> paralela e o corte atrás do COP.

> **Estado no 1.9 (implementado).** O 1.9 é o caso "acrescenta um tipo de objeto": nenhum estágio novo e
> nenhuma mudança na lógica de `render()`. **Matemática:** nasceu `domain/surfaces.py` (funções puras, como
> `curves.py`). Um retalho é a sua matriz de geometria G, 4×4 pontos de controle P_ij, e `patch_point(G, s, t)`
> calcula Q(s,t) = S·M_B·G·M_Bᵀ·Tᵀ por eixo — a soma das **16 blending functions** B_i(s)·B_j(t) vezes
> P_ij. Os pesos S·M_B e M_Bᵀ·Tᵀ são os da curva do 1.5, agora públicos em `curves.blending_weights(t)`: a
> matriz de Bézier continua num lugar só. `sample_patch(G, n)` amostra o retalho numa grade (n+1)×(n+1) em
> (s, t), passo 1/n (`STEPS_PER_PATCH = 10`): cada linha da grade é uma curva de s constante, cada coluna uma
> de t constante. **Objeto:** `BezierSurface` (`ObjectType.SURFACE`) é uma lista de retalhos, como a spec
> pede; guarda os pontos de controle achatados em `coordinates` (16 por retalho, linha a linha), então o
> `transform` herdado e o diálogo de transformação valem sem mudança, e `center()` usa os pontos distintos
> (uma borda compartilhada conta uma vez). `to_segments()` devolve os segmentos das linhas e das colunas da
> grade de cada retalho (2·n·(n+1) por retalho), então a superfície segue o ramo de clipagem de retas como um
> `Object3D`: clipping 2D (C-S/L-B) em SCN e, na perspectiva, o corte atrás do COP, sem código novo.
> **Entrada:** tipo `surface` no diálogo *Add object*; `parser.parse_matrix` separa as linhas da matriz por
> `;` (cada uma via `parse_coordinates`, com o `eval` ainda isolado no parser) e `BezierSurface.from_rows`
> lê **16 a 16**: 4 linhas de 4 pontos = 1 retalho, 8 linhas = 2, … **`.obj`:** a sintaxe free-form padrão do
> Wavefront, leitura e escrita — `cstype bezier` e `deg 3 3`, depois, por retalho, `surf 0 1 0 1 v1 … v16`,
> `parm u 0 1`, `parm v 0 1` e `end`; linhas continuadas com `\` são juntadas antes (o exemplo de retalho
> da própria spec do formato usa). Outra base ou grau (a B-Spline do 1.10, Bézier racional) ou `surf`
> misturado com `p`/`l`/`f` no mesmo objeto dão erro claro. A exportação grava os pontos distintos uma vez e
> um bloco `surf` por retalho (antes a superfície sairia como um `l` falso). **Sample:**
> `samples/3d/bezier_surface.obj`, um "terreno" ondulado de 3 retalhos sobre uma rede de controle 4×10; os
> retalhos dividem as colunas da borda e os vizinhos de cada junção são colineares a ela, então a junção é
> suave. **Gancho para o 1.10:** a superfície B-Spline é uma classe irmã (matriz m×n de 4×4 a 20×20,
> janelas 4×4 deslizantes, a mesma grade amostrada por forward differences) mais um ramo `cstype bspline` na
> leitura; o pipeline não muda.

> **Estado no 1.10 (implementado).** De novo "acrescenta um tipo de objeto": nenhum estágio novo e nenhuma
> mudança em `render()`. **Matemática:** nasceu `domain/bspline_surface.py` (funções puras). O usuário digita
> **uma** rede de controle m×n (4×4 a 20×20, retangular vale) e `submatrices` a divide sozinha em janelas 4×4
> deslizantes, linha a linha — (m−3)(n−3) retalhos, como a janela de 4 pontos da curva do 1.6; retalhos
> vizinhos dividem pontos de controle e se juntam com continuidade C2. Por retalho e por eixo,
> C = M_BS·G·M_BSᵀ, e `patch_curves(G, n)` é o `DrawSurfaceFwdDif` de Foley & van Dam (Fig. 11.46)
> **corrigido**: com δ = 1/n, DD = E(δ)·C·E(δ)ᵀ (`forward_difference_matrix`); a linha 0 de DD é o estado
> [f, Δf, Δ²f, Δ³f] da curva s = 0 ao longo de t, desenhada só com somas por
> `bspline.forward_difference_points` (o `DrawCurveFwdDif`, extraído do laço do 1.6); depois as linhas são
> atualizadas de cima para baixo (l0 += l1, l1 += l2, l2 += l3) e s avança δ — n+1 curvas de s constante.
> **As correções do professor** (gist `ForwardDiff_Foley_vanDam.pde`): (1) **erro** — o livro desenha cada
> curva com um número arbitrário de pontos; ela tem de dar exatamente os n passos do δ = 1/n que montou E,
> senão não chega à borda do retalho; (2) **passo omitido** — montar as matrizes E(δ); (3) **passo omitido**
> — as atualizações consomem DD, então ele é **reconstruído** a partir de C depois das curvas de s constante
> e **transposto** para as de t constante. **Armadilha do port:** o gist calcula C = M·G·M, que só vale porque
> a base de Bézier é simétrica; M_BS não é, então aqui C usa a transposta de verdade, M_BSᵀ. A base continua
> num lugar só (`bspline.BSPLINE_MATRIX`, agora público), e nasceu `geometry.transpose`. **Objeto:**
> `BSplineSurface` (`ObjectType.BSPLINE_SURFACE`) guarda a rede inteira achatada em `coordinates` (mais
> `columns`), então `transform`, o diálogo de transformação e `center()` valem sem mudança; `patches` devolve
> as sub-matrizes (a "lista de matrizes" do 1.9) e `to_segments()` liga os pontos de cada curva das duas
> famílias — o ramo de clipagem de retas, 2D em SCN, como no 1.9. `STEPS_PER_PATCH = 6`: um retalho B-Spline
> cobre uma célula da rede onde o de Bézier cobre três, então 6 ainda é mais denso que os 10 do Bézier, e a
> rede 20×20 (289 retalhos) fica em ~24 mil segmentos, ~0,3 s por quadro. **Entrada:** tipo
> `bspline_surface` no diálogo *Add object*: a matriz inteira, linhas por `;` (o mesmo `parse_matrix`);
> tamanho fora de 4..20 ou linhas de tamanhos diferentes dão *Invalid object*. **`.obj`:** leitura e escrita
> da superfície como **um** `surf` (`cstype bspline`, `deg 3 3`, `surf 3 n 3 m` + a rede linha a linha, u
> variando mais rápido, `parm u 0 … n+3`, `parm v 0 … m+3`, `end`). Na leitura, a contagem de nós do
> `parm u` dá o tamanho da linha (uma cúbica sobre n pontos tem n + 4 nós); os **valores** dos nós são
> ignorados (base uniforme). Como na avaliação todos os objetos entram por `.obj`, as **curvas** também
> passaram a ser lidas e gravadas, como `curv`: Bézier (`cstype bezier`, `deg 3`, `curv 0 k`,
> `parm u 0 … k`) e B-Spline (`cstype bspline`, `deg 3`, `curv 3 n`, `parm u 0 … n+3`); a exportação deixou
> de pulá-las. Superfície B-Spline e curva são o único elemento do seu objeto; base racional, outro grau,
> `parm u` ausente ou que não divide a rede dão erro claro. **Samples:** `samples/3d/bspline_surface.obj`
> (um morro sobre uma rede 7×7 = 16 retalhos) e `samples/curves.obj` (a onda de Bézier de 7 pontos e a
> B-Spline de 10 pontos do exercício 1.4.3). **Testes:** o Dataset 1 do exercício de sala desenhado como
> B-Spline (Q(0,0) = (100, 100, 625/9), Q(½,½) = (150, 150, 100·(23/24)²), Q(1,1) = (200, 200, 625/9) — este
> só fecha com o número certo de passos), todos os pontos das duas famílias contra a soma direta das blending
> functions uniformes (prende a reconstrução de DD e a transposta de M_BS), linhas iguais = a B-Spline do
> 1.6, vizinhos dividindo a curva da borda, e o round-trip `.obj` de superfícies e curvas.

> **Estado no 3.0 (implementado).** O 3.0 (*pixel shading*, a variante que estende o SGI) **acrescenta um
> estágio no fim do pipeline** — `RASTER`, depois da viewport — e um tipo de objeto, sem reescrever estágio
> algum. **Framebuffer:** nasceu `domain/framebuffer.py` (numpy, sem Qt; `numpy` virou dependência de runtime):
> buffer de cor RGB + buffer de profundidade (o Z-buffer) do tamanho do subcanvas, com as funções da spec —
> `clear` (cor **e** profundidade, que volta a +∞, "nada desenhado aqui"), `set_pixel`, `draw_line`
> (Bresenham inteiro, todos os octantes), `fill_trapezoid` (o **trapézio alinhado**, entre duas horizontais e
> duas arestas: as linhas de varredura e os spans são calculados como arrays), `fill_triangle` (ordenado por
> y, a aresta longa a–c e o vértice do meio b cortam o triângulo em dois trapézios) e `fill_polygon` (fatias
> horizontais nos y dos vértices e dos cruzamentos de arestas; em cada fatia as arestas são pareadas da
> esquerda para a direita — a regra par-ímpar —, o que cobre polígono côncavo e auto-intersectante, que um
> leque de triângulos não cobriria). Toda escrita é recortada na borda do framebuffer. **Regra de
> preenchimento:** o pixel (x, y) é amostrado no centro (x+½, y+½) e entra se o centro está em
> [topo, base) × [esquerda, direita), então triângulos vizinhos não deixam fresta nem pintam um pixel duas
> vezes (testado). **Varyings e shader:** cada vértice leva valores (`varyings`, como no GLSL) interpolados
> até cada pixel, e um *shader* (callback) transforma os valores de um span em cores e, se quiser,
> profundidades; com profundidades, o framebuffer aplica o **teste do Z-buffer** dos slides
> (`z < zbuffer[x,y]` → escreve cor e z). **Phong:** `domain/lighting.py` — `Material(ka, kd, ks, n)` e
> `phong(...)`, vetorizado por pixel: `I = Ia·ka + Il·[kd·(N·L) + ks·(R·V)ⁿ]`, `R = 2(N·L)N − L`, com a
> `Light` (posição, `Il`, `Ia`) branca e sem atenuação (`fatt = 1`); ambiente e difusa tomam a cor do objeto,
> o especular é o branco da luz, e a luz atrás da face (`N·L ≤ 0`) deixa só a ambiente. Os testes conferem os números com a fórmula
> calculada à parte. **Malha:** `objects.Mesh` (`ObjectType.MESH`): vértices + faces (índices,
> anti-horário visto de fora), `triangles()` (leque por face), `vertex_normals()` (soma das normais das
> faces, ponderadas pela área) e `to_segments()` = as arestas, cada aresta compartilhada uma vez. No `.obj`, um
> objeto **só de faces** `f` (o que o Blender exporta) agora é `Mesh` — até o 1.10 era o `Object3D` das suas
> arestas, e no modo wireframe ele aparece idêntico —; faces misturadas com `l` seguem `Object3D`, e a
> exportação grava `f`. **Pipeline:** `render(..., faces=True)` emite cada malha como `DrawTriangle` (comando
> neutro novo) em vez das `DrawLine` das arestas. Cada vértice é mapeado uma vez e leva o pixel, `1/W`, a
> profundidade (distância à origem da vista ao longo de −VPN: o COP na perspectiva, o VRP na paralela) e,
> para o Phong, posição, normal e direção ao observador (COP − P na perspectiva, o VPN na paralela). Os
> triângulos **não** são recortados em SCN: a borda do framebuffer recorta cada pixel; um triângulo com
> vértice atrás do COP é descartado (atalho anotado no código). **Interpolação correta em perspectiva:** um
> valor só é linear na tela dividido por W, então cada varying viaja como `valor/W` junto de `1/W`, e o shader
> divide de volta em cada pixel (na paralela W ≡ 1). **Estágio RASTER:** `app/rasterizer.py` executa a lista
> de comandos num framebuffer limpo, conforme o `RenderMode`: `RASTER` (3.1: faces chapadas, sem
> profundidade — vale a ordem de desenho), `ZBUFFER` (3.2: faces chapadas com o teste de profundidade) e
> `PHONG` (3.3: faces iluminadas por pixel); pontos, retas e polígonos preenchidos vão para o framebuffer em
> todos os modos raster, na ordem do display file, sem profundidade nem iluminação (o Z-buffer e o Phong
> valem só para as faces das malhas). `WIREFRAME` é o caminho do módulo 1, intocado (e nele `render_frame`
> rasteriza as malhas como arestas). **Controller:** `render_mode`, `light` (luz pontual fixa no mundo) e
> `material`, com setters; `render_frame(w, h, margem)` devolve o framebuffer do subcanvas (uma
> `ViewportTransform` só dele). **GUI:** nos modos raster o
> `ViewportWidget` só exibe o framebuffer (`QImage` sobre o subcanvas) — nenhuma primitiva do Qt desenha a
> cena; a sidebar ganhou a seção *Rendering* (modo, luz x/y/z, Il/Ia, ka/kd/ks/n) e passou a rolar (já passava da
> altura de muitas telas); o *Add object* não oferece `mesh` (malhas vêm do `.obj`). **Samples:**
> `samples/3d/sphere.obj`, `torus.obj` e `zbuffer_scene.obj` (uma bola atravessando um bloco cujas faces têm
> vértices próprios — arestas vivas no Phong), com faces orientadas para fora. **Desempenho:** ~30–100 ms por
> quadro para ~500 triângulos e ~0,3 s para mil a quatro mil no Phong (o custo fixo de cada chamada numpy por
> trapézio domina) — o patamar da superfície B-Spline 20×20 do 1.10. Por isso, se o último quadro raster
> passou de 0,2 s, o `ViewportWidget` desenha o wireframe enquanto o mouse arrasta e volta ao raster ao soltar.

## 4. Módulos do domínio

### 4.1 `geometry.py` — dimensão-agnóstico desde o início
- `Point` (não `Point2D`): guarda um vetor homogêneo. Em 2D `(x, y, 1)`, em 3D `(x, y, z, 1)`.
  A dimensão é o tamanho do vetor, não o nome da classe.
- `Vector` / operações e produto por matriz.
- `Matrix` n×n com `multiply`, `compose` e, desde o 1.10, `transpose`.
- **Por que agora:** o 1.7 troca 3 coords por 4 e 3×3 por 4×4. Se o código nunca assumiu "2", essa troca é
  transparente. Este é o seam #1 do plano 2D→3D.

### 4.2 `transforms.py` — o "engine" genérico que o 1.2 pede
- `apply(matrix, obj) -> obj` — rotina única que transforma qualquer objeto (o 1.2 exige exatamente isto).
- Fábricas: `translation(...)`, `scaling(...)`, `rotation(...)`. Assinaturas aceitam 2D hoje; ganham a
  variante 3D (rotação em torno de eixo arbitrário, 1.7) como funções irmãs — sem tocar em `apply`.

### 4.3 `objects.py` — hierarquia que só cresce
```
GraphicObject (abstrata)
  ├── name, type, attributes(color RGB [1.2], filled [1.4])
  ├── world_coords: list[Point]        # coords do mundo, dimensão-agnósticas
  ├── center() -> Point
  ├── transform(matrix)                # delega a transforms.apply
  └── to_segments() -> list[(Point,Point)]   # como o objeto vira linhas p/ desenhar
       ├── Point        (1.1)
       ├── Line         (1.1)
       ├── Wireframe    (1.1)  polígono = lista de pontos ligados
       ├── Curve2D      (1.5)  amostra a curva de Bézier e devolve segmentos
       ├── BSpline      (1.6)  B-Spline uniforme por Forward Differences
       ├── Object3D     (1.7)  modelo de arame: lista de segmentos (pares de pontos 3D)
       ├── BezierSurface (1.9) lista de retalhos 4×4 → grade de curvas → segmentos
       ├── BSplineSurface (1.10) rede m×n (4×4 a 20×20) → sub-matrizes 4×4 → curvas por FD → segmentos
       └── Mesh          (3.0)  vértices + faces do .obj → arestas (wireframe) ou triângulos (raster)
```
- **`to_segments()` é a chave:** o renderer só sabe desenhar segmentos. Curva, superfície e objeto 3D
  projetado todos entram por esse mesmo método. Adicionar um tipo novo = uma subclasse, zero mudança na GUI.
- Coords são **do mundo** e não conhecem tela nem window.

### 4.4 `display_file.py`
- Coleção ordenada e nomeada de `GraphicObject` (add/remove/get/iterar), nome único.
- **Cache de coordenadas normalizadas (SCN):** o 1.3 exige que a rotação da window **não** altere as coords
  do mundo — ela ocorre na cache ou no desenho. Então o display file guarda, por objeto, as coords em SCN,
  recalculadas quando a window muda. Em 1.1 essa cache é trivial (SCN = mundo); o campo já existe para 1.3
  preencher.

### 4.5 `window.py`
- `Window` — região do mundo visível. Em 1.1: retângulo + `pan`/`zoom`.
- 1.3 acrescenta `rotate(angle)` (a window é tratada como objeto gráfico e girada em WC) e o conceito de
  "para cima" do usuário. 3D (1.7) acrescenta navegação no espaço (VRP/VPN).
- Mantém razão de aspecto → viewport não distorce.

### 4.6 `normalization.py` — o estágio de view (SCN)
- `to_scn(point, window) -> Point`: leva do mundo ao Sistema de Coordenadas Normalizado, incluindo a rotação
  da window. **Em 1.1 é identidade/quase-identidade**; existe para 1.3 preencher sem inserir um estágio novo
  às pressas.

### 4.7 `projection.py` — o estágio que materializa o 3D (seam #2)
- Interface `Projection.matrix(window)` → matriz homogênea dos passos 1–4 (view + projeção).
- `ParallelProjection` (1.7) e `PerspectiveProjection` (1.8, centro de projeção variável).
- **Não existe em 1.1** — o arquivo pode nem ser criado ainda. O que existe hoje é o **lugar dele no
  pipeline** (§5): um estágio opcional. Quando o 1.7 chegar, cria-se a classe e insere-se o estágio; nada
  antes dele muda.
- **No 1.7:** criado com funções puras, não classes — `view_matrix(VRP, VPN, VUP)` e `parallel_orthogonal()`
  —, pois só existe uma projeção. A escolha paralela/perspectiva (e a interface comum) entra no 1.8, que
  troca a translação da view (COP em vez de VRP) e a matriz do passo PROJECT.
- **No 1.8:** as funções puras viraram as duas estratégias atrás da interface `Projection`, e a perspectiva
  ganhou o corte do que fica atrás do COP antes da divisão por W (`trim_segment_to_front`,
  `trim_polygon_to_front`). O clipping contra a window segue 2D.

### 4.8 `clipping.py`
- Clipagem de ponto, reta (2 técnicas selecionáveis: C-S / L-B / NLN), polígono, curva (1.5).
- Estágio do pipeline **antes** da viewport (1.4: viewport recebe só o que sobrou do clip).
- Em 1.1 ausente; entra como estágio no 1.4.

### 4.9 `viewport.py`
- `ViewportTransform` — SCN/2D → pixels. Fórmula window→viewport, **y invertido**.
- **Anti-distorção:** mesma escala em x e y (fit isotrópico). Requisito "quadrado continua quadrado".
- Recebe `Point` já projetado/normalizado; nunca chama Qt.

### 4.10 `persistence/parser.py` e `persistence/obj_descriptor.py`
> Módulo chamado `persistence` (não `io`) para não sombrear a stdlib `io` do Python.
- `parser.parse_coordinates(s)`: padrão `(x1,y1),(x2,y2),...` via `list(eval(s))` (exigência da spec).
  Naturalmente aceita a 3ª coordenada no 1.7. `eval` isolado num só módulo mantém o resto limpo.
- `parser.parse_matrix(s)` (1.9, implementado): o separador `;` de matrizes — divide as linhas da matriz de
  geometria e lê cada uma com `parse_coordinates`.
- `obj_descriptor` (a partir do 1.3): `DescritorOBJ` transcreve cada objeto para Wavefront `.obj` (nome,
  tipo, vértices, arestas) e lê de volta. Módulo de persistência separado do domínio geométrico. No 1.9 lê
  e grava superfícies como `surf` free-form (`cstype bezier`, `deg 3 3`), um `surf` por retalho. No 1.10,
  a superfície B-Spline como um `surf` só (`cstype bspline`), com a linha dimensionada pelo `parm u`, e as
  curvas de Bézier e B-Spline como `curv`.

## 5. Camada de aplicação — a espinha dorsal

### `app/render_pipeline.py`
Uma **lista ordenada de estágios**, cada estágio uma função pura `list[Primitive] -> list[Primitive]`.

```
Pipeline 2D (1.1):        [ to_segments, normalize(≈id), viewport ]
+ clipping (1.4):         [ to_segments, normalize, CLIP, viewport ]
+ 3D (1.7/1.8):           [ to_segments, normalize, PROJECT, clip, viewport ]
1.7 (implementado):       [ to_segments, view(VRP/VPN/VUP), PROJECT, normalize, clip, viewport ]
1.8 (implementado):       [ to_segments, view(VRP|COP), PROJECT(paralela|perspectiva ÷W), normalize, clip 2D, viewport ]
1.9 (implementado):       mesmos estágios; a superfície entra como os segmentos da sua grade de curvas
1.10 (implementado):      mesmos estágios; cada sub-matriz entra como suas curvas de s e t constantes (FD)
3.0 (implementado):       [ ..., viewport, RASTER ] nos modos raster; a malha entra como DrawTriangle
```
No 1.7 o "normalize" se dividiu em view + normalização com o PROJECT no meio (a ordem do algoritmo da aula);
como os três são lineares, viram uma só matriz por frame (`normalization.world_to_scn_matrix`). No 1.8 a
mesma matriz recebe a projeção escolhida; a perspectiva só acrescenta a divisão por W ao mapear cada ponto.
Trocar 2D→3D = **inserir `PROJECT`** e alimentar o pipeline com coords 3D. O código de cada estágio
existente não muda. Este arquivo é o coração do "sim, a arquitetura suporta 3D".

### `app/controller.py`
Orquestra sem tocar em pixels. Estado: `DisplayFile` + `Window` (+ `Projection` a partir do 1.7). No 3.0
quem desenha os pixels é o estágio RASTER (`app/rasterizer.py`), num framebuffer do domínio;
`render_frame(...)` só o devolve, com o modo, a luz e o material que o controller guarda.
- `add_object(name, type, raw, attributes)` → parser → `GraphicObject` → display file.
- `transform_object(name, matrix)` (1.2) → `transforms.apply`.
- `pan/zoom/rotate_window(...)` → delega ao `Window`, invalida cache SCN.
- `render(viewport_size) -> list[DrawCommand]` → roda o pipeline e devolve **comandos neutros**
  (`DrawPoint`, `DrawLine`), nunca chamadas Qt.

## 6. Camada GUI (PyQt — só nas bordas)
- `viewport_widget.py` — `paintEvent` pede `controller.render(...)` e desenha **só** `drawPoint`/`drawLine`.
  No 3.0, nos modos raster, pede `controller.render_frame(...)` e só exibe a imagem pronta (`drawImage`
  sobre o subcanvas): nenhuma primitiva do Qt desenha a cena. Captura mouse/scroll → pan/zoom/rotate.
- `object_dialog.py` — nome, tipo, coordenadas (`(x,y[,z]),...`), cor (1.2), arame/preenchido (1.4).
- `transform_dialog.py` — lista de transformações a compor (1.2).
- `main_window.py` — `QMainWindow` monta tudo.

A GUI é imune à passagem 2D→3D: ela só executa `DrawCommand`s. Um cubo projetado chega como os mesmos
`DrawLine` que um quadrado.

## 7. Layout de arquivos proposto

```
src/
  domain/
    geometry.py  transforms.py  objects.py  curves.py  bspline.py  surfaces.py  bspline_surface.py
    display_file.py
    window.py    normalization.py  projection.py  clipping.py  viewport.py
  persistence/            # nome evita colisão com a stdlib `io`
    parser.py    obj_descriptor.py
  app/
    controller.py  render_pipeline.py
  gui/
    main_window.py  viewport_widget.py  object_dialog.py  transform_dialog.py
  main.py
tests/
  test_geometry.py  test_viewport.py  test_display_file.py  test_parser.py
```
> Para o 1.1, criar só o subconjunto da §3 nota. Os arquivos restantes nascem no trabalho que os exige,
> **no lugar já reservado**.

## 8. Resposta direta: a arquitetura suporta 2D→3D?

**Sim, e por construção.** A passagem 2D→3D toca exatamente **dois seams**, ambos previstos:

1. **Coordenada dimensão-agnóstica** (`geometry.Point` = vetor homogêneo, matriz n×n).
   2D→3D = 3 componentes viram 4, 3×3 vira 4×4. Nenhum nome `2D` para renomear.
2. **Estágio de projeção no pipeline** (`projection.py` + inserir `PROJECT`).
   O 3D é literalmente "um estágio a mais na lista". Todo o resto — display file, clipping, viewport,
   GUI, desenho ponto/linha — permanece igual.

O que garante que os seams bastem:
- `to_segments()` — todo objeto (2D, 3D, curva, superfície) vira segmentos antes do desenho; a GUI nunca sabe
  a dimensão.
- pipeline como lista — inserir/remover estágio sem reescrever método.
- `DrawCommand` neutro — GUI desacoplada da dimensão e da biblioteca.

**Não-ideal evitado:** a versão anterior deste sketch usava `Point2D` e um mapeamento mundo→viewport em um
salto só, sem lugar para a projeção. Isso forçaria, no 1.7, renomear tipos por todo o código e **inserir um
estágio inexistente** no meio do render — refactor caro. A versão atual pré-corta esses dois pontos e mantém
o 1.1 igualmente pequeno.
