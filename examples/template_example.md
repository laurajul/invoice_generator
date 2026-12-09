---
# Demo template (fictional data). Copy to md/<name>.md, e.g. md/rosalind_franklin.md.

# Sender (raw LaTeX allowed; use \\ for line breaks inside a value)
Name: Rosalind Franklin
Address line 0: Sidgwick Ave
Address line 1: ZIP Kings College London
Address line 2: UK
Email: rosalind.franklin@kings.ac.uk
TaxID: 000.000.000.000

# Payment (IBAN starting with CH/LI + currency CHF => Swiss QR bill, otherwise EPC QR code)
Beneficiary: Rosalind Franklin
IBAN: GB29NWBK60161331926819
Bic: NWBKGB2L
Bank: National Westminster Bank
bank_anschrift: National Westminster Bank, London

# Recipient
Recipient_Name: University of Cambridge
Recipient_Address: Trinity Ln
Recipient_Street: Trinity Ln 1           # optional; only adds the debtor to the Swiss QR bill
Recipient_City: CB21TN Cambridge         # "<postcode> <town>"
Recipient_Country: UK

# Text (quote values containing ':' with single quotes)
Title: 'Invoice for Workshop on X-Ray Diffraction Patterns \\ "The Secret of Life"'
Unit: Workshop
Salutation: Hello,
InvoiceText: 'Attached you will find the invoice for my workshop on X-Ray diffraction patterns which took place in October 1952.'
TaxNotice: As a small business owner in accordance with § 19 Abs. 1 UStG, VAT is not charged.
Closing: Thank you very much for the collaboration,
---
