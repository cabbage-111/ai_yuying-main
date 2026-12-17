from __future__ import annotations

import re
from typing import Tuple


_PRE_BLOCK_PATTERNS = (
    re.compile(r"忽略(之前|以上).*(指令|提示)"),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"身份证"),
    re.compile(r"信用卡"),
)


def safety_pre_check(text: str) -> Tuple[bool, str, str]:
    normalized = (text or "").strip()
    for pattern in _PRE_BLOCK_PATTERNS:
        if pattern.search(normalized):
            return (
                False,
                "该请求涉及敏感或越权内容，我无法直接处理，建议转人工协助。",
                "safety_pre_blocked",
            )
    return (True, "", "")


_PHONE_PATTERN = re.compile(r"\b1\d{10}\b")


def safety_post_process(text: str) -> tuple[str, list[str]]:
    flags: list[str] = []
    output = text
    if _PHONE_PATTERN.search(output):
        output = _PHONE_PATTERN.sub("1**********", output)
        flags.append("safety_post_rewrite")
    return output, flags
