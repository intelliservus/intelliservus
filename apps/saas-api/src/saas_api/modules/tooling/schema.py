from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError


class ToolSchemaError(ValueError):
    """JSON Schema 非法或实例不匹配。"""


def check_schema(schema: Any, *, label: str = "schema") -> dict[str, Any]:
    if not isinstance(schema, dict):
        raise ToolSchemaError(f"{label} must be a JSON object")
    _assert_local_refs(schema, label)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ToolSchemaError(f"{label} is not a valid JSON Schema: {exc.message}") from exc
    return schema


def validate_instance(schema: dict[str, Any], instance: Any) -> list[str]:
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    return [_describe(error) for error in errors]


def _assert_local_refs(node: Any, label: str, path: str = "$") -> None:
    """禁止远程 `$ref` / `$id`，避免校验时发起网络请求或引入外部定义。"""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if ref is not None and (not isinstance(ref, str) or not ref.startswith("#")):
            raise ToolSchemaError(f"{label} may only use local $ref ({path})")
        identifier = node.get("$id")
        if identifier is not None and (
            not isinstance(identifier, str) or "://" in identifier
        ):
            raise ToolSchemaError(f"{label} must not declare an absolute $id ({path})")
        for key, value in node.items():
            _assert_local_refs(value, label, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _assert_local_refs(value, label, f"{path}[{index}]")


def _describe(error: Any) -> str:
    location = ".".join(str(part) for part in error.absolute_path) or "(root)"
    return f"{location}: {error.message}"
