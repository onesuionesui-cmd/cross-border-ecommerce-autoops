# -*- coding: utf-8 -*-
"""Ego Lite 浏览器适配器。

只负责：启动 ego-browser.exe、运行一个页面脚本、读取 JSON 结果。
不做评分、不做数据库写入、不做登录绕过。

采集入口有两种：
- search(keyword)：按关键词拼 1688 搜索 URL（GBK 编码）
- search_url(url, pages)：按用户给的类目/搜索链接翻页采集，保留排序与分页参数
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any

from opsboard.sourcing.url_source import describe, page_url, parse_search_url


class EgoError(RuntimeError):
    pass


# 卡片解析：搜索页一条商品卡片的字段。价格/销量/回头率容错取，缺就留空。
_CARD_BODY = r"""
    const seen = new Set();
    return [...document.querySelectorAll('a[href*="detail.1688.com/offer/"]')]
      .filter((a) => a.offsetWidth > 100 && a.innerText.trim().length > 10)
      .map((a) => {
        const href = a.href.split("?")[0];
        if (seen.has(href)) return null;
        seen.add(href);
        const q = (name) => a.querySelector(`[class*="${name}"]`);
        const priceRow = q("priceRow");
        const desc = priceRow?.querySelector('[class*="colDesc"]')?.innerText ?? "";
        let sales = priceRow?.querySelector('[class*="colDescAfter"]')?.innerText ?? "";
        const tags = q("tagRow")?.innerText ?? "";
        const title = q("titleText")?.innerText ?? "";
        const shop = q("shopRow")?.innerText ?? "";
        const img = a.querySelector("img")?.src ?? "";
        let box = a;
        for (let i = 0; i < 6 && box.parentElement; i++) {
          box = box.parentElement;
          if ((box.innerText || "").length > 120) break;
        }
        const whole = (box.innerText || "").replace(/\s+/g, " ");
        if (!/\d/.test(sales)) {
          const sm = whole.match(/(已售|全网)[\d.]+(万)?\+?\s*件/);
          if (sm) sales = sm[0];
        }
        const flat = desc.replace(/\s+/g, "");
        const priceMatch = flat.match(/¥([\d.]+)/);
        const freightMatch = flat.match(/运费([\d.]+)元/);
        const salesMatch = sales.replace(/\s+/g, "").match(/([\d.]+)(万)?\+?件/);
        const salesCount = salesMatch ? Math.round(parseFloat(salesMatch[1]) * (salesMatch[2] ? 10000 : 1)) : null;
        const repurchaseMatch = (tags + " " + whole).replace(/\s+/g, "").match(/回头率([\d.]+)%/);
        const moqMatch = whole.match(/(\d+(?:件|个|盒|套|支|片)起批)/);
        return {
          item_id: href.match(/offer\/(\d+)\.html/)?.[1] ?? "",
          title: title.trim(),
          url: href,
          image: img,
          price_text: flat,
          purchase_price: priceMatch ? parseFloat(priceMatch[1]) : null,
          freight: freightMatch ? parseFloat(freightMatch[1]) : 0,
          sales_text: sales.trim(),
          sales_count: salesCount,
          tags: tags.replace(/\n+/g, " | ").trim(),
          repurchase_rate: repurchaseMatch ? Math.min(1, parseInt(repurchaseMatch[1], 10) / 100) : null,
          moq: moqMatch ? moqMatch[1] : "",
          supplier: shop.trim(),
        };
      })
      .filter(Boolean)
      .slice(0, limit);
