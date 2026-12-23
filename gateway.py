#!/usr/bin/env python3
"""free-llm-gateway: unified multi-provider LLM gateway, free routes first.

One interface, many providers. Keys come ONLY from environment variables; never stored on disk,
never printed. Free/anonymous tiers may log prompts: no sensitive data.

Usage:
  gateway.py providers                      # registry + key status
  gateway.py ask --prompt "..."             # auto: cheapest available route
  gateway.py ask --provider zhipu --prompt "..."
  gateway.py ask --provider openrouter --model openai/gpt-6.2-sol --prompt "..."
  gateway.py smoke                          # test every provider; skip no-key
  gateway.py smoke --provider kilo
"""
import argparse, base64, hashlib, hmac, json, os, sys, time
import urllib.request, urllib.error

# Registry verified against official docs 2026-12-23.
# fields: base_url, env var (None = anonymous), default model, format,
#         free tier summary, status note
PROVIDERS = {
    # --- anonymous, no key (free routes; prompts may be logged) ---
    "kilo": dict(base="https://api.kilo.ai/api/gateway", env=None,
                 model="kilo-auto/free", fmt="openai",
                 free="anonymous free routing, per-IP limit",
                 note="SMOKE PASSED 2026-12-23. Upstream may log/train. "
                      "GPT models listed (478 models) but ALL paid: "
                      "anonymous call to openai/gpt-6-luna and "
                      "openai/gpt-oss-20b = PAID_MODEL_AUTH_REQUIRED "
                      "(verified 2026-12-23). Registering gives no free "
                      "credits for GPT; free tier = free models only."),
    "ovh": dict(base="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", env=None,
                model="gpt-oss-120b", fmt="openai",
                free="anonymous 2 req/min/IP/model",
                note="Smoke 429: shared egress IP quota consumed."),
    "pollinations": dict(base="https://text.pollinations.ai/openai", env=None,
                         model="openai-fast", fmt="openai",
                         free="45s interval, 100/day/IP, no SLA",
                         note="SMOKE PASSED 2026-12-23 (replied '2'). "
                              "openai-fast is NOT GPT: actual model "
                              "FW-Nemotron-Lightning-3.5-30B-A3B (aliases "
                              "openai/gpt-oss are just names)."),
    # --- one key, many models (aggregators) ---
    "openrouter": dict(base="https://openrouter.ai/api/v1", env="OPENROUTER_API_KEY",
                       model="openrouter/free", fmt="openai",
                       free=":free models 20/min, 50/day (1000/day after $10 credits)",
                       note="700+ models incl GPT/Claude/Gemini/DeepSeek/Qwen. "
                            "Register at openrouter.ai, no card required."),
    "siliconflow": dict(base="https://api.siliconflow.cn/v1", env="SILICONFLOW_API_KEY",
                        model="Qwen/Qwen3.5-4B", fmt="openai",
                        free="some models free after real-name auth; signup credit amount unpublished",
                        note="Domestic aggregator, many open models. Real-name required since 2026-05-15."),
    "groq": dict(base="https://api.groq.com/openai/v1", env="GROQ_API_KEY",
                 model="openai/gpt-oss-120b", fmt="openai",
                 free="gpt-oss-120b/20b each 10 RPM / 100 RPD / 200K TPD, no card",
                 note="OpenAI open-weight gpt-oss, not flagship GPT. "
                      "Free tier no card (official rate-limits page "
                      "2026-12-23). Mainland direct access unconfirmed "
                      "(third-party 403 reports); test direct, no evasion."),
    "cloudflare": dict(base="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
                       env="CLOUDFLARE_API_TOKEN", account_env="CLOUDFLARE_ACCOUNT_ID",
                       model="@cf/openai/gpt-oss-20b", fmt="openai",
                       alt_model="@cf/openai/gpt-oss-120b",
                       free="Workers AI 10,000 Neurons/day, resets 00:00 UTC, "
                            "overage on Free plan errors, never billed",
                       note="OpenAI open-weight gpt-oss, not flagship GPT. "
                            "VERIFIED 2026-12-23 15:44 CST: gpt-oss-20b "
                            "replied '2' via the OpenAI-compatible endpoint "
                            ".../accounts/<id>/ai/v1/chat/completions; "
                            "gpt-oss-120b timed out at 90s (suspected cold "
                            "start) so 20b is default and 120b gets a "
                            "240s timeout. Requires CLOUDFLARE_ACCOUNT_ID env. Set CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN."),
    "sambanova": dict(base="https://api.sambanova.ai/v1", env="SAMBANOVA_API_KEY",
                      model="gpt-oss-120b", fmt="openai",
                      free="gpt-oss-120b 20 RPM / 20 RPD / 200K TPD free tier",
                      note="OpenAI open-weight gpt-oss, not flagship GPT. "
                           "Official docs conflict on whether payment "
                           "method is required; Preview models, eval only. "
                           "Third-choice backup."),
    # --- domestic official APIs (phone + real-name; Alipay/WeChat pay) ---
    "deepseek": dict(base="https://api.deepseek.com", env="DEEPSEEK_API_KEY",
                     model="deepseek-flash", fmt="openai",
                     free="gift balance mentioned, amount unpublished; pay-as-you-go",
                     note="Also Anthropic-compatible. deepseek-v4-pro for heavy work."),
    "dashscope": dict(base="https://dashscope.aliyuncs.com/compatible-mode/v1",
                      env="DASHSCOPE_API_KEY", model="qwen4-max", fmt="openai",
                      free="new user ~1M tokens/model, 90 days, Beijing region only",
                      note="Alibaba Bailian. Needs Aliyun account + real-name. "
                           "New domain needs WorkspaceId; legacy domain still works."),
    "zhipu": dict(base="https://open.bigmodel.cn/api/coding/paas/v4",
                  env="ZAI_API_KEY",
                  model="glm-4.7-flash", fmt="openai",
                  fallback_model="glm-4-flash",
                  free="glm-4.7-flash / glm-4.6v-flash fully free",
                  note="Raw key Bearer to the CODING endpoint verified "
                       "2026-12-23 15:27 CST: glm-4-flash replied '2', "
                       "glm-4.7-flash 429 = model busy (auth passed). No JWT signer needed on this endpoint. (Raw Bearer to the standard paas "
                       "endpoint = 401; JWT signing also works there, see "
                       "_zhipu_jwt.) 429: retry once, downgrade "
                       "glm-4-flash. Set ZAI_API_KEY to use."),
    "kimi": dict(base="https://api.moonshot.cn/v1", env="MOONSHOT_API_KEY",
                 model="kimi-k3.1-pro", fmt="openai",
                 free="no free model; 15 CNY coupon after first top-up (min 10 CNY)",
                 note="Real-name before top-up; WeChat/Alipay."),
    # --- overseas official APIs (region-restricted, card payment) ---
    "openai": dict(base="https://api.openai.com/v1", env="OPENAI_API_KEY",
                   model="gpt-6.2-sol", fmt="openai",
                   free="none; prepaid, min $5 top-up, card required",
                   note="Mainland/HK/Macau NOT in supported regions. Via OpenRouter instead."),
    "anthropic": dict(base="https://api.anthropic.com", env="ANTHROPIC_API_KEY",
                      model="claude-opus-5-6", fmt="anthropic",
                      free="none; no trial, min $5 credits, card required",
                      note="Mainland/HK/Macau NOT supported. Via OpenRouter instead."),
    "gemini": dict(base="https://generativelanguage.googleapis.com/v1beta/openai/",
                   env="GEMINI_API_KEY", model="gemini-2.5-flash", fmt="openai",
                   free="free tier exists",
                   note="Mainland/HK/Macau NOT in available regions; do not use from mainland."),
}

