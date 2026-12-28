# VECTOR//STUDIO

Open-source control center for the Anki / Digital Dream Labs **Vector** robot.
It runs next to [wire-pod](https://github.com/kercre123/wire-pod) on a Pi, laptop or PC, and you open it from your phone's browser.

![The Live tab, with the camera view, drive pad and sliders](pictures/live.png)

| Tab | What you get |
| --- | --- |
| **Pair** | Find your paired robots and connect with one tap |
| **Live** | Live camera stream, drive pad (WASD too), head/lift sliders, make him talk, animations |
| **Eyes** | Change his eye color, or swap his face for 8 custom eye styles (classic, wide, happy, angry, sleepy, scanner, pixel, matrix) or your own image |
| **Terminal** | Live Python terminal attached to the robot, plus a saved-scripts library |
| **AI Models** | Paste API keys for Claude, Gemini, OpenAI, OpenRouter, or use local Ollama. Then chat with his brain |
| **Memory** | Long-term memory, local (SQLite) or cloud (Supabase), shared with GHOST |
| **Resources** | The open-source Vector projects on GitHub, sorted and searchable |

It also includes a **GHOST bridge** (`bridge/`), so your GHOST agent can use Vector as its body, and an **OpenAI-compatible endpoint**, so Wire-Pod's "Hey Vector, I have a question" answers with *your* model and *your* memory.

| Eyes | Terminal | On your phone |
| --- | --- | --- |
| ![Eight eye styles and an eye color picker](pictures/eyes.png) | ![A Python terminal with saved scripts and snippets](pictures/terminal.png) | ![The Live tab on a phone](pictures/phone.png) |

These pictures use the built-in fake robot (`--mock`), so the camera view is a test pattern.

MIT licensed. Your keys stay on your server.

---

## 1. Install (Raspberry Pi / Linux / Mac / Windows)

You need Python 3.9 or newer, and wire-pod already set up with your Vector (see the Wire-Pod guide).

```bash
git clone https://github.com/Lotusborn19/vector-studio.git   # or unzip the download
cd vector-studio
python3 -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python3 -m anki_vector.configure                            # one time: links the SDK to your robot
python3 -m vector_studio
```

The terminal prints an address and an **access token**. On your phone, open `http://<server-ip>:8765` and paste the token.

**No robot handy?** Run `python3 -m vector_studio --mock` to get a fake robot with a fake camera, so you can try every feature.

> Termux: the web app runs fine, but the Vector SDK depends on `grpcio`, which is hard to install on Android. Run the server on a Pi or PC and use your phone as the screen.

## 2. Connect AI models (API keys)

1. Open **AI Models** and pick a provider.
2. Paste your API key and tap **Save**, then **Test connection**.
3. Edit **Personality** to change how he talks.

| Provider | Key from | Cost |
| --- | --- | --- |
| Ollama | none (install Ollama on a PC) | free |
| Gemini | Google AI Studio | free tier available |
| Claude | console.anthropic.com | paid |
| OpenAI | platform.openai.com | paid |
| OpenRouter | openrouter.ai | pay per use, many models |

Keys are saved in `data/settings.json` on your server (file mode 600). The browser only ever sees them masked (`sk-a••••1234`).

**Make Vector's voice use your model:** in Wire-Pod, go to **Server Settings → Knowledge Graph → Custom**.
- Endpoint: `http://<vector-studio-ip>:8765/v1`
- API key: your Vector Studio access token
- Model: anything, for example `vector-brain`

Now "Hey Vector, I have a question…" goes to your model, with his memories included.

## 3. Cloud memory (Supabase)

1. Create a free project at supabase.com.
2. Paste `supabase/schema.sql` into the SQL Editor and run it.
3. In **Memory**, choose **Cloud (Supabase)**, enter your project URL and service-role key, and save.

Teach him by voice or chat: *"remember that my name is Lotus"*. Undo with *"forget that my name is Lotus"*.

## 4. GHOST bridge

```bash
export VECTOR_URL=http://192.168.1.50:8765
export VECTOR_TOKEN=<token>
python bridge/ghost_bridge.py demo
```

Inside GHOST:

```python
from ghost_bridge import VectorBody
body = VectorBody.from_env()
tools = body.gemini_tools()          # or anthropic_tools() / openai_tools()
# when the model calls a tool:
result = body.handle(name, args)     # vector_say, vector_move, vector_eyes, vector_animate,
                                     # vector_status, vector_remember, vector_recall
```

`bridge/` uses only the Python standard library, so it runs in Termux.

## 5. Terminal cheat sheet

| Name | What it is |
| --- | --- |
| `robot` | the full Vector SDK object (`robot.behavior`, `robot.camera`, `robot.motors`, …) |
| `vs` | Vector Studio's wrapper (`vs.say()`, `vs.drive(l, r)`, `vs.status()`) |
| `say("hi")` | shortcut |
| `memory`, `brain`, `eyes` | memory store, AI brain, eye renderer |
| `degrees`, `distance_mm`, `speed_mmps` | SDK unit helpers |

Save code as a script, then run it any time from **My scripts**.

## Security

- The Terminal runs real Python on your server, so everything is locked behind the access token.
- Use it on your home network only. Never port-forward it to the internet.
- Change the token anytime by deleting `data/token.txt` and restarting, or by setting `VS_TOKEN` in `.env`.

## Test it

```bash
python3 tests/smoke_test.py     # 31 end-to-end checks in mock mode, no robot or internet needed
```

## Add your own eye style

Open `vector_studio/eyes.py`, write a function that draws on a 184×96 Pillow image, and add it to `STYLES`. It appears in the app automatically.

## Project layout

```
vector_studio/   server.py (API), robot.py (SDK + mock), eyes.py, brain.py, memory.py, terminal.py, config.py
static/          index.html (the whole web app), resources.json
bridge/          vector_client.py, ghost_bridge.py
supabase/        schema.sql
tests/           smoke_test.py
```

## Credits

Built on the work of the Vector community: wire-pod (kercre123), the wirepod_vector_sdk fork (cyb3rdog), and Digital Dream Labs for open-sourcing chipper. See [RESOURCES.md](RESOURCES.md).
