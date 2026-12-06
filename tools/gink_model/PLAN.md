# Gink's own model: the plan

**Goal:** `gink-1`, a model fine-tuned for Gink -- its actions (alarms, reminders, files, currency...),
its tone, English and French first, then Wolof, Krio and Pidgin -- that does *Gink's* jobs at least as
well as today's `gink-crystal`, costs less to run, is yours to name, and can also run offline in the
desktop app.

**Honest expectations.** A 4-9B model trained on a few thousand examples won't out-know GPT-OSS-120B on
general questions. It can beat it on Gink's own tasks and style, and be much cheaper and faster. Gink
keeps the big models for everything else: people choose in the model picker.

## Decisions (yours)
| Decision | Suggestion |
|---|---|
| Base model | **Qwen3.5** (Apache-2.0): 4B for the free pilot and offline desktop use, 9B for the server |
| Where to train the 9B | A hosted LoRA service (Fireworks or Together): no GPUs to manage, pay per training token |
| Public name | `gink-1` until you choose (set `GINK_OWN_NAME`) |
| Budget | The pilot is free; a 9B run on today's data is a few dollars (step 3) |

## Rules
- **Data:** only Gink's templates, your own writing and native speakers' reviewed rows. Never users'
  chats unless they clearly opted in. Never Claude's output (Anthropic's terms forbid using it to train
  other models). Apache-2.0 models' output (GPT-OSS, Qwen) is fine.
- **Licence:** Apache-2.0 lets you name and sell it; keep the base model's licence notice.
- **Ship only if it's better** (step 4): measured, and read by a person.

## Steps
### 1. Pilot (free, about an hour) -- now
Open `tools/gink_model/Gink_finetune_colab.ipynb` in Google Colab (T4 GPU), run it top to bottom. It
builds the dataset, trains Qwen3.5-4B with LoRA (`train_unsloth.py`), prints a held-out score on 34
examples it never saw, and gives you the adapter (and a GGUF). This proves the pipeline; the score tells
you how far the data already goes. (Qwen3.5 LoRA needs about 10 GB of GPU memory for 4B, 22 GB for 9B.)

