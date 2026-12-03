"""生成可正常打开的 PDF 测试附件，并校验下载文件完整性。

早期的测试附件只写了 "%PDF-1.4" 头和一行文本，缺少 PDF 对象、xref 与 trailer，
下载后虽然非空，但阅读器无法打开。这里生成结构完整的最小 PDF 1.4 文件。
"""
from __future__ import annotations

from pathlib import Path


def _escape(text: str) -> str:
    return (text.replace("\\", r"\\")
                .replace("(", r"\(")
                .replace(")", r"\)"))


def build_pdf_bytes(title: str, lines: list[str]) -> bytes:
    """生成一页 A4、Helvetica 字体的最小合法 PDF（内容仅使用 ASCII）。"""
    stream_lines = [
        "BT",
        "/F1 18 Tf",
        "60 780 Td",
        f"({_escape(title)}) Tj",
        "/F1 12 Tf",
        "0 -30 Td",
    ]
    for line in lines:
        stream_lines.append(f"({_escape(line)}) Tj")
        stream_lines.append("0 -20 Td")
    stream_lines.append("ET")
    stream = "\n".join(stream_lines).encode("ascii")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream + b"\nendstream",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"

    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")
    return bytes(out)


def write_pdf(path: Path, title: str, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_pdf_bytes(title, lines))
    return path


def validate_pdf(data: bytes) -> tuple[bool, str]:
    if not data.startswith(b"%PDF-"):
        return False, "缺少 PDF 文件头"
    if b"/Type /Catalog" not in data or b"/Type /Page" not in data:
        return False, "缺少 Catalog/Page 对象"
    if b"startxref" not in data or b"\nxref\n" not in data:
        return False, "缺少 xref 交叉引用表"
    if b"trailer" not in data or b"%%EOF" not in data[-64:]:
        return False, "缺少 trailer 或 %%EOF"
    marker = data.rfind(b"startxref")
    tail = data[marker:].split()
    if len(tail) < 2 or not tail[1].isdigit():
        return False, "startxref 偏移无效"
    offset = int(tail[1])
    if not data[offset:offset + 4].startswith(b"xref"):
        return False, "xref 偏移指向错误"
    return True, "合法 PDF 结构"


def validate_download(path: Path, source: Path) -> tuple[bool, str]:
    """校验下载文件是合法 PDF，且与上传源文件字节一致。"""
    if not path.exists():
        return False, "下载文件不存在"
    data = path.read_bytes()
    valid, reason = validate_pdf(data)
    if not valid:
        return False, reason
    if data != source.read_bytes():
        return False, "下载内容与上传源文件不一致"
    return True, f"合法 PDF，{len(data)} bytes，与源文件字节一致"