"""


class EgoClient:
    def __init__(self, exe_path: str = "", min_interval: int = 45, timeout: int = 120,
                 page_gap: int = 8):
        self.exe_path = self._find_exe(exe_path)
        self.min_interval = max(0, int(min_interval))
        self.timeout = max(30, int(timeout))
        self.page_gap = max(3, int(page_gap))
        self._last_network_at = 0.0

    @staticmethod
    def _find_exe(explicit: str = "") -> str:
        if explicit and Path(explicit).is_file():
            return str(Path(explicit))
        env = os.environ.get("OPSBOARD_EGO_BROWSER", "")
        if env and Path(env).is_file():
            return env
        found = shutil.which("ego-browser")
        if found:
            return found
        roots = []
        program_files = os.environ.get("PROGRAMFILES")
        if program_files:
            roots.append(Path(program_files) / "Citro Labs" / "ego lite" / "Application")
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            roots.append(Path(local_app) / "Programs" / "ego lite" / "Application")
        for root in roots:
            if not root.exists():
                continue
            candidates = sorted(root.glob("*/ego-browser.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                return str(candidates[0])
        return ""

    @property
    def available(self) -> bool:
        return bool(self.exe_path and Path(self.exe_path).is_file())

    def wait_interval(self) -> None:
        if self.min_interval <= 0:
            return
        elapsed = time.time() - self._last_network_at
        if self._last_network_at and elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_network_at = time.time()

    def _run(self, script: str, output_path: Path, timeout: int | None = None) -> dict[str, Any]:
        if not self.available:
            raise EgoError("未找到 ego-browser.exe，请先安装 Ego Lite 或在设置里填写路径")
        work = Path(tempfile.gettempdir()) / "opsboard_ego"
        work.mkdir(parents=True, exist_ok=True)
        script_path = work / f"task_{int(time.time() * 1000)}.mjs"
        script_path.write_text(script, encoding="utf-8")
        if output_path.exists():
            output_path.unlink()
        try:
            proc = subprocess.run(
                [self.exe_path, "nodejs", "-e",
                 f"await import('file:///{script_path.as_posix()}')"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise EgoError(f"Ego 执行超时（{timeout or self.timeout}s）") from exc

        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if "Please complete the onboarding process first" in text:
            raise EgoError("Ego Lite 尚未完成首次设置，请先在 Ego Lite 窗口完成 onboarding")
        if output_path.exists():
            try:
                return json.loads(output_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise EgoError(f"Ego 输出不是合法 JSON：{exc}") from exc
        if proc.returncode != 0:
            raise EgoError((text.strip() or "Ego 执行失败")[-600:])
        raise EgoError((text.strip() or "Ego 没有返回结果")[-600:])

    @staticmethod
    def _space_js() -> str:
        return """
const spaceName = "OpsBoard 1688 Sourcing";
const spaces = await listTaskSpaces();
const existing = spaces.find((s) => s.name === spaceName && s.ownership !== "user");
const task = existing ? await taskSpace(existing.id) : await taskSpace(spaceName);
const page = (await task.pages())[0] ?? await task.newPage();
"""

    def search(self, keyword: str, limit: int = 50) -> dict[str, Any]:
        """按关键词搜索（GBK 编码），单页。"""
        self.wait_interval()
        try:
            encoded = urllib.parse.quote(keyword.encode("gbk"))
        except UnicodeEncodeError:
            encoded = urllib.parse.quote(keyword.encode("utf-8"))
        url = f"https://s.1688.com/selloffer/offer_search.htm?charset=utf8&keywords={encoded}"
        out = Path(tempfile.gettempdir()) / "opsboard_ego" / "search.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        script = """
