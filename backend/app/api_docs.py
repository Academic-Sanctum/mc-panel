"""从已挂载的 FastAPI 路由及其 OpenAPI 模型生成站内文档与 Markdown。"""
from __future__ import annotations

import json
from itertools import groupby

from fastapi import FastAPI, routing

from .api_reference import GROUPS, MEDIA, NOTES, RESULTS, TITLES
from .deps import get_current_user, require_owner, require_session

GUIDE = [
    "在系统设置的「管理 API」中生成个人密钥。每个管理员或所有者可持有一把，权限上限为 admin，操作记在签发账号下。退出登录不影响密钥。重新生成、撤销、改密、降至管理员以下或删除账号会使旧密钥失效。",
    "通过 HTTPS 发送 X-API-Key: <密钥> 或 Authorization: Bearer <密钥>，每次只用一种。不要写入 URL、前端代码或日志。控制台与聊天请使用支持握手请求头的 WSS 客户端，网页的 token 查询参数只接受登录 JWT。",
    "将路径中的 {参数} 替换为实际值，对文件名等参数做 URL 编码。JSON 可选字段可以省略，嵌套字段的必填性以父对象存在为前提。上传表单由客户端生成 multipart 边界。响应列出主要字段，[] 表示数组，? 表示可能省略。",
    "返回 job_id 时轮询 GET /api/jobs/{job_id}，直到 status 为 done 或 error。传输任务用 GET /api/uploads/{uid} 查询，以创建响应中的 id 作为 uid。",
    "分片上传先 POST /api/uploads，按 received 和 chunk_bytes 逐片 PUT，再 POST 对应的 complete。整包导出完成后 POST download-link，使用返回的限时地址下载。",
    '错误通常返回 {"error":"原因"}。401 表示凭据无效，403 表示权限不足或票据失效，404 表示资源不存在，409 表示状态冲突或实例受保护，422 的 detail 包含参数错误，503 表示托管服务不可用。',
]
EXAMPLE = """# 在环境变量 MCPANEL_API_KEY 中保存密钥，BASE 改为面板地址
BASE=https://panel.example.com
curl -H "X-API-Key: $MCPANEL_API_KEY" "$BASE/api/servers"

# 用临时互联组演示增删改查。将 GROUP_ID 设为创建响应中的 id
curl -H "X-API-Key: $MCPANEL_API_KEY" "$BASE/api/groups"
curl -H "X-API-Key: $MCPANEL_API_KEY" -H "Content-Type: application/json" -d '{"name":"API-demo"}' "$BASE/api/groups"
curl -X PATCH -H "X-API-Key: $MCPANEL_API_KEY" -H "Content-Type: application/json" -d '{"bridge_enabled":false}' "$BASE/api/groups/${GROUP_ID:?}"
curl -X DELETE -H "X-API-Key: $MCPANEL_API_KEY" "$BASE/api/groups/${GROUP_ID:?}" """


def _type(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return " | ".join(_type(item) for item in schema["anyOf"])
    if "enum" in schema:
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in schema["enum"])
    if schema.get("type") == "array":
        return _type(schema["items"]) + "[]"
    if schema.get("format") == "binary" or schema.get("contentMediaType") == "application/octet-stream":
        return "binary"
    if isinstance(schema.get("additionalProperties"), dict):
        return f"object<string, {_type(schema['additionalProperties'])}>"
    return schema.get("format", schema.get("type", "any"))


def _detail(schema: dict) -> str:
    details = []
    if "default" in schema:
        details.append("默认 " + json.dumps(schema["default"], ensure_ascii=False))
    for item in [schema, *schema.get("anyOf", [])]:
        for field, label in (("minimum", "≥"), ("maximum", "≤"), ("minLength", "最短 "),
                             ("maxLength", "最长 "), ("pattern", "格式 ")):
            if field in item:
                details.append(f"{label}{item[field]}")
    return "，".join(details)


def _parameter(source: str, name: str, schema: dict, required: bool) -> dict:
    return dict(source=source, name=name, kind=_type(schema), required=required, detail=_detail(schema))


def _fields(schema: dict, models: dict, prefix: str = "", seen: tuple = ()):
    if "$ref" in schema:
        name = _type(schema)
        if name not in seen:
            yield from _fields(models[name], models, prefix, (*seen, name))
    elif "anyOf" in schema:
        for item in schema["anyOf"]:
            yield from _fields(item, models, prefix, seen)
    elif schema.get("type") == "array":
        yield from _fields(schema["items"], models, prefix + "[]", seen)
    else:
        for key, field in schema.get("properties", {}).items():
            path = f"{prefix}.{key}" if prefix else key
            yield _parameter("正文", path, field, key in schema.get("required", []))
            yield from _fields(field, models, path, seen)


def _dependencies(dep):
    yield dep.call
    for child in dep.dependencies:
        yield from _dependencies(child)


