import subprocess
import os
import segno
from segno import helpers
from datetime import datetime
import yaml
import markdown2
import glob

# Directories
MD_DIR = 'md'
PDF_DIR = 'pdf'
LATEX_DIR = 'latex'


def ensure_directories():
    for directory in [MD_DIR, PDF_DIR, LATEX_DIR]:
        os.makedirs(directory, exist_ok=True)


def list_md_files():
    md_files = glob.glob(os.path.join(MD_DIR, '*.md'))
    if not md_files:
        raise FileNotFoundError(f"No markdown files found in '{MD_DIR}/' directory.")
    return sorted(md_files)


def select_md_file():
    md_files = list_md_files()
    print("\nVerfügbare Rechnungsvorlagen:")
    for i, f in enumerate(md_files, 1):
        print(f"  {i}. {os.path.basename(f)}")

    while True:
        try:
            choice = int(input("\nVorlage auswählen (Nummer): "))
            if 1 <= choice <= len(md_files):
                return md_files[choice - 1]
            print(f"Bitte geben Sie eine Nummer zwischen 1 und {len(md_files)} ein")
        except ValueError:
            print("Bitte geben Sie eine gültige Nummer ein")


def read_markdown_file(file_path):
    with open(file_path, 'r', encoding='utf-8') as file:
        content = file.read()
    return content

def parse_markdown(content):
    if '---' not in content:
        raise ValueError("Markdown file does not contain YAML front matter delimited by '---'.")
    
    parts = content.split('---')
    if len(parts) < 3:
        raise ValueError("Markdown file format is incorrect. It should contain YAML front matter delimited by '---'.")

    front_matter = parts[1].strip()
    md_content = parts[2].strip()

    data = yaml.safe_load(front_matter)
    return data, md_content

def generate_invoice(amount, invoice_number, data, md_content, output_filename):
    amount = float(amount)
    title = data['Title']
    salutation = data['Salutation']
    invoice_text = data['InvoiceText']
    tax_notice = data['TaxNotice']
    closing = data['Closing']
    unit = data['Unit']
    recipient_name = data['Recipient_Name']
    recipient_address = data['Recipient_Address']
    recipient_city = data['Recipient_City']
    recipient_country = data['Recipient_Country']
    
    qr_code = helpers.make_epc_qr(
        name=data['Beneficiary'],
        iban=data['IBAN'],
        amount=amount,
        text=invoice_number,
        encoding='utf-8'
    )
    qr_code_file = 'epc_qr_code.png'
    qr_code.save(qr_code_file, scale=5)

    md_content = md_content.replace('[AMOUNT]', f"{amount:.2f} {currency_symbol}")

    latex_template = f"""
    \\documentclass[11pt,a4paper]{{article}}
    \\usepackage[utf8]{{inputenc}}
    \\usepackage[ngerman]{{babel}}
    \\usepackage{{eurosym}}
    \\usepackage{{geometry}}
    \\usepackage{{graphicx}}
    \\usepackage{{fancyhdr}}

    \\geometry{{top=0cm, bottom=1cm, left=2.5cm, right=2.5cm}}

    \\setlength{{\\parindent}}{{0pt}}
    \\setlength{{\\parskip}}{{0.4em}}

    \\fancyhf{{}} % Clear current header/footer settings
    \\rfoot{{Seite \\thepage}}
    \\lfoot{{
        \\textbf{{Zahlungsinformationen:}}\\\\
        Kontoinhaberin: {data['Beneficiary']}\\\\
        IBAN: {data['IBAN']}\\\\
        BIC: {data['Bic']}\\\\
        Bank: {data['Bank']}\\\\
        Bank Anschrift: {data['bank_anschrift']}\\\\
        Verwendungszweck: {invoice_number}
    }}

    \\begin{{document}}
        \\thispagestyle{{empty}}
        % Include the header image
        \\begin{{center}} 
            %\\vspace*{{}}
            \\noindent\\makebox[\\linewidth]{{\\includegraphics[width=\\paperwidth]{{images/ecg3.png}}}}
            \\vspace*{{0.3cm}}
        \\end{{center}}

        % Your address
        \\textbf{{{data['Name']}}} \\\\
        {data['Address line 0']}   \\\\
        {data['Address line 1']}\\\\
        {data['Address line 2']} \\\\
        {data['Email']} \\\\
        Steuernummer/AHV-Nummer: {data['TaxID']} \\\\
        \\today

        \\vspace{{0.4em}}

        % Recipient address
        \\textbf{{{recipient_name}}}\\\\
        {recipient_address} \\\\
        {recipient_city} \\\\
        {recipient_country} \\\\

        \\vspace{{0.4em}}

        \\section*{{{title} \\\\ Rechnungsnummer: {invoice_number}}}

        \\vspace{{0.4em}}

        {salutation} \\\\

        {invoice_text}

        \\textbf{{{unit}: {amount:.2f} {currency_symbol}}}

        {tax_notice}

        \\vspace{{0.4em}}

        {closing}

        {data['Name']}

        \\vspace{{0.9em}}

        \\textbf{{Zahlungsinformationen:}}
        \\begin{{quote}}
            \\small % Makes the text smaller
            Kontoinhaberin: \\textbf{{{data['Beneficiary']}}} \\\\
            IBAN: \\textbf{{{data['IBAN']}}}\\\\
            BIC: \\textbf{{{data['Bic']}}}\\\\
            Bank: \\textbf{{{data['Bank']}}}\\\\
            Bank Anschrift: {data['bank_anschrift']}\\\\
            Verwendungszweck: \\textbf{{{invoice_number}}}
        \\end{{quote}}

        % Include the QR code
        \\begin{{center}}
            \\includegraphics[width=0.3\\textwidth]{{{qr_code_file}}}
        \\end{{center}}
    \\end{{document}}
    """

    with open(output_filename, 'w', encoding='utf-8') as f:
        f.write(latex_template)

    return output_filename


