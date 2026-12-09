#!/usr/bin/env python3
"""Invoice generator (non-interactive, agent-friendly).

Examples
--------
  python invoice.py --list
  python invoice.py --template rosalind_franklin --amount 400 \
      --number 20240712 --currency GBP --lang en

Everything is passed via flags, nothing is prompted. On success the last line
of stdout is the path of the PDF (or a JSON object with --json); on failure the
exit code is non-zero and the error goes to stderr (or JSON with --json).

Templates are Markdown files in md/ with YAML front matter (see AGENTS.md and
examples/template_example.md).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime

import segno
import yaml
from segno import helpers

ROOT = os.path.dirname(os.path.abspath(__file__))
MD_DIR = os.path.join(ROOT, 'md')
PDF_DIR = os.path.join(ROOT, 'pdf')
LATEX_DIR = os.path.join(ROOT, 'latex')

REQUIRED_KEYS = [
    'Name', 'Address line 0', 'Address line 1', 'Address line 2', 'Email', 'TaxID',
    'Beneficiary', 'IBAN', 'Bic', 'Bank', 'bank_anschrift',
    'Recipient_Name', 'Recipient_Address', 'Recipient_City', 'Recipient_Country',
    'Title', 'Unit', 'Salutation', 'InvoiceText', 'TaxNotice', 'Closing',
]
OPTIONAL_KEYS = ['Recipient_Street']  # only used for the Swiss QR bill debtor

CURRENCIES = {  # ISO code -> LaTeX symbol
    'EUR': '\\euro', 'USD': '\\$', 'GBP': '\\pounds', 'CHF': 'CHF',
}
CURRENCY_ALIASES = {'euro': 'EUR', 'dollar': 'USD', 'pound': 'GBP', 'franc': 'CHF'}

LANGS = {
    'de': {
        'babel': 'ngerman', 'taxid': 'Steuernummer/AHV-Nummer', 'invoice_no': 'Rechnungsnummer',
        'payment': 'Zahlungsinformationen', 'holder': 'Kontoinhaberin', 'bank_addr': 'Bank Anschrift',
        'reference': 'Verwendungszweck', 'see_next': 'Bitte beachten Sie die Angaben und den '
                                                       'Einzahlungsschein auf der folgenden Seite.',
        'payee': 'Zahlungsempfängerin', 'bank_addr_short': 'Bankadresse', 'amount': 'Betrag',
        'months': ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August',
                   'September', 'Oktober', 'November', 'Dezember'],
        'date_fmt': '{d}. {m} {y}', 'qr_lang': 'de',
    },
    'en': {
        'babel': 'english', 'taxid': 'Tax ID', 'invoice_no': 'Invoice number',
        'payment': 'Payment information', 'holder': 'Beneficiary', 'bank_addr': 'Bank address',
        'reference': 'Note to payee', 'see_next': 'Please see the details and the payment slip '
                                                   'on the following page.',
        'payee': 'Beneficiary', 'bank_addr_short': 'Bank address', 'amount': 'Amount',
        'months': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                   'September', 'October', 'November', 'December'],
        'date_fmt': '{m} {d}, {y}', 'qr_lang': 'en',
    },
}


class InvoiceError(Exception):
    pass


# --------------------------------------------------------------------------- templates
def template_path(name):
    name = os.path.basename(name)
    if name.endswith('.md'):
        name = name[:-3]
    path = os.path.join(MD_DIR, name + '.md')
    if not os.path.exists(path):
        raise InvoiceError(f"Template '{name}' not found in md/. Use --list.")
    return path


def load_template(path):
    with open(path, encoding='utf-8') as f:
        content = f.read()
    parts = content.split('---', 2)
    if len(parts) < 3 or parts[0].strip():
        raise InvoiceError(f"{path}: YAML front matter delimited by '---' lines is missing.")
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError as e:
        raise InvoiceError(f"{path}: invalid YAML ({e}). Quote values containing ':' "
                           f"with single quotes.")
    missing = [k for k in REQUIRED_KEYS if k not in data or data[k] in (None, '')]
    if missing:
        raise InvoiceError(f"{path}: missing front matter keys: {', '.join(missing)}")
    return {k: (str(v) if v is not None else '') for k, v in data.items()}


def list_templates():
    out = []
    for fn in sorted(os.listdir(MD_DIR)) if os.path.isdir(MD_DIR) else []:
        if not fn.endswith('.md'):
            continue
        try:
            d = load_template(os.path.join(MD_DIR, fn))
            out.append({'template': fn[:-3], 'sender': d['Name'], 'recipient': d['Recipient_Name'],
                        'title': d['Title'].replace('\\\\', ' ').strip(), 'iban': d['IBAN']})
        except InvoiceError as e:
            out.append({'template': fn[:-3], 'error': str(e)})
    return out


# --------------------------------------------------------------------------- helpers
def normalize_currency(value):
    v = value.strip()
    code = CURRENCY_ALIASES.get(v.lower(), v.upper())
    if code not in CURRENCIES:
        raise InvoiceError(f"Unsupported currency '{value}'. Use one of: {', '.join(CURRENCIES)}.")
    return code


def tex_escape(text):
    """Escape CLI-supplied text (template values are raw LaTeX by design)."""
    table = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#',
             '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}',
             '^': r'\textasciicircum{}'}
    return ''.join(table.get(c, c) for c in text)


def format_date(d, lang):
    L = LANGS[lang]
    return L['date_fmt'].format(d=d.day, m=L['months'][d.month - 1], y=d.year)


def split_street(line):
    """'Musterstrasse 12.' -> ('Musterstrasse', '12')"""
    line = line.strip().rstrip('.')
    m = re.match(r'^(.*?)\s+(\d+\s?\w?)$', line)
    return (m.group(1), m.group(2)) if m else (line, '')


def split_town(line):
    """'8000 Zürich' -> ('8000', 'Zürich')"""
    m = re.match(r'^(\d+)\s+(.*)$', line.strip())
    return (m.group(1), m.group(2)) if m else ('', line.strip())


COUNTRY_CODES = {'schweiz': 'CH', 'switzerland': 'CH', 'liechtenstein': 'LI',
                 'deutschland': 'DE', 'germany': 'DE', 'österreich': 'AT', 'austria': 'AT'}


def make_swiss_qr_slip(amount, reference, data, lang, base):
    """Swiss QR bill as PDF (210x105 mm). Returns path relative to ROOT."""
    from qrbill import QRBill
    if not shutil.which('inkscape'):
        raise InvoiceError("inkscape is required to convert the Swiss QR bill SVG to PDF.")
    street, house = split_street(data['Address line 0'])
    pcode, town = split_town(data['Address line 1'])
    creditor = {'name': data['Beneficiary'], 'street': street, 'house_num': house,
                'pcode': pcode, 'city': town, 'country': 'CH'}
    debtor = None
    if data.get('Recipient_Street'):
        d_street, d_house = split_street(data['Recipient_Street'])
        d_pcode, d_town = split_town(data['Recipient_City'])
        d_country = COUNTRY_CODES.get(data['Recipient_Country'].lower())
        if d_country:
            debtor = {'name': data['Recipient_Name'], 'street': d_street, 'house_num': d_house,
                      'pcode': d_pcode, 'city': d_town, 'country': d_country}
    try:
        bill = QRBill(account=data['IBAN'].replace(' ', ''), creditor=creditor,
                      amount=f"{amount:.2f}", currency='CHF', debtor=debtor,
                      additional_information=reference, language=LANGS[lang]['qr_lang'])
    except ValueError as e:
        raise InvoiceError(f"Swiss QR bill: {e}")
    svg = os.path.join(LATEX_DIR, f'{base}_qrbill.svg')
    pdf = os.path.join(LATEX_DIR, f'{base}_qrbill.pdf')
    bill.as_svg(svg)
    try:
        subprocess.run(['inkscape', svg, '--export-type=pdf', f'--export-filename={pdf}'],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        raise InvoiceError("inkscape failed to convert the Swiss QR bill SVG to PDF.")
    return os.path.relpath(pdf, ROOT)


def make_epc_qr(amount, reference, data, base):
    path = os.path.join(LATEX_DIR, f'{base}_epc.png')
    helpers.make_epc_qr(name=data['Beneficiary'], iban=data['IBAN'], amount=amount,
                        text=reference, encoding='utf-8').save(path, scale=5)
    return os.path.relpath(path, ROOT)


# --------------------------------------------------------------------------- LaTeX
def build_latex(data, amount, number, code, lang, invoice_date, base):
    L = LANGS[lang]
    symbol = CURRENCIES[code]
    raw_number, number = number, tex_escape(number)  # raw for QR payloads, escaped for LaTeX
    use_swiss = code == 'CHF' and data['IBAN'].replace(' ', '')[:2] in ('CH', 'LI')
    qr_kind = 'swiss' if use_swiss else 'epc'

    page2 = ''
    qr_block = ''
    if use_swiss:
        slip = make_swiss_qr_slip(amount, raw_number, data, lang, base)
        payment = f"\\textbf{{{L['payment']}:}} {L['see_next']}\n"
        page2 = (
            "\\newpage\n\\thispagestyle{empty}\n"
            "\\vspace*{3cm}\n"
            f"{{\\large\\textbf{{{L['payment']}}}}}\\par\\vspace{{0.8em}}\n"
            "\\renewcommand{\\arraystretch}{1.5}\n"
            "\\begin{tabular}{@{}p{4.2cm}p{10cm}@{}}\n"
            f"{L['payee']} & \\textbf{{{data['Beneficiary']}}} \\\\\n"
            f"IBAN & \\textbf{{{data['IBAN']}}} \\\\\n"
            f"BIC & {data['Bic']} \\\\\n"
            f"Bank & {data['Bank']} \\\\\n"
            f"{L['bank_addr_short']} & {data['bank_anschrift']} \\\\\n"
            f"{L['amount']} & \\textbf{{{amount:.2f} {symbol}}} \\\\\n"
            f"{L['reference']} & \\textbf{{{number}}} \\\\\n"
            "\\end{tabular}\n"
            "\\AddToShipoutPictureBG*{\\AtPageLowerLeft{\\includegraphics[width=\\paperwidth]{"
            + slip + "}}}\n"
        )
    else:
        epc = make_epc_qr(amount, raw_number, data, base)
        payment = (
            f"\\textbf{{{L['payment']}:}}\n\\begin{{quote}}\n\\small\n"
            f"{L['holder']}: \\textbf{{{data['Beneficiary']}}} \\\\\n"
            f"IBAN: \\textbf{{{data['IBAN']}}}\\\\\n"
            f"BIC: \\textbf{{{data['Bic']}}}\\\\\n"
            f"Bank: \\textbf{{{data['Bank']}}}\\\\\n"
            f"{L['bank_addr']}: {data['bank_anschrift']}\\\\\n"
            f"{L['reference']}: \\textbf{{{number}}}\n\\end{{quote}}\n"
        )
        qr_block = f"\\begin{{center}}\n\\includegraphics[width=0.3\\textwidth]{{{epc}}}\n\\end{{center}}\n"

    tex = f"""\\documentclass[11pt,a4paper]{{article}}
