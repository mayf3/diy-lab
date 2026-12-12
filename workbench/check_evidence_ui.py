"""可选的作者端回归。用本机 Chrome 渲染实际页面和合成快照，所有请求在内存中响应。"""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).parent / "web"
ORIGIN = "http://localhost"
SOURCE = {"source": "demo/guide.json", "sha256": "a" * 64}
DOC = {"id": "guide", "name": "资料原文", "path": SOURCE["source"]}


def check(page, width):
    page.set_viewport_size({"width": width, "height": 860})
    view = {
        "projects": [{"id": name, "title": name, "sources": {"guide": SOURCE},
                      "release": {"tuple": {"fw": name}, "tuple_complete": 1}}
                     for name in ("one", "two")],
        "verify": {"one": {"entries": [], "summary": {}}},
        "documents": [DOC, dict(DOC, id="other", path="other/guide.json")],
    }

    view["projects"][1]["product_records"] = {
        "voice": {"evidence": "TESTED", "stale": False},
        "ai_voice": dict(SOURCE, evidence="RUNTIME", stale=True),
        "eda_lease": {"value": {"state": "unknown"}},
    }

    def route(request):
        url = urlsplit(request.request.url)
        if url.netloc == "localhost" and url.path == "/api/workbench":
            request.fulfill(json=view)
        elif url.netloc == "localhost" and url.path in ("/app.js", "/styles.css", "/project.html", "/verify.html"):
            request.fulfill(path=WEB / url.path[1:])
        else:
            request.abort()

    page.route("**/*", route)
    page.goto(ORIGIN + "/project.html?id=two")
    expect(page.locator(".edition dd")).to_have_text(["未登记", "未登记", "two", "未登记"])
    expect(page.locator(".row-side")).to_have_text(["已过期", "缺少版本依据", "未知"])
    summary = page.locator(".edition summary")
    summary.press("Enter")
    page.keyboard.press("Tab")
    link = page.locator(".edition a")
    expect(link).to_be_focused()
    expect(link).to_have_attribute("href", "./documents/guide?sha256=" + SOURCE["sha256"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator('#root a[href*="verify.html"]').click()
    expect(page.locator("h1")).to_have_text("two")
    expect(page.locator(".notice")).to_contain_text("暂无追溯")
    page.reload()
    expect(page.locator("h1")).to_have_text("two")
    page.locator('.project-links a[href="#one"]').press("Enter")
    expect(page.locator("h1")).to_have_text("one")
    expect(page.locator('.project-links a[href="#one"]')).to_be_focused()
    expect(page.locator(".edition dd").nth(2)).to_have_text("one")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(ORIGIN + "/verify.html#unknown")
    expect(page.locator(".notice")).to_contain_text("未找到")
    expect(page.locator(".edition")).to_have_count(0)
    view["documents"].append(dict(DOC, id="duplicate"))
    page.goto(ORIGIN + "/project.html?id=one")
    expect(page.locator(".edition")).to_contain_text("对应多份资料")
    expect(link).to_have_count(0)
    print(f"{width}px OK")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for size in (1280, 390):
            check(browser.new_page(), size)
        browser.close()
