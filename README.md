<div align="center">

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/hero-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/hero-en-dark.webp">
  <img src="docs/images/film/hero-en-light.webp" width="100%" alt="The program as a small 3D diagram: models come down on the graphics card, the cables light up, the home network, the Internet and a cloud turn on, and a request goes from the globe to the card and back">
</picture>

# HomeDecideck

**Automations with the AI models on your own PC, that you can use from anywhere.**

An open source, self-hosted workflow builder for local AI on Windows: a no-code n8n alternative for the LLMs and decision models of LM Studio, with vision, speech, music, 3D and forecasts.<br>Draw a flow, run it on your graphics card, start it from your phone: end-to-end encrypted.

[![License: MIT](https://img.shields.io/badge/license-MIT-1e4e8c)](LICENSE)
![Platform: Windows 11](https://img.shields.io/badge/platform-Windows%2011-1e4e8c)
![Python 3.14](https://img.shields.io/badge/python-3.14-1e4e8c)

**[See on one page what it does](https://giusedobiz.github.io/HomeDecideck/)** · [Quick start](#quick-start) · [See it work](#see-it-work) · [What you can build](#what-you-can-build) · [Guides](#guides) · [Models and numbers](#models-used-and-tested) · [Security](#security) · [Discussions](https://github.com/giusedobiz/HomeDecideck/discussions) · [Italiano](README.it.md)

</div>

> [!NOTE]
> Unofficial project. It is not affiliated with, endorsed by or sponsored by LM Studio. It drives LM Studio from the outside, through its command line tool and its local server.

**Tested hardware.** Everything here was developed and tested on **one Windows 11 PC with an NVIDIA GeForce RTX 5090 (32 GB)**. No other graphics card has been tried. [Machine, models and measured numbers](#tested-hardware-and-performance).

## Quick start

You need **Windows 11**, **Python 3.14** with Tkinter (included in the python.org installer) and **[LM Studio](https://lmstudio.ai)** opened at least once, so that its `lms` command exists, with at least one decision model downloaded in it. Tested with LM Studio 0.4.32.

```powershell
git clone https://github.com/giusedobiz/HomeDecideck
cd HomeDecideck
py -m pip install -r requirements.txt
py LMStudioNet.pyw
```

1. The first start builds the web page, creates `config.json` with a random password, and starts LM Studio's server **on this PC only**. Nothing is opened to the network until you ask.
2. In the **Models** tab, choose a model and load it. Empty settings are automatic.
3. In the **Internet** tab, choose a tunnel and start it. Open the address, or scan the QR code with your phone, and enter the password: they are in **Overview**. On your home network you can turn on the local page instead, in the **Home network** tab: no tunnel involved.

Without a window: `py LMStudioNet.pyw --help`, for example `py LMStudioNet.pyw --public --tunnel cloudflare`.

## See it work

Seven drawings that move, with example data: people, prices and percentages are made up, the blocks are the ones of the program. The real page is in [A closer look](#a-closer-look).

### Read a message, decide, act

A decision model answers with probabilities, not with text, so a rule can use them: here the refund is due, and a language model drafts the reply.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/text-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/text-en-dark.webp">
  <img src="docs/images/film/text-en-light.webp" width="100%" alt="A message about a double charge gets three answers, refund 97 percent, team billing, urgency high; then a reply is written and a row is saved">
</picture>

### Look at a photo

Detect finds the objects you name in words, Mask cuts one out, Classify picks a label, and a decision says if it is ready.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/photo-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/photo-en-dark.webp">
  <img src="docs/images/film/photo-en-light.webp" width="100%" alt="A toy street where a car, a van and a person are found; the car is cut out, its color is blue and it is ready to be listed">
</picture>

### Talk, and hear the answer

Speech writes while you are still talking; at the pause a decision picks one of the sentences you prepared, and the browser reads it aloud.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/voice-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/voice-en-dark.webp">
  <img src="docs/images/film/voice-en-light.webp" width="100%" alt="A microphone, the words appearing while they are spoken, the decision reminder 95 percent and the reply read aloud">
</picture>

### Go through a whole file

Load a CSV: every row runs through the flow, several at a time, and you download the same file with the answers.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/csv-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/csv-en-dark.webp">
  <img src="docs/images/film/csv-en-light.webp" width="100%" alt="A table of customer messages that fills up with refund, team and urgency, several rows at a time">
</picture>

### See what comes next

Forecast gives the next values of a series with their uncertainty; a switch takes the branch: up, stable or down.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/forecast-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/forecast-en-dark.webp">
  <img src="docs/images/film/forecast-en-light.webp" width="100%" alt="Three years of prices, the next twelve months with their band, and the branch up chosen">
</picture>

### Use it from your phone

Scan the code in the window, write, and the answer comes from your own PC. The tunnel in between sees only encrypted data.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/phone-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/phone-en-dark.webp">
  <img src="docs/images/film/phone-en-light.webp" width="100%" alt="A phone scans a code, sends a question about a suspicious message through an encrypted tunnel and gets the answer from the PC at home">
</picture>

### Make a jingle and a 3D object

One line becomes an ad, a sung jingle and an object you can turn.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/idea-en-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/idea-en-dark.webp">
  <img src="docs/images/film/idea-en-light.webp" width="100%" alt="An ad written word by word, a sound wave that plays and a blue toy car that turns">
</picture>

## What you can build

Every row is a block. Connect blocks on a canvas and what comes out of one goes into the next. Times and GPU memory were measured on the RTX 5090; an empty cell means no number was recorded.

| | What it does | Model | GPU memory | Time | Combine it with |
|---|---|---|--:|---|---|
| **Decide** | Yes/no, multiple choice or a score, each with a probability, on text, JSON, conversations and images. Many questions at once; texts longer than the model's context are split and the answers merged | any decision model in LM Studio | [by model](#models-used-and-tested) | 50 to 170 ms, median | a condition or a switch, to act on the answer |
| **Write** (LLM) | Generates text. It also drafts modules and whole flows from a description in plain words | any language model in LM Studio | by model | | a decision that chooses when it is worth writing |
| **Mask** | Removes the background | BiRefNet, BiRefNet lite, MODNet&nbsp;\* | 1.7, 0.9 GB; MODNet on the CPU | about 0.1 s per photo | Classify, on the subject alone |
| **Detect** | Finds the objects you name in words, without training | OmDet-Turbo, LLMDet tiny&nbsp;\* | 0.6, 1.9 GB | hundredths of a second | its crop goes to Classify or Mask |
| **Classify** | Says which of your labels fits a photo | SigLIP 2 base, large&nbsp;\* | 0.8, 1.8 GB | hundredths of a second | a switch: one branch per label |
| **Depth** | Estimates the distance in metres of every point of a photo, indoors or outdoors | Depth Anything V2 Metric Large&nbsp;\* | 2.0 GB | under 0.1 s per photo | a decision that looks at the depth map |
| **Video** | Runs a flow on each frame of a file, a stream or a webcam | none; uses ffmpeg | | | any vision block, or a decision on images |
| **Speech** | Transcribes the microphone while you talk, or an audio file | Voxtral Mini 4B Realtime&nbsp;\* | 8.7 GB | first words after 1.5 to 2 s | a flow for every sentence, while you still talk |
| **Call** | A spoken conversation: you talk, a flow answers, the browser reads the answer aloud | Voxtral Mini 4B Realtime&nbsp;\* | 8.7 GB | | an LLM, or a decision with ready sentences |
| **Music** | A song with vocals from a style and lyrics, or an instrumental; returns the score too | YuE2-3B&nbsp;\* | 11.7 GB peak | 0.4 s per second of music | an LLM that writes the lyrics |
| **Text to 3D** | A colored `.glb` object from a sentence in English | TRELLIS-text xlarge&nbsp;\* | 15.1 GB peak | about 7 s per object | an LLM that translates, a loop for variants |
| **Forecast** | The next values of a time series, with their uncertainty | Timestral 209M&nbsp;\* | 0.9 GB | loads in 2.5 s, then about 37 ms | an HTTP request before, a decision after |
| **Brain activity** | Predicts how the cortex of an average person responds to a video, audio, text or picture | TRIBE v2&nbsp;\* | 14.3 GB peak | 10 s per second of video, plus a minute | a decision that reads its summary |
| **PHP analysis** | Looks for signs of malicious code in a PHP file, then lets a decision model judge the doubtful ones | none | | | HTTP, to fetch the file |
| **Python** | Runs your own functions: parameters become inputs, return values become outputs | none | | | anything |
| **Browser** | Opens a page in a real Chrome with a clean profile: clicks, types, reads, takes screenshots | none | | | Classify, on the screenshot |
| **HTTP, loop, condition, switch, merge, formulas, text tools, saved results** | The glue: call a service, repeat until something is true, choose a branch, compute, clean text, write a CSV or JSONL row | none | | | everything above |

\* **Optional, local only.** These models are not included in this repository and run only on your own PC. You download each one from its original authors, under the authors' own terms: the links are in [Models used and tested](#models-used-and-tested), sources and licences in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

![Detect, Mask and Classify working on a photo, then a decision](docs/images/04-vision.webp)

**From a voice note to an ad, a jingle and a 3D model.** Speech writes down what you say, a language model writes the ad, Music sings it, Text to 3D makes the object.

![Speech, a language model, Music and Text to 3D in one flow](docs/images/07-voice-music-3d.webp)

| Depth: how far is it? | Forecast: when to sell? |
|:---:|:---:|
| ![A depth map, a condition on the distance and a row saved](docs/images/05-depth.webp) | ![A price series, its forecast with the uncertainty band, and a switch on the trend](docs/images/06-forecast.webp) |

These pictures are the real page, with example data and drawn photos.

### Three examples that ship with the program

**A product sheet from a photo.** `photo → Mask on white → Classify the subject → merge into JSON → one CSV row`<br>
Upload a photo: you get the product on a white background, its category, and a row ready for an online shop. *(`vision_product_card`)*

**A switchboard you talk to, without a generative model.** `your voice → Voxtral → decision: reminder, question, note? urgent? → the matching sentence → read aloud → one CSV row per turn`<br>
You talk, pause, and hear the answer; it goes on until you hang up. *(`call_switchboard`)*

**What is in front of the camera.** `video, one frame per second → Depth → decision on the depth map: obstacle? free space where? → an LLM tells the story of the whole video`<br>
Two frames are processed at a time; frames with an obstacle are saved in a CSV. *(`depth_video`)*

## Guides

Four questions, answered also for those who will never install this program.

- **[What is a decision model, and how to use it in LM Studio](https://giusedobiz.github.io/HomeDecideck/guides/decision-models-lm-studio/)**. Probabilities instead of text: yes or no, a choice, a score. When it beats a language model, when it does not, and the request to try it now.
- **[Use LM Studio from your phone, at home and away](https://giusedobiz.github.io/HomeDecideck/guides/lm-studio-from-phone/)**. LM Studio's own app, the home network, a private network, a tunnel, a page in the browser. Who can read what you send, and the steps for each.
- **[Automate with local AI models, without writing code](https://giusedobiz.github.io/HomeDecideck/guides/local-ai-automations-no-code/)**. Email, photos and voice: three complete examples, what stays on your PC, and when n8n, Node-RED or Langflow are the better choice.
- **[How much GPU memory do local AI models need?](https://giusedobiz.github.io/HomeDecideck/guides/gpu-memory-local-ai/)**. Numbers measured on one card, what fits together, how to read them for a smaller one, and how to measure yours.

## Why it exists

[LM Studio](https://lmstudio.ai) runs models on your PC. HomeDecideck adds what is missing to use them every day, and away from the desk:

- **Answers you can act on.** *Decision models* do not write text: they read an input and return probabilities. "Is this customer asking for a refund? 0.97" can drive a rule.
- **Reachable from anywhere, readable only by you.** The page works through a public tunnel, but questions and answers are encrypted in your browser and decrypted on your PC.
- **Your data stays home.** Models run on your machine. There is no telemetry: before every release the program is started from a clean folder, and any attempt to connect somewhere stops the release. Cloud models exist, but only if you add your own API key.

## A closer look

**At work.** A flow that finds the car in a photo, cuts it out, names its color, decides if it is ready and saves a row. The block at work has a brass edge, and a wire turns blue once a value has gone through it.

![A flow at work: it finds the car in a photo, cuts it out, names its color, decides if it is ready and saves a row](docs/images/demo.webp)

**The window on the PC.** It says who can get in, loads and unloads the models, and holds the code to scan from the phone. The diagram is the one at the top of this page.

![The window of the program, with the diagram, the models in memory and the code for the phone](docs/images/13-window.webp)

**All together.** A photo, a voice note and past prices go in; an ad, a jingle, a 3D model and a row of a CSV file come out.

![One flow that takes a photo, a voice note and past prices, and makes an ad, a jingle, a 3D model and a row in a CSV file](docs/images/00-hero.webp)

**Flows.** Independent blocks run in parallel, and every wire shows the value that went through it.

![The flow editor with the result of each block](docs/images/01-flow-editor.webp)

**Modules.** Write the input once with `{{variables}}`, add the questions, reuse it everywhere. The program can measure whether splitting the questions into parallel calls is faster, and keeps a split only if the answers stay the same.

![The module editor with questions, probabilities and answers](docs/images/02-module-editor.webp)

**Generate.** Describe what you need in words: a language model on your PC drafts the module or the whole flow, the program checks it, and you try it before saving.

![A module drafted from a description, with its questions and a trial answer](docs/images/09-generate.webp)

**CSV.** Load a file, map its columns, run a module or a flow on every row, download the results.

![Results of a CSV run, one row per line](docs/images/03-csv-results.webp)

**History and consumption.** Every run is recorded on the PC: duration, steps, models, tokens, errors. The desktop window also counts tokens per model and measures the energy used by the GPU.

![The history with the steps of a run](docs/images/08-history.webp)

| Dark theme | Phone | Phone, dark |
|:---:|:---:|:---:|
| <img src="docs/images/10-dark-flow.webp" alt="A flow in the dark theme" height="300"> | <img src="docs/images/11-phone-module.webp" alt="A module on a phone" height="300"> | <img src="docs/images/12-phone-flow-dark.webp" alt="A flow on a phone, dark theme" height="300"> |

## How it works

```mermaid
flowchart LR
  subgraph AWAY["Phone, laptop, script"]
    PAGE["Web page or decision_client.py<br/>encrypts with your password"]
  end
  TUNNEL(["Tunnel: cloudflared, ngrok or zrok<br/>carries encrypted data only"])
  subgraph PC["Your Windows PC"]
    PROXY["Encrypted proxy<br/>decrypts, checks what is allowed"]
    ENGINE["Flow engine<br/>modules, conditions, tools, loops"]
    LMS["LM Studio<br/>decision models and LLMs"]
    LOCAL["Models in the program<br/>vision, voice, depth, 3D, music"]
    WINDOW["Desktop window<br/>models, access, limits"]
  end
  CLOUD(["Cloud API, optional<br/>your key, your choice"])
  PAGE <--> TUNNEL <--> PROXY
  PAGE <-. "home network, same encryption" .-> PROXY
  PROXY --> ENGINE
  PROXY --> LMS
  ENGINE --> LMS
  ENGINE --> LOCAL
  ENGINE -.-> CLOUD
  WINDOW --- PROXY
```

The web page is a single file, `decisioni.html`, built from the pieces in `decisioni/`. The desktop window decides what the page may use.

## From outside and from your code

| Tunnel | Account | Address |
|---|---|---|
| cloudflared | none | new at every start; needs port 7844 |
| ngrok | free account | can stay the same with a fixed domain |
| zrok | free account, 5 GB in 24 hours | new at every start |

The tunnel program is downloaded the first time you use it. `ngrok` and `cloudflared` are accepted only if Windows verifies the digital signature of their company; `zrok` only if it matches the checksum published with its release; `ffmpeg`, used by video and audio blocks, only if it matches a checksum written in the source.

### From Python

```python
from decision_client import DecisionClient, predicate, choice

dc = DecisionClient("https://your-address", "your password")
answers = dc.ask("You charged me twice, I want my money back!", [
    predicate("refund", "Does the customer ask for a refund?"),
    choice("team", "Which team should handle it?", ["billing", "technical", "sales"]),
])
result = dc.run_flow("my_flow", message="...")
```

`decision_client.py` only needs `cryptography`. The guide for programs and AI agents is served at `/llms-guide.md`, with the models allowed at that moment.

## Tested hardware and performance

| | The one PC everything was tested on |
|---|---|
| GPU | NVIDIA GeForce RTX 5090, 32 GB (driver 621.01) |
| CPU, memory | AMD Ryzen 9 9900X (12 cores), 64 GB |
| Software | Windows 11 Pro, Python 3.14, LM Studio with its CUDA 12 llama.cpp runtime |

### Models used and tested

**Decision models, in LM Studio.** These are figures from real use between 23 and 26 December 2026, **not a benchmark**: the time of each evaluation as recorded by the program, many of them running in parallel.

| Decision model | Evaluations (errors) | Median | 90th percentile | Median input | Peak rate |
|---|--:|--:|--:|--:|--:|
| vllm-d3-flash 9B, Q8 | 139,577 (5) | 167 ms | 566 ms | 588 tokens | 32 per second |
| NVIDIA Nemotron 3.5 Decision 8B, Q8 | 40,010 (42) | 114 ms | 324 ms | 985 tokens | 55 per second |
| Liquid AI d1-2B, F16 | 7,393 (1) | 68 ms | 108 ms | 978 tokens | 18 per second |
| Liquid AI d1-3B, Q4_K_M | 677 (76) | 50 ms | 271 ms | 235 tokens | |

Also used: span-02 (128x2.6B, 14.7 GB), for development and calibration; Cloudflare Clef 27B, during development.

Images: d1-3B can read them, and it is the one used in the depth examples.

Two controlled measurements from development, on the same PC: with d1-3B and short texts, 32 requests at a time gave 98 to 130 evaluations per second; a 3,300-token text with 8 questions took 0.21 s in one call.

**Language models, in LM Studio**, used through the LLM block or to draft modules and flows: Gemma 4 12B QAT, Flint 40B (Q4_K_M, about 24 GB), Muse Glimmer 28B. Also installed: Qwen3 0.6B and 1.7B, Spark X2.5 4B, FunctionGemma 270M. GUI-Decisions 2B was tried; LM Studio treats it as a language model.

**Cloud, optional:** Inception `mercury-decide`, 10 evaluations.

**Models that run inside the program.** GPU memory was read with PyTorch or `nvidia-smi` in October and November 2026. Times are after the model is loaded.

| Model | Task | GPU memory | Time and conditions |
|---|---|--:|---|
| [Voxtral Mini 4B Realtime](https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602) | speech to text | 8.7 GB | first text after 1.5 to 2 s, live from the microphone |
| [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet), [lite](https://huggingface.co/ZhengPeng7/BiRefNet_lite) | background removal | 1.7, 0.9 GB | about 0.1 s per photo, at 1024×1024 |
| [MODNet](https://huggingface.co/Xenova/modnet) | background removal, portraits | none | runs on the CPU |
| [OmDet-Turbo](https://huggingface.co/omlab/omdet-turbo-swin-tiny-hf), [LLMDet tiny](https://huggingface.co/iSEE-Laboratory/llmdet_tiny) | object detection | 0.6, 1.9 GB | hundredths of a second per photo |
| SigLIP 2 [base](https://huggingface.co/google/siglip2-base-patch16-224), [large](https://huggingface.co/google/siglip2-large-patch16-256) | image classification | 0.8, 1.8 GB | hundredths of a second per photo |
| Depth Anything V2 Metric Large, [indoor](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf), [outdoor](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Outdoor-Large-hf) | distance in metres | 2.0 GB each | under 0.1 s per photo |
| [Timestral 209M](https://huggingface.co/mistralai/Timestral-209M) | time series forecasts | 0.9 GB | loads in 2.5 s, about 37 ms per forecast |
| [TRELLIS-text xlarge](https://github.com/microsoft/TRELLIS) | text to 3D | 15.1 GB peak, 7 GB idle | about 4 s at 12 steps, 7 s at 25; 22 s to start |
| [YuE2-3B](https://huggingface.co/m-a-p/YuE2-3B) | music | 11.7 GB peak | 0.4 s per second of song |
| [TRIBE v2](https://huggingface.co/facebook/tribev2) | predicted brain activity | 14.3 GB peak | 10 s per second of video, plus about a minute to load |

### On a smaller card

**Untested.** Memory is what decides. For the heaviest blocks the program checks the free GPU memory first and tells you if it is not enough. By size alone, d1-3B (5.1 GB measured with the automatic settings) could fit an 8 GB card, while text to 3D and TRIBE v2 cannot fit a 12 GB one. Expect longer times than the ones above. AMD and Intel GPUs are untested too: memory is read with `nvidia-smi`, and without it the program uses small automatic settings.

## Security

**How the encryption works.** Your password becomes a key with PBKDF2-SHA256 (600,000 rounds, random salt). Requests and replies use AES-256-GCM. A request is accepted only within 5 minutes of its time stamp, and only once. Replies are padded, so the tunnel does not see their exact length. The generated password is random; if you choose your own, use at least 12 random characters, because whoever records the traffic can try to guess it offline.

![The access screen: it asks for the address and the password; beside it, this device, a padlock on the cable and the program on the PC](docs/images/14-access.webp)

The first thing whoever opens the address sees: the password stays on the device, and what goes through the tunnel is already encrypted.

**What it does not protect from.**

- The tunnel service knows your address, when you use it and roughly how much data goes through.
- When the page itself is loaded through the tunnel, a dishonest tunnel operator could alter it. For the highest privacy, save `decisioni.html` on your device and open it from there.
- The key comes from the password alone: whoever gets the password later can read traffic recorded earlier.
- LM Studio's own server has no password. If you choose to open it to the home network, anyone on that network can use it directly.
- `config.json` holds your password and API keys in plain text. It is ignored by git, like its damaged copies (`*.bad-*`): keep it that way, and do not share the folder.

**The password gives full use of the page. There are no separate guest accounts.** Whoever has it can:

- use every model you allow, including cloud models paid with your key;
- read, change and delete modules, flows, saved results, saved photos and history;
- run flows, which can call web addresses, open pages in Chrome and run the Python functions in `funzioni/` **on your PC**.

So give it only to people you trust, and in the window limit the allowed models to the ones they need.

**Leave these off for guests** (all three are off in a new installation):

| Switch | What it opens |
|---|---|
| Password for Python functions | writing and running **any code on your PC** from the page. There is no default password: until you choose one, functions can only be written on the PC |
| HTTP requests to the home network | your router, NAS, cameras and other local services. |
| Webcam | the cameras connected to the PC, through the Video block |

**What leaves your PC**, besides the tunnel: requests made by HTTP, Browser and Video blocks to the addresses you write; cloud models, if you add a key; text given to TRIBE v2, which is read aloud by Google's speech service; the downloads described above. LM Studio, Chrome and the tunnel programs are other people's software and follow their own rules.

## Optional blocks and what they need

The program starts with `requirements.txt` alone. Blocks whose model is missing stay hidden or say what is missing. Install their libraries with `requirements-models.txt` and put each model in its folder:

```powershell
hf download google/siglip2-base-patch16-224 --local-dir models/zero_shot_image_classification/CLASSIFICA/siglip2_base
```

| Block | Folder under `models/` | Weights | Without an NVIDIA GPU |
|---|---|--:|---|
| Forecast | `timeseries_forecasting/TIMESTRAL` | 0.8 GB | falls back to the CPU, untested |
| Depth | `depth_estimation/DEPTH/interni`, `.../esterni` | 1.2 GB each | falls back to the CPU, untested |
| Speech, Call | `automatic_speech_recognition/VOXTRAL_REALTIME` | 8.3 GB | falls back to the CPU, untested |
| Mask | `image_segmentation/MASCHERA/birefnet`, `birefnet_lite`, `modnet` | 0.4, 0.2, under 0.1 GB | MODNet always runs on the CPU; BiRefNet falls back, untested |
| Detect | `zero_shot_object_detection/RILEVA/omdet_turbo`, `llmdet_tiny` | 0.4, 0.6 GB | falls back to the CPU, untested |
| Classify | `zero_shot_image_classification/CLASSIFICA/siglip2_base`, `siglip2_large` | 1.4, 3.3 GB | falls back to the CPU, untested |
| Text to 3D | `text_to_3d/TRELLIS`, with its own Python 3.12 in `.venv` | 5.3 GB | does not work |
| Music | `text_to_audio/YUE2`, with its own Python 3.12 in `.venv` | 7.3 GB | does not work |
| Brain activity | `brain_encoding/TRIBEV2`, with its own Python 3.12 in `.venv` | | see below |

- **Works without any GPU block:** modules, flows, conditions, text, formulas, HTTP, Browser (needs Chrome or Edge), Video, CSV, Python functions, PHP analysis. How fast LM Studio itself runs without a GPU depends on LM Studio and is untested here.
- **Text to 3D and Music** need manual installation: the expected contents of the folder are described at the top of `strumenti/testo3d_lavoratore.py` and `strumenti/musica_lavoratore.py`.
- **Brain activity (TRIBE v2)** also needs analysis code that is not part of this repository, so for now the block stays unavailable after a fresh installation.
- Sources and licences of every model and program: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Project structure

| Path | Contents |
|---|---|
| `LMStudioNet.pyw` | desktop window, command line, encrypted proxy, flow engine |
| `decisioni/` | sources of the web page; `build_page.py` joins them into `decisioni.html` |
| `decision_client.py` | Python client and its command line |
| `strumenti/` | one module per block, plus the managers of the local models |
| `ottimizza/`, `accorcia/` | faster modules (split questions) and shorter prompts, both verified on the answers |
| `crea_modulo/`, `crea_flusso/` | drafting modules and flows with a local language model |
| `lingua.py`, `lingue/` | the two languages: catalogues of the texts |
| `funzioni/` | your Python functions; three example files are included |
| `esempi_*.py` | example modules and flows, added when a block is available |

The interface is in English and Italian: the program starts in English and you change it in the window; the page has its own EN / IT menu. Texts are written in English in the code, their Italian versions are in `lingue/`. Comments are in English; many file names and identifiers are still in Italian, and so are a few stored names, such as the `sì` of a yes/no answer in prompts, CSV files and the API.

## Join in

It was tested on one PC only, so what you see on yours is worth a lot here.

| You have | What helps |
|---|---|
| 10 seconds | **Star it** to find it again: it works as a bookmark, and it helps others find it. Or **Watch > Custom > Releases** to hear only of new versions |
| 1 minute | [Vote what comes next](https://github.com/giusedobiz/HomeDecideck/discussions/categories/ideas) |
| 2 minutes | [Tell us how it runs on your card](https://github.com/giusedobiz/HomeDecideck/issues/new?template=card.yml): no card but an RTX 5090 has been tried |
| a question | [Ask in Q&A](https://github.com/giusedobiz/HomeDecideck/discussions/categories/q-a), beginner's questions too |
| a flow that works | [Show it](https://github.com/giusedobiz/HomeDecideck/discussions/categories/show-and-tell): it can become an example for everybody |
| an afternoon | the [good first issues](https://github.com/giusedobiz/HomeDecideck/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) and [CONTRIBUTING.md](CONTRIBUTING.md) |

For AI agents and language models: [llms.txt](llms.txt). News: [CHANGELOG.md](CHANGELOG.md).

## Known limits

- Windows only.
- One password, no roles.
- The microphone works only over `https` (through the tunnel) or on the PC itself: a browser rule.
- Decision models are a recent kind of model: you need one that LM Studio can serve through `/v1/systemone`.

## Licence

Code released under the [MIT licence](LICENSE), copyright 2026 Giuseppe Bisceglia. The models and programs it can use have their own licences and are not included: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

LM Studio, NVIDIA, Windows and the other names belong to their owners. This is an independent, unofficial project.

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
