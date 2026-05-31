"""Download Monday item attachments: extract text, and provide bytes for files
(images, etc.) that should be re-attached to the Jira issue."""
import io

import requests

# Extensions we turn into Jira description text. Anything else (png, jpg, doc,
# csv, xlsx, xls, ...) is uploaded to the Jira issue as a file attachment instead.
_TEXT_EXTENSIONS = {"pdf", "docx", "txt", "md", "log"}


def is_text_asset(asset) -> bool:
    return (asset.file_extension or "").lower() in _TEXT_EXTENSIONS


def download_asset(asset) -> bytes:
    """Download an asset's bytes from its temporary Monday public URL."""
    if not asset.public_url:
        raise ValueError("no download URL available")
    resp = requests.get(asset.public_url, timeout=120)
    resp.raise_for_status()
    return resp.content


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()


def _extract_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs).strip()


def _extract_text(data: bytes) -> str:
    for encoding in ("utf-8", "latin-1"):
        try:
            return data.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace").strip()


def _extract_one(ext: str, data: bytes) -> str:
    ext = ext.lower()
    if ext == "pdf":
        return _extract_pdf(data)
    if ext == "docx":
        return _extract_docx(data)
    return _extract_text(data)


def extract_text_from_assets(assets: list) -> str:
    """Build a description fragment from the text-bearing attachments only.

    Each readable attachment becomes a `### filename` heading followed by its
    text. Download/parse failures are noted by filename so nothing is silently
    dropped. Returns "" when there are no text assets.
    """
    sections = []
    for asset in assets:
        name = asset.name or f"asset-{asset.id}"
        try:
            data = download_asset(asset)
            text = _extract_one(asset.file_extension, data)
            sections.append(f"### {name}\n{text if text else '_(no extractable text)_'}")
        except Exception as exc:  # noqa: BLE001 - one bad file must not abort the item
            sections.append(f"### {name}\n_(could not read attachment: {exc})_")
    return "\n\n".join(sections).strip()