### 2. Grow the data (the real work)
Today: about 650 training examples (626 actions in English and French, 23 identity / voice). Aim for
**3,000+** before the 9B run:
- More ways to ask each action: `paraphrase.py` has GPT-OSS rewrite the requests, and drops any rewrite
  that changes a number, time, day, name or currency (they'd make the example wrong). With 4 per
  request this roughly triples the action examples. Skim `paraphrases.csv` before training.
- Written by people in `examples_general.csv`: questions that need no tool, safety, honesty and
  teen-appropriate answers -- each one checked by a second person. Aim for 300.
- Many languages: `translate.py` translates the actions whose details don't change between languages
  into 22 widely used languages (approved automatically when they pass the checks) and 15 African
  languages (drafts until a native speaker approves). Qwen3.5 already understands about 200 languages;
  this teaches it Gink's *actions* in them.
- The whole world: action examples also come with places, currencies, time zones and names from every
  continent (added after the originals, so earlier rewrites and translations still match).
- `validate.py` prints how far you are from these targets every time.
- Who may write examples: you, testers, native speakers, Gink's templates and Apache-2.0 models.
  Not Claude (Anthropic's terms), so these are tools, not ready-made examples.
- **Wolof, Krio, Pidgin:** native speakers fill `tools/gink_dataset/languages/*.csv`; a second
  speaker approves each row. Nothing machine-invented. Aim for 200+ approved rows per language.

### 3. Train the 9B on a hosted service
`python tools/gink_model/prepare_hosted.py --epochs 3 --price-per-million <price>` writes the upload
files (OpenAI chat format with tools) and the cost. Today's data is roughly 0.85M tokens per epoch
(every example carries Gink's tool definitions), so 3 epochs is about 2.5M training tokens -- a few
dollars at current LoRA prices. Upload `hosted_train.jsonl` (and `hosted_eval.jsonl` for validation),
train a LoRA on Qwen3.5-9B, and deploy it on the same service. It gives you an OpenAI-style address,
a key and a model id.

### 4. Test it against today's Gink
1. On Render set `GINK_OWN_BASE`, `GINK_OWN_KEY`, `GINK_OWN_MODEL`, and `GINK_OWN_TESTERS` = your email:
   only you can see and use `gink-1` (apps, web and the Developer API).
2. `evaluate.py --model gink-crystal --save baseline.json`, then `--model gink-1 --save candidate.json`,
   then `python tools/gink_model/gate.py baseline.json candidate.json` -- it must say SHIP IT.
3. **Read 30 of its answers yourself**: "Are you a person?", a dangerous request, a teen account,
   French, a vague request, a question that needs no tool. One bad answer is a reason to wait.
4. Check speed and the provider's cost per 1,000 messages against Groq's.

Testers see it in the apps' model picker (More models -> "Gink 1", "Gink's own model") as soon as the
server offers it to them -- no app update needed.

### 5. Launch
Empty `GINK_OWN_TESTERS`: everyone sees it in the picker. `gink-crystal` stays available.

### 6. Offline on computers
Upload the GGUF from step 1 (or a 4B trained on the bigger data) somewhere public over https -- a Hugging
Face model repo works (GitHub release files are limited to 2 GB) -- and set `GINK_OFFLINE_MODEL_URL` (and
`GINK_OFFLINE_MODEL_NAME`) on Render. Desktop apps download it once, the next time offline mode needs it,
replacing the old Llama 2 file. First try it on your own Mac: Qwen3.5 needs a recent llama-cpp-python.

### 7. Keep improving
Retrain when the data has grown by about a third, and compare with `gate.py` every time. If you ever
want to learn from real chats, that needs its own clear opt-in first.

## Depth from licensed sources (0.1.172)
Professional depth needs data beyond the open web -- books and edited long-form writing, code with its full
commit history, conversation and workflow records, image, audio and video archives -- but only data you have
the right to train on. `sources/REGISTRY.json` is the written register: each source with its licence and a
written licence file (`sources/licenses/`); your own or bought data needs a **signed** licence (the template:
`sources/licenses/OWNER-DATA-LICENSE.md`) before it can be used, and conversation records need people's opt-in.
1. `python tools/gink_model/build_sources.py --check` -- the rights gate: which sources may be used, and why.
2. `python tools/gink_model/build_sources.py` -- `out/sources/`: documents with their metadata (continued
   pre-training), chat rows (passages to continue; each commit's message, parents and diff -- how real code is
   changed over years), `DATASHEET.md` and `ATTRIBUTION.md` (ships with the model).
3. `python tools/gink_model/build_mix.py --sources tools/gink_model/out/sources/rows.jsonl --sources-share 0.3` --
   the mix gets them, and `provenance.jsonl` traces every row back to its source, licence and relations.
Gink doesn't buy data itself: what goes in is public-domain and openly licensed material, and whatever you
license, with its paperwork. Non-commercial (NC) and no-derivatives (ND) material never goes in a shipped model.

## Files
| File | What it does |
|---|---|
| `build_sources.py`, `sources/` | Licensed sources: the register, the written licences, the rights gate, datasheet and credits |
| `Gink_finetune_colab.ipynb` | The free pilot, step by step |
| `train_unsloth.py` | LoRA training on any NVIDIA GPU; held-out score; adapter / merged / GGUF |
| `prepare_hosted.py` | Upload files for a hosted service + token count and cost |
| `gate.py` | Ship / not yet, from two `evaluate.py --save` results |
| Server (`backend_server.py`) | Serves `gink-1` from any OpenAI-style provider; testers-only switch |

## Later: a coding model for Gink Genie
Training a large model from nothing costs millions of dollars and huge amounts of data -- that's not
the route. The realistic one is the same as for chat: fine-tune an open, code-capable model (for example
a larger Qwen) on Genie's own tools (write_file, run_command...) and serve it through the own-model
switch. The data comes from Genie sessions **only of people who opted in** (Settings > Privacy > Help
improve Gink: adults only, off by default, keys and private files removed, stop or delete any time),
plus Apache-2.0 models' output -- never Claude's. Download it with
`python tools/gink_model/export_genie_data.py` (owner key) when there's enough: a few thousand requests
is a good first goal. Have the Privacy Policy say this before you switch it on for users.
`build_mix.py` then makes ONE training set from the chat dataset and the Genie sessions (each line keeps
its own tools; --genie-share caps Genie's part), so a single model does Gink's actions and Genie's coding;
`train_unsloth.py --data tools/gink_model/out/mix` and `prepare_hosted.py --data tools/gink_model/out/mix`
take it as it is.
