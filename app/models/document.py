"""Typed validation boundary; array order is the sole source of sibling ordering."""
from copy import deepcopy
from datetime import datetime, timezone
import re
from uuid import UUID, uuid4

MAX_DEPTH = 128
MAX_ITEMS = 50000
MAX_CONTENT = 10_000_000
MIN_EDITOR_HEIGHT = 24
MAX_EDITOR_HEIGHT = 4000


class DocumentError(ValueError):
    pass


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


def blank():
    return {"metadata": {"format": "order-flow", "format_version": 1,
            "document_id": uid(), "name": "未命名", "created_at": now(),
            "editing_seconds": 0}, "orders": [], "text_blocks": [], "notes": []}


def valid_uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value.lower()
    except (ValueError, AttributeError):
        return False


def validate(data):
    def need(test, message):
        if not test:
            raise DocumentError(message)
    need(isinstance(data, dict), "文档必须包含表结构")
    meta = data.get("metadata")
    need(isinstance(meta, dict), "缺少 metadata：这不是 Order Flow 专用文档")
    need(meta.get("format") == "order-flow", "不是 Order Flow 专用文档")
    need(type(meta.get("format_version")) is int and meta["format_version"] == 1,
         "不兼容的文件格式版本，仅支持版本 1")
    need(valid_uuid(meta.get("document_id")), "document_id 不是有效 UUID")
    need(isinstance(meta.get("name"), str), "文档名称必须是文本")
    need(type(meta.get("editing_seconds")) is int and meta["editing_seconds"] >= 0,
         "编写时长必须是非负整数")
    for key in ("created_at", "saved_at"):
        if key == "saved_at" and key not in meta:
            continue
        value = meta.get(key)
        need(isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None,
             f"{key} 必须是带时区日期时间")
    seen = {meta["document_id"]}
    for group in ("orders", "text_blocks", "notes"):
        items = data.get(group)
        need(isinstance(items, list), f"缺少或无效的 {group} 数组")
        need(len(items) <= MAX_ITEMS, "卡片数量超出安全限制")
        for item in items:
            need(isinstance(item, dict), f"{group} 卡片格式错误")
            ident = item.get("id")
            need(valid_uuid(ident), "卡片 ID 不是有效 UUID")
            need(ident not in seen, "发现重复 ID")
            seen.add(ident)
            need(isinstance(item.get("name"), str) and bool(item["name"].strip()), "卡片名称不能为空")
            need(type(item.get("expanded")) is bool, "expanded 必须是布尔值")
            if "color" in item:
                need(isinstance(item["color"], str) and re.fullmatch(r"#[0-9a-fA-F]{6}", item["color"]), "卡片颜色必须是 #RRGGBB")
            if group != "orders":
                need(isinstance(item.get("content"), str), "正文必须是纯文本")
                need(len(item["content"]) <= MAX_CONTENT, "正文超过安全限制")
                if "editor_height" in item:
                    need(type(item["editor_height"]) is int and MIN_EDITOR_HEIGHT <= item["editor_height"] <= MAX_EDITOR_HEIGHT, "编辑区高度必须在 24–4000 之间")
    orders = {item["id"]: item for item in data["orders"]}
    for order in orders.values():
        cur, chain = order, set()
        while "parent_id" in cur:
            parent = cur["parent_id"]
            need(isinstance(parent, str) and parent in orders, "条例引用了不存在的父级")
            need(parent not in chain and parent != order["id"], "条例存在循环引用")
            chain.add(parent)
            need(len(chain) <= MAX_DEPTH, f"条例层级超过 {MAX_DEPTH} 层安全限制")
            cur = orders[parent]
    for block in data["text_blocks"]:
        need(isinstance(block.get("order_id"), str) and block["order_id"] in orders, "文本引用了不存在的条例")
    return data


def clone(data):
    return deepcopy(data)
