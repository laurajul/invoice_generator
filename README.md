# Invoice Generator with EPC Payment QR Code

This project is an Invoice Generator that creates an invoice with an EPC payment QR code using the `segno` Python library. The invoice is generated as a PDF using LaTeX.

<img src="images/preview.png" alt="alt text" width="400" />

## Features

- Generate professional invoices in PDF format
- Include EPC payment QR codes for easy payments (non-CHF)
- For CHF invoices a Swiss QR bill (Einzahlungsschein, via `qrbill`) is appended as last page; needs `inkscape` for the SVG→PDF conversion. Optional front matter key `Recipient_Street` adds the debtor to the slip
- Customizable invoice details via templates in `md/`
- German and English via `--lang`

## Prerequisites

- Python 3.6 or higher
- LaTeX distribution (e.g., TeX Live, MiKTeX)

## Installation

1. Clone the repository:
    ```sh
    git clone https://github.com/yourusername/invoice-generator.git
    cd invoice-generator
    ```

2. Create a conda environment from the environment YAML file:
    ```sh
    conda env create -f environment.yml
    ```

3. Activate the conda environment:
    ```sh
    conda activate invoice-generator
    ```

4. Ensure LaTeX is installed on your system. For TeX Live:
    ```sh
    sudo apt-get install texlive-full  # On Debian/Ubuntu
    ```

5. Fill in your payment information and invoice text in the `invoice_details.md` file.

## Usage

The generator is a non-interactive CLI (see `AGENTS.md` for the full guide):

```sh
cp examples/template_example.md md/rosalind_franklin.md   # demo template
python invoice.py --list
python invoice.py --template rosalind_franklin --amount 400 \
    --number 20240712 --currency GBP --lang en
```

The PDF is written to `pdf/<number>.pdf`. Add `--json` for machine-readable output.

## Configuration

Templates live in `md/` (YAML front matter, see `examples/template_example.md`) and contain
sender, bank details, recipient and invoice text.

## Contributing

Contributions are welcome! Please fork this repository and submit pull requests with your improvements.

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.

## Acknowledgements

- [Segno](https://github.com/heuer/segno) for generating QR codes
- [LaTeX](https://www.latex-project.org/) for document preparation
