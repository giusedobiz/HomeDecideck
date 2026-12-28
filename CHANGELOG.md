# Changelog

## 1.1.0, 28 December 2026

- **A new window.** The views are on the left, each with its state. The first one is a 3D diagram of what is going on: the graphics card with the models in memory, the cloud services, the program, your home network, the Internet. What is on is blue, and home and Internet have their switch beside them.
- **Models from the first view.** The models of LM Studio are listed there with their size, and each is loaded or unloaded from its row. What is in memory is read from LM Studio while you use the window.
- The code to scan from the phone is in the first view too, with or without the password in it.
- **When Internet access does not start, or closes on its own, the window says so**, with the reason or where to read it.
- **More than one zrok account.** Up to ten, each in a folder of its own; you choose by hand which one is in use, and the program never changes it by itself. If zrok has blocked the account because it is over the limit of its plan, the program says so and stops; it opens with Cloudflare instead only if you ticked it.
- **A new look for the web page**, the one of the window, light and dark. Kinds of blocks are told apart by a drawing instead of a colour. A wire is gray at rest, brass while something goes through it, blue once it has carried a value. The access screen shows where your data is encrypted and where it is opened.
- Scrolling over a list in the window no longer changes its value.
- A new README and a new site, with moving examples.
- **Four guides on the site**, in English and Italian: what a decision model is, LM Studio from the phone, automations without code, how much graphics memory is needed.
- Discussions are open: questions, ideas, and a place to show your flows.

## 1.0.0, 26 December 2026

First public version.

- Flows on a canvas: decisions, local LLMs, vision, speech, music, 3D, forecasts, HTTP, browser, Python, loops and saved results.
- Modules of yes/no, choice and score questions, on text, JSON, conversations and images.
- Runs on CSV files, on video frames and on live speech.
- Access from the home network or from the Internet, end-to-end encrypted, with cloudflared, ngrok or zrok.
- Python client and an API guide that AI agents can read.
- Interface in English and Italian.

Tested on one PC: Windows 11, NVIDIA RTX 5090, LM Studio 0.4.32.
