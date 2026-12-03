import os
import argparse
import fnmatch
import re

# Configuration matches the original JS
SECTIONS = [r'\section{', r'\subsection{', r'\subsubsection{']
EXTENSIONS = {'.cc', '.cpp', '.c', '.java', '.py', '.tex', '.sh', '.txt'}

# Characters that must be escaped in LaTeX text (section titles, author, ...)
_LATEX_ESCAPES = {
    '\\': r'\textbackslash{}',
    '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_',
    '{': r'\{', '}': r'\}',
    '~': r'\textasciitilde{}', '^': r'\textasciicircum{}',
}


def latex_escape(text):
    """Escape LaTeX special characters so titles print literally."""
    return ''.join(_LATEX_ESCAPES.get(ch, ch) for ch in text)


def get_file_content(filepath):
    """Reads file content, handling potential encoding issues."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except UnicodeDecodeError:
        # Fallback for non-UTF8 files
        with open(filepath, 'r', encoding='latin-1') as f:
            return f.read()


# Non-ASCII symbols the monospace font cannot render -> ASCII stand-ins
_CODE_CHAR_MAP = {
    '⊆': '(sub)', '⊇': '(sup)', '∩': '&', '∞': 'inf',
    '→': '->', '−': '-', '—': '--', '–': '-',
    '’': "'", '‘': "'", '“': '"', '”': '"',
}


def asciify_code(content):
    return ''.join(_CODE_CHAR_MAP.get(ch, ch) for ch in content)


def compact_code(content):
    """Drop blank lines and trailing whitespace (saves vertical space)."""
    lines = [ln.rstrip() for ln in content.splitlines()]
    return '\n'.join(ln for ln in lines if ln.strip()) + '\n'


_NOT_TYPES = {'return', 'else', 'new', 'delete', 'throw', 'case', 'goto', 'using', 'typedef', 'define'}
_NOT_NAMES = {'if', 'for', 'while', 'switch', 'return', 'sizeof', 'catch', 'operator', 'main',
              'decltype', 'static_assert', 'alignof', 'defined'}
_DEF_RE = re.compile(r'^\s*(?:template\s*<[^>]*>\s*)?((?:[\w:]+(?:<[^()]*?>)?[\s*&]+)+)(\w+)\s*\(')
_LAMBDA_RE = re.compile(r'\b(\w+)\s*=\s*\[[^\]]*\]\s*\(')


def function_names(code):
    """Names of functions defined in the code (definitions, not calls) + named lambdas."""
    names = []
    for ln in code.splitlines():
        m = _DEF_RE.match(ln)
        if m and m.group(1).split()[0] not in _NOT_TYPES and m.group(2) not in _NOT_NAMES:
            # find the matching ')' and require '{', ':' (ctor init) or end of line after it
            i, depth = m.end() - 1, 0
            while i < len(ln):
                depth += {'(': 1, ')': -1}.get(ln[i], 0)
                if depth == 0:
                    break
                i += 1
            rest = re.sub(r'^\s*(?:const|override|noexcept|->\s*[\w:<>]+|\s)*', '', ln[i + 1:])
            if i < len(ln) and (rest == '' or rest[0] in '{:' or rest.startswith('//')):
                names.append(m.group(2))
        names += _LAMBDA_RE.findall(ln)
    return list(dict.fromkeys(names))


def begin_listing(code):
    names = function_names(code)
    return '\\begin{lstlisting}' + ('[emph={' + ','.join(names) + '}]' if names else '') + '\n'


def notes_to_latex(content, compact=False):
    """Plain-text notes (.txt): prose is LaTeX-escaped and set as small paragraphs
    (one paragraph per line); lines between ``` fences become a code listing."""
    out, prose, code, in_code = [], [], [], False

    def flush_prose():
        if prose:
            out.append('{\\footnotesize ' + '\\par\n'.join(prose) + '\\par}\n')
            prose.clear()

    for ln in asciify_code(content).splitlines():
        if ln.strip().startswith('```'):
            if in_code:
                body = '\n'.join(code) + '\n'
                if compact:
                    body = compact_code(body)
                out.append(begin_listing(body) + body + '\\end{lstlisting}\n')
                code.clear()
            else:
                flush_prose()
            in_code = not in_code
        elif in_code:
            code.append(ln)
        elif ln.strip():
            prose.append(latex_escape(ln.strip()))
    flush_prose()
    return ''.join(out)