\\usepackage[utf8]{{inputenc}}
\\usepackage[{L['babel']}]{{babel}}
\\usepackage{{eurosym}}
\\usepackage{{geometry}}
\\usepackage{{graphicx}}
\\usepackage{{eso-pic}}

\\geometry{{top=0cm, bottom=1cm, left=2.5cm, right=2.5cm}}
\\setlength{{\\parindent}}{{0pt}}
\\setlength{{\\parskip}}{{0.4em}}

\\begin{{document}}
\\thispagestyle{{empty}}
\\begin{{center}}
  \\noindent\\makebox[\\linewidth]{{\\includegraphics[width=\\paperwidth]{{images/ecg3.png}}}}
  \\vspace*{{0.3cm}}
\\end{{center}}

\\textbf{{{data['Name']}}} \\\\
{data['Address line 0']} \\\\
{data['Address line 1']}\\\\
{data['Address line 2']} \\\\
{data['Email']} \\\\
{L['taxid']}: {data['TaxID']} \\\\
{format_date(invoice_date, lang)}

\\vspace{{0.4em}}

\\textbf{{{data['Recipient_Name']}}}\\\\
{data['Recipient_Address']} \\\\
{data['Recipient_City']} \\\\
{data['Recipient_Country']} \\\\

\\vspace{{0.4em}}

