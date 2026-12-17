"""Export report/CME434_Final_Report.docx to PDF with Microsoft Word (Windows only).
Run after every change to the report:  python report/make_pdf.py"""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
DOCX, PDF = HERE / "CME434_Final_Report.docx", HERE / "CME434_Final_Report.pdf"
ps = (f"$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
      f"$d = $w.Documents.Open('{DOCX}', $false, $true); $d.SaveAs([ref]'{PDF}', [ref]17); "
      f"$d.Close($false); $w.Quit()")
subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
print("PDF:", PDF, round(PDF.stat().st_size / 1e3), "KB")