const fs = await import("node:fs/promises");
__SPACE__
await page.goto(__URL__, { timeout: 45000 });
await page.waitForLoadState("domcontentloaded");
await page.waitForTimeout(4000);
const state = await page.evaluate(() => ({
  url: location.href,
  title: document.title,
  body: (document.body.innerText || "").slice(0, 4000),
}));
const loginRequired = /login\\.1688\\.com|请登录|登录后|扫码登录/.test(state.url + " " + state.body);
const blocked = /访问异常|异常流量|安全验证|滑块验证|验证码/.test(state.body);
let cards = [];
if (!loginRequired && !blocked) {
  cards = await page.evaluate(function (limit) {
__BODY__
  }, __LIMIT__);
}
await fs.writeFile(__OUT__, JSON.stringify({ ok: !loginRequired && !blocked, login_required: loginRequired, blocked, state, cards }, null, 2), "utf8");
console.log(JSON.stringify({ ok: !loginRequired && !blocked, count: cards.length, url: state.url }));
"""
        script = (
            script.replace("__SPACE__", self._space_js())
            .replace("__BODY__", _CARD_BODY)
            .replace("__URL__", json.dumps(url))
            .replace("__LIMIT__", str(max(1, min(int(limit), 60))))
            .replace("__OUT__", json.dumps(str(out)))
        )
        result = self._run(script, out)
        if result.get("login_required"):
            raise EgoError("1688 登录态失效，请在 Ego Lite 中重新登录")
        if result.get("blocked"):
            raise EgoError("1688 出现访问验证，已停止；请人工检查后再跑")
        return result

    def search_url(self, url: str, pages: int = 1, limit_per_page: int = 60,
                   gap: int | None = None) -> dict[str, Any]:
        """按用户给的类目/搜索链接顺序翻页采集，保留排序与分页参数。

        返回 {ok, entry, pages:[{page,count,added}], cards, stop_reason, blocked, login_required}。
        页面之间用 gap 秒冷却；命中验证/登录页立即停止并给出原因。
        """
        entry = parse_search_url(url)
        if not entry.ok:
            raise ValueError(describe(entry))
        pages = max(1, min(int(pages), 20))
        targets = [{"page": p, "url": page_url(url, p)}
                   for p in range(entry.begin_page, entry.begin_page + pages)]

        self.wait_interval()
        out = Path(tempfile.gettempdir()) / "opsboard_ego" / "search_url.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        script = """
const fs = await import("node:fs/promises");
__SPACE__
const targets = __TARGETS__;
const pages = [];
const cards = [];
const seen = new Set();
let stopReason = "page_limit";
let blocked = false;
let loginRequired = false;
for (const target of targets) {
  try {
    await page.goto(target.url, { timeout: 60000 });
  } catch (err) {
    stopReason = "navigation_failed";
    pages.push({ page: target.page, count: 0, added: 0, error: String(err).slice(0, 200) });
    break;
  }
  await page.waitForLoadState("domcontentloaded");
  await page.waitForTimeout(__WAIT__);
  const state = await page.evaluate(() => ({
    url: location.href,
    title: document.title,
    body: (document.body.innerText || "").slice(0, 6000),
  }));
  const login = /login\\.1688\\.com|请登录|登录后|扫码登录/.test(state.url + " " + state.body);
  const block = /访问异常|异常流量|安全验证|滑块验证|验证码/.test(state.body);
  if (login || block) {
    loginRequired = loginRequired || login;
    blocked = blocked || block;
    stopReason = login ? "login_required" : "blocked";
    pages.push({ page: target.page, count: 0, added: 0, url: state.url, title: state.title });
    break;
  }
  const got = await page.evaluate(function (limit) {
__BODY__
  }, __LIMIT__);
  let added = 0;
  for (const card of got) {
    if (card.item_id && !seen.has(card.item_id)) {
      seen.add(card.item_id);
      cards.push({ ...card, page: target.page });
      added += 1;
    }
  }
  pages.push({ page: target.page, count: got.length, added, url: state.url, title: state.title });
  if (got.length === 0) {
    stopReason = "empty_page";
    break;
  }
  await page.waitForTimeout(__GAP__);
}
await fs.writeFile(__OUT__, JSON.stringify({
  ok: !blocked && !loginRequired,
  entry: __ENTRY__,
  pages,
  cards,
  stop_reason: stopReason,
  blocked,
  login_required: loginRequired,
}, null, 2), "utf8");
console.log(JSON.stringify({ ok: !blocked && !loginRequired, cards: cards.length, pages: pages.length, stop: stopReason }));
"""
        script = (
            script.replace("__SPACE__", self._space_js())
            .replace("__BODY__", _CARD_BODY)
            .replace("__TARGETS__", json.dumps(targets, ensure_ascii=False))
            .replace("__ENTRY__", json.dumps({
                "url": url,
                "keywords": entry.keywords,
                "sort": entry.sort_label,
                "begin_page": entry.begin_page,
            }, ensure_ascii=False))
            .replace("__LIMIT__", str(max(1, min(int(limit_per_page), 60))))
            .replace("__WAIT__", "4500")
            .replace("__GAP__", str((gap if gap is not None else self.page_gap) * 1000))
            .replace("__OUT__", json.dumps(str(out)))
        )
        timeout = max(self.timeout, 60 + len(targets) * 30)
        result = self._run(script, out, timeout=timeout)
        if result.get("login_required"):
            raise EgoError("1688 登录态失效，请在 Ego Lite 中重新登录")
        if result.get("blocked"):
            raise EgoError("1688 出现访问验证，已停止；请人工检查后再跑")
        return result

    def detail(self, item_id: str) -> dict[str, Any]:
        self.wait_interval()
        if self.min_interval and self.min_interval < 60:
            time.sleep(60 - self.min_interval)
        url = f"https://detail.1688.com/offer/{item_id}.html"
        out = Path(tempfile.gettempdir()) / "opsboard_ego" / f"detail_{item_id}.json"
        script = """
