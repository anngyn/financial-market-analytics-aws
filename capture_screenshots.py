"""
capture_screenshots.py
Automated screenshot capture of Streamlit dashboard using Playwright.
"""

import time
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8501"
OUTPUT_DIR = "docs/screenshots"

pages = [
    ("market_overview", "📊 Market Overview"),
    ("stock_detail", "🔍 Stock Detail"),
    ("portfolio_analysis", "💼 Portfolio Analysis"),
    ("data_quality", "🛡️ Data Quality"),
]

def capture_dashboard_screenshots():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        # Navigate to dashboard
        page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
        time.sleep(3)  # Let Streamlit fully render

        for filename, nav_label in pages:
            print(f"Capturing: {filename}")

            # Click navigation radio button (select from sidebar radio)
            page.get_by_test_id("stRadio").get_by_text(nav_label, exact=True).click()
            time.sleep(3)  # Wait for page transition

            # Scroll to load all charts
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(1)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(1)

            # Take screenshot
            page.screenshot(path=f"{OUTPUT_DIR}/{filename}.png", full_page=True)
            print(f"  Saved {OUTPUT_DIR}/{filename}.png")

        browser.close()
        print("\nAll screenshots captured successfully!")

if __name__ == "__main__":
    capture_dashboard_screenshots()
