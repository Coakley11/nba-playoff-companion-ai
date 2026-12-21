import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import suite_parent_brand as brand  # noqa: E402


def test_the_logo_is_small_enough_to_redraw_often_and_keeps_its_shape():
    from base64 import b64decode
    from io import BytesIO

    from PIL import Image

    uri = brand.suite_logo_uri()
    assert len(uri) < 150_000
    small = Image.open(BytesIO(b64decode(uri.split(",", 1)[1])))
    art = Image.open(brand.LOGO)
    assert abs(small.width / small.height - art.width / art.height) < 0.01
