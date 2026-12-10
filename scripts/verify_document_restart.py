"""Interrupt active OCR and verify recovery in the dedicated Docker demo."""

import hashlib
import io
import json
import os
import subprocess
from time import monotonic, sleep

import httpx
import pypdfium2 as pdfium

from prepare_document_demo import ROOT, WORK

COMPOSE = [
    "docker", "compose", "--env-file", "ai_lab/configs/documents-demo.env",
    "-p", "stockpilot-documents-demo", "-f", "docker-compose.yml",
    "-f", "ai_lab/configs/documents-demo.compose.yml", "--profile", "documents",
]


def compose(*options, timeout_seconds=None):
    env = os.environ.copy()
    env.pop("DOCUMENT_TIMEOUT_SECONDS", None)
    if timeout_seconds is not None:
        env["DOCUMENT_TIMEOUT_SECONDS"] = str(timeout_seconds)
    subprocess.run([*COMPOSE, *options], cwd=ROOT, env=env, timeout=65, check=True)


def pdf_for_restart():
    scan = ROOT / "ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-scan.pdf"
    output = io.BytesIO()
    with pdfium.PdfDocument(scan) as source, pdfium.PdfDocument.new() as target:
        target.import_pages(source, [0] * 12)
        target.save(output)
    return output.getvalue()


def wait_for(client, route, accept, limit):
    deadline = monotonic() + limit
    while monotonic() < deadline:
        state = client.get(route).raise_for_status().json()
        if accept(state):
            return state
        sleep(0.15)
    raise RuntimeError("État attendu absent de la file documentaire.")


def main():
    config = json.loads((WORK / "playwright.local.json").read_text(encoding="utf-8"))
    base = "http://127.0.0.1:58081/api/v1"
    pdf = pdf_for_restart()
    try:
        compose("up", "-d", "--wait", "document-worker", timeout_seconds=24)
        with httpx.Client(base_url=base, timeout=15, headers={"Origin": "http://127.0.0.1:55181"}) as client:
            login = client.post("/auth/login", json=config["accounts"]["ADMIN"]).raise_for_status().json()
            client.headers["Authorization"] = "Bearer " + login["access_token"]
            commerce_before = client.get("/products?page_size=1").raise_for_status().json()["total"]
            upload = client.post("/documents", files={"file": ("fictif-reprise-12-pages.pdf", pdf, "application/pdf")})
            if upload.status_code != 202:
                raise RuntimeError(f"Import de reprise refusé avec le statut {upload.status_code}.")
            route = "/documents/" + upload.json()["id"]
            active = wait_for(client, route, lambda doc: doc["status"] == "PROCESSING", 10)
            began = monotonic()
            compose("kill", "-s", "SIGKILL", "document-worker", timeout_seconds=24)
            interrupted = client.get(route).raise_for_status().json()
            assert interrupted["status"] == "PROCESSING" and interrupted["attempts"][0]["status"] == "RUNNING"
            assert client.get(route + "/pages/1").status_code == 404
            assert client.get("/ready").status_code == 200
            compose("up", "-d", "--wait", "document-worker", timeout_seconds=24)
            recovered = wait_for(client, route, lambda doc: doc["status"] in {"REVIEW", "FAILED"}, 70)
            assert recovered["status"] == "REVIEW" and recovered["pages_done"] == 12
            assert [attempt["status"] for attempt in recovered["attempts"]] == ["SUCCEEDED", "INTERRUPTED"]
            assert all(page["engine"] == "tesseract" for page in recovered["extraction"]["pages"])
            # The original and the published raster pages remain accessible through a fresh HTTP connection.
            with httpx.Client(base_url=base, timeout=15, headers={"Authorization": client.headers["Authorization"]}) as fresh:
                original = fresh.get(route + "/original").raise_for_status()
                page = fresh.get(route + "/pages/12").raise_for_status()
                assert hashlib.sha256(original.content).digest() == hashlib.sha256(pdf).digest()
                assert page.content.startswith(b"\x89PNG")
                assert fresh.get("/products?page_size=1").raise_for_status().json()["total"] == commerce_before
            report = {"pages_at_interrupt": active["pages_done"], "pages_after_restart": recovered["pages_done"],
                      "attempts": [attempt["status"] for attempt in reversed(recovered["attempts"])],
                      "elapsed_seconds": round(monotonic() - began, 3), "original_identical": True,
                      "api_ready_during_interruption": True, "catalog_count_stable": True}
            (WORK / "restart-verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(report))
    finally:
        compose("up", "-d", "--wait", "document-worker")


if __name__ == "__main__":
    main()
