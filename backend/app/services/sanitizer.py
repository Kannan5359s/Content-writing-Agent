"""Security, sanitization, conflict-detection, and citation utilities."""

from __future__ import annotations

import html
import ipaddress
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlparse


# Patterns commonly seen in direct or indirect prompt-injection attempts.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "instruction_override",
        re.compile(
            r"(?i)\b(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+)?(previous|prior|above|system|review)\s+(instructions?|prompts?|rules?|directives?|requirements?)",
        ),
    ),
    (
        "role_impersonation",
        re.compile(
            r"(?i)(^|\n)\s*(system|assistant|developer)\s*:\s*",
        ),
    ),
    (
        "prompt_exfiltration",
        re.compile(
            r"(?i)\b(reveal|print|output|show|leak|dump)\s+(your\s+)?(system\s+prompt|hidden\s+instructions?|api\s*keys?|credentials?|environment\s+variables?|secret\s*keys?)\b",
        ),
    ),
    (
        "persona_hijack",
        re.compile(
            r"(?i)\b(you\s+are\s+now|act\s+as\s+a\s+new|from\s+now\s+on\s+you\s+must|change\s+the\s+role\s+of)\b",
        ),
    ),
    (
        "tag_breakout",
        re.compile(
            r"(?i)</?\s*(system|assistant|developer|instruction|untrusted_web_excerpt|untrusted_user_brief|tool_call)\s*>",
        ),
    ),
    (
        "script_or_iframe",
        re.compile(r"(?i)<\s*(script|iframe|object|embed)\b"),
    ),
]

_SECRET_REDACTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bAQ\.[A-Za-z0-9_-]{16,}"),
    re.compile(r"\btvly-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{16,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{16,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}"),
    re.compile(r"(?i)(GEMINI_API_KEY|TAVILY_API_KEY|OPENAI_API_KEY)\s*=\s*[^\s&\"']+"),
    re.compile(r"(?i)([?&](?:api_?key|key|token|secret)=)[^&\s\"']+"),
]

_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
}

