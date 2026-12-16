import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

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

MAX_EXTRACTION_INPUT_TOKENS = int(os.getenv("MAX_EXTRACTION_INPUT_TOKENS", "12000"))

OCR_EXTRACTION_PROMPT = (
    "Extract all underwriting, property, valuation, EPC, lease, rent, credit, and solicitor text "
    "from this UK Buy-to-Let broker document verbatim. "
    "Preserve all tables in clean GitHub-Flavored Markdown (| col | col |). "
    "Preserve numbers and dates accurately; transcribe any unclear or smudged figures as [ILLEGIBLE] rather than guessing. "
    "Do not summarize or interpret."
)


@dataclass
class ParsedDocument:
    filename: str
    text: str
    wrapped_attachment: str
    ocr_pages_used: int = 0
    total_pages: int = 1
    was_truncated: bool = False
    estimated_tokens: int = 0


class BrokerDocumentParser:
    """Extracts and context-bounds text from digital PDFs, scanned PDFs, images, and text files."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        max_input_tokens: int = MAX_EXTRACTION_INPUT_TOKENS,
    ):
        self.model_name = model_name or os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.5-flash-lite")
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.max_input_tokens = max_input_tokens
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

    def _enforce_context_budget(self, text: str) -> Tuple[str, bool, int]:
        """Truncates oversized documents deterministically (preserving head + tail summary) if over token budget."""
        est_tokens = max(1, len(text) // 4) if text else 0
        if est_tokens <= self.max_input_tokens:
            return text, False, est_tokens

        max_chars = self.max_input_tokens * 4
        head_chars = int(max_chars * 0.70)
        tail_chars = max_chars - head_chars
        bounded = (
            f"{text[:head_chars].rstrip()}\n\n"
            f"... [TRUNCATED_TO_CONTEXT_BUDGET: {est_tokens} est. tokens exceeded {self.max_input_tokens} limit] ...\n\n"
            f"{text[-tail_chars:].lstrip()}"
        )
        return bounded, True, self.max_input_tokens

    def parse_with_metadata(self, data: bytes, filename: str) -> ParsedDocument:
        """Parses file bytes with per-page hybrid OCR, context-window budget guard, and XML attachment fencing."""
        ext = Path(filename).suffix.lower()
        ocr_pages = 0
        total_pages = 1

        if ext in SUPPORTED_TEXT_EXTS:
            raw_text = data.decode("utf-8", errors="replace").strip()
        elif ext == ".pdf":
            raw_text, ocr_pages, total_pages = self._extract_pdf_hybrid(data)
        elif ext in SUPPORTED_IMAGE_MIMES:
            raw_text = self._extract_via_multimodal(data, mime_type=SUPPORTED_IMAGE_MIMES[ext])
            ocr_pages = 1
        else:
            raise ValueError(f"Unsupported document format '{ext}' for file '{filename}'.")

        bounded_text, was_truncated, est_tokens = self._enforce_context_budget(raw_text)
        safe_name = Path(filename).name.replace('"', "'")
        wrapped = (
            f'<untrusted_document_attachment filename="{safe_name}" truncated="{str(was_truncated).lower()}">\n'
            f"{bounded_text}\n"
            f"</untrusted_document_attachment>"
        )
        return ParsedDocument(
            filename=safe_name,
            text=bounded_text,
            wrapped_attachment=wrapped,
            ocr_pages_used=ocr_pages,
            total_pages=total_pages,
            was_truncated=was_truncated,
            estimated_tokens=est_tokens,
        )

    def parse_bytes(self, data: bytes, filename: str) -> str:
        """Backward-compatible helper returning bounded extracted text."""
        return self.parse_with_metadata(data, filename).text

    def parse_file(self, file_path: str | Path) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Broker document not found: {path}")
        return self.parse_bytes(path.read_bytes(), filename=path.name)

    def _extract_pdf_hybrid(self, data: bytes) -> Tuple[str, int, int]:
        """Extracts digital pages via pypdf and routes only sparse/scanned pages (<50 chars) to Gemini Vision."""
        try:
            import pypdf  # type: ignore

            reader = pypdf.PdfReader(io.BytesIO(data))
            total_pages = len(reader.pages)
            page_outputs: List[str] = []
            ocr_pages = 0

            for idx, page in enumerate(reader.pages):
                native_txt = (page.extract_text() or "").strip()
                if len(native_txt) >= 50:
                    page_outputs.append(f"--- Page {idx + 1} ---\n{native_txt}")
                else:
                    # Isolate single scanned page into its own 1-page PDF buffer for targeted Vision OCR
                    writer = pypdf.PdfWriter()
                    writer.add_page(page)
                    single_page_buf = io.BytesIO()
                    writer.write(single_page_buf)
                    ocr_txt = self._extract_via_multimodal(
                        single_page_buf.getvalue(), mime_type="application/pdf"
                    )
                    ocr_pages += 1
                    if ocr_txt:
                        page_outputs.append(f"--- Page {idx + 1} (OCR) ---\n{ocr_txt}")

            return "\n\n".join(page_outputs).strip(), ocr_pages, total_pages
        except ImportError:
            # Fallback if pypdf is unavailable
            ocr_txt = self._extract_via_multimodal(data, mime_type="application/pdf")
            return ocr_txt, 1, 1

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