# auto-route order: free anonymous first, then free-tier keys, then paid.
AUTO_ORDER = ["kilo", "zhipu", "cloudflare", "groq", "openrouter",
              "siliconflow", "dashscope", "sambanova", "ovh",
              "pollinations", "deepseek", "kimi",
              "openai", "anthropic"]  # gemini excluded: region terms


def _key(p):
    env = PROVIDERS[p]["env"]
    if env is None:
        return None
    k = os.environ.get(env)
    if not k and p == "zhipu":
        k = os.environ.get("ZHIPUAI_API_KEY")
    return k


def available(p):
    cfg = PROVIDERS[p]
    if cfg.get("account_env") and not (os.environ.get(cfg["account_env"])
                                       or cfg.get("account_id")):
        return False
    return cfg["env"] is None or bool(_key(p))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _zhipu_jwt(key):
    """Alternative auth for the STANDARD paas endpoint
    (https://bigmodel.cn/api/paas/v4), verified 2026-12-23 15:26 CST:
    raw key as Bearer there = 401; HS256 JWT signed with the key secret
    (header sign_type=SIGN, payload api_key/exp/timestamp in ms) works.
    Not needed on the coding endpoint, which accepts the raw key Bearer
    (verified 15:27 CST) — that is the gateway's default path. Kept for use against the standard endpoint."""
    if "." not in key:
        raise ValueError("zhipu key must be in id.secret form")
    kid, secret = key.split(".", 1)
    now_ms = int(time.time() * 1000)
    header = {"alg": "HS256", "sign_type": "SIGN"}
    payload = {"api_key": kid, "exp": now_ms + 3600_000, "timestamp": now_ms}
    signing = (_b64url(json.dumps(header, separators=(",", ":")).encode())
               + "." + _b64url(json.dumps(payload, separators=(",", ":")).encode()))
    sig = hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest()
    return signing + "." + _b64url(sig)


