#!/usr/bin/env python3
"""tests/selftest.py —— 工作台回归 + 既有硬指标 + v4/v5/v6 能力测试（仓库内自测）。

跑法：python3 tests/selftest.py
被测对象：仓库根目录 `demo/index.html`（零依赖单文件）。
一次性本地 http 服务 + 本机 Chromium（路径可用环境变量 `CHROMIUM` 覆盖）。
退出码 0 = 全过。

v4 新增覆盖：
- 模型配置多套保存/切换/删除/刷新持久化；导出不含 Key；Key 不进控制台
- 路由 mock：200 成功 / 401 / 429 / abort(CORS·网络)；参数越界校验
- 示例填充、模板变量替换、历史恢复、导入非法 JSON / 合法 JSON
- 1440/768/390 三宽度无横向溢出；390 控件 ≥44px；抽屉 Esc 关闭 + 焦点归还；明暗 0 报错

v5 新增覆盖：
- 错误状态分类矩阵；baseURL 协议校验；top_p 上下限；厂商预设填充；ps_ 存储键；草稿恢复；导入缺数组报错

v6-C1 新增覆盖：
- 七服务商预设表完整性（https、无密钥、id/label/models 齐备）；baseURL 拼接与尾斜杠归一
- /models 响应解析（标准/缺 data/非数组/models.name/恶意字符串转义不执行/去重）
- models 错误分类（401/403/404 端点不支持/429/402·配额/5xx）；切换预设不覆盖 Key；自定义不清空
- 手填自定义模型可保存；/models 成功/401/404/CORS/超时 mock（路由 mock，不付费调用）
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
        br = p.chromium.launch(executable_path=CHROMIUM)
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
        # 删除为二次确认：第一次点击进入确认态，第二次点击执行删除
        pg.click("#cfg-profile-del")
        pg.wait_for_timeout(60)
        check("配置/删除进入二次确认态", "再次点击" in pg.inner_text("#cfg-profile-del"),
              pg.inner_text("#cfg-profile-del"))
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

        # ---------- 8c. v6-C1：Provider 预设包 / 模型列表拉取 ----------
        pres = pg.evaluate("""() => {
          const P = window.__studioCfg.PRESETS;
          const bad = [];
          for (const [k, v] of Object.entries(P)) {
            if (v.base !== "" && !/^https:\\/\\/\\S+$/.test(v.base)) bad.push(k + ":base");
            if (/sk-|Bearer|api[_-]?key/i.test(JSON.stringify(v))) bad.push(k + ":secret");
            if (!Array.isArray(v.models)) bad.push(k + ":models");
            if (typeof v.label !== "string" || !v.label) bad.push(k + ":label");
          }
          return { keys: Object.keys(P), bad };
        }""")
        expected = ["openrouter", "openai", "deepseek", "dashscope", "zhipu", "moonshot", "custom"]
        check("预设/七个服务商齐备", sorted(pres["keys"]) == sorted(expected), str(pres["keys"]))
        check("预设/base 均为 https 或空、无密钥", pres["bad"] == [], str(pres["bad"]))

        urls = pg.evaluate("""() => ({
          join: window.__studioCfg.joinModelsUrl("https://x.com/v1/"),
          join2: window.__studioCfg.joinModelsUrl("https://x.com/v1"),
          ok: window.__studioCfg.isValidBaseURL("https://api.x.com/v1"),
          okHttp: window.__studioCfg.isValidBaseURL("http://localhost:8080/v1"),
          bad: window.__studioCfg.isValidBaseURL("不是合法地址")
        })""")
        check("拼接/尾斜杠归一 + /models",
              urls["join"] == "https://x.com/v1/models" and urls["join2"] == "https://x.com/v1/models", str(urls))
        check("校验/baseURL 形态", urls["ok"] and urls["okHttp"] and not urls["bad"], str(urls))

        parsed = pg.evaluate("""() => {
          const p = window.__studioCfg.parseModelIds;
          const cases = [
            {data:[{id:"a"},{id:"b"}]},
            {},
            {data:"x"},
            {models:[{name:"c"}]},
            {data:[{id:"<script>alert(1)</script>"},123,"plain",{id:"plain"}]},
            {data:[{id:"x"},{id:"x"}]}
          ];
          const r = cases.map(p);
          return { std:r[0], noData:r[1], nonArr:r[2], models:r[3], malicious:r[4], dup:r[5] };
        }""")
        check("解析/标准 data.id", parsed["std"] == ["a", "b"], str(parsed["std"]))
        check("解析/缺 data 降级空", parsed["noData"] == [], str(parsed["noData"]))
        check("解析/非数组降级空", parsed["nonArr"] == [], str(parsed["nonArr"]))
        check("解析/models.name 兼容", parsed["models"] == ["c"], str(parsed["models"]))
        check("解析/恶意字符串不执行",
              parsed["malicious"][0] == "<script>alert(1)</script>" and parsed["malicious"][1] == "plain",
              str(parsed["malicious"]))
        check("解析/去重", parsed["dup"] == ["x"], str(parsed["dup"]))

        esc = pg.evaluate("""() => {
          window.__studioCfg.setModelDatalist(["<script>alert(1)</script>"]);
          const dl = document.getElementById("cfg-model-list");
          return { html: dl.innerHTML, hasScript: !!dl.querySelector("script"),
                   list: window.__studioCfg.modelList() };
        }""")
        check("解析/datalist 转义无脚本节点",
              not esc["hasScript"] and "&lt;script&gt;" in esc["html"], esc["html"][:120])

        mc = pg.evaluate("""() => { const c = window.__studioCfg.classifyModelsStatus; return {
          a401: c(401,'').code, a403: c(403,'').code, a404: c(404,'').code,
          a429: c(429,'').code, a402: c(402,'').code, quota: c(400,'insufficient_quota').code,
          a500: c(500,'').code }; }""")
        check("models分类/401·403=AUTH", mc["a401"] == "AUTH" and mc["a403"] == "AUTH", str(mc))
        check("models分类/404=NO_MODELS_ENDPOINT", mc["a404"] == "NO_MODELS_ENDPOINT", str(mc))
        check("models分类/429=RATE_LIMIT", mc["a429"] == "RATE_LIMIT", str(mc))
        check("models分类/402·配额=QUOTA", mc["a402"] == "QUOTA" and mc["quota"] == "QUOTA", str(mc))
        check("models分类/5xx=UPSTREAM", mc["a500"] == "UPSTREAM", str(mc))

        if pg.locator("#settings").is_hidden():
            pg.click("#btn-settings")
            pg.wait_for_timeout(80)
        pg.fill("#cfg-key", TEST_KEY)
        pg.select_option("#cfg-provider", "openrouter")
        pg.wait_for_timeout(60)
        check("预设/切换不覆盖 Key", pg.input_value("#cfg-key") == TEST_KEY, pg.input_value("#cfg-key")[:10])
        check("预设/OpenRouter 填充 base",
              pg.input_value("#cfg-base") == "https://openrouter.ai/api/v1", pg.input_value("#cfg-base"))
        pg.select_option("#cfg-provider", "custom")
        pg.wait_for_timeout(60)
        check("预设/自定义不清空 Key", pg.input_value("#cfg-key") == TEST_KEY, pg.input_value("#cfg-key")[:10])
        check("预设/自定义保留已填 base",
              pg.input_value("#cfg-base") == "https://openrouter.ai/api/v1", pg.input_value("#cfg-base"))

        pg.fill("#cfg-base", "https://api.deepseek.com/v1")
        pg.fill("#cfg-model", "my-custom-model-xyz")
        pg.click("#cfg-save")
        pg.wait_for_timeout(80)
        prof = pg.evaluate("() => window.__studioCfg.profiles()")
        check("模型/手填自定义模型可保存",
              any(p["model"] == "my-custom-model-xyz" for p in prof), str(prof)[:200])

        # /models 拉取：成功 / 401 / 404 / CORS / 超时（路由 mock，不碰真实付费 API）
        pg.unroute("**/chat/completions**")
        pg.route("**/models**", lambda r: r.fulfill(status=200, content_type="application/json",
                 body='{"data":[{"id":"deepseek-chat"},{"id":"deepseek-reasoner"}]}'))
        pg.fill("#cfg-base", "https://api.deepseek.com/v1")
        pg.fill("#cfg-model", "")
        pg.click("#cfg-fetch-models")
        pg.wait_for_timeout(300)
        check("models拉取/成功提示数量", "解析到 2" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        ml = pg.evaluate("() => window.__studioCfg.modelList()")
        check("models拉取/候选入列", ml == ["deepseek-chat", "deepseek-reasoner"], str(ml))
        check("models拉取/首项回填", pg.input_value("#cfg-model") == "deepseek-chat", pg.input_value("#cfg-model"))

        pg.unroute("**/models**")
        pg.route("**/models**", lambda r: r.fulfill(status=401, content_type="application/json",
                 body='{"error":{"message":"invalid token"}}'))
        pg.click("#cfg-fetch-models")
        pg.wait_for_timeout(300)
        m401 = pg.inner_text("#cfg-msg")
        check("models拉取/401 归类 Key", "Key 无效" in m401, m401)

        pg.unroute("**/models**")
        pg.route("**/models**", lambda r: r.fulfill(status=404, content_type="application/json", body='{}'))
        pg.click("#cfg-fetch-models")
        pg.wait_for_timeout(300)
        m404 = pg.inner_text("#cfg-msg")
        check("models拉取/404 端点不支持", "不支持 /models" in m404, m404)
        check("models拉取/404 不误判 Key", "Key 无效" not in m404, m404)

        pg.unroute("**/models**")
        pg.route("**/models**", lambda r: r.abort("failed"))
        pg.click("#cfg-fetch-models")
        pg.wait_for_timeout(300)
        mcors = pg.inner_text("#cfg-msg")
        check("models拉取/abort 归 CORS·网络", ("CORS" in mcors or "网络" in mcors), mcors)

        pg.unroute("**/models**")
        def _hang(route):
            pass
        pg.route("**/models**", _hang)
        pg.evaluate("() => window.__studioCfg.fetchModels(200)")
        pg.wait_for_timeout(400)
        mto = pg.inner_text("#cfg-msg")
        check("models拉取/超时归类", "超时" in mto, mto)
        pg.unroute("**/models**")

        # ---------- 8d. v6-C2：批量回归 CSV / 汇总 / 安全导出 ----------
        # 关闭模型设置抽屉（C1 块结束后仍处于打开状态，backdrop 会拦截批量区点击）
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(60)
        b = pg.evaluate("""() => {
          const b = window.__studioBatch;
          return { ok: !!(b && b.MAX_BATCH === 200 && typeof b.parseCsv === "function"
            && typeof b.buildCsv === "function" && typeof b.summarize === "function") };
        }""")
        check("C2/批量钩子齐备", b["ok"], "")

        csv_parse = pg.evaluate("""() => {
          const b = window.__studioBatch;
          const csv = 'prompt,expected,assertions\\n"写一封周报, 100字内","参考甲","must:完成"\\n第二行,期望乙,length:80-400\\n';
          const rows = b.parseCsv(csv);
          const bom = b.parseCsv("\\uFEFF" + csv);
          return { rows: rows.length, first0: rows[1][0], bom0: bom[1][0] };
        }""")
        check("C2/CSV 引号内逗号保留", csv_parse["rows"] == 3 and "周报" in csv_parse["first0"], str(csv_parse))
        check("C2/CSV BOM 剥离", csv_parse["bom0"] == csv_parse["first0"], str(csv_parse))

        cases_csv = pg.evaluate("""() => {
          const b = window.__studioBatch;
          const csv = 'prompt,expected,assertions,status,evidence\\n' +
            '"任务甲","参考甲","must:完成,计划; length:-200",PASS,"证据甲"\\n' +
            '任务乙,参考乙,must:时限,,\\n' +
            ',,缺提示词,FAIL,\\n';
          return b.casesFromCsv(csv);
        }""")
        check("C2/CSV 合法行入库", len(cases_csv["cases"]) == 2, str(len(cases_csv["cases"])))
        check("C2/CSV 缺提示词行报错带行号",
              len(cases_csv["errors"]) == 1 and cases_csv["errors"][0]["row"] == 4, str(cases_csv["errors"]))
        c0 = cases_csv["cases"][0]
        check("C2/CSV 断言解析", c0["status"] == "PASS" and len(c0["assertions"]) == 2, str(c0))

        ass = pg.evaluate("""() => window.__studioBatch.parseAssertionCell('must:完成,计划; length:80-400')""")
        check("C2/断言单元格分号解析", len(ass) == 2 and ass[0]["type"] == "must", str(ass))

        cells = pg.evaluate("""() => {
          const c = window.__studioBatch.csvCell;
          return { eq: c('=1+2'), plus: c('+x'), minus: c('-x'), at: c('@x'),
                   tab: c('\\tTab'), comma: c('a,b'), plain: c('普通') };
        }""")
        check("C2/公式注入前缀无害化",
              cells["eq"].startswith("'=") and cells["plus"].startswith("'+")
              and cells["minus"].startswith("'-") and cells["at"].startswith("'@")
              and cells["tab"].startswith("'	"), str(cells))
        check("C2/CSV 逗号字段加引号", cells["comma"] == '"a,b"', str(cells))

        summary = pg.evaluate("""() => {
          const b = window.__studioBatch;
          const cs = [
            {status:'PASS', elapsedMs:100, tokens:{prompt:10,completion:5}},
            {status:'FAIL', elapsedMs:200},
            {status:'UNKNOWN', elapsedMs:0},
            {status:'NODISCERN', elapsedMs:0},
            {status:'ERROR', elapsedMs:50}
          ];
          return b.summarize(cs);
        }""")
        check("C2/汇总计数 PASS/FAIL/UNKNOWN/无区分度/错误",
              summary["PASS"] == 1 and summary["FAIL"] == 1 and summary["UNKNOWN"] == 1
              and summary["NODISCERN"] == 1 and summary["ERROR"] == 1 and summary["total"] == 5, str(summary))
        check("C2/汇总耗时与 tokens 累计", summary["elapsedMs"] == 350 and summary["tokensPrompt"] == 10, str(summary))

        norms = pg.evaluate("""() => ['通过','失败','未知','无区分度','错误',''].map(s => window.__studioBatch.normalizeStatus(s))""")
        check("C2/状态中文归一", norms == ["PASS","FAIL","UNKNOWN","NODISCERN","ERROR",""], str(norms))

        retry = pg.evaluate("""() => {
          const r = window.__studioBatch.retryDelay;
          return { r0: r(429,0,null), r1: r(429,1,null), r2: r(429,2,null),
                   ra: r(429,0,'3'), ok: r(200,0,null) };
        }""")
        check("C2/429 退避策略", retry["r0"] == 1000 and retry["r1"] == 2000 and retry["r2"] is None
              and retry["ra"] == 3000 and retry["ok"] is None, str(retry))

        # 无 Key 手动闭环：手动加一条 → 录入结果 → 汇总（不触发网络）
        pg.evaluate("() => { const b = window.__studioBatch; }")
        pg.click("#btn-batch-add")
        pg.wait_for_timeout(60)
        pg.fill("#batch-paste", "")
        pg.evaluate("""() => {
          const list = document.getElementById('batch-list');
          const ta = list.querySelector('textarea[data-k="prompt"]');
          ta.value = '手动用例：写一封简短邮件'; ta.dispatchEvent(new Event('input', {bubbles:true}));
          const sel = list.querySelector('select[data-k="status"]');
          sel.value = 'UNKNOWN'; sel.dispatchEvent(new Event('change', {bubbles:true}));
        }""")
        pg.wait_for_timeout(60)
        man = pg.evaluate("() => window.__studioBatch.cases()")
        check("C2/手动用例入库并记 UNKNOWN", len(man) >= 1 and man[-1]["status"] == "UNKNOWN", str(man[-1:]))
        sum_txt = pg.inner_text("#batch-summary")
        check("C2/手动汇总含 UNKNOWN", "UNKNOWN" in sum_txt, sum_txt)

        # 批量存储序列化不含 key 字段
        stored = pg.evaluate("() => localStorage.getItem('ps_batchCases')")
        check("C2/批量存储不含 Key 字段", '"key"' not in stored and "apiKey" not in stored, stored[:120])

        # BYOK 串行批量 mock：清空后导入 3 条；第 1 条成功，第 2 条 429 耗尽，第 3 条 CORS
        pg.click("#btn-batch-clear")
        pg.wait_for_timeout(60)
        batch_csv = "prompt,expected,assertions,status,evidence\n" + \
            "批量甲,参考甲,must:甲,,\n批量乙,参考乙,must:乙,,\n批量丙,参考丙,must:丙,,\n"
        pg.fill("#batch-paste", batch_csv)
        pg.click("#btn-batch-paste")
        pg.wait_for_timeout(100)

        req_n = {"n": 0}
        def batch_route(route):
            req_n["n"] += 1
            if req_n["n"] == 1:
                route.fulfill(status=200, content_type="application/json",
                              body='{"choices":[{"message":{"content":"甲 完成"}}],"usage":{"prompt_tokens":12,"completion_tokens":6}}')
            elif req_n["n"] <= 4:
                route.fulfill(status=429, content_type="application/json", body='{"error":{"message":"rate limited"}}')
            else:
                route.abort("failed")
        pg.route("**/chat/completions**", batch_route)
        pg.click("#btn-batch-run")
        pg.wait_for_timeout(5200)
        batch_res = pg.evaluate("() => window.__studioBatch.cases().map(c => ({s:c.status, e:c.errorCode, t:c.tokens}))")
        check("C2/批量部分失败隔离", batch_res[0]["s"] == "PASS" and batch_res[1]["s"] == "ERROR"
              and batch_res[2]["s"] == "ERROR", str(batch_res))
        check("C2/429 记 RATE_LIMIT", batch_res[1]["e"] == "RATE_LIMIT", str(batch_res[1]))
        check("C2/CORS 记 CORS", batch_res[2]["e"] == "CORS", str(batch_res[2]))
        check("C2/成功条累计 tokens", batch_res[0]["t"] and batch_res[0]["t"]["prompt"] == 12, str(batch_res[0]))

        # 中止：挂起路由 → 点中止 → 后续标记 ABORTED，已完成保留
        pg.evaluate("() => { window.__studioBatch.cases().forEach(c => { c.status=''; c.errorCode=''; c.evidence=''; c.tokens=null; }); }")
        pg.unroute("**/chat/completions**")
        def hang(route): pass
        pg.route("**/chat/completions**", hang)
        pg.click("#btn-batch-run")
        pg.wait_for_timeout(300)
        pg.click("#btn-batch-abort")
        pg.wait_for_timeout(300)
        abort_det = pg.evaluate("() => window.__studioBatch.cases().map(c => ({s:c.status, e:c.errorCode}))")
        abort_res = [x["s"] for x in abort_det]
        check("C2/中止后未执行标记 ABORTED",
              len(abort_res) >= 1 and all(s in ("ABORTED", "ERROR", "") for s in abort_res)
              and ("ABORTED" in abort_res or any(x["e"] == "ABORTED" for x in abort_det)), str(abort_det))
        pg.unroute("**/chat/completions**")

        # 导出 CSV：注入用例被无害化、不含 Key
        pg.evaluate("""() => {
          const b = window.__studioBatch;
          b.cases().forEach(c => { c.prompt = '=SUM(A1)'; c.evidence = '+cmd|/c calc'; });
        }""")
        with pg.expect_download() as dl_info:
            pg.click("#btn-batch-export")
        dl = dl_info.value
        dl_path = dl.path()
        with open(dl_path, "rb") as f:
            csv_out = f.read().decode("utf-8")
        check("C2/导出注入单元格加单引号", "'=SUM(A1)" in csv_out and "'+cmd" in csv_out, csv_out[:160])
        check("C2/导出不含测试 Key", TEST_KEY not in csv_out, "")
        check("C2/导出含表头列", "prompt,expected,assertions" in csv_out, csv_out[:120])

        # 刷新恢复
        pg.reload(wait_until="networkidle")
        restored = pg.evaluate("() => window.__studioBatch.cases().length")
        check("C2/刷新后批量用例恢复", restored >= 3, str(restored))
        pg.click("#btn-batch-clear")
        pg.wait_for_timeout(60)
        check("C2/清空批量用例", pg.evaluate("() => window.__studioBatch.cases().length") == 0)

        # ---------- 8e. v6-dropdown-fix：配置下拉状态机 ----------
        # 纯函数：非数组回落、非对象过滤、缺 id 补齐、重复 id 去重
        norm = pg.evaluate("""() => {
          const n = window.__studioCfg.normalizeProfiles;
          return {
            nonArray: n("x"),
            mixed: n([
              { name: "甲", base: "https://a/v1", key: "k", model: "m" },
              null,
              { id: "dup", name: "乙", base: "https://b/v1", key: "k", model: "m" },
              { id: "dup", name: "丙", base: "https://c/v1", key: "k", model: "m" }
            ])
          };
        }""")
        check("下拉/非数组归一空", len(norm["nonArray"]) == 0, str(norm["nonArray"]))
        check("下拉/非对象过滤+缺 id 补齐+重复去重",
              len(norm["mixed"]) == 2 and bool(norm["mixed"][0]["id"]) and norm["mixed"][1]["name"] == "乙",
              str(norm["mixed"]))

        # 空态：清空持久化后 reload，下拉必须有占位项、删除禁用
        pg.evaluate("() => { localStorage.removeItem('ps_profiles'); localStorage.removeItem('ps_activeProfile'); }")
        pg.reload(wait_until="networkidle")
        pg.click("#btn-settings")
        pg.wait_for_timeout(100)
        empty = pg.evaluate("""() => {
          const s = document.getElementById('cfg-profile');
          return { n: s.options.length, label: s.options[0].textContent,
                   del: document.getElementById('cfg-profile-del').disabled };
        }""")
        check("下拉/空态占位项可见", empty["n"] == 1 and "暂无已保存" in empty["label"], str(empty))
        check("下拉/空态删除禁用", empty["del"] is True, str(empty))

        # 悬空 activeId：回退首条，下拉选中与表单内容一致
        pg.evaluate("""() => {
          localStorage.setItem('ps_profiles', JSON.stringify(
            [{ id: 'p1', name: '配置一', provider: 'custom', base: 'https://api.deepseek.com/v1', key: 'sk-x', model: 'm' }]));
          localStorage.setItem('ps_activeProfile', 'gone-id');
        }""")
        pg.reload(wait_until="networkidle")
        pg.click("#btn-settings")
        pg.wait_for_timeout(100)
        orphan = pg.evaluate("""() => ({
          active: (window.__studioCfg.activeProfile() || {}).id || null,
          sel: document.getElementById('cfg-profile').value,
          name: document.getElementById('cfg-name').value
        })""")
        check("下拉/悬空 id 回退首条且表单一致",
              orphan["active"] == "p1" and orphan["sel"] == "p1" and orphan["name"] == "配置一",
              str(orphan))

        # 新建保存 → 刷新后仍选中并回填
        pg.fill("#cfg-name", "下拉测试甲")
        pg.fill("#cfg-base", "https://api.deepseek.com/v1")
        pg.fill("#cfg-key", TEST_KEY)
        pg.fill("#cfg-model", "deepseek-chat")
        pg.click("#cfg-save")
        pg.wait_for_timeout(100)
        pg.reload(wait_until="networkidle")
        pg.click("#btn-settings")
        pg.wait_for_timeout(100)
        after = pg.evaluate("""() => ({
            prof: window.__studioCfg.profiles().map(p => p.name),
            active: (window.__studioCfg.activeProfile() || {}).name
        })""")
        check("下拉/新建持久化并选中", len(after["prof"]) == 1 and after["active"] == "下拉测试甲", str(after))

        # 编辑当前项改名：更新原条目，不重复新增
        pg.fill("#cfg-name", "下拉测试甲改")
        pg.click("#cfg-save")
        pg.wait_for_timeout(80)
        edit = pg.evaluate("() => window.__studioCfg.profiles().map(p => p.name)")
        check("下拉/编辑更新不重复", len(edit) == 1 and edit[0] == "下拉测试甲改", str(edit))

        # 重名拦截：不产生脏 option，行内给提示
        pg.click("#cfg-profile-new")
        pg.wait_for_timeout(60)
        pg.fill("#cfg-name", "下拉测试甲改")
        pg.fill("#cfg-base", "https://api.openai.com/v1")
        pg.fill("#cfg-key", TEST_KEY)
        pg.fill("#cfg-model", "gpt-4o-mini")
        pg.click("#cfg-save")
        pg.wait_for_timeout(80)
        dup = pg.evaluate("() => window.__studioCfg.profiles().length")
        check("下拉/重名不产生脏 option", dup == 1, str(dup))
        check("下拉/重名行内提示", "同名" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))

        # P3-2：测试连接与保存共用重名校验，同名拦截不落库、不发请求
        pg.click("#cfg-profile-new")
        pg.wait_for_timeout(60)
        pg.fill("#cfg-name", "下拉测试甲改")
        pg.fill("#cfg-base", "https://api.moonshot.cn/v1")
        pg.fill("#cfg-key", TEST_KEY)
        pg.fill("#cfg-model", "moonshot-v1-8k")
        req_test = {"n": 0}
        def _count_test(route):
            req_test["n"] += 1
            route.fulfill(status=200, content_type="application/json",
                          body='{"choices":[{"message":{"content":"正常"}}]}')
        pg.route("**/chat/completions**", _count_test)
        pg.click("#cfg-test")
        pg.wait_for_timeout(200)
        dup_test = pg.evaluate("() => window.__studioCfg.profiles().length")
        check("测试连接/同名不产生脏配置", dup_test == 1, str(dup_test))
        check("测试连接/同名行内提示", "同名" in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        check("测试连接/拦截后不发请求", req_test["n"] == 0, str(req_test))
        pg.unroute("**/chat/completions**")

        # 编辑自身同名（未改名）不误拦：切回原配置直接测试连接
        own_id = pg.evaluate("() => window.__studioCfg.profiles()[0].id")
        pg.select_option("#cfg-profile", own_id)
        pg.wait_for_timeout(60)
        req_own = {"n": 0}
        def _count_own(route):
            req_own["n"] += 1
            route.fulfill(status=200, content_type="application/json",
                          body='{"choices":[{"message":{"content":"正常"}}]}')
        pg.route("**/chat/completions**", _count_own)
        pg.click("#cfg-test")
        pg.wait_for_timeout(200)
        check("测试连接/自身同名不误拦", "同名" not in pg.inner_text("#cfg-msg"), pg.inner_text("#cfg-msg"))
        check("测试连接/自身测试发出请求", req_own["n"] == 1, str(req_own))
        pg.unroute("**/chat/completions**")

        # P3-1：二次确认态在抽屉关闭/重开后复位，不残留
        pg.click("#cfg-profile-del")
        pg.wait_for_timeout(60)
        check("删除/进入确认态", "再次点击" in pg.inner_text("#cfg-profile-del"),
              pg.inner_text("#cfg-profile-del"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(60)
        pg.click("#btn-settings")
        pg.wait_for_timeout(80)
        check("删除/关闭重开后确认态复位", pg.inner_text("#cfg-profile-del") == "删除",
              pg.inner_text("#cfg-profile-del"))

        # 删除二次确认：首次仅进入确认态；二次点击执行；删最后一项回到空态
        pg.click("#cfg-profile-del")
        pg.wait_for_timeout(60)
        arm = pg.evaluate("() => window.__studioCfg.profiles().length")
        check("下拉/首次点击仅确认不删除", arm == 1 and "再次点击" in pg.inner_text("#cfg-profile-del"), str(arm))
        pg.click("#cfg-profile-del")
        pg.wait_for_timeout(100)
        last = pg.evaluate("""() => ({
            n: window.__studioCfg.profiles().length,
            del: document.getElementById('cfg-profile-del').disabled,
            label: document.getElementById('cfg-profile').options[0].textContent
        })""")
        check("下拉/删最后一项回空态", last["n"] == 0 and last["del"] is True and "暂无已保存" in last["label"],
              str(last))
        pg.keyboard.press("Escape")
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

        # 中文变量名：提取、去重、模态填充与替换（Unicode 标识符）
        cjk = pg.evaluate("() => window.__studioCfg.parseVars('给 {{角色}} 写 {{任务}}，约束 {{字数}}')")
        check("变量/中文占位提取", cjk == ["角色", "任务", "字数"], str(cjk))
        dedup = pg.evaluate("() => window.__studioCfg.parseVars('{{角色}} 与 {{角色}} 重复')")
        check("变量/中文占位去重", dedup == ["角色"], str(dedup))
        mixed = pg.evaluate("() => window.__studioCfg.parseVars('{{name}} 与 {{产品名}} 混用')")
        check("变量/中英混排提取", mixed == ["name", "产品名"], str(mixed))
        pg.fill("#raw", "给 {{角色}} 写一封 {{产品名}} 跟进邮件")
        pg.click("#btn-fill-vars")
        pg.wait_for_timeout(100)
        check("变量/中文占位模态两个", pg.locator("#vars-fields input").count() == 2, "")
        var_inputs = pg.locator("#vars-fields input")
        var_inputs.nth(0).fill("客服")
        var_inputs.nth(1).fill("方案甲")
        pg.click("#vars-apply")
        pg.wait_for_timeout(100)
        cjk_out = pg.inner_text("#vars-out")
        check("变量/中文占位替换", "客服" in cjk_out and "方案甲" in cjk_out and "{{角色}}" not in cjk_out, cjk_out[:120])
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
