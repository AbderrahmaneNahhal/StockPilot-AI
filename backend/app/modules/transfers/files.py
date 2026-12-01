"""Fichiers officiels : données textuelles, aucune formule exécutée."""

import csv
from io import BytesIO, StringIO
import json
from pathlib import PurePosixPath
from zipfile import ZipFile, BadZipFile

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from app.core.config import get_settings

PRODUCT_COLUMNS = {
    "SKU": "sku",
    "Nom": "name",
    "Description": "description",
    "Catégorie": "category",
    "Marque": "brand",
    "Pièces par boîte": "pieces_per_box",
    "Caractéristiques JSON": "characteristics",
    "Conditionnements JSON": "packagings",
    "Fournisseurs JSON": "suppliers",
    "Actif": "is_active",
    "Référence fournisseur provisoire": "supplier_reference",
}
CONTACT_COLUMNS = {
    "Code": "code",
    "Nom": "name",
    "Contact": "contact_name",
    "Téléphone": "phone",
    "WhatsApp": "whatsapp",
    "E-mail": "email",
    "Adresse": "address",
    "Ville": "city",
    "Classification": "classification",
    "Identifiant fiscal": "tax_identifier",
    "ICE": "ice",
    "Notes internes": "internal_notes",
    "Actif": "is_active",
}
CUSTOMER_COLUMNS = {
    **CONTACT_COLUMNS,
    "Type": "customer_type",
    "Modes de paiement JSON": "payment_methods",
    "Plafond de crédit": "credit_limit",
    "Délai de paiement": "payment_days",
    "Devise": "currency",
    "Accords commerciaux": "commercial_notes",
}
SUPPLIER_COLUMNS = {**CONTACT_COLUMNS, "Pays": "country"}
COLUMNS = {
    "initial_stock": {"SKU": "sku", "Code emplacement": "location", "Conditionnement": "packaging", "Quantité": "quantity", "État": "state", "Motif": "reason"},
    "products": PRODUCT_COLUMNS,
    "customers": CUSTOMER_COLUMNS,
    "suppliers": SUPPLIER_COLUMNS,
}
REQUIRED = {
    "initial_stock": {"sku", "location", "packaging", "quantity", "state", "reason"},
    "products": {"sku", "name", "category", "packagings"},
    "customers": {"code", "name"},
    "suppliers": {"code", "name"},
}


def read_file(filename, raw, kind):
    settings = get_settings()
    if not raw or len(raw) > settings.import_max_bytes:
        raise HTTPException(413, "Fichier vide ou trop volumineux.")
    suffix = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    headers, values = [], []
    try:
        if suffix == ".csv":
            if raw.startswith(b"PK") or b"\0" in raw:
                raise ValueError("Contenu CSV non textuel.")
            content = raw.decode("utf-8-sig")
            try:
                dialect = csv.Sniffer().sniff(content.splitlines()[0], delimiters=",;")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(
                StringIO(content),
                delimiter=dialect.delimiter,
                quotechar='"',
                doublequote=True,
                strict=True,
            )
            headers = next(reader)
            for row in reader:
                if len(values) >= settings.import_max_rows:
                    raise ValueError("Nombre maximal de lignes dépassé.")
                if any(row):
                    if len(row) != len(headers):
                        raise ValueError("Le nombre de cellules ne correspond pas aux colonnes.")
                    values.append(row)
        elif suffix == ".xlsx":
            with ZipFile(BytesIO(raw)) as archive:
                entries = archive.infolist()
                if (
                    len(entries) > 2000
                    or sum(item.file_size for item in entries) > 64 * 1024 * 1024
                ):
                    raise ValueError("Archive Excel trop volumineuse après décompression.")
                if any(
                    item.file_size > 32 * 1024 * 1024
                    or item.file_size / max(1, item.compress_size) > 1000
                    for item in entries
                ):
                    raise ValueError("Compression Excel anormale.")
                names = archive.namelist()
                if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                    raise ValueError("Classeur Excel invalide.")
                if any(
                    "vba" in name.lower()
                    or "externallinks/" in name.lower()
                    or ".." in PurePosixPath(name).parts
                    or name.startswith("/")
                    for name in names
                ):
                    raise ValueError("Macros, liens externes ou chemins inattendus interdits.")
            workbook = load_workbook(
                BytesIO(raw), read_only=True, data_only=False, keep_links=False
            )
            try:
                if (
                    set(workbook.sheetnames) - {"Données", "Instructions"}
                    or "Données" not in workbook.sheetnames
                ):
                    raise ValueError(
                        "Utilisez les feuilles du modèle officiel : Instructions et Données."
                    )
                for sheet in workbook:
                    if sheet.max_row > settings.import_max_rows + 1 or sheet.max_column > 40:
                        raise ValueError("Dimensions de feuille excessives.")
                    for index, cells in enumerate(sheet.iter_rows(), 1):
                        if any(cell.data_type == "f" for cell in cells):
                            raise ValueError(
                                "Formules Excel interdites ; collez les valeurs uniquement."
                            )
                        row = [cell.value for cell in cells]
                        if sheet.title != "Données":
                            continue
                        if index == 1:
                            headers = row
                        elif any(value is not None for value in row):
                            for column, value in zip(headers, row):
                                if (
                                    column
                                    in {
                                        "SKU",
                                        "Code emplacement",
                                        "Conditionnement",
                                        "Code",
                                        "Téléphone",
                                        "WhatsApp",
                                        "ICE",
                                        "Identifiant fiscal",
                                        "Référence fournisseur provisoire",
                                    }
                                    and value is not None
                                    and not isinstance(value, str)
                                ):
                                    raise ValueError(
                                        "Les identifiants doivent être des cellules Texte, pour préserver les zéros."
                                    )
                            values.append(["" if value is None else str(value) for value in row])
            finally:
                workbook.close()
        else:
            raise ValueError("Formats autorisés : CSV UTF-8 et Excel .xlsx uniquement.")
        headers = [str(value or "").strip() for value in headers]
        mapping = COLUMNS[kind]
        if len(set(headers)) != len(headers) or any(header not in mapping for header in headers):
            raise ValueError("Colonne inconnue ou en double. Utilisez le modèle officiel.")
        if not REQUIRED[kind].issubset({mapping[h] for h in headers}):
            raise ValueError(
                "Colonnes obligatoires manquantes : "
                + ", ".join(key for key in mapping if mapping[key] in REQUIRED[kind])
            )
        if not values:
            raise ValueError("Aucune ligne de données.")
        rows = []
        for index, row in enumerate(values, 2):
            if any(len(value) > 16000 for value in row):
                raise ValueError("Cellule trop longue (16 000 caractères maximum).")
            rows.append(
                {"row": index, "data": {mapping[h]: value for h, value in zip(headers, row)}}
            )
        return rows
    except HTTPException:
        raise
    except (
        ValueError,
        UnicodeError,
        csv.Error,
        BadZipFile,
        KeyError,
        StopIteration,
        OSError,
        TypeError,
    ):
        import sys

        error = sys.exc_info()[1]
        message = (
            str(error)
            if type(error) is ValueError
            else "Fichier illisible ou corrompu. Utilisez le modèle officiel UTF-8/.xlsx."
        )
        raise HTTPException(422, message) from None
    except Exception:
        raise HTTPException(422, "Classeur corrompu ou XML interdit.") from None


