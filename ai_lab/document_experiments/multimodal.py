import re
from html.parser import HTMLParser
from time import perf_counter

from app.modules.documents.engines import token_groups, token_text
from app.modules.documents.extract import LINE_LABELS, key, labeled_values, table_header, type_on_row
from app.modules.documents.schemas import HeaderValues, LineValues

from ai_lab.document_experiments.contracts import LabPageInfo
from ai_lab.document_experiments.structured import QWEN_PROMPT, ReadPage, candidate_field, empty_group, merge_header, parse_response

OTSL = re.compile(r"<(?:fcel|ecel|lcel|ucel|xcel|nl)>")


class HTMLTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in {"td", "th"} and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join(self.cell).strip())
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row, self.cell = None, None


def table_rows(text: str):
    if "<tr" in text.lower():
        table = HTMLTable()
        table.feed(text)
        return table.rows[:40]
    if OTSL.search(text):
        rows = []
        for line in text.split("<nl>")[:40]:
            tags = list(OTSL.finditer(line))
            cells = [line[tag.end():tags[i + 1].start() if i + 1 < len(tags) else len(line)].strip()
                     if tag[0] == "<fcel>" else "" for i, tag in enumerate(tags)]
            if cells:
                rows.append(cells)
        return rows
    result = []
    for line in text.splitlines()[:40]:
        if line.count("|") >= 2 and not re.fullmatch(r"[\s|:-]+", line):
            result.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return result


def table_fields(rows):
    column_keys = []
    for row in rows:
        detected = [next((name for name, labels in LINE_LABELS.items() if key(cell) in labels), None) for cell in row]
        known = set(detected) - {None}
        if len(known) >= 3 and known & {"reference", "description"} and known & {"quantity", "packaging"}:
            column_keys = detected
            continue
        if not column_keys or len(row) != len(column_keys) or not any(re.search(r"\d", cell) for cell in row):
            continue
        values = empty_group(LineValues.model_fields)
        for column, cell in zip(column_keys, row, strict=True):
            if column and cell:
                values[column] = candidate_field(column, cell)
        if values["reference"].value or values["description"].value:
            yield values


def table_crop(page):
    rows = page.rows()
    header = next((i for i, row in enumerate(rows) if table_header(token_groups(row))), None)
    if header is None:
        # Without a detected region the model may attempt a whole-page table.
        return page.image, False
    top = max(0., min(token.box[1] for token in rows[header]) - .024)
    last = rows[-1]
    for index, row in enumerate(rows[header + 1:], header + 1):
        if any(name in {"total_excl_tax", "tax", "total_incl_tax"}
               for name, _ in labeled_values(token_text(row), token_groups(row))):
            last = rows[index - 1]
            break
    bottom = min(1., max(token.box[3] for token in last) + .019)
    return page.image.crop((0, int(top * page.image.height), page.image.width, int(bottom * page.image.height))), True


def paddle_page(server, page, *, table_only=False):
    if table_only:
        raw, finish, usage = None, None, {}
    else:
        raw, finish, usage = server.predict(page.image, "OCR:", max_tokens=880)
    crop, _ = table_crop(page)
    table, table_finish, table_usage = server.predict(crop, "Table Recognition:", max_tokens=995)
    if finish == "length" or table_finish == "length":
        return None, raw, {"finish": [finish, table_finish], "table": table, "usage": [usage, table_usage]}
    header = empty_group(HeaderValues.model_fields)
    for text in (raw or "").splitlines():
        item = {}
        kind = type_on_row(text)
        if kind:
            item["document_type"] = candidate_field("document_type", kind)
        for name, value in labeled_values(text, []):
            item[name] = candidate_field(name, value)
        merge_header(header, item)
    lines = list(table_fields(table_rows(table)))
    return (header, lines), raw, {"finish": [finish, table_finish], "table": table, "usage": [usage, table_usage]}


def qwen_page(server, page):
    raw, finish, usage = server.predict(page.image, QWEN_PROMPT, schema=ReadPage.model_json_schema(), max_tokens=1500)
    trace = {"finish": finish, "output": raw, "usage": usage}
    try:
        if finish == "length":
            return None, None, trace
        reply = parse_response(raw)
    except ValueError:
        return None, None, trace
    header = {name: candidate_field(name, value) for name, value in reply.header.model_dump().items()}
    lines = [{name: candidate_field(name, value) for name, value in row.model_dump().items()} for row in reply.lines]
    return (header, lines), None, trace


def multimodal_page(server, page, *, table_only=False):
    started = perf_counter()
    result, transcript, trace = paddle_page(server, page, table_only=table_only) if server.model == "paddle-vl" else qwen_page(server, page)
    info = LabPageInfo(page=page.page, engine=server.model, width=page.image.width, height=page.image.height,
                       seconds=perf_counter() - started)
    return result, transcript, trace, info
