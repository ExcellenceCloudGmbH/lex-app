import base64
import mimetypes
import os
from pathlib import Path

import requests


def _guess_file_mime_type(path: str | os.PathLike[str]) -> str | None:
    """Resolve MIME type for a local filesystem path without URI fragment/query parsing.

    Uses Python 3.13+'s ``mimetypes.guess_file_type`` directly; on Python 3.12,
    synthesizes a suffix-only filename so ``#`` and ``?`` in real filenames are
    not stripped by URI-oriented ``mimetypes.guess_type``.
    """
    guess_file_type = getattr(mimetypes, "guess_file_type", None)
    if guess_file_type is not None:
        guessed_type, _ = guess_file_type(path)
        return guessed_type
    fs_path = Path(path)
    suffixes = "".join(fs_path.suffixes)
    target = f"file{suffixes}" if suffixes else fs_path.name
    guessed_type, _ = mimetypes.guess_type(target)
    return guessed_type


def build_attachments_from_paths(paths):
    """
    Convert local file paths into the JSON format expected by /api/send_email/.
    Returns:
      [
        {"name": "file.pdf", "content_base64": "...", "content_type": "application/pdf"},
        ...
      ]
    """
    out = []
    for p in paths:
        fs_path = os.fspath(p)
        guessed_type = _guess_file_mime_type(fs_path)
        content_type = guessed_type or "application/octet-stream"
        with open(fs_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        out.append(
            {"name": os.path.basename(fs_path), "content_base64": b64, "content_type": content_type}
        )
    return out

def send_email(subject, emails, body, attachments=None):
    """
    attachments (optional):
      - already prepared list of dicts (see formats above), OR
      - list of file paths -> pass build_attachments_from_paths(paths)
    """
    if not os.getenv("DEPLOYMENT_ENVIRONMENT"):
        return

    url = f"https://{os.getenv('DOMAIN_BASE')}/api/send_email/"
    headers = {
        "Authorization": f"Api-Key {os.getenv('LEX_API_KEY')}",
        "Content-Type": "application/json",
    }

    data = {"subject": subject, "emails": emails, "body": body}

    if attachments:
        data["attachments"] = attachments

    response = requests.post(url, json=data, headers=headers, timeout=20)

    if response.status_code == 200:
        return response.json()

    print("Failed with status code:", response.status_code)
    print("Response:", response.text)
    raise Exception("Failed to send email")

def get_client_roles():
    url = f"https://{os.getenv('DOMAIN_BASE')}/api/get_client_roles/"
    headers = {
        'Authorization': f"Api-Key {os.getenv('LEX_API_KEY')}",
        'Content-Type': 'application/json'
    }
    data = {
        'keycloak_client_id': os.getenv('KEYCLOAK_INTERNAL_CLIENT_ID')
    }

    response = requests.get(url, params=data, headers=headers)
    if response.status_code == 200:
        print(response.json())
        return response.json()
    else:
        print('Failed with status code:', response.status_code)
        print('Response:', response.text)
        raise Exception("Failed to get client roles")