def csv_safe(value):
    value = str(value if value is not None else "")
    # Excel peut interpréter une formule après espaces/contrôles initiaux.
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def write_file(columns, rows, file_format, *, instructions=True):
    if file_format == "csv":
        output = StringIO(newline="")
        writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow(columns)
        writer.writerows([[csv_safe(value) for value in row] for row in rows])
        return b"\xef\xbb\xbf" + output.getvalue().encode("utf-8")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Données"
    sheet.append(list(columns))
    for row in rows:
        sheet.append(list(row))
    for cells in sheet:
        for cell in cells:
            if isinstance(cell.value, str):
                cell.data_type = "s"
                cell.number_format = "@"
                cell.quotePrefix = True
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="173F35")
        cell.font = Font(color="FFFFFF", bold=True)
    for index, column in enumerate(sheet.columns, 1):
        sheet.column_dimensions[column[0].column_letter].width = 38 if index <= 3 else 26
    sheet.row_dimensions[1].height = 32
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    if instructions:
        guide = workbook.create_sheet("Instructions", 0)
        for line in [
            "StockPilot AI — format officiel d’échange",
            "Une ligne par enregistrement. Ne changez pas les en-têtes.",
            "Identifiants et codes-barres au format Texte. Aucune formule ni macro.",
            "Catalogue/partenaires : voir docs/IMPORT_EXPORT.md pour les colonnes structurées.",
            "Stock initial : SKU, code emplacement, nom exact ou UUID du conditionnement, quantité, état et motif. Aucun JSON.",
            "Stock initial : états SALEABLE, DAMAGED ou QUARANTINE ; quantité positive, un couple déjà mouvementé est refusé.",
            "Les catégories et marques inconnues demandent un rapprochement ou une création explicitement confirmée.",
            "L’import crée un aperçu privé ; aucune écriture métier avant confirmation.",
            "CSV UTF-8 avec virgule ou point-virgule ; Excel recommandé pour préserver les zéros.",
            "Les exports CSV sécurisés ne sont pas destinés à la réimportation automatique ; XLSX conserve les valeurs textuelles.",
        ]:
            guide.append([line])
        guide.column_dimensions["A"].width = 110
        for row in guide:
            row[0].alignment = Alignment(wrap_text=True, vertical="top")
            guide.row_dimensions[row[0].row].height = 32
        guide["A1"].font = Font(bold=True, color="173F35", size=14)
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def template_rows(kind, count=1):
    if kind == "initial_stock":
        return [["DEMO-STOCK-001", "DEP-FICTIF-1", "Boîte", "100", "SALEABLE", "Comptage initial fictif, à remplacer"]]
    result = []
    for index in range(1, count + 1):
        if kind == "products":
            data = {
                "sku": f"IMP-FICTIF-{index:05d}",
                "name": f"[FICTIF] Stylo de démonstration {index}",
                "description": "Exemple fictif, sans stock ni transaction",
                "category": "Démo · Écriture",
                "brand": "",
                "pieces_per_box": 50,
                "characteristics": json.dumps({"Couleur": "Bleu"}, ensure_ascii=False),
                "packagings": json.dumps(
                    [
                        {
                            "name": "Boîte",
                            "unit": "BOX",
                            "factor": "1",
                            "is_reference": True,
                            "manufacturer_barcodes": [],
                        },
                        {
                            "name": "Carton",
                            "unit": "CARTON",
                            "factor": "20",
                            "is_reference": False,
                            "manufacturer_barcodes": [],
                        },
                    ],
                    ensure_ascii=False,
                ),
                "suppliers": "[]",
                "is_active": "true",
            }
        else:
            data = {
                "code": f"{'CLI' if kind=='customers' else 'FOU'}-FICTIF-{index:03d}",
                "name": f"[FICTIF] {'Papeterie' if kind=='customers' else 'Fournisseur'} {index}",
                "city": ["Casablanca", "Rabat", "Fès"][index % 3],
                "is_active": "true",
            }
        result.append([data.get(key, "") for key in COLUMNS[kind].values()])
    return result
