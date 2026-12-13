
import qrcode

from io import BytesIO
from base64 import b64encode


def generate_qr_code(reservation_code):

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4
    )

    qr.add_data(reservation_code)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color="#173c35",
        back_color="white"
    )

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    encoded = b64encode(
        buffer.getvalue()
    ).decode("utf-8")

    return "data:image/png;base64," + encoded
