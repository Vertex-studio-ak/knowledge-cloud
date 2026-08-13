"""Headless UI test: drives the real dashboard against the real backend.

Verifies the frontend is a genuine API consumer — every assertion below depends
on server round-trips (registration, section creation, upload+processing status,
key creation, analytics rendering).
"""
import sys
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8080"
EMAIL = f"ui{int(time.time())}@test.io"
PASSWORD = "uitest12345"

results = []
console_errors = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("  PASS " if ok else "  FAIL ") + name + (f" — {detail}" if detail else ""))


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"PAGEERROR: {e}"))

        # --- boot & auth screen ------------------------------------------
        page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_selector(".auth-wrap", timeout=15000)
        check("auth screen renders", page.locator("h2").first.inner_text() in ("Вход", "Регистрация"))
        check("hero explains Instructions/Memory",
              "Instructions" in page.content() and "Memory" in page.content())

        # --- register ----------------------------------------------------
        page.click("text=Зарегистрироваться")
        page.fill('input[type=email]', EMAIL)
        page.fill('input[type=password]', PASSWORD)
        page.click('button[type=submit]')
        page.wait_for_selector(".shell", timeout=20000)
        check("registration logs into dashboard", page.locator(".brand-name").count() == 1)
        check("overview stats render", page.locator(".stat").count() >= 4)

        # --- create instruction section ---------------------------------
        page.click("nav button:has-text('Разделы')")
        page.wait_for_selector(".page-head h1", timeout=10000)
        page.click("button:has-text('+ Новый раздел')")
        page.wait_for_selector(".modal", timeout=8000)
        page.fill(".modal input", "Правила агента")
        page.click(".type-opt:has-text('Instructions')")
        page.click(".modal button[type=submit]")
        page.wait_for_selector(".sec-card", timeout=12000)
        check("instruction section created", page.locator(".sec-card").count() == 1)
        check("type badge shows Instructions", "Instructions" in page.locator(".sec-card").first.inner_text())

        # --- create memory section --------------------------------------
        page.click("button:has-text('+ Новый раздел')")
        page.wait_for_selector(".modal", timeout=8000)
        page.fill(".modal input", "База знаний")
        page.click(".type-opt:has-text('Memory')")
        page.click(".modal button[type=submit]")
        page.wait_for_function("document.querySelectorAll('.sec-card').length === 2", timeout=12000)
        check("memory section created", page.locator(".sec-card").count() == 2)

        # --- duplicate name rejected (server-side error surfaced in UI) --
        page.click("button:has-text('+ Новый раздел')")
        page.wait_for_selector(".modal", timeout=8000)
        page.fill(".modal input", "База знаний")
        page.click(".modal button[type=submit]")
        page.wait_for_selector(".modal .alert-error", timeout=10000)
        dup_txt = page.locator(".modal .alert-error").inner_text()
        check("duplicate name error shown from API (translated)",
              "уже существует" in dup_txt, dup_txt[:60])
        check("modal error not duplicated on page",
              page.locator(".alert-error").count() == 1)
        page.click(".modal button:has-text('Отмена')")

        # --- open memory section, add a note ----------------------------
        page.click(".sec-card:has-text('База знаний')")
        page.wait_for_selector(".dropzone", timeout=10000)
        check("dropzone present for upload", page.locator(".dropzone").count() == 1)
        page.click("button:has-text('+ Запись')")
        page.wait_for_selector(".modal", timeout=8000)
        page.fill(".modal input", "Условия возврата")
        page.fill(".modal textarea",
                  "Возврат средств осуществляется в течение 14 дней после обращения.\n\n"
                  "Гарантия на технику составляет 24 месяца с даты покупки.\n\n"
                  "Доставка по Москве бесплатна при заказе свыше 5000 рублей.")
        page.click(".modal button[type=submit]")
        page.wait_for_selector(".file-row", timeout=12000)
        check("note appears as a file row", page.locator(".file-row").count() == 1)

        # --- wait for worker to finish (live status polling) ------------
        ready = False
        for _ in range(30):
            txt = page.locator(".file-row").first.inner_text()
            if "готово" in txt:
                ready = True
                break
            time.sleep(1)
        check("processing status reaches 'готово' via polling", ready,
              page.locator(".file-row").first.inner_text().replace("\n", " ")[:70])
        check("chunk count displayed", "фрагм" in page.locator(".file-row").first.inner_text())

        # --- upload a real file via the hidden input --------------------
        with open("/tmp/ui_upload.md", "w") as fh:
            fh.write("# FAQ\n\nТехподдержка работает с 9:00 до 21:00 по московскому времени.\n\n"
                     "Корпоративная скидка составляет 15 процентов при заказе от 100 единиц.\n")
        page.set_input_files(".dropzone input[type=file]", "/tmp/ui_upload.md")
        page.wait_for_function("document.querySelectorAll('.file-row').length === 2", timeout=15000)
        check("file upload adds row", page.locator(".file-row").count() == 2)

        both_ready = False
        for _ in range(30):
            rows = page.locator(".file-row").all_inner_texts()
            if sum("готово" in r for r in rows) == 2:
                both_ready = True
                break
            time.sleep(1)
        check("uploaded file processed to ready", both_ready)

        # --- developer page: create key + docs -------------------------
        page.click("nav button:has-text('Для разработчиков')")
        page.wait_for_selector(".page-head h1", timeout=10000)
        page.click("button:has-text('+ Создать ключ')")
        page.wait_for_selector(".modal", timeout=8000)
        page.fill(".modal input", "UI test key")
        page.click(".modal button[type=submit]")
        page.wait_for_selector(".key-reveal", timeout=12000)
        revealed = page.locator(".key-box code").inner_text()
        check("plaintext key revealed once", revealed.startswith("kc_live_"), revealed[:24] + "...")
        check("key listed in table", page.locator("table.tbl tbody tr").count() >= 1)

        # quickstart code samples
        check("curl sample present", "curl" in page.content())
        page.click(".tabs button:has-text('MCP')")
        page.wait_for_timeout(400)
        check("MCP config shown", "mcpServers" in page.content())
        page.click(".tabs button:has-text('Tool schemas')")
        page.wait_for_selector(".code", timeout=12000)
        content = page.content()
        check("openai/anthropic/google schemas rendered",
              "search_knowledge_memory" in content and "function_declarations" in content)

        # --- playground exercises the real agent API -------------------
        page.click(".tabs button:has-text('Песочница')")
        page.wait_for_timeout(400)
        inputs = page.locator(".tabs ~ div input")
        page.fill("input[placeholder='kc_live_…']", revealed)
        page.fill("input[placeholder*='какие условия']", "сколько дней на возврат денег")
        page.click("button:has-text('Выполнить запрос')")
        page.wait_for_selector(".result-item", timeout=25000)
        first = page.locator(".result-item .txt").first.inner_text()
        check("playground returns semantic hit via real API", "Возврат" in first, first[:52])

        # --- analytics --------------------------------------------------
        page.click("nav button:has-text('Аналитика')")
        page.wait_for_selector(".page-head h1", timeout=12000)
        page.wait_for_timeout(1200)
        check("analytics stats render", page.locator(".stat").count() >= 4)
        check("storage breakdown by section", page.locator(".hbar-row").count() >= 1)
        body = page.inner_text("body")
        check("request history table populated", "/memory/search" in body)
        # redaction toggle
        page.check("input[type=checkbox]")
        page.wait_for_timeout(1500)
        check("redaction hides query text", "скрыто" in page.inner_text("body"))

        # --- quota indicator in sidebar --------------------------------
        check("sidebar shows quota usage", page.locator(".quota-mini").count() == 1)

        # --- logout / session ------------------------------------------
        page.click("button[title='Выйти']")
        page.wait_for_selector(".auth-wrap", timeout=12000)
        check("logout returns to auth screen", page.locator(".auth-wrap").count() == 1)

        # The first /api/auth/me returns 401 by design (no session yet) and the
        # duplicate-name test deliberately provokes a 409. Neither is a defect.
        real_errors = [e for e in console_errors
                       if "favicon" not in e.lower() and "fonts.googleapis" not in e.lower()
                       and "404" not in e and "401" not in e and "409" not in e]
        check("no console/page errors", len(real_errors) == 0, "; ".join(real_errors[:3]))

        page.screenshot(path="/tmp/ui_auth.png")
        browser.close()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{'='*54}\nUI TESTS: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
