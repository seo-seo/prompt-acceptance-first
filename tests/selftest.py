#!/usr/bin/env python3
"""tests/selftest.py —— 断言引擎 + 无 Key 生成器回归（仓库内自测，36 项）。

跑法：
    python3 tests/selftest.py

被测对象：仓库根目录 `demo/index.html`（零依赖单文件，可双击打开，也可由本地静态服务器加载）。
退出码 0 = 全过；非 0 = 存在失败项。

依赖：Playwright for Python + Chromium（本机路径 `/usr/local/bin/chromium`，
可用环境变量 `CHROMIUM` 覆盖）。仓库本身不捆绑任何构建产物，测试只读取 `demo/`。
"""
from __future__ import annotations

import functools
import http.server
import os
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGE = REPO_ROOT / "demo" / "index.html"
CHROMIUM = os.environ.get("CHROMIUM", "/usr/local/bin/chromium")

PASS, FAILS = 0, []


def check(name: str, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print(f"[PASS] {name}")
    else:
        FAILS.append((name, extra))
        print(f"[FAIL] {name} {extra}")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    if not PAGE.is_file():
        print(f"缺 {PAGE}")
        return 2

    srv = socketserver.TCPServer(("127.0.0.1", 0),
                                 functools.partial(Quiet, directory=str(REPO_ROOT)))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/demo/"

    with sync_playwright() as p:
        launch_kwargs = {}
        if Path(CHROMIUM).is_file():
            launch_kwargs["executable_path"] = CHROMIUM
        br = p.chromium.launch(**launch_kwargs)
        ctx = br.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(url, wait_until="networkidle")

        # ---------- 1. 六分类识别 ----------
        cats = pg.evaluate("""() => {
          const g = window.__studioGen;
          const cases = {
            writing: '帮我写一封邮件文案', code: '写个 python 函数修 bug',
            data: '清洗这份 CSV 数据做报表', support: '客户投诉回复话术',
            research: '调研一下文献综述', generic: '帮我弄个东西'
          };
          return Object.fromEntries(Object.entries(cases).map(([k,v]) =>
            [k, g.detectCategory(v).key]));
        }""")
        for k in ("writing", "code", "data", "support", "research", "generic"):
            check(f"分类识别/{k}", cats.get(k) == k, str(cats))

        # 六类各自生成时都应落到对应模板且产出条目（含人工核对项）
        gen_each = pg.evaluate("""() => {
          const g = window.__studioGen;
          const cases = {
            writing: '写邮件文案', code: '写函数修 bug', data: '清洗数据做报表',
            support: '客户投诉回复', research: '调研文献', generic: '随便弄一下'
          };
          return Object.fromEntries(Object.entries(cases).map(([k, v]) => {
            const r = g.generateAssertions(v);
            return [k, { cat: r.category.key, n: r.assertions.length,
                         manual: r.assertions.filter(a => a.type === 'manual').length }];
          }));
        }""")
        for k in ("writing", "code", "data", "support", "research", "generic"):
            row = gen_each.get(k, {})
            check(f"生成模板/{k}", row.get("cat") == k and row.get("n", 0) >= 3
                  and row.get("manual", 0) >= 1, str(row))

        # ---------- 2. 显式约束抽取 ----------
        ext = pg.evaluate("""() => window.__studioGen.extractConstraints(
          '300 字以内，输出 JSON，必须出现「结论」，禁止使用「成语」和「口号」')""")
        params = {(a["type"], a["param"]) for a in ext}
        check("抽取/长度上限", ("length", "-300") in params, str(ext))
        check("抽取/JSON 格式", ("format", "json") in params, str(ext))
        check("抽取/必含引号词", ("must", "结论") in params, str(ext))
        check("抽取/禁含引号词", ("must_not", "成语") in params and ("must_not", "口号") in params, str(ext))

        rng = pg.evaluate("() => window.__studioGen.extractConstraints('80-400 字之间')")
        check("抽取/长度区间", any(a["type"] == "length" and a["param"] == "80-400" for a in rng), str(rng))

        # ---------- 3. 生成结构与数量 ----------
        gen = pg.evaluate("""() => window.__studioGen.generateAssertions(
          '写一份 300 字以内的产品介绍邮件，首段给结论，语气专业。')""")
        items = gen["assertions"]
        check("生成/5-8 条", 5 <= len(items) <= 8, f"实际 {len(items)}")
        check("生成/同数据结构", all(set(a) >= {"type", "param"} for a in items), str(items[0]))
        check("生成/含可执行长度", any(a["type"] == "length" for a in items), str(items))
        manuals = [a for a in items if a["type"] == "manual"]
        check("生成/含人工核对项", len(manuals) >= 2, f"manual={len(manuals)}")
        check("生成/人工项带证据", all(a.get("ev") for a in manuals), str(manuals[0]))
        check("生成/长度不与字数人工条重复",
              not any(a["type"] == "manual" and ("字数" in a["param"] or "长度" in a["param"])
                      for a in manuals if any(x["type"] == "length" for x in items)))

        # ---------- 4. UI：填入、可编辑、可删除、重复点击去重 ----------
        pg.fill("#raw", "写一份 300 字以内的产品介绍邮件，语气专业。")
        pg.click("#btn-gen-assert")
        pg.wait_for_timeout(200)
        n1 = pg.locator(".assert-card").count()
        check("UI/卡片渲染", n1 >= 5, f"{n1} 张")
        note1 = pg.inner_text("#gen-note")
        check("UI/生成说明含分类与计数", "写作类" in note1 and "可执行" in note1, note1)

        # 再点一次（未改动时）：按 type+param 去重，不堆叠
        pg.click("#btn-gen-assert")
        pg.wait_for_timeout(150)
        n2 = pg.locator(".assert-card").count()
        check("UI/重复生成不堆叠", n2 == n1, f"{n1}->{n2}")

        # 编辑第一张卡的参数
        first_input = pg.locator(".assert-card [data-k='param']").first
        first_input.fill("80-350")
        pg.wait_for_timeout(150)
        stored = pg.evaluate("() => window.__studioGen.getAssertions()[0].param")
        check("UI/编辑写回状态", stored == "80-350", stored)

        # 删除一张
        before = pg.locator(".assert-card").count()
        pg.locator(".assert-card .assert-del").first.click()
        pg.wait_for_timeout(150)
        after = pg.locator(".assert-card").count()
        check("UI/删除生效", after == before - 1, f"{before}->{after}")

        # ---------- 5. 执行语义：manual 永不自动 PASS；length 可判 ----------
        # 清空后构造确定集合（每次删第一张，避免重渲染后旧节点失效）
        for _ in range(20):
            btn = pg.locator(".assert-card .assert-del").first
            if btn.count() == 0:
                break
            btn.click()
            pg.wait_for_timeout(60)
        check("UI/清空断言", pg.locator(".assert-card").count() == 0)
        pg.click("#btn-add-assert")
        pg.wait_for_timeout(100)
        # 第一张默认 must，切到 length
        pg.select_option(".assert-card:first-child select", "length")
        pg.fill(".assert-card:first-child [data-k='param']", "1-5")
        pg.click("#btn-add-assert")
        pg.wait_for_timeout(100)
        pg.select_option(".assert-card:nth-child(2) select", "manual")
        pg.fill(".assert-card:nth-child(2) [data-k='param']", "首段是否给结论（人工）")
        pg.fill("#accept-text", "这是一段只有十二个字的输出用于测试。")
        pg.click("#btn-run-accept")
        pg.wait_for_timeout(300)
        # 每张结果卡的第一个 badge 是判定状态（基线区还会追加 badge，不能按全量下标取）
        statuses = pg.eval_on_selector_all(
            "#accept-results .result",
            "els => els.map(e => e.querySelector('.result-head .badge').textContent.trim())")
        check("执行/length 判 FAIL", statuses[0] == "FAIL", str(statuses))
        check("执行/manual 判 UNKNOWN 而非 PASS", statuses[1] == "UNKNOWN", str(statuses))
        summary = pg.inner_text("#accept-summary")
        check("执行/汇总不升级为全 PASS", "UNKNOWN" in summary or "FAIL" in summary, summary[:80])

        # ---------- 6. 空输入保护 ----------
        pg.fill("#raw", "")
        pg.eval_on_selector("#btn-gen-assert", "e => e.scrollIntoView({block:'center'})")
        pg.click("#btn-gen-assert")
        pg.wait_for_timeout(200)
        note_empty = pg.inner_text("#gen-note")
        summary_empty = pg.inner_text("#accept-summary")
        check("空输入/有提示且不崩",
              "任务描述" in note_empty and "为空" in summary_empty,
              f"note={note_empty!r} summary={summary_empty!r}")

        # ---------- 7. 移动端 375：溢出 + 触控 ----------
        mctx = br.new_context(viewport={"width": 375, "height": 812})
        mp = mctx.new_page()
        merr = []
        mp.on("pageerror", lambda e: merr.append(str(e)))
        mp.goto(url, wait_until="networkidle")
        overflow = mp.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        check("移动/375 无横向溢出", overflow[0] <= overflow[1], str(overflow))
        small = mp.evaluate("""() => {
          let n = 0;
          document.querySelectorAll('button,select,input,textarea').forEach(e => {
            const r = e.getBoundingClientRect();
            if (r.width === 0 && r.height === 0) return;
            const s = getComputedStyle(e);
            if (s.display === 'none' || s.visibility === 'hidden') return;
            if (r.height < 44) n++;
          });
          return n;
        }""")
        check("移动/控件高度≥44", small == 0, f"偏小 {small} 个")
        check("无 JS 报错", not errors and not merr, f"{errors[:3]} {merr[:3]}")

        br.close()

    srv.shutdown()
    print(f"\n== 汇总 ==\nPASS {PASS} · FAIL {len(FAILS)}")
    if FAILS:
        for n, x in FAILS:
            print(" -", n, x)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
