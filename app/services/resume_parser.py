import io
from docx import Document
import fitz


def extract_resume_text(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        text = ""
        with fitz.open(stream=content, filetype="pdf") as document:
            for page in document:
                text += page.get_text("text") + "\n"
        return text.strip()
    if lower.endswith(".docx"):
        document = Document(io.BytesIO(content))
        return "\n".join(
            line.strip()
            for paragraph in document.paragraphs
            if (line := paragraph.text.strip())
        ).strip()
    raise ValueError("Unsupported resume format. Upload a PDF or DOCX file.")
