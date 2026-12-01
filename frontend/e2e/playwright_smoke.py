"""
Playwright UI Smoke Test for ParakhMaan Legal Metrology (SIH26034):
  login -> new inspection -> upload image -> process -> view result -> download PDF.
Usage:
  python playwright_smoke.py [--base-url http://localhost:3001] [--image ../../dataset_images/IMG_5434.jpg]
"""
import argparse
import os
import re
import tempfile
from playwright.sync_api import sync_playwright


def run_smoke(base_url: str, image_path: str) -> None:
    base_url = base_url.rstrip("/")
    abs_img = os.path.abspath(image_path)
    assert os.path.exists(abs_img), f"Test image not found: {abs_img}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        # 1. Login
        page.goto(f"{base_url}/login", wait_until="networkidle")
        page.get_by_role("button", name="Inspector", exact=True).click()
        page.get_by_role("button", name="Sign In", exact=False).click()
        page.wait_for_url("**/dashboard", timeout=20000)

        # 2. New inspection + pack dimensions + upload image + process
        page.goto(f"{base_url}/inspections/new", wait_until="networkidle")
        page.get_by_placeholder("e.g. Crunchy Potato Wafers / Whole Wheat Atta").fill("Playwright Smoke Pack")
        page.get_by_placeholder("e.g. 200").fill("120")
        page.get_by_placeholder("e.g. 140").fill("120")

        file_input = page.locator("input[type='file']")
        file_input.set_input_files(abs_img)
        page.get_by_text("FRONT surface attached successfully").wait_for(timeout=10000)

        page.get_by_role("button", name="Run Statutory Compliance Analysis").click()
        page.wait_for_url(re.compile(r".*/inspections/(?!new$)[^/]+$"), timeout=120000)
        assert "/inspections/new" not in page.url, f"Expected redirect to inspection detail, got {page.url}"

        # 3. View result
        page.get_by_text("Extracted Legal Declarations").wait_for(timeout=20000)
        page.get_by_text("Compliance", exact=False).first.wait_for(timeout=20000)

        # 4. Download PDF
        with tempfile.TemporaryDirectory() as tmpdir:
            with page.expect_download(timeout=30000) as dl_info:
                page.get_by_role("link", name="PDF", exact=True).click()
            dl = dl_info.value
            pdf_out = os.path.join(tmpdir, dl.suggested_filename or "report.pdf")
            dl.save_as(pdf_out)
            size = os.path.getsize(pdf_out)
            with open(pdf_out, "rb") as f:
                hdr = f.read(5)
            assert hdr == b"%PDF-" and size > 1000, f"Invalid PDF download: header={hdr!r}, size={size}"
            print(f"PLAYWRIGHT_SMOKE_PASS url={page.url} pdf={os.path.basename(pdf_out)} bytes={size}")

        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("FRONTEND_URL", "http://localhost:3001"))
    default_img = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "dataset_images", "IMG_5434.jpg")
    parser.add_argument("--image", default=default_img)
    args = parser.parse_args()
    run_smoke(args.base_url, args.image)
