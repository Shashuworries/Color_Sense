"""Rebuild README.pdf from README.md. Needs the markdown package and wkhtmltopdf."""
import pathlib
import subprocess

import markdown

root = pathlib.Path(__file__).resolve().parents[1]
body = markdown.markdown((root / "README.md").read_text(encoding="utf-8"),
                         extensions=["tables", "fenced_code"])
css = ("body{font-family:DejaVu Sans,sans-serif;font-size:13px;color:#14213d;line-height:1.45}"
       "img{max-width:100%;page-break-inside:avoid}h1,h2,h3{page-break-after:avoid}"
       "h2{border-bottom:2px solid #2a6fdb}table{border-collapse:collapse;width:100%}"
       "tr{page-break-inside:avoid}td,th{border:1px solid #ccd;padding:5px;text-align:left}"
       "th{background:#eef3fc}pre{background:#f3f5f9;padding:10px}")
page = root / "_readme.html"
page.write_text(f'<meta charset="utf-8"><style>{css}</style>{body}', encoding="utf-8")
subprocess.run(["wkhtmltopdf", "--quiet", "--enable-local-file-access", "-s", "A4",
                str(page), str(root / "README.pdf")], check=True)
page.unlink()
