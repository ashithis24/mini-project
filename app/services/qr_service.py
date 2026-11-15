import os
import io
import base64
import qrcode
from flask import current_app

def generate_qr_base64(data_string):
    """
    Generates a QR code and returns an inline base64 data URI (data:image/png;base64,...).
    """
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(data_string)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#0d6efd", back_color="white")
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{img_str}"


def get_location_qr_payload(location):
    """
    Generates a structured text payload for a storage location rack/shelf.
    """
    return (
        f"MEDICHAIN-360-LOCATION\n"
        f"Code: {location.code}\n"
        f"Room: {location.room}\n"
        f"Rack: {location.rack}\n"
        f"Shelf: {location.shelf}\n"
        f"Capacity: {location.capacity}\n"
        f"ID: {location.id}"
    )


def get_batch_qr_payload(batch):
    """
    Generates a structured text payload for a medicine batch label.
    """
    med_name = batch.medicine.name if batch.medicine else "Unknown"
    return (
        f"MEDICHAIN-360-BATCH\n"
        f"Medicine: {med_name}\n"
        f"Batch: {batch.batch_number}\n"
        f"Qty: {batch.quantity}\n"
        f"Mfg: {batch.manufacturing_date}\n"
        f"Exp: {batch.expiry_date} ({batch.expiry_status.upper()})\n"
        f"Location: {batch.location_exact_display}"
    )


def save_qr_to_file(data_string, filename):
    folder = current_app.config.get('QR_FOLDER', os.path.join(current_app.root_path, 'static', 'qrcodes'))
    os.makedirs(folder, exist_ok=True)
    filepath = os.path.join(folder, filename)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(data_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1e293b", back_color="white")
    img.save(filepath)
    return filepath