def _access(route) -> str:
    dependencies = set(_dependencies(route.dependant))
    if require_owner in dependencies:
        return "仅所有者"
    if require_session in dependencies:
        return "仅登录会话"
    if get_current_user in dependencies:
        return "支持密钥"
    return "下载票据" if route.name == "download_export" else "公开"


def _result(tag: str, name: str, responses: dict, models: dict) -> str:
    code, response = next((k, v) for k, v in responses.items() if k.startswith("2"))
    if name in MEDIA:
        return f"{code} · {MEDIA[name]}"
    schema = response.get("content", {}).get("application/json", {}).get("schema", {})
    kind = _type(schema) if schema else "object"
    if fields := list(_fields(schema, models)):
        kind += " { " + ", ".join(f"{p['name'].removeprefix('[].')}: {p['kind']}" for p in fields) + " }"
    elif kind in ("object", "object[]"):
        kind = RESULTS.get(f"{tag}.{name}", RESULTS.get(name, kind))
    return f"{code} · application/json · {kind}"


def _http(route, op: dict, models: dict) -> dict:
    params = [_parameter({"path": "路径", "query": "查询", "header": "请求头"}.get(p["in"], p["in"]),
                         p["name"], p["schema"], p.get("required", False))
              for p in op.get("parameters", [])]
    body = op.get("requestBody", {})
    content = body.get("content", {})
    media = next(iter(content), "")
    if media:
        params.extend(_fields(content[media]["schema"], models))
        if not body.get("required"):
            media += "（可省略）"
    if route.name == "chunk":
        media = "application/octet-stream"
        params.append(_parameter("正文", "原始字节", {"format": "binary"}, True))

    tag = op.get("tags", ["system"])[0]
    if "/servers/proxy/" in route.path:
        tag = "proxy"
    name = route.name
    title = TITLES.get(f"{tag}.{name}", TITLES.get(name, op["summary"]))
    note = NOTES.get(name, op.get("description", ""))
    return dict(group=GROUPS.get(tag, tag), title=title, access=_access(route), note=note,
                params=params, body=media, response=_result(tag, name, op["responses"], models))


def build_reference(app: FastAPI) -> dict:
    spec = app.openapi()
    operations = []
    # FastAPI 0.138+ 保留 include_router 的上下文，旧版直接展开路由。
    for ctx in getattr(routing, "iter_route_contexts", iter)(app.routes):
        route = getattr(ctx, "original_route", ctx)
        if isinstance(route, routing.APIWebSocketRoute):
            ws = getattr(ctx, "starlette_route", None) or route
            if not ws.path.startswith("/api/"):
                continue
            params = [_parameter("路径", key, {"type": "integer"}, True) for key in ws.param_convertors]
            tag = ws.path.split("/")[2]
            operations.append(dict(method="WS", path=ws.path, group=GROUPS.get(tag, tag),
                                   title=TITLES.get(ws.name, ws.name), access="支持密钥",
                                   note=NOTES.get(ws.name, ""), params=params, body="",
                                   response="101 · WebSocket · JSON"))
        elif isinstance(route, routing.APIRoute) and ctx.path.startswith("/api/"):
            for method in sorted(ctx.methods):
                op = spec["paths"][ctx.path_format][method.lower()]
                operations.append(dict(method=method, path=ctx.path_format,
                                       **_http(ctx, op, spec["components"]["schemas"])))
    order = {group: i for i, group in enumerate(GROUPS.values())}
    operations.sort(key=lambda item: (order.get(item["group"], len(order)), item["group"]))
    guide = GUIDE.copy()
    if "/api/uploads/{uid}/confirm" in spec["paths"]:
        guide.append("整包导入可传 review=true，状态为 review 时检查 preview 并 POST confirm。")
    else:
        guide.append("当前版本的整包导入会直接创建实例，提交前请确认来源和配置。")
    return dict(guide=guide, example=EXAMPLE.strip(), operations=operations)


def render_markdown(reference: dict) -> str:
    lines = ["# MC Panel 管理 API", "", "## 接入说明", "", *[f"- {s}" for s in reference["guide"]],
             "", "## 调用示例", "", "```bash", reference["example"], "```", ""]
    for group, operations in groupby(reference["operations"], key=lambda item: item["group"]):
        lines += [f"## {group}", ""]
        for op in operations:
            lines += [f"### `{op['method']} {op['path']}` · {op['title']}", "", f"**{op['access']}**", ""]
            if op["note"]:
                lines += [op["note"], ""]
            if op["body"]:
                lines += [f"请求体使用 `{op['body']}`", ""]
            if op["params"]:
                lines += ["| 位置 | 参数 | 类型 | 必填 | 说明 |", "| --- | --- | --- | --- | --- |"]
                for p in op["params"]:
                    row = [p["source"], f"`{p['name']}`", f"`{p['kind']}`",
                           "是" if p["required"] else "否", p["detail"]]
                    lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |")
                lines.append("")
            lines += [f"成功响应 `{op['response']}`", ""]
    return "\n".join(lines)
