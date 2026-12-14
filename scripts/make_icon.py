"""Export icons from the mechanically restored, approved PNG master.

No redrawing and no image-generation calls. SVG deliberately embeds the PNG
artwork: it is a self-contained image container, not traced vector artwork.
"""
import base64
import os
import tempfile
from io import BytesIO
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 24, 32, 48, 64, 128, 256)


def atomic_write(path,data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.'+path.name+'-',delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        os.replace(temporary,path)
    finally:
        if temporary is not None and temporary.exists():temporary.unlink()


def master_image():
    with Image.open(ROOT/'design/icons/order-flow-master.png') as source:
        if source.width != source.height or source.width < 256:
            raise ValueError('The approved icon master must be square and at least 256px.')
        return source.convert('RGBA')


def render(size):
    return master_image().resize((size,size),Image.Resampling.LANCZOS)


def main():
    destination = ROOT/'assets/icons'
    master = master_image()
    frames = [master.resize((size,size),Image.Resampling.LANCZOS) for size in SIZES]
    png = BytesIO();frames[-1].save(png,format='PNG')
    ico = BytesIO();frames[-1].save(ico,format='ICO',sizes=[(size,size) for size in SIZES],append_images=frames[:-1])
    atomic_write(destination/'order-flow.png',png.getvalue())
    atomic_write(destination/'order-flow.ico',ico.getvalue())
    encoded = base64.b64encode(png.getvalue()).decode('ascii')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 256 256" width="256" height="256">
<title>Order Flow — approved artwork</title>
<desc>Self-contained PNG image container, not traced vector artwork. High resolution source is in design/icons.</desc>
<image width="256" height="256" xlink:href="data:image/png;base64,{encoded}"/>
</svg>
'''
    atomic_write(destination/'order-flow.svg',svg.encode('utf-8'))
    with Image.open(destination/'order-flow.ico') as icon:
        if icon.ico.sizes() != {(size,size) for size in SIZES}:
            raise RuntimeError('Application icon is missing a Windows resolution')
        for frame in frames:
            if icon.ico.getimage(frame.size).tobytes() != frame.tobytes():
                raise RuntimeError('Application icon frame does not match the approved master')


if __name__=='__main__':
    main()
