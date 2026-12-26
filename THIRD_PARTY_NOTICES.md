# Third-party notices

What HomeDecideck uses that was made by others, where it comes from and under which licence. Licences are the ones written in the files that come with each item (model card, licence file, package metadata). Where no licence was found there, this file says "to be checked".

## Included in this repository

| Item | Where | Source | Licence |
|---|---|---|---|
| @noble/ciphers 1.3.0 and @noble/hashes 1.8.0 (parts), bundled with esbuild | `decisioni/script/noble-cifratura.js` | https://paulmillr.com/noble | MIT, text below |
| Nine colours of the Turbo colour map | `strumenti/profondita_immagini.py` | Google | Apache 2.0 |

No model, program, library or modified copy of third-party code is included beyond these two.

```
The MIT License (MIT)

Copyright (c) 2022 Paul Miller (https://paulmillr.com)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

## Programs downloaded at first use

Downloaded by the program itself, only when a feature needs them, from the addresses below.

| Program | Used for | Downloaded from | Licence |
|---|---|---|---|
| ffmpeg 9.0.2, essentials build by Gyan | video, streams, audio | github.com/GyanD/codexffmpeg | GPL version 3 (built with `--enable-gpl --enable-version3`) |
| cloudflared | tunnel | github.com/cloudflare/cloudflared | to be checked |
| ngrok | tunnel | bin.equinox.io | to be checked |
| zrok | tunnel | github.com/openziti/zrok | to be checked |

Programs the user installs: LM Studio (its own terms), Google Chrome or Microsoft Edge for the Browser block (their own terms).

## Models downloaded by the user

None of them is included in this repository. Each user downloads them from the original authors, under the authors' own terms.

| Model | Used by | Source | Licence |
|---|---|---|---|
| Voxtral Mini 4B Realtime 2602 | Voice, Call | https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602 | Apache 2.0 |
| BiRefNet | Cut out | https://huggingface.co/ZhengPeng7/BiRefNet | MIT |
| BiRefNet lite | Cut out | https://huggingface.co/ZhengPeng7/BiRefNet_lite | MIT |
| MODNet (ONNX) | Cut out | https://huggingface.co/Xenova/modnet | Apache 2.0 |
| OmDet-Turbo Swin-T | Detect | https://huggingface.co/omlab/omdet-turbo-swin-tiny-hf | Apache 2.0 |
| LLMDet tiny | Detect | https://huggingface.co/iSEE-Laboratory/llmdet_tiny | Apache 2.0 |
| SigLIP 2 base, 224 px | Classify | https://huggingface.co/google/siglip2-base-patch16-224 | Apache 2.0 |
| SigLIP 2 large, 256 px | Classify | https://huggingface.co/google/siglip2-large-patch16-256 | Apache 2.0 |
| Depth Anything V2 Metric Large, outdoor | Depth | https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Outdoor-Large-hf | Apache 2.0 |
| Depth Anything V2 Metric Large, indoor | Depth | https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf | to be checked (none stated in the model card) |
| Timestral 209M | Forecast | https://huggingface.co/mistralai/Timestral-209M | Modified MIT License, Mistral AI |
| TRELLIS-text xlarge, large, base | Text to 3D | https://huggingface.co/microsoft/TRELLIS-text-xlarge | MIT |
| TRELLIS-image-large (decoders) | Text to 3D | https://huggingface.co/JeffreyXiang/TRELLIS-image-large | to be checked |
| CLIP ViT-L/14 (text encoder) | Text to 3D | https://huggingface.co/openai/clip-vit-large-patch14 | to be checked |
| YuE2-3B | Music | https://huggingface.co/m-a-p/YuE2-3B | CC BY-NC 4.0 (weights) |
| YuE2-Vae | Music | https://huggingface.co/m-a-p/YuE2-Vae | CC BY-NC 4.0 (weights) |
| TRIBE v2 | Brain activity | https://huggingface.co/facebook/tribev2 | CC BY-NC 4.0 |
| Llama 3.2 3B (text encoder of TRIBE v2) | Brain activity | https://huggingface.co/meta-llama/Llama-3.2-3B | to be checked |
| V-JEPA 2 ViT-g (video encoder of TRIBE v2) | Brain activity | https://huggingface.co/facebook/vjepa2-vitg-fpc64-256 | to be checked |
| Wav2Vec-BERT 2.0 (audio encoder of TRIBE v2) | Brain activity | https://huggingface.co/facebook/w2v-bert-2.0 | to be checked |
| HCP-MMP1 cortical atlas | Brain activity | Human Connectome Project | to be checked |

The decision and language models used through LM Studio are chosen and downloaded by the user inside LM Studio, each under its own terms.

## Code of the models, installed by the user

| Item | Used by | Source | Licence |
|---|---|---|---|
| TRELLIS | Text to 3D | https://github.com/microsoft/TRELLIS | MIT |
| FlexiCubes, version modified by the TRELLIS authors | Text to 3D | https://github.com/MaxtirError/FlexiCubes | Apache 2.0 |
| TRIBE v2 | Brain activity | https://huggingface.co/facebook/tribev2 | CC BY-NC 4.0 |
| yue2-infer | Music | https://github.com/multimodal-art-projection/YuE | to be checked |
| yue2-music, "instrumental" scripts | Music without lyrics | to be checked | MIT |

## Python libraries

Installed with pip, not included.

| Library | Licence |
|---|---|
| cryptography | Apache 2.0 or BSD 3-Clause |
| qrcode | BSD |
| regex | Apache 2.0 and CNRI-Python |
| Pillow | MIT-CMU |
| NumPy | BSD 3-Clause |
| PyTorch | BSD 3-Clause |
| torchvision | BSD |
| transformers | Apache 2.0 |
| mistral-common | Apache 2.0 |
| timestral | Apache 2.0 |
| timm | Apache 2.0 |
| kornia | Apache 2.0 |
| einops | MIT |
| ONNX Runtime | MIT |

## Online services in the examples

Some example flows call public services: `httpbin.org`, `api.open-meteo.com`, `api.coingecko.com`, `raw.githubusercontent.com`. They run only when you start those flows. Text given to TRIBE v2 is read aloud by Google's speech service through the `gTTS` library.
