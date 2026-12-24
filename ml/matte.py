"""Background removal for stills with rembg's U2-Net (Apache-2.0 weights, MIT code)."""
from common import emit, main

def run(req):
    from PIL import Image
    from rembg import new_session, remove
    remove(Image.open(req["path"]).convert("RGB"), session=new_session("u2net")).save(req["out"])
    emit("item", out=req["out"])

main(run)