def ask(provider, model, prompt, timeout=90):
    """Returns (exit_code, text). Zhipu: on HTTP 429 (model busy) retry
    once, then downgrade to the fallback model."""
    cfg = PROVIDERS[provider]
    model = model or cfg["model"]
    if provider == "cloudflare" and "120b" in model:
        timeout = max(timeout, 240)  # cold start: 90s timed out 2026-12-23
    code, text = _ask_once(provider, model, prompt, timeout)
    if provider == "zhipu" and code == 1 and text.startswith("HTTP 429"):
        time.sleep(2)
        code, text = _ask_once(provider, model, prompt, timeout)
        fb = cfg.get("fallback_model")
        if code == 1 and text.startswith("HTTP 429") and fb and fb != model:
            code, text = _ask_once(provider, fb, prompt, timeout)
    return code, text


def _ask_once(provider, model, prompt, timeout=90):
    cfg = PROVIDERS[provider]
    headers = {"Content-Type": "application/json"}
    key = _key(provider)
    if cfg["env"] and not key:
        return 2, f"missing key: set {cfg['env']} first"
    if cfg["fmt"] == "anthropic":
        headers["x-api-key"] = key
        headers["anthropic-version"] = "2026-10-21"
        url = cfg["base"].rstrip("/") + "/v1/messages"
        body = {"model": model, "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}]}
    else:
        if key:
            headers["Authorization"] = f"Bearer {key}"
        base = cfg["base"]
        if "{account_id}" in base:
            acct = (os.environ.get(cfg.get("account_env", ""), "")
                    or cfg.get("account_id", ""))
            if not acct:
                return 2, f"missing account id: set {cfg.get('account_env')} first"
            base = base.replace("{account_id}", acct)
        url = base.rstrip("/") + "/chat/completions"
        body = {"model": model,
                "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        return 1, f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}"
    except Exception as e:
        return 1, f"error: {e}"
    try:
        if cfg["fmt"] == "anthropic":
            return 0, "".join(b.get("text", "") for b in data["content"])
        return 0, data["choices"][0]["message"]["content"]
    except Exception:
        return 0, json.dumps(data)[:1000]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("providers")
    a = sub.add_parser("ask")
    a.add_argument("--provider", choices=list(PROVIDERS) + ["auto"], default="auto")
    a.add_argument("--model")
    a.add_argument("--prompt", required=True)
    s = sub.add_parser("smoke")
    s.add_argument("--provider", choices=list(PROVIDERS))
    args = ap.parse_args()

    if args.cmd == "providers":
        for name, cfg in PROVIDERS.items():
            if cfg["env"] is None:
                state = "anonymous (no key)"
            elif _key(name):
                state = f"{cfg['env']} SET"
            else:
                state = f"{cfg['env']} not set"
            print(f"{name:13s} model={cfg['model']:28s} {state}")
            print(f"{'':13s} free: {cfg['free']}")
        return 0

    if args.cmd == "smoke":
        targets = [args.provider] if args.provider else list(PROVIDERS)
        for name in targets:
            if not available(name):
                print(f"{name:13s} SKIP (no key: {PROVIDERS[name]['env']})")
                continue
            code, text = ask(name, None, "1+1等于几？只回数字", timeout=60)
            print(f"{name:13s} {'OK' if code == 0 else 'FAIL'}: {text[:120]!r}")
        return 0

    # ask
    if args.provider != "auto":
        code, text = ask(args.provider, args.model, args.prompt)
        print(text, file=sys.stdout if code == 0 else sys.stderr)
        return code
    last = "no provider available"
    for name in AUTO_ORDER:
        if not available(name):
            continue
        code, text = ask(name, args.model, args.prompt)
        if code == 0:
            print(f"[{name}/{args.model or PROVIDERS[name]['model']}]", file=sys.stderr)
            print(text)
            return 0
        last = f"{name}: {text[:200]}"
        print(f"auto: {name} failed, trying next", file=sys.stderr)
    print(f"all routes failed; last: {last}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
