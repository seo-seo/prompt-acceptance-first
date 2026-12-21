#!/usr/bin/env python3
"""tests/selftest.py —— 工作台回归 + 既有硬指标 + v4/v5 能力测试（仓库内自测）。

跑法：python3 tests/selftest.py
被测对象：仓库根目录 `demo/index.html`（零依赖单文件）。
一次性本地 http 服务 + 本机 Chromium（路径可用环境变量 `CHROMIUM` 覆盖）。
退出码 0 = 全过。

v4 新增覆盖：
- 模型配置多套保存/切换/删除/刷新持久化；导出不含 Key；Key 不进控制台
- 路由 mock：200 成功 / 401 / 429 / abort(CORS·网络)；参数越界校验
- 示例填充、模板变量替换、历史恢复、导入非法 JSON / 合法 JSON
- 1440/768/390 三宽度无横向溢出；390 控件 ≥44px；抽屉 Esc 关闭 + 焦点归还；明暗 0 报错

v5 新增覆盖（与产品化侧 selftest 同源、路径适配）：
- 错误状态分类矩阵（401/403/404/429/402·配额/5xx）
- baseURL 必须 http(s) 协议校验；top_p 上下限拦截；厂商预设填充
- 存储键均为 ps_ 命名空间；草稿刷新后恢复；导入缺 assertions 数组报错
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGE = REPO_ROOT / "demo" / "index.html"
ROOT_DIR = REPO_ROOT
PAGE_URL = "/demo/index.html"
CHROMIUM = os.environ.get("CHROMIUM", "/usr/local/bin/chromium")
TEST_KEY = "sk-test-key-abcdef-123456"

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
                                 functools.partial(Quiet, directory=str(ROOT_DIR)))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}{PAGE_URL}"

    with sync_playwright() as p:
        launch_kwargs = {}
        if Path(CHROMIUM).is_file():
            launch_kwargs["executable_path"] = CHROMIUM
        br = p.chromium.launch(**launch_kwargs)
        ctx = br.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        errors = []
        console_msgs = []
        pg.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
        # 注：mock 401/429/abort 会让浏览器打印 “Failed to load resource”，
        # 这是上游网络响应，不是页面 JS 异常；不计入 JS 报错门禁。
        pg.on("console", lambda m: (console_msgs.append((m.type, m.text)),
                                    errors.append(m.text) if m.type == "error"
                                    and not m.text.startswith("Failed to load resource") else None))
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

        # ============================================================
        # 8. 模型配置闭环（路由 mock，绝不调用真实付费 API）
        # ============================================================
        def route_success(route):
            route.fulfill(status=200, content_type="application/json",
                          body='{"choices":[{"message":{"content":"测试回答 OK"}}]}')

        pg.route("**/chat/completions**", route_success)
        pg.click("#btn-settings")
        pg.wait_for_timeout(100)
        check("抽屉/打开可见", pg.locator("#settings").is_visible())

        pg.fill("#cfg-name", "测试配置 A")
        pg.fill("#cfg-base", "https://api.deepseek.com/v1")
        pg.fill("#cfg-key", TEST_KEY)
        pg.fill("#cfg-model", "deepseek-chat")
        pg.fill("#cfg-temp", "0.3")
        pg.fill("#cfg-maxtok", "1500")
        pg.click("#cfg-save")
        pg.wait_for_timeout(100)

        prof = pg.evaluate("() => window.__studioCfg.profiles()")
        check("配置/保存一条", len(prof) == 1 and prof[0]["name"] == "测试配置 A", str(prof)[:200])

        export_str = pg.evaluate("() => JSON.stringify(window.__studioCfg.exportPayload())")
        check("导出/不含 Key 字段", '"key"' not in export_str, "")
        check("导出/不含 Key 明文", TEST_KEY not in export_str, "")
        check("配置/已连接状态", "已连接" in pg.inner_text("#key-state"), pg.inner_text("#key-state"))

        # 连接测试：mock 200
        pg.click("#cfg-test")
        pg.wait_for_timeout(300)
        check("连接测试/成功提示", "连接成功" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))

        # 刷新后持久化
        pg.reload(wait_until="networkidle")
        prof2 = pg.evaluate("() => window.__studioCfg.profiles()")
        check("配置/刷新后持久化", len(prof2) == 1 and prof2[0]["model"] == "deepseek-chat", str(prof2)[:200])
        active = pg.evaluate("() => { const p = window.__studioCfg.activeProfile(); return p ? p.name : null; }")
        check("配置/激活项保留", active == "测试配置 A", str(active))

        # 401 归类
        pg.unroute("**/chat/completions**")
        pg.route("**/chat/completions**",
                 lambda r: r.fulfill(status=401, content_type="application/json",
                                      body='{"error":{"message":"invalid token"}}'))
        pg.click("#btn-settings")
        pg.wait_for_timeout(80)
        pg.click("#cfg-test")
        pg.wait_for_timeout(300)
        check("错误/401 归类 Key", "Key 无效" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))

        # 429 归类
        pg.unroute("**/chat/completions**")
        pg.route("**/chat/completions**",
                 lambda r: r.fulfill(status=429, content_type="application/json",
                                      body='{"error":{"message":"rate limited"}}'))
        pg.click("#cfg-test")
        pg.wait_for_timeout(300)
        check("错误/429 归类限流", "限流" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))

        # 网络/abort 归类为 CORS·网络
        pg.unroute("**/chat/completions**")
        pg.route("**/chat/completions**", lambda r: r.abort("failed"))
        pg.click("#cfg-test")
        pg.wait_for_timeout(300)
        msg_net = pg.inner_text("#cfg-msg")
        check("错误/abort 归类网络或 CORS", ("CORS" in msg_net or "网络" in msg_net), msg_net)

        # 参数越界校验
        pg.unroute("**/chat/completions**")
        pg.fill("#cfg-temp", "9")
        pg.click("#cfg-save")
        check("校验/temperature 越界拦截", "temperature" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        pg.fill("#cfg-temp", "0.3")

        # 多套配置：新建 B、切换、删除
        pg.click("#cfg-profile-new")
        pg.wait_for_timeout(80)
        pg.fill("#cfg-name", "测试配置 B")
        pg.fill("#cfg-base", "https://api.openai.com/v1")
        pg.fill("#cfg-key", TEST_KEY)
        pg.fill("#cfg-model", "gpt-4o-mini")
        pg.click("#cfg-save")
        pg.wait_for_timeout(100)
        prof = pg.evaluate("() => window.__studioCfg.profiles()")
        check("配置/多套保存", len(prof) == 2, str(prof)[:200])
        pg.select_option("#cfg-profile", prof[1]["id"])
        pg.wait_for_timeout(80)
        active = pg.evaluate("() => { const p = window.__studioCfg.activeProfile(); return p ? p.name : null; }")
        check("配置/切换启用", active == "测试配置 B", str(active))
        pg.click("#cfg-profile-del")
        pg.wait_for_timeout(100)
        prof = pg.evaluate("() => window.__studioCfg.profiles()")
        check("配置/删除一套", len(prof) == 1, str(prof)[:200])
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(80)

        # 安全：Key 不得出现在任何控制台消息
        check("安全/Key 未进控制台",
              not any(TEST_KEY in t for _, t in console_msgs), str(console_msgs[:3]))

        # ---------- 8b. 错误分类矩阵 / baseURL 形态 / top_p / 预设 / 存储键 / 草稿 ----------
        cls = pg.evaluate("""() => { const c = window.__studioCfg.classifyStatus; return {
          a401: c(401,'').code, a403: c(403,'').code, a404: c(404,'').code,
          a429: c(429,'').code, a402: c(402,'').code, quota: c(400,'insufficient_quota').code,
          a500: c(500,'').code, a502: c(502,'').code }; }""")
        check("分类/401·403=AUTH", cls["a401"] == "AUTH" and cls["a403"] == "AUTH", str(cls))
        check("分类/404=NOT_FOUND", cls["a404"] == "NOT_FOUND", str(cls))
        check("分类/429=RATE_LIMIT", cls["a429"] == "RATE_LIMIT", str(cls))
        check("分类/402·配额=QUOTA", cls["a402"] == "QUOTA" and cls["quota"] == "QUOTA", str(cls))
        check("分类/5xx=UPSTREAM", cls["a500"] == "UPSTREAM" and cls["a502"] == "UPSTREAM", str(cls))

        pg.click("#btn-settings")
        pg.wait_for_timeout(80)
        pg.fill("#cfg-base", "不是合法地址")
        pg.click("#cfg-save")
        pg.wait_for_timeout(60)
        check("校验/baseURL 非法形态拦截", "http://" in pg.inner_text("#cfg-msg"),
              pg.inner_text("#cfg-msg"))
        pg.fill("#cfg-base", "https://api.deepseek.com/v1")
        pg.click("#cfg-save")
        pg.wait_for_timeout(60)
        check("校验/baseURL https 接受", "已保存" in pg.inner_text("#cfg-msg"),
              pg.inner_text("#cfg-msg"))

        pg.fill("#cfg-topp", "-1")
        pg.click("#cfg-save")
        pg.wait_for_timeout(60)
        check("校验/top_p 下限拦截", "top_p" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        pg.fill("#cfg-topp", "1.5")
        pg.click("#cfg-save")
        pg.wait_for_timeout(60)
        check("校验/top_p 上限拦截", "top_p" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        pg.fill("#cfg-topp", "0.5")
        pg.click("#cfg-save")
        pg.wait_for_timeout(60)

        pg.select_option("#cfg-provider", "openai")
        pg.wait_for_timeout(60)
        check("预设/OpenAI 填充 base/model",
              pg.input_value("#cfg-base") == "https://api.openai.com/v1"
              and pg.input_value("#cfg-model") == "gpt-4o-mini",
              pg.input_value("#cfg-base") + " / " + pg.input_value("#cfg-model"))
        pg.select_option("#cfg-provider", "deepseek")
        pg.wait_for_timeout(60)

        ls_keys = pg.evaluate("() => Object.keys(localStorage)")
        check("隐私/存储键均为 ps_ 命名空间", all(k.startswith("ps_") for k in ls_keys),
              str(ls_keys))

        pg.keyboard.press("Escape")
        pg.wait_for_timeout(60)
        pg.fill("#raw", "selftest 草稿恢复校验 甲")
        pg.wait_for_timeout(800)
        pg.reload(wait_until="networkidle")
        check("草稿/刷新后恢复", "selftest 草稿恢复校验" in pg.input_value("#raw"),
              pg.input_value("#raw")[:40])

        # ---------- 9. 示例 / 变量 / 历史 / 导入导出 ----------
        pg.select_option("#example-select", "support")
        pg.click("#btn-example")
        pg.wait_for_timeout(100)
        check("示例/客服场景填充", "投诉" in pg.input_value("#raw"), pg.input_value("#raw")[:80])

        pg.fill("#raw", "给 {{name}} 写一封 {{city}} 来信")
        pg.click("#btn-fill-vars")
        pg.wait_for_timeout(100)
        check("变量/模态打开", pg.locator("#vars-modal").is_visible())
        var_inputs = pg.locator("#vars-fields input")
        check("变量/识别两个占位", var_inputs.count() == 2, str(var_inputs.count()))
        var_inputs.nth(0).fill("张三")
        var_inputs.nth(1).fill("上海")
        pg.click("#vars-apply")
        pg.wait_for_timeout(100)
        var_out = pg.inner_text("#vars-out")
        check("变量/替换结果", "张三" in var_out and "上海" in var_out and "{{name}}" not in var_out, var_out[:120])
        pg.click("#vars-cancel")

        pg.fill("#raw", "任务甲：写周报")
        pg.click("#btn-history-save")
        pg.wait_for_timeout(100)
        pg.fill("#raw", "任务乙：改文案")
        pg.locator("[data-restore='0']").first.click()
        pg.wait_for_timeout(100)
        check("历史/恢复快照", "任务甲" in pg.input_value("#raw"), pg.input_value("#raw")[:80])

        # 导入非法 JSON
        pg.set_input_files("#import-file", {"name": "bad.json", "mimeType": "application/json",
                                            "buffer": b"not-json{"})
        pg.wait_for_timeout(200)
        check("导入/非法 JSON 报错", "不是合法 JSON" in pg.inner_text("#accept-summary"),
              pg.inner_text("#accept-summary")[:80])

        # 导入结构缺失：无 assertions 数组
        pg.set_input_files("#import-file", {"name": "noarray.json", "mimeType": "application/json",
                                            "buffer": b'{"foo":1}'})
        pg.wait_for_timeout(200)
        check("导入/缺 assertions 数组报错", "结构不正确" in pg.inner_text("#accept-summary"),
              pg.inner_text("#accept-summary")[:80])

        # 导入合法 JSON
        good = json.dumps({"assertions": [
            {"type": "must", "param": "结论"},
            {"type": "length", "param": "1-500"}
        ]}).encode("utf-8")
        pg.set_input_files("#import-file", {"name": "good.json", "mimeType": "application/json",
                                            "buffer": good})
        pg.wait_for_timeout(200)
        n_cards = pg.locator(".assert-card").count()
        check("导入/合法 JSON 入列", n_cards >= 2, str(n_cards))

        # ---------- 10. 三宽度 / 44px / 抽屉 Esc / 主题 ----------
        for w in (1440, 768, 390):
            wctx = br.new_context(viewport={"width": w, "height": 900})
            wp = wctx.new_page()
            werr = []
            wp.on("pageerror", lambda e: werr.append(str(e)))
            wp.goto(url, wait_until="networkidle")
            ov = wp.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
            check(f"宽度/{w} 无横向溢出", ov[0] <= ov[1], str(ov))
            if w == 390:
                small = wp.evaluate("""() => {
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
                check("390/控件高度≥44", small == 0, f"偏小 {small} 个")
            wctx.close()

        # 抽屉 Esc 关闭 + 焦点归还
        pg.click("#btn-settings")
        pg.wait_for_timeout(100)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(100)
        check("抽屉/Esc 关闭", pg.locator("#settings").is_hidden())
        focused = pg.evaluate("() => document.activeElement && document.activeElement.id")
        check("抽屉/焦点归还", focused == "btn-settings", str(focused))

        # 暗色主题 0 报错
        pg.click("#theme-toggle")
        pg.wait_for_timeout(100)
        check("主题/暗色无报错", not errors, str(errors[:3]))

        # ---------- 7. 移动端 375：溢出 + 触控（既有项保留） ----------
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
