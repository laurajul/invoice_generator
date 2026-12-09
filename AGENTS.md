# Invoice generator – agent guide

Generates an invoice PDF (LaTeX) from a Markdown/YAML template in `md/`.
Fully non-interactive; never run it expecting prompts.

## Workflow

1. `python invoice.py --list` → JSON list of available templates (with load errors, if any).
2. Pick/create the template (see below). One template = one sender + recipient + invoice text.
3. Generate:
   ```sh
   .venv/bin/python invoice.py --template <name> --amount 900 --number 20240712 \
       --currency CHF --lang de [--date YYYY-MM-DD] [--output basename] --json
   ```
   Success: `{"ok": true, "pdf": ".../pdf/<number>.pdf", ...}`, exit 0.
   Failure: `{"ok": false, "error": "..."}`, exit 1 (the LaTeX log is in `latex/<name>_pdflatex.log`).
4. Verify: `pdftotext -layout <pdf> -` and render with `pdftoppm -png -r 60` to eyeball it.

## Flags

| flag | default | notes |
|---|---|---|
| `--template` | – | name in `md/`, with or without `.md` |
| `--amount` | – | `900` or `900.50` |
| `--number` | – | invoice number, also the payment reference; escaped for LaTeX |
| `--currency` | `CHF` | `CHF`, `EUR`, `USD`, `GBP` (also euro/dollar/pound/franc) |
| `--lang` | `de` | `de` or `en` (labels, date format, babel) |
| `--date` | today | invoice date; this is *not* the service date, which belongs in the template text |
| `--output` | number | basename in `pdf/` |

## Behaviour

- CHF + Swiss/Liechtenstein IBAN → page 1 is the letter, page 2 has a payment table and the
  Swiss QR bill (`qrbill`, converted with `inkscape`). Anything else → EPC QR code on page 1.
- Template values are inserted as **raw LaTeX** (use `\\` for line breaks, `\par` for paragraphs).
  Values containing `:` must be single-quoted in YAML.
- Required keys: see `examples/template_example.md` (copy it to `md/<name>.md`). `Recipient_Street`
  is optional and only adds the debtor to the Swiss QR bill.
- Per-invoice facts (service date, amount in the text, project names, notes) live in the
  template text, so create a new template per recurring client/engagement rather than editing others.
- `md/`, `pdf/`, `latex/`, `images/` are gitignored: they hold private data. Never commit them.

## Requirements

Python env (`environment.yml` / `.venv`: segno, qrbill, pyyaml), `pdflatex`, `inkscape`.
Header image: `images/ecg3.png`.
