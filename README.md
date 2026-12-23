# free-llm-gateway

一个接口，接入所有主流大模型；**免费路由优先，零配置即可用**。
One interface for every major LLM family — **free routes first, zero config to start**.

单文件 Python（仅标准库，无需 pip install）。Single-file Python, stdlib only.

## 快速上手 / Quick start

```bash
git clone <this-repo> && cd free-llm-gateway

# 零配置：匿名免费路由（Kilo 等），直接问
python3 gateway.py ask --prompt "1+1等于几？只回数字"

# 看全部 provider 与 key 状态
python3 gateway.py providers

# 冒烟测试（无 key 的自动跳过）
python3 gateway.py smoke
```

加一把 key 解锁更多（key 只走环境变量，永不落盘）：

```bash
export ZAI_API_KEY=...            # 智谱 GLM-4.7-Flash 完全免费
export OPENROUTER_API_KEY=...     # 700+ 模型，含 GPT/Claude/Gemini
export CLOUDFLARE_API_TOKEN=...   # Workers AI 每天 10,000 Neurons 免费
export CLOUDFLARE_ACCOUNT_ID=...
python3 gateway.py ask --provider zhipu --prompt "你好"
python3 gateway.py ask --provider openrouter --model openai/gpt-6.2-sol --prompt "你好"
```

自动路由顺序（便宜优先，失败自动降级下一家）：
`kilo → zhipu → cloudflare → groq → openrouter → siliconflow → dashscope → sambanova → ovh → pollinations → deepseek → kimi → openai → anthropic`

## Provider 矩阵 / Matrix（2026-12-23 对照官方文档核实）

| Provider | 覆盖 | 免费层 | 门槛 |
|---|---|---|---|
| `kilo` | 轮换免费模型 | 匿名，按 IP 限流 | 无。GPT 模型在列但收费 |
| `ovh` | gpt-oss-120b / Qwen | 匿名 2 次/分/IP/模型 | 无 |
| `pollinations` | 单模型（Nemotron，非 GPT） | 45 秒间隔，100 次/天/IP | 无 |
| `cloudflare` | OpenAI gpt-oss-20b/120b 等 | 10,000 Neurons/天，超额报错不扣费 | 邮箱注册，免绑卡 |
| `groq` | gpt-oss-120b/20b | 各 100 次/天，免绑卡 | 注册+key |
| `openrouter` | **700+ 模型：GPT/Claude/Gemini/DeepSeek/Qwen** | `:free` 50 次/天 | 注册+key，免绑卡 |
| `sambanova` | gpt-oss-120b | 20 次/天 | 注册+key |
| `zhipu` | GLM 家族 | **glm-4.7-flash 完全免费** | 手机+实名 |
| `siliconflow` | DeepSeek/Qwen/GLM 等 | 部分模型免费 | 实名 |
| `dashscope` | Qwen 家族 | 新人约 100 万 token/模型，90 天 | 阿里云账号+实名 |
| `deepseek` | DeepSeek | 赠送余额（金额未公布） | 手机 |
| `kimi` | Kimi | 无免费模型 | 实名 |
| `openai` / `anthropic` / `gemini` | GPT / Claude / Gemini | 无/有限 | ⚠️ 中国大陆/港澳不在支持地区，请经 OpenRouter 使用 |

## 安全说明 / Security

- **敏感数据禁止发往免费/匿名路由**：匿名层（如 Kilo）可能记录 prompt 甚至用于训练。只用于交叉验证和粗加工，输出不可信、需复核。
- **Key 只走环境变量**：代码不写盘、不打印 key；`.env` 已在 `.gitignore` 中，切勿提交。
- 尊重各 provider 限流；不做 IP 轮换、多账号、绕地区封锁。
- 地区受限的官方 API（OpenAI/Anthropic/Gemini 直连）请遵守其服务条款，合规地区外经聚合器使用。

## 扩展 / Adding a provider

在 `gateway.py` 的 `PROVIDERS` 里加一条（base/env/model/fmt/free/note），
按成本插入 `AUTO_ORDER`，跑 `python3 gateway.py smoke --provider <name>` 验证。
Base URL 与免费层先查官方文档，不要猜。

## License

MIT

---

Built with [Muse](https://muse.ai/join) — invite code `G17I3T`.