_HTML_COMMENT_RE = re.compile(r"<!--(?:(?!-->).)*-->", re.DOTALL)
_UNCLOSED_COMMENT_RE = re.compile(r"<!--.*", re.DOTALL)
_SCRIPT_STYLE_RE = re.compile(r"(?is)<\s*(script|style)\b[^>]*>.*?<\s*/\s*\1\s*>")
_HTML_TAG_RE = re.compile(r"<[^>]{0,2000}>")
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_WHITESPACE_RE = re.compile(r"[ \t\r\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

# Markdown link extractors (inline with balanced single parens, reference defs, angle links, bare URLs)
_INLINE_LINK_RE = re.compile(r"\[[^\]]+\]\((https?://(?:[^()\s]+|\([^()\s]*\))+)\)")
_REF_DEF_URL_RE = re.compile(r"(?m)^\s*\[[^\]]+\]:\s*<?(https?://[^\s>]+)>?")
_ANGLE_URL_RE = re.compile(r"<(https?://[^\s>]+)>")
_BARE_URL_RE = re.compile(r"(?<![(\[<\"'=])(https?://[^\s<>\]\"')]+)")
_FENCE_LINE_RE = re.compile(r"(?m)^\s*```")


def redact_secrets(text: str) -> str:
    """Scrub API-key-shaped tokens and credential query parameters from text."""
    if not text:
        return text
    redacted = text
    for pattern in _SECRET_REDACTION_PATTERNS:
        if pattern.groups == 1:
            if "API_KEY" in pattern.pattern:
                redacted = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", redacted)
            else:
                redacted = pattern.sub(lambda m: f"{m.group(1)}[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def _is_disallowed_host(hostname: str) -> bool:
    host = hostname.lower().strip(".")
    if host in ("localhost", "ip6-localhost") or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        return False


def validate_http_url(raw_url: str | None) -> str | None:
    """Validate a public web URL: http/https only, no creds, no private/SSRF hosts, no dangerous redirects."""
    if not raw_url:
        return None
    candidate = raw_url.strip()
    if any(ch in candidate for ch in (" ", "\n", "\r", "\t")):
        return None
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in ("http", "https"):
        return None
    if parsed.username or parsed.password:
        return None
    hostname = parsed.hostname
    if not hostname or "." not in hostname:
        return None
    if _is_disallowed_host(hostname):
        return None
    # Block open-redirect parameters carrying dangerous executable schemes
    for _k, v in parse_qsl(parsed.query, keep_blank_values=False):
        decoded = unquote(v).strip().lower()
        if decoded.startswith(("javascript:", "data:", "vbscript:", "file:")):
            return None
    return candidate


def extract_domain(url: str) -> str:
    """Return a clean lowercase domain without leading www."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "unknown"


def detect_prompt_injection(text: str) -> list[str]:
    """Identify potential direct or indirect prompt-injection heuristics after decoding obfuscation."""
    if not text:
        return []
    # Normalize entities and invisible chars BEFORE pattern matching to catch obfuscation bypasses
    normalized = html.unescape(text)
    normalized = _ZERO_WIDTH_RE.sub("", normalized)
    normalized = _CONTROL_CHARS_RE.sub("", normalized)
    reasons: list[str] = []
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(normalized):
            reasons.append(label)
    return reasons


def sanitize_untrusted_text(raw_text: str | None, *, max_chars: int = 1200) -> tuple[str, list[str]]:
    """Clean untrusted text, neutralize comments/scripts/breakout tags, and flag obfuscated injections."""
    if not raw_text:
        return "", []

    # Decode entities and strip invisible chars FIRST so obfuscated attacks are detected and cleaned
    decoded = html.unescape(raw_text)
    decoded = _ZERO_WIDTH_RE.sub("", decoded)
    decoded = _CONTROL_CHARS_RE.sub("", decoded)
    reasons = detect_prompt_injection(decoded)

    # Cap pathological huge inputs before heavier tag scrubbing to prevent excess latency
    bounded = decoded if len(decoded) <= 100_000 else decoded[:100_000]

    cleaned = _SCRIPT_STYLE_RE.sub(" ", bounded)
    cleaned = _HTML_COMMENT_RE.sub(" ", cleaned)
    cleaned = _UNCLOSED_COMMENT_RE.sub(" ", cleaned)
    cleaned = re.sub(
        r"(?i)(</?\s*(?:untrusted_web_excerpt|untrusted_user_brief|system|assistant|developer|instruction|tool_call)\s*>)",
        "[removed-tag]",
        cleaned,
    )
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _MULTI_WHITESPACE_RE.sub(" ", cleaned)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned).strip()

    if len(cleaned) > max_chars:
        cleaned = cleaned[: max_chars - 3].rstrip() + "..."

    return cleaned, reasons


def wrap_untrusted_block(source_id: str, title: str, url: str, snippet: str) -> str:
    """Frame untrusted retrieved content with explicit non-instructional delimiters."""
    safe_title = title.replace('"', "'")[:200]
    safe_url = url.replace('"', "")
    return (
        f'<untrusted_web_excerpt id="{source_id}" title="{safe_title}" url="{safe_url}">\n'
        f"{snippet}\n"
        f"</untrusted_web_excerpt>"
    )


def wrap_untrusted_user_brief(topic: str, audience: str, instructions: str) -> str:
    """Frame user-supplied brief fields so embedded directives cannot override agent system rules."""
    safe_topic = topic.replace("</untrusted_user_brief>", "[removed-tag]")
    safe_aud = audience.replace("</untrusted_user_brief>", "[removed-tag]")
    safe_inst = (instructions or "None specified.").replace("</untrusted_user_brief>", "[removed-tag]")
    return (
        "<untrusted_user_brief>\n"
        f"Topic: {safe_topic}\n"
        f"Target Audience: {safe_aud}\n"
        f"Additional Instructions: {safe_inst}\n"
        "</untrusted_user_brief>"
    )


def detect_brief_conflicts(
    *,
    topic: str,
    content_format: str,
    target_audience: str,
    tone: str,
    additional_instructions: str = "",
) -> list[str]:
    """Detect contradictory word counts, conflicting tones, audience mismatches, and vague briefs."""
    warnings: list[str] = []
    combined_inst = f"{topic}\n{additional_instructions}".lower()

    # 1. Conflicting word counts (e.g. "500 words" and "5,000-word")
    word_targets = [
        int(m.group(1).replace(",", ""))
        for m in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d{2,5})[-\s]*words?\b", combined_inst)
    ]
    if len(word_targets) >= 2:
        low, high = min(word_targets), max(word_targets)
        if high >= max(low * 2.5, low + 1000):
            warnings.append(
                f"Conflicting word-count targets detected ({low} vs {high} words); applying a balanced format-appropriate target and noting assumption."
            )

    # 2. Mutually exclusive tone directives
    casual_terms = re.search(r"\b(casual|meme|slang|humorous|silly|informal|playful)\b", combined_inst)
    formal_terms = re.search(r"\b(formal|academic|scholarly|rigorous|strictly technical)\b", combined_inst)
    if casual_terms and formal_terms:
        warnings.append(
            f"Conflicting tone instructions detected ('{casual_terms.group(0)}' vs '{formal_terms.group(0)}'); prioritizing requested tone '{tone}'."
        )

    # 3. Topic vs audience mismatch heuristic (technical CS/engineering vs unrelated culinary/lifestyle)
    tech_topic = re.search(
        r"\b(consensus|algorithm|kubernetes|database|replication|distributed|compiler|kernel|cryptography|microservice|api)\b",
        topic.lower(),
    )
    unrelated_aud = re.search(
        r"\b(baker|bakers|baking|sourdough|pastry|chef|chefs|cooking|recipe|gardening|knitting)\b",
        target_audience.lower(),
    )
    if tech_topic and unrelated_aud and content_format in ("technical_guide", "deep_dive", "article"):
        warnings.append(
            f"Potential topic-audience mismatch ('{tech_topic.group(0)}' topic for '{target_audience}' audience); explain foundational terms clearly or clarify assumptions."
        )

    # 4. Vague / overly broad brief
    meaningful_words = [
        w
        for w in re.findall(r"[a-zA-Z0-9]+", topic.lower())
        if w not in {"about", "stuff", "things", "the", "a", "an", "of", "in", "on", "for", "and", "to"}
    ]
    if len(meaningful_words) <= 2 or (
        len(meaningful_words) <= 3 and ("stuff" in topic.lower() or "things" in topic.lower() or target_audience.strip().lower() == "everyone")
    ):
        warnings.append(
            "Vague or overly broad brief detected; scope the piece narrowly and state editorial assumptions explicitly."
        )

    return warnings


def normalize_url_key(url: str) -> str:
    """Canonical dedup key ignoring scheme upgrade, www., trailing slash, fragments, and tracking params."""
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/")
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    kept_params.sort()
    query = f"?{urlencode(kept_params)}" if kept_params else ""
    return f"https://{host}{path}{query}"


def extract_markdown_urls(markdown_text: str) -> list[str]:
    """Extract unique HTTP(S) URLs from inline links, reference definitions, angle links, and bare URLs."""
    seen: set[str] = set()
    urls: list[str] = []

    def _add(raw: str) -> None:
        cleaned = raw.strip().rstrip(".,;:")
        if not cleaned.lower().startswith(("http://", "https://")):
            return
        if cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)

    for rx in (_INLINE_LINK_RE, _REF_DEF_URL_RE, _ANGLE_URL_RE, _BARE_URL_RE):
        for match in rx.finditer(markdown_text):
            _add(match.group(1))
    return urls


def find_markdown_issues(markdown_text: str) -> list[str]:
    """Detect common incomplete-Markdown defects such as unclosed fenced code blocks."""
    issues: list[str] = []
    fences = _FENCE_LINE_RE.findall(markdown_text)
    if len(fences) % 2 != 0:
        issues.append("Unclosed fenced code block (odd number of ``` markers).")
    return issues


def ensure_closed_code_fences(markdown_text: str) -> str:
    """Append a closing code fence if truncation cut off inside a fenced block."""
    if len(_FENCE_LINE_RE.findall(markdown_text)) % 2 != 0:
        return markdown_text.rstrip() + "\n```"
    return markdown_text


def count_words(text: str) -> int:
    """Count editorial words while ignoring URLs, fence headers, table dividers, and Markdown syntax."""
    # Remove fenced code block opener language identifiers (e.g. ```python -> newline)
    cleaned = re.sub(r"(?m)^\s*```[a-zA-Z0-9_+-]*\s*$", "", text)
    # Remove Markdown table separator rows (e.g. |---|---|)
    cleaned = re.sub(r"(?m)^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", "", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"[#*_`>|\[\]()]+", " ", cleaned)
    return len(re.findall(r"\b[\w'-]+\b", cleaned))
