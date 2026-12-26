"""Modello Word per chiedere e pubblicare i dati sui data center (issue #113): una lettera generale e la scheda dei dati.

    python -m scripts.request_template        # riscrive i due file in web/templates/

Il file .docx si compone qui, senza librerie, dai testi di TEXTS: le due lingue hanno la stessa struttura e un test
confronta i file nel repository con quelli generati. Le parti fra parentesi quadre sono da completare e si evidenziano.
La data dentro lo ZIP è fissa: lo stesso testo dà sempre lo stesso file.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "web" / "templates"

TEXTS = {
    "it": {
        "file": "richiesta-dati.docx", "locale": "it-IT",
        "title": "Richiesta di dati sui data center",
        "hint": "Bozza da completare: sostituisci le parti evidenziate e togli quello che non serve. Non è un parere legale.",
        "from": ["Da: [nome e cognome, associazione o ente]", "[email o PEC]"],
        "to": ["A: [ente pubblico o gestore del data center]", "[email o PEC]"],
        "date": "[luogo], [data]",
        "subject": "Oggetto: dati sui data center in [Comune, Provincia o Regione]",
        "open": ["Buongiorno,",
                 "chiedo i dati che avete sui data center in [Comune, Provincia o Regione]. Servono a conoscere consumi ed "
                 "emissioni con dati che tutti possano controllare.",
                 "Per ogni data center chiedo:"],
        "ask": ["potenza IT installata;", "consumo elettrico annuo;",
                "generatori: potenza, combustibile e ore di funzionamento;", "acqua consumata in un anno;",
                "superficie e data di apertura."],
        "close": ["[Solo per un ente pubblico, altrimenti togli questa frase:] La richiesta è fatta ai sensi del decreto "
                  "legislativo 195/2005 sull'accesso all'informazione ambientale e, per gli altri dati, dell'articolo 5, "
                  "comma 2, del decreto legislativo 33/2013.",
                  "Se i dati sono già pubblicati, basta l'indirizzo internet. Se li ha un altro ente, vi chiedo di "
                  "indicarmelo. Se un dato non si può dare, vi chiedo di dire quale e perché.",
                  "Nell'allegato trovate una scheda da compilare e come pubblicare i dati perché tutti possano usarli.",
                  "Grazie,", "[firma]"],
        "sheet": "Allegato: scheda dei dati",
        "sheet_lead": "Una scheda per ogni data center. Un campo vuoto vuol dire «non noto», mai zero.",
        "head": ["Dato", "Valore", "Unità o formato"],
        "rows": [["Nome del data center", ""], ["Gestore", ""], ["Indirizzo e Comune", ""],
                 ["Codice OpenStreetMap", "se noto, per esempio way/123456789"], ["Anno dei dati", "AAAA"],
                 ["Potenza IT installata", "kW"], ["Consumo elettrico annuo", "kWh"],
                 ["PUE", "energia totale divisa per energia dei computer"], ["Acqua consumata in un anno", "m³"],
                 ["Generatori: potenza termica", "MW"], ["Generatori: combustibile", "per esempio gasolio"],
                 ["Generatori: ore di funzionamento", "ore in un anno"], ["Superficie dell'edificio", "m²"],
                 ["Data di apertura", "AAAA-MM-GG"], ["Fonte del dato", "documento o indirizzo internet"]],
        "publish": "Come pubblicare i dati",
        "steps": ["Un solo file CSV: una riga per data center, una colonna per ogni dato della scheda.",
                  "Una licenza aperta scritta accanto al file, per esempio CC BY 4.0.",
                  "Un indirizzo internet che non cambia, per esempio nel portale open data dell'ente.",
                  "Un aggiornamento all'anno, conservando gli anni passati.",
                  "Nessun dato personale."],
    },
    "en": {
        "file": "data-request.docx", "locale": "en-GB",
        "title": "Request for data on data centers",
        "hint": "Draft to complete: replace the highlighted parts and remove what you do not need. This is not legal advice.",
        "from": ["From: [full name, association or body]", "[email]"],
        "to": ["To: [public body or data center operator]", "[email]"],
        "date": "[place], [date]",
        "subject": "Subject: data on the data centers in [municipality, province or region]",
        "open": ["Good morning,",
                 "I request the data you hold on the data centers in [municipality, province or region]. They help to know "
                 "energy use and emissions with data that anyone can check.",
                 "For each data center I request:"],
        "ask": ["installed IT power;", "yearly electricity consumption;",
                "generators: power, fuel and running hours;", "water used in a year;",
                "floor area and opening date."],
        "close": ["[Only for a public body, otherwise remove this sentence:] This request is made under [the law on access to "
                  "environmental information in your country; in the EU, the national law implementing Directive 2003/4/EC].",
                  "If the data are already published, the web address is enough. If another body holds them, please tell me "
                  "which one. If some data cannot be given, please say which and why.",
                  "The annex has a sheet to fill in and explains how to publish the data so that everyone can use them.",
                  "Thank you,", "[signature]"],
        "sheet": "Annex: data sheet",
        "sheet_lead": "One sheet for each data center. An empty field means “not known”, never zero.",
        "head": ["Data", "Value", "Unit or format"],
        "rows": [["Name of the data center", ""], ["Operator", ""], ["Address and municipality", ""],
                 ["OpenStreetMap code", "if known, for example way/123456789"], ["Year of the data", "YYYY"],
                 ["Installed IT power", "kW"], ["Yearly electricity consumption", "kWh"],
                 ["PUE", "total energy divided by computer energy"], ["Water used in a year", "m³"],
                 ["Generators: thermal power", "MW"], ["Generators: fuel", "for example diesel"],
                 ["Generators: running hours", "hours in a year"], ["Floor area of the building", "m²"],
                 ["Opening date", "YYYY-MM-DD"], ["Source of the data", "document or web address"]],
        "publish": "How to publish the data",
        "steps": ["A single CSV file: one row for each data center, one column for each item of the sheet.",
                  "An open licence written next to the file, for example CC BY 4.0.",
                  "A web address that does not change, for example in the body's open data portal.",
                  "One update a year, keeping past years.",
                  "No personal data."],
    },
}

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
WIDTHS = (3400, 2900, 3338)     # in ventesimi di punto: insieme fanno la larghezza del testo su A4


def runs(text: str) -> str:
    """Testo con le parti fra parentesi quadre evidenziate: sono quelle da completare."""
    out = []
    for part in re.split(r"(\[[^\]]*\])", text):
        if part:
            props = '<w:rPr><w:highlight w:val="yellow"/></w:rPr>' if part.startswith("[") else ""
            out.append(f'<w:r>{props}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def par(text: str, style: str = "", extra: str = "") -> str:
    props = (f'<w:pStyle w:val="{style}"/>' if style else "") + extra
    return f"<w:p>{f'<w:pPr>{props}</w:pPr>' if props else ''}{runs(text)}</w:p>"


def item(text: str, num: int) -> str:
    return par(text, "ListParagraph", f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr>')


def table(head: list[str], rows: list[list[str]]) -> str:
    def cell(text: str, width: int, header: bool) -> str:
        shade = '<w:shd w:val="clear" w:color="auto" w:fill="E6EAED"/>' if header else ""
        content = par(text, "TableHead" if header else "TableText")
        return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}</w:tcPr>{content}</w:tc>'

    def row(cells: list[str], header: bool = False) -> str:
        props = "<w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if header else "") + "</w:trPr>"
        return f"<w:tr>{props}{''.join(cell(c, w, header) for c, w in zip(cells, WIDTHS, strict=True))}</w:tr>"

    borders = "".join(f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="8A9096"/>'
                      for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(WIDTHS)}" w:type="dxa"/><w:tblBorders>{borders}</w:tblBorders>'
            '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar>'
            f'</w:tblPr><w:tblGrid>{"".join(f"<w:gridCol w:w={chr(34)}{w}{chr(34)}/>" for w in WIDTHS)}</w:tblGrid>'
            + row(head, True) + "".join(row([name, "", unit]) for name, unit in rows) + "</w:tbl>")


def document(t: dict) -> str:
    body = [par(t["title"], "Title"), par(t["hint"], "Hint")]
    body += [par(x, "Address") for x in t["from"]] + [par("", "Address")] + [par(x, "Address") for x in t["to"]]
    body += [par(t["date"], extra='<w:spacing w:before="200"/>'), par(t["subject"], "Subject")]
    body += [par(x) for x in t["open"]] + [item(x, 1) for x in t["ask"]]
    body += [par(t["close"][0], extra='<w:spacing w:before="160"/>')] + [par(x) for x in t["close"][1:]]
    body += [par(t["sheet"], "Heading1", "<w:pageBreakBefore/>"), par(t["sheet_lead"]), table(t["head"], t["rows"])]
    body += [par(t["publish"], "Heading1")] + [item(x, 2) for x in t["steps"]]
    page = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
            'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
    return f"{HEAD}<w:document {W}><w:body>{''.join(body)}{page}</w:body></w:document>"


def styles(locale: str) -> str:
    def style(sid: str, name: str, ppr: str, rpr: str = "", default: bool = False) -> str:
        return (f'<w:style w:type="paragraph"{" w:default=" + chr(34) + "1" + chr(34) if default else ""} w:styleId="{sid}">'
                f'<w:name w:val="{name}"/>{"" if default else "<w:basedOn w:val=" + chr(34) + "Normal" + chr(34) + "/>"}<w:qFormat/>'
                f"<w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>")
    return (f'{HEAD}<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" '
            f'w:eastAsia="Arial"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="{locale}"/></w:rPr></w:rPrDefault></w:docDefaults>'
            + style("Normal", "Normal", '<w:spacing w:after="140" w:line="269" w:lineRule="auto"/>', default=True)
            + style("Title", "Title", '<w:spacing w:after="80"/>', '<w:b/><w:sz w:val="34"/><w:szCs w:val="34"/>')
            + style("Hint", "Hint", '<w:spacing w:after="280"/>', '<w:color w:val="4F5B66"/><w:sz w:val="20"/><w:szCs w:val="20"/>')
            + style("Address", "Address", '<w:spacing w:after="20"/>')
            + style("Subject", "Subject", '<w:spacing w:before="160" w:after="200"/>', "<w:b/>")
            + style("Heading1", "heading 1", '<w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="0"/>',
                    '<w:b/><w:sz w:val="26"/><w:szCs w:val="26"/>')
            + style("ListParagraph", "List Paragraph", '<w:spacing w:after="60"/>')
            + style("TableHead", "Table Head", '<w:spacing w:before="50" w:after="50" w:line="240" w:lineRule="auto"/>', "<w:b/>")
            + style("TableText", "Table Text", '<w:spacing w:before="50" w:after="50" w:line="240" w:lineRule="auto"/>')
            + "</w:styles>")


def numbering() -> str:
    def level(num: int, fmt: str, text: str) -> str:
        return (f'<w:abstractNum w:abstractNumId="{num}"><w:multiLevelType w:val="singleLevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/>'
                f'<w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/>'
                '<w:pPr><w:ind w:left="425" w:hanging="425"/></w:pPr></w:lvl></w:abstractNum>')
    return (f"{HEAD}<w:numbering {W}>" + level(1, "bullet", "•") + level(2, "decimal", "%1.")
            + "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="{n}"/></w:num>' for n in (1, 2)) + "</w:numbering>")


def parts(t: dict) -> dict[str, str]:
    word = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    rels = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
    return {
        "[Content_Types].xml": f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/word/document.xml" ContentType="{word}.document.main+xml"/>'
            f'<Override PartName="/word/styles.xml" ContentType="{word}.styles+xml"/>'
            f'<Override PartName="/word/numbering.xml" ContentType="{word}.numbering+xml"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": f'{HEAD}<Relationships {rels}><Relationship Id="rId1" Type="{rel}/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
            'Target="docProps/core.xml"/></Relationships>',
        "docProps/core.xml": f'{HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(t["title"])}</dc:title><dc:language>{t["locale"]}</dc:language>'
            "</cp:coreProperties>",
        "word/_rels/document.xml.rels": f'{HEAD}<Relationships {rels}><Relationship Id="rId1" Type="{rel}/styles" Target="styles.xml"/>'
            f'<Relationship Id="rId2" Type="{rel}/numbering" Target="numbering.xml"/></Relationships>',
        "word/document.xml": document(t),
        "word/styles.xml": styles(t["locale"]),
        "word/numbering.xml": numbering(),
    }


def write(lang: str, folder: Path) -> Path:
    t = TEXTS[lang]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / t["file"]
    with zipfile.ZipFile(path, "w") as z:
        for name, xml in parts(t).items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, xml)
    return path


if __name__ == "__main__":
    for lang in TEXTS:
        print(write(lang, OUT))