\\section*{{{data['Title']} \\\\ {L['invoice_no']}: {number}}}

\\vspace{{0.4em}}

{data['Salutation']} \\\\

{data['InvoiceText']}

\\textbf{{{data['Unit']}: {amount:.2f} {symbol}}}

{data['TaxNotice']}

\\vspace{{0.4em}}

{data['Closing']}

{data['Name']}

\\vspace{{0.9em}}

{payment}
{qr_block}
{page2}
\\end{{document}}
"""
    return tex, qr_kind


def compile_pdf(tex, base):
    tex_path = os.path.join(LATEX_DIR, f'{base}.tex')
    log_path = os.path.join(LATEX_DIR, f'{base}_pdflatex.log')
    with open(tex_path, 'w', encoding='utf-8') as f:
        f.write(tex)
    with open(log_path, 'w') as log:
        res = subprocess.run(['pdflatex', '-interaction=nonstopmode', '-output-directory', LATEX_DIR,
                              tex_path], cwd=ROOT, stdout=log, stderr=log)
    built = os.path.join(LATEX_DIR, f'{base}.pdf')
    if res.returncode != 0 or not os.path.exists(built):
        with open(log_path, encoding='utf-8', errors='replace') as f:
            errs = [l.rstrip() for l in f if l.startswith('!')][:5]
        raise InvoiceError(f"pdflatex failed ({log_path}): {' | '.join(errs) or 'see log'}")
    out = os.path.join(PDF_DIR, f'{base}.pdf')
    os.replace(built, out)
    return out, tex_path


# --------------------------------------------------------------------------- CLI
def run(args):
    data = load_template(template_path(args.template))
    try:
        amount = float(str(args.amount).replace(',', '.'))
    except ValueError:
        raise InvoiceError(f"Invalid amount '{args.amount}'.")
    if amount <= 0:
        raise InvoiceError("Amount must be positive.")
    code = normalize_currency(args.currency)
    try:
        invoice_date = datetime.strptime(args.date, '%Y-%m-%d').date() if args.date else date.today()
    except ValueError:
        raise InvoiceError(f"Invalid --date '{args.date}', expected YYYY-MM-DD.")
    base = re.sub(r'[^\w.-]', '_', args.output or args.number)
    if base.endswith('.tex') or base.endswith('.pdf'):
        base = base[:-4]

    for d in (PDF_DIR, LATEX_DIR):
        os.makedirs(d, exist_ok=True)
    tex, qr_kind = build_latex(data, amount, args.number, code, args.lang, invoice_date, base)
    pdf, tex_path = compile_pdf(tex, base)
    return {'ok': True, 'pdf': pdf, 'tex': tex_path, 'template': args.template, 'number': args.number,
            'amount': f'{amount:.2f}', 'currency': code, 'date': invoice_date.isoformat(),
            'lang': args.lang, 'qr': qr_kind}


def main(argv=None):
    p = argparse.ArgumentParser(description='Generate an invoice PDF from a md/ template.')
    p.add_argument('--list', action='store_true', help='list templates (JSON) and exit')
    p.add_argument('--template', help='template name in md/ (with or without .md)')
    p.add_argument('--amount', help='invoice amount, e.g. 900 or 900.50')
    p.add_argument('--number', help='invoice number, also used as payment reference')
    p.add_argument('--currency', default='CHF', help='CHF (default), EUR, USD, GBP')
    p.add_argument('--lang', choices=list(LANGS), default='de', help='de (default) or en')
    p.add_argument('--date', help='invoice date YYYY-MM-DD (default: today)')
    p.add_argument('--output', help='output basename in pdf/ (default: invoice number)')
    p.add_argument('--json', action='store_true', help='print result/errors as JSON')
    args = p.parse_args(argv)

    try:
        if args.list:
            print(json.dumps(list_templates(), ensure_ascii=False, indent=2))
            return 0
        missing = [f'--{k}' for k in ('template', 'amount', 'number') if not getattr(args, k)]
        if missing:
            raise InvoiceError(f"Missing required arguments: {', '.join(missing)}")
        result = run(args)
    except InvoiceError as e:
        if args.json:
            print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False))
        else:
            print(f'Error: {e}', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False) if args.json else result['pdf'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