const fs = await import("node:fs/promises");
__SPACE__
await page.goto(__URL__, { timeout: 45000 });
await page.waitForLoadState("domcontentloaded");
await page.waitForTimeout(5000);
const data = await page.evaluate(() => {
  const raw = (document.body.innerText || "").replace(/\\u00a0/g, " ");
  const flat = raw.replace(/\\s+/g, " ");
  const grab = (re) => { const m = flat.match(re); return m ? m[1] : null; };
  const num = (v) => (v == null ? null : parseFloat(String(v).replace(/,/g, "")));
  const title = document.title.replace(/\\s*-\\s*阿里巴巴$/, "").trim();
  const h1s = [...document.querySelectorAll("h1")].map((x) => x.innerText.trim()).filter(Boolean);
  const priceText = grab(/(新人价 [^¥]*¥ [\\d .]+)/);
  const priceClean = (priceText || "").replace(/\\s+/g, "");
  const priceMatch = priceClean.match(/¥([\\d.]+)/);
  return {
    item_id: (location.pathname.match(/offer\\/(\\d+)\\.html/) || [])[1] || "",
    url: location.href.split("?")[0],
    title,
    shop_name: h1s[0] || null,
    shop_years: num(grab(/入驻(\\d+)年/)),
    quality_rate: num(grab(/品质达标率 [|]? ?([\\d.]+)%/)),
    fulfillment_rate: num(grab(/综合履约率 [|]? ?([\\d.]+)%/)),
    repurchase_rate: num(grab(/店铺回头率 [|]? ?([\\d.]+)%/)),
    price_text: priceText,
    price_min: priceMatch ? parseFloat(priceMatch[1]) : null,
    moq: grab(/(\\d+(?:个|把|件|套)起批)/),
    weight_kg: num(grab(/毛重 [|]? ?([\\d.]+)/)),
    sales_text: grab(/(全网销量[^\\s|]+个)/),
    sold_text: grab(/(已售[^\\s|]+个)/),
    review_score: num(grab(/商品评价 [|]? ?([\\d.]+)/)),
    review_count: grab(/([\\d+]+条评价)/),
    ship_48h_rate: num(grab(/48h揽收率 [|]? ?([\\d.]+)%/)),
    ship_24h_rate: num(grab(/24h揽收率 [|]? ?([\\d.]+)%/)),
    sku_count: [...raw.matchAll(/库存(\\d+)个/g)].length,
    body: raw.slice(0, 9000),
    body_excerpt: flat.slice(0, 1500),
  };
});
await fs.writeFile(__OUT__, JSON.stringify(data, null, 2), "utf8");
console.log(JSON.stringify({ ok: true, item_id: data.item_id, title: data.title }));
"""
        script = (
            script.replace("__SPACE__", self._space_js())
            .replace("__URL__", json.dumps(url))
            .replace("__OUT__", json.dumps(str(out)))
        )
        result = self._run(script, out)
        if not result.get("title"):
            raise EgoError(f"商品 {item_id} 详情读取失败")
        return result
