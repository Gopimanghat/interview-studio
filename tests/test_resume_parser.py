import io
from docx import Document
from app.services.resume_parser import extract_resume_text


def test_docx_resume_parser():
    output = io.BytesIO()
    document = Document()
    document.add_paragraph("Python developer with SQL experience")
    document.save(output)
    assert "Python developer" in extract_resume_text("resume.docx", output.getvalue())


def test_empty_docx_resume():
    output = io.BytesIO()
    Document().save(output)
    assert extract_resume_text("resume.docx", output.getvalue()) == ""


def test_rejects_unsupported_extension():
    try:
        extract_resume_text("resume.txt", b"hello")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Unsupported format was accepted")
