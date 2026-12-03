# One command: generate the .tex from BUET_HellBent2_templates and compile it to PDF with tectonic.
#   python build_hellbent.py            (run from anywhere)
# Output: hellbent2/notebook_full.pdf. Set TECTONIC env var to override the tectonic path.
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, 'hellbent2')
TEX = os.path.join(OUT_DIR, 'notebook_full.tex')
TECTONIC = os.environ.get('TECTONIC', r'E:\Work\Study\2-2\CSE213\term\.build\tools\tectonic\tectonic.exe')

subprocess.run([
    sys.executable, os.path.join(HERE, 'gen_notebook.py'),
    os.path.join(HERE, '..', 'BUET_HellBent2_templates'),
    '-o', TEX,
    '-t', os.path.join(HERE, 'template_header_hellbent.tex'),
    '--author', 'BUET_HellBent2: Adnan Ahamed Tamim, Ragib Shahrier, Rayyan Khalil',
    '--initials', 'Bangladesh University of Engineering and Technology -- BUET_HellBent2',
    '--compact',
    '--exclude', os.path.join(OUT_DIR, 'exclude.txt'),
], check=True)

r = subprocess.run([TECTONIC, '-X', 'compile', TEX], cwd=OUT_DIR, capture_output=True, text=True)
if r.returncode != 0:
    print(r.stdout[-2000:], r.stderr[-2000:])
    sys.exit('tectonic failed (if it says xmalloc failed, free some RAM and rerun)')

pdf = os.path.join(OUT_DIR, 'notebook_full.pdf')
try:
    import pymupdf
    print(f'Built {pdf}: {pymupdf.open(pdf).page_count} pages')
except ImportError:
    print(f'Built {pdf}')
