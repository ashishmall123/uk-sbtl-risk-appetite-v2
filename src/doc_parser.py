import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

SUPPORTED_TEXT_EXTS = {".txt", ".md", ".csv", ".json"}
SUPPORTED_IMAGE_MIMES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

OCR_EXTRACTION_PROMPT = (
    "Extract all underwriting, property, valuation, EPC, lease, rent, credit, and solicitor text "
    "from this UK Buy-to-Let broker document verbatim. Preserve numbers, dates, and table values accurately. "
    "Do not summarize or interpret."
)


class BrokerDocumentParser:
    """Extracts raw text from digital PDFs, scanned PDFs, images, and text files before Node 1 Guardrails."""

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.5-flash-lite")
        self.api_key = os.getenv("GEMINI_API_KEY")
        self._client: Optional[genai.Client] = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            if not self.api_key:
                raise RuntimeError("GEMINI_API_KEY is required for multimodal OCR document parsing.")
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=45000),
            )
        return self._client

    def parse_bytes(self, data: bytes, filename: str) -> str:
        """Parses in-memory file bytes (used by FastAPI upload endpoints and CLI)."""
        ext = Path(filename).suffix.lower()

        if ext in SUPPORTED_TEXT_EXTS:
            return data.decode("utf-8", errors="replace").strip()

        if ext == ".pdf":
            extracted = self._extract_digital_pdf(data)
            # Fall back to multimodal Gemini OCR if PDF is scanned / image-only (<40 chars extracted)
            if len(extracted.strip()) >= 40:
                return extracted.strip()
            return self._extract_via_multimodal(data, mime_type="application/pdf")

        if ext in SUPPORTED_IMAGE_MIMES:
            return self._extract_via_multimodal(data, mime_type=SUPPORTED_IMAGE_MIMES[ext])

        raise ValueError(f"Unsupported document format '{ext}' for file '{filename}'.")

    def parse_file(self, file_path: str | Path) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Broker document not found: {path}")
        return self.parse_bytes(path.read_bytes(), filename=path.name)

    @staticmethod
    def _extract_digital_pdf(data: bytes) -> str:
        import io

        try:
            import pypdf  # type: ignore

            reader = pypdf.PdfReader(io.BytesIO(data))
            pages = [page.extract_text() or "" for page in reader.pages]
            return "\n\n".join(p.strip() for p in pages if p.strip())
        except ImportError:
            pass

        try:
            import pdfplumber  # type: ignore

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
            return "\n\n".join(p.strip() for p in pages if p.strip())
        except ImportError:
            return ""

    def _extract_via_multimodal(self, data: bytes, mime_type: str) -> str:
        client = self._get_client()
        response = client.models.generate_content(
            model=self.model_name,
            contents=[
                types.Part.from_bytes(data=data, mime_type=mime_type),
                OCR_EXTRACTION_PROMPT,
            ],
            config=types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=2500,
            ),
        )
        return (response.text or "").strip()