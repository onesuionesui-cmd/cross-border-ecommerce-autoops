# 本地控制面板（桌面版）

`app/ecom_console.py` 是这个 Skill 的**本地桌面控制面板**。原生 Tkinter 窗口，不是网页，不启动本地服务器，不装第三方包。

## 为什么需要它

Skill 本体是 Markdown，纯靠对话使用时有三个摩擦点：

1. 每次都要手写「区域 / 平台 / 模块 / 目标」五要素，容易漏；
2. 想查某个区域的认证清单，得在编辑器里翻文件；
3. 想直接看模型输出，得另外开一个客户端。

面板就是把这三件事收进一个窗口：填表 → 生成标准输入 → 复制或直接调用模型 → 结果落本地历史。

## 启动

**方式一：双击**

```
run_console.bat
```

**方式二：命令行**

```powershell
py -3 app\ecom_console.py
```

**自检（不开窗口，构建后自动关闭）**

```powershell
py -3 app\ecom_console.py --selftest
```

## 界面说明

| 页签 | 用途 |
|---|---|
| 方案生成器 | 填五要素 → 「生成输入块」（贴给任何 Agent）或「生成完整指令」（带 SKILL.md 全文，一步到位）→ 复制 / 保存 md / 调用模型 |
| 规则库 · 区域 | 预览 `docs/region-rules/` 四篇，选文件即时显示 |
| 开源清单 | 预览 `awesome-list/` 六类 |
| 落地示例 | 预览 `examples/` 四个区域 |
| 子提示词 | 预览 `prompts/` 七个，可单独复制 |
| 历史 | 每次调模型的输入与输出，本地留档 |
| 设置 | OpenAI 兼容接口的 base_url / 模型 / Key |
| 自检 | 检查 SKILL.md、四区域规则、六份清单、四份示例、七个子提示词是否齐全 |

## 模型接入（可选）

不配置也能用，只是少了"直接出方案"这一步。支持任何 OpenAI 兼容接口：

| 场景 | base_url | 模型名 | Key |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` 等 | 必填 |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | 必填 |
| 通义 / 豆包等兼容网关 | 按服务商文档 | 按服务商文档 | 必填 |
| 本地 Ollama | `http://127.0.0.1:11434/v1` | `llama3.1` 等 | 留空 |

配置存放位置：

```
%APPDATA%\EcomAutoOps\config.json
```

只在本机，不入库、不上传、不写日志。历史记录同目录下的 `history.jsonl`。

## 边界

- 面板只做**输入拼装、文档查阅、模型调用**三件事，不会去动任何店铺后台。
- 调模型时会把 `SKILL.md` 和所选子提示词作为 system 内容发出去。如果你用的不是本地模型，请注意这部分内容会经过第三方接口——本仓库内容本身是公开的，但**不要把自己的订单数据、Key、客户信息填进「数据」框**。
- 生成结果仍是方案，不是可直接运行的代码；A/B/C 等级判定照旧适用。

## 常见问题

**双击没反应**
用 `py -3 app\ecom_console.py` 从命令行启动，看报错。多半是 Python 未装或安装时没勾 tcl/tk。

**界面中文乱码 / 字体方框**
系统缺「Microsoft YaHei UI」。改 `ecom_console.py` 里的字体为 `SimHei` 或 `SimSun` 即可。

**调用报 HTTP 401**
Key 错误或未填；报 404 多半是 base_url 少了 `/v1`。

**窗口关掉后历史还在吗**
在。`%APPDATA%\EcomAutoOps\history.jsonl`，纯文本，可直接删。

## 卸载

删掉 `app/` 与 `run_console.bat` 即可，Skill 本体不受影响；再删 `%APPDATA%\EcomAutoOps` 可清空配置与历史。
