# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["torch", "diffusers", "transformers", "accelerate", "pillow"]
# ///
"""Generative-AI textures and concept art for the Azorean fisherman (Trabalho 4.0).

Uso de IA gerativa (diretriz da disciplina):
- Purpose: the fisherman's knitted wool, canvas, leather, rubber, straw and wicker
  textures, and concept variations of the character, made by an open image model
  and applied to the Blender model through the MTL's map_Kd (trabalho4/hierarchy/parts.py).
- Model: Stable Diffusion Turbo, https://huggingface.co/stabilityai/sd-turbo
  (open weights, Stability AI Community License), run locally on the Mac's GPU (MPS).
- Prompts: TEXTURE_PROMPTS + STYLE and CONCEPT_PROMPT below; seeds in SEEDS, picks in CHOSEN.

Seamless textures: every convolution of the U-Net and of the VAE pads circularly,
so the generated image wraps around its edges and repeats on the model without a seam.

Run from the repository root; uv fetches the script's own dependencies, the game needs none of them:

    uv run --script trabalho4/genai/make_textures.py candidates [MATERIAL...]  # 4 seeds per material -> docs
    uv run --script trabalho4/genai/make_textures.py concept RENDER    # img2img variations of a Blender render
    uv run --script trabalho4/genai/make_textures.py pick              # the CHOSEN candidates -> assets
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs" / "design" / "trabalho-4.0-ia"
TEXTURES = REPO / "trabalho4" / "assets" / "textures"

MODEL = "stabilityai/sd-turbo"
SIZE = 512
STEPS = 4
SEEDS = (11, 22, 33, 44)
STYLE = "seamless tileable texture, flat top-down close-up, even soft lighting, highly detailed, photorealistic"
TEXTURE_PROMPTS = {  # one per material of trabalho4/blender/make_fisherman.py, in the color it has there
    "shirt": "cream white hand-knitted wool of a fisherman sweater, knit stitches",
    "stripe": "plain navy blue knitted wool fabric, uniform stockinette stitch",  # v1 made rope nets
    "trousers": "brown cotton canvas cloth of worn work trousers",
    "belt": "dark brown worn leather with fine creases",
    "boot": "smooth glossy bright yellow rubber surface, uniform plain material",  # v1 drew whole shoes
    "straw": "golden woven straw of a straw hat",
    "wicker": "brown wicker basket weave of willow",
}
CHOSEN = {  # seed picked per material from candidatas.jpg: even, tileable, closest to the model's color
    "shirt": 22, "stripe": 22, "trousers": 11, "belt": 22, "boot": 44, "straw": 22, "wicker": 33,
}
CONCEPT_PROMPT = (
    "photo of a weathered old Azorean fisherman standing, grey beard, straw hat, cream wool sweater with navy "
    "stripes, brown canvas trousers, yellow rubber boots, wicker basket, full body, plain studio background"
)
CONCEPT_STRENGTH = 0.55  # how far img2img may move away from the render


def pipeline():
    import torch
    from diffusers import AutoPipelineForText2Image

    pipe = AutoPipelineForText2Image.from_pretrained(MODEL, variant="fp16", torch_dtype=torch.float16)
    pipe.enable_attention_slicing()  # half precision and sliced attention: ~3 GB, the Mac's memory is shared
    return pipe.to("mps" if torch.backends.mps.is_available() else "cpu")


def pad_circularly(pipe, circular: bool) -> None:
    """Make every convolution wrap around the image's edges, so the result tiles without a seam."""
    import torch

    for model in (pipe.unet, pipe.vae):
        for layer in model.modules():
            if isinstance(layer, torch.nn.Conv2d):
                layer.padding_mode = "circular" if circular else "zeros"


def seeded(seed: int):
    import torch

    return torch.Generator("cpu").manual_seed(seed)  # a CPU generator gives the same image on any device


def candidates(pipe, materials: list[str]) -> None:
    """Generate the given materials' candidates, then lay out every material's current ones."""
    from PIL import Image

    pad_circularly(pipe, True)
    folder = DOCS / "candidatas"
    folder.mkdir(parents=True, exist_ok=True)
    for material in materials:
        for seed in SEEDS:
            image = pipe(f"{TEXTURE_PROMPTS[material]}, {STYLE}", num_inference_steps=STEPS, guidance_scale=0.0,
                         width=SIZE, height=SIZE, generator=seeded(seed)).images[0]
            image.save(folder / f"{material}-{seed}.jpg", quality=90)
            print(f"{material} seed {seed}", flush=True)
    rows = [(material, [Image.open(folder / f"{material}-{seed}.jpg") for seed in SEEDS]) for material in TEXTURE_PROMPTS]
    contact_sheet(rows, [f"seed {seed}" for seed in SEEDS], DOCS / "candidatas.jpg")


def concept(pipe, render_path: Path) -> None:
    from diffusers import AutoPipelineForImage2Image
    from PIL import Image

    pad_circularly(pipe, False)
    img2img = AutoPipelineForImage2Image.from_pipe(pipe)
    render = Image.open(render_path).convert("RGB")
    render = render.resize((SIZE, round(SIZE * render.height / render.width / 8) * 8))
    folder = DOCS / "conceito"
    folder.mkdir(parents=True, exist_ok=True)
    render.save(folder / "render-blender.jpg", quality=90)
    images = []
    for seed in SEEDS:
        image = img2img(CONCEPT_PROMPT, image=render, strength=CONCEPT_STRENGTH, num_inference_steps=STEPS,
                        guidance_scale=0.0, generator=seeded(seed)).images[0]
        image.save(folder / f"conceito-{seed}.jpg", quality=90)
        images.append(image)
        print(f"concept seed {seed}", flush=True)
    contact_sheet([("conceito", [render, *images])], ["render Blender", *(f"seed {seed}" for seed in SEEDS)],
                  DOCS / "conceito.jpg")


def pick() -> None:
    TEXTURES.mkdir(parents=True, exist_ok=True)
    for material, seed in CHOSEN.items():
        shutil.copyfile(DOCS / "candidatas" / f"{material}-{seed}.jpg", TEXTURES / f"{material}.jpg")
        print(f"{material}: seed {seed}")


def contact_sheet(rows, headers: list[str], path: Path, width: int = 192) -> None:
    """One row per subject: its name, then its images side by side under the column headers."""
    from PIL import Image, ImageDraw, ImageFont

    first = rows[0][1][0]
    height = round(width * first.height / first.width)
    label, header = 110, 28
    sheet = Image.new("RGB", (label + width * len(headers), header + height * len(rows)), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=16)
    for column, text in enumerate(headers):
        draw.text((label + column * width + 6, 5), text, fill="black", font=font)
    for row, (name, images) in enumerate(rows):
        top = header + row * height
        draw.text((8, top + height // 2 - 8), name, fill="black", font=font)
        for column, image in enumerate(images):
            sheet.paste(image.resize((width, height)), (label + column * width, top))
    sheet.save(path, quality=88)


def main(argv: list[str]) -> None:
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "pick":
        pick()
    elif mode == "candidates":  # optionally only some materials: candidates stripe boot
        candidates(pipeline(), argv[2:] or list(TEXTURE_PROMPTS))
    elif mode == "concept" and len(argv) > 2:
        concept(pipeline(), Path(argv[2]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
