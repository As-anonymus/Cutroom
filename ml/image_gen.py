"""FLUX.2 [klein] 4B (Apache-2.0) on Apple Silicon through mflux/MLX."""
import gc
from pathlib import Path
from common import emit, main

def run(req):
    import mlx.core as mx
    from mflux.models.common.config import ModelConfig
    from mflux.models.flux2.variants import Flux2Klein, Flux2KleinEdit
    mx.set_cache_limit(1 << 30)
    refs = req.get("reference_paths") or []
    cls = Flux2KleinEdit if refs else Flux2Klein
    emit("progress", value=0.02, message="Loading FLUX.2 klein 4B. The first use downloads 4.6 GB")
    model = cls(model_config=ModelConfig.flux2_klein_4b(), model_path=req.get("model_path") or "Runpod/FLUX.2-klein-4B-mflux-4bit")
    items = req["items"]
    # Encode every prompt, then let the 2 GB text encoder go. Keeping both networks made a 16 GB Mac swap on each image.
    encode, cache = model._encode_prompt_pair, {}
    for p in {it["prompt"] for it in items}:
        cache[p] = encode(prompt=p, negative_prompt=None, guidance=1.0); mx.eval([a for a in cache[p] if a is not None])
    model._encode_prompt_pair = lambda *, prompt, **_: cache[prompt]
    del encode; model.text_encoder = None; gc.collect(); mx.clear_cache()
    for i, it in enumerate(items):
        kw = dict(seed=int(it["seed"]), prompt=it["prompt"], num_inference_steps=int(req.get("steps", 4)),
                  width=int(it["width"]) // 16 * 16, height=int(it["height"]) // 16 * 16)
        if refs: kw["image_paths"] = [Path(r) for r in refs]
        img = model.generate_image(**kw)
        img.save(path=it["out"], overwrite=True)
        del img; gc.collect(); mx.clear_cache()
        emit("item", index=i, out=it["out"]); emit("progress", value=(i + 1) / len(items), message=f"image {i+1}/{len(items)}")

main(run)
