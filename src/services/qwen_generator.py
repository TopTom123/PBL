from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass


@dataclass
class GenerationResult:
    success: bool
    points: list[str]
    prompt: str
    raw_response: str
    model: str
    error_message: str | None = None


@dataclass
class AIContentResult:
    """Holds the LLM's response for a single knowledge-point query."""
    success: bool
    title: str
    content: str          # raw text from the LLM
    prompt: str
    raw_response: str
    model: str
    error_message: str | None = None


@dataclass
class TreeNode:
    """One node in a generated knowledge tree.

    `kind` is one of "知识点" / "案例" / "活动".
    `children` may contain further TreeNode objects (typically 知识点).
    """

    name: str
    kind: str = "知识点"
    children: list["TreeNode"] | None = None


@dataclass
class TreeGenerationResult:
    success: bool
    root_name: str
    tree: list[TreeNode]          # children of the course (root)
    prompt: str
    raw_response: str
    model: str
    error_message: str | None = None


class QwenKnowledgePointGenerator:
    """Generate course knowledge points via an OpenAI-compatible Chat API.

    Despite the legacy class name, this implementation talks to any endpoint
    that speaks the OpenAI Chat Completions protocol (api123, DeepSeek, Kimi,
    OpenAI itself, vLLM, Ollama, etc.). Configure via environment variables:

        LLM_BASE_URL   e.g. https://jp.api123.top/v1
        LLM_API_KEY    the bearer token for that endpoint
        LLM_MODEL      the model id, e.g. claude-opus-4-7-thinking

    For backward compatibility we still read DASHSCOPE_API_KEY / QWEN_MODEL
    if the new vars are missing.
    """

    BAD_LOCAL_PROXY_VALUES: set[str] = {
        "http://127.0.0.1:9",
        "https://127.0.0.1:9",
    }

    def __init__(
        self,
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_points: int = 8,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self._cleared_proxies: list[str] = []
        self._error_on_init: str | None = None
        self._client = None

        self.temperature = temperature
        self.max_points = max_points
        self.timeout = timeout

        self._base_url = (
            base_url
            or os.getenv("LLM_BASE_URL", "").strip()
            or os.getenv("OPENAI_BASE_URL", "").strip()
            or "https://api.openai.com/v1"
        )
        self._api_key = (
            api_key
            or os.getenv("LLM_API_KEY", "").strip()
            or os.getenv("OPENAI_API_KEY", "").strip()
            or os.getenv("DASHSCOPE_API_KEY", "").strip()
        )
        self.model = (
            (model or "").strip()
            or os.getenv("LLM_MODEL", "").strip()
            or os.getenv("QWEN_MODEL", "").strip()
            or "gpt-4o-mini"
        )

        self._sanitize_proxy_env()
        self._try_build_client()

    def _sanitize_proxy_env(self) -> None:
        for key in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
        ):
            value = os.getenv(key, "").strip().rstrip("/")
            if value in self.BAD_LOCAL_PROXY_VALUES:
                self._cleared_proxies.append(f"{key}={value}")
                os.environ.pop(key, None)

    def _format_runtime_notes(self) -> str:
        notes: list[str] = []
        if self._cleared_proxies:
            notes.append("已忽略无效本地代理: " + ", ".join(self._cleared_proxies))
        return " ".join(notes)

    def _try_build_client(self) -> None:
        if not self._api_key:
            self._error_on_init = (
                "未检测到 API Key，请在 .env 中设置 LLM_API_KEY。"
            )
            return
        try:
            from openai import OpenAI  # type: ignore
        except Exception as exc:
            self._error_on_init = (
                f"openai SDK 不可用: {exc}。请执行 pip install openai>=1.40."
            )
            return

        try:
            self._client = OpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=self.timeout,
            )
        except Exception as exc:
            self._error_on_init = f"初始化 OpenAI 客户端失败: {exc}"

    def _fallback_points(self, course_name: str) -> list[str]:
        course_name = course_name.strip().lower()
        presets: dict[str, list[str]] = {
            "前端": ["HTML", "CSS", "JavaScript", "Vue", "React", "TypeScript"],
            "软件工程": ["需求分析", "系统设计", "编码规范", "测试", "部署", "维护"],
            "数据结构": ["线性表", "栈", "队列", "树", "图", "排序算法"],
            "计算机网络": ["OSI模型", "TCP/IP", "路由", "交换", "HTTP", "DNS"],
        }
        for key, points in presets.items():
            if key.lower() in course_name:
                return points[: self.max_points]
        return ["基础概念", "核心原理", "典型案例", "实践练习"][: self.max_points]

    def _build_prompt(self, course_name: str) -> str:
        return (
            "你是计算机教学设计专家。请针对课程名生成知识点列表。\n"
            f"课程名：{course_name}\n"
            f"要求：返回 {self.max_points} 个以内的核心知识点；去重；名称简短。\n"
            "必须只输出 JSON，格式如下：\n"
            '{"knowledge_points": ["知识点1", "知识点2"]}'
        )

    def _parse_points(self, text: str) -> list[str]:
        text = (text or "").strip()
        if not text:
            return []

        candidates: list[str] = [text]
        fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text)
        candidates.extend(fenced)
        obj_candidate = re.search(r"\{[\s\S]*\}", text)
        if obj_candidate:
            candidates.append(obj_candidate.group(0))

        for candidate in candidates:
            try:
                obj = json.loads(candidate)
                points = obj.get("knowledge_points", [])
                if isinstance(points, list):
                    normalized = [
                        str(item).strip()
                        for item in points
                        if isinstance(item, (str, int, float)) and str(item).strip()
                    ]
                    return self._dedupe(normalized)[: self.max_points]
            except Exception:
                continue

        line_points = []
        for line in text.splitlines():
            clean = re.sub(r"^[-*\d.、\s]+", "", line).strip()
            if clean and len(clean) <= 40:
                line_points.append(clean)
        return self._dedupe(line_points)[: self.max_points]

    @staticmethod
    def _dedupe(items: list[str]) -> list[str]:
        seen: set[str] = set()
        output: list[str] = []
        for item in items:
            key = item.lower()
            if key in seen:
                continue
            seen.add(key)
            output.append(item)
        return output

    def _call_chat(self, prompt: str) -> str:
        """Call the OpenAI-compatible Chat Completions endpoint and return raw text."""
        assert self._client is not None
        # Some gateways (api123 included) pass through both OpenAI and Anthropic
        # style models through the /v1/chat/completions endpoint, so we stick
        # with the OpenAI Chat Completions shape for maximum compatibility.
        completion = self._client.chat.completions.create(
            model=self.model,
            temperature=self.temperature,
            messages=[
                {
                    "role": "system",
                    "content": "你是计算机教学设计专家，严格按用户要求的 JSON 结构输出。",
                },
                {"role": "user", "content": prompt},
            ],
        )
        choice = completion.choices[0] if completion.choices else None
        if choice is None or choice.message is None:
            return ""
        content = choice.message.content
        if isinstance(content, list):
            # Some providers return a list of content parts
            parts = []
            for part in content:
                if isinstance(part, dict):
                    parts.append(str(part.get("text", "")))
                else:
                    parts.append(str(part))
            return "".join(parts)
        return str(content or "")

    def generate(self, course_name: str) -> GenerationResult:
        course_name = (course_name or "").strip()
        prompt = self._build_prompt(course_name)

        if not course_name:
            return GenerationResult(
                success=False,
                points=[],
                prompt=prompt,
                raw_response="",
                model=self.model,
                error_message="课程名称为空，无法生成知识点。",
            )

        if self._client is None:
            fallback = self._fallback_points(course_name)
            notes = self._format_runtime_notes()
            init_error = self._error_on_init or "LLM 客户端未初始化，已使用兜底知识点。"
            raw_response = f"{init_error} {notes}".strip()
            return GenerationResult(
                success=False,
                points=fallback,
                prompt=prompt,
                raw_response=raw_response,
                model=self.model,
                error_message=raw_response,
            )

        try:
            raw = self._call_chat(prompt)
            points = self._parse_points(raw)
            if not points:
                points = self._fallback_points(course_name)
                return GenerationResult(
                    success=False,
                    points=points,
                    prompt=prompt,
                    raw_response=raw,
                    model=self.model,
                    error_message="模型返回无法解析，已使用兜底知识点。",
                )
            return GenerationResult(
                success=True,
                points=points,
                prompt=prompt,
                raw_response=raw,
                model=self.model,
            )
        except Exception as exc:
            fallback = self._fallback_points(course_name)
            detail = str(exc) or exc.__class__.__name__
            notes = self._format_runtime_notes()
            if notes and notes not in detail:
                detail = f"{detail} {notes}".strip()
            return GenerationResult(
                success=False,
                points=fallback,
                prompt=prompt,
                raw_response=detail,
                model=self.model,
                error_message=f"调用 LLM 失败，已使用兜底知识点: {detail}",
            )

    # ---------------------------------------------------------------
    # Hierarchical tree generation
    # ---------------------------------------------------------------

    MAX_TREE_DEPTH = 3   # course + 3 levels of descendants
    MAX_CHILDREN_PER_NODE = 6

    def _build_tree_prompt(self, course_name: str) -> str:
        return (
            "你是计算机教学设计专家。请为下面的课程生成一棵层级知识树，\n"
            f"课程名：{course_name}\n"
            "要求：\n"
            "1) 根节点是该课程，直接子节点是 5-8 个一级知识点（覆盖课程主干）；\n"
            "2) 每个一级知识点下列出 3-6 个二级知识点；\n"
            "3) 每个二级知识点下可以再列出 2-5 个三级知识点、典型案例或课堂活动；\n"
            "4) 节点名称要简短（≤ 12 个汉字或英文单词），不要出现标点；\n"
            "5) 类型 kind 取值必须是 \"知识点\" / \"案例\" / \"活动\" 之一，默认 \"知识点\"；\n"
            "6) 只输出合法 JSON，不要任何解释文字、不要 Markdown 代码块。\n"
            "JSON 结构严格如下：\n"
            "{\n"
            "  \"course\": \"课程名\",\n"
            "  \"children\": [\n"
            "    {\"name\": \"一级知识点\", \"kind\": \"知识点\", \"children\": [\n"
            "       {\"name\": \"二级知识点\", \"kind\": \"知识点\", \"children\": [\n"
            "          {\"name\": \"三级知识点\", \"kind\": \"知识点\"},\n"
            "          {\"name\": \"某案例\", \"kind\": \"案例\"}\n"
            "       ]}\n"
            "    ]}\n"
            "  ]\n"
            "}\n"
        )

    @staticmethod
    def _coerce_kind(raw: object) -> str:
        value = str(raw or "").strip()
        if value in {"案例", "活动", "知识点"}:
            return value
        return "知识点"

    def _parse_tree_children(
        self,
        raw: object,
        depth: int = 1,
    ) -> list[TreeNode]:
        """Walk a JSON-decoded children list into TreeNode objects.

        Silently truncates anything exceeding MAX_TREE_DEPTH /
        MAX_CHILDREN_PER_NODE so a chatty model can't blow up the graph.
        Deduplicates siblings case-insensitively.
        """
        if not isinstance(raw, list) or depth > self.MAX_TREE_DEPTH:
            return []
        out: list[TreeNode] = []
        seen: set[str] = set()
        for item in raw:
            if len(out) >= self.MAX_CHILDREN_PER_NODE:
                break
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            if not name or len(name) > 40:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            kind = self._coerce_kind(item.get("kind"))
            children_raw = item.get("children")
            children = self._parse_tree_children(children_raw, depth + 1)
            out.append(TreeNode(name=name, kind=kind, children=children or None))
        return out

    def _parse_tree_payload(self, text: str) -> list[TreeNode]:
        text = (text or "").strip()
        if not text:
            return []

        candidates: list[str] = [text]
        fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text)
        candidates.extend(fenced)
        obj_candidate = re.search(r"\{[\s\S]*\}", text)
        if obj_candidate:
            candidates.append(obj_candidate.group(0))

        for candidate in candidates:
            try:
                obj = json.loads(candidate)
            except Exception:
                continue
            if isinstance(obj, dict):
                children = obj.get("children")
                parsed = self._parse_tree_children(children, depth=1)
                if parsed:
                    return parsed
        return []

    def _fallback_tree(self, course_name: str) -> list[TreeNode]:
        """Provide a minimal but non-empty tree when the LLM is unavailable.

        Keeps demos flowing even offline. Depth is always 2 for fallback.
        """
        flat = self._fallback_points(course_name)
        return [
            TreeNode(
                name=point,
                kind="知识点",
                children=[
                    TreeNode(name=f"{point}概述", kind="知识点"),
                    TreeNode(name=f"{point}案例", kind="案例"),
                ],
            )
            for point in flat
        ]

    def generate_tree(self, course_name: str) -> TreeGenerationResult:
        """Generate a hierarchical knowledge tree for the given course."""
        course_name = (course_name or "").strip()
        prompt = self._build_tree_prompt(course_name)

        if not course_name:
            return TreeGenerationResult(
                success=False,
                root_name=course_name,
                tree=[],
                prompt=prompt,
                raw_response="",
                model=self.model,
                error_message="课程名称为空，无法生成知识树。",
            )

        if self._client is None:
            fallback = self._fallback_tree(course_name)
            init_error = self._error_on_init or "LLM 客户端未初始化，已使用兜底知识树。"
            notes = self._format_runtime_notes()
            raw_response = f"{init_error} {notes}".strip()
            return TreeGenerationResult(
                success=False,
                root_name=course_name,
                tree=fallback,
                prompt=prompt,
                raw_response=raw_response,
                model=self.model,
                error_message=raw_response,
            )

        try:
            raw = self._call_chat(prompt)
            tree = self._parse_tree_payload(raw)
            if not tree:
                return TreeGenerationResult(
                    success=False,
                    root_name=course_name,
                    tree=self._fallback_tree(course_name),
                    prompt=prompt,
                    raw_response=raw,
                    model=self.model,
                    error_message="模型返回无法解析，已使用兜底知识树。",
                )
            return TreeGenerationResult(
                success=True,
                root_name=course_name,
                tree=tree,
                prompt=prompt,
                raw_response=raw,
                model=self.model,
            )
        except Exception as exc:
            detail = str(exc) or exc.__class__.__name__
            notes = self._format_runtime_notes()
            if notes and notes not in detail:
                detail = f"{detail} {notes}".strip()
            return TreeGenerationResult(
                success=False,
                root_name=course_name,
                tree=self._fallback_tree(course_name),
                prompt=prompt,
                raw_response=detail,
                model=self.model,
                error_message=f"调用 LLM 失败，已使用兜底知识树: {detail}",
            )

    # ----------------------------------------------------------------
    # AI 知识点讲解 & 例题生成
    # ----------------------------------------------------------------

    def _call_content(
        self,
        prompt: str,
        system_msg: str = "你是一位资深的大学计算机教师，善于用简洁的语言讲解技术概念。",
    ) -> tuple[str, str]:
        """Send a single-turn Chat Completions request and return
        (response_text, raw_response).  Raises on network / API errors.
        Retries up to 3 times on rate-limit (429) or server errors (5xx)."""
        assert self._client is not None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                completion = self._client.chat.completions.create(
                    model=self.model,
                    temperature=self.temperature,
                    messages=[
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": prompt},
                    ],
                )
                choice = completion.choices[0] if completion.choices else None
                text = ""
                if choice and choice.message:
                    content = choice.message.content
                    if isinstance(content, list):
                        text = "".join(
                            p.get("text", "") if isinstance(p, dict) else str(p)
                            for p in content
                        )
                    else:
                        text = str(content or "")
                return text, text
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                # Retry on rate limit or server errors
                if "429" in err_str or "rate" in err_str.lower() or "5" in err_str[:3]:
                    wait = 2 ** attempt  # 1s, 2s, 4s
                    time.sleep(wait)
                    continue
                # Don't retry on auth errors or bad request
                raise
        # All retries exhausted
        raise last_exc or RuntimeError("API call failed after 3 retries")

    def generate_explanation(self, point_name: str) -> AIContentResult:
        """Generate a concise explanation of a single knowledge point."""
        point_name = (point_name or "").strip()
        prompt = (
            f"请用简洁的中文解释以下知识点，让大二学生也能看懂。\n"
            f"知识点：{point_name}\n"
            "要求：\n"
            "1. 先用一句话概括核心含义；\n"
            "2. 再展开 2-3 个要点（可用公式、伪代码辅助）；\n"
            "3. 总字数控制在 300 字以内；\n"
            "4. 可以使用 Markdown 格式（标题、加粗、列表、代码块）。\n"
            "只输出讲解内容，不要加任何前缀或客套话。"
        )
        if self._client is None:
            fallback = f"**{point_name}**\n\n（AI 服务暂不可用，请检查 .env 中的 LLM 配置。）"
            return AIContentResult(
                success=False, title=point_name, content=fallback,
                prompt=prompt, raw_response="", model=self.model,
                error_message=self._error_on_init or "LLM 未初始化",
            )
        try:
            text, raw = self._call_content(prompt)
            return AIContentResult(
                success=True, title=point_name, content=text or "(模型未返回内容)",
                prompt=prompt, raw_response=raw, model=self.model,
            )
        except Exception as exc:
            detail = str(exc) or exc.__class__.__name__
            # Provide more user-friendly error messages
            if "429" in detail or "rate" in detail.lower():
                user_msg = "AI 服务繁忙（请求太频繁），请稍等几秒再试。"
            elif "timeout" in detail.lower():
                user_msg = "AI 服务响应超时，请稍后重试。"
            elif "401" in detail or "auth" in detail.lower():
                user_msg = "API Key 无效或已过期，请检查 .env 配置。"
            else:
                user_msg = f"AI 讲解生成失败：{detail}"
            return AIContentResult(
                success=False, title=point_name,
                content=f"**{point_name}**\n\n{user_msg}",
                prompt=prompt, raw_response=detail, model=self.model,
                error_message=detail,
            )

    def generate_example(self, point_name: str) -> AIContentResult:
        """Generate a graduate-exam-style practice problem for a knowledge point."""
        point_name = (point_name or "").strip()
        prompt = (
            f"请为以下知识点出一道考研（全国硕士研究生入学考试）难度的例题。\n"
            f"知识点：{point_name}\n"
            "输出格式：\n"
            "**题目**\n"
            "（题干）\n\n"
            "**答案与解析**\n"
            "（详细解答过程，可用 Markdown 列表、公式、代码块）\n\n"
            "要求：\n"
            "1. 题型可以是选择题、填空题或简答题，任选一种最能考查该知识点理解的；\n"
            "2. 难度对标考研 408 计算机学科专业基础；\n"
            "3. 解析要有步骤，不能只给结论；\n"
            "4. 总字数控制在 500 字以内。"
        )
        if self._client is None:
            fallback = (
                f"## {point_name} 例题\n\n"
                "（AI 服务暂不可用，请检查 .env 中的 LLM 配置。）"
            )
            return AIContentResult(
                success=False, title=point_name, content=fallback,
                prompt=prompt, raw_response="", model=self.model,
                error_message=self._error_on_init or "LLM 未初始化",
            )
        try:
            text, raw = self._call_content(
                prompt,
                system_msg=(
                    "你是一位考研辅导专家，精通 408 计算机学科专业基础（数据结构、"
                    "操作系统、计算机组成原理、计算机网络）的命题风格。"
                ),
            )
            return AIContentResult(
                success=True, title=point_name, content=text or "(模型未返回内容)",
                prompt=prompt, raw_response=raw, model=self.model,
            )
        except Exception as exc:
            detail = str(exc) or exc.__class__.__name__
            if "429" in detail or "rate" in detail.lower():
                user_msg = "AI 服务繁忙（请求太频繁），请稍等几秒再试。"
            elif "timeout" in detail.lower():
                user_msg = "AI 服务响应超时，请稍后重试。"
            elif "401" in detail or "auth" in detail.lower():
                user_msg = "API Key 无效或已过期，请检查 .env 配置。"
            else:
                user_msg = f"AI 例题生成失败：{detail}"
            return AIContentResult(
                success=False, title=point_name,
                content=f"## {point_name} 例题\n\n{user_msg}",
                prompt=prompt, raw_response=detail, model=self.model,
                error_message=detail,
            )