def compile_latex_to_pdf(latex_file):
    base_name = os.path.splitext(os.path.basename(latex_file))[0]
    log_file_path = os.path.join(LATEX_DIR, f'{base_name}_pdflatex.log')

    try:
        with open(log_file_path, 'w') as log_file:
            subprocess.run(
                ['pdflatex', '-interaction=nonstopmode', '-output-directory', LATEX_DIR, latex_file],
                check=True, stdout=log_file, stderr=log_file
            )

        # Move PDF from latex/ to pdf/
        pdf_in_latex = os.path.join(LATEX_DIR, f'{base_name}.pdf')
        pdf_in_pdf_dir = os.path.join(PDF_DIR, f'{base_name}.pdf')
        if os.path.exists(pdf_in_latex):
            os.rename(pdf_in_latex, pdf_in_pdf_dir)
            print(f"PDF erfolgreich erstellt: {pdf_in_pdf_dir}")
        else:
            print(f"Warnung: PDF nicht gefunden unter {pdf_in_latex}")
    except subprocess.CalledProcessError as e:
        print(f"Fehler bei der PDF-Kompilierung. Siehe {log_file_path} für Details.")

def cleanup(files_to_remove):
    for file in files_to_remove:
        try:
            os.remove(file)
            print(f"Removed file: {file}")
        except OSError as e:
            print(f"Error removing file {file}: {e}")


def get_currency_symbol(currency):
    currency_symbols = {
        'euro': '\\euro',
        'dollar': '\\$',
        'franc': 'CHF',
        'pound': '\\pounds',
        # Add other currencies as needed
    }
    return currency_symbols.get(currency.lower(), currency)


# Ensure output directories exist
ensure_directories()

# Select markdown template
md_file_path = select_md_file()
print(f"\nVerwende Vorlage: {md_file_path}")

# Get input from user
amount = input("Betrag eingeben: ")
invoice_number = input('Rechnungsnummer eingeben: ')
currency = input("Währung eingeben (euro, dollar, franc, pound, etc.): ")
currency_symbol = get_currency_symbol(currency)
output_filename = input('Dateiname für die Rechnung (ohne .tex Endung): ')
if not output_filename.endswith('.tex'):
    output_filename += '.tex'

# Put .tex file in latex/ directory
output_filepath = os.path.join(LATEX_DIR, output_filename)

# Read and parse the markdown file
md_content = read_markdown_file(md_file_path)
data, md_body = parse_markdown(md_content)

# Generate the invoice
latex_file = generate_invoice(amount, invoice_number, data, md_body, output_filepath)

# Compile the LaTeX file to PDF
compile_latex_to_pdf(latex_file)

# Cleanup QR code (intermediate files stay in latex/)
cleanup(['epc_qr_code.png'])