def load_excludes(path):
    """Reads glob patterns (relative to root, '/' separated) from a file."""
    if not path:
        return []
    with open(path, 'r', encoding='utf-8') as f:
        return [ln.strip() for ln in f
                if ln.strip() and not ln.strip().startswith('#')]


def is_excluded(rel_path, patterns):
    return any(fnmatch.fnmatch(rel_path, p) for p in patterns)


def walk(path, depth, root=None, excludes=(), compact=False):
    """Recursively walks the directory to build the LaTeX content."""
    if root is None:
        root = path
    ans = ''
    # Clamp depth to the available section headers
    header_idx = min(depth, len(SECTIONS) - 1)

    try:
        # Sort files to ensure deterministic order (Node's readdir is not guaranteed)
        files = sorted(os.listdir(path))
    except OSError:
        return ans

    for file in files:
        if file.startswith('.'):
            continue  # Skip hidden files

        full_path = os.path.join(path, file)
        rel_path = os.path.relpath(full_path, root).replace(os.sep, '/')
        if is_excluded(rel_path, excludes):
            continue

        if os.path.isdir(full_path):
            sub = walk(full_path, depth + 1, root, excludes, compact)
            if sub:  # skip folders with nothing printable (e.g. only PDFs)
                ans += f'\n{SECTIONS[header_idx]}{latex_escape(file)}}}\n'
                ans += sub

        elif os.path.isfile(full_path):
            base_name, ext = os.path.splitext(file)

            if ext.lower() in EXTENSIONS:
                ans += f'\n{SECTIONS[header_idx]}{latex_escape(base_name)}}}\n'

                content = get_file_content(full_path)
                if ext.lower() == '.tex':
                    ans += content
                elif ext.lower() == '.txt':
                    ans += notes_to_latex(content, compact)
                else:
                    content = asciify_code(content)
                    if compact:
                        content = compact_code(content)
                    if not content.endswith('\n'):
                        content += '\n'
                    # Note: We do NOT escape the content
                    # because lstlisting prints it verbatim.
                    ans += begin_listing(content) + content + '\\end{lstlisting}\n'

    return ans


def generate_tex(root_path, output_file, author, initials,
                 template_path='template_header.tex', excludes=(), compact=False):
    """Generates the final .tex file."""

    # 1. Read the template
    if os.path.exists(template_path):
        with open(template_path, 'r', encoding='utf-8') as f:
            template = f.read()
    else:
        print(f"Warning: '{template_path}' not found. Using a minimal default template.")
        template = (
            r"\documentclass{article}" "\n"
            r"\usepackage{listings}" "\n"
            r"\usepackage{multicol}" "\n"
            r"\begin{document}" "\n"
            r"\title{Notebook}" "\n"
            r"\author{${author} (${initials})}" "\n"
            r"\maketitle" "\n"
            r"\begin{multicols}{2}" "\n"
        )

    # 2. Replace placeholders with LaTeX-safe versions
    template = template.replace('${author}', latex_escape(author))
    template = template.replace('${initials}', latex_escape(initials))

    # 3. Walk directory and append content
    template += walk(root_path, 0, root_path, excludes, compact)

    # 4. Close document tags
    template += '\n\\end{multicols}'
    template += '\n\\end{document}\n'

    # 5. Write result
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(template)

    print(f"Success! TeX file generated at: {output_file}")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description='Generate a LaTeX team notebook from a folder of code.')
    ap.add_argument('root', nargs='?', default='./', help='directory to scan')
    ap.add_argument('-o', '--output', default='notebook.tex')
    ap.add_argument('-t', '--template', default=os.path.join(here, 'template_header.tex'))
    ap.add_argument('--author', default='BUET_PopCorn (Ragib, Fayeem, Fahim)')
    ap.add_argument('--initials', default='BUET_PopCorn')
    ap.add_argument('--exclude', help='file of glob patterns (relative to root) to skip')
    ap.add_argument('--compact', action='store_true',
                    help='remove blank lines from code to save space')
    args = ap.parse_args()

    generate_tex(args.root, args.output, args.author, args.initials,
                 args.template, load_excludes(args.exclude), args.compact)
