# Model registry

Generated from `REGISTRY` in `backend/app/generate.py`, which also feeds the AI Models screen. Licences change: read the model card before commercial use.

"Location" is where the computation happens. `self-hosted` means a server you run and connect; it is not this computer unless you make it so. `remote` always means someone else's computer.

| Model | Use | Licence | Commercial use | Location | Cost | Connected | Needs |
|---|---|---|---|---|---|---|---|
| FLUX.2 [klein] 4B, 4-bit | image | Apache-2.0 | Yes | local | free | yes | Apple Silicon, 16 GB |
| Z-Image Turbo | image | Apache-2.0 | Yes | local | free | no | Apple Silicon, 16 GB+ |
| Openverse and Wikimedia photos | image | Per item: CC0, PD, CC BY | Yes, with credit | remote | free | yes | Internet |
| Cutroom 3D stories | video | Yours | Yes | local | free | yes | Chrome, Chromium or Edge |
| Animated stills | video | Built in | Yes | local | free | yes | Nothing |
| ComfyUI server: Wan 2.2, LTX, HunyuanVideo | video | Depends on model loaded | Check model | self-hosted | free | yes | A GPU machine you control |
| Replicate hosted models | video | Depends on model | Check model | remote | paid | yes | API token, billed per run |
| Wan 2.2 TI2V 5B | video | Apache-2.0 | Yes | self-hosted | free | yes | 24 GB VRAM |
| LTX-2 19B | video | LTX-2 Community License | Conditional | self-hosted | free | yes | Large NVIDIA GPU |
| HunyuanVideo 1.5 8.3B | video | Tencent Hunyuan Community | Conditional | self-hosted | free | yes | NVIDIA, 14 GB with offload |
| CogVideoX 5B | video | CogVideoX licence | Registration may apply | self-hosted | free | no | NVIDIA GPU |
| Mochi 1 | video | Apache-2.0 | Yes | self-hosted | free | no | Large NVIDIA GPU |
| Kokoro 82M | voice | Apache-2.0 | Yes | local | free | yes | Any Mac |
| Chatterbox | voice | MIT | Yes | local | free | no | GPU advised |
| Fish Speech S2 | voice | Fish Audio Research License | No, without a paid licence | local | free | no | GPU |
| XTTS v2 | voice | Coqui Public Model License | No | local | free | no | GPU |
| Cutroom score and sound design | audio | Yours | Yes | local | free | yes | Nothing |
| ACE-Step 1.5 | audio | MIT | Yes | self-hosted | free | yes | 4 GB+ VRAM |
| Stable Audio Open | audio | Stability AI Community | Conditional | local | free | no | GPU |
| faster-whisper base | speech | MIT | Yes | local | free | yes | Any Mac |
| FFmpeg afftdn | speech | LGPL/GPL | Yes | local | free | yes | Nothing |

## Language models
| Provider | Where it runs | Cost | Default |
|---|---|---|---|
| Claude through your signed-in Claude Code CLI | Anthropic | Included in your Claude plan, counts toward its limits | First choice |
| Ollama, qwen3.5:9b | This computer | Free | Fallback |
| Claude API | Anthropic | Billed per token | Off |
| Any OpenAI-compatible endpoint | Wherever you point it | Depends | Off |

## Not checked
The CogVideoX, Mochi, Z-Image and Chatterbox rows were not compared with their current model cards. None of them is connected.

## Honest limits on this Mac (M3, 16 GB)
Open video generation models need far more memory than this. Scenes are therefore animated stills with camera moves, not generated video. Connect a ComfyUI server with an NVIDIA GPU to get generated clips.
